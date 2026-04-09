# Forge Phase 7 Cutover and Early Operations

- Generated: `2026-04-01T16:54:02+00:00`
- Status: `ready`
- Public status: `pending`
- Operator: `<operator>`
- Launch tag: `forge-beta-0.1-launch`
- Live URL: `https://forgefora.com`
- Uptime monitor URL: `https://forgefora.com/health`
- Backup mode: `digitalocean_backups`
- Phase 6 report: `extra\reports\forge-phase6-launch-gate-latest.md`
- Phase 6 status: `passed`

## Exact Live Config

- Domain: `forgefora.com`
- Public origin: `https://forgefora.com`
- Release branch: `main`
- Current branch: `main`
- Commit hash: `38d4dd51562c0fe7ed8c79484446501472cd40a1`
- Launch tag: `forge-beta-0.1-launch`
- Tags at `HEAD`: `(none)`
- Server provider: `digitalocean`
- Server host: `<digitalocean-droplet>`
- Backup mode: `digitalocean_backups`
- Uptime monitor: `basic-http`
- Uptime target: `https://forgefora.com/health`
- Uptime fallback: `https://forgefora.com`
- Runtime volumes: `forge_user_data, forge_engine_home`
- App env file: `dev/deploy/.env.production`
- Server env file: `dev/deploy/.env.server`
- Founder admin email: `aiearngrok@gmail.com`
- Account identity numbering follows actual signup order with no reserved usernames or forge names.
- First supervised window: `24 hours`

## Public Cutover Checklist

# Forge Phase 7 Public Cutover Checklist

Date:
Launch tag:
Deployed commit:
Operator:
Environment: `production`

## Cutover actions

- [ ] The Phase `6` launch gate is green in `extra/reports/forge-phase6-launch-gate-latest.md`.
- [ ] The launch commit is tagged in GitHub with a `forge-beta-0.1` tag.
- [ ] DigitalOcean automated backups are enabled or a pre-launch droplet snapshot is recorded.
- [ ] A basic uptime monitor is active against `https://forgefora.com/health` or `https://forgefora.com/`.
- [ ] The exact live config record includes the domain, server host, launch tag, release branch, commit hash, and env-file sources.
- [ ] `https://forgefora.com` is serving the tagged build publicly.
- [ ] `aiearngrok@gmail.com` exists or has a pending founder-admin invite.
- [ ] Account member numbers and identity selection follow actual signup order with no reserved exceptions.

## First Production Window

- [ ] Auth failures are watched during the first `24` hours.
- [ ] Supabase SMTP delivery is watched during the first `24` hours.
- [ ] Quota failures around the free `500 MB` cap are watched during the first `24` hours.
- [ ] Storage growth is watched for `forge_user_data` and `forge_engine_home`.
- [ ] `extra/reports/forge-phase7-first-24h-rollback-note.md` is open and ready.

## Sign-off

- Public launch time:
- Backup mode:
- Uptime monitor:
- Founder admin status:
- Notes:

## First 24 Hours Rollback Note

# Forge Phase 7 First-24-Hours Rollback Note

Use this note during the first `24` hours after Forge beta `0.1` goes public. It is a rapid-reference companion to `extra/reports/forge-phase6-rollback-steps.md`, not a replacement for it.

## First 24 hours rollback triggers

- Login, signup, forgot-password, or reset-password failures for real users.
- Supabase SMTP delivery degradation or missing auth emails.
- Account identity assignment landing on the wrong member number or conflicting username/forge name.
- Storage writes failing below the expected free `500 MB` cap, or unbounded storage growth past expectations.
- Public routing leaking seller, admin, store, packages, or plugins flows instead of the beta `0.1` `Coming soon` state.

## Immediate capture before rollback

- Current bad commit:
- Launch tag:
- Last known good commit or tag:
- Time the incident started:
- Time rollback started:
- Incident summary:

## Fast rollback path

1. Open `extra/reports/forge-phase6-rollback-steps.md`.
2. SSH into the production host.
3. Confirm the currently deployed commit and the intended rollback target.
4. Rebuild and restart the known-good production stack:

```bash
docker compose -f docker-compose.prod.yml --env-file dev/deploy/.env.production up -d --build --remove-orphans
```

5. Re-check `https://forgefora.com`, login, account card, and one workspace boot before closing the incident.

## After the rollback

- Keep the uptime monitor running.
- Record whether the failure centered on auth, SMTP, quota, or storage growth.
- Decide whether `main` needs a revert commit before the next deploy attempt.

## Command Output

### Current commit

- Cwd: `.`
- Exit code: `0`
- Command: `git rev-parse HEAD`

### stdout

```text
38d4dd51562c0fe7ed8c79484446501472cd40a1
```

### stderr

```text
(empty)
```

### Current branch

- Cwd: `.`
- Exit code: `0`
- Command: `git branch --show-current`

### stdout

```text
main
```

### stderr

```text
(empty)
```

### Tags at HEAD

- Cwd: `.`
- Exit code: `0`
- Command: `git tag --points-at HEAD`

### stdout

```text
(empty)
```

### stderr

```text
(empty)
```

### Working tree status

- Cwd: `.`
- Exit code: `0`
- Command: `git status --short`

### stdout

```text
M README.md
 M dev/backend/forge_config.py
 M dev/backend/services/auth_service.py
 M dev/backend/services/persistence_service.py
 M dev/deploy/.env.production.example
 M dev/deploy/README.md
 M dev/frontend/src/app/account/page.test.tsx
 M dev/frontend/src/app/account/page.tsx
 M dev/frontend/src/app/auth-guardrails.test.tsx
 M dev/frontend/src/app/plugins/page.test.tsx
 M dev/frontend/src/app/plugins/page.tsx
 M dev/frontend/src/lib/api.ts
 M dev/scripts/dev.py
 M dev/scripts/verify.py
 M dev/tests/integration/test_api_routes_integration.py
 M dev/tests/test_forge_phase2_backend_authority.py
 M extra/legacy-cutover/root-dirs/apps/api/forge_config.py
 M extra/legacy-cutover/root-dirs/apps/api/services/auth_service.py
 M extra/legacy-cutover/root-dirs/apps/api/services/persistence_service.py
?? dev/deploy/phase7/
?? dev/scripts/forge_phase6_launch_runner.py
?? dev/scripts/forge_phase7_cutover_runner.py
?? dev/tests/test_forge_phase6_launch_contract.py
?? dev/tests/test_forge_phase6_launch_smoke.py
?? dev/tests/test_forge_phase7_cutover_contract.py
?? extra/docs/adr/forge-beta-0.1-cutover-operations-doctrine-v1.md
?? extra/reports/forge-phase6-launch-gate-latest.md
?? extra/reports/forge-phase6-launch-smoke-checklist.md
?? extra/reports/forge-phase6-rollback-steps.md
?? extra/reports/forge-phase7-cutover-checklist.md
?? extra/reports/forge-phase7-first-24h-rollback-note.md
?? extra/reports/forge-phase7-live-ops-latest.md
```

### stderr

```text
(empty)
```
