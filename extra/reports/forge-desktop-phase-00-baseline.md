# Forge Desktop Distribution Phase 0 Baseline

**Phase:** 0 - Desktop distribution baseline
**Plan:** `extra/plans/forge-desktop-distribution-plan.md`
**Run time:** 2026-05-17T19:05:00+05:30
**HEAD:** `9576af7` (`chore: sync pending forge local state`)
**Status:** COMPLETE with one local environment blocker: Bun is not installed, so the embedded engine cannot currently auto-start on this machine.

## Scope

Phase 0 is an audit/report pass only. It intentionally made no runtime, backend, frontend, persistence, or Electron implementation changes.

This report establishes:

- current dev-mode boot truth,
- every current dev-vs-production behavior found in the codebase,
- every `is_production_mode()` / `_is_production_mode()` call site and its behavior,
- every current dev-bypass call site and its behavior,
- the public `PersistenceService` method surface that a SQLite adapter must implement or intentionally gate,
- environment variables that influence dev/production/desktop-adjacent behavior,
- the expected file-change manifest for Phases 1-12.

## Phase 31 Dependency

Phase 31 of `extra/docs/theplan.md` is complete locally.

Evidence:

- `extra/docs/theplan.md:1537` says: `Phase 31 - Final dev release gate is complete locally.`
- `extra/docs/theplan.md:1539` says not to invent Phase 32 and to move only into user-directed release/deploy preparation or targeted follow-up.
- `extra/reports/forge-final-dev-release-gate-latest.md` records Phase 31 as `PASSED locally`.

Current caveat: the Phase 31 release-gate report was written on an older HEAD (`41864a4`). The current checked-out HEAD for this Phase 0 audit is `9576af7`.

## Live Dev Baseline

| Check | Result |
| --- | --- |
| Backend liveness | PASS: `GET http://127.0.0.1:8000/health` returned status `ok`, environment `development`. |
| Backend readiness | DEGRADED but serving: `GET http://127.0.0.1:8000/ready` returned `ready: true`, `readiness: degraded`. |
| Frontend HTTP load | PASS: `GET http://127.0.0.1:3000/workspace` returned HTTP 200 and HTML. |
| Browser workspace proof | PASS: Browser plugin loaded `http://127.0.0.1:3000/workspace`; title was `Workspace \| Forge`; visible body included Projects, Sessions, composer controls, Models, Files, Programs, Tools, and no console warnings/errors. |
| Engine direct health | FAIL/BLOCKED: `GET http://127.0.0.1:4096/global/health` refused connection. |
| Engine proxy health | FAIL/BLOCKED: `GET /api/runtime/opencode/health` returned HTTP 503 through the backend. |
| Engine autostart policy | PASS: `should_autostart_opencode(is_production=False)` returns `True`; `is_production=True` returns `False`. |
| Engine autostart execution | BLOCKED: `ensure_opencode_running(...)` logged `OpenCode auto-start skipped: bun is not installed` and returned `False`. |
| Bun on PATH | Missing: `Get-Command bun` returned nothing. |

Interpretation: dev backend and frontend are usable now, but model/provider runtime is offline until Bun is installed or a bundled engine binary exists. This is exactly the desktop-distribution dependency that Phase 7/8 must eliminate for end users.

## Current Mode Model

There is no `is_desktop_mode()` today.

Current mode detection is duplicated in several places and treats only these tokens as production:

```text
JULIA_ENV / APP_ENV / ENV / PYTHON_ENV in {"prod", "production"}
```

Anything else, including unset env, behaves as non-production/dev.

Current desktop implication: `JULIA_ENV=desktop` would currently be treated as non-production everywhere, not as a separate mode. That means dev CORS, dev-bypass eligibility, non-production billing fallbacks, non-production readiness semantics, and default engine autostart would apply. It would not remove auth, billing, seller, admin, connector, account, or marketplace routes.

## Production-Mode Call-Site Audit

