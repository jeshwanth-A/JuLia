# JuLia Runbooks

This file packages the Phase 8 convenience layer around JuLia's existing
commands. The wrappers are intentionally thin:

Forge production deployment and operator guide:

- `extra/docs/forge-production-runbook.md`

- `python dev/scripts/dev.py <task>` forwards to the documented repo commands
- `make <target>` is an optional facade over the same Python wrapper
- `docker compose up --build` starts the supported container stack with the
  real backend, frontend, and engine entrypoints

## Local runbook

Install dependencies:

```bash
python dev/scripts/dev.py install
```

Start the default local stack in two terminals:

```bash
python dev/scripts/dev.py api
python dev/scripts/dev.py web
```

The wrapper maps directly to:

- `python -m uvicorn dev.backend.main:app --reload --host 0.0.0.0 --port 8000`
- `npm run dev` in `dev/frontend`

Local runtime note:

- in local dev, the Forge API auto-starts the embedded engine on `http://localhost:4096`
- use `python dev/scripts/dev.py engine` only when you want to debug the embedded engine separately
- do not start the manual engine command if `http://127.0.0.1:4096/global/health` is already healthy
- if you disable API autostart, the manual engine command still maps to `bun run serve.ts` in `dev/engine`

Common maintenance commands:

```bash
python dev/scripts/dev.py contracts
python dev/scripts/dev.py verify
python dev/scripts/dev.py focused-hardening
```

## Marketplace release gate

Production marketplace releases require verified Stripe webhook handling,
Supabase-backed persistence, and the focused buyer, seller, and admin
regression pack.

Release-gate verification:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.. python -m pytest -q dev/tests/test_auth_guardrails.py dev/tests/test_marketplace_phase3_backend_authority.py dev/tests/test_marketplace_phase4_finance_truth.py dev/tests/test_marketplace_phase6_operational_backend.py dev/tests/test_marketplace_phase10_release_gate.py
cd dev/frontend
npm run test -- "src/app/plugins/page.test.tsx" "src/app/account/page.test.tsx" "src/app/seller/page.test.tsx" "src/app/seller/onboarding/page.test.tsx" "src/app/(admin)/admin/page.test.tsx"
```

Operational docs:

- `extra/reports/marketplace-phase10-release-checklist.md`
- `extra/reports/marketplace-phase10-support-runbook.md`
- `extra/reports/marketplace-phase10-finance-reconciliation-runbook.md`
- `extra/reports/marketplace-phase10-moderation-runbook.md`
- `extra/reports/marketplace-phase10-storage-abuse-runbook.md`
- `extra/reports/marketplace-phase10-incident-rollback-notes.md`

## CI runbook

The GitHub Actions workflow under `.github/workflows/ci.yml` uses the same
truthful commands as local development:

- `python dev/scripts/verify.py`
- `python dev/scripts/verify.py --only-focused-hardening`

If you need to reproduce CI locally, run:

```bash
python dev/scripts/dev.py verify
python dev/scripts/dev.py focused-hardening
```

## Compose runbook

Start the supported container stack in the foreground:

```bash
docker compose up --build
```

This launches:

- `web` on `http://localhost:3000`
- `api` on `http://localhost:8000`
- `engine` on `http://localhost:4096`

The compose stack is intentionally transparent:

- no restart policy hides crashes
- each service has a healthcheck
- logs stay attached unless you explicitly detach
- the backend runs with `JULIA_AUTH_MODE=mock` and `JULIA_AUTOSTART_OPENCODE=false`
  so the separate engine container remains the real engine authority

Useful follow-up commands:

```bash
docker compose logs -f api
docker compose logs -f web
docker compose logs -f engine
docker compose down
```

If you need production or hosted credentials, override the compose environment
values explicitly instead of editing the wrapper commands.
