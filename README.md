# JuLia

JuLia is a web-first CAD assistant stack with a Next.js frontend, FastAPI
backend, and a registry-based agent runtime. The project is focused on
agent-assisted design workflows, durable runtime records, and verification
gates that keep changes reviewable and safe to ship.

The desktop GUI path is legacy-only. The primary runtime target is the web +
API stack in this repository.

## Why this repository matters

- JuLia treats runtime state as a first-class contract: files, visions, work
  items, views, tools, and action logs each have explicit boundaries.
- Backend, frontend, and runtime layers share API and schema expectations
  through documented contracts and generated artifacts.
- The repository includes verification and hardening workflows for migrations,
  confirmation boundaries, persistent state, and tool execution truth.
- The public snapshot is curated for OSS use: local profile data, secrets,
  caches, and generated machine-specific artifacts are intentionally excluded.

## Architecture overview

| Layer | Stack | Responsibility |
| --- | --- | --- |
| Frontend | `Next.js App Router + React + TypeScript` | Workspace UI, settings UX, package marketplace UX |
| Backend | `FastAPI + WebSocket` | REST APIs, auth/session flow, streaming agent updates |
| System | `system/` Python modules | Kernel, registries, settings, storage, and store ownership |
| Views | `views/` Python modules | Base templates, registry, and reset-safe view lifecycle |
| Tools | `tools/` Python modules | Tool contracts, runtime execution, and vision tooling |
| Agents | `agents/` Python modules | Agent contracts, adapter registry, lifecycle control, and built-in adapters |
| Dev surfaces | `dev/` | Backend, frontend, engine, scripts, tests, deploy entrypoints |
| Contracts | OpenAPI + generated TypeScript contracts | Shared backend/web API shape |

```text
JuLia/
├─ system/
├─ views/
├─ tools/
├─ agents/
├─ dev/
│  ├─ backend/      # FastAPI server + websocket endpoint
│  ├─ frontend/     # Next.js app + generated API contracts
│  ├─ engine/       # Embedded workspace engine (derived from OpenCode)
│  ├─ scripts/      # Verification, OpenAPI export, data seeding
│  ├─ tests/        # Python regression + integration coverage
│  └─ deploy/       # Deployment entrypoints
├─ user/            # Local runtime root; only safe templates are versioned
└─ extra/           # Project docs, reports, demos, and supporting material
```

Compatibility aliases remain for one transition cycle (`/api/plugins/*`), but
new development should target canonical `dev/*` and `/api/packages/*` surfaces.

## Runtime spine main path

JuLia's main product path now assumes the canonical runtime spine:

- Backend responses are authored as `response_envelope_v1`, with `public_text`,
  `public_steps`, `response_interaction`, and governed state as the primary
  public surfaces.
- The workspace UI consumes canonical `response_interaction` and task/proposal
  annotations first, with `response` and `steps` retained only as a narrow
  compatibility shim during the migration window.
- Follow-up turns are expected to bind back to the active work item/canvas by
  default instead of starting from a blank chat state.

## Canonical runtime model

Production runtime authority is limited to these roots:

- `system/` for policy and execution authority
- `tools/`, `agents/`, `views/` as runtime add-ons managed by `system`
- `dev/` for backend, frontend, engine, scripts, tests, and deploy surfaces
- `user/` for mutable profile/runtime data during local use
- `extra/` for docs, reports, and supporting project material

The current hardening pass locks the runtime around `file`, `vision`,
`work_item`, `view`, `tool`, and `action_log` records, with explicit migration
and confirmation boundaries.

## Agent attachment and connector model

JuLia owns the runtime contract for attached agents. The platform, not the
adapter, remains the authority for state, tool execution, permissions, and
audit records.

- Adapter discovery is registry-based through `agents/runtime/`.
- Agent lifecycle and manifest/schema APIs are exposed under `/api/agent/*`.
- External runtimes attach through the JuLia connector surfaces at
  `/api/connectors/external/*` and `/ws/connectors/external`.
- Connector-driven CRUD and tool execution stay capability-gated and audited by
  JuLia instead of bypassing backend policy.

