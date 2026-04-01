# Marketplace Phase 2 - API Surface Freeze (Frozen)

> **Status:** Frozen - Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [marketplace-domain-contract-freeze.md](marketplace-domain-contract-freeze.md)

---

## Purpose

Freeze the API boundaries, account shell requirements, spend-visibility rules,
and project-control surfaces so backend and frontend work can proceed without
renaming or re-scoping product lanes.

---

## Buyer Store APIs

| API | Purpose |
|-----|---------|
| `list_packages` | Catalog browse with search, category, price, and compatibility filters |
| `get_package` | Listing detail with pricing, trust signals, seller identity, and changelog |
| `get_package_reviews` | Paginated verified-purchase reviews |
| `get_package_compatibility` | Compatibility evaluation against the buyer's current environment |
| `get_user_entitlements` | Buyer's active package access grants |
| `get_user_orders` | Buyer's purchase history and receipt-grade order records |
| `create_checkout` | Initiate Stripe checkout for a paid listing |
| `submit_review` | Create or update a verified-purchase review |
| `report_review` | Report a review for abuse or moderation follow-up |

---

## Seller Console APIs

| API | Purpose |
|-----|---------|
| `get_seller_profile` | Seller identity, approval, and onboarding state |
| `update_seller_profile` | Edit seller display information |
| `create_listing` | Create a new package listing draft |
| `update_listing` | Edit listing metadata, pricing, or visibility |
| `create_version` | Upload or register a new package version |
| `submit_for_review` | Start the moderation flow for a listing/version |
| `list_seller_listings` | Seller-owned listings across all states |
| `get_seller_finance_summary` | Earnings, refunds, and platform fee rollup |
| `get_payout_status` | Payout readiness and payout history |
| `get_moderation_feedback` | Review decisions, rejections, and moderator notes |
| `get_seller_analytics` | Sales, installs, rating, and refund trend metrics |
| `get_tax_readiness` | Stripe/tax readiness and compliance blockers |

---

## Admin Backoffice APIs

| API | Purpose |
|-----|---------|
| `list_pending_submissions` | Moderation queue for listings and risky version updates |
| `review_submission` | Approve, reject, or request changes for a submission |
| `manage_seller` | Approve, suspend, or reinstate sellers |
| `process_refund` | Review and act on refund cases |
| `manage_dispute` | Inspect and respond to Stripe disputes |
| `list_review_reports` | Review abuse queue |
| `moderate_review` | Hide, restore, or dismiss reported reviews |
| `get_finance_reconciliation` | Reconciliation run status and discrepancies |
| `repair_entitlement` | Manual entitlement repair for support and finance recovery |
| `lookup_order` | Order detail and support lookup |
| `get_platform_health` | Approval backlog, payout failures, refund spikes, abuse alerts |
| `export_audit` | Audit export for compliance and operational review |

---

## Account And Project-Control APIs

### Account profile and shell

| API | Purpose |
|-----|---------|
| `get_profile` | User profile identity, avatar, and display metadata |
| `update_profile` | Update account profile fields |
| `upload_avatar` | Upload and attach account avatar image |
| `list_sessions` | Active security sessions |
| `revoke_session` | Revoke a specific session |

### Billing and receipts

| API | Purpose |
|-----|---------|
| `get_billing_state` | Account plan, payment method, renewal, and delinquency state |
| `get_receipts` | Receipt-grade charge history |
| `get_billing_portal_url` | Stripe billing portal entry point |

### Usage, limits, and project controls

| API | Purpose |
|-----|---------|
| `get_usage_summary` | Storage, projects, and upload bandwidth usage |
| `get_limits` | Current plan limits and quota ceilings |
| `get_project_settings` | Per-project defaults, archive, and package activation state |
| `update_project_settings` | Update project-level settings within account-level limits |
| `get_budget_policy` | Project spend warnings and hard caps |
| `update_budget_policy` | Update project budget guardrails |
| `check_upload` | Pre-flight upload validation against quota, MIME, size, and rate rules |

---

## Spend Visibility Rules

| Surface | Rule |
|---------|------|
| JuLia charges | Must be backed by immutable order and receipt truth |
| Package purchase history | Must show package, version, date, amount, and order state |
| Seller earnings | Must show gross, platform fee, net, and payout status; seller-only |
| BYOK usage estimates | Must be visibly labeled as non-authoritative estimates |

---

## Global App Shell Requirements

1. A visible user avatar or login icon exists as the account entry point.
2. The account menu exposes profile, billing, usage, limits, sessions, and logout.
3. The active plan badge and a compact limit summary are visible in the shell.
4. Project settings are reachable from the project context, not hidden in billing.
5. Launch-critical warnings appear in a notification or status surface.

---

## Change Control

This document is **frozen**. Changes require a new ADR document and explicit
versioning.
