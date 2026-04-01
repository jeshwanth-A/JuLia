# JuLia Marketplace Production Master Plan

Status: Active source of truth for the commercial productization pass
Owner: JuLia core team
Mode: Private multi-user SaaS, store-first launch, Stripe Connect marketplace, Supabase auth/data, public release only after the release gate passes
Depends on: `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md` through `Phase 4`
Supersedes: Ad hoc store, billing, seller, admin, and launch-readiness work that is not explicitly sequenced in this plan

## Progress Board

- `11/11 phases complete`

## Score Board

- Current score: `94/100`
- Target final score: `94/100`
- Planned score change by phase:
  - `Phase 0` `+4` -> `30/100`
  - `Phase 1` `+8` -> `38/100`
  - `Phase 2` `+8` -> `46/100`
  - `Phase 3` `+9` -> `55/100`
  - `Phase 4` `+10` -> `65/100`
  - `Phase 5` `+8` -> `73/100`
  - `Phase 6` `+7` -> `80/100`
  - `Phase 7` `+5` -> `85/100`
  - `Phase 8` `+3` -> `88/100`
  - `Phase 9` `+3` -> `91/100`
  - `Phase 10` `+3` -> `94/100`

---

## Mission

Turn JuLia from a strong local-first runtime with package scaffolding into a real release-candidate marketplace product that can be pushed from a private GitHub repository and deployed without reopening product fundamentals.

After this plan:

1. JuLia remains a private repository during development, which is normal and expected for a serious product.
2. Buyers use a polished public store surface instead of the current package-management feel.
3. Sellers onboard through Stripe Connect, publish packages through a governed submission flow, and receive payouts through platform-controlled finance truth.
4. JuLia captures a `5%` marketplace fee from each buyer transaction through the Stripe marketplace flow.
5. Auth, ownership, entitlements, project visibility, and package access are enforced by backend authority, not by frontend hiding.
6. Ratings, reviews, moderation, support, refunds, audit, and tax-sensitive finance surfaces are part of the product shape rather than postponed hand-waving.
7. Hosting is the only major step left after this plan is executed and the release gate passes.

---

## Locked Product Decisions

- [x] Repository stays private on GitHub during development.
- [x] Product target is multi-user SaaS from day one.
- [x] Store launches before subscriptions; subscription hooks may remain but are not launch blockers.
- [x] Commerce model is `Stripe Connect marketplace`, not merchant-of-record accounting inside JuLia.
- [x] Platform fee is `5%` of each buyer package purchase.
- [x] Production auth and persistence standardize on `Supabase`.
- [x] Billing and quota enforcement are account-level, while project settings, defaults, budgets, and package activation remain project-level.
- [x] Purchases and entitlements are `per user`, not per project.
- [x] Spend visibility must distinguish JuLia-billed commerce from BYOK provider-usage estimates.
- [x] Teams and shared-project collaboration are out of scope for this launch.
- [x] Users must never see the real server or repository filesystem.
- [x] Hosted uploads are quota-bound and abuse-controlled; JuLia is not an open-ended file or video host.
- [x] Seller and admin surfaces are first-class product areas, not afterthought utilities.
- [x] Open marketplace means public discovery for buyers, not unreviewed self-publish for sellers.
- [x] Target is a production-grade release candidate, not a fake `100/100` promise.

---

## Current Repo Reality

The current repository already contains useful substrate, but it is not yet a real two-sided marketplace.

What exists and should be preserved where useful:

- `dev/backend/routers/plugins.py` exposes package listing, upload, install, uninstall, enable, disable, rollback, and marketplace routes.
- `dev/backend/services/plugin_service.py` already persists marketplace metadata and available package manifests.
- `dev/backend/routers/billing.py` and `dev/backend/services/billing_service.py` already create Stripe checkout sessions.
- `dev/frontend/src/app/plugins/page.tsx` and `dev/frontend/src/app/plugins/[id]/page.tsx` already provide package-facing web surfaces.
- Supabase SQL already includes `plugin_marketplace` metadata persistence in `dev/backend/sql/supabase_phase6_plugin_marketplace.sql`.