| File | Lines | Current behavior |
| --- | ---: | --- |
| `dev/backend/main.py` | 90, 108, 116, 126, 143, 343 | Defines local `_is_production_mode`; production requires explicit CORS allowlist, disables local-origin regex, omits `X-Julia-Dev-Bypass` from allowed CORS headers, and disables engine autostart by default. |
| `dev/backend/services/auth_service.py` | 116, 131, 135, 151, 212, 274, 356 | Defines exported `is_production_mode`; production disables dev bypass, requires `JULIA_AUTH_MODE=supabase`, Supabase URL and service key, disables mock/no-op email behavior, and enforces prod auth guardrails. |
| `dev/backend/services/stores/_base.py` | 681 | Defines persistence-layer production detection using the same env tokens. |
| `dev/backend/services/persistence_service.py` | 126 | Production requires a Supabase-backed persistence client; local JSON/memory fallback is rejected. |
| `dev/backend/observability.py` | 299, 317, 337, 343, 354, 360, 373, 378, 387 | Production marks Supabase persistence, auth, SMTP, OpenCode, and disk-space dependencies as critical/fail; non-production usually degrades instead of failing readiness. |
| `dev/backend/ws/agent_ws.py` | 84, 91 | Production rejects query access tokens and dev-bypass WebSocket auth. |
| `dev/backend/ws/connector_ws.py` | 74, 81 | Production rejects query access tokens and dev-bypass connector WebSocket auth. |
| `dev/backend/routers/deps.py` | 119 | Production ignores REST dev-bypass headers. |
| `dev/backend/routers/opencode_runtime.py` | 74 | Engine proxy route can call autostart only when `should_autostart_opencode(is_production=...)` permits it. |
| `dev/backend/adapters/stripe_adapter.py` | 25, 60 | Production rejects mock Stripe webhook signatures. |
| `dev/backend/services/billing_service.py` | 45, 55, 85, 101, 200 | Production requires Stripe credentials/webhook secret; non-production allows mock checkout/webhook behavior. |
| `dev/backend/services/marketplace_account_service.py` | 72 | Production disables local dev-bypass project quota lift. |
| `dev/backend/routers/auth.py` | 139-151 | Auth cookies become `secure=True` only under prod/production env tokens. |
| `dev/backend/routers/admin.py` | 123-176 | Admin infrastructure monitor reports env token and computes engine autostart with production tokens. |

## Dev-Bypass Audit

| Surface | Files | Current behavior |
| --- | --- | --- |
| Backend constants | `dev/backend/services/auth_service.py:68-70` | Header: `X-Julia-Dev-Bypass`; cookie: `julia_dev_bypass`; query param: `dev_bypass`. |
| Backend enablement | `dev/backend/services/auth_service.py:85-146` | Enabled outside production when `JULIA_DEV_MODE` is truthy or `JULIA_AUTH_MODE` is `mock`; resolves `developer` and `buyer` personas. |
| Production guardrail | `dev/backend/services/auth_service.py:151-224` | Production rejects dev mode and verifies bypass never resolves. |
| REST dependency | `dev/backend/routers/deps.py:118-147` | REST routes accept dev-bypass header before bearer auth outside production. |
| Agent WebSocket | `dev/backend/ws/agent_ws.py:84-146` | Outside production, accepts `dev_bypass` query/header and falls back to it if bearer auth fails. |
| Connector WebSocket | `dev/backend/ws/connector_ws.py:74-171` | Outside production, accepts `dev_bypass` query/header after bearer auth rejection. |
| Auth `/me` | `dev/backend/routers/auth.py:497` | Auth route can resolve request dev-bypass user for local `/api/auth/me`. |
| Frontend middleware | `dev/frontend/middleware.ts:55-92,208` | Localhost dev mode seeds `julia_dev_bypass=developer` on protected routes; existing dev-bypass cookie passes protected routes. |
| Frontend root page | `dev/frontend/src/app/page.tsx:31-50` | Root redirects to `/workspace` if an access token or valid dev-bypass cookie exists. |
| Frontend API client | `dev/frontend/src/lib/api.ts:968-1249,1382-1383` | Stores/clears dev-bypass persona in local storage and cookie; adds `X-Julia-Dev-Bypass` when no bearer token exists. |
| Frontend WebSocket | `dev/frontend/src/lib/api.ts:1683` | Adds `dev_bypass=1` to `/ws/agent` when dev bypass is active. |

