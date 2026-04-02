# Forge Beta 0.1 Launch Plan

Status: Active source of truth for Forge public beta launch
Owner: Jeshwanth
Mode: Private GitHub development, public beta on `forgefora.com`, single-host SaaS, Supabase auth/data, BYOK-only AI for beta `0.1`, monetization deferred to beta `0.2`
Supersedes: Ad hoc launch, auth, rebrand, and deployment notes that are not explicitly sequenced here

## Progress Board

- `2/9 phases complete`

## Score Board

- Current score: `40/100`
- Target final score: `92/100`
- Planned score change by phase:
- `Phase 0` `+6` -> `32/100`
- `Phase 1` `+8` -> `40/100`
- `Phase 2` `+14` -> `54/100`
- `Phase 3` `+12` -> `66/100`
- `Phase 4` `+7` -> `73/100`
- `Phase 5` `+7` -> `80/100`
- `Phase 6` `+7` -> `87/100`
- `Phase 7` `+3` -> `90/100`
- `Phase 8` `+2` -> `92/100`

---

## Mission

Take the current JuLia codebase and launch it publicly as `Forge` on `forgefora.com` without exposing unfinished marketplace surfaces, while giving users a personalized identity card, real authentication, a clean account system, and a production deployment path that one person can actually operate.

After this plan:

1. Users see `Forge`, not `JuLia`, across the public product.
2. The public beta `0.1` includes the core user app only: landing, auth, projects, workspace, settings, and account.
3. `store`, `plugins`, `packages`, `seller`, and `admin` are hidden from the public beta path and render as `Coming soon` where needed.
4. `aiearngrok@gmail.com` is the first real admin and founding member `0`.
5. User identity includes a unique username, a display name under `My name`, and a card title of `Forge for <username>`.
6. Username uniqueness is case-insensitive and username changes are limited to once every `30` days.
7. Free-tier storage is capped at `500 MB`.
8. Beta `0.1` stays BYOK-only for AI usage.
9. Beta `0.2` becomes the first subscription and payment release.

---

## Locked Product Decisions

- Public product name is `Forge`.
- Public domain is `forgefora.com`.
- Public assistant or system identity is `Forge`.
- User-facing surfaces should not show the word `JuLia`.
- Internal code, imports, env names, and repository naming can remain `JuLia` for beta `0.1`.
- The account card title format is `Forge for <username>`.
- The visible profile field label is `My name`.
- Usernames are globally unique, case-insensitive, stored in normalized lowercase, and changeable only once per `30` days.
- Founding member numbers are simple integers with no zero padding.
- `aiearngrok@gmail.com` is the first real admin and founding member `0`.
- Username `j` is reserved for the admin founder account.
- Username `a` and founding member `1` are reserved for Aishwarya until claimed by her real account.
- Public signup is open to anyone as a normal user.
- Beta `0.1` is the core user app only and is not a store or seller launch.
- `store`, `plugins`, `packages`, `seller`, and `admin` stay out of the public beta path and render as `Coming soon` where a route must continue to exist.
- Beta `0.1` uses Supabase as the production auth and data authority.
- Beta `0.1` must support `email/password` plus `forgot/reset password`.
- Google OAuth is included in beta `0.1` only if credentials are ready before the auth implementation gate closes; otherwise it is deferred to beta `0.2` and does not block launch.
- Beta `0.1` is BYOK-only for AI usage.
- Free-tier storage is capped at `500 MB`.
- Beta `0.2` is the first release that adds subscriptions, payments, and monetization.

---

## Current Repo Reality

- The product is a three-service stack: `web` under `dev/frontend`, `api` under `dev/backend`, and `engine` under `dev/engine`.
- The checked-in `docker-compose.yml` is a transparent local stack and is not production-ready.
- Production guardrails in backend code already expect Supabase-backed auth and persistence.
- Frontend middleware and backend cookie behavior fit a single public origin better than split frontend and API domains.
- Account, quota, and session APIs already exist under `dev/backend/routers/account.py`, but they are not yet the stable public beta surface.
- Quota scaffolding already exists with a default free storage policy of `500 MB`.
- Many user-facing strings still say `JuLia`.
- Marketplace, seller, billing, and admin surfaces exist in the repo but are not ready to be exposed in beta `0.1`.
- The current local folder is not a valid git repository because `.git/` is empty, so a fresh git bootstrap is the correct path.

---

