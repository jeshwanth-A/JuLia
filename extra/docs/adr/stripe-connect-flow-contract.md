# Marketplace Phase 2 — Stripe Connect Flow Contract (Frozen)

> **Status:** Frozen — Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [marketplace-domain-contract-freeze.md](marketplace-domain-contract-freeze.md)

---

## Purpose

Freeze the Stripe Connect purchase flow end-to-end so commerce implementation
builds against a stable payment architecture.

---

## Platform Model

- **Type:** Stripe Connect — destination charges with platform fee
- **Platform fee:** 5% of each buyer package purchase
- **Platform role:** JuLia is the platform; sellers are connected accounts
- **Payout schedule:** Stripe automatic payouts (seller controls cadence after onboarding)

---

## Seller Onboarding Flow

| Step | Actor | Action |
|------|-------|--------|
| 1 | Seller | Requests seller account from JuLia |
| 2 | Platform | Creates Stripe Connect account (type: `express`) |
| 3 | Platform | Generates account link → redirects seller to Stripe onboarding |
| 4 | Seller | Completes Stripe identity, banking, and tax setup |
| 5 | Stripe | Sends `account.updated` webhook |
| 6 | Platform | Updates `seller_stripe_account.onboarding_status` |
| 7 | Platform | Seller can list packages only when `onboarding_status = active` |

### Onboarding Status States

| State | Meaning |
|-------|---------|
| `pending` | Account created, onboarding not complete |
| `active` | Fully onboarded, can receive payouts |
| `restricted` | Stripe requires additional info — listing creation blocked |
| `disabled` | Account disabled by platform or Stripe — all operations blocked |

---

## Buyer Checkout Flow

| Step | Actor | Action |
|------|-------|--------|
| 1 | Buyer | Clicks "Purchase" on a paid package |
| 2 | Platform | Creates Stripe Checkout Session with destination charge |
| 3 | Platform | Configures `application_fee_amount` = `ceil(price × 0.05)` |
| 4 | Platform | Creates `order` record with status `pending` |
| 5 | Buyer | Completes payment on Stripe-hosted checkout |
| 6 | Stripe | Sends `checkout.session.completed` webhook |
| 7 | Platform | Idempotently processes webhook → updates order to `completed` |
| 8 | Platform | Creates `entitlement` with status `active` |
| 9 | Platform | Creates `payout_ledger_entry` with status `pending` |
| 10 | Platform | Creates immutable `tax_snapshot` from Stripe tax calculation |

### Checkout Session Parameters

```
mode: "payment"
payment_intent_data:
  application_fee_amount: ceil(price_cents × 0.05)
  transfer_data:
    destination: seller_stripe_account_id
line_items:
  - price_data:
      currency: listing.currency
      unit_amount: listing.price_cents
      product_data:
        name: listing.title
    quantity: 1
metadata:
  order_id: <platform_order_id>
  buyer_user_id: <buyer_id>
  listing_id: <listing_id>
  seller_id: <seller_id>
automatic_tax:
  enabled: true
```

---

## Webhook Processing

### Required Events

| Event | Platform Action |
|-------|----------------|
| `checkout.session.completed` | Finalize order, grant entitlement, create payout ledger entry |
| `payment_intent.succeeded` | Record payment event, confirm charge amount |
| `payment_intent.payment_failed` | Mark order as `payment_failed`, do NOT grant entitlement |
| `charge.refunded` | Process refund case, revoke entitlement, update payout ledger |
| `charge.dispute.created` | Create dispute case, flag order |
| `charge.dispute.closed` | Resolve dispute case, adjust payout if lost |
| `account.updated` | Sync seller onboarding status and capabilities |
| `transfer.paid` | Update payout ledger entry to `paid` |
| `transfer.failed` | Update payout ledger entry to `failed` |

### Idempotency Contract

1. Every webhook event is logged to `payment_event` with `stripe_event_id` as idempotency key.
2. Duplicate `stripe_event_id` → skip processing, return 200.
3. All state mutations inside a single webhook are wrapped in a database transaction.
4. Failed webhook processing → return 500, Stripe retries with exponential backoff.

---

## Refund Behavior

| Scenario | Platform action |
|----------|----------------|
| Full refund requested | Create `refund_case`, issue Stripe refund, revoke entitlement, update payout ledger |
| Partial refund | Not supported at launch — full refunds only |
| Refund after payout | Stripe claws back from seller's next payout; platform records debit in payout ledger |
| Refund window | Platform-defined (30 days from purchase), configurable per policy |

---

## Dispute Synchronization

1. Stripe `charge.dispute.created` → create `dispute_case` with status `open`.
2. Platform provides evidence via Stripe API when available.
3. Stripe `charge.dispute.closed` → update status to `won` or `lost`.
4. If lost, revoke entitlement and record debit in payout ledger.

---

## Change Control

This document is **frozen**. Changes require a new ADR document.
