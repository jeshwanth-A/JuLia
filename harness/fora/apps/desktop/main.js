/**
 * Fora Desktop — Electron main process (harness).
 *
 * Spawns Fora's own API + web:
 *   1. Python backend  (FastAPI via uvicorn)
 *   2. Next.js frontend (npm run dev)
 *
 * Forge (agent) and the engine are other processes. This wrapper may set
 * PYTHONPATH for Fora packages. It does not import Forge as a library.
 * Engine auto-start (when JULIA_ENV=desktop) is wrap, not complete.
 */

const { app, BrowserWindow, dialog, ipcMain } = require("electron");
const { spawn, execSync } = require("child_process");
const path = require("path");
const http = require("http");
const fs = require("fs");
const os = require("os");

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const FORA_ROOT = path.resolve(__dirname, "..", "..");
const REPO_ROOT = path.resolve(FORA_ROOT, "..", "..");
const FRONTEND_DIR = path.join(FORA_ROOT, "frontend");

const BACKEND_HOST = "127.0.0.1";
// Prefer FORGE_* / JULIA_* env so server-hub can pin ports next to web stacks.
function envPort(names, fallback) {
  for (const name of names) {
    const raw = process.env[name];
    if (raw == null || String(raw).trim() === "") continue;
    const n = Number(raw);
    if (Number.isFinite(n) && n > 0) return n;
  }
  return fallback;
}
const BACKEND_PORT = envPort(["FORGE_BACKEND_PORT", "JULIA_BACKEND_PORT"], 8000);
const FRONTEND_HOST = "127.0.0.1";
const FRONTEND_PORT = envPort(["FORGE_FRONTEND_PORT", "JULIA_FRONTEND_PORT"], 3000);
const ENGINE_PORT = envPort(["FORGE_ENGINE_PORT", "JULIA_OPENCODE_PORT"], 4096);
const FIXED_PORTS =
  process.env.FORGE_FIXED_PORTS === "1" ||
  process.env.FORGE_FIXED_PORTS === "true" ||
  Boolean(process.env.FORGE_FRONTEND_PORT || process.env.FORGE_BACKEND_PORT);

const HEALTH_POLL_INTERVAL_MS = 1000;
const HEALTH_TIMEOUT_MS = 90_000;  // 90 s — generous for cold Python startup
const FRONTEND_TIMEOUT_MS = 120_000; // 120 s — Next.js cold compilation is slow

// ---------------------------------------------------------------------------
// Logging
// ---------------------------------------------------------------------------

const LOG_DIR = path.join(os.homedir(), ".forge", "logs");
let logStream = null;

function ensureLogDir() {
  try {
    fs.mkdirSync(LOG_DIR, { recursive: true });
  } catch {
    // best-effort
  }
}

function openLogStream() {
  ensureLogDir();
  const logPath = path.join(LOG_DIR, "electron-main.log");
  try {
    const stream = fs.createWriteStream(logPath, { flags: "a" });
    logStream = stream;
    stream.on("error", () => {
      if (logStream === stream) logStream = null;
    });
  } catch {
    // fall through — logs go to console only
  }
}

function log(level, message, ...args) {
  const ts = new Date().toISOString();
  const line = `[${ts}] [${level}] ${message} ${args.length ? JSON.stringify(args) : ""}`.trimEnd();
  console.log(line);
  if (logStream) {
    logStream.write(line + "\n");
  }
}

// ---------------------------------------------------------------------------
// Window-state persistence (electron-store)
// ---------------------------------------------------------------------------

let store;

async function loadStore() {
  try {
    // electron-store v10+ is ESM-only — use dynamic import()
    const { default: Store } = await import("electron-store");
    store = new Store({
      name: "window-state",
      defaults: {
        windowBounds: { x: undefined, y: undefined, width: 1400, height: 900 },
        isMaximized: false,
      },
    });
  } catch (err) {
    log("WARN", "electron-store unavailable, window state will not persist:", err.message);
    store = {
      get: (key, fallback) => fallback,
      set: () => {},
    };
  }
}

// ---------------------------------------------------------------------------
// Desktop-mode environment variables
// ---------------------------------------------------------------------------

