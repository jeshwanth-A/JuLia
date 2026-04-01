# JuLia Agent Brain Platform Phase 0 Baseline

- **Status**: Recorded
- **Date**: 2026-03-14
- **Related plan**: `extra/jplan/agent-brain-platform-plan.md`
- **Related ADR**: `extra/docs/adr/ADR-0006-agent-brain-platform-authority.md`

## Purpose

Phase 0 records the current working-tree truth before Phase 1+ runtime changes.
This is an audit freeze, not a clean-branch snapshot. Line references point to
the 2026-03-14 repository state.

## Audited surfaces

- `agents/adapter_contract.py`
- `agents/contracts.py`
- `agents/implementations/react/runtime_agent.py`
- `agents/implementations/opencode/adapter.py`
- `agents/runtime/adapter_registry.py`
- `agents/runtime/agent_manager.py`
- `agents/runtime/attachment_store.py`
- `dev/backend/runtime.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/routers/agent.py`
- `tools/runtime/tool_manager.py`
- `system/contracts.py`
- `system/settings/settings_registry.py`
- `dev/frontend/src/hooks/useAgents.ts`
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- `user/profiles/local/state/agents/registry.json`
- `user/profiles/local/settings/settings.json`

## Current state baseline

### Adapter contract and runtime

- `agents/adapter_contract.py:93` defines the minimum adapter protocol around
  `respond`, `run_tool`, `bind_runtime`, `update_config`, and
  `get_budget_snapshot`. Manifest, health, and settings validation are helper
  conventions rather than required protocol methods.
- `agents/runtime/adapter_registry.py:198` creates adapters through registered
  factories using `adapter_reference` and `settings`, and
  `agents/runtime/adapter_registry.py:213`,
  `agents/runtime/adapter_registry.py:243`, and
  `agents/runtime/adapter_registry.py:261` expose manifest, health, and
  adapter-derived manifest shaping.
- `agents/implementations/react/runtime_agent.py:603` exposes adapter metadata
  through `describe_adapter()` and publishes a JSON-Schema-like settings payload.
  `agents/implementations/react/runtime_agent.py:681` validates `settings_ref`
  but does not resolve it to a settings entry.
- `agents/implementations/react/runtime_agent.py:729` runs a real ReAct loop.
  `agents/implementations/react/runtime_agent.py:872`,
  `agents/implementations/react/runtime_agent.py:875`, and
  `agents/implementations/react/runtime_agent.py:917` already tell the agent not
  to infer inventory counts from context metadata, but there is no deterministic
  pre-router that guarantees tool use.
- `agents/implementations/opencode/adapter.py:67` delegates `respond()` directly
  to the React fallback. `agents/implementations/opencode/adapter.py:76` labels
  itself as "OpenCode Fallback",
  `agents/implementations/opencode/adapter.py:132` records
  `native_implementation: False`, and
  `agents/implementations/opencode/adapter.py:145` reports
  `status: "fallback"`.

### Persistence and settings

- `agents/contracts.py:107` defines `AgentAdapterReference` with `adapter_ref`,
  `profile`, and `settings_ref`. `agents/contracts.py:246` keeps those fields on
  `AgentDefinition` and normalizes them into `adapter_reference`.
  `agents/contracts.py:324` serializes them back out.
- `agents/runtime/attachment_store.py:44` persists agent definitions to
  `user/profiles/local/state/agents/registry.json`. The persisted payload
  includes `adapter_reference`, `status`, and `health`
  (`agents/runtime/attachment_store.py:24`).
- `agents/runtime/agent_manager.py:103` builds adapter settings payloads from
  `adapter_ref`, `profile`, `settings_ref`, and
  `adapter_reference.metadata.settings`. No canonical settings-store resolution
  path is present in this flow.
- `user/profiles/local/state/agents/registry.json:3` currently persists only
  `agent.react` as active, even though runtime bootstrap seeds both
  `agent.react` and `agent.opencode` in `dev/backend/runtime.py:89`.
- `user/profiles/local/settings/settings.json:36` still contains
  `agent_attachments` with separate `profiles` and `settings` maps.
- `system/settings/settings_registry.py:84`,
  `system/settings/settings_registry.py:578`, and
  `system/settings/settings_registry.py:610` keep `agent_attachments` as a
  first-class normalized settings surface.

