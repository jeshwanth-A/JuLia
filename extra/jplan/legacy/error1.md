# JuLia -- Full Error & Issue Audit Checklist

> Generated: Feb 26, 2026
> Scope: Every file in `core/`, `apps/api/`, `apps/web/src/`, `plugins/`, `scripts/`, `tests/`

---

## CRITICAL -- Security

- [x] **Sandbox has no real isolation** -- `core/sandbox.py`
  - Uses `subprocess` with Python-level monkey-patching of `open()` and `socket` only.
  - Trivially bypassed via `os.system()`, `ctypes`, `importlib`, direct syscalls, etc.
  - No Docker, gVisor, or any OS-level containerization.
  - A user-facing web app executing AI-generated code this way is a direct RCE vector.

- [x] **Password reset token returned in response body** -- `apps/api/services/auth_service.py:505-509`
  - `request_password_reset()` returns `{"reset_token": token}` directly in the HTTP response.
  - In production this token should only be sent via email, never exposed to the client.

- [x] **Dev auth bypass on WebSocket** -- `apps/api/ws/agent_ws.py:73-86`
  - Header `X-Julia-Dev-Bypass` completely skips auth when `_is_dev_mode()` is true.
  - If `JULIA_DEV_MODE` is accidentally left set in staging/production, all WebSocket endpoints are unauthenticated.

- [x] **Plugin code execution is unsandboxed** -- `core/plugin_manager.py:171`
  - `spec.loader.exec_module(module)` runs arbitrary Python from plugin directories with full OS access.
  - Any malicious or compromised plugin has complete control of the server process.

- [x] **Package install via raw subprocess** -- `core/tools/tool_manager.py:945-953`
  - `_handle_install_package` runs `pip install <name>` / `npm install <name>` via `subprocess.run`.
  - Package name regex (`^[a-zA-Z0-9_-]+$` at line 31) rejects valid scoped npm packages (`@scope/pkg`).
  - No allowlist, no integrity check, no sandboxing -- arbitrary package installation.

---

## CRITICAL -- Async / Sync Mismatches

- [x] **Synchronous HTTP in async context** -- `core/agent/react_agent.py:944-983`
  - `_post_messages()` uses synchronous `urllib.request.urlopen()` for LLM API calls.
  - Called from FastAPI route handlers and async WebSocket handlers.
  - Blocks the entire event loop for the duration of every LLM call (often 5-20+ seconds).

- [x] **Blocking call inside async WebSocket handler** -- `apps/api/ws/agent_ws.py:166`
  - `output = agent_service.query(text, context)` is a synchronous call inside an `async def` handler.
  - Starves all other concurrent WebSocket connections while one query is in-flight.

- [x] **Global runtime lock blocks all requests** -- `apps/api/services/agent_service.py:21-24`
  - `runtime.lock` is held for the full duration of LLM calls.
  - Every other agent, tool, or settings request is serialized behind this single lock.
  - Effectively makes the backend single-threaded for all agent operations.

---

## HIGH -- Tech Debt / Legacy Artifacts

- [x] **requirements.txt lists dead desktop dependencies** -- `requirements.txt:1-12`
  - Comment header says "Vision Forge Dependencies".
  - Lists `PySide6>=6.6.0`, `pyvistaqt>=0.11.0`, `cadquery-ocp>=7.7.0` -- all desktop/GUI packages.
  - `main.py` explicitly says "Desktop GUI removed".

- [x] **"Vision Forge" naming scattered across codebase**
  - `core/sandbox.py:1` -- docstring says "Vision Forge"
  - `core/script_forge.py:138,168,182,198` -- multiple references
  - `core/frame_recorder.py:2` -- docstring
  - `core/builder.py:227` -- reference
  - `core/compute_bridge.py:20,32` -- references
  - `core/test_runner.py:2` -- docstring
  - `core/universal_code.py:2` -- docstring
  - `reports/report_generator.py:2` -- docstring
  - `views/view_manager.py:2` -- docstring
  - `core/sandbox.py:19` -- `VFORGE_RESULT` constant prefix

- [x] **Plugin loader / manager naming conflict** -- `core/plugin_loader.py:77` vs `core/plugin_manager.py:159`
  - `plugin_loader.py` uses module prefix `vf_plugin_` (Vision Forge).
  - `plugin_manager.py` uses module prefix `julia_plugin_`.
  - Plugins loaded by one path will not be found by the other.

- [x] **Compatibility wrapper indirection** -- `core/react_agent.py`, `core/tool_manager.py`
  - Both are thin re-export wrappers forwarding to `core/agent/react_agent.py` and `core/tools/tool_manager.py`.
  - Adds confusion; imports like `DEFAULT_PROXY_API_KEY` and `DEFAULT_NVIDIA_API_KEY` (hardcoded empty strings) are re-exported publicly.

---

## HIGH -- Performance

- [x] **Mesh data sent on every query response** -- `apps/api/ws/agent_ws.py:185-190`
  - `model_service.get_mesh()` is called after every single agent response.
  - Full mesh payload is serialized and sent even when the model geometry has not changed.
  - Should diff or use a dirty flag.

- [x] **Middleware validates token on every navigation** -- `apps/web/middleware.ts:43-59`
  - `validateTokenServerSide()` makes a network call to the backend API on every single Next.js route transition.
  - No caching, no short-circuit for recently-validated tokens.
  - Adds latency to every page load.

---

## HIGH -- Missing Error Handling

- [x] **WebSocket loop has no graceful shutdown** -- `apps/api/ws/agent_ws.py:93-107`
  - `while True` loop with no heartbeat, no server-side timeout, no clean disconnect mechanism.
  - Zombie connections will accumulate if clients disconnect ungracefully.