Desktop implication: Phase 3/4 should not reuse dev-bypass as the desktop auth model. The plan calls for `JULIA_AUTH_MODE=none` and a local owner; that should be a separate branch so production guardrails and dev bypass remain intact.

## Router Mount Audit

Today `dev/backend/main.py:313-336` mounts every router in every mode.

| Current router | Prefix | Desktop disposition from plan |
| --- | --- | --- |
| `agent_router` | `/api/agent` | Keep. |
| `models_router` | `/api/models` | Keep. |
| `nonstop_router` | `/api/nonstop` | Keep. |
| `super_multi_agent_router` | `/api/super-multi-agent` | Keep. |
| `packages_router` | `/api/packages` | Gate or hide marketplace-backed behavior; local packages may need a separate desktop contract. |
| `plugins_legacy_router` | `/api/plugins` | Gate or hide marketplace-backed behavior; compatibility path only. |
| `compute_router` | `/api/compute` | Keep only if local execution policy is explicit. |
| `billing_router` | `/api/billing` | Do not mount in desktop. |
| `billing_webhook_router` | `/api/billing/webhook` | Do not mount in desktop. |
| `preferences_router` | `/api/preferences` | Keep. |
| `projects_router` | `/api/projects` | Keep. |
| `runtime_backbone_router` | `/api/runtime` | Keep. |
| `opencode_runtime_router` | `/api/runtime/opencode` | Keep. |
| `seller_router` | `/api/seller` | Do not mount in desktop. |
| `admin_router` | `/api/admin` | Do not mount in desktop unless Phase 1 explicitly defines local admin diagnostics. |
| `settings_router` | `/api/settings` | Keep. |
| `tools_router` | `/api/tools` | Keep. |
| `visions_router` | `/api/visions` | Keep. |
| `items_router` | `/api/items` | Keep. |
| `memory_router` | `/api/memory` | Keep. |
| `connectors_router` | connector manifest/invoke paths | Do not mount in desktop per plan. |
| `tests_router` | `/api/tests` | Do not mount in packaged desktop builds. |
| `auth_router` | `/api/auth` | Do not mount in desktop. |
| `account_router` | `/api/account` | Do not mount unless Phase 1 defines a local-owner account API subset. |
| agent WebSocket | `/ws/agent` | Keep, auth-free/local-owner in desktop. |
| connector WebSocket | connector WS path | Do not mount in desktop per plan. |

## Persistence Baseline

`PersistenceService` is a thin delegator over extracted stores. It currently supports:

- `JULIA_PERSISTENCE_MODE=memory`
- `JULIA_PERSISTENCE_MODE=supabase`
- `JULIA_PERSISTENCE_MODE=auto`

There is no `sqlite` mode today.

Non-production `auto` without Supabase uses local JSON-file-backed state under the user state root. `JULIA_PERSISTENCE_STATE_FILE` can override the file path. Production refuses to boot persistence without a Supabase client.

SQLite implementation note: a desktop SQLite backend must either implement the complete public method surface below or prove the cloud-only methods are unreachable because their routers/services are gated in desktop mode. For safety, Phase 1 should freeze both the "workspace-critical" subset and the "cloud-only gated" subset explicitly.

### Public Persistence Interface Inventory

Total public delegated methods found: **106**.

#### Project and Conversation Store

Source: `dev/backend/services/stores/project_store.py`

- `list_projects` (line 11)
- `create_project` (line 40)
- `get_project` (line 85)
- `find_project_owner` (line 114)
- `update_project` (line 144)
- `delete_project` (line 206)
- `list_conversations` (line 236)
- `create_conversation` (line 261)
- `ensure_conversation` (line 299)
- `get_conversation` (line 345)
- `append_conversation_messages` (line 373)
- `get_marketplace_project_settings` (line 410)
- `upsert_marketplace_project_settings` (line 456)
- `get_project_budget_policy` (line 489)
- `upsert_project_budget_policy` (line 530)

#### Settings Store

Source: `dev/backend/services/stores/settings_store.py`

- `get_user_settings` (line 11)
- `set_user_settings` (line 37)

