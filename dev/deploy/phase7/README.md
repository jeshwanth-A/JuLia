# Forge Beta 0.1 Public Cutover and Early Operations

This runbook operationalizes phase `7` of the Forge beta `0.1` launch plan. It starts only after the Phase `6` launch gate is green.

## Frozen Inputs

- Launch branch: `main`
- Launch tag prefix: `forge-beta-0.1`
- Public domain: `forgefora.com`
- Public URL: `https://forgefora.com`
- Preferred uptime target: `https://forgefora.com/health`
- Backup floor: DigitalOcean automated backups or a pre-launch droplet snapshot
- Founder admin email: `aiearngrok@gmail.com`
- Founder identity follows normal signup allocation and receives the admin role by email.
- First member numbers follow actual signup order with no reserved usernames or forge names.
- First supervised window: `24` hours
- First-window watch areas: auth failures, SMTP delivery, quota enforcement, storage growth

## Operator Inputs

- A green Phase `6` report in `extra/reports/forge-phase6-launch-gate-latest.md`
- GitHub access for tags and release metadata
- DigitalOcean console access for backups or snapshots
- Access to the uptime monitoring tool used for beta `0.1`
- SSH access to the production droplet
- The final launch tag name
- The production host label or droplet IP to record in the live config report

## 1. Reconfirm the Phase 6 launch gate

Before the site is announced publicly:

```bash
python dev/scripts/forge_phase6_launch_runner.py
```

If the gate is not green, stop. Phase `7` is not a substitute for Phase `6`.

## 2. Tag the launch commit

Tag the exact commit that is live on `forgefora.com`:

```bash
git checkout main
git pull --ff-only origin main
git tag -a forge-beta-0.1-launch -m "Forge beta 0.1 public launch"
git push origin forge-beta-0.1-launch
```

Use a more specific suffix if needed, but keep the `forge-beta-0.1` prefix.

## 3. Turn on backups or take a droplet snapshot

In DigitalOcean, do one of the following before public announcement:

- Enable automated backups for the production droplet.
- Take and label a manual droplet snapshot for the live build.

Record which path was used in the live-ops report.

## 4. Turn on a basic uptime monitor

Configure a simple HTTP monitor against:

- Preferred: `https://forgefora.com/health`
- Fallback: `https://forgefora.com/`

The monitor should alert on persistent HTTP failure or timeout, not on a single transient miss.

## 5. Record the exact live config

Capture the phase `7` live-ops report after the tag, backup choice, and monitor target are known:

```bash
python dev/scripts/forge_phase7_cutover_runner.py --launch-tag forge-beta-0.1-launch --server-host <droplet-ip-or-name> --operator "<name>"
```

This writes `extra/reports/forge-phase7-live-ops-latest.md` and bundles:

- the exact live config record
- the phase `7` cutover checklist
- the first-24-hours rollback note
- the current git commit, branch, and tags pointing at `HEAD`

## 6. Publish publicly

- Confirm `https://forgefora.com` is already serving the tagged build.
- Make the site publicly reachable without invite-only messaging or DNS holdbacks.
- Keep the monitor running before posting the link publicly.

## 7. Founder and identity checks

- Create or invite `aiearngrok@gmail.com` if the founder admin account has not been claimed yet.
- Confirm the founder path receives the admin role and the first available member number when created first.
- Confirm later accounts receive the next available member number and can choose any non-conflicting username or forge name.

## 8. Supervise the first production window

During the first `24` hours, watch for:

- auth failures or session churn
- SMTP delivery issues for signup and reset flows
- quota errors, especially around the `500 MB` free-tier cap
- unexpected storage growth on `forge_user_data` or `forge_engine_home`

Keep `extra/reports/forge-phase7-first-24h-rollback-note.md` ready during this window.

## 9. Phase 7 exit checklist

- The launch commit is tagged in GitHub
- Backup coverage is enabled or a droplet snapshot exists
- A basic uptime monitor is active
- `extra/reports/forge-phase7-live-ops-latest.md` records the exact live config
- `forgefora.com` is public
- The founder admin path is confirmed or invited
- The first `24` hours are actively supervised with the rollback note ready
