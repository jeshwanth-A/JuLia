import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const requiredFiles = [
  "apps/desktop/main.js",
  "apps/desktop/process-runner.js",
  "apps/desktop/preload.js",
  "apps/desktop/splash.html",
  "apps/frontend/src/app/page.tsx",
  "apps/backend/app/main.py",
  "apps/engine/server.ts",
  "README.md",
  "LICENSE"
];

for (const relativePath of requiredFiles) {
  const fullPath = path.join(root, relativePath);
  if (!existsSync(fullPath)) {
    throw new Error(`Missing required file: ${relativePath}`);
  }
}

const main = readFileSync(path.join(root, "apps/desktop/main.js"), "utf8");
const requiredMainMarkers = [
  "requestSingleInstanceLock",
  "createSplashWindow",
  "waitForHttp",
  "findAvailablePort",
  "electron-store",
  "taskkill.exe",
  "process.kill(-child.pid",
  "process-runner.js",
  "NEXT_PUBLIC_BACKEND_PORT",
  "uvicorn",
  "bun"
];

for (const marker of requiredMainMarkers) {
  if (!main.includes(marker)) {
    throw new Error(`Desktop orchestrator is missing marker: ${marker}`);
  }
}

const backend = readFileSync(path.join(root, "apps/backend/app/main.py"), "utf8");
if (!backend.includes('@app.get("/health")') || !backend.includes('{"status": "healthy"}')) {
  throw new Error("Backend health route does not match the required contract.");
}

const frontend = readFileSync(path.join(root, "apps/frontend/src/app/page.tsx"), "utf8");
if (!frontend.includes("Your App Workspace Loaded Successfully") || !frontend.includes("NEXT_PUBLIC_BACKEND_PORT")) {
  throw new Error("Frontend workspace page does not display the required success text and backend port.");
}

console.log("QuickMon template structure verified.");
