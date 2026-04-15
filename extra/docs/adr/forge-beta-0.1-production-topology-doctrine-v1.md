# ADR: Forge Beta 0.1 Production Topology Doctrine — v1

Status: **Frozen**
Date: 2026-04-01
Scope: Freezes the Forge beta 0.1 production topology, reverse-proxy routing, release flow, host stack, secrets contract, and storage split so implementation phases build toward one deployable shape.

Master plan reference: `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
Depends on: `JuLia/extra/docs/adr/forge-beta-0.1-identity-doctrine-v1.md`

---

## 1  Source of Truth

This ADR is the active source of truth for the Forge beta 0.1 deployment contract.

Authority order:

1. This ADR for production topology and release-contract decisions.
2. `forge-beta-0.1-launch-plan.md` for sequencing and exit criteria.
3. Versioned deploy artifacts in the repository:
   - `docker-compose.prod.yml`
   - `Caddyfile`
   - `dev/deploy/README.md`
   - `dev/deploy/.env.production.example`

---

## 2  Frozen Public Origin and Routing

Forge beta 0.1 ships behind one public origin:

- Public origin: `https://forgefora.com`
- Web app: `/`
- Backend API: `/api`
- Backend websocket entrypoints: `/ws`
- Embedded engine proxy prefix: `/opencode`

The `/opencode` prefix is a deliberate implementation freeze. Existing frontend engine clients already expect a direct engine base URL, and this prefix keeps the engine behind the same HTTPS origin without exposing a second public host or port.

Route contract:

| Public path | Upstream | Notes |
|---|---|---|
| `/` | Next.js web app | Primary user app |
| `/api/*` | FastAPI backend | REST APIs |
| `/ws/*` | FastAPI backend | Websocket upgrades |
| `/opencode/*` | Embedded engine | Same-origin engine proxy with prefix stripped |
| `/health` | FastAPI backend | Host-level health probe |

No second public frontend domain, public API domain, or public engine domain is allowed in beta 0.1.

---

## 3  Frozen Release Flow

The initial release workflow is intentionally simple, but it is now immutable:

- Repository hosting is a **private GitHub repository**.
- Production deploys come **only from `main`**.
- Development work happens before merge.
- Deployment is **manual**, initiated by the operator after a vetted `main` commit is tagged.
- GitHub Actions publishes immutable container images plus a versioned release bundle for each deploy tag.
- The deploy action on the server is `/srv/forge/bin/deploy-release.sh <release-tag>`.

This is a launch contract, not a full continuous-deployment commitment. The operator still promotes releases manually, but production no longer rebuilds from a mutable checkout.

---

## 4  Frozen Production Host Stack

Beta 0.1 production host decisions:

- Host provider: **DigitalOcean**
- OS: **Ubuntu 24.04**
- Runtime stack: **Docker**, **Docker Compose**, **Caddy**
- Remote access: **SSH keys only**

The backend, web app, and embedded engine run as containers on the same host. Caddy is the only public ingress.

---

## 5  Frozen Secrets Contract

The secrets matrix is frozen by system:

| System | Required secrets or credentials | Notes |
|---|---|---|
| GitHub | release-download token and package-read token | Needed for downloading immutable release bundles and pulling GHCR images onto the server |
| Supabase | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Required for production auth and account authority |
| Supabase SMTP | SMTP host, port, username, password, sender email | Required before public traffic for auth emails |
| Google Cloud | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Conditional only; ships in beta 0.1 if ready before the auth gate closes |
| DigitalOcean | operator token or console access | Needed for provisioning and later automation, not injected into app containers |
| DNS provider | operator credentials | Needed to point `forgefora.com` at the host |
| Shared AI providers | optional provider keys | Not part of beta 0.1 user entitlement because the beta is BYOK-only |

Rules:

- Supabase auth emails must not go live on default/dev mail delivery.
- Google OAuth does not block launch if the credentials are not ready in time.
- Shared platform AI keys remain optional and are not advertised to public users in beta 0.1.

---

## 6  Frozen Persistence Split

Storage authority is split deliberately:

- **Supabase** owns authentication, account identity, and durable account-backed relational data.
- The **Forge server** owns managed runtime files, engine state, and runtime filesystem artifacts.
- Free-tier storage enforcement still applies to the server-managed runtime side.

Container persistence contract:

| Persistent surface | Storage owner |
|---|---|
| account/auth data | Supabase |
| runtime files under `user/` | server volume |
| embedded engine state | server volume |
| TLS state | Caddy volumes |

---

## 7  Code-Level Anchors

This doctrine is frozen in the repository through:

- `dev/backend/forge_config.py` for importable deployment constants.
- `docker-compose.prod.yml` for the production container shape.
- `Caddyfile` for the reverse-proxy contract.
- `dev/deploy/README.md` for the operator runbook and secrets matrix.
- `dev/deploy/.env.production.example` for the production app-environment contract.

---

## 8  Exit Criteria Checklist

- [x] One public origin is frozen at `https://forgefora.com`.
- [x] Reverse-proxy path ownership is frozen for `/`, `/api`, `/ws`, and `/opencode`.
- [x] Manual promotion of tagged immutable releases is frozen as the initial release flow.
- [x] Private GitHub bootstrap path is frozen.
- [x] DigitalOcean is frozen as the first host.
- [x] Ubuntu 24.04 + Docker + Docker Compose + Caddy is frozen.
- [x] SSH-key-only remote access is frozen.
- [x] Secrets matrix is frozen by system.
- [x] Supabase SMTP requirement is frozen before public auth traffic.
- [x] Google OAuth remains conditional and non-blocking.
- [x] Persistent-storage ownership is frozen between Supabase and server-managed runtime files.

---

*Document version: 1.0 — Phase 1 Forge beta 0.1 production topology and release-contract freeze*
