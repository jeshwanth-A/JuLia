# Forge Desktop Distribution Plan

Status: execution-ready
Date: 2026-05-17
Purpose: Ship Forge as a local-first Electron desktop app with zero cloud dependencies.
Continues from: Phase 31 of `extra/docs/theplan.md`
Primary implementation model: Codex
Architecture model: Opus 4.6
Visual direction model: Gemini 3.1 Pro

---

## 0. Doctrine

Forge ships as a downloadable desktop application. The codebase remains unified: one repo, three deployment environments, and four local development runtime views.

```text
dev        -> browser-based development, everything enabled, mock auth
forge      -> browser-based self-development mode for improving Forge/Forgefora with Forge
production -> local production-preview view in dev; deployed production still uses production guardrails
desktop    -> desktop browser preview or Electron desktop app, SQLite persistence, no auth, no cloud
```

Desktop mode is a strict subset of dev mode. No code is deleted. Cloud features (auth, billing, admin, seller, marketplace) remain in the codebase but do not load when `JULIA_ENV=desktop`.

Forge mode is not a fourth shipped customer product. It is a developer runtime view and backend env (`JULIA_ENV=forge` / `JULIA_FORGE_SELF_DEV_MODE=1`) for recursive product development: Forge should understand it is helping build Forge/Forgefora, should point itself at `GLANCE.md` and `AGENTS.md` before meaningful edits, and should keep project truth updated when behavior changes.

The Electron app bundles three processes:
- Python backend (FastAPI via PyInstaller) on `:8000`
- OpenCode engine (Bun) on `:4096`
- Next.js frontend on `:3000`

User data persists in SQLite at `~/.forge/data/forge.db`. No accounts, no login, no cloud. The user IS the machine owner.

Development workflow:
- Develop in browser (dev mode) — all features available
- Preview desktop experience by running `JULIA_ENV=desktop` in browser
- Ship to users: `git push` + tag release → CI builds Electron → users auto-update

---

## 1. Key decisions

### 1.1 Environment modes and development views

```text
JULIA_ENV not set or "dev"      -> full dev mode (browser)
JULIA_ENV = "forge"             -> self-development mode (browser)
JULIA_ENV = "production-preview" -> local production-preview mode (browser)
JULIA_ENV = "desktop"           -> desktop browser preview or Electron production (local-only, no cloud)
JULIA_ENV = "production"        -> web production (Supabase/Stripe, future)
```

`is_desktop_mode()` returns true when `JULIA_ENV=desktop`. This is distinct from `is_production_mode()` which requires Supabase/Stripe/SMTP. Desktop mode requires NONE of those.

Frontend dev builds also expose `NEXT_PUBLIC_FORGE_RUNTIME_MODE` with the same four view labels (`dev`, `forge`, `production`, `desktop`) plus `NEXT_PUBLIC_FORGE_MODE_SWITCHER=true`. The switcher is a local development preview surface, not a production feature. Actual Electron desktop builds set `NEXT_PUBLIC_FORGE_RUNTIME_MODE=desktop` and `NEXT_PUBLIC_FORGE_MODE_SWITCHER=false`.

### 1.2 What loads in desktop mode

| Feature | Dev | Desktop | Production |
|---|---|---|---|
| Workspace, chat, projects | ✅ | ✅ | ✅ |
| Agents (Single/Multi/Super) | ✅ | ✅ | ✅ |
| All built-in tools | ✅ | ✅ | ✅ |
| Dynamic tool CRUD | ✅ | ✅ | ✅ |
| Memory system | ✅ | ✅ | ✅ |
| Nonstop mode | ✅ | ✅ | ✅ |
| Execution sandbox | ✅ (trusted dev) | ✅ (always on) | ❌ (disabled) |
| OpenCode engine | ✅ (auto-start) | ✅ (auto-start) | ❌ (manual) |
| Settings/preferences | ✅ | ✅ | ✅ |
| Auth routes (login/signup) | ✅ (mock) | ❌ (not mounted) | ✅ (Supabase) |
| Billing/Stripe | ✅ (degraded) | ❌ (not mounted) | ✅ |
| Seller dashboard | ✅ | ❌ (not mounted) | ✅ |
| Admin panel | ✅ | ❌ (not mounted) | ✅ |
| External connectors | ✅ | ❌ (not mounted) | ✅ |
| Marketplace | ✅ | ❌ (not mounted) | ✅ |
| SMTP/email | ✅ (no-op) | ❌ (not needed) | ✅ |