#### Personalization Store

Source: `dev/backend/services/stores/personalization_store.py`

- `get_user_profile` (line 11)
- `set_user_profile` (line 41)
- `delete_user_profile` (line 75)
- `get_project_profile` (line 102)
- `set_project_profile` (line 142)
- `delete_project_profile` (line 194)
- `list_personalization_proposals` (line 241)
- `save_personalization_proposal` (line 273)
- `delete_personalization_proposal` (line 319)
- `list_personalization_corrections` (line 358)
- `save_personalization_correction` (line 392)
- `list_personalization_events` (line 438)
- `save_personalization_event` (line 477)

#### Identity Store

Sources: `dev/backend/services/stores/_identity_core.py`, `_identity_account.py`, `_identity_profile.py`

- `assert_signup_username_available` (core line 226)
- `ensure_account_identity` (core line 238)
- `get_account_identity` (core line 302)
- `update_account_identity` (core line 315)
- `set_forge_name` (core line 360)
- `get_account_plan` (account line 11)
- `upsert_account_plan` (account line 71)
- `get_plan_billing_state` (account line 134)
- `upsert_plan_billing_state` (account line 173)
- `get_quota_policy` (account line 200)
- `get_upload_policy` (account line 226)
- `get_quota_snapshot` (account line 252)
- `upsert_quota_snapshot` (account line 303)
- `list_usage_metering_events` (account line 329)
- `append_usage_metering_event` (account line 364)
- `get_abuse_enforcement_state` (account line 392)
- `upsert_abuse_enforcement_state` (account line 439)
- `list_abuse_enforcement_states` (account line 467)
- `get_marketplace_user_profile` (profile line 15)
- `upsert_marketplace_user_profile` (profile line 82)

#### Marketplace Listings Store

Source: `dev/backend/services/stores/marketplace_listings_store.py`

- `list_plugin_marketplace` (line 11)
- `get_plugin_marketplace_item` (line 27)
- `upsert_plugin_marketplace_item` (line 56)
- `upsert_package_submission` (line 89)
- `get_package_submission` (line 172)
- `list_package_submissions` (line 184)
- `list_marketplace_reviews` (line 221)
- `get_marketplace_review` (line 249)
- `upsert_marketplace_review` (line 261)

#### Marketplace Orders Store

Source: `dev/backend/services/stores/marketplace_orders_store.py`

- `list_marketplace_receipts` (line 11)
- `list_entitlements` (line 40)
- `has_active_entitlement` (line 60)
- `upsert_entitlement` (line 68)
- `list_entitlements_for_listing` (line 116)
- `list_marketplace_orders` (line 140)
- `get_marketplace_order` (line 177)
- `get_marketplace_receipt` (line 189)
- `get_tax_snapshot` (line 192)
- `upsert_marketplace_order` (line 213)
- `update_marketplace_order` (line 306)
- `append_payment_event` (line 316)
- `list_payment_events` (line 339)

#### Marketplace Seller Store

Source: `dev/backend/services/stores/marketplace_seller_store.py`

- `get_seller_profile` (line 11)
- `upsert_seller_profile` (line 33)
- `get_seller_stripe_account` (line 61)
- `find_seller_stripe_account_by_provider_account` (line 84)
- `upsert_seller_stripe_account` (line 101)
- `list_seller_profiles` (line 131)
- `upsert_payout_ledger_entry` (line 139)
- `get_payout_ledger_entry_by_order` (line 202)
- `list_payout_ledger_entries` (line 214)

#### Marketplace Operations Store

Source: `dev/backend/services/stores/marketplace_ops_store.py`

- `append_marketplace_audit_event` (line 11)
- `list_marketplace_audit_events` (line 24)
- `append_marketplace_notification_event` (line 55)
- `list_marketplace_notification_events` (line 71)
- `upsert_refund_case` (line 104)
- `list_refund_cases` (line 149)
- `upsert_dispute_case` (line 170)
- `list_dispute_cases` (line 215)
- `list_review_reports` (line 236)
- `upsert_review_report` (line 257)
- `upsert_finance_reconciliation_run` (line 298)
- `list_finance_reconciliation_runs` (line 316)