What is materially missing and must be built before release:

- Stripe Connect seller onboarding and payout ownership.
- Persistent finance truth for orders, purchases, payment events, entitlements, refunds, disputes, and payout ledgers.
- Tax-aware commerce architecture and invoice-grade purchase records.
- Seller profiles, seller dashboards, and admin backoffice workflows.
- Ratings, reviews, moderation, abuse handling, and package trust signals.
- A polished buyer store experience with serious search, filters, compatibility signals, and ownership state.
- Account shell, user avatar/menu, profile, security/session management, billing portal, limits views, and project settings surfaces.
- Quota and metering truth for active projects, storage, uploads, bandwidth, file sizes, and plan exhaustion behavior.
- Hard user/project/resource visibility isolation across runtime surfaces.
- Release-grade security, observability, support tooling, and reconciliation workflows.

The biggest hard truth in the current code is this:

- `dev/backend/services/billing_service.py` still keeps billing authority in memory when Stripe webhook-backed persistence should own the truth.
- `dev/backend/services/plugin_service.py` still treats the marketplace as package metadata plus install flow, not as a regulated commerce domain.
- `dev/frontend/src/app/plugins/page.tsx` still reads like a package control panel more than a production storefront.
- The repo does not yet expose a complete account-plan, usage, quota, and spend dashboard surface for buyers.
- The repo does not yet enforce hosted upload policy strongly enough to trust public usage at scale.

---

## Phase 0 - Commerce Model and Scope Lock

Completion checkbox: [x]

Primary purpose:

Freeze the commercial product shape so later implementation phases do not reopen the business model, seller model, or launch target.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Lock the repo as private during development.
- Lock `Stripe Connect marketplace` as the payment and payout model.
- Lock `Supabase` as the production auth and persistence authority.
- Lock `5%` platform fee on buyer package purchases.
- Lock store-first release scope and explicitly defer subscription launch as a separate later track.
- Lock open marketplace discovery with mandatory submission review before listing goes live.
- Lock per-user purchases, no teams, and no shared-project launch dependency.
- Lock the rule that users never browse raw server filesystems.

Repository targets:

- `JuLia/extra/jplan/julia-marketplace-production-master-plan.md`
- `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md`

Exit criteria:

- Commercial model is frozen.
- Launch scope is frozen.
- The plan can now sequence real work without further product ambiguity.

Serial dependency:

This phase is complete and is the prerequisite for the rest of the plan.

---

## Phase 1 - Sovereign Dependency and Product Boundary Freeze

Completion checkbox: [x]

Primary purpose:

Freeze the product boundary that the marketplace will sit on top of, so the commercial product does not get built against unstable runtime behavior, unstable interaction contracts, or leaky visibility rules.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Complete and freeze `Phase 1` through `Phase 4` of `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md`.
- Freeze the distinction between:
  - project-owned user content,
  - runtime/store package metadata,
  - seller/admin operational data,
  - platform-only internal control surfaces.
- Freeze the distinction between:
  - account-level plan, billing, quota, usage, identity, and session surfaces,
  - project-level settings, defaults, archive state, package activation, and budget warnings.
- Freeze the rule that the buyer-facing store is commercial catalog data, not a direct reflection of `system/packages/*` filesystem structure.
- Freeze the product nouns for launch: `projects`, `files`, `visions`, `work items`, `saved views`, `packages`, `seller`, `order`, `entitlement`, `review`.
- Freeze the buyer account shell nouns for launch: `profile`, `avatar menu`, `billing`, `usage`, `limits`, `project settings`, `security sessions`, `notifications`.
- Freeze the user visibility model:
  - user sees only owned projects and entitled resources,
  - seller sees only owned listings and finance state,
  - admin sees moderation and platform operations,
  - nobody except platform internals sees raw server structure.