function desktopEnv() {
  const env = { ...process.env };

  // Core desktop mode flags
  env.JULIA_ENV = "desktop";
  env.JULIA_AUTH_MODE = "none";
  env.JULIA_PERSISTENCE_MODE = "sqlite";
  env.JULIA_TRUSTED_DEV_EXECUTION = "1";
  env.JULIA_AUTOSTART_OPENCODE = "true";
  env.JULIA_OPENCODE_HOST = BACKEND_HOST;
  env.JULIA_OPENCODE_PORT = String(ENGINE_PORT);
  env.JULIA_CORS_ALLOW_LOCALHOST = "true";
  // Publish/end-user DB only — never the Dev builder database.
  if (!env.JULIA_SQLITE_DB_PATH) {
    env.JULIA_SQLITE_DB_PATH = path.join(os.homedir(), ".forge", "data", "forge-publish.db");
  }
  const sep = path.delimiter;
  env.PYTHONPATH = [
    REPO_ROOT,
    path.join(REPO_ROOT, "agent", "forge"),
    FORA_ROOT,
    env.PYTHONPATH || "",
  ]
    .filter(Boolean)
    .join(sep);

  return env;
}

function frontendEnv(port = FRONTEND_PORT) {
  const env = { ...process.env };

  env.NEXT_PUBLIC_API_BASE_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}`;
  env.NEXT_PUBLIC_API_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}`;
  env.NEXT_PUBLIC_WS_URL = `ws://${BACKEND_HOST}:${BACKEND_PORT}`;
  env.NEXT_PUBLIC_SITE_URL = `http://${FRONTEND_HOST}:${port}`;
  env.NEXT_PUBLIC_FORGE_RUNTIME_MODE = "publish";
  env.NEXT_PUBLIC_FORGE_MODE_SWITCHER = "false";
  env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "true";
  env.NEXT_PUBLIC_JULIA_DEV_MODE = "false";
  env.NEXT_PUBLIC_FORGEFORA_SELF_DEV = "false";
  env.NEXT_PUBLIC_OPENCODE_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/api/runtime/opencode`;
  env.PORT = String(port);

  return env;
}

// ---------------------------------------------------------------------------
// Process management
// ---------------------------------------------------------------------------

/** @type {Map<string, import("child_process").ChildProcess>} */
const children = new Map();
let isQuitting = false;
let desktopFrontendPort = FRONTEND_PORT;

/**
 * Check if a port is available by attempting a brief TCP listen.
 * Returns true if the port is free.
 */
function isPortAvailable(port) {
  return new Promise((resolve) => {
    const net = require("net");
    const server = net.createServer();
    server.once("error", () => resolve(false));
    server.once("listening", () => {
      server.close(() => resolve(true));
    });
    server.listen(port, "0.0.0.0");
  });
}

/**
 * Find an available port.  Tries the preferred port first, then searches
 * nearby ports.  Does NOT kill other processes — just finds a free port.
 *
 * @param {number} preferredPort  The port to try first
 * @returns {Promise<number>}     The port that is actually available
 */
async function findAvailablePort(preferredPort) {
  if (await isPortAvailable(preferredPort)) {
    return preferredPort;
  }

  log("WARN", `Port ${preferredPort} is in use. Searching for an alternative…`);
  for (let offset = 1; offset <= 100; offset++) {
    const candidate = preferredPort + offset;
    if (await isPortAvailable(candidate)) {
      log("INFO", `Using port ${candidate} instead of ${preferredPort}`);
      return candidate;
    }
  }

  // Last resort — return the preferred port and let the error dialog handle it
  log("ERROR", `No free port found near ${preferredPort}`);
  return preferredPort;
}

/**
 * Resolve the path to an executable, preferring .cmd on Windows for npm.
 */
function resolveExe(name) {
  if (process.platform === "win32") {
    // For npm/npx, prefer the .cmd wrapper on Windows
    if (name === "npm" || name === "npx") {
      return `${name}.cmd`;
    }
  }
  return name;
}

function fileExists(filePath) {
  try {
    return fs.existsSync(filePath);
  } catch {
    return false;
  }
}

/**
 * Find the Python executable. Prefer an explicit override, then the repo-local
 * .venv so Electron uses the same dependencies as the dev wrapper.
 */
function findPython() {
  const explicitPython = process.env.FORGE_DESKTOP_PYTHON || process.env.JULIA_DESKTOP_PYTHON;
  if (explicitPython && fileExists(explicitPython)) {
    return explicitPython;
  }

  const repoVenvPython =
    process.platform === "win32"
      ? path.join(REPO_ROOT, ".venv", "Scripts", "python.exe")
      : path.join(REPO_ROOT, ".venv", "bin", "python");
  if (fileExists(repoVenvPython)) {
    return repoVenvPython;
  }

  for (const candidate of ["python", "python3"]) {
    try {
      const cmd = process.platform === "win32" ? `where ${candidate}` : `which ${candidate}`;
      const result = execSync(cmd, { encoding: "utf8", timeout: 5000 }).trim();
      if (result) return candidate;
    } catch {
      // continue
    }
  }
  return "python"; // fallback
}

/**
 * Spawn a child process and register it in the process registry.
 *
 * @param {string} label   Human-readable name for logging
 * @param {string} command Executable name
 * @param {string[]} args  Arguments
 * @param {object} opts    { cwd, env }
 * @returns {import("child_process").ChildProcess}
 */
function spawnChild(label, command, args, opts = {}) {
  const spawnOpts = {
    cwd: opts.cwd || REPO_ROOT,
    env: opts.env || process.env,
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  };

  if (process.platform !== "win32") {
    spawnOpts.detached = true;
  }

  // On Windows, use shell for .cmd scripts and CREATE_NEW_PROCESS_GROUP
  if (process.platform === "win32") {
    if (command.endsWith(".cmd") || command.endsWith(".bat")) {
      spawnOpts.shell = true;
    }
  }

  log("INFO", `Spawning ${label}: ${command} ${args.join(" ")}`, { cwd: spawnOpts.cwd });

  const child = spawn(command, args, spawnOpts);
  children.set(label, child);

  // Pipe stdout/stderr to log file
  if (child.stdout) {
    child.stdout.on("data", (data) => {
      const text = data.toString().trimEnd();
      if (text) log("INFO", `[${label}:stdout] ${text}`);
    });
  }
  if (child.stderr) {
    child.stderr.on("data", (data) => {
      const text = data.toString().trimEnd();
      if (text) log("WARN", `[${label}:stderr] ${text}`);
    });
  }

  child.on("error", (err) => {
    log("ERROR", `${label} process error:`, err.message);
  });

  child.on("exit", (code, signal) => {
    log("INFO", `${label} exited (code=${code}, signal=${signal})`);
    children.delete(label);

    if (!isQuitting && (label === "backend" || label === "frontend")) {
      handleCriticalProcessDeath(label, code);
    }
  });

  return child;
}

/**
 * Show an error dialog when a critical process (backend) dies unexpectedly.
 */
function handleCriticalProcessDeath(label, exitCode) {
  const message =
    `The Forge ${label} stopped unexpectedly (exit code: ${exitCode}).\n\n` +
    `Check the log file at:\n${path.join(LOG_DIR, "electron-main.log")}`;

  dialog
    .showMessageBox({
      type: "error",
      title: "Forge — Process Error",
      message: `Forge ${label} crashed`,
      detail: message,
      buttons: ["Restart Forge", "Quit"],
      defaultId: 0,
      cancelId: 1,
    })
    .then(({ response }) => {
      if (response === 0) {
        // Restart the entire app
        app.relaunch();
        app.quit();
      } else {
        app.quit();
      }
    });
}

// ---------------------------------------------------------------------------
// Health checks
// ---------------------------------------------------------------------------

/**
 * Poll an HTTP endpoint until it responds with a non-5xx status.
 *
 * @param {string} url       Full URL to GET
 * @param {number} timeoutMs Maximum time to wait
 * @returns {Promise<boolean>}
 */
function waitForHealth(url, timeoutMs) {
  return new Promise((resolve) => {
    const start = Date.now();
    let resolved = false;
    let activeReq = null;
    let pendingTimer = null;

    function finish(healthy) {
      if (resolved) return;
      resolved = true;
      if (pendingTimer) {
        clearTimeout(pendingTimer);
        pendingTimer = null;
      }
      resolve(healthy);
    }

    function schedulePoll() {
      if (resolved || pendingTimer) return;
      pendingTimer = setTimeout(() => {
        pendingTimer = null;
        poll();
      }, HEALTH_POLL_INTERVAL_MS);
    }

    function poll() {
      if (resolved) return;
      if (Date.now() - start > timeoutMs) {
        finish(false);
        return;
      }

      const urlObj = new URL(url);
      const options = {
        hostname: urlObj.hostname,
        port: urlObj.port,
        path: urlObj.pathname,
        method: "GET",
        timeout: 30_000, // 30s — Next.js cold compilation can take 8-10s
      };

      const req = http.request(options, (res) => {
        if (resolved || activeReq !== req) {
          res.resume();
          return;
        }
        activeReq = null;
        // Consume response body to free the socket
        res.resume();
        if (res.statusCode < 500) {
          finish(true);
        } else {
          schedulePoll();
        }
      });
      activeReq = req;

      req.on("error", () => {
        if (resolved || activeReq !== req) return;
        activeReq = null;
        schedulePoll();
      });

      req.on("timeout", () => {
        if (resolved || activeReq !== req) return;
        activeReq = null;
        try { req.destroy(); } catch { /* ignore */ }
        schedulePoll();
      });

      req.end();
    }

    poll();
  });
}

// ---------------------------------------------------------------------------
// Graceful shutdown
// ---------------------------------------------------------------------------

function killChild(label) {
  const child = children.get(label);
  if (!child) return;

  log("INFO", `Stopping ${label} (pid=${child.pid})`);

  try {
    if (process.platform === "win32") {
      // On Windows, use taskkill with /T to kill the entire process tree
      try {
        execSync(`taskkill /PID ${child.pid} /T /F`, {
          timeout: 5000,
          windowsHide: true,
          stdio: "ignore",
        });
      } catch {
        // Process may have already exited
      }
    } else {
      const processGroup = -child.pid;
      try {
        process.kill(processGroup, "SIGTERM");
        const forceKillTimer = setTimeout(() => {
          try { process.kill(processGroup, "SIGKILL"); } catch { /* already exited */ }
        }, 2000);
        forceKillTimer.unref?.();
      } catch {
        child.kill("SIGTERM");
      }
    }
  } catch (err) {
    log("WARN", `Error stopping ${label}:`, err.message);
  }

  children.delete(label);
}

function shutdownAll() {
  if (isQuitting) return;
  isQuitting = true;

  log("INFO", "Shutting down all child processes…");

  // Shutdown in reverse order: frontend first, then backend
  // (backend will stop its managed engine on shutdown via its own shutdown hook)
  killChild("frontend");
  killChild("backend");

  // Kill any remaining children
  for (const label of [...children.keys()]) {
    killChild(label);
  }

  log("INFO", "All child processes stopped.");
}

// ---------------------------------------------------------------------------
// Windows: splash and main
// ---------------------------------------------------------------------------

/** @type {BrowserWindow | null} */
let splashWindow = null;
/** @type {BrowserWindow | null} */
let mainWindow = null;

function createSplashWindow() {
  splashWindow = new BrowserWindow({
    width: 500,
    height: 350,
    frame: false,
    transparent: false,
    resizable: false,
    alwaysOnTop: true,
    show: false,
    backgroundColor: "#0a0a0a",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      nodeIntegration: false,
      contextIsolation: true,
    },
  });

  splashWindow.loadFile(path.join(__dirname, "splash.html"));
  splashWindow.once("ready-to-show", () => {
    splashWindow.show();
  });
}

function sendProgress(message, progress) {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.send("forge:startup-progress", { message, progress });
  }
}

function sendError(message) {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.send("forge:startup-error", { message });
  }
}

function createMainWindow(frontendPort) {
  const savedBounds = store.get("windowBounds", {
    x: undefined,
    y: undefined,
    width: 1400,
    height: 900,
  });
  const wasMaximized = store.get("isMaximized", false);

  mainWindow = new BrowserWindow({
    x: savedBounds.x,
    y: savedBounds.y,
    width: savedBounds.width || 1400,
    height: savedBounds.height || 900,
    minWidth: 800,
    minHeight: 600,
    show: false,
    title: "Forge",
    backgroundColor: "#0a0a0a",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      nodeIntegration: false,
      contextIsolation: true,
    },
  });

  // Persist window bounds on move/resize
  const saveBounds = () => {
    if (mainWindow && !mainWindow.isDestroyed() && !mainWindow.isMaximized()) {
      store.set("windowBounds", mainWindow.getBounds());
    }
  };
  mainWindow.on("resize", saveBounds);
  mainWindow.on("move", saveBounds);
  mainWindow.on("maximize", () => store.set("isMaximized", true));
  mainWindow.on("unmaximize", () => store.set("isMaximized", false));

  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  // Load workspace URL
  mainWindow.loadURL(`http://${FRONTEND_HOST}:${frontendPort}/workspace`);

  mainWindow.once("ready-to-show", () => {
    // Close splash and show main window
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

// ---------------------------------------------------------------------------
// IPC handlers
// ---------------------------------------------------------------------------

function registerIpcHandlers() {
  ipcMain.handle("forge:get-version", () => {
    return app.getVersion();
  });

  ipcMain.handle("forge:get-update-status", () => {
    // Placeholder for Phase 9 auto-updater
    return { status: "up-to-date", version: app.getVersion() };
  });

  ipcMain.handle("forge:select-directory", async (event) => {
    let origin;
    try {
      origin = new URL(event.senderFrame.url).origin;
    } catch {
      throw new Error("forbidden");
    }
    if (
      !mainWindow ||
      event.senderFrame !== mainWindow.webContents.mainFrame ||
      origin !== `http://${FRONTEND_HOST}:${desktopFrontendPort}`
    ) {
      throw new Error("forbidden");
    }

    const result = await dialog.showOpenDialog(mainWindow || undefined, {
      properties: ["openDirectory", "createDirectory"],
      title: "Attach project directory",
    });
    if (result.canceled || !result.filePaths?.length) {
      return null;
    }
    return result.filePaths[0];
  });
}

// ---------------------------------------------------------------------------
// Startup orchestration
// ---------------------------------------------------------------------------

async function startForge() {
  openLogStream();
  await loadStore();
  registerIpcHandlers();
  createSplashWindow();

  log("INFO", "Forge Desktop starting…");
  log("INFO", `Repo root: ${REPO_ROOT}`);
  log("INFO", `Platform: ${process.platform} ${process.arch}`);

  // --- 1. Start backend ---------------------------------------------------
  sendProgress("Starting backend…", 10);

  const actualBackendPort = FIXED_PORTS
    ? BACKEND_PORT
    : await findAvailablePort(BACKEND_PORT);
  log("INFO", `Backend port: ${actualBackendPort}${FIXED_PORTS ? " (fixed)" : ""}`);

  const actualEnginePort = FIXED_PORTS
    ? ENGINE_PORT
    : await findAvailablePort(ENGINE_PORT);
  log("INFO", `Engine port: ${actualEnginePort}${FIXED_PORTS ? " (fixed)" : ""}`);

  const python = findPython();
  log("INFO", `Using Python: ${python}`);

  const backendEnvVars = desktopEnv();
  backendEnvVars.JULIA_OPENCODE_PORT = String(actualEnginePort);
  spawnChild(
    "backend",
    python,
    ["-m", "uvicorn", "harness.fora.backend.main:app", "--host", BACKEND_HOST, "--port", String(actualBackendPort)],
    { cwd: REPO_ROOT, env: backendEnvVars }
  );

  // --- 2. Start frontend ---------------------------------------------------
  sendProgress("Starting frontend…", 25);

  const actualFrontendPort = FIXED_PORTS
    ? FRONTEND_PORT
    : await findAvailablePort(FRONTEND_PORT);
  log("INFO", `Frontend port: ${actualFrontendPort}${FIXED_PORTS ? " (fixed)" : ""}`);
  desktopFrontendPort = actualFrontendPort;

  const npm = resolveExe("npm");
  const feEnv = frontendEnv(actualFrontendPort);
  // Update frontend env to point to the actual backend port
  feEnv.NEXT_PUBLIC_API_BASE_URL = `http://${BACKEND_HOST}:${actualBackendPort}`;
  feEnv.NEXT_PUBLIC_API_URL = `http://${BACKEND_HOST}:${actualBackendPort}`;
  feEnv.NEXT_PUBLIC_WS_URL = `ws://${BACKEND_HOST}:${actualBackendPort}`;
  feEnv.NEXT_PUBLIC_OPENCODE_URL = `http://${BACKEND_HOST}:${actualBackendPort}/api/runtime/opencode`;
  feEnv.PORT = String(actualFrontendPort);

  spawnChild(
    "frontend",
    npm,
    ["run", "dev", "--", "--hostname", FRONTEND_HOST, "--port", String(actualFrontendPort)],
    { cwd: FRONTEND_DIR, env: feEnv }
  );

  // --- 3. Wait for backend health ------------------------------------------
  sendProgress("Waiting for backend…", 40);
  log("INFO", "Polling backend health…");

  const backendHealthy = await waitForHealth(
    `http://${BACKEND_HOST}:${actualBackendPort}/health`,
    HEALTH_TIMEOUT_MS
  );

  if (!backendHealthy) {
    log("ERROR", "Backend failed to start within timeout");
    sendError("Backend failed to start. Check logs at ~/.forge/logs/");
    await dialog.showMessageBox({
      type: "error",
      title: "Forge — Startup Error",
      message: "Backend failed to start",
      detail:
        `The Forge backend did not become healthy within ${HEALTH_TIMEOUT_MS / 1000} seconds.\n\n` +
        `Check the log file at:\n${path.join(LOG_DIR, "electron-main.log")}`,
      buttons: ["Quit"],
    });
    app.quit();
    return;
  }

  log("INFO", "Backend is healthy.");
  sendProgress("Backend ready. Waiting for frontend…", 65);

  // --- 4. Wait for frontend health -----------------------------------------
  log("INFO", "Polling frontend health…");

  const frontendHealthy = await waitForHealth(
    `http://${FRONTEND_HOST}:${actualFrontendPort}`,
    FRONTEND_TIMEOUT_MS
  );

  if (!frontendHealthy) {
    log("ERROR", "Frontend failed to start within timeout");
    sendError("Frontend failed to start. Check logs at ~/.forge/logs/");
    await dialog.showMessageBox({
      type: "error",
      title: "Forge — Startup Error",
      message: "Frontend failed to start",
      detail:
        `The Forge frontend did not respond within ${FRONTEND_TIMEOUT_MS / 1000} seconds.\n\n` +
        `Check the log file at:\n${path.join(LOG_DIR, "electron-main.log")}`,
      buttons: ["Quit"],
    });
    app.quit();
    return;
  }

  log("INFO", "Frontend is healthy.");
  sendProgress("Almost ready…", 90);

  // --- 5. Open main window -------------------------------------------------
  sendProgress("Opening workspace…", 95);
  createMainWindow(actualFrontendPort);
  log("INFO", "Forge Desktop is ready.");
}

// ---------------------------------------------------------------------------
// App lifecycle
// ---------------------------------------------------------------------------

// Single instance lock — prevent multiple Forge windows
const gotTheLock = app.requestSingleInstanceLock();

if (!gotTheLock) {
  // Another instance is already running — quit this one
  app.quit();
} else {
  app.on("second-instance", () => {
    // Someone tried to launch a second instance — focus the existing window
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(startForge).catch((err) => {
    log("ERROR", "startup failed", err);
    dialog.showErrorBox("Forge — Startup Error", String(err?.stack || err));
    app.quit();
  });

  app.on("window-all-closed", () => {
    // On all platforms, quit when all windows are closed.
    // (macOS dock persistence is not desired for Forge desktop.)
    app.quit();
  });

  app.on("before-quit", () => {
    shutdownAll();
  });

  // Ensure cleanup on unexpected termination
  process.on("SIGTERM", () => {
    shutdownAll();
    app.quit();
  });

  process.on("SIGINT", () => {
    shutdownAll();
    app.quit();
  });
}
