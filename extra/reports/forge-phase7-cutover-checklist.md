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
- [ ] `aiearngrok@gmail.com` exists or has a pending founder-admin invite for username `j` and member `0`.
- [ ] The reserved `a` / member `1` path remains private until Aishwarya is ready to claim it.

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
