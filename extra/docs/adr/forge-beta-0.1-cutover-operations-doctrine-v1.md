# Forge Beta 0.1 Cutover Operations Doctrine v1

Status: Accepted
Owner: Jeshwanth
Scope: Freezes the public beta `0.1` cutover and first-window operator contract for Forge after the Phase `6` launch gate is green.

Master plan reference: `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
Depends on:
- `JuLia/extra/docs/adr/forge-beta-0.1-production-topology-doctrine-v1.md`
- `JuLia/extra/docs/adr/forge-beta-0.1-hosted-infrastructure-doctrine-v1.md`

## Decision Order

When there is a conflict, follow this order:

1. This doctrine for public cutover and early operations.
2. `forge-beta-0.1-hosted-infrastructure-doctrine-v1.md` for host, DNS, TLS, and SMTP constraints.
3. `forge-beta-0.1-production-topology-doctrine-v1.md` for deploy shape, secrets, and branch policy.
4. `forge-beta-0.1-launch-plan.md` for sequencing and exit criteria.
5. Versioned cutover assets in `dev/deploy/phase7/` and `extra/reports/forge-phase7-*`.

## Frozen Decisions

### Launch Tag and Release Provenance

- The public beta launch commit must be tagged after the Phase `6` launch gate is green.
- Launch tags use the prefix `forge-beta-0.1`.
- The exact live record must include the launch tag, deployed commit hash, live domain, server host, release branch, and uptime target.

### Backup and Recovery Floor

- The production droplet must have either automated DigitalOcean backups or an explicit pre-launch droplet snapshot before public announcement.
- Backup state is an operator-owned safety floor, not an optional post-launch cleanup task.
- The first-24-hours rollback note must stay ready beside the Phase `6` rollback steps.

### Uptime Monitoring Floor

- A basic uptime monitor must be active before public announcement.
- The preferred monitor target is `https://forgefora.com/health`.
- If the monitor vendor cannot reach `/health`, the fallback target is `https://forgefora.com/`.

### Founder and Reserved Identity Path

- `aiearngrok@gmail.com` remains the founder admin bootstrap account and must exist or be invited before the public window is left unattended.
- Username `j` and member `0` remain bound to the founder account.
- Username `a` and member `1` remain reserved for Aishwarya and are activated only when her real account claims them.

### First Production Window

- The first `24` hours after public cutover are an explicitly supervised window.
- The minimum watch areas are auth failures, SMTP delivery, quota enforcement, and storage growth.
- The operator must keep the rollback note ready during that window.

## Versioned Repo Surfaces

- `dev/backend/forge_config.py` for importable Phase `7` constants.
- `dev/deploy/README.md` for the deploy contract and phase sequencing.
- `dev/deploy/phase7/README.md` for the cutover and early-operations runbook.
- `dev/scripts/forge_phase7_cutover_runner.py` for the exact live-config capture report.
- `extra/reports/forge-phase7-cutover-checklist.md` for the operator checklist.
- `extra/reports/forge-phase7-first-24h-rollback-note.md` for the rapid rollback note.

## Exit Criteria Mapping

Phase `7` is green only when all of the following are true:

- The launch commit is tagged.
- Backup coverage is active for the production droplet.
- A basic uptime monitor is active.
- The exact live config, domain, server, and commit hash are recorded.
- The site is publicly reachable on `https://forgefora.com`.
- The founder admin path is confirmed or actively invited.
- The first live window has an explicit watch plan and rollback note.
