# Forge Consolidation Plan — God-File Decomposition

> **Scope:** Split monolithic files. Extract providers. Clean naming. Nothing else.

---

## Phase -1 — Clean Baseline

- **What:** Commit/discard all dirty state. Tag `pre-consolidation-baseline`. Tests pass.
- **Model:** You (manual)
- **Time:** 0.5 day

---

## Phase 0 — Split `persistence_service.py` (167KB → 11 stores + facade)

- **What:** Extract every domain into its own store file under `dev/backend/services/stores/`. Facade stays as ~150-line delegator. Same API, zero downstream breakage.
- **Produces:**
  - `stores/_base.py` — shared lock, state dicts, utilities, supabase helpers
  - `stores/project_store.py` — projects + conversations
  - `stores/settings_store.py` — user settings
  - `stores/personalization_store.py` — profiles, proposals, corrections, events
  - `stores/identity_store.py` — forge name, account plan, quota, abuse
  - `stores/marketplace_listings_store.py` — package listings, catalog
  - `stores/marketplace_orders_store.py` — orders, receipts, entitlements
  - `stores/marketplace_seller_store.py` — seller profiles, stripe, payouts
  - `stores/marketplace_ops_store.py` — refunds, disputes, moderation, audit
  - `stores/memory_store.py` — scoped memory, provider usage
  - `persistence_service.py` — thin facade (~150 lines)
- **Done when:** All 62 tests pass, facade under 200 lines, each store under 500 lines
- **Abort if:** Circular imports between stores or >3 unexpected test failures
- **Model:** `gpt-5.4 xhigh`
- **Time:** 2-3 days

---

## Phase 1 — Split `tool_manager.py` (243KB → 5 modules + facade)

- **What:** Extract tool responsibilities into bounded modules. Registry, confirmation, executor, sandbox, audit. Facade wires them.
- **Produces:**
  - `tools/runtime/tool_registry.py` — registration, lookup, schema validation
  - `tools/runtime/tool_confirmation.py` — confirmation policy, cost thresholds
  - `tools/runtime/tool_executor.py` — execution dispatch, timeout, recovery
  - `tools/runtime/tool_sandbox.py` — sandboxed execution, memory/network limits
  - `tools/runtime/tool_audit.py` — output truth contract, action-log creation
  - `tool_manager.py` — orchestrator facade (~300 lines)
- **Done when:** All 62 tests pass, facade under 400 lines, hub-and-spoke dependency graph
- **Abort if:** >30% of methods can't cleanly assign to one module
- **Model:** `gpt-5.4 xhigh`
- **Time:** 2-3 days

---

## Phase 2 — Design runtime agent decomposition + provider interface ✅ COMPLETE

- **What:** Architecture-only phase. Design the ProviderAdapter interface, decide where to cut `runtime_agent.py` (prompt builder vs react loop vs observation handler), define the `agents/providers/` package contract. Produce a design doc with exact file boundaries, interface signatures, and dependency rules. No code changes.
- **Produces:** → `extra/plans/phase2-runtime-agent-decomposition.md`
  - ProviderAdapter ABC with `call()`, `resolve_credentials()`, `health_check()`, `supports_model()`, `default_model()`
  - 7 provider package files: `base.py`, `credential_resolver.py`, `openai_provider.py`, `nvidia_provider.py`, `proxy_provider.py`, `provider_registry.py`, `__init__.py`
  - 4 react mixin files: `types.py`, `prompt_builder.py`, `observation_handler.py`, `react_loop.py`
  - Dependency DAG: providers → react modules → facade (no cycles)
  - Credential cascade: env → auth.json → plugin settings → legacy fallback
  - Runtime_agent.py facade target: ~350 lines (mixin inheritance, same pattern as Phase 1)
- **Done when:** ~~Design doc is complete, interface signatures are defined, another model can implement it without architecture decisions~~
- **Completed:** 2026-04-21
- **Model:** `Antigravity (Opus-class)`
- **Time:** <1 day

---

## Phase 3 — Implement runtime agent split + provider extraction ✅ COMPLETE

- **What:** Execute the Phase 2 design. Extract code from `runtime_agent.py` into the defined modules. Build the provider package. Mechanical implementation following the architecture doc.
- **Produces:**
  - `agents/implementations/react/types.py`
  - `agents/implementations/react/prompt_builder.py`
  - `agents/implementations/react/react_loop.py`
  - `agents/implementations/react/observation_handler.py`
  - `agents/implementations/react/adapter_contract.py`
  - `agents/providers/__init__.py`
  - `agents/providers/base.py` — ProviderAdapter (from Phase 2 design)
  - `agents/providers/openai_provider.py`
  - `agents/providers/nvidia_provider.py`
  - `agents/providers/proxy_provider.py`
  - `agents/providers/provider_registry.py`
  - `agents/providers/credential_resolver.py`
  - `runtime_agent.py` — entry point (~300 lines)
