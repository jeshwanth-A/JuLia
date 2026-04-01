# Marketplace Phase 2 — Review & Trust Rules (Frozen)

> **Status:** Frozen — Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [marketplace-domain-contract-freeze.md](marketplace-domain-contract-freeze.md)

---

## Purpose

Freeze the review, rating, and trust signal rules so the marketplace can be
opened to buyers without unmoderated content or untrusted seller activity.

---

## Review Rules

### Eligibility

| Rule | Detail |
|------|--------|
| Verified purchase required | Only users with an `active` entitlement for the listing can submit a review |
| One review per user per listing | Duplicate submissions update the existing review (with edit history) |
| Rating range | Integer 1–5 inclusive |
| Review body | 10–2000 characters; title 3–120 characters |
| Timing | Review allowed immediately after purchase; no minimum usage period |

### Moderation States

| State | Meaning |
|-------|---------|
| `visible` | Published and visible to all buyers |
| `hidden` | Hidden by moderation action; not visible to buyers; author notified |
| `flagged` | Flagged for moderation review; still visible until decision |

### Moderation Controls

| Action | Who | Effect |
|--------|-----|--------|
| Hide review | Admin / moderator | Sets state to `hidden`; records reason |
| Un-hide review | Admin / moderator | Restores to `visible`; audit logged |
| Flag review | Any authenticated user | Creates `review_report`; enters moderation queue |
| Resolve report | Admin / moderator | Sets report to `resolved` or `dismissed` |

---

## Seller Trust Signals

Visible to buyers on listing pages:

| Signal | Source |
|--------|--------|
| Approval badge | Listing has `published` status (passed review) |
| Version history count | Number of published versions |
| Seller identity | Seller display name, verified badge (if Stripe-verified) |
| Compatibility targets | From `package_listing_version.compatibility` |
| Review count + average rating | Computed from `visible` reviews |
| Download / install count | Aggregate from entitlement records |

---

## Seller Suspension & Takedown

| Action | Trigger | Effect |
|--------|---------|--------|
| Listing suspension | Admin action (policy violation, security issue) | Listing → `suspended`; removed from search; existing entitlements preserved |
| Seller suspension | Admin action (repeated violations, fraud) | All listings → `suspended`; new submissions blocked; existing entitlements preserved |
| Emergency takedown | Security vulnerability in package | Listing → `suspended`; active installations receive update notice; install blocked |
| Reinstatement | Admin review + approval | Listing or seller restored; audit logged |

### Invariants

1. **Existing entitlements are never silently revoked** by suspension — buyers keep access to what they paid for.
2. **New purchases and installations are blocked** for suspended listings.
3. **Rollback is always available** — buyers can revert to a prior version of an installed package.

---

## Versioned Review on Major Updates

When a listing publishes a **major version bump** that went through review:

1. Existing reviews remain visible with a "reviewed on version X.Y.Z" label.
2. Buyers who update to the major version may submit a new review for the updated version.
3. Aggregate rating includes all reviews across all versions.

---

## Change Control

This document is **frozen**. Changes require a new ADR document.
