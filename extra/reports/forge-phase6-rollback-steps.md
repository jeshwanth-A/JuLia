# Forge Phase 6 Rollback Steps

Use this only when the currently deployed Forge beta build must be reverted after a failed launch verification or an immediate production regression.

## Inputs to record before rollback

- Current bad release tag:
- Last known good release tag:
- Server host:
- Time rollback started:

## Rollback procedure

1. SSH into the production host.
2. Confirm the current and last-known-good release markers:

```bash
cat /srv/forge/state/current-release.txt
cat /srv/forge/state/last-known-good-release.txt
```

3. Roll back to the last known good release, or pass an explicit tag:

```bash
/srv/forge/bin/rollback-release.sh
# or:
/srv/forge/bin/rollback-release.sh <last-known-good-release-tag>
```

4. Verify the rollback on the host:

```bash
/srv/forge/bin/smoke-check.sh
```

5. Inspect the running stack if any probe failed:

```bash
/srv/forge/current/dev/deploy/smoke-check.sh --release-root /srv/forge/current
docker compose --project-name forge-beta -f /srv/forge/current/docker-compose.prod.yml ps
```

6. Re-run the highest-risk smoke checks: site load, login, account card, workspace boot, and any incident-specific path.

## After rollback

- Record the restored release tag.
- Note whether SMTP, auth, storage, or route-gating behavior changed after rollback.
- Decide whether `main` needs a revert commit before the next deploy attempt.
