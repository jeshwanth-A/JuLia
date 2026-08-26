# Forge Desktop Mode Contract

Status: Phase 1 complete - architecture contract only
Date: 2026-05-17
Plan: `extra/plans/forge-desktop-distribution-plan.md`
Depends on: Phase 0 baseline report at `extra/reports/forge-desktop-phase-00-baseline.md`
Schema DDL: `extra/docs/forge-desktop-sqlite-schema.sql`

## Phase Boundary

This document freezes desktop-mode and SQLite architecture so later phases can implement without making new product or security decisions.

Phase 1 does not implement `JULIA_ENV=desktop`, SQLite, Electron, frontend behavior, or router changes. The current live repo still behaves like Phase 0: `JULIA_ENV=desktop` is not special yet, all routers mount today, and persistence is not SQLite.

## Desktop Doctrine

Desktop mode is local-first Forge:

- one machine owner,
- no Forge account login,
- no Supabase, Stripe, SMTP, seller, admin, external connector, or public marketplace dependency,
- local SQLite data under the user's home directory,
- local OpenCode engine autostart,
- local execution enabled through Forge policy and sandbox guards.

Desktop mode is not production mode and must not borrow dev-bypass as auth. It is its own mode.

## Environment Semantics

### Mode normalization

`JULIA_ENV` is authoritative when present.

| Env state | Normalized mode | Contract |
| --- | --- | --- |
| `JULIA_ENV=desktop` | `desktop` | Local-first Electron/browser preview mode. |
| `JULIA_ENV=production` or `prod` | `production` | Existing web production guardrails. |
| `JULIA_ENV=dev`, unset, or anything else | `dev` | Existing local browser development mode. |
| `JULIA_ENV` unset and `APP_ENV`/`ENV`/`PYTHON_ENV` is `production` or `prod` | `production` | Backward-compatible production detection. |

If `JULIA_ENV=desktop`, `is_desktop_mode()` is true and `is_production_mode()` is false even if another env variable says `production`.

Required helper contract:

```python
def is_desktop_mode() -> bool:
    return os.getenv("JULIA_ENV", "").strip().lower() == "desktop"

def is_production_mode() -> bool:
    if is_desktop_mode():
        return False
    return normalized_env_token in {"prod", "production"}
```

`is_desktop_mode()` should live beside the existing exported `is_production_mode()` in `dev/backend/services/auth_service.py` and be imported by backend modules that need desktop behavior. Do not create more private duplicate mode helpers after Phase 3; `main.py` should use the shared helper.

### Desktop defaults

| Variable | Desktop default | Notes |
| --- | --- | --- |
| `JULIA_ENV` | `desktop` | Set by Electron main process and by browser-preview tests. |
| `JULIA_AUTH_MODE` | `none` | Valid only when `is_desktop_mode()` is true. |
| `JULIA_PERSISTENCE_MODE` | `sqlite` | Desktop must fail startup if SQLite cannot initialize. |
| `JULIA_SQLITE_DB_PATH` | `~/.forge/data/forge.db` | Optional test/developer override; packaged app uses the default unless explicitly configured by Electron. |
| `JULIA_AUTOSTART_OPENCODE` | `true` | Desktop autostart is always on in packaged app. |
| `JULIA_TRUSTED_DEV_EXECUTION` | `1` | Electron may set it for compatibility, but desktop execution must also work from `JULIA_ENV=desktop`. |
| `JULIA_DEV_MODE` | ignored | Desktop must not enable dev-bypass. |
| `NEXT_PUBLIC_JULIA_DESKTOP_MODE` | `true` | Phase 4 frontend switch. |

`JULIA_AUTH_MODE=none` outside desktop is invalid and should fail guardrail validation. Production still requires `JULIA_AUTH_MODE=supabase`.

## Local Owner Auth Contract

Desktop has exactly one implicit local owner. The owner is created or ensured at backend startup before any workspace router needs `current_user`.

```json
{
  "id": "local-owner",
  "email": "owner@forge.local",
  "name": "Forge User",
  "roles": ["admin", "buyer"],
  "is_admin": true,
  "is_seller": false,
  "is_local_owner": true,
  "auth_mode": "none"
}
```

Resolution rules:

- REST `get_current_user(...)` returns the local owner immediately in desktop mode.
- `/ws/agent` returns the local owner immediately in desktop mode.
- Connector WebSocket is not mounted in desktop mode.
- Auth routes are not mounted in desktop mode, so no session tokens, refresh tokens, login cookies, reset tokens, or OTP records exist.
- `resolve_dev_bypass_user(...)` returns `None` in desktop mode even if dev env flags, cookies, headers, or query params are present.
- Frontend desktop mode must not set or send `julia_dev_bypass`, `X-Julia-Dev-Bypass`, or `dev_bypass`.

The local owner should also be represented in SQLite `users`, `account_identities`, `account_plans`, and `quota_snapshots` with local/default payloads so existing workspace services can read durable user/account defaults without cloud services.

## Router Gating Contract

Desktop route gating is applied in `dev/backend/main.py` at mount time. Not-mounted desktop routes must be absent from OpenAPI and return 404, not 401/403. This makes cloud surfaces unavailable rather than merely unauthenticated.

| Router or socket | Prefix/path | Desktop disposition |
| --- | --- | --- |
| `agent_router` | `/api/agent` | Mount. Core chat, IRB/response controls, memory/tool bridge. |
| `models_router` | `/api/models` | Mount. Local model/mesh API. |
| `nonstop_router` | `/api/nonstop` | Mount. Local Nonstop runs persist to SQLite. |
| `super_multi_agent_router` | `/api/super-multi-agent` | Mount. Local Super Multi Agent run state persists to SQLite. |
| `compute_router` | `/api/compute` | Mount. Local jobs only; no cloud queue. |
| `preferences_router` | `/api/preferences` | Mount. Local personalization persists to SQLite. |
| `projects_router` | `/api/projects` | Mount. Projects/sessions/messages persist to SQLite. |
| `runtime_backbone_router` | `/api/runtime` | Mount. Files, views, work items, action logs, visions, items persist through SQLite-backed runtime storage. |
| `opencode_runtime_router` | `/api/runtime/opencode` | Mount. Backend-owned local engine proxy and provider auth/state. |
| `settings_router` | `/api/settings` | Mount. Local settings persist to SQLite. |
| `tools_router` | `/api/tools` | Mount. Built-ins and dynamic tool CRUD/test/use remain available. |
| `visions_router` | `/api/visions` | Mount. Local vision records only. |
| `items_router` | `/api/items` | Mount. Local session item records only. |
| `memory_router` | `/api/memory` | Mount. Saved context, durable memories, summaries, traces, candidates, and compaction state persist locally. |
| Agent WebSocket | `/ws/agent` | Mount. Auth-free local-owner connection. |
| `auth_router` | `/api/auth` | Do not mount. No login/signup/logout/OTP/reset endpoints. |
| `account_router` | `/api/account` | Do not mount. Frontend desktop mode must not call account bootstrap APIs. |
| `billing_router` | `/api/billing` | Do not mount. |
| `billing_webhook_router` | `/api/billing/webhooks/stripe` | Do not mount. |
| `seller_router` | `/api/seller` | Do not mount. |
| `admin_router` | `/api/admin` | Do not mount. Local diagnostics belong under health/readiness or a future desktop diagnostics route, not admin. |
| `connectors_router` | connector API prefix | Do not mount. |
| Connector WebSocket | `CONNECTOR_WS_PATH` | Do not mount. |
| `packages_router` | `/api/packages` | Do not mount in Phase 3 desktop. Public marketplace and seller/admin package flows are cloud-only. |
| `plugins_legacy_router` | `/api/plugins` | Do not mount in Phase 3 desktop. Legacy marketplace compatibility path only. |
| `tests_router` | `/api/tests` | Do not mount in desktop. Test routes remain dev-only. |

Implementation pattern for Phase 3:

```python
app.include_router(agent_router)
...
if not is_desktop_mode():
    app.include_router(auth_router)
    app.include_router(account_router)
    app.include_router(billing_router)
    app.include_router(billing_webhook_router)
    app.include_router(seller_router)
    app.include_router(admin_router)
    app.include_router(connectors_router)
    app.include_router(packages_router)
    app.include_router(plugins_legacy_router, deprecated=True)
    app.include_router(tests_router)
    app.add_api_websocket_route(CONNECTOR_WS_PATH, connector_ws_endpoint)
app.add_api_websocket_route("/ws/agent", agent_ws_endpoint)
```

If a kept route calls cloud-only persistence/service methods, that route must be fixed before Phase 5. The implementation should not silently remount cloud routers to satisfy frontend boot.