Current built-in adapters:

- `react`: embedded ReAct runtime adapter.
- `fallback`: honest fallback wrapper that delegates to the embedded ReAct
  runtime.
- `reference_external`: external adapter contract for a remote brain that
  orchestrates JuLia-managed tool execution over the connector protocol.
- `codex`: native external Codex brain that runs its own orchestration loop
  while JuLia retains authority over tools, state, permissions, and audit.

JuLia is the user-facing runtime identity throughout the workspace. The service
under `dev/engine` is the embedded workspace engine JuLia uses for chat/model
execution; it is derived from OpenCode and remains an implementation surface,
not a second user-facing product.

Compatibility wiring that still uses `OpenCode` naming, including environment
variables such as `NEXT_PUBLIC_OPENCODE_URL` and `JULIA_AUTOSTART_OPENCODE`,
remains unchanged in this pass.

## Prerequisites

- Python 3.11+
- Node.js 20+
- npm
- Bun (for the embedded engine under `dev/engine`)

## Local setup

Run the commands below from the repository root, the directory that contains this
README (`JuLia`). If your shell is in the parent directory that contains the
clone, enter the repo first:

```powershell
cd .\JuLia
```

Using the parent directory will make paths like `dev/backend/requirements.txt`
fail and will prevent Python from importing the top-level `dev` package.
The supported backend interpreter is Python 3.11 or newer. On Windows, use
`py -0p` to list installed runtimes and run commands with an installed 3.11+
launcher such as `py -3.12` if your default `python` points at 3.10.

1. Install backend dependencies:

   ```powershell
   py -3.12 -m pip install -r dev/backend/requirements.txt
   ```

2. Install frontend dependencies:

   ```bash
   cd dev/frontend
   npm install
   ```

3. Install engine dependencies:

   ```bash
   cd ../engine
   bun install
   ```

4. Configure environment variables:

   - Start from `dev/frontend/.env.example`
   - Put local overrides in `dev/frontend/.env.local` (gitignored)
   - Use `user/profiles/local/settings/settings.example.json` as the safe
     template for local runtime settings

## Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Yes (web) | Browser API base URL; local default `http://localhost:8000` |
| `NEXT_PUBLIC_OPENCODE_URL` | Yes (web) | Authenticated embedded-engine proxy for JuLia workspace chat; local default `http://localhost:8000/api/runtime/opencode` |
| `JULIA_AUTOSTART_OPENCODE` | Optional | Auto-start the local embedded engine from FastAPI startup |
| `JULIA_OPENCODE_HOST` / `JULIA_OPENCODE_PORT` | Optional | Host/port used by the API auto-start health check for the embedded engine |
| `JULIA_AUTH_MODE` | Yes | `mock` for local-only flows, `supabase` for production/staging |
| `JULIA_AUTH_SHARED_STATE_MODE` | Optional | `auto` (default) uses shared auth state only in `supabase` mode; `memory` forces local fallback; `supabase` forces shared auth state even in mock/dev |
| `JULIA_DEV_MODE` | Optional | Enables relaxed auth fallback behavior in development |
| `NEXT_PUBLIC_JULIA_DEV_MODE` | Optional | Enables frontend-only dev bypass controls; keep `false` outside local dev |
| `JULIA_TOKEN_TTL_SECONDS` | Optional | Access token cookie TTL |
| `JULIA_REFRESH_TOKEN_TTL_SECONDS` | Optional | Refresh token cookie TTL |
| `SUPABASE_URL` | Required in `supabase` mode | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_SERVICE_KEY` | Required in `supabase` mode | Server-side auth and persistence integration |
| `CORS_ALLOW_ORIGINS` | Required in production | Comma-separated allowlist; no wildcard |
| `JULIA_LOG_LEVEL` | Optional | Backend log verbosity; the API emits structured JSON logs |
| `JULIA_SENTRY_DSN` | Optional | Enables Sentry error tracking for unexpected backend failures |
| `JULIA_SLO_AVAILABILITY_TARGET` / `JULIA_SLO_P95_LATENCY_MS` / `JULIA_SLO_ERROR_RATE_TARGET` | Optional | Declares the API availability, latency, and error-budget targets surfaced in health and metrics |
| `NVIDIA_NIM_API_KEY` / `NETMIND_API_KEY` | Optional | Provider credentials |
The `OPENCODE` names in these variables are compatibility identifiers for the
embedded engine wiring and are intentionally unchanged in this pass.

## Running locally

### API

```powershell
$env:JULIA_AUTH_MODE="mock"
$env:JULIA_DEV_MODE="true"
python -m uvicorn dev.backend.main:app --reload `
  --reload-dir dev/backend --reload-dir agents --reload-dir system --reload-dir tools `
  --reload-exclude "$PWD/user" --reload-exclude "$PWD/dynamic_tools" `
  --reload-exclude "$PWD/temp_scripts" --reload-exclude "$PWD/system/packages/available" `
  --host 0.0.0.0 --port 8000