### 1.3 Persistence

```text
dev        → SQLite (default) or in-memory (opt-in)
desktop    → SQLite (always)
production → Supabase (required)
```

SQLite path: `~/.forge/data/forge.db`

### 1.4 Auth in desktop

No auth. A single local owner user is auto-created on first boot:

```text
id: "local-owner"
email: "owner@forge.local"
name: "Forge User"
roles: ["admin", "buyer"]
is_admin: true
```

No login page. No session tokens. No cookies. The app opens straight to `/workspace`.

### 1.5 Execution

Desktop mode always enables trusted execution:
- `JULIA_TRUSTED_DEV_EXECUTION=1` set by Electron main process
- Sandbox filesystem guards still active
- Process execution still blocked in sandbox
- Network access controlled per-tool

### 1.6 Engine

Desktop mode always auto-starts the OpenCode engine:
- `JULIA_AUTOSTART_OPENCODE=true` set by Electron main process
- Bun binary bundled with the app
- Engine directory bundled with the app

---

## 2. Phase plan

### Phase 0 — Desktop distribution baseline

**Goal:** Establish what exists, what needs to change, and verify Phase 31 completion.

**Includes:**
- Verify backend boots and frontend loads on dev mode.
- Audit all `is_production_mode()` call sites and document behavior.
- Audit all `dev_bypass` call sites and document behavior.
- Audit persistence_service.py interface — list all public methods that SQLite must implement.
- Audit all environment variables that affect dev vs production behavior.
- Identify exact files that will change in each subsequent phase.
- Verify engine auto-start works in dev mode.

**Excludes:**
- No code changes.
- No architecture decisions.

**Depends on:** Phase 31 of theplan.md (complete).

**Produces:**
- `extra/reports/forge-desktop-phase-00-baseline.md`
- File change manifest for phases 1-12.
- Persistence interface method inventory.

**Done when:**
- Every dev-vs-production behavioral difference is documented.
- Every persistence method that needs SQLite implementation is listed.
- The file change manifest covers all subsequent phases.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 1 — Desktop mode and SQLite persistence contract

**Goal:** Define the complete architecture for desktop mode and SQLite storage before implementation.

**Includes:**
- `JULIA_ENV=desktop` semantics and `is_desktop_mode()` function spec.
- Route gating contract: which routers mount in which mode.
- Local owner user contract: shape, auto-creation, how `current_user` is resolved.
- SQLite schema design:
  - `projects` table (id, title, settings_json, created_at, updated_at)
  - `sessions` table (id, project_id, title, metadata_json, created_at)
  - `messages` table (id, session_id, role, content, tool_calls_json, action_truth_json, created_at)
  - `files` table (id, project_id, name, content_blob, metadata_json, created_at)
  - `tools` table (id, project_id, name, schema_json, handler_code, test_status, created_at)
  - `memories` table (id, scope, project_id, content, tags_json, created_at)
  - `settings` table (id, user_id, payload_json, updated_at)
  - `execution_records` table (id, tool_id, input_json, output_json, status, duration_ms, created_at)
  - `work_items` table (id, project_id, type, status, payload_json, created_at)
- SQLite migration strategy: version table + sequential migration scripts.
- Interface compatibility contract: SQLite adapter implements same methods as existing persistence.
- File storage decision: large files as blobs in DB vs files on disk with DB reference.
- CORS behavior in desktop mode.
- Engine auto-start behavior in desktop mode.
- Execution profile behavior in desktop mode.

**Excludes:**
- No implementation.
- No Electron architecture.
- No UI changes.

**Depends on:** Phase 0.

**Produces:**
- `extra/docs/forge-desktop-mode-contract.md`
- SQLite schema DDL.
- Persistence adapter interface checklist.

**Done when:**
- Codex can implement SQLite and desktop mode without making architecture decisions.
- Every table, column, index, and migration strategy is specified.
- Route gating rules are explicit for every router in main.py.

**Execution:** Serial.

**Model:** Opus 4.6.

