/**
 * QuickMon Desktop Template - Electron main process.
 *
 * This file is intentionally product-neutral. It preserves the hard desktop
 * shell mechanics from the source system while removing all app-specific
 * agent, database, prompt, and workspace logic.
 */

const { app, BrowserWindow, dialog, ipcMain } = require("electron");
const { execFileSync } = require("child_process");
const spawn = require("cross-spawn");
const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");

const TEMPLATE_ROOT = path.resolve(__dirname, "..", "..");
const BACKEND_DIR = path.join(TEMPLATE_ROOT, "apps", "backend");
const FRONTEND_DIR = path.join(TEMPLATE_ROOT, "apps", "frontend");
const ENGINE_DIR = path.join(TEMPLATE_ROOT, "apps", "engine");

const LOOPBACK_HOST = "127.0.0.1";
const DEFAULT_PORTS = {
  backend: Number(process.env.QUICKMON_BACKEND_PORT || 8000),
  frontend: Number(process.env.QUICKMON_FRONTEND_PORT || 3000),
  engine: Number(process.env.QUICKMON_ENGINE_PORT || 4096)
};

const HEALTH_POLL_INTERVAL_MS = 1000;
const BACKEND_TIMEOUT_MS = 90_000;
const FRONTEND_TIMEOUT_MS = 120_000;
const ENGINE_TIMEOUT_MS = 45_000;
const SHUTDOWN_TIMEOUT_MS = 5000;

let store = null;
let splashWindow = null;
let mainWindow = null;
let shutdownInProgress = false;
let shutdownComplete = false;
let runtimePorts = {
  backend: DEFAULT_PORTS.backend,
  frontend: DEFAULT_PORTS.frontend,
  engine: null
};

/** @type {Map<string, import("child_process").ChildProcess>} */
const children = new Map();

function log(level, message, details) {
  const line = `[${new Date().toISOString()}] [${level}] ${message}`;
  console.log(details ? `${line} ${JSON.stringify(details)}` : line);

  try {
    const logDir = path.join(app.getPath("userData"), "logs");
    fs.mkdirSync(logDir, { recursive: true });
    fs.appendFileSync(path.join(logDir, "main.log"), `${line}${details ? ` ${JSON.stringify(details)}` : ""}\n`);
  } catch {
    // Logging should never block startup.
  }
}

async function loadWindowStore() {
  try {
    const { default: Store } = await import("electron-store");
    store = new Store({
      name: "window-state",
      defaults: {
        windowBounds: { width: 1280, height: 820 },
        isMaximized: false
      }
    });
  } catch (error) {
    log("WARN", "electron-store could not be loaded; window state will be volatile.", {
      message: error.message
    });
    store = {
      get: (_key, fallback) => fallback,
      set: () => {}
    };
  }
}

function sendProgress(message, progress) {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.send("quickmon:startup-progress", { message, progress });
  }
}

function sendStartupError(message) {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.send("quickmon:startup-error", { message });
  }
}

function createSplashWindow() {
  splashWindow = new BrowserWindow({
    width: 460,
    height: 360,
    frame: false,
    resizable: false,
    show: false,
    backgroundColor: "#09111f",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      nodeIntegration: false,
      contextIsolation: true
    }
  });

  splashWindow.loadFile(path.join(__dirname, "splash.html"));
  splashWindow.once("ready-to-show", () => splashWindow.show());
}

