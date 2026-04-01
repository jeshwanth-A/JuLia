# Marketplace Phase 10 Support Runbook

Use this runbook for buyer, seller, and admin-facing support incidents after
marketplace launch.

## Intake

- Capture `user_id`, `order_id`, `listing_id`, and the reported timestamp.
- Classify the issue as one of:
  `checkout`, `entitlement`, `seller_onboarding`, `refund`, `dispute`,
  `moderation`, `storage`, or `abuse`.
- Ask whether the user saw a Stripe redirect, a JuLia error message, or a
  missing entitlement/install state.

## First inspection

- Look up the order with `GET /api/admin/support/orders/{order_id}` when an
  order id is available.
- Check `GET /api/admin/platform-health` for systemic drift in checkout,
  onboarding, moderation, payout, or entitlement metrics.
- Export audit events from `GET /api/admin/audit` filtered by `actor_id` or
  `action_type` such as `checkout_created`,
  `seller_onboarding_link_created`, `entitlement_granted`, or
  `entitlement_revoked`.

## Common fixes

- Missing or stale entitlement:
  use `POST /api/admin/support/entitlements/repair` with `grant`, `revoke`, or
  `replay`, then recheck audit history.
- Harmful or broken listing:
  use `POST /api/admin/support/listings/{plugin_id}/emergency-action` with
  `suspend`, `reinstate`, `delist`, or `takedown`.
- Finance queue issue:
  inspect refund and dispute backlogs through `/api/admin/refunds` and
  `/api/admin/disputes`.
- Seller payout or onboarding issue:
  confirm onboarding status from seller profile data and Stripe-linked account
  state before asking the seller to retry.

## Escalate immediately when

- Multiple users report the same checkout or entitlement failure.
- Platform health shows rising `payout_failures`, `pending_refunds`, or
  `open_disputes`.
- A moderation or abuse issue involves malware, impersonation, or legal risk.
- Stripe webhook verification failures appear in production logs.

## Closeout

- Record the root cause, action taken, and customer-facing resolution.
- Verify that any manual admin action created an audit trail.
- Hand finance, moderation, or abuse issues to the matching Phase 10 runbook if
  the case is not resolved in first response.