- [x] **Event bus silently swallows exceptions** -- `core/event_bus.py:53-63`
  - `emit()` catches all subscriber exceptions and only logs them.
  - Critical errors in subscribers (e.g., persistence failures) are never propagated.

- [x] **Plugin dependency loading has no cycle detection** -- `core/plugin_manager.py:146-149`
  - Recursive `requires` resolution with no visited-set guard.
  - Circular dependencies cause infinite recursion and stack overflow crash.

---

## HIGH -- Configuration

- [x] **`.env` committed to repo** -- `apps/web/.env`
  - Contains actual configuration values and is tracked by git.
  - Should be `.env.local` (gitignored by Next.js convention) or use `.env.example` only.

- [x] **All model presets hardcoded to single model** -- `core/settings_registry.py:15-21`
  - Every preset defaults to `deepseek-ai/deepseek-v3.2`.
  - No dynamic discovery or user override at the config level.

- [x] **CORS defaults are overly permissive** -- `apps/api/main.py:56,106`
  - When `CORS_ALLOW_ORIGINS` is unset and not in production mode, defaults to broad localhost list.
  - `allow_methods=["*"]` and `allow_headers=["*"]` are used unconditionally.

---

## HIGH -- Auth & Session

- [x] **In-memory auth stores** -- `apps/api/services/auth_service.py:17-20`
  - `_USERS_BY_EMAIL`, `_SESSIONS`, `_REFRESH_SESSIONS` are plain Python dicts.
  - All user accounts and sessions are lost on every server restart.
  - No persistence layer for mock auth mode.

- [x] **No rate limiting on auth endpoints** -- `apps/api/routers/auth.py`
  - `/api/auth/login` and `/api/auth/signup` have no rate limiting.
  - Vulnerable to brute-force and credential-stuffing attacks.

---

## MEDIUM -- Dependency Issues

- [x] **No version pinning / lock file** -- `requirements.txt`, `apps/api/requirements.txt`
  - All Python deps use `>=` (floor only), no upper bound, no lock file.
  - Builds are non-reproducible; a breaking upstream release will silently break the project.

- [x] **Missing transitive dependency** -- `apps/api/requirements.txt`
  - `bcrypt` is imported in `auth_service.py` but not listed in `apps/api/requirements.txt`.

- [x] **Heavy CAD dependency in API requirements** -- `apps/api/requirements.txt`
  - Lists `cadquery>=2.4.0` (pulls in OpenCASCADE, ~500MB).
  - The API server may only need a lightweight builder fallback, not the full CAD kernel.

---

## MEDIUM -- Docker / Deployment

- [x] **Dockerfile issues** -- `apps/api/Dockerfile`
  - `CMD` references `main:app` but module path is `apps.api.main:app` depending on WORKDIR.
  - No `.dockerignore` file (will copy `node_modules`, `.next`, `__pycache__`, etc.).
  - No health check endpoint defined.
  - Runs as root (no `USER` directive).
  - No multi-stage build (final image includes build tools).

---

## MEDIUM -- Frontend

- [x] **No ErrorBoundary at root layout** -- `apps/web/src/app/layout.tsx`
  - An `ErrorBoundary` component exists (`src/components/ErrorBoundary.tsx`) but is not used in the root layout.
  - Unhandled rendering errors in any page will crash the entire app with no recovery UI.

- [x] **Minimal frontend test coverage** -- `apps/web/src/`
  - Only a handful of `.test.tsx` files exist.
  - No tests for: workspace page, agent chat panel, settings UI, plugin marketplace, auth flows.

---

## MEDIUM -- Test Coverage Gaps

- [x] **No sandbox escape tests** -- `tests/`
  - No tests verifying that the sandbox actually blocks `os.system`, `ctypes`, `importlib`, file access outside working directory, network access, etc.

- [x] **No WebSocket integration tests** -- `tests/`
  - WebSocket message framing, reconnection, error recovery, and auth validation are untested.

- [x] **No LLM integration tests** -- `tests/`
  - No mock-LLM or recorded-response tests for the ReAct agent loop.

- [x] **No billing/payment flow tests** -- `tests/`
  - Stripe adapter and billing service have zero test coverage.

- [x] **No plugin load/unload lifecycle tests** -- `tests/`
  - Plugin installation, dependency resolution, activation, deactivation, and removal are untested.

---

## LOW -- Type Safety

- [x] **Broad `Any` usage in core modules**
  - `core/agent/react_agent.py` -- `Dict[str, Any]` used extensively for tool results, message payloads, and config.
  - `core/tools/tool_manager.py` -- Tool execution returns `Any`; no typed result envelope.
  - `core/sandbox.py:33` -- `result: Any = None` with no typed alternative.

- [x] **Missing return type annotations**
  - Several service methods in `apps/api/services/` lack return type hints.
  - `core/plugin_loader.py` functions return untyped module objects.

---

## LOW -- Code Quality

- [x] **Dead code: `main.py` entry point** -- `main.py:8-14`
  - `main()` only raises `SystemExit` telling the user to use the web app.
  - `__main__.py` likely does the same. Both files serve no runtime purpose.

- [x] **Duplicate router patterns** -- `apps/api/routers/`
  - Some routers repeat identical auth-dependency injection boilerplate that could be factored into a shared dependency.

---

## Summary

| Severity | Count |
|----------|-------|
| Critical | 8     |
| High     | 12    |
| Medium   | 9     |
| Low      | 4     |
| **Total**| **33**|