function createMainWindow(frontendPort) {
  const savedBounds = store.get("windowBounds", { width: 1280, height: 820 });
  const wasMaximized = store.get("isMaximized", false);

  mainWindow = new BrowserWindow({
    x: savedBounds.x,
    y: savedBounds.y,
    width: savedBounds.width || 1280,
    height: savedBounds.height || 820,
    minWidth: 900,
    minHeight: 620,
    title: "Local AI Desktop App Boilerplate",
    backgroundColor: "#f8fafc",
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      nodeIntegration: false,
      contextIsolation: true
    }
  });

  let saveBoundsTimer = null;
  const saveBounds = () => {
    if (mainWindow && !mainWindow.isDestroyed() && !mainWindow.isMaximized()) {
      clearTimeout(saveBoundsTimer);
      saveBoundsTimer = setTimeout(() => {
        if (mainWindow && !mainWindow.isDestroyed() && !mainWindow.isMaximized()) {
          store.set("windowBounds", mainWindow.getBounds());
        }
      }, 300);
    }
  };

  mainWindow.on("resize", saveBounds);
  mainWindow.on("move", saveBounds);
  mainWindow.on("maximize", () => store.set("isMaximized", true));
  mainWindow.on("unmaximize", () => store.set("isMaximized", false));
  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  mainWindow.loadURL(`http://${LOOPBACK_HOST}:${frontendPort}`);
  mainWindow.once("ready-to-show", () => {
    if (splashWindow && !splashWindow.isDestroyed()) {
      splashWindow.close();
      splashWindow = null;
    }
    if (wasMaximized) {
      mainWindow.maximize();
    }
    mainWindow.show();
    mainWindow.focus();
  });
}

function registerIpcHandlers() {
  ipcMain.handle("quickmon:get-version", () => app.getVersion());
  ipcMain.handle("quickmon:get-runtime-ports", () => runtimePorts);
}

function isPortAvailable(port, host = LOOPBACK_HOST) {
  return new Promise((resolve) => {
    const server = net.createServer();
    const timeout = setTimeout(() => {
      server.close();
      resolve(false);
    }, 2000);

    server.once("error", () => {
      clearTimeout(timeout);
      resolve(false);
    });
    server.once("listening", () => {
      clearTimeout(timeout);
      server.close(() => resolve(true));
    });
    server.listen(port, host);
  });
}

async function findAvailablePort(preferredPort, label) {
  if (await isPortAvailable(preferredPort)) {
    return preferredPort;
  }

  log("WARN", `${label} port ${preferredPort} is busy; scanning for a fallback.`);
  for (let offset = 1; offset <= 100; offset += 1) {
    const candidate = preferredPort + offset;
    if (await isPortAvailable(candidate)) {
      log("INFO", `${label} reassigned to port ${candidate}.`);
      return candidate;
    }
  }

  throw new Error(`No free ${label} port found near ${preferredPort}.`);
}

async function resolveRuntimePorts() {
  const backend = await findAvailablePort(DEFAULT_PORTS.backend, "backend");
  const frontend = await findAvailablePort(DEFAULT_PORTS.frontend, "frontend");
  let engine = null;

  if (shouldStartBunEngine()) {
    engine = await findAvailablePort(DEFAULT_PORTS.engine, "Bun engine");
  }

  runtimePorts = { backend, frontend, engine };
  return runtimePorts;
}

function commandExists(command) {
  try {
    if (process.platform === "win32") {
      execFileSync("where.exe", [command], { stdio: "ignore", windowsHide: true, timeout: 4000 });
    } else {
      execFileSync("sh", ["-lc", `command -v ${command}`], { stdio: "ignore", timeout: 4000 });
    }
    return true;
  } catch {
    return false;
  }
}

function resolveNodeCommand() {
  return process.platform === "win32" ? "node.exe" : "node";
}

function resolveNextCliPath() {
  const candidates = [
    path.join(FRONTEND_DIR, "node_modules", "next", "dist", "bin", "next"),
    path.join(TEMPLATE_ROOT, "node_modules", "next", "dist", "bin", "next")
  ];

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }

  return path.join(TEMPLATE_ROOT, "node_modules", "next", "dist", "bin", "next");
}

function resolvePythonCommand() {
  if (commandExists("python")) {
    return "python";
  }
  if (commandExists("python3")) {
    return "python3";
  }
  return "python";
}