## CORS Contract

Desktop CORS must support the local Electron/browser-preview topology without accepting public web origins.

Rules:

- Allow loopback HTTP origins: `http://localhost:*`, `http://127.0.0.1:*`, and `http://[::1]:*`.
- Allow the fixed frontend origins already used by dev: `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:3001`, `http://127.0.0.1:3001`.
- Do not require `CORS_ALLOW_ORIGINS` in desktop mode.
- Do not include `X-Julia-Dev-Bypass` in desktop CORS headers.
- Keep `Authorization`, `Content-Type`, `X-Julia-Connector-Protocol`, and `X-Julia-WS-Protocol` while connector routes are gated; this avoids changing shared middleware contracts.
- Do not allow arbitrary LAN, wildcard `*`, or remote origins in packaged desktop mode.

## SQLite Storage Contract

### Database location

Default:

```text
~/.forge/data/forge.db
```

Optional override:

```text
JULIA_SQLITE_DB_PATH=C:\path\to\forge-test.db
```

The adapter must create the parent directory with owner-readable/writeable defaults and must not place the database under the repo working tree for packaged desktop.

### Connection rules

- Use the Python stdlib `sqlite3` module unless Phase 2 proves a stronger local dependency is already present.
- Open one process-local write connection guarded by an `RLock`.
- Enable `PRAGMA foreign_keys=ON`.
- Enable `PRAGMA journal_mode=WAL`.
- Enable `PRAGMA busy_timeout=5000`.
- Use `row_factory=sqlite3.Row`.
- Serialize all JSON payload columns through one helper that writes canonical UTF-8 JSON and reads dict/list defaults when null or malformed.
- Wrap multi-row operations in transactions.
- Return Python dict/list shapes compatible with current stores.

### Migration strategy

Phase 2 should package migrations under:

```text
dev/backend/services/stores/sqlite_migrations/
  001_initial_desktop_schema.sql
```

Migration contract:

- `schema_migrations(version, name, checksum, applied_at)` is the source of truth.
- Apply migrations sequentially in a transaction.
- Refuse to run if an applied migration checksum differs from the bundled file.
- `PRAGMA user_version` mirrors the latest applied version for diagnostics only.
- Migrations are forward-only; rollback is backup/restore of `forge.db`.
- Startup is fail-fast in desktop if migrations fail.
- Dev/test may use a temp DB via `JULIA_SQLITE_DB_PATH`.

### Schema source of truth

`extra/docs/forge-desktop-sqlite-schema.sql` freezes the Phase 1 DDL. It specifies every table, column, and index currently required by the desktop storage contract:

- `schema_migrations`
- `users`, `account_identities`, `account_plans`, `plan_billing_states`, `quota_snapshots`, `usage_metering_events`, `abuse_enforcement_states`
- `projects`, `sessions`, `messages`
- `files`, `tools`, `execution_records`, `action_logs`, `work_items`, `saved_views`, `runtime_state`, `visions`, `items`, `job_checkpoints`
- `memories`, `memory_tombstones`, `memory_candidates`, `memory_assembly_traces`, `memory_compaction_jobs`
- `settings`, `user_profiles`, `project_profiles`, `personalization_proposals`, `personalization_corrections`, `personalization_events`
- `provider_usage_estimates`
- `multi_agent_runs`, `super_multi_agent_runs`, `nonstop_runs`
- `project_marketplace_settings`, `project_budget_policies`
- `desktop_disabled_feature_events`

### File storage decision

Forge-created text/code files and ordinary workspace artifacts should be stored directly in SQLite:

- metadata in `files`,
- text in `content_text`,
- bytes in `content_blob`,
- `sha256`, `size_bytes`, `media_type`, and provenance always populated.

Large or binary assets may be stored as managed local files when they exceed the Phase 2 size threshold, with:

- metadata still in SQLite,
- `content_path` pointing under `~/.forge/data/blobs/{project_id}/{file_id}`,
- `storage_mode="managed-file"`,
- `sha256` required,
- no absolute user-selected path trusted as a managed path.

The adapter must never keep raw user-supplied absolute paths as the only source of file truth. Imports are copied into managed storage or into SQLite.

## Persistence Adapter Checklist

The SQLite adapter must either implement the method exactly enough to preserve current shapes or explicitly gate it behind desktop-disabled router/service behavior.