## Phase 0 - Public Identity and Beta Scope Lock

Completion checkbox: `[x]`

Primary purpose:

Freeze the public Forge identity, beta `0.1` scope, and account-card rules so later phases do not keep reopening the product shape.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Lock `Forge` as the public product and assistant name.
- Lock `forgefora.com` as the public domain.
- Lock the rule that users should not see `JuLia` anywhere in the public product.
- Lock beta `0.1` to `landing`, `auth`, `projects`, `workspace`, `settings`, and `account`.
- Lock `store`, `plugins`, `packages`, `seller`, and `admin` as out of scope for public beta `0.1`.
- Lock the account card title format to `Forge for <username>`.
- Lock the visible label `My name` for display-name presentation.
- Lock case-insensitive usernames with a `30` day change cooldown.
- Lock founding member numbering without zero padding.
- Lock `aiearngrok@gmail.com` as admin and member `0`.
- Lock username `j` for the founder account.
- Lock username `a` and member `1` as reserved for Aishwarya until her account claims them.
- Lock the beta `0.1` auth floor to Supabase `email/password` plus `forgot/reset password`.
- Lock the Google OAuth fallback rule so beta `0.1` does not stall if those credentials are not ready.
- Lock the free-tier storage cap to `500 MB`.
- Lock BYOK-only AI usage for beta `0.1`.
- Lock subscriptions, payments, store commerce, and monetization into beta `0.2`.

Repository targets:

- `JuLia/extra/jplan/forge-beta-0.1-launch-plan.md`
- `JuLia/dev/frontend/src/app`
- `JuLia/dev/frontend/src/components`
- `JuLia/dev/backend/routers`
- `JuLia/dev/backend/services`

Exit criteria:

- Public identity is frozen.
- Beta `0.1` scope is frozen.
- Account card rules are frozen.
- Beta `0.2` deferrals are frozen.

Serial dependency:

This phase is the prerequisite for the rest of the plan.

---

## Phase 1 - Production Topology and Release Contract Freeze

Completion checkbox: `[x]`

Primary purpose:

Freeze the production topology, release flow, and secrets contract so the implementation phases build toward one deployable shape.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Freeze one public origin at `https://forgefora.com`.
- Freeze reverse-proxy routing so `/` serves the web app, `/api` and `/ws` reach the backend, and the embedded engine stays behind the same domain boundary.
- Freeze manual deploy from `main` as the initial release workflow.
- Freeze the fresh git bootstrap path to a private GitHub repository.
- Freeze DigitalOcean as the first production host.
- Freeze Ubuntu `24.04`, Docker, Docker Compose, and Caddy as the default server stack.
- Freeze SSH-key-based server access as the required remote access method.
- Freeze the secrets matrix for GitHub, Supabase, Google Cloud, DigitalOcean, DNS, and optional shared AI keys.
- Freeze the rule that Supabase auth emails need a production SMTP provider before public traffic.
- Freeze the rule that Google OAuth ships in beta `0.1` only if the Google credentials exist before backend auth implementation closes.
- Freeze the persistent-storage split between Supabase-backed account data and server-backed managed runtime files with quota enforcement.
- Freeze a release branch policy where production deploys only `main` and development work happens before merge.

Repository targets:

- `JuLia/docker-compose.yml`
- `JuLia/dev/frontend/middleware.ts`
- `JuLia/dev/backend/routers/auth.py`
- `JuLia/docker-compose.prod.yml`
- `JuLia/Caddyfile`
- `JuLia/dev/deploy/`

Exit criteria:

- Production topology is frozen.
- Release flow is frozen.
- Secrets and environment contract are frozen.

Serial dependency:

This phase is strictly serial after `Phase 0`.

---

## Phase 2 - Backend Identity, Account, and Quota Authority

Completion checkbox: `[ ]`

Primary purpose:

Implement the real backend authority for authentication, account identity, member numbering, usernames, quotas, and admin bootstrap.

Recommended model: `gpt xhigh`

Concrete work:

