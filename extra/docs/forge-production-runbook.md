# Forge Production Runbook

This document is the canonical operator guide for developing, pushing, deploying,
restarting, and debugging Forge.

Use this file whenever a future agent needs to understand how Forge runs in
production and how code moves from the laptop to the live site.

## Current Production Facts

- Public site: `https://forgefora.com`
- Production host: Azure Ubuntu VM
- Public IP: `20.193.252.114`
- SSH user: `azureuser`
- GitHub repo: `https://github.com/jeshwanth-A/forgefora`
- Deploy branch: `main`
- Reverse proxy: Dockerized `caddy`
- Runtime stack: `web`, `api`, `engine`, `caddy`
- Production compose file: `docker-compose.prod.yml`
- Production env file on server: `/srv/forge/config/.env.production`
- Production app root on server: `/srv/forge/app`

## Mental Model

There are two places that matter:

1. Your laptop
2. The Azure VM

### What runs on your laptop

- editing code
- local tests
- git commit and push
- `ssh` and `scp` commands

### What runs on the Azure VM

- Docker containers
- Caddy
- the live Forge site
- the production API
- the embedded engine

Important rule:

- You run `ssh ... "..."` commands from your laptop.
- The command inside the quotes runs on the Azure VM.

That means you do **not** need to open a manual terminal in the Azure portal for
normal deploy work.

## Key Paths

### Local paths

- Repo root: `C:\Users\jeshw\Downloads\dev\JuLia`
- Azure key file: `C:\Users\jeshw\Downloads\dev\JuLia\extra\forgefora-prod-01_key.pem`

### Server paths

- App checkout: `/srv/forge/app`
- Production env file: `/srv/forge/config/.env.production`

## One-Time Bootstrap Meaning

"Bootstrap" means the first-time server preparation.

Bootstrap does this:

1. installs Docker
2. installs Docker Compose
3. installs Caddy
4. configures firewall
5. creates `/srv/forge`
6. creates Docker volumes

Bootstrap is **not** the normal daily deploy command.

## Daily Development Flow

This is the normal flow every time you change code.

1. edit code locally
2. run local verification
3. commit locally
4. push to GitHub `main`
5. redeploy to Azure
6. verify the live site

## Local Development Commands

Run from the repo root unless otherwise noted.

### Backend verification

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia
python dev/scripts/verify.py
```

### Frontend tests

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia\dev\frontend
npm run test
```

### Frontend production build

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia\dev\frontend
npm run build
```

### Local git push flow

```powershell
cd C:\Users\jeshw\Downloads\dev\JuLia
git status
git add -u
git add <new-files-if-needed>
git commit -m "your message"
git push origin main
```

## Production Deploy Flow

### 1. Set the SSH key variable

Run this once in the PowerShell session:

```powershell
$KEY="C:\Users\jeshw\Downloads\dev\JuLia\extra\forgefora-prod-01_key.pem"
```

### 2. Build an archive from the latest committed code

```powershell
$ARCHIVE="$env:TEMP\forgefora-deploy.tar"
cd C:\Users\jeshw\Downloads\dev\JuLia
git archive --format=tar -o $ARCHIVE HEAD
```

### 3. Copy the archive to the VM

```powershell
scp -i $KEY $ARCHIVE azureuser@20.193.252.114:/tmp/forgefora-deploy.tar
```

### 4. Replace the server app directory with the latest committed snapshot

```powershell
ssh -i $KEY azureuser@20.193.252.114 "sudo rm -rf /srv/forge/app && sudo mkdir -p /srv/forge/app && sudo tar -xf /tmp/forgefora-deploy.tar -C /srv/forge/app && sudo chown -R azureuser:azureuser /srv/forge/app && rm -f /tmp/forgefora-deploy.tar"
```

### 5. Rebuild and restart the production stack

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml up -d --build"
```

### 6. Remove the local temporary archive

```powershell
Remove-Item $ARCHIVE -Force
```

That is the canonical deploy path.

## What "start server" means now

The server is already running continuously on the Azure VM.

So in normal use:

- there is no separate magical server-start command on your laptop
- the production app is started by Docker Compose on the VM

The practical commands are:

### Check running services

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml ps"
```

### Restart with rebuild

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml up -d --build"
```

### Stop the stack

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml down"
```

### Read logs

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml logs --tail=200"
```

### Read logs for one service

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml logs web --tail=200"
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml logs api --tail=200"
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml logs engine --tail=200"
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml logs caddy --tail=200"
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

### Public site headers

```powershell
curl.exe -I https://forgefora.com
```

### Remote container status

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml ps"
```

## Production Environment Source Of Truth

The live production environment file is on the server at:

```text
/srv/forge/config/.env.production
```

If env values need to change:

1. edit or replace that file on the server
2. rerun:

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml up -d --build"
```

## Common Situations

### 1. Site is up but login is weird

Check:

```powershell
curl.exe -I https://forgefora.com/login
curl.exe -i https://forgefora.com/api/auth/me
```

If the page flickers only in one browser:

1. try Incognito
2. clear site data for `forgefora.com`

### 2. Deploy succeeds but site still shows old behavior

Usually one of these is true:

1. latest code was not committed before `git archive`
2. the new code was not copied to `/srv/forge/app`
3. the container was not rebuilt

Fix by rerunning the full deploy flow in this document.

### 3. Caddy default page appears

That means the host-level system Caddy is serving instead of the Dockerized Caddy.

Fix:

```powershell
ssh -i $KEY azureuser@20.193.252.114 "sudo systemctl disable --now caddy"
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml up -d --build"
```

### 4. One container is unhealthy

Inspect just that service:

```powershell
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml ps -a"
ssh -i $KEY azureuser@20.193.252.114 "cd /srv/forge/app && sudo docker compose --env-file /srv/forge/config/.env.production -f docker-compose.prod.yml logs <service> --tail=200"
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
2. push to `origin/main`
3. deploy by archive copy to `/srv/forge/app`
4. restart with Docker Compose on the Azure VM
5. verify `https://forgefora.com/health`

This is the canonical Forge production workflow.