function shouldStartBunEngine() {
  if (process.env.QUICKMON_ENABLE_BUN_ENGINE === "0") {
    return false;
  }
  return fs.existsSync(path.join(ENGINE_DIR, "package.json")) && commandExists("bun");
}

function spawnManagedProcess(label, command, args, options) {
  const runnerArgs = [
    path.join(__dirname, "process-runner.js"),
    String(process.pid),
    label,
    command,
    ...args
  ];

  const child = spawn(resolveNodeCommand(), runnerArgs, {
    cwd: options.cwd,
    env: options.env,
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
    detached: process.platform !== "win32"
  });

  children.set(label, child);
  log("INFO", `Spawned ${label}.`, { command, args, cwd: options.cwd, runnerPid: child.pid });

  child.stdout?.on("data", (chunk) => {
    const text = chunk.toString().trimEnd();
    if (text) {
      log("INFO", `[${label}] ${text}`);
    }
  });

  child.stderr?.on("data", (chunk) => {
    const text = chunk.toString().trimEnd();
    if (text) {
      log("WARN", `[${label}] ${text}`);
    }
  });

  child.on("error", (error) => {
    log("ERROR", `${label} process error.`, { message: error.message });
  });

  child.on("exit", (code, signal) => {
    children.delete(label);
    log("INFO", `${label} exited.`, { code, signal });

    if (!shutdownInProgress && (label === "backend" || label === "frontend")) {
      showCriticalProcessDialog(label, code, signal);
    }
  });

  return child;
}

function backendEnv(portMap) {
  return {
    ...process.env,
    APP_ENV: "desktop",
    APP_HOST: LOOPBACK_HOST,
    APP_PORT: String(portMap.backend),
    APP_FRONTEND_ORIGIN: `http://${LOOPBACK_HOST}:${portMap.frontend}`,
    APP_CORS_ALLOW_LOCALHOST: "1",
    QUICKMON_MANAGED_PORT: String(portMap.backend)
  };
}

function frontendEnv(portMap) {
  return {
    ...process.env,
    PORT: String(portMap.frontend),
    NEXT_PUBLIC_API_BASE_URL: `http://${LOOPBACK_HOST}:${portMap.backend}`,
    NEXT_PUBLIC_BACKEND_PORT: String(portMap.backend),
    NEXT_PUBLIC_ENGINE_PORT: portMap.engine ? String(portMap.engine) : "",
    QUICKMON_MANAGED_PORT: String(portMap.frontend)
  };
}

function engineEnv(portMap) {
  return {
    ...process.env,
    QUICKMON_ENGINE_HOST: LOOPBACK_HOST,
    QUICKMON_ENGINE_PORT: String(portMap.engine),
    QUICKMON_MANAGED_PORT: String(portMap.engine)
  };
}

function waitForHttp(url, timeoutMs) {
  return new Promise((resolve) => {
    const startedAt = Date.now();
    const target = new URL(url);
    const requestOptions = {
      hostname: target.hostname,
      port: target.port,
      path: `${target.pathname}${target.search}`,
      method: "GET",
      timeout: 30_000
    };
    let activeRequest = null;
    let settled = false;

    const poll = () => {
      if (settled) {
        return;
      }

      if (Date.now() - startedAt > timeoutMs) {
        settled = true;
        resolve(false);
        return;
      }

      if (activeRequest) {
        activeRequest.destroy();
        activeRequest = null;
      }

      activeRequest = http.request(
        requestOptions,
        (response) => {
          response.resume();
          if (response.statusCode && response.statusCode < 500) {
            settled = true;
            resolve(true);
            return;
          }
          setTimeout(poll, HEALTH_POLL_INTERVAL_MS);
        }
      );

      activeRequest.on("error", () => {
        setTimeout(poll, HEALTH_POLL_INTERVAL_MS);
      });

      activeRequest.on("timeout", () => {
        activeRequest?.destroy();
        setTimeout(poll, HEALTH_POLL_INTERVAL_MS);
      });

      activeRequest.end();
    };

    poll();
  });
}