- **Done when:** ~~All 62 tests pass, `runtime_agent.py` under 400 lines, manual query works end-to-end, adding a new provider = create file + register~~
- **Completed:** 2026-04-21
- **Verification:** `test_react_agent_structure.py` `29 passed`; ReAct regression pack `36 passed`; focused runtime-spine pack `62 passed`; targeted `ruff` passed on split agent/provider files; manual deterministic ReAct query returned a valid `AgentOutput`. Manual live-provider query was not run in this pass.
- **Abort if:** ReAct loop is more coupled to provider internals than Phase 2 design anticipated. Stop, go back to Opus.
- **Model:** `gpt-5.4 xhigh`
- **Time:** 3-4 days

> [!IMPORTANT]
> **GATE.** After Phase 3, all three god files are split and providers are extracted. Phases 4+5 can parallelize.

---

## Phase 4 — Split `contracts.py` (78KB → domain files) ✅ COMPLETE

- **What:** Split system contracts into domain-scoped files. Re-exporting `__init__.py` keeps all existing imports working.
- **Produces:**
  - `system/contracts/core.py`, `files.py`, `visions.py`, `work_items.py`, `tools.py`, `marketplace.py`, `personalization.py`
  - `system/contracts/__init__.py` — re-exports everything
- **Done when:** ~~All `from system.contracts import X` unchanged, all tests pass~~
- **Completed:** 2026-04-21
- **Verification:** Legacy export comparison found no missing exports; `python -m compileall -q system/contracts` passed; `python -m ruff check system/contracts` passed; contract/orchestration subset `116 passed`; marketplace Phase 2 contract assertions `9 passed, 1 deselected` with the known deleted-ADR doc-presence check excluded; focused runtime-spine pack `62 passed`. `JuLia.system.contracts` namespace import was verified.
- **Model:** `gpt-5.4 xhigh`
- **Time:** 1 day
- **Execution:** Parallel with Phase 5

---

## Phase 5 — Split frontend god-components ✅ COMPLETE

- **What:** Break `AgentChatPanel.tsx` (52KB) and `QueryBar.tsx` (38KB) into focused sub-components.
- **Produces from AgentChatPanel:**
  - `AgentChatPanel.tsx` (shell ~15KB), `MessageStream.tsx`, `ToolExecutionDisplay.tsx`, `ThinkingDisplay.tsx`, `PermissionDialog.tsx`
- **Produces from QueryBar:**
  - `QueryBar.tsx` (core ~15KB), `SlashCommandMenu.tsx`, `FileReferenceMenu.tsx`, `ModelSelector.tsx`, `AttachmentManager.tsx`
- **Done when:** ~~`npm run build` passes, visual behavior identical, both files under 500 lines~~
- **Completed:** 2026-04-21
- **Verification:** `npm run typecheck` passed; focused Vitest pack `AgentChatPanel.test.tsx` + `QueryBar.test.tsx` passed with `54 passed`; `npm run build` passed. `AgentChatPanel.tsx` is now 192 lines and `QueryBar.tsx` is now 102 lines.
- **Model:** `gpt-5.4 xhigh`
- **Time:** 2-3 days
- **Execution:** Parallel with Phase 4

---

## Phase 6 — Naming cleanup + GLANCE.md

- **What:** Kill `plugins`→`packages`, `OpenCode`→`Forge Engine` everywhere. Rewrite GLANCE.md for the new architecture. Update AGENTS.md complexity table.
- **Done when:** Zero stale naming in new files, GLANCE.md accurate, all tests pass
- **Model:** `gpt-5.4 xhigh`
- **Time:** 1 day

---

## Execution order

```
-1 → 0 → 1 → 2 → 3 (GATE) → 4+5 parallel → 6
```

| Phase | What | Model | Days |
|-------|------|-------|------|
| **-1** | Clean git, tag baseline | You | 0.5 |
| **0** | Split persistence_service.py | `gpt-5.4 xhigh` | 2-3 |
| **1** | Split tool_manager.py | `gpt-5.4 xhigh` | 2-3 |
| **2** | Design agent+provider architecture | `Opus 4.6` | 1 |
| **3** | Implement agent+provider split ✅ | `gpt-5.4 xhigh` | 3-4 |
| **4** | Split contracts.py ✅ | `gpt-5.4 xhigh` | 1 |
| **5** | Split frontend components ✅ | `gpt-5.4 xhigh` | 2-3 |
| **6** | Naming cleanup + docs | `gpt-5.4 xhigh` | 1 |
| | | **Total** | **~13-17 days** |
