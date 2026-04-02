# Forge Phase 7 First-24-Hours Rollback Note

Use this note during the first `24` hours after Forge beta `0.1` goes public. It is a rapid-reference companion to `extra/reports/forge-phase6-rollback-steps.md`, not a replacement for it.

## First 24 hours rollback triggers

- Login, signup, forgot-password, or reset-password failures for real users.
- Supabase SMTP delivery degradation or missing auth emails.
- Founder or reserved-account bootstrap landing on the wrong username or member number.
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
