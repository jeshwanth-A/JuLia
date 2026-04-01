# Forge Beta 0.1 Deploy Contract

This directory freezes the production deployment shape for Forge beta `0.1`.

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

## Release Contract

- Repository: private GitHub
- Deploy branch: `main`
- Release flow: manual operator deploy after `main` is updated
- Remote host: DigitalOcean droplet
- Host OS: Ubuntu `24.04`
- Remote access: SSH keys only

Manual deploy command:

```bash
docker compose -f docker-compose.prod.yml --env-file dev/deploy/.env.production up -d --build
```

Scripted server deploy:

```bash
bash dev/deploy/deploy-main.sh
```

## Secrets Matrix

The production contract spans both app secrets and operator-only credentials.

| System | Required | Notes |
| --- | --- | --- |
| GitHub | private repo access key or operator credentials | Needed to pull the private repository onto the server |
| Supabase | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Required for auth and account authority |
| Supabase SMTP | SMTP host, port, username, password, sender email | Required before public auth traffic |
| Google Cloud | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional for beta `0.1`; do not block launch if unavailable |
| DigitalOcean | operator token or console access | Provisioning and host management |
| DNS | registrar/provider credentials | Point `forgefora.com` to the droplet |
| Shared AI keys | optional | Keep disabled for user entitlement because beta `0.1` is BYOK-only |

## Persistence Split

- Supabase owns auth, account, and relational authority.
- The server-owned `forge_user_data` volume persists runtime files under `/app/user`.
- The server-owned `forge_engine_home` volume persists embedded engine state.
- Caddy persists certificates and config in `caddy_data` and `caddy_config`.

## SMTP Rule

Supabase auth emails must use a real production SMTP provider before public traffic. Default/dev mail delivery is not acceptable for public beta.

## Google OAuth Rule

Google OAuth ships in beta `0.1` only if `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are ready before the backend auth gate closes. If they are not ready, the rest of auth still launches and Google login stays deferred.

## App Environment File

Start from `dev/deploy/.env.production.example` and keep the real `dev/deploy/.env.production` out of git.

## Server Bootstrap Metadata

Start from `dev/deploy/.env.server.example` for non-secret server-side defaults such as:

- private GitHub SSH remote URL
- checkout path on the server
- deploy branch, frozen to `main`

Keep the real `dev/deploy/.env.server` out of git even though it should not contain application secrets.

## First Server Bootstrap

The first server-side bootstrap is:

```bash
cp dev/deploy/.env.server.example dev/deploy/.env.server
cp dev/deploy/.env.production.example dev/deploy/.env.production
# Fill in both files, then:
bash dev/deploy/bootstrap-server.sh
```

`bootstrap-server.sh` clones the private GitHub repository onto the host without guessing the remote URL, and `deploy-main.sh` fast-forwards `main` before rebuilding the production stack.

## Normal Release Loop

The solo-developer release workflow is frozen in `dev/deploy/release-workflow.md` and mirrored in `.github/PULL_REQUEST_TEMPLATE.md`.

## Hosted Infrastructure Kit

Phase `5` operator assets live under `dev/deploy/phase5/`:

- `README.md` for the end-to-end provisioning runbook
- `bootstrap_host.sh` for Ubuntu `24.04` host bootstrap
- `verify_host.sh` for on-host verification after DNS and SMTP setup

These assets freeze the DigitalOcean, GoDaddy, SSH, firewall, persistent-volume, and Supabase SMTP path that sits in front of the production deploy command.