### Lifecycle, API, and frontend

- `agents/runtime/agent_manager.py:423` resolves adapters through
  `AdapterRegistry`, `agents/runtime/agent_manager.py:482` reloads persisted
  agents, `agents/runtime/agent_manager.py:761` already implements
  `update_agent()`, and `agents/runtime/agent_manager.py:1008` forwards
  `respond()` directly to the active adapter.
- `dev/backend/runtime.py:138` registers built-in adapters at runtime bootstrap.
  `dev/backend/runtime.py:129` still constructs the OpenCode fallback around the
  React agent.
- `dev/backend/services/agent_service.py:83` is now a thin wrapper around
  runtime services and accepts `adapter_reference`, `adapter_ref`, `profile`,
  and `settings_ref`; it no longer contains the hardcoded adapter factory branch
  described in older docs.
- `dev/backend/routers/agent.py:77` exposes adapter manifests and
  `dev/backend/routers/agent.py:84` exposes adapter settings schemas.
  `dev/backend/routers/agent.py:120` already exposes agent update via
  `PATCH /api/agent/{agent_id}`.
- `dev/frontend/src/hooks/useAgents.ts:19` and
  `dev/frontend/src/hooks/useAgents.ts:57` define handwritten TypeScript
  source-of-truth interfaces for agent and adapter payloads.
- `dev/frontend/src/hooks/useAgents.ts:145` fetches backend adapter manifests and
  `dev/frontend/src/hooks/useAgents.ts:158` fetches adapter settings schemas.
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx:108` renders
  adapter choice from backend manifests rather than a hardcoded list.
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx:163` expects
  adapter settings schemas as a flat field map, while backend adapters publish
  JSON-Schema-like objects under `settings_schema.type` and
  `settings_schema.properties`.
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx:425` hardcodes
  default spawned capabilities including `can_manage_files`, which is not a
  built-in `CapabilityEnvelope` key in `system/contracts.py:173`.

### Permissions and tool surface

- `system/contracts.py:173` defines a 7-flag `CapabilityEnvelope`, and
  `system/contracts.py:261` enforces child-cannot-exceed-parent inheritance.
- `tools/runtime/tool_manager.py:1782` registers agent CRUD tools, but
  `tools/runtime/tool_manager.py:3403`,
  `tools/runtime/tool_manager.py:3427`, and
  `tools/runtime/tool_manager.py:3439` gate agent creation and lifecycle actions
  with `can_register_tools`.
- `system/contracts.py:132` already states the ownership rule that JuLia owns
  CRUD authority and secret settings should be stored by reference.

## Plan-to-repository drift that must stay explicit

- The plan statement that `dev/backend/services/agent_service.py` hardcodes
  adapter creation is stale for the current working tree; bootstrap registration
  now lives in `dev/backend/runtime.py:58`.
- The plan statement that agent update does not exist is stale for the current
  working tree; `agents/runtime/agent_manager.py:761` and
  `dev/backend/routers/agent.py:120` already provide update behavior.
- The plan statement that the frontend hardcodes adapter choices is stale in
  part; the current issue is handwritten types and schema mismatch, not a static
  adapter dropdown.
- The plan statement that the agent always guesses counts is stale in part;
  prompt guidance already warns against that behavior, but deterministic
  enforcement is still missing.
- The current OpenCode surface is still non-native and still delegates to React,
  even though the class naming is more honest than older docs implied.

## Frozen blockers for later phases

- `settings_ref` is present in contracts, UI, and adapter validation, but no
  end-to-end settings-store resolution path is implemented.
- Agent persistence remains split between `registry.json` and `settings.json`.
- Adapter truthfulness is still helper-driven rather than enforced by the
  adapter protocol itself.
- Agent CRUD capability gating is still overloaded on `can_register_tools`.
- Frontend types remain handwritten and partially inconsistent with backend
  schema shapes.
- The persisted registry snapshot is not yet a reliable mirror of all seeded
  runtime agents.

## Audit note

Phase 0 documentation changes must not be read as proof that the working tree is
implementation-free. `git status --short` on 2026-03-14 already showed
substantial in-progress runtime, frontend, test, and docs changes. This
baseline freezes the observed truth so later phases do not rely on stale plan
language.
