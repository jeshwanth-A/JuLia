# Marketplace Phase 10 Finance Reconciliation Runbook

Use this runbook for daily finance review and for incidents that affect orders,
refunds, disputes, seller payouts, or entitlement truth.

## Daily checks

- Review `GET /api/admin/platform-health` for:
  `pending_refunds`, `open_disputes`, `payout_failures`, and
  `flow_observability.buyer_checkout`.
- Pull the latest reconciliation snapshot from
  `GET /api/admin/finance/reconciliation`.
- Run a fresh reconciliation when numbers look stale or after incident repair:
  `POST /api/admin/finance/reconciliation/run`.

## What to confirm

- Completed paid orders line up with active entitlements.
- Refunded orders do not retain active entitlements unless explicitly restored.
- Disputed orders are visible and tracked with an operator decision.
- Seller payout ledger entries still reconcile to completed order totals minus
  platform fee and refund impact.

## Refund handling

- Review queue: `GET /api/admin/refunds`.
- Decision endpoint:
  `POST /api/admin/refunds/{refund_case_id}/process` with `approve` or `deny`.
- After approval, verify the order state, any entitlement revocation, and the
  related `refund_processed` audit event.

## Dispute handling

- Review queue: `GET /api/admin/disputes`.
- Decision endpoint:
  `POST /api/admin/disputes/{dispute_case_id}/manage`.
- Use `submit_evidence`, `resolve_won`, or `resolve_lost` based on Stripe and
  internal review data.
- After a lost dispute, confirm refund and entitlement side effects are
  reflected in persistence and audit history.

## Escalate when

- Reconciliation cannot explain a difference between orders and entitlements.
- The same order appears in both completed and refunded/disputed states.
- Seller payout failures or unsupported tax snapshots start accumulating.
- Stripe webhook delivery problems prevent payment events from settling.
