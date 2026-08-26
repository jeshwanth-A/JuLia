# Forge Production Runbook

This document is the canonical operator guide for developing, tagging, deploying, rolling back, and debugging Forge.

Use this file whenever a future agent needs to understand how code moves from the laptop to the live site.

## Current Production Facts

- Public site: `https://forgefora.com`
- Production host shape: DigitalOcean Ubuntu `24.04` droplet
- Deploy branch: `main`
- Release trigger: git tag on the vetted `main` commit
- Release artifact: `forge-release-<tag>.tar.gz` GitHub release bundle
- Runtime stack: `web`, `api`, `engine`, `caddy`
- Observability profile: `prometheus`, `loki`, `promtail`, `grafana`, `alertmanager`
- Production env file on server: `/srv/forge/config/.env.production`
- Server release metadata file: `/srv/forge/config/.env.server`
- Current live release symlink: `/srv/forge/current`
- Release inventory directory: `/srv/forge/releases`
- Server operator scripts: `/srv/forge/bin`

## Mental Model

There are two places that matter:

1. Your laptop
2. The production droplet

### What runs on your laptop

- editing code
- local verification
- git commit, merge, tag, and push
- `ssh` and `scp` commands

### What runs on the production droplet

- Docker containers
- the Dockerized Caddy edge
- the live Forge site
- the immutable release bundle for the current tag

Important rule:

- The server never rebuilds production images from a mutable checkout.
- The server only downloads tagged release bundles and pulls pinned images.

## Key Paths

### Local paths

- Repo root: `C:\Users\jeshw\Downloads\dev\JuLia`
- Operator SSH key: `C:\Users\jeshw\Downloads\dev\JuLia\extra\deploy\forgefora-prod-01_key.pem`

### Server paths

- Release directory root: `/srv/forge/releases`
- Current live release: `/srv/forge/current`
- Production env file: `/srv/forge/config/.env.production`
- Server env file: `/srv/forge/config/.env.server`
- Operator commands: `/srv/forge/bin`

## One-Time Bootstrap

Bootstrap is the first-time server preparation. It does not deploy the app itself.

Bootstrap does this:

1. installs Docker
2. installs the Docker Compose plugin
3. installs Caddy
4. disables the host-level `caddy` service so the Dockerized edge owns `80` and `443`
5. creates `/srv/forge/releases`, `/srv/forge/config`, `/srv/forge/backups`, `/srv/forge/state`, and `/srv/forge/bin`
6. creates the persistent Docker volumes
7. installs the release deploy, rollback, smoke-check, and current-stack scripts

Example bootstrap flow from the operator workstation:

```powershell
$KEY="C:\Users\jeshw\Downloads\dev\JuLia\extra\deploy\forgefora-prod-01_key.pem"
$HOST="<ssh-user>@<droplet-ip>"
scp -i $KEY -r C:\Users\jeshw\Downloads\dev\JuLia\dev\deploy $HOST:/tmp/forge-deploy
ssh -i $KEY $HOST "cd /tmp/forge-deploy && bash bootstrap-server.sh"
```

Then fill in:

- `/srv/forge/config/.env.server`
- `/srv/forge/config/.env.production`

## Daily Development Flow

1. edit code locally
2. run local verification
3. commit and push the branch
4. merge into `main`
5. tag the deployable `main` commit
6. wait for the GitHub release workflow to publish the bundle and images
7. deploy that exact tag on the droplet
8. run smoke checks

## Local Development Commands

### Verification

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia
python dev/scripts/verify.py
```

### Frontend tests

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia\dev\frontend
npm run test
```

### Tag and push a release

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia
git checkout main
git pull --ff-only origin main
git tag -a forge-beta-0.1-launch -m "Forge beta 0.1 launch"
git push origin forge-beta-0.1-launch
```

## Production Deploy Flow

Set these once in the PowerShell session:

```powershell
$KEY="C:\Users\jeshw\Downloads\dev\JuLia\extra\deploy\forgefora-prod-01_key.pem"
$HOST="<ssh-user>@<droplet-ip>"
$RELEASE_TAG="forge-beta-0.1-launch"
```

Deploy the tagged immutable release:

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/deploy-release.sh $RELEASE_TAG"
```