- Freeze the interaction contract boundary so store install and purchase flows can later call back into JuLia safely.
- Freeze the route-candidate fact surface and response-interaction canvas boundary from the sovereignty plan so commercial install, entitlement, and upgrade flows can plug into JuLia without dictating JuLia's route choice.
- Freeze the truth split between:
  - JuLia-billed charges and receipts,
  - seller earnings and platform fee truth,
  - BYOK provider-usage estimates that must be clearly labeled when they are not provider-authoritative.

Repository targets:

- `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md`
- `JuLia/extra/docs/julia.md`
- `JuLia/system/contracts.py`
- `JuLia/dev/backend/services/contracts.py`

Exit criteria:

- The sovereignty plan is frozen through `Phase 4`.
- Product boundaries are frozen tightly enough that commerce schemas and APIs can be designed once.
- No later phase needs to guess how store, runtime, and project visibility relate.

Serial dependency:

This phase is strictly serial after `Phase 0`.

---

## Phase 2 - Marketplace Domain, Data, and Compliance Contract Freeze

Completion checkbox: [x]

Primary purpose:

Design the marketplace as a real commerce domain before implementation begins, including data model, Stripe Connect flow, review policy, tax posture, and API boundaries.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Define the canonical marketplace entities and states, including at minimum:
  - `user_profile`
  - `account_plan`
  - `plan_billing_state`
  - `quota_policy`
  - `quota_snapshot`
  - `usage_metering_event`
  - `upload_policy`
  - `abuse_enforcement_state`
  - `project_settings`
  - `project_budget_policy`
  - `security_session`
  - `provider_usage_estimate`
  - `seller_profile`
  - `seller_stripe_account`
  - `package_listing`
  - `package_listing_version`
  - `package_submission`
  - `listing_review_decision`
  - `order`
  - `order_line`
  - `payment_event`
  - `entitlement`
  - `review`
  - `review_report`
  - `refund_case`
  - `dispute_case`
  - `payout_ledger_entry`
  - `tax_snapshot`
  - `finance_reconciliation_run`
- Freeze the Stripe Connect purchase flow, including seller onboarding, buyer checkout, platform fee capture, payout timing, refund behavior, dispute synchronization, and idempotent webhook truth.
- Freeze the account-plan and quota model:
  - account-level plan state
  - active-project cap
  - storage quota
  - upload bandwidth quota
  - max file size
  - allowed media types
  - upload rate limit
  - quota exhaustion behavior
  - archive or delete behavior relative to project caps
  - abuse escalation and suspension states
- Freeze the tax posture for launch:
  - Stripe-driven tax calculation where supported,
  - immutable tax snapshots per paid order,
  - explicit operational handling for unsupported jurisdictions and legal review exceptions.
- Freeze the seller submission workflow:
  - draft
  - submitted
  - under_review
  - approved
  - rejected
  - published
  - suspended
- Freeze review and trust rules:
  - verified-purchase reviews only
  - moderation controls
  - seller suspension and takedown controls
  - versioned review on major listing updates
- Freeze the API boundaries for three product areas:
  - buyer store APIs
  - seller console APIs
  - admin backoffice APIs
- Freeze the API boundaries for buyer account and project-control surfaces:
  - account profile and avatar APIs
  - session and security APIs
  - billing and receipt APIs
  - usage and limits APIs
  - project settings and budget APIs
  - upload-policy and quota-check APIs
- Freeze the spend-visibility rules so the UI can show:
  - JuLia charges and receipts
  - package purchase history
  - seller earnings and platform fee views
  - BYOK usage estimates with explicit accuracy labeling
- Freeze the global app-shell requirements for launch:
  - user avatar or login icon entry point
  - account menu
  - plan badge and limit summary
  - project settings entry points
  - notifications or status surfaces where launch-critical warnings appear