function waitForExit(child, timeoutMs) {
  return new Promise((resolve) => {
    if (!child || child.exitCode !== null || child.signalCode !== null) {
      resolve(true);
      return;
    }

    const timer = setTimeout(() => resolve(false), timeoutMs);
    child.once("exit", () => {
      clearTimeout(timer);
      resolve(true);
    });
  });
}

async function terminateProcessTree(label, child) {
  if (!child || !child.pid) {
    return;
  }

  log("INFO", `Stopping ${label} process tree.`, { pid: child.pid });

  if (process.platform === "win32") {
    try {
      execFileSync("taskkill.exe", ["/PID", String(child.pid), "/T", "/F"], {
        stdio: "ignore",
        windowsHide: true,
        timeout: SHUTDOWN_TIMEOUT_MS
      });
    } catch {
      // The process may already be gone.
    }
    return;
  }

  try {
    process.kill(-child.pid, "SIGTERM");
  } catch {
    try {
      child.kill("SIGTERM");
    } catch {
      // The process may already be gone.
    }
  }

  const exited = await waitForExit(child, SHUTDOWN_TIMEOUT_MS);
  if (!exited) {
    try {
      process.kill(-child.pid, "SIGKILL");
    } catch {
      try {
        child.kill("SIGKILL");
      } catch {
        // The process may already be gone.
      }
    }
  }
}

function terminateProcessTreeSync(label, child) {
  if (!child || !child.pid) {
    return;
  }

  log("INFO", `Synchronously stopping ${label} process tree.`, { pid: child.pid });

  if (process.platform === "win32") {
    try {
      execFileSync("taskkill.exe", ["/PID", String(child.pid), "/T", "/F"], {
        stdio: "ignore",
        windowsHide: true,
        timeout: SHUTDOWN_TIMEOUT_MS
      });
    } catch {
      // The process may already be gone.
    }
    return;
  }

  try {
    process.kill(-child.pid, "SIGTERM");
  } catch {
    try {
      child.kill("SIGTERM");
    } catch {
      // The process may already be gone.
    }
  }

  try {
    process.kill(-child.pid, "SIGKILL");
  } catch {
    try {
      child.kill("SIGKILL");
    } catch {
      // The process may already be gone.
    }
  }
}

async function shutdownAll() {
  if (shutdownInProgress) {
    return;
  }

  shutdownInProgress = true;
  log("INFO", "Shutting down managed process trees.");

  const shutdownOrder = [...children.entries()].reverse();
  for (const [label, child] of shutdownOrder) {
    await terminateProcessTree(label, child);
    children.delete(label);
  }

  shutdownComplete = true;
  log("INFO", "All managed process trees stopped.");
}

function shutdownAllSync(reason) {
  if (shutdownComplete || children.size === 0) {
    shutdownComplete = true;
    return;
  }

  shutdownInProgress = true;
  log("INFO", `Synchronous shutdown started (${reason}).`);

  for (const [label, child] of [...children.entries()].reverse()) {
    terminateProcessTreeSync(label, child);
    children.delete(label);
  }

  shutdownComplete = true;
  log("INFO", "Synchronous shutdown completed.");
}

function showCriticalProcessDialog(label, code, signal) {
  dialog
    .showMessageBox({
      type: "error",
      title: "Desktop Runtime Stopped",
      message: `${label} stopped unexpectedly`,
      detail: `The ${label} process exited outside a controlled shutdown. code=${code}; signal=${signal}`,
      buttons: ["Relaunch", "Quit"],
      defaultId: 0,
      cancelId: 1
    })
    .then(({ response }) => {
      if (response === 0) {
        app.relaunch();
      }
      app.quit();
    });
}

