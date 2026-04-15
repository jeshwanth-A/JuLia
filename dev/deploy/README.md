# Forge Beta 0.1 Deploy Contract

This directory freezes the production deployment shape for Forge beta `0.1`.

Operational source of truth for daily development, redeploys, restarts, and live-debug commands:

- `extra/docs/forge-production-runbook.md`

## Repository Bootstrap

The repository bootstrap path is part of the launch contract:

1. Initialize the local checkout on `main`.
2. Create the first production-safe baseline commit.
3. Create a **private** GitHub repository.
4. Attach the local checkout to that private GitHub remote.
5. Push `main` as the only deploy branch.

Clean first-push sequence:

```bash
git init -b main
git add .
git commit -m "chore: bootstrap forge beta deploy baseline"
git remote add origin git@github.com:<owner>/<repo>.git
git push -u origin main
```

Replace `<owner>/<repo>` with the real private GitHub repository location. The URL is intentionally not stored in-repo.

## Topology

- Public origin: `https://forgefora.com`
- Web app: `/`
- Backend API: `/api`
- Backend websocket paths: `/ws`
- Embedded engine proxy: `/opencode`
- Public ingress: `Caddy`
- Internal services: `web`, `api`, `engine`
- Optional operator profile: `observability` (`prometheus`, `loki`, `promtail`, `grafana`, `alertmanager`)

## Release Contract

- Repository: private GitHub
- Deploy branch: `main`
- Release flow: tag the vetted `main` commit, let GitHub publish immutable images and a release bundle, then deploy that tag on the host
- Remote host: DigitalOcean droplet
- Host OS: Ubuntu `24.04`
- Remote access: SSH keys only

Manual deploy command:

```bash
/srv/forge/bin/deploy-release.sh <release-tag>
```

Scripted rollback command:

```bash
/srv/forge/bin/rollback-release.sh [release-tag]
```

## Secrets Matrix

The production contract spans both app secrets and operator-only credentials.

| System | Required | Notes |
| --- | --- | --- |
| GitHub | `contents:read` release token and `packages:read` registry token | Needed to download immutable release bundles and pull GHCR images onto the server |
| Supabase | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Required for auth and account authority |
| Supabase SMTP | SMTP host, port, username, password, sender email | Required before public auth traffic |
| Google Cloud | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional for beta `0.1`; do not block launch if unavailable |
| DigitalOcean | operator token or console access | Provisioning and host management |
| DNS | registrar/provider credentials | Point `forgefora.com` to the droplet |
| Shared AI keys | optional | Keep disabled for user entitlement because beta `0.1` is BYOK-only |

## Persistence Split

- Supabase owns auth, account, and relational authority.
- The server-owned `forge_user_data` volume persists runtime files under `/app/user`.
- The server-owned `forge_engine_home` volume persists embedded engine state under `/home/julia/.local/share/opencode`.
- Caddy persists certificates and config in `caddy_data` and `caddy_config`.

## SMTP Rule

Supabase auth emails must use a real production SMTP provider before public traffic. Default/dev mail delivery is not acceptable for public beta.

## Google OAuth Rule

Google OAuth ships in beta `0.1` only if `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are ready before the backend auth gate closes. If they are not ready, the rest of auth still launches and Google login stays deferred.

## App Environment File

Start from `dev/deploy/.env.production.example` and keep the real `dev/deploy/.env.production` out of git.

Observability-specific values now live in that same file:

- `OBSERVABILITY_GRAFANA_ADMIN_USER`
- `OBSERVABILITY_GRAFANA_ADMIN_PASSWORD`
- `OBSERVABILITY_ALERT_WEBHOOK_URL`
- `JULIA_SENTRY_DSN`

## Server Bootstrap Metadata

Start from `dev/deploy/.env.server.example` for server-side release metadata such as:

- GitHub repository slug
- release-download and registry credentials
- server root, release, config, state, and bin paths
- compose project name

Keep the real `.env.server` out of git; the live copy belongs on the host under `/srv/forge/config/.env.server`.

## First Server Bootstrap

Copy `dev/deploy/` to the host and run:

```bash
bash dev/deploy/bootstrap-server.sh
```

`bootstrap-server.sh` prepares `/srv/forge/releases`, `/srv/forge/config`, `/srv/forge/state`, and `/srv/forge/bin`, installs the deploy/rollback/smoke scripts, and seeds `/srv/forge/config/.env.server` plus `/srv/forge/config/.env.production` from the checked-in examples.

## Normal Release Loop

The solo-developer release workflow is frozen in `dev/deploy/release-workflow.md` and mirrored in `.github/PULL_REQUEST_TEMPLATE.md`.

## Hosted Infrastructure Kit

Phase `5` operator assets live under `dev/deploy/phase5/`:

- `README.md` for the end-to-end provisioning runbook
- `bootstrap_host.sh` for Ubuntu `24.04` host bootstrap
- `verify_host.sh` for on-host verification after DNS and SMTP setup

These assets freeze the DigitalOcean, Spaceship, SSH, firewall, persistent-volume, and Supabase SMTP path that sits in front of the production deploy command.

## Phase 6 Launch Gate

Phase `6` verification is the production launch gate. Run it after host provisioning, env loading, and the first `main` deploy:

```bash
python dev/scripts/forge_phase6_launch_runner.py
```

The launch gate writes its latest report to `extra/reports/forge-phase6-launch-gate-latest.md` and references:

- `extra/reports/forge-phase6-launch-smoke-checklist.md`
- `extra/reports/forge-phase6-rollback-steps.md`

Use those artifacts to record the real `forgefora.com` smoke pass, the founder/admin bootstrap check, and the rollback target for the currently deployed commit.

## Phase 7 Cutover And Early Operations

Phase `7` starts only after the Phase `6` launch gate is green.

Run the cutover capture after the launch tag, backup choice, and uptime target are known:

```bash
python dev/scripts/forge_phase7_cutover_runner.py --launch-tag forge-beta-0.1-launch --server-host <droplet-ip-or-name>
```

The Phase `7` operator kit is:

- `dev/deploy/phase7/README.md`
- `extra/reports/forge-phase7-cutover-checklist.md`
- `extra/reports/forge-phase7-first-24h-rollback-note.md`
- `extra/reports/forge-phase7-live-ops-latest.md`

Use it to freeze:

- the GitHub launch tag for the live commit
- the DigitalOcean backup or snapshot choice
- the uptime monitor target, preferably `https://forgefora.com/health`
- the exact live config record with domain, server host, branch, and commit hash
- the founder admin path for `aiearngrok@gmail.com`
- the signup-order account numbering and identity behavior
- the first `24` hours rollback note and watch list
- the Grafana/admin access path and alert webhook used for the first production window

## Phase 8 Monetization Contract Freeze

Phase `8` is the first beta `0.2` contract freeze. It does not change the beta `0.1` live stack. It freezes the first paid plan lineup, the Stripe billing choice, the monthly subscription model, and the rule that the base identity card stays free.

Capture the latest repo-level monetization freeze snapshot with:

```bash
python dev/scripts/forge_phase8_monetization_runner.py
```

The Phase `8` contract set is:

- `extra/jplan/forge-beta-0.2-monetization-plan.md`
- `extra/docs/adr/forge-beta-0.2-monetization-doctrine-v1.md`
- `extra/docs/forge-beta-0.2-pricing-and-billing.md`
- `extra/reports/forge-phase8-monetization-freeze-latest.md`