- Freeze the migration path from the current `plugin_marketplace` metadata table into the new marketplace domain.

Repository targets:

- `JuLia/dev/backend/sql/`
- `JuLia/dev/backend/services/contracts.py`
- `JuLia/dev/backend/routers/plugins.py`
- `JuLia/dev/backend/routers/billing.py`
- `JuLia/extra/docs/`

Exit criteria:

- Database contract is frozen.
- Stripe Connect contract is frozen.
- Review, refund, dispute, and tax rules are frozen.
- Frontend and backend implementation can now proceed without schema churn.

Serial dependency:

This phase is strictly serial after `Phase 1`.

---

## Phase 3 - Identity, Ownership, Entitlement, and Visibility Firewall Backend

Completion checkbox: [x]

Primary purpose:

Implement the hard backend authority that determines who can see which projects, which resources, which listings, and which purchases.

Recommended model: `gpt xhigh`

Concrete work:

- Harden production auth so the release path requires Supabase-backed identity and disables mock shortcuts outside explicit local development.
- Add account-profile, avatar, session, and account-settings primitives for authenticated users.
- Add seller and admin role models without weakening ordinary user isolation.
- Add account-plan, quota-snapshot, usage-metering, and spend-summary APIs.
- Implement row-level ownership and role checks for:
  - users
  - projects
  - project-scoped files, visions, work items, and saved views
  - seller-owned listings and drafts
  - admin-only moderation and finance records
- Add per-user entitlement enforcement so paid packages and future installs depend on purchase truth, not frontend assumptions.
- Add per-project settings, budget-policy, archive-state, and package-activation APIs without turning projects into separate billing accounts.
- Enforce upload-policy, storage, bandwidth, file-size, and media-type limits before accepting writes.
- Add metering and abuse-enforcement state transitions for hosted uploads and large artifact creation.
- Refactor runtime-facing file, view, work-item, and similar APIs so project scope and user scope are enforced end to end.
- Ensure marketplace catalog responses expose only public approved listing data for buyers.
- Ensure seller responses expose only that seller's private drafts, finance state, and moderation outcomes.
- Add migration logic from current package metadata and current runtime scoping to the new ownership model.

Repository targets:

- `JuLia/dev/backend/services/auth_service.py`
- `JuLia/dev/backend/routers/auth.py`
- `JuLia/dev/backend/routers/projects.py`
- `JuLia/dev/backend/routers/runtime_backbone.py`
- `JuLia/dev/backend/services/runtime_backbone_service.py`
- `JuLia/dev/backend/services/persistence_service.py`
- `JuLia/dev/backend/sql/`

Exit criteria:

- A buyer can only access owned projects and entitled marketplace resources.
- A seller can only access owned seller resources.
- Admin-only operations are isolated.
- Runtime visibility is backend-enforced rather than UI-hidden.

Serial dependency:

This phase is strictly serial after `Phase 2`.

---

## Phase 4 - Commerce Core Backend and Finance Truth Pipeline

Completion checkbox: [x]

Primary purpose:

Replace the current checkout scaffolding with real persisted marketplace finance authority.

Recommended model: `gpt xhigh`

Concrete work:

- Replace in-memory billing truth with database-backed finance authority.
- Add account-billing state and receipt-grade spend history so buyers can inspect what JuLia billed them.
- Implement Stripe Connect seller onboarding and account status synchronization.
- Implement buyer checkout creation for paid packages with JuLia's `5%` platform fee.
- Implement idempotent webhook ingestion for checkout completion, payment events, refunds, disputes, payout changes, and account updates.
- Build persistent order and payment state machines.
- Build immutable purchase records, tax snapshots, and receipt-grade order details.
- Reuse the same finance ledger primitives for any launch-time account-plan billing state instead of creating a separate billing subsystem.
- Grant or revoke entitlements from payment truth instead of immediate optimistic mutation.
- Block package install, enable, and update flows when entitlement or payment truth does not allow access.
- Add payout-ledger truth so the platform can answer what the buyer paid, what JuLia kept, what the seller earned, what is pending, and what was refunded.
- Add reconciliation jobs and finance repair tooling so failed webhooks or partial states can be repaired safely.

