# ADR: Forge Beta 0.1 Identity Doctrine — v1

Status: **Frozen**
Date: 2026-04-01
Scope: Freezes the public Forge identity, beta 0.1 scope boundary, account-card rules, username and member-numbering rules, auth floor, quota policy, BYOK-only AI constraint, and beta 0.2 deferrals so later implementation phases do not reopen the product shape.

Master plan reference: `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
Supersedes for public surfaces: `JuLia/extra/docs/adr/provider-identity-unification-doctrine-v1.md`

---

## 1  Source of Truth

This ADR is the **active source of truth** for the Forge beta 0.1 public identity and scope freeze.

The source of authority is:

1. **This ADR** — for all frozen product decisions that affect public-facing surfaces.
2. **The launch plan** (`forge-beta-0.1-launch-plan.md`) — for sequencing, phase dependencies, and exit criteria.
3. **Current code** — what is actually committed and importable in the repository today.

This ADR **supersedes** the JuLia-first provider-identity-unification doctrine (`provider-identity-unification-doctrine-v1.md`) for public user-facing surfaces. The JuLia-first doctrine remains accurate for internal code naming and module identity. Wherever the two doctrines conflict on public user-facing copy, this document wins.

---

## 2  Frozen Public Identity

### 2.1  Public Product Name

**Forge** is the sole public-facing product name.

- All user-visible surfaces (landing, auth, workspace, settings, account, browser titles, metadata, error messages, assistant identity) must present `Forge`, not `JuLia`.
- The assistant/system identity in public flows is `Forge`.
- The public domain is `forgefora.com`.

### 2.2  Internal Codebase Identity

**JuLia remains the internal codebase identity for beta 0.1.**

The following are explicitly unchanged:

| Surface | Examples | Reason |
|---|---|---|
| Repository name | `JuLia/` | Repository renaming is a separate decision. |
| Internal module names | `juliaRuntime.ts`, `useOpenCode.ts`, `OpenCodeProvider` | Internal code identity; renaming is a separate refactor. |
| Environment variables | `NEXT_PUBLIC_OPENCODE_URL`, `JULIA_AUTOSTART_OPENCODE` | Changing env vars is a deployment-contract change. |
| Engine directory | `dev/engine/` | Implementation directory; not user-facing. |
| Import paths | `@/lib/juliaRuntime`, `@/hooks/useOpenCode` | Internal paths; not user-facing. |

Internal names may use `JuLia` or `OpenCode` freely. Only **user-visible copy** is subject to the Forge-first rule.

### 2.3  Relationship to JuLia-First Doctrine

The prior JuLia-first doctrine (`provider-identity-unification-doctrine-v1.md`) was correct for its time — it unified the internal product language to `JuLia` and removed `OpenCode` from user-facing surfaces.

This doctrine takes the next step: for the **public beta launch**, the user-facing name becomes `Forge`. The prior JuLia-first copy layer (`JULIA_RUNTIME_COPY` in `juliaRuntime.ts`) will be updated in Phase 3 to emit `Forge` instead of `JuLia` for public-facing strings.

---

## 3  Frozen Beta 0.1 Scope

### 3.1  Included in Beta 0.1

These route groups and surfaces are part of the public beta 0.1:

| Route Group | Description |
|---|---|
| `landing` | Public landing page at `/` |
| `auth` | Login, signup, forgot password, reset password |
| `projects` | Project listing, creation, and management |
| `workspace` | The core workspace experience (chat, settings, views, files) |
| `settings` | Application and provider settings |
| `account` | User profile, security, sessions, username, storage usage |

### 3.2  Excluded from Beta 0.1

These route groups are **out of scope** for public beta 0.1 and must be hidden from the public beta path. Where a route must continue to exist for internal purposes, it must render as `Coming soon` instead of a broken page.

| Route Group | Deferral Target |
|---|---|
| `store` | Beta 0.2+ |
| `plugins` | Beta 0.2+ |
| `packages` | Beta 0.2+ |
| `seller` | Beta 0.2+ |
| `admin` | Beta 0.2+ (admin functionality exists internally but is not a public beta surface) |

### 3.3  BYOK-Only AI Usage

Beta 0.1 is **BYOK-only** (Bring Your Own Key) for AI usage. The product does not include platform-managed AI. Users must connect their own model provider keys. The public UI must not pretend platform AI is included.

---

## 4  Frozen Account Card Rules

### 4.1  Card Title Format

The account card title format is: **`Forge for <username>`**

Example: `Forge for j`

### 4.2  Display Name Label

The visible profile field label is: **`My name`**

This is the label users see when editing their display name. It is personal and informal by design.

### 4.3  Card Content

The account card includes:

- Card title (`Forge for <username>`)
- Display name (under `My name`)
- Founding member number (simple integer, no zero padding)
- Plan tier
- Storage usage and cap
- BYOK-only messaging

The card is intended to be emotionally personal. It is **not** a public leaderboard or social profile.

---

## 5  Frozen Username and Member-Numbering Rules

### 5.1  Username Rules

- Usernames are **globally unique**.
- Usernames are **case-insensitive** and stored in **normalized lowercase**.
- Username changes are limited to **once every 30 days**.

### 5.2  Founding Member Numbering

- Founding member numbers are **simple integers** (e.g., `0`, `1`, `2`).
- No zero padding (not `001`, not `#001`).
- Member numbers are **never reused** and are assigned in order.

