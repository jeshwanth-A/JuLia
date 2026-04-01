# Marketplace Phase 2 — Seller Submission Workflow (Frozen)

> **Status:** Frozen — Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [marketplace-domain-contract-freeze.md](marketplace-domain-contract-freeze.md)

---

## Purpose

Freeze the seller submission workflow states and transitions so moderation
tooling, seller console, and admin backoffice build against stable lifecycle rules.

---

## Submission States

| # | State | Meaning |
|---|-------|---------|
| S-1 | `draft` | Seller is editing; not visible to reviewers or buyers |
| S-2 | `submitted` | Seller has submitted for review; enters moderation queue |
| S-3 | `under_review` | Reviewer has claimed the submission; review in progress |
| S-4 | `approved` | Submission passed review; ready for publication |
| S-5 | `rejected` | Submission failed review; reason recorded; seller may revise and resubmit |
| S-6 | `published` | Live on the marketplace; visible to buyers |
| S-7 | `suspended` | Removed from public visibility by admin action; seller notified |

---

## State Transition Rules

```
draft ──► submitted ──► under_review ──┬──► approved ──► published
              ▲                        │                    │
              │                        └──► rejected        │
              │                              │              │
              └──────────────────────────────┘              │
                    (seller revises and resubmits)          │
                                                            ▼
                                                        suspended
                                                            │
                                                            ▼
                                                        published
                                                   (admin reinstates)
```

### Transition Constraints

| From | To | Who | Constraint |
|------|----|-----|------------|
| `draft` | `submitted` | Seller | Listing must pass metadata validation |
| `submitted` | `under_review` | Reviewer/system | Auto-assign or reviewer claims |
| `under_review` | `approved` | Reviewer | Decision recorded in `listing_review_decision` |
| `under_review` | `rejected` | Reviewer | Rejection reason required |
| `rejected` | `draft` | Seller | Seller edits and starts new submission cycle |
| `approved` | `published` | Seller or auto | Seller triggers publish, or auto-publish on approval |
| `published` | `suspended` | Admin | Suspension reason required; audit logged |
| `suspended` | `published` | Admin | Reinstatement reason required; audit logged |

---

## Version-Risk Review

Not every update requires full review. The review trigger rules are:

| Change type | Review required? |
|-------------|-----------------|
| Metadata-only (description, icon, screenshots) | No |
| Pricing change | No (but audit logged) |
| Minor version bump (patch/minor) | No (unless flagged by policy) |
| Major version bump | Yes — new `package_submission` created |
| New entry point or hook changes | Yes — considered high-risk |
| Package hash change on existing version | Blocked — versions are immutable |

---

## Metadata Validation (Pre-submission)

Before a listing can move from `draft` to `submitted`:

| Check | Rule |
|-------|------|
| Title | 3–120 characters, no prohibited terms |
| Description | 10–4096 characters |
| Category | Must be a valid marketplace category |
| Version | Valid semver format |
| Package hash | SHA-256 hash present and verifiable |
| Compatibility | At least one compatibility target declared |
| Seller account | `seller_stripe_account.onboarding_status = active` |

---

## Change Control

This document is **frozen**. Changes require a new ADR document.