```

Use `py -3.12 -m uvicorn ...` instead when the Windows Python launcher shows
3.12 as your installed 3.11+ runtime.
The reload directories are intentionally scoped so frontend edits and `.next`
cache churn do not restart the API while the workspace is booting. Generated
runtime state, dynamic-tool handlers, temp scripts, and installed package
artifacts are explicitly excluded from the reload watcher so local workspace
activity does not restart the API.

If you intentionally launch from outside the repo root, add `--app-dir` pointing
at the clone, for example `--app-dir .\JuLia` from the parent directory.

### Web app

```bash
cd dev/frontend
npm run dev
```

### Embedded engine

```bash
cd dev/engine
bun run serve.ts
```

This service is the embedded workspace engine under `dev/engine`, derived from
OpenCode.

If you start the FastAPI backend first, JuLia can auto-start the local embedded
engine on `http://localhost:4096` when `JULIA_AUTOSTART_OPENCODE=true` outside
production. Run the engine manually only when you want to debug it separately.

JuLia workspace chat depends on the embedded engine for:

- `/` slash command discovery
- `@` file search
- provider/model catalog and provider auth
- session streaming/events

## Development workflow

1. Run the API and web app while implementing changes. Start the embedded engine separately only when you are debugging it directly or when API autostart is disabled.
2. If the API surface changes, regenerate shared contracts:

    ```bash
    python dev/scripts/export_openapi.py
    ```

   Generated artifacts are written to `dev/frontend/src/lib/generated/`.

3. If package marketplace metadata changes, reseed:

   ```bash
   python dev/scripts/seed_marketplace.py
   ```

4. Run the broad verification gate before merge:

   ```bash
   python dev/scripts/verify.py
   ```

For the local Forge beta launch path, use the focused release gate:

```bash
python dev/scripts/verify.py --only-forge-beta-release-gate
```

That gate gives clear pass/fail output for dirty-state warning, secret diff
scan, local health probes, frontend typecheck, focused workspace frontend tests,
provider setup recovery, focused backend agent/provider/project/runtime tests,
direct agent tool scoping,
touched-file Ruff, a deterministic `/workspace` Playwright smoke with
project-scoped tool/work-item boot checks, and provider response smoke when
local credentials are visible.

Focused memory verification is available with:

```bash
python dev/scripts/verify.py --only-forge-memory-gate
```

## Runtime hardening and verification

- Legacy `workspace_data/` migration is guarded by
  `user/profiles/local/state/workspace-data-migration-v1.json`, making startup
  migration calls idempotent.
- Successful tool execution is expected to satisfy the output truth contract:
  durable write or metadata commit, machine-readable record, storage reference,
  explicit output type, and an action-log entry.
- Confirmation policy remains explicit for destructive, external, plugin,
  network, or other policy-gated actions.
- Files and visions support `@` references and drag/drop; tools remain
  reference-only for drag/drop.