- Create the Supabase project in the chosen India-near region.
- Apply the minimum production migrations required for auth, projects, sessions, account state, quotas, and profile data.
- Replace production mock-auth assumptions with real Supabase-backed auth.
- Mount and stabilize the account router so `/api/account/*` becomes a real beta `0.1` surface.
- Implement the founder bootstrap so `aiearngrok@gmail.com` becomes admin and founding member `0` on first real account creation or first verified login.
- Implement username normalization, uniqueness, reservation, and `30` day change cooldown enforcement.
- Reserve username `j` for the founder account.
- Reserve username `a` and member `1` for Aishwarya until claimed.
- Add durable member numbering that is never re-used and is not zero padded.
- Implement account-card payload fields needed by the frontend: username, display name, member number, plan tier, storage used, storage cap, roles, and auth provider hints.
- Enforce the `500 MB` free-tier storage cap in backend quota logic and upload policy checks.
- Keep billing and subscriptions out of beta `0.1` account authority.
- Keep seller and marketplace authority out of the beta `0.1` public flow.
- Implement `email/password` plus `forgot/reset password` as the required auth floor.
- If Google Cloud OAuth credentials are ready before the implementation gate closes, wire Google OAuth through Supabase in the same backend authority pass.
- If Google Cloud OAuth credentials are not ready before the gate closes, explicitly defer Google login to beta `0.2` and complete the rest of this phase anyway.
- Add or update backend verification for auth guardrails, account authority, quota enforcement, username rules, and member numbering.

Repository targets:

- `JuLia/dev/backend/main.py`
- `JuLia/dev/backend/routers/auth.py`
- `JuLia/dev/backend/routers/account.py`
- `JuLia/dev/backend/routers/deps.py`
- `JuLia/dev/backend/services/auth_service.py`
- `JuLia/dev/backend/services/persistence_service.py`
- `JuLia/dev/backend/services/marketplace_account_service.py`
- `JuLia/dev/backend/sql/`
- `JuLia/dev/tests/`

Exit criteria:

- Production auth no longer depends on mock shortcuts.
- Founder bootstrap works.
- Username and member-number authority is durable.
- Free-tier quota enforcement works at `500 MB`.
- Account APIs are stable enough for frontend beta work.

Serial dependency:

This phase is strictly serial after `Phase 1`.

---

## Phase 3 - Public Forge Surface and Account Card Cutover

Completion checkbox: `[x]`

Primary purpose:

Turn the user-facing app into a coherent Forge beta `0.1` experience with a clean auth flow, account card, and no leaked marketplace surfaces.

Recommended model: `3.1`

Concrete work:

- Replace user-facing `JuLia` copy with `Forge` across the public app.
- Update browser titles, metadata, auth copy, workspace copy, settings copy, and account copy so the public product consistently says `Forge`.
- Implement the account card with the locked presentation rules.
- Show card title as `Forge for <username>`.
- Show `My name` as the display-name field.
- Show founding member number as a simple integer.
- Show plan tier, quota usage, and BYOK-only messaging in the account surface.
- Keep the card emotionally personal without turning it into a public leaderboard.
- Hide `store`, `plugins`, `packages`, `seller`, and `admin` from the public beta path.
- Replace unavoidable route landings with `Coming soon` instead of broken pages.
- Remove dev-persona shortcuts and any public mock-auth affordances.
- Keep the public account page focused on profile, security, sessions, username management, storage usage, limits, and BYOK messaging.
- Remove or hide subscription, billing, store ownership, and seller controls from the beta `0.1` account surface.
- Implement a username edit flow that respects the `30` day cooldown.
- If Google OAuth shipped in `Phase 2`, expose it cleanly in login and signup flows.
- If Google OAuth was deferred, keep the public auth UI honest and do not advertise a login option that is not actually available.
- Update frontend tests for the final beta route map and account-card experience.

Repository targets:

- `JuLia/dev/frontend/src/app/(auth)/login/page.tsx`
- `JuLia/dev/frontend/src/app/(auth)/signup/page.tsx`
- `JuLia/dev/frontend/src/app/(auth)/forgot-password/page.tsx`
- `JuLia/dev/frontend/src/app/(auth)/reset-password/page.tsx`
- `JuLia/dev/frontend/src/app/account/page.tsx`
- `JuLia/dev/frontend/src/app/settings/page.tsx`
- `JuLia/dev/frontend/src/app/page.tsx`
- `JuLia/dev/frontend/src/components/`
- `JuLia/dev/frontend/src/hooks/useAuth.ts`
- `JuLia/dev/frontend/src/lib/api.ts`
- `JuLia/dev/frontend/src/lib/juliaRuntime.ts`
- `JuLia/dev/frontend/middleware.ts`

Exit criteria:

