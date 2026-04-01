# Marketplace Phase 10 Storage and Abuse Runbook

Use this runbook for quota abuse, repeated upload misuse, storage cleanup, or
account-level enforcement actions.

## Detection

- Check `GET /api/admin/accounts/abuse-queue` for active abuse states.
- Use `GET /api/admin/accounts/{target_user_id}` to inspect plan, quota, usage,
  and enforcement context for an account.
- Watch `abuse_cases` from `GET /api/admin/platform-health` for systemic change.

## Containment

- Patch account state with `PATCH /api/admin/accounts/{target_user_id}` to set
  `abuse_state`, billing status, quota overrides, or upload policy overrides.
- Run `POST /api/admin/accounts/{target_user_id}/storage-cleanup` when hosted
  storage must be reduced immediately.
- Use `POST /api/admin/accounts/{target_user_id}/usage-repair` when counters are
  known to be wrong and need recomputation or correction.

## When to escalate

- Malware, repeated policy evasion, or mass-upload abuse.
- Storage growth that threatens service stability or cost controls.
- A user bypasses upload or quota limits in a way that affects other tenants.
- Abuse action intersects with an active seller payout, refund, or dispute case.

## Operator notes

- Favor reversible controls first: quota tightening, upload-policy overrides,
  and temporary abuse states before permanent removal.
- Keep audit reasoning explicit so support and finance can understand later
  enforcement.
- If abuse affects a published listing, coordinate with the moderation runbook
  for listing suspension or takedown.