Focused hardening regression:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q dev/tests/test_phase2_hardening.py dev/tests/test_phase3_guardrails.py dev/tests/test_phase4_external_adapter_framework.py dev/tests/test_phase6_external_connector.py dev/tests/test_phase7_convergence.py
```

Focused attachment convergence regression:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q dev/tests/test_phase7_convergence.py dev/tests/test_phase6_external_connector.py
python dev/scripts/export_openapi.py
```

## Forge Beta Deployment

The public beta ships as `Forge` on `https://forgefora.com` while the repository, module names, and environment namespaces remain `JuLia` for beta `0.1`.

Production deploy artifacts are frozen in:

- `docker-compose.prod.yml`
- `Caddyfile`
- `dev/deploy/README.md`
- `dev/deploy/release-workflow.md`
- `dev/deploy/.env.production.example`
- `dev/deploy/.env.server.example`

Repository bootstrap and first push:

```bash
git init -b main
git add .
git commit -m "chore: bootstrap forge beta deploy baseline"
git remote add origin git@github.com:<owner>/<repo>.git
git push -u origin main
```

Normal production deploys stay manual for beta `0.1`, but they now come from immutable tagged releases instead of a mutable server checkout:

```bash
/srv/forge/bin/deploy-release.sh <release-tag>
```

Roll back with:

```bash
/srv/forge/bin/rollback-release.sh [release-tag]
```

Keep the repository private during development and beta, and never commit real server env files.

After the Phase `6` launch gate is green, capture the public cutover record with:

```bash
python dev/scripts/forge_phase7_cutover_runner.py --launch-tag forge-beta-0.1-launch --server-host <droplet-ip-or-name>
```

Phase `7` operational context currently lives in:

- `dev/deploy/phase7/README.md`
- `dev/deploy/README.md`
- `extra/deploy/forge-production-runbook.md`
- `GLANCE.md`
- generated live-ops output at `extra/reports/forge-phase7-live-ops-latest.md` when the runner is executed

Historical Phase `7` report files may be absent in the current workspace during
the ongoing documentation consolidation.

The beta `0.2` monetization contract freeze is captured with:

```bash
python dev/scripts/forge_phase8_monetization_runner.py
```

Phase `8` contract context is currently tracked through:

- `dev/deploy/README.md`
- `dev/backend/forge_config.py`
- `GLANCE.md`
- generated runner output at `extra/reports/forge-phase8-monetization-freeze-latest.md` when it is generated in the local workspace

## Observability

The backend now exposes a production observability surface:

- `X-Request-ID` is accepted or generated on every HTTP response.
- `/health` is liveness-only; `/ready` is the production readiness gate; `/api/health` returns detailed dependency and SLO metadata.
- `/metrics` exports Prometheus metrics for request rate, latency, error ratio, inflight load, and dependency health.
- `dev/deploy/observability/` provisions Prometheus, Loki, Promtail, Grafana, and alert rules for the production stack.

Operator details now live primarily in `extra/deploy/forge-production-runbook.md`.
Observability configuration lives under `dev/deploy/observability/`.

## Documentation

- Canonical project snapshot and agent handoff: `GLANCE.md`
- Agent operating contract: `AGENTS.md`
- Deployment contract: `dev/deploy/README.md`
- Operator runbook: `extra/deploy/forge-production-runbook.md`
- Test-suite overview: `dev/tests/README.md`
- Views/runtime view notes: `views/README.md`
- Reports package overview: `dev/reports/README.md`
- Current checked-in focused runtime verification evidence:
  `extra/reports/phase6-runtime-spine-verification-latest.md`

Historical `extra/docs/*`, `extra/jplan/*`, and other legacy documentation may
be absent in the current workspace while documentation is being consolidated.

## Naming consistency

Use `JuLia` for project/product naming in user-facing docs, comments, and UI
text. Compatibility identifiers intentionally remain unchanged, including:

- `JULIA_*` environment variable namespace
- `julia_access_token` / `julia_refresh_token` cookie keys
- existing `julia-*` local storage and event key names

JuLia also includes an embedded engine surface under `dev/engine` derived from
OpenCode. That provenance note is factual implementation context, not a second
end-user product identity.

## License

JuLia is available under the MIT License. See `LICENSE`.