#### Memory Store

Source: `dev/backend/services/stores/memory_store.py`

- `list_scoped_memory_records` (line 11)
- `create_scoped_memory_record` (line 101)
- `delete_scoped_memory_record` (line 162)
- `list_provider_usage_estimates` (line 207)

#### Multi Agent Store

Source: `dev/backend/services/stores/multi_agent_store.py`

- `list_multi_agent_runs` (line 28)
- `get_multi_agent_run` (line 94)
- `upsert_multi_agent_run` (line 134)

#### Super Multi Agent Store

Source: `dev/backend/services/stores/super_multi_agent_store.py`

- `list_super_multi_agent_runs` (line 28)
- `get_super_multi_agent_run` (line 98)
- `upsert_super_multi_agent_run` (line 142)

#### Nonstop Store

Source: `dev/backend/services/stores/nonstop_store.py`

- `list_nonstop_runs` (line 30)
- `get_nonstop_run` (line 96)
- `upsert_nonstop_run` (line 136)

## Environment Variable Audit

These variables affect current dev/production behavior or are direct prerequisites for the desktop plan.

| Variable | Current role |
| --- | --- |
| `JULIA_ENV`, `APP_ENV`, `ENV`, `PYTHON_ENV` | Production detection tokens. Only `prod`/`production` are production. `desktop` is currently treated as non-production. |
| `JULIA_AUTH_MODE` | `mock` or `supabase`; production requires `supabase`. Desktop plan needs a new `none` mode. |
| `JULIA_DEV_MODE` | Enables backend dev-bypass outside production. Must remain disabled in production. |
| `NEXT_PUBLIC_JULIA_DEV_MODE` | Enables frontend dev-bypass behavior and local protected-route cookie seeding. |
| `JULIA_AUTH_SHARED_STATE_MODE` | Controls shared auth state backend: `memory`, `supabase`, or `auto`. |
| `JULIA_AUTH_REQUIRE_SIGNUP_EMAIL_OTP` | Overrides signup email OTP requirement. |
| `JULIA_AUTH_DEBUG_EMAIL_OTP` | Debug OTP behavior in non-production. |
| `JULIA_AUTH_TOKEN_HASH_SECRET` | Auth token hash secret. |
| `JULIA_TOKEN_TTL_SECONDS`, `JULIA_REFRESH_TOKEN_TTL_SECONDS`, `JULIA_RESET_TOKEN_TTL_SECONDS` | Auth cookie/token TTLs. |
| `JULIA_AUTH_OAUTH_REDIRECT_URL`, `JULIA_AUTH_RESET_PASSWORD_REDIRECT_URL`, `NEXT_PUBLIC_APP_URL` | Production auth redirect URLs. |
| `JULIA_TRUST_PROXY_HEADERS` | Auth route client-IP trust for forwarded headers. |
| `SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL` | Supabase URL; production auth/persistence requires server-side configuration. |
| `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_SERVICE_KEY` | Server-side Supabase key; production persistence/auth requires this. |
| `SUPABASE_ANON_KEY`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Public Supabase key; not enough for production persistence. |
| `JULIA_PERSISTENCE_MODE` | `memory`, `supabase`, or `auto`; no `sqlite` today. |
| `JULIA_PERSISTENCE_STATE_FILE` | Overrides local JSON persistence file path. |
| `CORS_ALLOW_ORIGINS` | Required explicit allowlist in production; wildcard/unset allowed only in non-production local mode. |
| `JULIA_AUTOSTART_OPENCODE` | Overrides backend engine autostart; default true outside production, false in production. |
| `JULIA_OPENCODE_HOST`, `JULIA_OPENCODE_PORT` | Engine host/port for health, proxy, and dev script. |
| `JULIA_OPENCODE_URL`, `OPENCODE_URL`, `NEXT_PUBLIC_OPENCODE_URL` | Engine provider/proxy URL selection; frontend should use backend proxy. |
| `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_API_URL` | Frontend REST API base URL. |
| `NEXT_PUBLIC_WS_URL` | Frontend WebSocket base URL. |
| `JULIA_INTERNAL_API_BASE_URL` | Next middleware server-side API base URL in container/proxy setups. |
| `API_BEARER_TOKEN` | Server-side frontend API bearer fallback. |
| `JULIA_TRUSTED_DEV_EXECUTION` | Enables trusted local execution profile; local/dev only today. Desktop plan proposes always-on desktop execution but must keep governance. |
| `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX` | Legacy unsafe local execution flag. |
| `JULIA_DISABLE_TRUSTED_DEV_EXECUTION` | Pauses trusted local execution even if enabled. |
| `JULIA_DEV_MAX_ACTIVE_PROJECTS` | Non-production project quota lift for dev-bypass users. |
| `JULIA_MEMORY_STATE_ROOT` | Optional memory state root override. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | Required for production billing/Stripe. |
| `STRIPE_PRICE_ID_*`, `STRIPE_CHECKOUT_SUCCESS_URL`, `STRIPE_CHECKOUT_CANCEL_URL`, `WEB_BASE_URL` | Billing checkout behavior. |
| `JULIA_SMTP_HOST`, `JULIA_SMTP_PORT`, `JULIA_SMTP_USERNAME`, `JULIA_SMTP_PASSWORD`, `JULIA_SMTP_FROM_EMAIL`, `JULIA_SMTP_FROM_NAME`, `JULIA_SMTP_USE_SSL`, `JULIA_SMTP_USE_TLS` | Email/OTP delivery; non-production can no-op, production cannot silently skip email. |
| `JULIA_SENTRY_DSN`, `JULIA_SENTRY_TRACES_SAMPLE_RATE`, `JULIA_SENTRY_PROFILES_SAMPLE_RATE` | Production observability/error tracking. |
| `JULIA_SLO_AVAILABILITY_TARGET`, `JULIA_SLO_P95_LATENCY_MS`, `JULIA_SLO_ERROR_RATE_TARGET`, `JULIA_DISK_FREE_MIN_BYTES` | Readiness/observability thresholds. |
| `JULIA_APP_VERSION`, `JULIA_PLUGIN_ALLOWLIST`, `JULIA_PLUGIN_TRUSTED_AUTHORS`, `JULIA_PLUGIN_ENFORCE_SIGNATURES` | Package compatibility/trust controls. |
| `JULIA_PACKAGE_ALLOWLIST`, `JULIA_PACKAGE_INSTALL_STRICT` | Tool package install controls. |
| `JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION` | Trusted plugin execution control. |
| `JULIA_STORE_REGISTRY_URL` | Remote store registry URL. |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `JULIA_NVIDIA_API_KEY`, `JULIA_NETMIND_API_KEY`, `JULIA_PROXY_API_KEY`, `PROXY_API_KEY` | Provider credentials/transport behavior; local desktop should keep these local. |

