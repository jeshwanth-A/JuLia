# Forge Phase 6 Rollback Steps

Use this only when the currently deployed Forge beta build must be reverted after a failed launch verification or an immediate production regression.

## Inputs to record before rollback

- Current bad commit:
- Last known good commit:
- Server host:
- Time rollback started:

## Rollback procedure

1. SSH into the production host.
2. Change into the Forge app checkout:

```bash
cd /srv/forge/app
```

3. Confirm the working tree is clean and capture the currently deployed commit:

```bash
git status --short
git rev-parse HEAD
```

4. Fetch the latest refs from the private GitHub remote:

```bash
git fetch origin
```

5. Check out the last known good commit or tag:

```bash
git checkout <last-known-good-commit>
```

6. Rebuild and restart the production stack with the frozen production env file:

```bash
docker compose -f docker-compose.prod.yml --env-file dev/deploy/.env.production up -d --build --remove-orphans
```

7. Verify the rollback on the host:

```bash
docker compose -f docker-compose.prod.yml ps
curl -I https://forgefora.com
```

8. Re-run the highest-risk smoke checks: site load, login, account card, workspace boot, and any incident-specific path.

## After rollback

- Record the restored commit hash.
- Note whether SMTP, auth, storage, or route-gating behavior changed after rollback.
- Decide whether `main` needs a revert commit before the next deploy attempt.