### Must implement for desktop workspace

Project and conversation methods:

- `list_projects`
- `create_project`
- `get_project`
- `find_project_owner`
- `update_project`
- `delete_project`
- `list_conversations`
- `create_conversation`
- `ensure_conversation`
- `get_conversation`
- `append_conversation_messages`
- `get_marketplace_project_settings` with local defaults
- `upsert_marketplace_project_settings` with local project package settings only
- `get_project_budget_policy` with local unlimited/default policy
- `upsert_project_budget_policy`

Settings:

- `get_user_settings`
- `set_user_settings`

Personalization:

- `get_user_profile`
- `set_user_profile`
- `delete_user_profile`
- `get_project_profile`
- `set_project_profile`
- `delete_project_profile`
- `list_personalization_proposals`
- `save_personalization_proposal`
- `delete_personalization_proposal`
- `list_personalization_corrections`
- `save_personalization_correction`
- `list_personalization_events`
- `save_personalization_event`

Identity/account defaults needed by local owner and workspace limits:

- `assert_signup_username_available` as a local uniqueness check
- `ensure_account_identity`
- `get_account_identity`
- `update_account_identity`
- `set_forge_name`
- `get_account_plan` returning a local `desktop` plan by default
- `upsert_account_plan`
- `get_plan_billing_state` returning a local non-billing default
- `upsert_plan_billing_state`
- `get_quota_policy` returning local desktop defaults
- `get_upload_policy` returning local desktop defaults
- `get_quota_snapshot`
- `upsert_quota_snapshot`
- `list_usage_metering_events`
- `append_usage_metering_event`
- `get_abuse_enforcement_state`
- `upsert_abuse_enforcement_state`
- `list_abuse_enforcement_states`

Memory store:

- `list_scoped_memory_records`
- `create_scoped_memory_record`
- `delete_scoped_memory_record`
- `list_provider_usage_estimates`

Run stores:

- `list_multi_agent_runs`
- `get_multi_agent_run`
- `upsert_multi_agent_run`
- `list_super_multi_agent_runs`
- `get_super_multi_agent_run`
- `upsert_super_multi_agent_run`
- `list_nonstop_runs`
- `get_nonstop_run`
- `upsert_nonstop_run`

Runtime storage not currently delegated by `PersistenceService` but required for desktop SQLite truth:

- project/session runtime files,
- dynamic tool records,
- saved views,
- view/workspace state,
- work items,
- action logs,
- execution records,
- items,
- visions,
- job checkpoints,
- memory saved context notes,
- durable memories,
- summaries,
- assembly traces,
- tombstones,
- candidates,
- compaction jobs.

### Must gate in desktop

These methods are marketplace, seller, billing, moderation, or external-commerce surfaces. Because their routers do not mount in desktop, the SQLite adapter may raise a typed `DesktopFeatureDisabled` if they are called. Accidental calls from mounted routes should be treated as bugs.

- `get_marketplace_user_profile`
- `upsert_marketplace_user_profile`
- `list_plugin_marketplace`
- `get_plugin_marketplace_item`
- `upsert_plugin_marketplace_item`
- `upsert_package_submission`
- `get_package_submission`
- `list_package_submissions`
- `list_marketplace_reviews`
- `get_marketplace_review`
- `upsert_marketplace_review`
- `list_marketplace_receipts`
- `list_entitlements`
- `has_active_entitlement`
- `upsert_entitlement`
- `list_entitlements_for_listing`
- `list_marketplace_orders`
- `get_marketplace_order`
- `get_marketplace_receipt`
- `get_tax_snapshot`
- `upsert_marketplace_order`
- `update_marketplace_order`
- `append_payment_event`
- `list_payment_events`
- `get_seller_profile`
- `upsert_seller_profile`
- `get_seller_stripe_account`
- `find_seller_stripe_account_by_provider_account`
- `upsert_seller_stripe_account`
- `list_seller_profiles`
- `upsert_payout_ledger_entry`
- `get_payout_ledger_entry_by_order`
- `list_payout_ledger_entries`
- `append_marketplace_audit_event`
- `list_marketplace_audit_events`
- `append_marketplace_notification_event`
- `list_marketplace_notification_events`
- `upsert_refund_case`
- `list_refund_cases`
- `upsert_dispute_case`
- `list_dispute_cases`
- `list_review_reports`
- `upsert_review_report`
- `upsert_finance_reconciliation_run`
- `list_finance_reconciliation_runs`