- Public users see `Forge`, not `JuLia`.
- The beta `0.1` route map is coherent.
- The account card is real and stable.
- Hidden beta-excluded surfaces no longer leak into normal user journeys.

Serial dependency:

This phase is strictly serial after `Phase 2`.

---

## Phase 4 - Repository Bootstrap and Production Deploy Artifacts

Completion checkbox: `[ ]`

Primary purpose:

Make the repository itself deployable from `main` with explicit production artifacts and a clean first push.

Status note:

- Local repository bootstrap artifacts landed on `2026-04-01`.
- Local `main` bootstrap and initial baseline commit are expected in this workspace.
- Private GitHub remote attachment remains an operator step because the final private repository URL is intentionally not stored in-repo.

Recommended model: `gpt xhigh`

Concrete work:

- Initialize a fresh git repository locally because the current `.git/` is empty.
- Connect the local repo to the private GitHub repository.
- Create `main` as the production branch.
- Create the initial production-safe commit history baseline.
- Add production environment templates without putting secrets in the repo.
- Add a production Compose file instead of reusing the dev-only local compose as-is.
- Add a Caddy configuration for one-domain HTTPS routing.
- Add a deployment runbook under a real deployment path in the repository.
- Add a solo-developer release workflow that states when to work locally, when to push, when to merge, and when to deploy.
- Keep the repository private during development and beta.

Repository targets:

- `JuLia/.gitignore`
- `JuLia/docker-compose.prod.yml`
- `JuLia/Caddyfile`
- `JuLia/dev/deploy/`
- `JuLia/README.md`
- `JuLia/.github/`

Exit criteria:

- The repo has a real production deployment path.
- The first clean push to GitHub is defined.
- `main` is ready to become the only deploy branch.

Serial dependency:

This phase begins only after `Phase 3` is complete.

Parallel rule:

This phase can run in parallel with `Phase 5`.

---

## Phase 5 - Hosted Infrastructure, DNS, SMTP, and SSH Provisioning

Completion checkbox: `[ ]`

Primary purpose:

Provision the real Forge host and control plane on DigitalOcean and Spaceship so the production deployment has somewhere correct to run.

Recommended model: `gpt xhigh`

Concrete work:

- Register `forgefora.com`.
- Keep DNS control in the provider panel you will actually use.
- Create a new DigitalOcean Ubuntu `24.04` droplet.
- Start at `2 vCPU` and `4 GB RAM` unless testing proves a higher size is required.
- Generate an SSH keypair and add the public key to the server.
- Verify remote access over SSH.
- Install Docker and the Docker Compose plugin.
- Install Caddy.
- Open only the needed ports: `22`, `80`, and `443`.
- Point DNS for `forgefora.com` at the droplet.
- Create persistent volumes for managed runtime files and engine state.
- Configure free TLS through Caddy and `Let's Encrypt` instead of buying paid SSL from the domain registrar.
- Set up a production SMTP provider for Supabase auth emails.
- Keep branded inbox mail hosting optional and separate from auth email delivery.

Repository targets:

- DigitalOcean droplet
- Spaceship DNS
- SSH key material on the operator machine
- production server runtime directories
- Supabase SMTP settings

Exit criteria:

- The server is reachable over SSH.
- DNS resolves to the server.
- Docker and Caddy are installed.
- Supabase has a real production email-sending path.

Serial dependency:

This phase begins only after `Phase 3` is complete.

Parallel rule:

This phase can run in parallel with `Phase 4`.

---

## Phase 6 - Launch Integration and Verification Gate

Completion checkbox: `[ ]`

Primary purpose:

Deploy Forge to the production host and verify that the public beta behaves correctly before announcing it.

Recommended model: `gpt xhigh`

Concrete work:

- Deploy `main` to the DigitalOcean server.
- Load production secrets and environment variables.
- Build and run all required services.
- Verify the site loads from `https://forgefora.com`.
- Verify signup, login, logout, forgot password, and reset password.
- Verify `aiearngrok@gmail.com` becomes admin and member `0`.
- Verify the account card shows the correct username, display name, member number, plan tier, and storage limits.
- Verify the reserved `a` and member `1` path works cleanly when Aishwarya creates her account.
- Verify public users cannot access seller, admin, store, or unfinished marketplace flows.
- Verify projects, workspace, settings, sessions, and persistence survive restart.
- Verify the `500 MB` cap actually blocks writes past the limit.
- Verify BYOK-only messaging is clear and the app does not pretend platform AI is included.
- Verify all public UI text and metadata show `Forge` instead of `JuLia`.
- If Google OAuth shipped, verify Google login end to end.
- If Google OAuth was deferred, verify the product does not advertise it and record the deferral cleanly for beta `0.2`.
- Run the repo verification suite and any focused launch smoke pack.
- Write rollback steps for the currently deployed commit.

