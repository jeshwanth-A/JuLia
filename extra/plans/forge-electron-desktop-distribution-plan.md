# Forge Desktop Distribution Plan — Electron Wrapper

> **Goal**: Ship Forge as a downloadable Windows (and later Mac) desktop app via Electron, keeping the existing Python backend + React frontend + embedded engine stack running entirely on the user's machine.

---

## Why Electron (Not Raw Native)

- Your entire frontend is React/Next.js — Electron loads it in a window with zero changes
- Your entire backend is Python/FastAPI — Electron spawns it as a child process
- Cross-platform (Windows + Mac + Linux) from the same codebase
- VS Code, Discord, Slack, Figma, Notion, t3code all use Electron
- A "raw" Windows app (C#/WPF) would mean rewriting everything from scratch

---

## Architecture

```
┌────────────────── Forge Desktop App (Electron) ──────────────────┐
│                                                                   │
│  main.js (Electron main process)                                 │
│    ├── Spawns: forge-backend.exe (PyInstaller bundle)            │
│    │     └── FastAPI on localhost:8000                            │
│    ├── Spawns: forge-engine (embedded engine)                    │
│    │     └── On localhost:4096                                    │
│    ├── Opens: BrowserWindow → localhost:3000 (or built frontend) │
│    └── Manages: auto-updates via electron-updater                │
│                                                                   │
│  User sees: A normal Windows/Mac app window                      │
│  User's API keys: Stored locally, never sent to your servers     │
│  Auth: Supabase (same as now, called from frontend)              │
│                                                                   │
└───────────────────────────────────────────────────────────────────┘
```

---

## What Gets Built

### Phase 1: Electron Shell (~2-3 days)

Create a minimal Electron app that:

1. **`apps/desktop/`** — New directory in the monorepo
2. **`apps/desktop/main.js`** — Entry point (~80 lines):
   - Spawns the Python backend as a child process
   - Spawns the embedded engine
   - Waits for backend health check (`GET localhost:8000/health`)
   - Opens a `BrowserWindow` pointing at the frontend
   - Handles app lifecycle (quit, minimize to tray, etc.)
3. **`apps/desktop/preload.js`** — Security bridge (disable `nodeIntegration`)
4. **`apps/desktop/package.json`** — Electron + electron-builder deps

### Phase 2: PyInstaller Bundle (~1-2 days)

Bundle the Python backend into a single executable:

1. **`apps/desktop/forge-backend.spec`** — PyInstaller spec file
   - Entry point: `dev/backend/main.py`
   - Includes: all Python deps, agents/, system/, tools/
   - Output: `forge-backend.exe` (Windows) / `forge-backend` (Mac)
2. **Test**: Run the bundled `.exe` standalone, verify `/health` responds

### Phase 3: Frontend Build (~1 day)

Build the Next.js frontend as a static/standalone export:

1. Configure `next.config.ts` for `output: 'standalone'` or static export
2. Electron loads the built files directly (no dev server needed in production)
3. Environment variables baked at build time:
   - `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000`
   - `NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8000`
   - `NEXT_PUBLIC_JULIA_DEV_MODE=false`
   - `NEXT_PUBLIC_OPENCODE_URL=http://127.0.0.1:8000/api/runtime/opencode`
   - `NEXT_PUBLIC_SUPABASE_URL=<your-supabase-url>`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<your-anon-key>`

### Phase 4: electron-builder Config (~1 day)

1. **`apps/desktop/electron-builder.yml`**:
   ```yaml
   appId: com.forgefora.forge
   productName: Forge
   directories:
     output: dist
   win:
     target: nsis
     icon: assets/icon.ico
   mac:
     target: dmg
     icon: assets/icon.icns
   nsis:
     oneClick: true
     allowToChangeInstallationDirectory: false
   extraResources:
     - from: build/forge-backend.exe
       to: bin/forge-backend.exe
     - from: build/forge-engine/
       to: bin/engine/
   publish:
     provider: github
     owner: jeshwanth-A
     repo: forgefora
   ```

2. **Auto-updater** in `main.js`:
   ```javascript
   const { autoUpdater } = require('electron-updater');
   autoUpdater.checkForUpdatesAndNotify();
   ```

### Phase 5: Landing Page (~1 day)

Simple static page at `forgefora.com`:
- Hero section with Forge branding
- "Download for Windows" button → GitHub Releases latest `.exe`
- "Download for Mac" button (later)
- Links to docs, support

### Phase 6: Release Pipeline (~1 day)

GitHub Actions workflow:
1. Build PyInstaller bundle
2. Build Next.js frontend
3. Build Electron app with electron-builder
4. Upload to GitHub Releases
5. Auto-updater picks up new releases

---

## Cost Breakdown (Post-Launch)

| Item | Monthly Cost | Notes |
|---|---|---|
| Landing page | **$0** | GitHub Pages or Vercel free tier |
| Download hosting | **$0** | GitHub Releases (free, unlimited) |
| Auto-updates | **$0** | electron-updater + GitHub Releases |
| Supabase (auth) | **$0** | Free tier: 50k MAU |
| Code signing (Windows) | **~$17/mo** | ~$200/yr certificate (required to avoid "Unknown Publisher") |
| Code signing (Mac) | **$8/mo** | Apple Developer Program $99/yr |
| **Total** | **~$0-25/mo** | Before store/marketplace |

---

## Environment Variable Mapping

### Current Local Dev (what you run now)
```
JULIA_AUTH_MODE=mock          → No real auth, dev bypass user
JULIA_DEV_MODE=true           → Dev bypass enabled
JULIA_TRUSTED_DEV_EXECUTION=1 → Tools run without confirmation
```

### Desktop App (what users will run)
```
JULIA_AUTH_MODE=supabase      → Real Supabase auth
JULIA_DEV_MODE=false          → No dev bypass
JULIA_ENV=production          → Production guardrails active
# No JULIA_TRUSTED_DEV_EXECUTION → Tools ask for confirmation
```

The Electron `main.js` sets these env vars before spawning the Python backend.

---

## What Users Experience

1. Download `ForgeSetup.exe` from forgefora.com
2. Double-click to install (one-click NSIS installer)
3. "Forge" appears in Start Menu
4. Open Forge → splash screen while backend starts
5. Login/signup via Supabase (same auth you already have)
6. Connect their own AI provider API keys
7. Full workspace — everything runs on their machine
8. App auto-updates silently via GitHub Releases

---

## What You DON'T Need

- ❌ Azure VM or any server for the app runtime
- ❌ Docker/containers for users
- ❌ GPU/inference hosting
- ❌ Per-user file storage
- ❌ WebSocket infrastructure
- ❌ Complex deployment pipelines

---

## Prerequisites Before Starting

- [ ] Working local Forge (backend + frontend + engine) — ✅ you have this
- [ ] Supabase project with auth configured — ✅ you have this
- [ ] GitHub repo for releases
- [ ] Windows code signing certificate (can defer, but users get warnings)
- [ ] App icon in `.ico` and `.icns` formats

---

## Future Additions (Not in Scope Now)

- Mac build (same Electron wrapper, different electron-builder target)
- Linux build (AppImage/deb)
- Store/marketplace API server (when ready for revenue)
- Auto-update rollback protection
- Crash reporting (Sentry)
- Usage analytics (optional, privacy-respecting)

---

*This plan produces a real desktop app from your existing codebase with minimal new code and near-zero hosting cost.*