### 5.3  Reserved Accounts

| Email | Username | Member Number | Role | Status |
|---|---|---|---|---|
| `aiearngrok@gmail.com` | `j` | `0` | Admin, Founder | Reserved — claimed on first real account creation or first verified login |
| *(Aishwarya's email)* | `a` | `1` | Normal user | Reserved — held until claimed by her real account |

Public signup is open to anyone as a normal user after these reservations.

---

## 6  Frozen Auth Floor

### 6.1  Required for Beta 0.1

- **Supabase** is the production auth and data authority.
- **Email/password** authentication is required.
- **Forgot password** and **reset password** flows are required.

### 6.2  Google OAuth Fallback Rule

Google OAuth is included in beta 0.1 **only if** Google Cloud OAuth credentials are ready before the backend auth implementation gate closes (Phase 2).

If the credentials are not ready before the gate closes:

- Google OAuth is explicitly deferred to beta 0.2.
- Beta 0.1 launches without Google login.
- The public auth UI must not advertise a login option that is not actually available.
- This deferral does not block the launch.

---

## 7  Frozen Quota and Storage Policy

### 7.1  Free-Tier Storage Cap

Free-tier storage is capped at **500 MB**.

This aligns with the existing `account-plan-quota-model.md` frozen policy.

### 7.2  Plan Tiers for Beta 0.1

Beta 0.1 has only the **free** tier. The `pro` and `enterprise` tiers exist in the quota model but are not exposed or activated in beta 0.1.

---

## 8  Frozen Beta 0.2 Deferrals

The following are explicitly frozen into beta 0.2 and must not be included in the beta 0.1 launch-critical path:

| Feature | Notes |
|---|---|
| Subscriptions and payments | First payment release |
| Store and marketplace commerce | Not a public beta 0.1 surface |
| Seller flows | Not a public beta 0.1 surface |
| Admin panel (public) | Internal admin exists but is not a public surface |
| Plugin marketplace | Deferred with store |
| Package marketplace | Deferred with store |
| Google OAuth (if credentials not ready) | Fallback rule applies |
| Premium card cosmetics | Identity card stays free and emotion-first |

---

## 9  Code-Level Configuration Anchors

This doctrine is materialized in code through two frozen configuration files:

### 9.1  Frontend Configuration

`dev/frontend/src/lib/forgeConfig.ts` — frozen product constants for the frontend.

Contains: product name, domain, beta scope (included/excluded route groups), account card format, username rules, storage cap, BYOK flag, and beta 0.2 deferrals.

### 9.2  Backend Configuration

`dev/backend/forge_config.py` — frozen product constants for the backend.

Contains: admin email, founding member registrations, reserved usernames, member-numbering policy, username rules, auth floor, storage cap, beta scope, and BYOK flag.

These files are **import-only configuration** — they declare the frozen decisions. They do not implement features. Later phases import from these files to enforce the frozen rules.

---

## 10  Exit Criteria Checklist

- [x] Public product name `Forge` is frozen (§2.1).
- [x] Public domain `forgefora.com` is frozen (§2.1).
- [x] Internal codebase identity `JuLia` is preserved (§2.2).
- [x] Beta 0.1 scope is frozen (§3).
- [x] Beta-excluded surfaces are listed (§3.2).
- [x] BYOK-only AI usage is frozen (§3.3).
- [x] Account card title format is frozen (§4.1).
- [x] Display name label `My name` is frozen (§4.2).
- [x] Case-insensitive usernames with 30-day cooldown are frozen (§5.1).
- [x] Founding member numbering without zero padding is frozen (§5.2).
- [x] `aiearngrok@gmail.com` as admin and member 0 is frozen (§5.3).
- [x] Username `j` reserved for founder is frozen (§5.3).
- [x] Username `a` and member 1 reserved for Aishwarya is frozen (§5.3).
- [x] Auth floor (Supabase, email/password, forgot/reset password) is frozen (§6.1).
- [x] Google OAuth fallback rule is frozen (§6.2).
- [x] Free-tier storage cap at 500 MB is frozen (§7.1).
- [x] Beta 0.2 deferrals are frozen (§8).

---

*Document version: 1.0 — Phase 0 Forge beta 0.1 identity and scope freeze*