## File Change Manifest For Phases 1-12

This manifest names the expected files to change after Phase 0. Phase 1 may refine schemas and route tables, but later implementation should not need to discover whole new ownership areas.

### Phase 1 - Desktop Mode And SQLite Persistence Contract

- `extra/docs/forge-desktop-mode-contract.md` (new)
- `extra/docs/forge-desktop-sqlite-schema.sql` (new, if schema is kept separate from the contract)
- `extra/plans/forge-desktop-distribution-plan.md` (handoff/status only)
- `GLANCE.md`

### Phase 2 - SQLite Persistence Implementation

- `dev/backend/services/persistence_service.py`
- `dev/backend/services/stores/_base.py`
- `dev/backend/services/stores/sqlite_store.py` (new)
- `dev/backend/services/stores/sqlite_schema.py` or `dev/backend/services/stores/migrations/*.sql` (new)
- `dev/tests/test_persistence_sqlite.py` (new)
- `dev/tests/test_persistence_guardrails.py`
- `README.md`
- `GLANCE.md`

### Phase 3 - Desktop Backend Mode Implementation

- `dev/backend/services/auth_service.py`
- `dev/backend/routers/deps.py`
- `dev/backend/ws/agent_ws.py`
- `dev/backend/ws/connector_ws.py`
- `dev/backend/main.py`
- `dev/backend/observability.py`
- `dev/backend/routers/opencode_runtime.py`
- `dev/backend/services/opencode_engine_service.py`
- `system/kernel/sandbox.py`
- `dev/backend/services/marketplace_account_service.py`
- `dev/tests/test_desktop_mode_backend.py` (new)
- `dev/tests/test_api_smoke.py`
- `dev/tests/test_api_contracts.py`
- `dev/tests/test_auth_guardrails.py`
- `GLANCE.md`