Repository targets:

- `JuLia/dev/backend/services/billing_service.py`
- `JuLia/dev/backend/routers/billing.py`
- `JuLia/dev/backend/services/plugin_service.py`
- `JuLia/dev/backend/services/persistence_service.py`
- `JuLia/dev/backend/sql/`
- `JuLia/dev/backend/adapters/stripe_adapter.py`

Exit criteria:

- No launch-critical finance truth lives only in memory.
- Paid package access flows from persistent order truth.
- Seller payout state is inspectable.
- Refund and dispute events are represented in the platform ledger.

Serial dependency:

This phase is strictly serial after `Phase 3`.

---

## Phase 5 - Store Trust, Review, Ratings, and Moderation Backend

Completion checkbox: [x]

Primary purpose:

Make the open marketplace safe enough to publish by adding real trust and governance substrate.

Recommended model: `gpt xhigh`

Concrete work:

- Build seller submission and review workflows for new listings and risky version updates.
- Add listing-policy validation for metadata, compatibility claims, package signatures, prohibited content, and unsafe package patterns.
- Add moderation queues, reviewer decisions, appeal states, suspension controls, and takedown actions.
- Add verified-purchase review and rating primitives with abuse reporting and moderation controls.
- Add package trust signals for buyers, including approval state, version history, seller identity, compatibility, and review counts.
- Add fraud and abuse heuristics for review spam, suspicious seller behavior, refund spikes, entitlement anomalies, and quota or upload abuse.
- Add explicit rollback and delist controls that preserve prior purchase truth.

Repository targets:

- `JuLia/dev/backend/services/plugin_service.py`
- `JuLia/dev/backend/services/persistence_service.py`
- `JuLia/dev/backend/services/contracts.py`
- `JuLia/dev/backend/routers/plugins.py`
- `JuLia/dev/backend/sql/`

Exit criteria:

- The marketplace can be open to buyers without allowing instant unreviewed seller publication.
- Ratings and reviews are verified and moderate-able.
- Seller and package trust decisions are auditable.

Serial dependency:

This phase is strictly serial after `Phase 4`.

---

## Phase 6 - Seller and Admin Operational Backend

Completion checkbox: [x]

Primary purpose:

Provide the backend APIs and operational tools required for seller management, finance operations, moderation, and support.

Recommended model: `gpt xhigh`

Concrete work:

- Build seller-console APIs for:
  - seller profile
  - onboarding status
  - listing drafts and submissions
  - sales analytics
  - payout status
  - moderation feedback
  - tax/account readiness
- Build admin-backoffice APIs for:
  - submission review queue
  - seller approval and suspension
  - refund and dispute operations
  - review abuse queue
  - finance reconciliation status
  - entitlement repair and support lookup
  - audit exports and platform health views
- Build support tooling APIs for purchase lookup, order repair, entitlement replay, and listing emergency actions.
- Build account-operations APIs for plan lookup, quota overrides, upload-abuse review, storage cleanup, and usage repair.
- Add durable audit records for every admin and finance-sensitive action.
- Add notification/event outputs needed by frontend consoles and future email or ops hooks.

Repository targets:

- `JuLia/dev/backend/routers/`
- `JuLia/dev/backend/services/`
- `JuLia/dev/backend/sql/`
- `JuLia/dev/backend/services/contracts.py`

Exit criteria:

- Seller-facing and admin-facing product areas have stable backend authority.
- Support and finance operations no longer depend on direct database spelunking.
- Frontend lanes can build against frozen APIs.

Serial dependency:

