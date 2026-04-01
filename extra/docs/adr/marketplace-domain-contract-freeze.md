# Marketplace Phase 2 — Domain Entity Contract Freeze (Frozen)

> **Status:** Frozen — Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [marketplace-product-boundary-freeze.md](marketplace-product-boundary-freeze.md)

---

## Purpose

Define every canonical marketplace entity, its fields, lifecycle states, and
relationships so that database schemas, service APIs, and frontend surfaces
can be designed once without domain-model churn.

---

## Canonical Entity Catalog

### Identity & Account

| # | Entity | Purpose |
|---|--------|---------|
| E-1 | `user_profile` | Authenticated user identity — display name, avatar URL, email, bio, created/updated timestamps |
| E-2 | `account_plan` | Current plan tier (free / pro / enterprise), billing cycle, limits ceiling, started_at, trial state |
| E-3 | `plan_billing_state` | Real-time billing state: payment method reference, last charge, next renewal, Stripe customer ID |
| E-4 | `security_session` | Active login session — device fingerprint, IP, user agent, created, last_active, revoked flag |

### Quota & Usage

| # | Entity | Purpose |
|---|--------|---------|
| E-5 | `quota_policy` | Per-plan caps — max active projects, storage bytes, upload bandwidth/day, max file size, allowed media types, upload rate limit |
| E-6 | `quota_snapshot` | Point-in-time usage snapshot — storage used, active project count, daily upload bytes, computed at metering interval |
| E-7 | `usage_metering_event` | Atomic usage event — resource type, delta bytes/count, timestamp, project_id, event source |
| E-8 | `upload_policy` | Per-request upload gate — max file size, allowed MIME types, rate limit window, abuse escalation threshold |
| E-9 | `abuse_enforcement_state` | Account-level abuse state — warning/suspended/banned, reason, enforced_at, review_by, escalation history |

### Project

| # | Entity | Purpose |
|---|--------|---------|
| E-10 | `project_settings` | Per-project configuration — default model, agent, theme, package activation list, archive state |
| E-11 | `project_budget_policy` | Per-project budget guardrails — spend warning threshold, hard cap, notification preferences (within account-level limits) |

### Provider Usage

| # | Entity | Purpose |
|---|--------|---------|
| E-12 | `provider_usage_estimate` | Non-authoritative usage estimate from BYOK provider — provider name, estimated cost, token count, period, accuracy disclaimer flag |

### Seller

| # | Entity | Purpose |
|---|--------|---------|
| E-13 | `seller_profile` | Seller identity — user_id FK, display name, bio, website, verified flag, created_at, approval_state |
| E-14 | `seller_stripe_account` | Stripe Connect account link — seller_id FK, stripe_account_id, onboarding_status (pending/active/restricted/disabled), capabilities, created_at |

### Package Listing

| # | Entity | Purpose |
|---|--------|---------|
| E-15 | `package_listing` | Published marketplace listing — seller_id FK, slug, title, description, category, icon URL, current_version_id, visibility (public/unlisted/private), created/updated |
| E-16 | `package_listing_version` | Version record — listing_id FK, semver, changelog, package_hash, compatibility JSONB, file_size_bytes, created_at, review_required flag |
| E-17 | `package_submission` | Submission workflow record — listing_id FK, version_id FK, status (draft/submitted/under_review/approved/rejected/published/suspended), submitted_at, reviewer_id, decision_at, rejection_reason |
| E-18 | `listing_review_decision` | Immutable review decision audit — submission_id FK, reviewer_id, decision (approved/rejected/needs_changes), reason, created_at |

### Commerce

| # | Entity | Purpose |
|---|--------|---------|
| E-19 | `order` | Immutable purchase record — buyer user_id, order_number, status (pending/completed/refunded/disputed), total_cents, currency, platform_fee_cents, tax_cents, stripe_payment_intent_id, created_at |
| E-20 | `order_line` | Line item — order_id FK, listing_id FK, version_id FK, seller_id FK, unit_price_cents, quantity, line_total_cents |
| E-21 | `payment_event` | Stripe webhook event log — order_id FK, event_type, stripe_event_id (idempotency key), payload JSONB, processed_at |
| E-22 | `entitlement` | Access grant — user_id FK, listing_id FK, order_id FK, status (active/revoked/expired), granted_at, revoked_at, revoke_reason |

### Reviews

| # | Entity | Purpose |
|---|--------|---------|
| E-23 | `review` | Verified-purchase review — user_id FK, listing_id FK, order_id FK, rating (1-5), title, body, moderation_state (visible/hidden/flagged), created/updated |
| E-24 | `review_report` | Abuse report against a review — review_id FK, reporter_user_id, reason, status (open/resolved/dismissed), created_at |

### Refunds & Disputes

| # | Entity | Purpose |
|---|--------|---------|
| E-25 | `refund_case` | Refund request — order_id FK, reason, status (requested/approved/denied/processed), refund_amount_cents, stripe_refund_id, created_at, resolved_at |
| E-26 | `dispute_case` | Stripe dispute sync — order_id FK, stripe_dispute_id, status (open/won/lost), reason, evidence_due_by, created_at, resolved_at |

### Finance

| # | Entity | Purpose |
|---|--------|---------|
| E-27 | `payout_ledger_entry` | Per-order seller payout record — order_id FK, seller_id FK, gross_cents, platform_fee_cents, net_cents, payout_status (pending/in_transit/paid/failed), stripe_transfer_id |
| E-28 | `tax_snapshot` | Immutable per-order tax record — order_id FK, tax_calculation_id, tax_amount_cents, jurisdiction, rate_percent, stripe_tax_calculation JSONB |
| E-29 | `finance_reconciliation_run` | Reconciliation batch — run_id, started_at, completed_at, status (running/passed/failed/needs_repair), discrepancies JSONB, repaired_count |

---

## Entity Relationship Summary

```
user_profile ─┬── account_plan ─── plan_billing_state
              ├── security_session (1:N)
              ├── quota_snapshot
              ├── usage_metering_event (1:N)
              ├── abuse_enforcement_state
              ├── seller_profile ─── seller_stripe_account
              │                  └── package_listing (1:N)
              │                       ├── package_listing_version (1:N)
              │                       ├── package_submission (1:N)
              │                       └── review (1:N)
              ├── order (1:N as buyer)
              │    ├── order_line (1:N)
              │    ├── payment_event (1:N)
              │    ├── entitlement (1:N)
              │    ├── tax_snapshot
              │    ├── refund_case
              │    ├── dispute_case
              │    └── payout_ledger_entry
              ├── project_settings (1:N via project)
              ├── project_budget_policy (1:N via project)
              ├── provider_usage_estimate (1:N)
              └── review_report (1:N as reporter)
```

---

## Migration from `plugin_marketplace`

The existing `plugin_marketplace` table (Phase 6 SQL) will be migrated as follows:

| Old column | New entity | New column |
|-----------|-----------|------------|
| `plugin_id` | `package_listing` | `id` (becomes listing PK) |
| `price_cents` | `package_listing` | `price_cents` (denormalized from latest version) |
| `currency` | `package_listing` | `currency` |
| `download_url` | `package_listing_version` | `download_url` |
| `uploaded_by` | `seller_profile` | `user_id` (FK lookup) |
| `uploaded_at` | `package_listing` | `created_at` |
| `signature_sha256` | `package_listing_version` | `package_hash` |
| `compatibility` | `package_listing_version` | `compatibility` |

The old table is retained read-only during migration and dropped after validation.

---

## Change Control

This document is **frozen**. Changes require a new ADR document and
explicit versioning (e.g. `marketplace-domain-contract-freeze-v2.md`).