---

### Phase 2 — SQLite persistence implementation

**Goal:** Build a SQLite persistence backend that works in both dev and desktop modes.

**Includes:**
- SQLite adapter implementing the persistence interface from Phase 1 contract.
- Database file creation at `~/.forge/data/forge.db`.
- Schema initialization on first boot (CREATE TABLE IF NOT EXISTS).
- Version tracking table for migrations.
- All CRUD operations for: projects, sessions, messages, files, tools, memories, settings, execution records, work items.
- Connection management: single writer, WAL mode for concurrent reads.
- Transaction safety for multi-step operations.
- `JULIA_PERSISTENCE_MODE=sqlite` environment flag.
- Integration with existing PersistenceService as a new backend option.
- Unit tests for every persistence method against SQLite.
- Dev mode defaults to SQLite (replacing in-memory for durability).

**Excludes:**
- No desktop mode gating yet.
- No frontend changes.
- No Electron work.

**Depends on:** Phase 1.

**Produces:**
- `dev/backend/services/stores/sqlite_store.py` (or similar).
- Schema migration files.
- SQLite persistence tests.
- Updated PersistenceService with SQLite backend selection.

**Done when:**
- Backend boots with `JULIA_PERSISTENCE_MODE=sqlite`.
- All existing dev-mode operations (create project, send message, save file, create tool, store memory) work against SQLite.
- Data survives backend restart.
- Unit tests pass for all persistence methods.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 3 — Desktop backend mode implementation

**Goal:** Make the backend work in desktop mode — gated routes, local owner, always-on execution and engine.

**Includes:**
- Add `is_desktop_mode()` to `auth_service.py`: returns true when `JULIA_ENV=desktop`.
- Add `JULIA_AUTH_MODE=none` — returns local owner user for all requests, no session management.
- Gate cloud-only routers in `main.py`:
  ```python
  if not is_desktop_mode():
      app.include_router(auth_router)
      app.include_router(billing_router)
      app.include_router(billing_webhook_router)
      app.include_router(seller_router)
      app.include_router(admin_router)
      app.include_router(connectors_router)
      app.include_router(account_router)
  ```
- Modify `should_autostart_opencode()` to return true in desktop mode.
- Modify execution profile to return enabled in desktop mode.
- Simplify CORS for desktop mode: allow all localhost origins.
- Ensure `validate_auth_guardrails()` passes in desktop mode.
- Desktop mode defaults: `JULIA_PERSISTENCE_MODE=sqlite`, `JULIA_TRUSTED_DEV_EXECUTION=1`.
- Health endpoint works in desktop mode.
- Backend tests for desktop mode boot and route availability.

**Excludes:**
- No frontend changes.
- No Electron work.
- No changes to existing dev or production behavior.

**Depends on:** Phase 2.

**Produces:**
- Updated `auth_service.py` with `is_desktop_mode()` and `JULIA_AUTH_MODE=none`.
- Updated `main.py` with conditional router mounting.
- Updated `opencode_engine_service.py` for desktop auto-start.
- Updated `sandbox.py` for desktop execution profile.
- Backend tests for desktop mode.

**Done when:**
- Backend boots with `JULIA_ENV=desktop` without errors.
- No auth routes are accessible.
- All workspace routes work with the local owner user.
- Engine auto-starts.
- Execution is enabled.
- SQLite persistence is active.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 4 — Desktop frontend adaptations

**Goal:** Make the frontend work in desktop mode — skip login, hide cloud UI, direct to workspace.

**Includes:**
- Add `NEXT_PUBLIC_JULIA_DESKTOP_MODE` environment variable.
- Modify `middleware.ts`: skip auth redirect in desktop mode, always pass through to `/workspace`.
- Modify root `page.tsx`: redirect to `/workspace` immediately in desktop mode.
- Hide login/signup UI components when in desktop mode.
- Hide billing/payment-related UI elements.
- Hide seller dashboard navigation.
- Hide admin panel navigation.
- Hide marketplace navigation (for now).
- Modify `api.ts`: skip dev bypass cookie logic in desktop mode, use simple auth-free requests.
- Modify WebSocket connection: no auth token needed in desktop mode.
- Frontend tests for desktop mode rendering.