async function failStartup(message, detail) {
  log("ERROR", message, detail ? { detail } : undefined);
  sendStartupError(message);
  await dialog.showMessageBox({
    type: "error",
    title: "Startup Error",
    message,
    detail: detail || "Check the Electron main-process log for details.",
    buttons: ["Quit"]
  });
  app.quit();
}

async function startTemplateRuntime() {
  await loadWindowStore();
  registerIpcHandlers();
  createSplashWindow();

  sendProgress("Resolving local ports...", 8);
  const ports = await resolveRuntimePorts();
  log("INFO", "Resolved runtime ports.", ports);

  sendProgress("Starting FastAPI backend...", 18);
  spawnManagedProcess(
    "backend",
    resolvePythonCommand(),
    ["-m", "uvicorn", "app.main:app", "--host", LOOPBACK_HOST, "--port", String(ports.backend)],
    { cwd: BACKEND_DIR, env: backendEnv(ports) }
  );

  if (ports.engine) {
    sendProgress("Starting Bun sidecar...", 30);
    spawnManagedProcess(
      "engine",
      "bun",
      [path.join(ENGINE_DIR, "server.ts")],
      { cwd: ENGINE_DIR, env: engineEnv(ports) }
    );
  } else {
    log("INFO", "Bun sidecar skipped. Install Bun or set QUICKMON_ENABLE_BUN_ENGINE=1 to run it.");
  }

  sendProgress("Starting Next.js frontend...", 42);
  spawnManagedProcess(
    "frontend",
    resolveNodeCommand(),
    [resolveNextCliPath(), "dev", "--webpack", "--hostname", LOOPBACK_HOST, "--port", String(ports.frontend)],
    { cwd: FRONTEND_DIR, env: frontendEnv(ports) }
  );

  sendProgress("Waiting for backend health...", 58);
  const backendReady = await waitForHttp(`http://${LOOPBACK_HOST}:${ports.backend}/health`, BACKEND_TIMEOUT_MS);
  if (!backendReady) {
    await failStartup("FastAPI backend did not become healthy in time.", `Expected http://${LOOPBACK_HOST}:${ports.backend}/health to respond.`);
    return;
  }

  if (ports.engine) {
    sendProgress("Waiting for Bun sidecar health...", 68);
    const engineReady = await waitForHttp(`http://${LOOPBACK_HOST}:${ports.engine}/health`, ENGINE_TIMEOUT_MS);
    if (!engineReady) {
      await failStartup("Bun sidecar did not become healthy in time.", `Expected http://${LOOPBACK_HOST}:${ports.engine}/health to respond.`);
      return;
    }
  }

  sendProgress("Waiting for frontend compilation...", 80);
  const frontendReady = await waitForHttp(`http://${LOOPBACK_HOST}:${ports.frontend}`, FRONTEND_TIMEOUT_MS);
  if (!frontendReady) {
    await failStartup("Next.js frontend did not become ready in time.", `Expected http://${LOOPBACK_HOST}:${ports.frontend} to respond.`);
    return;
  }

  sendProgress("Opening workspace...", 96);
  createMainWindow(ports.frontend);
}

const gotSingleInstanceLock = app.requestSingleInstanceLock();

if (!gotSingleInstanceLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) {
        mainWindow.restore();
      }
      mainWindow.focus();
    }
  });

  app.whenReady().then(startTemplateRuntime).catch((error) => {
    failStartup("Unexpected startup failure.", error.stack || error.message);
  });

  app.on("window-all-closed", () => {
    app.quit();
  });

  app.on("before-quit", (event) => {
    if (shutdownComplete) {
      return;
    }
    event.preventDefault();
    if (!shutdownInProgress) {
      shutdownAll().finally(() => app.quit());
    }
  });

  process.on("SIGINT", () => {
    shutdownAllSync("SIGINT");
    app.exit(0);
  });

  process.on("SIGTERM", () => {
    shutdownAllSync("SIGTERM");
    app.exit(0);
  });

  process.on("exit", () => {
    shutdownAllSync("process exit");
  });
}
