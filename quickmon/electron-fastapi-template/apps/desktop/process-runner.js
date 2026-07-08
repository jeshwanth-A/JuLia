const { execFileSync } = require("child_process");
const spawn = require("cross-spawn");

const SHUTDOWN_TIMEOUT_MS = 5000;
const WATCHDOG_INTERVAL_MS = 1000;
const managedPort = process.env.QUICKMON_MANAGED_PORT;

const [, , parentPidText, label, command, ...commandArgs] = process.argv;
const parentPid = Number(parentPidText);

if (!parentPid || !label || !command) {
  console.error("Usage: node process-runner.js <parent-pid> <label> <command> [...args]");
  process.exit(2);
}

let child = null;
let shutdownStarted = false;

function isProcessAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return error.code === "EPERM";
  }
}

function sleepSync(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    // Synchronous busy wait — intentional for shutdown-path timing.
  }
}

function killChildTreeSync(reason) {
  if (shutdownStarted || !child || !child.pid) {
    return;
  }

  shutdownStarted = true;
  console.error(`[quickmon-runner:${label}] stopping child tree (${reason}) pid=${child.pid}`);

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

    // Allow a brief moment for process tree teardown before port scan.
    sleepSync(300);

    killManagedPortListenersSync();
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

function killManagedPortListenersSync() {
  if (!managedPort || !/^\d+$/.test(managedPort)) {
    return;
  }

  const killCommand = [
    `$connections = Get-NetTCPConnection -LocalPort ${managedPort} -State Listen -ErrorAction SilentlyContinue`,
    "if ($connections) { $connections | Where-Object { $_.OwningProcess -gt 0 } | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } }"
  ].join("; ");

  // Attempt twice with a brief gap to catch processes that respawn or release slowly.
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      execFileSync(
        "powershell.exe",
        ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", killCommand],
        {
          stdio: "ignore",
          windowsHide: true,
          timeout: SHUTDOWN_TIMEOUT_MS
        }
      );
    } catch {
      // Best-effort fallback for wrapper processes that escaped taskkill.
    }

    if (attempt === 0) {
      sleepSync(200);
    }
  }
}

child = spawn(command, commandArgs, {
  cwd: process.cwd(),
  env: process.env,
  stdio: ["ignore", "pipe", "pipe"],
  windowsHide: true,
  detached: process.platform !== "win32"
});

child.stdout?.pipe(process.stdout);
child.stderr?.pipe(process.stderr);

const parentWatchdog = setInterval(() => {
  if (!isProcessAlive(parentPid)) {
    killChildTreeSync("parent exited");
    process.exit(0);
  }
}, WATCHDOG_INTERVAL_MS);

child.on("error", (error) => {
  console.error(`[quickmon-runner:${label}] child error: ${error.message}`);
});

child.on("exit", (code, signal) => {
  clearInterval(parentWatchdog);
  process.exit(code ?? (signal ? 1 : 0));
});

process.on("SIGINT", () => {
  killChildTreeSync("SIGINT");
  process.exit(0);
});

process.on("SIGTERM", () => {
  killChildTreeSync("SIGTERM");
  process.exit(0);
});

process.on("exit", () => {
  killChildTreeSync("runner exit");
});