**Excludes:**
- No new UI features.
- No visual redesign.
- No Electron-specific code.

**Depends on:** Phase 3.

**Produces:**
- Updated `middleware.ts` with desktop mode bypass.
- Updated `page.tsx` with desktop redirect.
- Updated `api.ts` with desktop auth handling.
- Conditional UI rendering for cloud-only features.
- Frontend tests.

**Done when:**
- Frontend loads in desktop mode without showing login.
- Workspace is immediately accessible.
- No billing/seller/admin/marketplace UI visible.
- WebSocket connects without auth.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 5 — Desktop mode browser gate

**Goal:** Prove desktop mode works end-to-end in a browser before touching Electron.

**Includes:**
- Boot backend with `JULIA_ENV=desktop`.
- Boot frontend with `NEXT_PUBLIC_JULIA_DESKTOP_MODE=true`.
- Verify: workspace loads without login.
- Verify: create project, send message, receive response.
- Verify: files persist across backend restart (SQLite).
- Verify: tool creation works with execution enabled.
- Verify: memory system works.
- Verify: engine auto-starts and model routing works.
- Verify: settings persist.
- Verify: no cloud routes accessible (404 for /api/auth/*, /api/billing/*, etc.).
- Browser proof with screenshots or Playwright.

**Excludes:**
- No Electron work.
- No packaging.
- No new features.

**Depends on:** Phase 4.

**Produces:**
- `extra/reports/forge-desktop-phase-05-browser-gate.md`
- Browser proof (screenshots or Playwright results).

**Done when:**
- A developer can run `JULIA_ENV=desktop` and use Forge in their browser exactly as a desktop user would — no login, persistent data, full workspace, working tools and agents.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 6 — Electron shell and process management

**Goal:** Create the Electron wrapper that spawns and manages all three processes.

**Includes:**
- Keep the local dev-mode runtime view contract stable: Dev, Forge, Production preview, and Desktop preview all run against the same frontend/backend source with different environment profiles.
- Keep actual Electron desktop locked to the Desktop view; the runtime view selector is a dev-only preview control, not shipped desktop UI.
- Create `apps/desktop/` directory in the monorepo.
- `apps/desktop/package.json` with Electron and electron-builder dependencies.
- `apps/desktop/main.js`:
  - Set environment variables for desktop mode.
  - Spawn Python backend as child process.
  - Spawn Bun engine as child process.
  - Spawn Next.js frontend as child process (or load built files).
  - Wait for health checks on `:8000` and `:4096`.
  - Create `BrowserWindow` pointing to `http://localhost:3000/workspace`.
  - Handle app lifecycle: ready, window-all-closed, before-quit.
  - Graceful shutdown: terminate children on quit.
  - Crash recovery: restart dead children or show error dialog.
  - Single instance lock (prevent duplicate app launches).
- `apps/desktop/preload.js`:
  - Disable `nodeIntegration`.
  - Enable `contextIsolation`.
  - Expose minimal IPC bridge for app version and update status.
- `apps/desktop/splash.html`:
  - Loading screen shown while services start.
  - "Starting Forge..." with progress indicators.
- Window state persistence (remember size and position).
- App icon placeholder.
- Test: `npx electron .` from `apps/desktop/` with raw source code.

**Excludes:**
- No PyInstaller bundling yet (uses raw source in this phase).
- No packaging/installer.
- No auto-updater.

**Depends on:** Phase 5.

**Produces:**
- `apps/desktop/main.js`
- `apps/desktop/preload.js`
- `apps/desktop/splash.html`
- `apps/desktop/package.json`
- `dev/scripts/dev.py` stack tasks for `dev`, `forge`, `production`, and `desktop` browser-preview modes.
- Frontend runtime-view selector for dev builds.
- Working Electron app that runs from source code.

**Done when:**
- `npx electron apps/desktop/` opens a native window showing the Forge workspace.
- Backend, engine, and frontend start automatically.
- Closing the window kills all child processes.
- Re-opening after close works cleanly.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 7 — Backend and engine bundling

**Goal:** Package the Python backend and Bun engine into standalone binaries.

**Includes:**
- PyInstaller spec file: `apps/desktop/forge-backend.spec`.
  - Entry point: uvicorn wrapper that starts the FastAPI app.
  - Hidden imports: all dynamically imported modules.
  - Data files: any non-Python files needed at runtime.
  - Output: `dist/forge-backend/` directory (not single file — easier to debug).
- Test PyInstaller bundle standalone:
  - Run `dist/forge-backend/forge-backend.exe`.
  - Verify `/health` responds.
  - Verify desktop mode works.
- Engine bundling:
  - Copy Bun binary from system into `dist/engine/bun.exe`.
  - Copy `engine/` source code into `dist/engine/`.
  - Verify `dist/engine/bun.exe run serve` starts the engine.
- Update `main.js` to spawn bundled binaries instead of raw source.
- Test: Electron app with bundled backend and engine.

**Excludes:**
- No frontend bundling yet.
- No installer/packaging.
- No cross-platform builds (Windows only for now).

**Depends on:** Phase 6.

**Produces:**
- `apps/desktop/forge-backend.spec` (PyInstaller config).
- `apps/desktop/scripts/build-backend.py` (build script).
- `apps/desktop/scripts/bundle-engine.py` (engine copy script).
- Bundled backend binary.
- Bundled engine binary + source.

**Done when:**
- Electron app runs with bundled Python backend and bundled Bun engine.
- No system Python or system Bun required.
- Health checks pass.
- Desktop mode works fully.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 8 — Frontend build and Electron packaging

**Goal:** Build the frontend for production and package everything into an installer.

**Includes:**
- Next.js standalone build configuration:
  - `output: 'standalone'` in `next.config.ts`.
  - Environment variables baked at build time:
    - `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000`
    - `NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8000`
    - `NEXT_PUBLIC_JULIA_DESKTOP_MODE=true`
    - `NEXT_PUBLIC_JULIA_DEV_MODE=false`
  - Test standalone build serves correctly.
- Update `main.js` to serve built frontend (no dev server in production).
- `apps/desktop/electron-builder.yml`:
  - `appId: com.forgefora.forge`
  - `productName: Forge`
  - Windows target: NSIS installer.
  - Mac target: DMG (configured but not built yet).
  - Extra resources: bundled backend, engine, frontend build.
  - Publish config: GitHub Releases.
- App icon: `.ico` (Windows) and `.icns` (Mac).
- Build the installer: `npx electron-builder --win`.
- Test: install from `ForgeSetup.exe`, launch, verify workspace works.

**Excludes:**
- No auto-updater yet.
- No CI/CD yet.
- No Mac build yet.
- No code signing yet.

**Depends on:** Phase 7.

**Produces:**
- Next.js standalone build configuration.
- `apps/desktop/electron-builder.yml`.
- `ForgeSetup-{version}.exe` installer.
- App icon files.

**Done when:**
- `ForgeSetup.exe` installs Forge on a Windows machine.
- Launching "Forge" from Start Menu opens the workspace.
- All features work: chat, tools, memory, files, agents.
- Data persists across app restarts.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 9 — Auto-updater implementation

**Goal:** Make the Electron app self-update from GitHub Releases.

**Includes:**
- Install `electron-updater` dependency.
- Add update logic to `main.js`:
  - Check for updates on app startup.
  - Check periodically (every 4 hours).
  - Show notification when update is available.
  - Download update in background.
  - Install on next app restart (or prompt user).
- IPC bridge in `preload.js` for update status:
  - `forge:update-available` event.
  - `forge:update-downloaded` event.
  - `forge:install-update` action.
- Simple update notification UI in the Electron window:
  - Banner or toast: "Update available — restart to install".
  - Manual "Check for updates" in app menu.
- Publish config in `electron-builder.yml` pointing to GitHub repo.
- Test: create a GitHub Release, verify app detects and downloads it.

**Excludes:**
- No rollback protection.
- No delta updates.
- No CI/CD (manual release for testing).

**Depends on:** Phase 8.

**Produces:**
- Auto-updater logic in `main.js`.
- Update IPC bridge in `preload.js`.
- Update notification UI component.
- Tested update flow.

**Done when:**
- App detects a new GitHub Release.
- Shows update notification to user.
- Downloads and installs update on restart.

**Execution:** Serial.

**Model:** Codex.

---

### Phase 10 — CI/CD release pipeline

**Goal:** Automate Electron builds on tagged releases via GitHub Actions.

**Includes:**
- `.github/workflows/desktop-release.yml`:
  - Trigger: push of tags matching `v*.*.*`.
  - Matrix: `windows-latest` (Mac added later).
  - Steps:
    1. Checkout code.
    2. Setup Python + install deps.
    3. Run PyInstaller build.
    4. Setup Node.js + install frontend deps.
    5. Run `next build` with desktop env vars.
    6. Setup Bun.
    7. Run `electron-builder --publish always`.
  - Artifacts uploaded to GitHub Release automatically.
- Version management: `package.json` version matches git tag.
- Build verification: health check of bundled backend before packaging.
- Release notes template.

**Excludes:**
- No Mac builds (added later).
- No code signing (added later).
- No Linux builds.

**Depends on:** Phase 9.

**Produces:**
- `.github/workflows/desktop-release.yml`
- Automated build and release pipeline.
- Documentation for release process.

**Done when:**
- `git tag v0.1.0 && git push --tags` triggers a GitHub Actions build.
- Build produces `ForgeSetup-0.1.0.exe`.
- Installer is uploaded to GitHub Releases.
- App auto-updater can find and download the release.

**Execution:** Parallel with Phase 11.

**Model:** Codex.

---

### Phase 11 — Landing page

**Goal:** Create forgefora.com as a static download page.

**Includes:**
- Static site (HTML/CSS/JS or simple framework).
- Hero section with Forge branding and product description.
- "Download for Windows" button → latest GitHub Release `.exe`.
- "Mac coming soon" placeholder.
- Feature highlights section.
- Screenshots of the workspace.
- Footer with GitHub link, docs link, support link.
- Deploy to GitHub Pages or Vercel (free).
- Custom domain: forgefora.com.

**Excludes:**
- No user accounts on the website.
- No web app functionality.
- No documentation site (future).

**Depends on:** Phase 9.

**Produces:**
- Landing page source code (in repo or separate repo).
- Deployed at forgefora.com.

**Done when:**
- forgefora.com loads with download button.
- Download button links to latest GitHub Release.
- Page looks professional and clearly communicates what Forge is.

**Execution:** Parallel with Phase 10.

**Model:** Gemini 3.1 Pro (visual direction) + Codex (implementation).

---

### Phase 12 — Desktop release gate

**Goal:** Prove the complete desktop distribution pipeline works end-to-end.

**Includes:**
- Fresh Windows machine test (or clean VM):
  - Download `ForgeSetup.exe` from forgefora.com or GitHub Releases.
  - Install.
  - Launch Forge from Start Menu.
  - Verify splash screen → workspace loads.
  - Create a project, send a message, get a response.
  - Create a file, verify it persists.
  - Create a dynamic tool, test it, use it.
  - Close app, reopen, verify data persists (SQLite).
  - Verify engine connects and model routing works.
  - Verify memory system works.
- Auto-update test:
  - Publish a new release.
  - Verify app detects update.
  - Install update, verify new version runs.
- Performance baseline:
  - Cold start time (target: < 10 seconds).
  - RAM usage at idle (target: < 500MB).
  - Installer size (document, no hard target).
- Development workflow test:
  - Run in dev mode (browser), make a change.
  - Push to GitHub, tag release.
  - Verify CI builds and uploads.
  - Verify desktop app updates.

**Excludes:**
- No Mac testing (future).
- No Linux testing (future).
- No load testing.

**Depends on:** Phase 10 and Phase 11.

**Produces:**
- `extra/reports/forge-desktop-phase-12-release-gate.md`
- Performance baseline numbers.
- Known issues list.

**Done when:**
- A person with no development tools installed can download, install, and use Forge.
- Data persists across restarts.
- Auto-updates work.
- The development → release → update pipeline works end-to-end.

**Execution:** Serial.

**Model:** Codex.

---

## 3. How to execute it

Serial execution unless marked as parallel:

```text
Phase 0  → Phase 1  → Phase 2  → Phase 3  → Phase 4  → Phase 5
                                                           ↓
                              Phase 6  → Phase 7  → Phase 8  → Phase 9
                                                                  ↓
                                                    ┌─────────────┼─────────────┐
                                                    ↓             ↓             ↓
                                                Phase 10    Phase 11      (wait)
                                                    ↓             ↓
                                                    └──────┬──────┘
                                                           ↓
                                                       Phase 12
```

Phases 0 through 9 run strictly in order. Phases 10 and 11 can run together only after Phase 9 is stable because CI/CD and landing-page work do not share the same implementation files. Phase 12 waits for both lanes.

Local development now has four stack commands for previewing the same codebase through different runtime views:

```text
python dev/scripts/dev.py dev        -> full local dev stack
python dev/scripts/dev.py forge      -> self-development stack for building Forge/Forgefora with Forge
python dev/scripts/dev.py production -> local production-preview stack, not deployed production
python dev/scripts/dev.py desktop    -> desktop browser-preview stack without Electron
```

The old focused commands (`api`, `web`, `engine`) remain for single-process debugging. Browser dev mode also exposes a Runtime view selector with Dev, Forge, Production, and Desktop views.

---

## 4. Model assignments

```text
Opus 4.6 (Architecture):
- Phase 1

Gemini 3.1 Pro (Visual Direction):
- Phase 11 (landing page visual design)

Codex (Implementation):
- Phase 0
- Phase 2
- Phase 3
- Phase 4
- Phase 5
- Phase 6
- Phase 7
- Phase 8
- Phase 9
- Phase 10
- Phase 11 (landing page implementation)
- Phase 12
```

---

## 5. Estimated timeline

| Phase | Duration | Cumulative |
|---|---|---|
| Phase 0: Baseline | 0.5 day | 0.5 days |
| Phase 1: Contract | 1 day | 1.5 days |
| Phase 2: SQLite | 2-3 days | 4.5 days |
| Phase 3: Desktop backend | 1-2 days | 6.5 days |
| Phase 4: Desktop frontend | 1 day | 7.5 days |
| Phase 5: Browser gate | 0.5 day | 8 days |
| Phase 6: Electron shell | 1-2 days | 10 days |
| Phase 7: Backend + engine bundle | 1-2 days | 12 days |
| Phase 8: Frontend build + packaging | 1 day | 13 days |
| Phase 9: Auto-updater | 1 day | 14 days |
| Phase 10: CI/CD | 1 day | 15 days |
| Phase 11: Landing page | 1 day | 15 days (parallel) |
| Phase 12: Release gate | 1 day | 16 days |

**Total: ~16 working days** from start to a downloadable, auto-updating Forge desktop app.

---

## 6. Next command to Codex

Phase 0 — Desktop distribution baseline is complete locally. Report: `extra/reports/forge-desktop-phase-00-baseline.md`.

Phase 1 — Desktop mode and SQLite persistence contract is complete locally. Contract: `extra/docs/forge-desktop-mode-contract.md`. DDL: `extra/docs/forge-desktop-sqlite-schema.sql`.

Phase 2 — SQLite persistence implementation is complete locally. Implementation: `dev/backend/services/stores/sqlite_store.py`. Migration: `dev/backend/services/stores/sqlite_migrations/001_initial_desktop_schema.sql`. Tests: `dev/tests/test_sqlite_persistence_phase2.py`.

Phase 3 — Desktop backend mode implementation is complete locally. Backend desktop mode supports `JULIA_ENV=desktop` / `JULIA_AUTH_MODE=none`, local-owner current-user resolution, desktop router/WebSocket gating, desktop CORS behavior, engine autostart semantics, and desktop execution-profile defaults.

Phase 4 — Desktop frontend adaptations are complete locally. The frontend supports `NEXT_PUBLIC_JULIA_DESKTOP_MODE=true`, skips auth, hides cloud UI, and routes desktop users straight to `/workspace`.

Phase 5 — Desktop mode browser gate is complete locally. Report: `extra/reports/forge-desktop-phase-05-browser-gate.md`.

Continue Phase 6 — Electron shell and process management. Current local work includes `apps/desktop/` source-runner files plus the dev runtime view contract: `python dev/scripts/dev.py dev`, `forge`, `production`, and `desktop`, and the workspace Runtime view selector. Finish Phase 6 by proving `npx electron apps/desktop/` opens the native window, starts/stops child processes cleanly, and keeps shipped Electron locked to Desktop view.