This phase is strictly serial after `Phase 5`. Shared APIs must freeze here before any parallel frontend lane begins.

---

## Phase 7 - Buyer Store, Account Shell, and Purchase Experience

Completion checkbox: [x]

Primary purpose:

Replace the current package-management feel with a polished buyer-facing marketplace experience.

Recommended model: `3.1`

Concrete work:

- Rework the current `/plugins` store surface into a real catalog and detail experience.
- Build the authenticated buyer app shell with user avatar or login icon, account menu, account navigation, plan badge, and limit summary.
- Build account profile, billing, receipts, usage, limits, and security-session surfaces.
- Build project settings surfaces for archive state, defaults, package activation, and budget or warning thresholds inside account-level caps.
- Build search, filters, sorting, categories, pricing display, rating display, compatibility cues, and trust badges.
- Build polished product pages with screenshots or previews, changelogs, seller identity, review summaries, and purchase/install state.
- Build owned-package views, purchase history views, entitlement state, update notices, and refund/contact paths where applicable.
- Build spend views that clearly separate JuLia-billed charges from BYOK usage estimates.
- Make checkout, purchase-success, purchase-failure, and entitlement-refresh states production-grade.
- Remove console-like wording that makes the store feel like internal package tooling.

Repository targets:

- `JuLia/dev/frontend/src/app/plugins/page.tsx`
- `JuLia/dev/frontend/src/app/plugins/[id]/page.tsx`
- `JuLia/dev/frontend/src/components/plugins/`
- `JuLia/dev/frontend/src/lib/api.ts`

Exit criteria:

- A buyer can discover, trust-evaluate, purchase, and manage packages without touching internal-looking controls.
- A buyer can inspect plan, limits, spend, security sessions, and project settings from a coherent account shell.
- The store looks and behaves like a real product area rather than package scaffolding.

Parallel dependency:

This lane may run in parallel with `Phase 8` and `Phase 9` only after `Phase 6` is fully completed and frozen.

---

## Phase 8 - Seller Console Frontend

Completion checkbox: [x]

Primary purpose:

Build the seller-facing product area for listing, pricing, submission, finance visibility, and payout readiness.

Recommended model: `3.1`

Concrete work:

- Build seller onboarding and account-readiness flows tied to Stripe Connect status.
- Build listing creation, editing, pricing, versioning, and submission UIs.
- Build seller analytics views for sales, refunds, reviews, and payout state.
- Build moderation-feedback, rejection-reason, and resubmission flows.
- Build seller settings, identity, compliance warnings, and usage notices so sellers know what blocks listing or payout.

Repository targets:

- `JuLia/dev/frontend/src/app/`
- `JuLia/dev/frontend/src/components/`
- `JuLia/dev/frontend/src/lib/api.ts`

Exit criteria:

- Sellers can operate without admin hand-holding for routine listing and payout-prep tasks.
- Seller console quality matches the seriousness of the buyer store.

Parallel dependency:

This lane may run in parallel with `Phase 7` and `Phase 9` only after `Phase 6` is fully completed and frozen.

---

## Phase 9 - Admin Backoffice Frontend

Completion checkbox: [x]

Primary purpose:

Build the admin-facing operational surface required to run the marketplace safely after launch.

Recommended model: `3.1`

Concrete work:

- Build review and moderation queues for listings, versions, reviews, and abuse reports.
- Build seller oversight and enforcement views.
- Build refund, dispute, payout, finance-reconciliation, and quota-abuse review views.
- Build support lookup tools for orders, users, entitlements, and package incidents.
- Build platform-health dashboards for approval backlog, refund spikes, payout failures, and fraud alerts.

Repository targets:

- `JuLia/dev/frontend/src/app/`
- `JuLia/dev/frontend/src/components/`
- `JuLia/dev/frontend/src/lib/api.ts`

Exit criteria:

- Admins can run the marketplace from JuLia's own backoffice without falling back to direct database access.
- Moderation, finance, and support operations are inspectable and fast enough for launch.

Parallel dependency:

This lane may run in parallel with `Phase 7` and `Phase 8` only after `Phase 6` is fully completed and frozen.

---

## Phase 10 - Security, Observability, Verification, and Release Gate

Completion checkbox: [x]

Primary purpose:

Merge the backend and frontend outputs into a release candidate with no known launch blockers.

Recommended model: `gpt xhigh`

Concrete work:

- Harden secrets, webhook verification, RBAC, upload safety, rate limits, and audit completeness.
- Add observability for buyer checkout flow, seller onboarding flow, moderation flow, payout flow, and entitlement flow.
- Add regression coverage for:
  - auth and ownership isolation
  - account-shell and session flows
  - quota and upload enforcement
  - usage metering and limits visibility
  - purchase to entitlement grant
  - refund and dispute behavior
  - seller onboarding and payout status
  - moderation decisions
  - rating and review constraints
  - buyer store UI critical paths
  - seller console and admin console critical paths
- Run migration and rollback drills for the new marketplace schema.
- Produce launch documents:
  - release checklist
  - support runbook
  - finance reconciliation runbook
  - moderation runbook
  - storage and abuse response runbook
  - incident rollback notes
- Confirm the repository is deployment-ready and that the remaining work is host-specific configuration and rollout only.

Repository targets:

- `JuLia/dev/tests/`
- `JuLia/dev/backend/`
- `JuLia/dev/frontend/`
- `JuLia/extra/reports/`
- `JuLia/README.md`

Exit criteria:

- No launch-critical finance, security, moderation, or entitlement blockers remain open.
- Buyer, seller, and admin product areas are consistent with the frozen contracts.
- JuLia is ready for GitHub push and hosting rollout.

Serial dependency:

This phase is strictly serial after `Phase 7`, `Phase 8`, and `Phase 9` are all complete.

---

## Execution Roadmap

### Roadmap A - Strict serial backbone

These phases must run in order with no overlap because they define or change shared contracts, roles, finance authority, and public behavior:

- `Phase 0 -> Phase 1 -> Phase 2 -> Phase 3 -> Phase 4 -> Phase 5 -> Phase 6`

### Roadmap B - Parallel frontend lanes

Only after `Phase 6` is frozen, three parallel lanes may begin:

- Buyer lane: `Phase 7`
- Seller lane: `Phase 8`
- Admin lane: `Phase 9`

### Roadmap C - Final release gate

- `Phase 10` begins only after all three frontend lanes are complete and merged.

### Immediate starting point

Before any store-specific implementation starts, finish the upstream dependency work in `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md` through `Phase 4` and freeze those outputs.

---

## Risk Register

### Risk 1 - Scope inflation from chasing fantasy perfection

- Severity: `high`
- Why it matters: enterprise-grade aspirations can silently expand into endless product churn.
- Mitigation: treat `94/100 release candidate` as the target, not mythical perfection; do not reopen locked decisions without explicit plan revision.

### Risk 2 - Open marketplace abuse

- Severity: `high`
- Why it matters: open discovery without real review, moderation, and seller enforcement will degrade trust immediately.
- Mitigation: keep public discovery open, but require seller submission review before publication and version-risk review before sensitive updates.

### Risk 3 - Tax and jurisdiction complexity

- Severity: `high`
- Why it matters: Stripe Connect plus real marketplace tax handling is materially more complex than plain checkout.
- Mitigation: freeze the tax posture in `Phase 2`, store immutable tax snapshots, and document unsupported jurisdictions and operational exceptions before launch.

### Risk 4 - Finance truth drift

- Severity: `high`
- Why it matters: webhook lag, duplicate events, or optimistic entitlement grants can create broken purchases and payout mismatches.
- Mitigation: webhook idempotency, persistent ledgers, reconciliation jobs, entitlement repair tooling, and audit trails are mandatory.