Run the post-deploy smoke checks again if needed:

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/smoke-check.sh"
```

That is the canonical deploy path.

## Common Operator Commands

### Check running services

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh ps"
```

### Re-apply the current release after env-only changes

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh up -d --remove-orphans"
ssh -i $KEY $HOST "/srv/forge/bin/smoke-check.sh"
```

### Stop the stack

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh down"
```

### Read logs

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh logs --tail=200"
```

### Read logs for one service

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh logs web --tail=200"
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh logs api --tail=200"
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh logs engine --tail=200"
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh logs caddy --tail=200"
```

### Observability dashboard

```powershell
ssh -i $KEY $HOST "-L 3001:127.0.0.1:3001"
```

Then open `http://127.0.0.1:3001` locally.

See `dev/deploy/observability/` for the checked-in dashboard and alerting
config, and `GLANCE.md` for the current high-level observability and deployment
context.

### Roll back

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/rollback-release.sh"
```

## Health Checks

### Public health

```powershell
curl.exe https://forgefora.com/health
```

Expected response:

```json
{"status":"ok"}
```

### Public readiness

```powershell
curl.exe https://forgefora.com/ready
```

### Authenticated engine proxy

```powershell
curl.exe -H "Authorization: Bearer <token>" https://forgefora.com/api/runtime/opencode/global/health
```

### Remote smoke checks

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/smoke-check.sh"
```

## Production Environment Source Of Truth

The live production environment file is:

```text
/srv/forge/config/.env.production
```

The live server release metadata file is:

```text
/srv/forge/config/.env.server
```

If env values need to change:

1. edit the appropriate file on the server
2. re-apply the current release
3. rerun smoke checks

## Common Situations

### 1. Site is up but login is weird

Check:

```powershell
curl.exe -I https://forgefora.com/login
curl.exe -i https://forgefora.com/api/auth/me
ssh -i $KEY $HOST "/srv/forge/bin/smoke-check.sh"
```

If the page flickers only in one browser:

1. try Incognito
2. clear site data for `forgefora.com`

### 2. Deploy succeeded but the site still shows old behavior

Usually one of these is true:

1. the wrong release tag was deployed
2. the GitHub release workflow had not finished publishing the bundle and images
3. the server is still on the last known good release after an automatic rollback

Check:

```powershell
ssh -i $KEY $HOST "cat /srv/forge/state/current-release.txt"
ssh -i $KEY $HOST "cat /srv/forge/state/last-known-good-release.txt"
```

### 3. Caddy default page appears

That means the host-level system Caddy is serving instead of the Dockerized Caddy edge.

Fix:

```powershell
ssh -i $KEY $HOST "sudo systemctl disable --now caddy"
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh up -d --remove-orphans"
ssh -i $KEY $HOST "/srv/forge/bin/smoke-check.sh"
```

### 4. One container is unhealthy

Inspect the stack and service logs:

```powershell
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh ps -a"
ssh -i $KEY $HOST "/srv/forge/bin/current-stack.sh logs <service> --tail=200"
```

Replace `<service>` with `web`, `api`, `engine`, or `caddy`.

## Founder Auth Notes

- Founder email: `aiearngrok@gmail.com`
- Founder should receive the admin role
- Founder should get the first member number if created before other accounts

If the founder account does not exist yet, use **signup** first, not login.

## What Future Agents Should Assume

Unless the user says otherwise, future agents should assume:

1. develop locally in `C:\Users\jeshw\Downloads\dev\JuLia`
2. merge deployable changes into `main`
3. cut a tag for every production release
4. deploy with `/srv/forge/bin/deploy-release.sh <tag>`
5. roll back with `/srv/forge/bin/rollback-release.sh`
6. verify `https://forgefora.com/health`

This is the canonical Forge production workflow.
