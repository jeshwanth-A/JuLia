# Forge Beta 0.2 Monetization Plan

Status: Frozen implementation starting point
Owner: Jeshwanth
Date: 2026-04-02
Scope: Turn the Phase `8` monetization contract into an implementation-ready plan for the first paid Forge release.

Depends on:
- `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
- `JuLia/extra/docs/adr/forge-beta-0.2-monetization-doctrine-v1.md`

## Mission

Ship the first Forge payment release in beta `0.2` without reopening the beta `0.1` launch contract. Payments should monetize storage and account-level limits, not bundled AI credits, and should keep the base identity card free.

## Frozen Inputs

- Public plans are `free`, `pro`, and `max`.
- `max` may map internally to the existing `enterprise` quota bucket during the migration window.
- Payment provider is `Stripe`.
- Billing currency is `USD`.
- Billing cadence is monthly only for the initial release.
- Google OAuth is not a blocker if it was deferred from beta `0.1`.
- BYOK remains the AI posture for the first payment release.
- Premium card cosmetics, vanity username changes, founder bundles, and gifting stay out of the core subscription gate.

## Plan Matrix

| Plan | Price | Storage | Active projects | Upload/day | Max file | Upload rate |
| --- | --- | --- | --- | --- | --- | --- |
| `free` | `$0/month` | `500 MB` | `3` | `100 MB` | `25 MB` | `30 uploads / 5 min` |
| `pro` | `$20/month` | `50 GB` | `25` | `5 GB` | `500 MB` | `120 uploads / 5 min` |
| `max` | `$60/month` | `500 GB` | `100` | `50 GB` | `5 GB` | `600 uploads / 5 min` |

## Implementation Lanes

### Lane 1 - Plan and quota authority

- Add public `max` plan naming without breaking current `enterprise` persistence.
- Move quota truth onto a single plan-contract source so billing, account, and limits UIs do not drift.
- Add upgrade, downgrade, and renewal-safe plan snapshots.

### Lane 2 - Stripe subscription authority

- Freeze Stripe product and price IDs for `pro` and `max`.
- Implement subscription checkout, webhook reconciliation, billing-state persistence, and cancellation-at-period-end.
- Keep one-time add-ons and gifting out of the first payment path.

### Lane 3 - Account and settings surfaces

- Expose plan selection, current plan state, renewal date, cancellation status, and storage/usage deltas.
- Keep the identity card free and personal.
- Do not sell cosmetic card upgrades in the first beta `0.2` payment pass.

### Lane 4 - Verification gate

- Verify `free -> pro`, `free -> max`, `pro -> max`, `max -> pro`, and cancellation flows.
- Verify quota increases and decreases follow the frozen plan matrix.
- Verify the app does not imply bundled AI usage.
- Verify email/password remains sufficient if Google OAuth is still unavailable.

## Explicit Non-Goals

- No annual billing in the initial release.
- No bundled AI credits.
- No premium card cosmetics in the initial release.
- No vanity username change sales in the initial release.
- No founder bundles or gifting in the initial release.

## Exit Criteria

- Payment work can start without reopening beta `0.1`.
- Engineering has one frozen plan matrix, one provider choice, and one subscription model.
- Product and billing surfaces have a single pricing source of truth.