### Phase 4 - Desktop Frontend Adaptations

- `dev/frontend/middleware.ts`
- `dev/frontend/src/app/page.tsx`
- `dev/frontend/src/lib/api.ts`
- `dev/frontend/src/app/(auth)/login/page.tsx`
- `dev/frontend/src/app/(auth)/signup/page.tsx`
- `dev/frontend/src/app/(auth)/forgot-password/page.tsx`
- `dev/frontend/src/app/(auth)/reset-password/page.tsx`
- `dev/frontend/src/app/(auth)/auth/callback/page.tsx`
- `dev/frontend/src/app/(auth)/auth/verify-email-code/page.tsx`
- `dev/frontend/src/app/account/page.tsx`
- `dev/frontend/src/app/seller/layout.tsx`
- `dev/frontend/src/app/seller/page.tsx`
- `dev/frontend/src/app/(admin)/admin/layout.tsx`
- `dev/frontend/src/app/(admin)/admin/page.tsx`
- `dev/frontend/src/app/plugins/page.tsx`
- `dev/frontend/src/app/packages/page.tsx`
- `dev/frontend/src/components/layout/AppHeader.tsx`
- `dev/frontend/src/components/workspace/WorkspaceShell.tsx`
- `dev/frontend/src/components/workspace/SettingsTab.tsx`
- `dev/frontend/src/components/workspace/QueryOptionsPanel.tsx`
- `dev/frontend/src/hooks/useOpenCode.ts`
- `dev/frontend/src/middleware.test.ts`
- `dev/frontend/src/lib/api.test.ts`
- `dev/frontend/src/app/auth-guardrails.test.tsx`
- `GLANCE.md`

### Phase 5 - Desktop Mode Browser Gate

- `extra/reports/forge-desktop-phase-05-browser-gate.md` (new)
- `dev/frontend/e2e/desktop-mode.spec.ts` (new or extension of `workspace.spec.ts`)
- `dev/frontend/playwright.config.ts`
- `dev/scripts/forge_desktop_browser_gate.py` (new, if a Python gate wrapper is desired)
- `extra/reports/artifacts/desktop-phase-05/*` (new screenshots/logs, if retained)
- `GLANCE.md`

### Phase 6 - Electron Shell And Process Management

- `apps/desktop/package.json` (new)
- `apps/desktop/main.js` (new)
- `apps/desktop/preload.js` (new)
- `apps/desktop/splash.html` (new)
- `apps/desktop/assets/icon-placeholder.svg` or `.ico` (new)
- `apps/desktop/README.md` (new)
- root `package.json` only if workspace orchestration is added
- `README.md`
- `GLANCE.md`

### Phase 7 - Backend And Engine Bundling

- `apps/desktop/forge-backend.spec` (new)
- `apps/desktop/scripts/build-backend.py` (new)
- `apps/desktop/scripts/bundle-engine.py` (new)
- `apps/desktop/main.js`
- `apps/desktop/package.json`
- `dev/backend/main.py` or a new `dev/backend/desktop_entrypoint.py` if PyInstaller needs a wrapper
- `README.md`
- `GLANCE.md`

### Phase 8 - Frontend Build And Electron Packaging

- `dev/frontend/next.config.ts`
- `dev/frontend/package.json`
- `apps/desktop/main.js`
- `apps/desktop/package.json`
- `apps/desktop/electron-builder.yml` (new)
- `apps/desktop/assets/icon.ico` (new)
- `apps/desktop/assets/icon.icns` (new)
- `apps/desktop/scripts/build-frontend.js` or `.py` (new, if needed)
- `README.md`
- `GLANCE.md`

### Phase 9 - Auto-Updater Implementation

