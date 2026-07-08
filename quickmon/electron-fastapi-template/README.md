# Local AI Desktop App Boilerplate

Electron + FastAPI + Next.js + Bun, packaged as a clean commercial starter for teams that need a local desktop app without fragile process orchestration.

This template extracts the hard part: a desktop shell that owns a Python API, a Next.js workspace, and an optional Bun sidecar without port collisions or orphaned background processes. The app code is intentionally empty and product-neutral, so you can drop in your own backend routes, frontend screens, and local workers.

## What You Get

- Electron main process with single-instance protection.
- Custom splash screen while local services warm up.
- Dynamic loopback port scanning for backend, frontend, and Bun sidecar.
- Health polling with cold-start timeouts for FastAPI and Next.js.
- Window bounds and maximized-state persistence through `electron-store`.
- Cross-platform process tree shutdown on Windows, macOS, and Linux.
- Per-service watchdog runner so backend/frontend/Bun children stop even if the Electron parent is interrupted from the terminal.
- Bare FastAPI backend with CORS and `GET /health`.
- Bare Next.js workspace that displays the dynamically assigned backend port.
- Optional Bun sidecar scaffold with its own `/health` route.

## Repository Layout

```text
electron-fastapi-template/
├── apps/
│   ├── desktop/      # Electron main process, preload bridge, splash screen
│   ├── frontend/     # Next.js single-page workspace
│   ├── backend/      # FastAPI async backend
│   └── engine/       # Optional Bun sidecar process
├── scripts/
│   └── verify-template.mjs
├── package.json
└── README.md
```

## Requirements

- Node.js 20.11 or newer.
- npm 10 or newer.
- Python 3.11 or newer.
- Bun 1.1 or newer, optional. If Bun is not installed, the desktop shell skips the sidecar and still runs the FastAPI + Next.js stack.

## Install

From this template root:

```bash
npm install
python -m venv apps/backend/.venv
apps/backend/.venv/Scripts/python -m pip install -r apps/backend/requirements.txt
```

On macOS or Linux, activate the backend environment with:

```bash
python -m venv apps/backend/.venv
source apps/backend/.venv/bin/activate
python -m pip install -r apps/backend/requirements.txt
```

If you prefer not to activate a virtual environment, install the backend requirements into whichever Python appears first on `PATH`. The Electron shell calls `python -m uvicorn` or `python3 -m uvicorn`.

## Run The Desktop App

```bash
npm run desktop
```

The shell opens a splash screen, starts the local services, waits for health, then opens the Next.js workspace. The first screen should read:

```text
Your App Workspace Loaded Successfully
```

It also shows the current backend port that Electron discovered at launch.

## Development Commands

```bash
npm run desktop       # Start Electron and all managed services
npm run frontend:dev  # Run only the Next.js frontend
npm run engine:dev    # Run only the Bun sidecar
npm run verify        # Static structure and pillar check
npm run check         # Structure check plus frontend type check
```

Backend-only development:

```bash
cd apps/backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Environment Controls

| Variable | Default | Purpose |
| --- | --- | --- |
| `QUICKMON_BACKEND_PORT` | `8000` | Preferred FastAPI port before fallback scanning. |
| `QUICKMON_FRONTEND_PORT` | `3000` | Preferred Next.js port before fallback scanning. |
| `QUICKMON_ENGINE_PORT` | `4096` | Preferred Bun sidecar port before fallback scanning. |
| `QUICKMON_ENABLE_BUN_ENGINE` | auto | Set `0` to skip the Bun sidecar even when Bun is installed. |
| `APP_CORS_ORIGINS` | empty | Comma-separated explicit backend CORS origins. |
| `APP_CORS_ALLOW_LOCALHOST` | `1` | Allows localhost and 127.0.0.1 origins on any port. |

## How The Desktop Lifecycle Works

`apps/desktop/main.js` is the template's core asset.

1. Electron requests a single-instance lock before doing any work. A second launch focuses the existing main window instead of starting another backend or claiming the same ports.
2. The splash window loads immediately through `createSplashWindow()`. It receives startup progress over the preload IPC bridge while services boot.
3. `resolveRuntimePorts()` calls `findAvailablePort()` for each preferred port. If `8000`, `3000`, or `4096` is occupied, Electron scans the next 100 ports and records the first free fallback.
4. `spawnManagedProcess()` starts a tiny `apps/desktop/process-runner.js` watchdog for each managed service. The runner starts FastAPI with `python -m uvicorn`, the optional Bun sidecar with `bun server.ts` directly, or the Next.js CLI directly through Node. Every runner process is registered in the `children` map.
5. Electron passes the resolved backend port into the frontend as `NEXT_PUBLIC_BACKEND_PORT` and `NEXT_PUBLIC_API_BASE_URL`, so the rendered workspace always reflects the actual runtime.
6. `waitForHttp()` polls `/health` for FastAPI, `/health` for the Bun sidecar when enabled, and `/` for Next.js. The timeouts are intentionally generous because Python imports and first Next.js compilation can be slow on cold machines.
7. Once health checks pass, `createMainWindow()` restores the last saved window bounds from `electron-store`, loads the local frontend URL, closes the splash, and focuses the app.
8. If the backend or frontend exits unexpectedly outside a controlled shutdown, Electron shows a relaunch-or-quit dialog.
9. Each watchdog checks the Electron parent PID once per second. If the parent disappears because of a hard terminal interrupt, the runner kills its own child tree before exiting; on Windows it also clears any listener still bound to that service's managed port.
10. On `before-quit`, `shutdownAll()` tears down children in reverse start order.
11. Windows shutdown uses `taskkill.exe /PID <pid> /T /F`, which terminates the full process tree under npm, Python, and Bun wrappers.
12. macOS and Linux start child processes in their own process group. Shutdown sends `SIGTERM` to the negative process-group id, waits briefly, then escalates to `SIGKILL` if needed.
13. The result is one owner for local lifecycle: no duplicate app instances, no accidental port collisions, and no leftover FastAPI, Next.js, or Bun background processes after the window closes or the parent process is interrupted.

## Where To Drop Your Code

- Add API routers, services, and application state under `apps/backend/app/`.
- Replace the single-page workspace under `apps/frontend/src/app/`.
- Add local model runners, queues, file watchers, or other TypeScript sidecars under `apps/engine/`.
- Keep desktop lifecycle changes in `apps/desktop/main.js`; it should remain the only process owner.

## Production Notes

- Keep the Electron main process small and operational. Product logic belongs in the backend, frontend, or sidecar.
- Do not let the frontend spawn local processes directly. Route all desktop lifecycle through Electron.
- Keep `/health` fast and dependency-light. Health checks should prove the process is alive without blocking on slow external systems.
- When you add a new managed process, register it through `spawnManagedProcess()` and include it in the health sequence.
- If your product needs installers, add `electron-builder` packaging config after you settle app icons, signing identity, and update strategy.