`DesktopFeatureDisabled` should map to HTTP 404 if it ever crosses an API boundary, matching "not mounted" behavior.

## Engine Autostart Contract

Desktop mode always attempts to keep the local OpenCode engine running.

Rules:

- `should_autostart_opencode(...)` returns true when `is_desktop_mode()` is true.
- In dev mode, the current default remains true unless `JULIA_AUTOSTART_OPENCODE=0`.
- In production mode, the current default remains false unless explicitly overridden.
- Electron sets `JULIA_OPENCODE_HOST=127.0.0.1`, `JULIA_OPENCODE_PORT=4096`, and `JULIA_AUTOSTART_OPENCODE=true`.
- Packaged desktop bundles Bun and the engine source before Phase 8; until then browser preview may still be blocked by missing Bun.
- Engine process environment keeps `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, and `XDG_CACHE_HOME` under Forge's local data roots.

If engine startup fails, `/api/runtime/opencode/health` returns the existing degraded/503 shape. Workspace should still load and show provider/runtime offline; startup should not mount cloud routes as a fallback.

## Execution Profile Contract

Desktop mode enables local execution for the local owner without requiring the user to know dev-only env flags.

Rules:

- `local_execution_profile_status(...)` reports `enabled=True` in desktop mode even if `JULIA_TRUSTED_DEV_EXECUTION` is unset.
- The payload should expose a desktop-specific source such as `JULIA_ENV=desktop` while preserving existing compatibility fields used by the frontend.
- `JULIA_DISABLE_TRUSTED_DEV_EXECUTION=1` remains a local kill switch in desktop browser-preview and packaged app.
- Sandbox filesystem guards remain active.
- Process execution policy remains governed by the tool confirmation/sandbox layer.
- Network access remains per-tool/policy-controlled.
- The execution profile must not imply OS isolation.

The desktop label is local-owner execution, not production execution.

## Security Invariants

- Desktop must not require, read, or validate Supabase, Stripe, or SMTP credentials at startup.
- Desktop must not send Forge user data to a Forge-hosted backend.
- Desktop must not expose auth, billing, seller, admin, connector, package marketplace, or test routers.
- Desktop must not accept dev-bypass headers, cookies, or query params.
- Desktop frontend must not persist dev-bypass cookies or local storage state.
- Desktop SQLite must not store secrets from environment variables.
- Provider credentials remain local to the embedded engine profile. If a later phase mirrors provider secrets into Forge storage, that phase must add a separate OS keychain/encryption contract first.
- Managed file paths must stay under `~/.forge/data`.

## Verification Contract For Later Phases

Phase 2 SQLite implementation is done only when:

- `JULIA_PERSISTENCE_MODE=sqlite` boots with a fresh DB.
- The SQL schema applies cleanly to an empty DB.
- The local owner is ensured.
- Projects, sessions, messages, settings, personalization, memories, files, tools, execution records, work items, and run state survive backend restart.
- Cloud-only methods are either unreachable through desktop routes or raise `DesktopFeatureDisabled`.
- Existing dev/prod tests still pass for non-desktop behavior.

Phase 3 backend desktop mode is done only when:

- `JULIA_ENV=desktop` boots without Supabase/Stripe/SMTP.
- Auth, account, billing, seller, admin, connectors, package marketplace, legacy plugins, tests, and connector WS routes are absent.
- Workspace routers work with the local owner and no Authorization header.
- `/ws/agent` accepts the desktop local owner path without dev-bypass.
- CORS allows loopback and does not advertise `X-Julia-Dev-Bypass`.
- Engine autostart is attempted.
- Execution profile is enabled and can be killed by `JULIA_DISABLE_TRUSTED_DEV_EXECUTION=1`.

Phase 4 frontend desktop mode is done only when:

- `NEXT_PUBLIC_JULIA_DESKTOP_MODE=true` loads `/workspace` directly.
- Login/signup/account/billing/seller/admin/marketplace UI is hidden or unreachable.
- API and WebSocket clients do not send bearer, dev-bypass header, dev-bypass cookie, or `dev_bypass` query state.

## Phase 2 Handoff

Implement SQLite and storage wiring against this contract. Do not implement router gating, desktop auth, frontend desktop mode, Electron, packaging, or landing-page behavior in Phase 2.