### Risk 5 - Package security and seller trust

- Severity: `high`
- Why it matters: a marketplace that distributes unsafe packages will destroy trust fast.
- Mitigation: submission review, signature and metadata validation, moderation controls, rollback paths, and seller suspension authority.

### Risk 6 - Visibility firewall regressions

- Severity: `high`
- Why it matters: leaking another user's projects, packages, orders, or seller data is a launch blocker.
- Mitigation: implement backend ownership and role checks before store polish, and test them aggressively.

### Risk 7 - Runtime and marketplace contract drift

- Severity: `medium`
- Why it matters: if JuLia runtime contracts keep moving while the marketplace is built, seller/buyer/admin work will churn badly.
- Mitigation: make `Phase 1` non-negotiable and do not parallelize implementation before those contracts freeze.

### Risk 8 - Frontend polish mismatch across buyer, seller, and admin areas

- Severity: `medium`
- Why it matters: a strong buyer store with weak seller or admin surfaces still creates operational failure.
- Mitigation: keep the three frontend lanes explicit and require all of them before the release gate.

### Risk 9 - Private repo hygiene and secret handling

- Severity: `medium`
- Why it matters: private GitHub is normal, but careless secrets, unsafe CI, or leaked env files are still fatal.
- Mitigation: keep repo private, use environment secrets, protect branches, and include secret hygiene in `Phase 10`.

### Risk 10 - Storage and upload abuse

- Severity: `high`
- Why it matters: a hosted product with weak quotas can be turned into a free file host or video dump very quickly.
- Mitigation: freeze quota policy in `Phase 2`, enforce limits before writes in `Phase 3`, and add abuse review plus cleanup tooling in `Phase 6` and `Phase 10`.

### Risk 11 - Unclear account-vs-project boundaries

- Severity: `medium`
- Why it matters: mixing account billing with project configuration creates billing confusion, UI sprawl, and backend churn.
- Mitigation: keep billing and quota truth account-level, keep project settings local to projects, and freeze that boundary in `Phase 1` and `Phase 2`.

### Risk 12 - Misleading spend visibility

- Severity: `medium`
- Why it matters: if JuLia mixes platform-billed spend with BYOK estimates, users will stop trusting the billing UI.
- Mitigation: label every spend surface clearly, store provider-usage estimates separately, and never present estimates as authoritative charges.

---

## How to execute it

- Strict serial order: `Phase 0 -> Phase 1 -> Phase 2 -> Phase 3 -> Phase 4 -> Phase 5 -> Phase 6`.
- Parallel lanes begin only after `Phase 6` is fully completed and frozen.
- Parallel lanes: `Phase 7`, `Phase 8`, and `Phase 9` can run together.
- What must be stable before the parallel lanes begin:
  - sovereignty plan frozen through `Phase 4`, including route-candidate facts and response-interaction canvas contract
  - marketplace schema and compliance contract frozen
  - auth, ownership, and entitlement firewall landed
  - account-plan, quota, usage, and project-settings boundaries landed
  - commerce ledger and Stripe Connect flow landed
  - review, moderation, and seller/admin backend APIs frozen
- `Phase 10` must wait until `Phase 7`, `Phase 8`, and `Phase 9` are all complete and merged cleanly.
- Single model by phase:
  - `Phase 0` -> `opus(4.6 thinking)`
  - `Phase 1` -> `opus(4.6 thinking)`
  - `Phase 2` -> `opus(4.6 thinking)`
  - `Phase 3` -> `gpt xhigh`
  - `Phase 4` -> `gpt xhigh`
  - `Phase 5` -> `gpt xhigh`
  - `Phase 6` -> `gpt xhigh`
  - `Phase 7` -> `3.1`
  - `Phase 8` -> `3.1`
  - `Phase 9` -> `3.1`
  - `Phase 10` -> `gpt xhigh`
