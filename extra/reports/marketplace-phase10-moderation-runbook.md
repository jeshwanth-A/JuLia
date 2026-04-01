# Marketplace Phase 10 Moderation Runbook

Use this runbook for listing review, review-report handling, and emergency
content interventions.

## Submission review

- Review backlog with `GET /api/admin/submissions`.
- Watch `submission_backlog` and `flow_observability.moderation` from
  `GET /api/admin/platform-health`.
- Use `POST /api/admin/submissions/{submission_id}/review` with
  `approved`, `rejected`, or `needs_changes`.

## Review abuse handling

- Inspect reports with `GET /api/admin/review-reports`.
- Moderate a review with `POST /api/admin/reviews/{review_id}/moderate` using
  `hide`, `restore`, or `dismiss`.
- Use review moderation when the review itself is the problem; use listing
  emergency actions when the package must be removed from the store.

## Emergency listing actions

- For active harm, use
  `POST /api/admin/support/listings/{plugin_id}/emergency-action`.
- Prefer `suspend` for temporary risk, `delist` for store removal, and
  `takedown` for urgent removal requiring follow-up investigation.
- Record a clear operator reason so the audit log is useful later.

## Decision standards

- Approve only when listing metadata, package state, and compatibility data are
  complete and consistent.
- Reject or request changes for misleading claims, broken downloads, policy
  violations, or unsafe content.
- Escalate suspected malware, impersonation, or repeated abuse to the storage
  and abuse runbook immediately.
