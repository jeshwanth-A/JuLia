# Marketplace Phase 2 — Tax Posture Freeze (Frozen)

> **Status:** Frozen — Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [stripe-connect-flow-contract.md](stripe-connect-flow-contract.md)

---

## Purpose

Freeze the tax posture for marketplace launch so commerce implementation
handles tax correctly from day one without legal ambiguity.

---

## Tax Calculation Model

- **Provider:** Stripe Tax (via `automatic_tax.enabled = true` on Checkout Session)
- **Who calculates:** Stripe, based on buyer location and product tax code
- **Product tax code:** `txcd_10000000` (General — Electronic goods / SaaS)
- **Who collects:** Stripe collects from buyer at checkout
- **Who remits:** Platform responsibility — Stripe Tax provides reporting, but JuLia entity files returns
- **Tax-inclusive vs exclusive:** Tax-exclusive pricing (tax added on top of listed price)

---

## Immutable Tax Snapshot

Every paid order stores an immutable `tax_snapshot` record containing:

| Field | Purpose |
|-------|---------|
| `order_id` | FK to the order |
| `tax_calculation_id` | Stripe tax calculation reference |
| `tax_amount_cents` | Total tax charged |
| `jurisdiction` | Tax jurisdiction string |
| `rate_percent` | Effective tax rate applied |
| `stripe_tax_calculation` | Full Stripe tax calculation JSONB (frozen at order time) |
| `created_at` | Timestamp — immutable |

### Invariants

1. Tax snapshots are **never modified** after creation.
2. Refunds reference the original tax snapshot — they do not recalculate tax.
3. Tax snapshots are retained for the legally required period (minimum 7 years).

---

## Unsupported Jurisdictions

| Scenario | Handling |
|----------|----------|
| Stripe Tax does not support buyer jurisdiction | Checkout proceeds with `tax_amount_cents = 0`; order flagged with `tax_coverage = unsupported` |
| Jurisdiction requires registration JuLia does not have | Flagged for legal review; tax collected at Stripe's best-effort rate |
| Buyer provides tax-exempt status | Not supported at launch; treat all buyers as taxable |

---

## Launch Scope Exclusions

- **Tax-exempt buyers**: Not supported at launch.
- **VAT reverse charge (B2B EU)**: Not supported at launch.
- **Manual tax overrides**: Not supported — all tax is Stripe-driven.
- **Tax invoice generation**: Stripe receipts serve as purchase documentation; formal invoice generation is a post-launch feature.

---

## Change Control

This document is **frozen**. Changes require a new ADR document.
