# Marketplace Phase 10 Incident Rollback Notes

Use these notes when a release introduces a marketplace regression severe enough
to require rollback or rapid containment.

## Immediate stabilization

- Stop further rollout of the new app build.
- Capture the current state before changing anything:
  `GET /api/admin/platform-health`,
  `GET /api/admin/finance/reconciliation`, and a filtered
  `GET /api/admin/audit` export for the affected time window.
- If harm is listing-specific, use emergency listing actions to suspend or
  delist the affected package while the deploy is assessed.

## Rollback sequence

- Restore the previous known-good backend and frontend deploy together when the
  issue is contract drift between surfaces.
- Keep the pre-rollback database snapshot available before applying any data
  repair.
- After rollback, rerun finance reconciliation and inspect entitlement state
  before reopening normal traffic.

## Post-rollback repair

- Repair entitlements if checkout succeeded but install access drifted.
- Process or re-evaluate queued refunds and disputes if finance state changed
  during the incident.
- Re-check seller onboarding and payout status when Stripe webhook handling was
  part of the fault.

## Exit criteria

- Platform health no longer shows the incident pattern.
- Reconciliation and audit data agree on the repaired time window.
- Buyer checkout, seller onboarding, and admin critical-path smoke tests pass
  before reattempting rollout.
