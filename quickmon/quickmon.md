Here is the exact content for your `quickmon.md` file. You can copy this entire block, save it as `quickmon.md` in your workspace, and hand it directly to Codex. It gives Codex full context of the mission, explicit technical constraints, code extraction rules, and the automation scripts it needs to build for you.

---

```markdown
# QUICKMON: Side-Car Revenue Generation Engine
# Objective: Isolate Electron Full-Stack Shell into a Standalone Premium Boilerplate

## 1. High-Level Context
We are extracting the highly complex, verified cross-platform Electron process orchestration mechanics from our core repository into a separate, clean, production-grade commercial template.
- Target Product Name: "Local AI Desktop App Boilerplate — Electron + FastAPI + Next.js + Bun"
- Value Proposition: Eliminates the nightmare of multi-process lifecycle management, dynamic port conflicts, and background zombie processes when pairing Node/Electron with a Python backend stack.
- Operating Rule: DO NOT touch, delete, or alter any core logic inside the main application repository. This is a surgical extraction/clone operation into a completely independent directory.

---

## 2. Directory Structure of the Target Boilerplate
Create a clean monorepo topology inside the new folder (`../electron-fastapi-template`):

electron-fastapi-template/
├── apps/
│   ├── desktop/      # Isolate main.js process runner here
│   ├── frontend/     # Barebones Next.js boilerplate
│   └── backend/      # Barebones FastAPI async core
├── package.json      # Root monorepo workspace configuration
└── README.md         # High-signal developer documentation

```

## 3. Strict Code Extraction & Retain Rules (Target: `apps/desktop/main.js`)

When refactoring the core process orchestrator, you must preserve these 6 architectural pillars from the Phase 6 desktop pass:

1. **Single-Instance Lock**: Prevent multi-instance execution from colliding over local loopback ports.
2. **Custom Splash Screen**: Maintain the asset pipeline state window that displays before the primary `BrowserWindow` mounts.
3. **Asynchronous Health Polling**: Retain the fetch loop that tests the local backend with safety timeouts to smoothly handle cold compilation boot spikes from Next.js or FastAPI.
4. **Dynamic Port Conflict Resolution**: Retain the automated port scan mapping. If a default local port is blocked, dynamically discover, reassign, and pass the next open fallback port to child runtime environments.
5. **Window State Persistence**: Integrate `electron-store` to cache and restore exact user window dimensions across launches.
6. **Cross-Platform Tree-Kill Shutdown**: Retain the complete process tree teardown listening to `before-quit`. Ensure that killing the root parent cleanly terminates all underlying FastAPI workers, Next.js threads, and Bun engines across Windows, macOS, and Linux to prevent un-killable zombie background leaks.

## 4. Stub and Scaffolding Requirements

Strip out every trace of custom internal agent loop structures, database schemas, custom prompt context tools, and specialized UI layouts. Replace them with pristine, lightweight configurations:

* **Frontend (`apps/frontend/`)**: A clean, single-page Next.js structure. The UI should display a clean workspace view that reads: *"Your App Workspace Loaded Successfully"* and displays the current dynamically allocated backend port.
* **Backend (`apps/backend/`)**: A simple asynchronous FastAPI application exposed with an automated CORS configuration and a single root health check route: `GET /health -> {"status": "healthy"}`.

---

## 5. TASK 1: Run the Structural Extraction Pipeline

Codex: Execute the generation of this monorepo right now.

1. Build the root workspace setup and dependency configuration.
2. Output the highly robust, streamlined `main.js` script containing the 6 execution pillars.
3. Write the core file structures for the stubbed frontend and backend.
4. Generate a comprehensive `README.md` that acts as the commercial face of the product. It must detail exactly how the process lifecycle functions line-by-line, how to initialize dependencies, and where a developer drops their code.

---



