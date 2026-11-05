import fs from "node:fs";

import { chromium, defineConfig, devices } from "@playwright/test";

// Use the Playwright-managed Chromium when it is installed. Otherwise (sandboxes with a preinstalled browser at a
// different revision) fall back to PW_CHROMIUM_PATH, or /opt/pw-browsers/chromium when that file exists.
function resolveChromiumPath(): string | undefined {
  const explicit = process.env.PW_CHROMIUM_PATH?.trim();
  if (explicit) return explicit;
  try {
    if (fs.existsSync(chromium.executablePath())) return undefined;
  } catch {
    // fall through to the fallback path
  }
  const fallback = "/opt/pw-browsers/chromium";
  return fs.existsSync(fallback) ? fallback : undefined;
}
const CHROMIUM_PATH = resolveChromiumPath();

// Ports are overridable (E2E_APP_PORT / E2E_MOCK_PORT) so a run can sit beside another one; defaults unchanged.
const APP_PORT = Number(process.env.E2E_APP_PORT ?? 3100);
const MOCK_PORT = Number(process.env.E2E_MOCK_PORT ?? 4100);
const APP_URL = `http://127.0.0.1:${APP_PORT}`;
const API_URL = `http://127.0.0.1:${MOCK_PORT}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: {
    timeout: 10_000,
  },
  reporter: [
    ["list"],
    ["html", { open: "never" }],
  ],
  outputDir: "test-results",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: APP_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    headless: true,
    ...(CHROMIUM_PATH ? { launchOptions: { executablePath: CHROMIUM_PATH } } : {}),
  },
  webServer: [
    {
      command: "node ./e2e/mock-server.mjs",
      cwd: __dirname,
      url: `${API_URL}/__mock/health`,
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        ...process.env,
        E2E_APP_URL: APP_URL,
        E2E_MOCK_PORT: String(MOCK_PORT),
      },
    },
    {
      command:
        APP_PORT === 3100 ? "npm run dev:e2e" : `npx next dev --hostname 127.0.0.1 --port ${APP_PORT}`,
      cwd: __dirname,
      url: `${APP_URL}/login`,
      reuseExistingServer: process.env.E2E_REUSE_SERVER === "1",
      timeout: 120_000,
      env: {
        ...process.env,
        NEXT_TELEMETRY_DISABLED: "1",
        NEXT_PUBLIC_API_BASE_URL: API_URL,
        NEXT_PUBLIC_API_URL: API_URL,
        NEXT_PUBLIC_WS_URL: API_URL,
        JULIA_INTERNAL_API_BASE_URL: API_URL,
        NEXT_PUBLIC_OPENCODE_URL: `${API_URL}/api/runtime/opencode`,
        NEXT_PUBLIC_JULIA_DEV_MODE: "false",
        NEXT_PUBLIC_GOOGLE_OAUTH_ENABLED: "true",
      },
    },
  ],
});
