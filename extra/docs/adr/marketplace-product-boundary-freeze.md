# Marketplace Phase 1 — Product Boundary Freeze (Frozen)

> **Status:** Frozen — Phase 1 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [julia-marketplace-production-master-plan.md](../../jplan/julia-marketplace-production-master-plan.md), sovereignty plan through Phase 4

---

## Purpose

Freeze the product boundaries that the marketplace sits on top of, so commerce
schemas, APIs, and surfaces can be designed once without further product ambiguity.

This document is the canonical source of truth for:
- data ownership tiers
- product nouns for launch
- buyer account shell nouns
- user visibility model
- store vs filesystem isolation
- interaction contract boundary
- truth split for spend visibility

---

## Data Ownership Tiers

Every marketplace entity belongs to exactly one of these four tiers.
Backend enforcement, API scoping, and frontend visibility all derive from this classification.

| # | Tier | Description | Examples |
|---|------|-------------|----------|
| T-1 | **Project-owned user content** | Durable objects created or curated within a user's project scope. Owned by the user, scoped to the project. | files, visions, work items, saved views, action logs |
| T-2 | **Runtime/store package metadata** | Package listings, manifests, compatibility data, and install state. Public catalog data for approved listings; private draft data for unpublished. | package listings, manifests, install state, compatibility signals |
| T-3 | **Seller/admin operational data** | Seller profiles, submission workflows, reviews, finance state, moderation decisions. Visible only to the owning seller or to admins. | seller profiles, submissions, reviews, payout ledger, moderation queue |
| T-4 | **Platform-only internal control surfaces** | Audit records, reconciliation state, abuse enforcement, rate limits, internal ops. Never exposed to buyers or sellers directly. | audit logs, reconciliation runs, abuse state, rate limit counters |

---

## Account-Level vs Project-Level Split

| Scope | Owns | Does NOT own |
|-------|------|--------------|
| **Account-level** | plan, billing, quota, usage, identity, sessions, purchases, entitlements | project defaults, package activation per project |
| **Project-level** | settings, defaults, archive state, package activation, budget warnings | billing truth, quota policy, purchase authority |

Projects are **not** separate billing accounts. Billing and quota are account-level;
project settings are local configuration within account-level caps.

---

## Frozen Product Nouns for Launch

These are the canonical product-level nouns that buyers, sellers, and admins
interact with. All API surfaces, database schemas, and frontend labels must
use these names.

| # | Noun | Description |
|---|------|-------------|
| PN-1 | `project` | User-owned workspace container with settings, files, and agent context |
| PN-2 | `file` | Durable path-backed disk object within a project |
| PN-3 | `vision` | Curated reusable content/data object (user-facing alias: asset/library item) |
| PN-4 | `work_item` | Agent-written workspace/chat deliverable |
| PN-5 | `saved_view` | Persistent workspace presentation/state template |
| PN-6 | `package` | Marketplace-listed installable extension (buyer-facing name for plugin/listing) |
| PN-7 | `seller` | Verified marketplace participant who publishes and earns from packages |
| PN-8 | `order` | Immutable purchase record tying buyer, package, payment, and entitlement |
| PN-9 | `entitlement` | Access grant derived from purchase truth, not from optimistic frontend state |
| PN-10 | `review` | Verified-purchase rating and commentary, subject to moderation |

---

## Frozen Buyer Account Shell Nouns

These are the canonical account-level surfaces that buyers see in the app shell.

| # | Noun | Description |
|---|------|-------------|
| AS-1 | `profile` | User identity, display name, avatar, and contact info |
| AS-2 | `avatar_menu` | Entry point for account navigation — visible in app header |
| AS-3 | `billing` | Account plan state, receipts, payment method, and billing portal |
| AS-4 | `usage` | Metered resource consumption — projects, storage, bandwidth, API calls |
| AS-5 | `limits` | Account quota caps and plan-tier entitlement ceilings |
| AS-6 | `project_settings` | Per-project configuration — defaults, archive, package activation, budget |
| AS-7 | `security_sessions` | Active sessions, device list, and session revocation |
| AS-8 | `notifications` | Launch-critical warnings, update notices, and status events |

---

## User Visibility Model

Backend-enforced, not UI-hidden. Every API response must filter to the caller's role.

| # | Role | Can see | Cannot see |
|---|------|---------|------------|
| VM-1 | **Buyer** | Owned projects, entitled resources, public approved listings, own orders, own reviews | Other users' projects, seller-only finance, admin ops, raw server structure |
| VM-2 | **Seller** | Own seller profile, own listings (draft + published), own finance state, own moderation feedback | Other sellers' data, admin-only ops, buyer project content |
| VM-3 | **Admin** | Moderation queues, platform operations, support tools, finance reconciliation | Buyer project content (unless support-escalated with audit) |
| VM-4 | **Platform internals** | Raw server structure, internal audit, abuse enforcement | N/A — highest privilege tier |

### Visibility Invariants

1. A buyer **never** sees raw `system/packages/*` filesystem structure.
2. The buyer-facing store renders **commercial catalog data**, not filesystem listings.
3. A seller **never** sees another seller's finance or submission state.
4. Admin access to buyer content requires **explicit support escalation with audit logging**.

---

## Store vs Filesystem Isolation

The buyer-facing store is **commercial catalog data**. It is not a direct reflection
of the `system/packages/*` filesystem structure.

- Package listings come from marketplace database, not from filesystem scanning.
- Install state, compatibility, and pricing are catalog properties, not filesystem metadata.
- The filesystem is an implementation detail of the runtime, invisible to buyers and sellers.

---

## Interaction Contract Boundary

Store install and purchase flows plug into the response-interaction canvas
from sovereignty Phase 4 (`response_interaction_v1`). They:

- **May** expose purchase, install, upgrade, and entitlement-check affordances
  through the canvas's choice/toggle/continue interaction types.
- **Must not** dictate JuLia's route choice — they provide route-candidate facts
  (e.g. "package X requires entitlement Y") but JuLia decides how to act.
- **Must** respect the existing hard-wall boundaries (confirmation policy,
  execution scope, budget enforcement).

---

## Truth Split for Spend Visibility

The UI must clearly distinguish three separate truth sources when showing spend data.

| # | Source | Authority | Label requirement |
|---|--------|-----------|-------------------|
| TS-1 | **JuLia-billed charges** | Stripe/platform ledger — authoritative | Show as "JuLia charges" with receipt-grade detail |
| TS-2 | **Seller earnings / platform fee** | Platform payout ledger — authoritative for platform, pending for seller until settled | Show as "Seller earnings" with payout status |
| TS-3 | **BYOK provider-usage estimates** | Provider APIs or local metering — explicitly not authoritative | Show as "Estimated usage" with visible accuracy disclaimer |

### Truth Split Invariants

1. BYOK estimates must **never** appear as authoritative charges.
2. JuLia-billed charges must always link to an immutable order/receipt record.
3. Seller payout state must reflect actual Stripe Connect settlement, not optimistic calculation.

---

## Change Control

This document is **frozen**. Changes require a new ADR document and
explicit versioning (e.g. `marketplace-product-boundary-freeze-v2.md`).
