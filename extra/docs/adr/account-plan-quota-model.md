# Marketplace Phase 2 — Account Plan & Quota Model (Frozen)

> **Status:** Frozen — Phase 2 of the JuLia Marketplace Production Master Plan
> **Date:** 2026-03-23
> **Depends on:** [marketplace-domain-contract-freeze.md](marketplace-domain-contract-freeze.md)

---

## Purpose

Freeze the account-plan tiers, quota policy, usage metering, and exhaustion
behavior so backend enforcement and UI surfaces can be built once.

---

## Plan Tiers

| Tier | Intended audience | Billing |
|------|-------------------|---------|
| `free` | Evaluation and personal use | No charge |
| `pro` | Power users and small teams | Monthly subscription via Stripe |
| `enterprise` | Organizations (post-launch) | Custom, not in launch scope |

---

## Quota Policy Per Plan

| Resource | `free` | `pro` | Enforcement |
|----------|--------|-------|-------------|
| Active projects | 3 | 25 | Hard block on project creation |
| Storage (total) | 500 MB | 50 GB | Hard block on file upload |
| Upload bandwidth / day | 100 MB | 5 GB | Hard block on upload |
| Max single file size | 25 MB | 500 MB | Reject at upload |
| Allowed media types | images, documents, code, text | all safe MIME types | Reject disallowed MIME |
| Upload rate limit | 30 uploads / 5 min | 120 uploads / 5 min | 429 response |
| Marketplace packages owned | unlimited | unlimited | — |

---

## Quota Exhaustion Behavior

| Scenario | Behavior |
|----------|----------|
| Storage full | New file uploads blocked; existing files readable; UI shows warning |
| Project cap reached | New project creation blocked; existing projects accessible |
| Upload bandwidth exceeded | Uploads blocked until next day; UI shows rate info |
| File too large | Upload rejected with size limit error |
| Disallowed MIME type | Upload rejected with type error |
| Rate limit hit | 429 response with `Retry-After` header |

---

## Archive and Delete Behavior

| Action | Effect on quota |
|--------|----------------|
| Archive project | Project no longer counts toward active project cap; storage still counted |
| Delete project | Reclaims active project slot AND storage; irreversible after grace period |
| Unarchive project | Checks active project cap; blocked if cap would be exceeded |

---

## Abuse Escalation States

| State | Trigger | Effect |
|-------|---------|--------|
| `normal` | Default | Full access within plan limits |
| `warned` | Automated heuristic (e.g. upload spam pattern) | Warning banner; no capability reduction |
| `throttled` | Repeated warning state | Reduced rate limits (50% of plan limits) |
| `suspended` | Admin action or severe automated detection | All writes blocked; reads allowed; support contact required |
| `banned` | Final admin action | Account locked; data preserved for legal/compliance period |

---

## Metering

- Usage metering events are recorded atomically per-upload, per-project-create, and per-delete.
- Quota snapshots are recomputed at configurable intervals (default: every 5 minutes).
- Quota checks at write time use the latest snapshot plus un-flushed events for accuracy.

---

## Change Control

This document is **frozen**. Changes require a new ADR document.