- `apps/desktop/main.js`
- `apps/desktop/preload.js`
- `apps/desktop/package.json`
- `apps/desktop/electron-builder.yml`
- `dev/frontend/src/components/desktop/UpdateBanner.tsx` (new, if update UI lives in Next)
- `dev/frontend/src/lib/desktopBridge.ts` (new, if IPC helpers live in frontend)
- `dev/frontend/src/components/workspace/WorkspaceShell.tsx`
- `GLANCE.md`

### Phase 10 - CI/CD Release Pipeline

- `.github/workflows/desktop-release.yml` (new)
- `apps/desktop/scripts/build-backend.py`
- `apps/desktop/scripts/bundle-engine.py`
- `apps/desktop/electron-builder.yml`
- `dev/frontend/next.config.ts`
- `package.json` or `apps/desktop/package.json` version fields
- `extra/docs/forge-desktop-release-process.md` (new)
- `GLANCE.md`

### Phase 11 - Landing Page

- `dev/frontend/src/app/page.tsx` if the current root becomes the download landing page, or `apps/landing/*` if Phase 11 creates a separate static site
- `dev/frontend/src/app/globals.css`
- `dev/frontend/src/app/appMetadata.ts`
- `dev/frontend/src/app/layout.tsx`
- `public`/asset paths under `dev/frontend` if screenshots/icons are stored there
- `extra/docs/forge-desktop-landing-page-visual-direction.md` (new, if visual direction is frozen separately)
- `GLANCE.md`

### Phase 12 - Desktop Release Gate

- `extra/reports/forge-desktop-phase-12-release-gate.md` (new)
- `extra/reports/artifacts/desktop-phase-12/*` (new, if screenshots/logs are retained)
- `extra/docs/forge-desktop-known-issues.md` (new, if issues are split out)
- `README.md`
- `GLANCE.md`

## Risks And Caveats

1. `JULIA_ENV=desktop` has no special meaning today. It is currently just non-production.
2. All backend routers mount today; desktop route gating is a real Phase 3 implementation task.
3. Dev bypass is currently a dev/mock convenience, not a local-owner auth model.
4. Persistence is not SQLite today. Local fallback is JSON-file state, while production requires Supabase.
5. The embedded engine cannot currently auto-start on this machine because Bun is missing from PATH.
6. The older `extra/plans/forge-electron-desktop-distribution-plan.md` conflicts with the new local-first desktop doctrine because it describes a Supabase-auth desktop app. The active plan for this run is `extra/plans/forge-desktop-distribution-plan.md`, which says desktop should be local-only with no auth/cloud.
7. The current working tree was dirty before this run; this Phase 0 pass did not normalize unrelated workspace UI files.

## Verification Commands And Evidence

- `git rev-parse --short HEAD` -> `9576af7`
- `git log -1 --oneline` -> `9576af7 chore: sync pending forge local state`
- `git status --short --branch` showed dirty local WIP before report creation.
- `GET http://127.0.0.1:8000/health` -> status `ok`
- `GET http://127.0.0.1:8000/ready` -> `ready: true`, `readiness: degraded`, `opencode.status: degraded`
- `GET http://127.0.0.1:3000/workspace` -> HTTP 200
- Browser plugin proof -> title `Workspace | Forge`, visible workspace shell, zero console warnings/errors
- `GET http://127.0.0.1:4096/global/health` -> connection refused
- `GET http://127.0.0.1:8000/api/runtime/opencode/health` with dev bypass -> HTTP 503
- `python -c "from dev.backend.services.opencode_engine_service import should_autostart_opencode; ..."` -> non-production `True`, production `False`
- `python -c "import logging; from dev.backend.services.opencode_engine_service import ensure_opencode_running; ..."` -> `OpenCode auto-start skipped: bun is not installed`, returned `False`

## Done Criteria Check

- Every observed dev-vs-production behavioral difference is documented above.
- Every current production-mode and dev-bypass call site is documented above.
- Every public `PersistenceService` delegated method that SQLite must implement or intentionally gate is listed above.
- File change manifest covers Phases 1-12.
- Phase 31 dependency is verified from the plan and report.
- No code behavior was changed in this phase.