Repository targets:

- deployed `main` branch
- production server
- `JuLia/dev/scripts/verify.py`
- launch smoke checklist artifacts

Exit criteria:

- The public beta stack is functionally green.
- Rollback steps exist.
- The launch gate is explicitly green.

Serial dependency:

This phase begins only after `Phase 4` and `Phase 5` are both complete.

---

## Phase 7 - Public Beta 0.1 Cutover and Early Operations

Completion checkbox: `[ ]`

Primary purpose:

Open Forge beta `0.1` to real users with enough operational safety that one person can actually run it.

Recommended model: `gpt xhigh`

Concrete work:

- Tag the launch commit.
- Turn on server backups or droplet snapshots.
- Turn on a basic uptime monitor.
- Record the exact live config, domain, server, and commit hash.
- Publish the site publicly.
- Create or invite the founder admin account if it has not been claimed yet.
- Let Aishwarya claim the reserved `a` account path and member `1` when desired.
- Watch the first production window closely for auth failures, SMTP issues, quota issues, and storage growth.
- Keep a first-24-hours rollback note ready.

Repository targets:

- GitHub release tag
- DigitalOcean backup settings
- uptime monitor target
- launch runbook notes

Exit criteria:

- Forge beta `0.1` is publicly live.
- Basic operations are in place.
- The first live window is supervised.

Serial dependency:

This phase begins only after `Phase 6` is fully green.

---

## Phase 8 - Beta 0.2 Monetization Contract Freeze

Completion checkbox: `[ ]`

Primary purpose:

Freeze the first monetization model only after beta `0.1` is live and observed, so payment work does not contaminate the launch-critical path.

Status note:

- Repo-level contract artifacts for this phase landed on `2026-04-02`.
- Live beta `0.1` observation remains the operator prerequisite before beta `0.2` payment implementation begins.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Freeze the first paid plans for beta `0.2`.
- Define `free`, `pro`, and `max` storage and usage ceilings.
- Freeze whether Google OAuth remains required for beta `0.2` if it was deferred from `0.1`.
- Freeze the first payment provider and subscription model.
- Decide whether cards stay purely identity-driven or gain premium cosmetic upgrades later.
- Decide whether premium card cosmetics, vanity username changes, founder bundles, or gifting are monetization features, not core access features.
- Keep the base identity card free so it helps emotion and retention before it becomes a revenue surface.

Repository targets:

- future beta `0.2` plan under `JuLia/extra/jplan/`
- future billing and pricing docs

Exit criteria:

- Beta `0.2` monetization rules are frozen.
- Payment work can begin without reopening beta `0.1` launch decisions.

Serial dependency:

This phase begins only after beta `0.1` is live and stable.

---

## How to execute it

1. Strict serial order is `Phase 0 -> Phase 1 -> Phase 2 -> Phase 3`.
2. Parallel lanes begin only after `Phase 3` is complete and frozen.
3. The parallel lanes are `Phase 4` and `Phase 5`.
4. `Phase 4` and `Phase 5` can run together because the product contract, public route map, auth floor, quota model, and account-card rules are already frozen by then.
5. What must be stable before the parallel lanes start is the public Forge identity, the beta `0.1` scope, the auth contract, the username and member-number rules, the `500 MB` quota policy, the BYOK-only rule, and the Google OAuth fallback rule.
6. `Phase 6` begins only after both parallel lanes are complete.
7. `Phase 7` begins only after `Phase 6` is fully green.
8. `Phase 8` begins only after beta `0.1` is live and stable.
9. Recommended model by phase:
10. `Phase 0` -> `opus(4.6 thinking)`
11. `Phase 1` -> `opus(4.6 thinking)`
12. `Phase 2` -> `gpt xhigh`
13. `Phase 3` -> `3.1`
14. `Phase 4` -> `gpt xhigh`
15. `Phase 5` -> `gpt xhigh`
16. `Phase 6` -> `gpt xhigh`
17. `Phase 7` -> `gpt xhigh`
18. `Phase 8` -> `opus(4.6 thinking)`
