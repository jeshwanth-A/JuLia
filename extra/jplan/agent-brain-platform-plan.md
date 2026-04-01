# JuLia Agent Brain and Platform Hardening Plan

Status: Complete
Owner: JuLia core team
Mode: Clean boundary first, then true multi-brain agents, then full self-CRUD platform

---

## Mission

Fix JuLia's agent layer so that:

1. The platform boundary is honest and hardened before any external agent plugs in.
2. Every adapter is a real brain or is clearly labeled as not one.
3. The agent actually uses its tools for data queries instead of guessing from context metadata.
4. Any attached agent (React, Codex, OpenCode, future) is a true first-class orchestrator with its own reasoning loop, not a relabeled pass-through.
5. All agent-driven CRUD flows through JuLia-controlled permission and audit boundaries.
6. Every resource type (agents, tools, visions, files, items, views) is fully CRUDable by any attached agent, gated by granular per-resource permissions.
7. At least one real external brain (not a reference adapter) is proven to work through the connector protocol.
8. The platform is self-growing: a new agent type added through the registry can discover and CRUD all resources without any hardcoded knowledge of that agent type.

---

## Scope

### In scope

- Adapter protocol and registry cleanup.
- OpenCode fallback adapter removal or honest replacement.
- Platform boundary hardening (permissions, audit, persistence).
- Agent behavior correctness (tool-use enforcement, deterministic pre-routing).
- True external adapter framework for Option B multi-brain architecture.
- Frontend agent contract alignment.
- End-to-end verification.
- Per-resource permission granularity in `CapabilityEnvelope` (added by Ultimate Addendum).
- Agent-callable CRUD tools for all resource types: items, files, visions, views, agents, tools (added by Ultimate Addendum).
- At least one mandatory real external brain, not just a reference adapter (added by Ultimate Addendum).
- Full self-CRUD end-to-end verification across all resource types and brain types (added by Ultimate Addendum).

### Out of scope

- UI redesign beyond agent settings panel.
- Compute/store expansion.
- Vision/file/view object model structural changes (schema design, storage backend changes). Only the agent-facing CRUD tool surface is in scope.
- New tool creation beyond what is needed for agent behavior fixes and resource CRUD completion.

---

## Current State Summary

### What exists and works

- `ReactAgent` (`agents/implementations/react/runtime_agent.py`) is a real orchestrator with a ReAct loop, tool calling, and LLM integration.
- `AdapterRegistry` (`agents/runtime/adapter_registry.py`) supports factory-based adapter creation with settings, health, and manifest metadata.
- Agent CRUD tools exist in `tools/runtime/tool_manager.py`: `spawn_agent`, `list_agents`, `disable_agent`, `delete_agent`, `register_tool`, `update_tool`, `delete_tool`, `list_visions`, `list_files`, `list_saved_views`, `create_vision`, `delete_vision`, `update_vision`.
- `CapabilityEnvelope` (`system/contracts.py:173`) has 7 permission flags with child-cannot-exceed-parent enforcement at `system/contracts.py:261`.
- Agent persistence exists across `user/profiles/local/state/agents/registry.json`.

### What is broken or dishonest

- `OpenCodeFallbackAdapter` (`agents/implementations/opencode/adapter.py:67`) is a pass-through. Its `respond()` method calls `self._fallback_agent.respond(query, context)` which is the React agent. It reports `native_implementation: False` and `status: "fallback"`. It is not an OpenCode brain.
- Agent guesses data instead of using tools. When asked "how many visions?", the agent reads `attached_visions_count` from runtime context metadata (which is a per-turn attachment count, not the total store count) and answers incorrectly (e.g., says 28 when there are 3).
- `settings_ref` exists in `AgentDefinition` contracts but is never wired to resolve into the settings store.
- Agent persistence is split across two surfaces: `registry.json` for runtime state and `settings.json` under `agent_attachments` for settings. These are not linked.
- Frontend agent types in `dev/frontend/src/hooks/useAgents.ts:19` are handwritten and not generated from backend contracts.
- Adapter creation in `dev/backend/services/agent_service.py` uses hardcoded branching instead of registry lookup.

---

## Phase 0 — Decision Lock and Audit Freeze

Purpose: Lock every architectural decision before any runtime code changes.

### Decisions to lock

1. JuLia is the platform authority. External agents are drivers, not authorities.
2. Option B architecture is confirmed: each agent brain (`react`, `codex`, `opencode`, future) has its own orchestration loop. This is not model-backend swapping through one shared brain.
3. `ReactAgent` stays as one orchestrator among many. It is not removed. It becomes the canonical reference adapter.
4. The current `OpenCodeFallbackAdapter` must be either replaced with a real OpenCode brain or removed and replaced with an honestly-named `FallbackAdapter`. It cannot remain labeled as OpenCode while being a React pass-through.
5. All agent-driven CRUD (agents, tools, visions, views, files) must flow through JuLia-owned APIs and tool execution, gated by `CapabilityEnvelope`.
6. `settings_ref` must resolve to a real settings store entry.
7. Agent persistence must consolidate into one canonical surface, not split across `registry.json` and `settings.json`.
8. Frontend agent types must be generated from backend contracts, not handwritten.
9. The agent must use tools for data queries. Guessing from context metadata for inventory/count questions is a bug, not a feature.

### Concrete work

- Write an architecture decision record (ADR) documenting the above decisions.
- Record the current state of all files listed in the audit as the baseline.
- No runtime code changes in this phase.

### Repository targets

- `extra/jplan/agent-brain-platform-plan.md` (this file)
- `extra/docs/` (ADR document)
- `extra/docs/adr/ADR-0006-agent-brain-platform-authority.md` (Phase 0 ADR)
- `extra/docs/agent-brain-platform-phase-0-baseline.md` (Phase 0 audit baseline)

### Exit criteria

- ADR exists and is reviewed.
- Audit baseline exists and matches the current repository truth.
- All 9 decisions above are frozen.
- No implementation work has started.

---

## Phase 1 — Adapter Protocol and Registry Cleanup

Purpose: Make the adapter contract honest and the registry the single source of truth for adapter resolution.

### 1.1 Fix the adapter protocol

The canonical `AgentAdapter` protocol in `agents/adapter_contract.py` must require:

- `respond(query, context) -> AgentResponse` — the actual reasoning method.
- `get_health() -> AdapterHealth` — connection state, availability, error details.
- `get_manifest() -> AgentAdapterManifest` — adapter id, label, mode, supported settings schema, capability discovery metadata, feature flags.
- `get_settings_schema() -> dict` — JSON schema for adapter-specific settings.
- `is_native() -> bool` — whether this adapter runs its own orchestration loop or delegates to another adapter.

Add `is_native()` so the platform can distinguish real brains from wrappers at runtime without inspecting implementation details.

### 1.2 Remove or replace the dishonest OpenCode adapter

Two acceptable outcomes (choose one during Phase 0):

Option A: Delete `agents/implementations/opencode/adapter.py` entirely. Rename and keep a minimal `FallbackAdapter` that is clearly labeled as a fallback, not as OpenCode. It reports `is_native(): False` and `mode: "fallback"`.

Option B: Build a real OpenCode adapter that connects to the OpenCode engine service at port 4096 and has its own reasoning loop. This is significant work and may be deferred to Phase 4.

Recommended: Option A now, Option B in Phase 4.

### 1.3 Make ReactAgent the canonical reference adapter

- Ensure `ReactAgent` fully conforms to the updated adapter protocol from 1.1.
- Add `is_native() -> True`.
- Add `get_settings_schema()` returning its LLM provider, model, max iterations, and tool mode settings.
- Add `get_manifest()` with `mode: "embedded"`.

### 1.4 Clean up adapter registry resolution

- Replace hardcoded `if/else` adapter branching in `dev/backend/services/agent_service.py` `_create_adapter()` with registry-only lookup.
- Make adapter registration explicit at runtime bootstrap in `dev/backend/runtime.py`.
- The registry must be the only path to resolve an adapter id to a live adapter instance.

### 1.5 Clean up agent definition persistence

- Remove `agent_attachments` from `settings.json` as a separate persistence surface.
- Consolidate all agent definition state into `registry.json` under `user/profiles/local/state/agents/`.
- Wire `settings_ref` in `AgentDefinition` to point to a real entry in the settings store.
- Add an `update_agent` operation to `agent_manager.py` (currently only register/delete/switch exist).

### Repository targets

- `agents/adapter_contract.py`
- `agents/contracts.py`
- `agents/implementations/react/runtime_agent.py`
- `agents/implementations/opencode/adapter.py` (remove or replace)
- `agents/runtime/adapter_registry.py`
- `agents/runtime/agent_manager.py`
- `agents/runtime/attachment_store.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/runtime.py`

### Exit criteria

- No adapter is labeled with a name that does not match its actual behavior.
- `is_native()` exists on every adapter and returns the truth.
- The adapter registry is the only resolution path. No hardcoded branching remains in `agent_service.py`.
- `settings_ref` resolves to a real settings entry.
- Agent persistence is consolidated into one canonical surface.
- `ReactAgent` passes all existing tests plus new protocol conformance tests.

### Serial dependency

This phase is strictly serial after Phase 0.

---

## Phase 2 — Platform Boundary Hardening

Purpose: Make the JuLia-to-agent boundary safe enough that any adapter (including future external ones) cannot bypass platform rules.

### 2.1 Uniform CapabilityEnvelope enforcement

- Ensure every adapter's tool execution goes through `ToolManager`, which already checks `CapabilityEnvelope`.
- Add a platform-level guard in `agent_manager.py` that validates the adapter's capability envelope before forwarding any `respond()` call.
- Ensure agent-created agents cannot exceed creator permissions. This check exists at `system/contracts.py:261` but must be verified as enforced at the `agent_manager.py` and `tool_manager.py` layers, not just at the contract definition layer.

### 2.2 Audit trail for agent lifecycle

- Add structured audit log entries for:
  - Agent registered.
  - Agent enabled/disabled.
  - Agent switched (active agent changed).
  - Agent deleted.
  - Agent settings updated.
  - Agent-driven CRUD actions (tool created, vision created, etc.) with the acting agent id.
- Store audit entries under `user/profiles/local/logs/` or an appropriate canonical log surface.

### 2.3 Adapter connection state and failure modes

- Define canonical connection states: `connected`, `disconnected`, `degraded`, `misconfigured`, `unauthorized`.
- Ensure all adapters report honest connection state through `get_health()`.
- Add graceful degradation: if the active adapter becomes unavailable, the platform should report the failure clearly to the user and optionally fall back to another adapter only if the user has configured a fallback preference.
- Do not silently fall back to a different brain without the user knowing.

### 2.4 Secret and settings safety

- `get_health()` and `get_manifest()` must never return raw secrets (API keys, tokens).
- Adapter settings exposed to the frontend must be filtered through a safe projection that replaces secret values with masked references.
- Settings that contain secrets must be stored by reference, not inline in `registry.json`.

### Repository targets

- `agents/runtime/agent_manager.py`
- `tools/runtime/tool_manager.py`
- `system/contracts.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/routers/agent.py`

### Exit criteria

- A capability envelope violation by any adapter is caught and rejected at runtime, not just at definition time.
- Agent lifecycle changes produce audit log entries.
- No adapter can silently switch to a fallback brain without the platform and user knowing.
- No secret values are returned raw through health, manifest, or settings endpoints.
- All existing tests still pass.

### Serial dependency

This phase is strictly serial after Phase 1.

---

## Phase 3 — Agent Behavior Correctness

Purpose: Fix the agent so it uses tools for data queries and does not guess from context metadata.

### 3.1 Deterministic pre-routing for inventory queries

Add a pre-routing layer in the agent's reasoning loop (in `ReactAgent` or at the `agent_manager` level) that intercepts inventory/count questions and forces tool use.

Specific patterns to intercept:

- "how many visions" → must call `list_visions` and count the result.
- "how many files" → must call `list_files` and count the result.
- "how many tools" → must call `list_tools` and count the result.
- "how many agents" → must call `list_agents` and count the result.
- "how many saved views" → must call `list_saved_views` and count the result.
- "list all visions/files/tools/agents/views" → must call the corresponding list tool.

Implementation options (choose one):

Option A: Add a keyword-based pre-router that injects a forced tool call before the LLM reasoning loop begins. Simple and deterministic.

Option B: Strengthen the system prompt to make tool use mandatory for data queries and add a post-validation check that rejects answers containing inventory counts without a preceding tool call. More flexible but less deterministic.

Recommended: Option A for inventory/count queries (deterministic), Option B as a general reinforcement.

### 3.2 Fix the attached_visions_count confusion

- `attached_visions_count` in the runtime context is a per-turn attachment count (how many visions the user attached to the current query). It is NOT the total vision store count.
- Either rename this field to `query_attached_visions_count` to eliminate ambiguity, or remove it from the context metadata that the agent sees and replace it with a note telling the agent to call `list_visions` for store counts.
- Add `total_visions_count`, `total_files_count`, `total_tools_count` fields to the runtime context that are populated by actual store queries at the start of each turn. Or, remove count fields entirely and require the agent to always call tools.

Recommended: Remove all `*_count` fields from context metadata. Add a clear instruction in the system prompt: "To answer questions about how many objects exist, always use the list tools. Do not guess from context metadata."

### 3.3 Scope clarity between workspace-global and project-scoped stores

- Document and enforce which stores are workspace-global vs project-scoped.
- If visions, files, and tools are workspace-global, make that explicit in the agent's context.
- If there are project-scoped subsets, add filtering parameters to the list tools.

### 3.4 Tool-use reinforcement in system prompt

- Add explicit instructions to the ReactAgent system prompt:
  - "When asked about counts, quantities, or lists of objects, you MUST call the appropriate list tool. Never answer from memory or from context metadata fields."
  - "When asked about the contents of a vision, file, or tool, you MUST call the appropriate read/inspect tool."
  - "If a tool call fails, report the failure honestly. Do not fabricate an answer."

### Repository targets

- `agents/implementations/react/runtime_agent.py` (system prompt, reasoning loop)
- `agents/runtime/agent_manager.py` (pre-routing layer if Option A)
- `tools/runtime/tool_manager.py` (no changes expected, but verify tool schemas)

### Exit criteria

- When asked "how many visions?", the agent calls `list_visions` and returns the correct count. Verified by test.
- When asked "how many files?", the agent calls `list_files` and returns the correct count. Verified by test.
- `attached_visions_count` no longer appears in agent-visible context metadata, or is renamed to be unambiguous.
- The system prompt contains explicit tool-use instructions for data queries.
- No regression in existing agent behavior for non-inventory queries.

### Serial dependency

This phase is strictly serial after Phase 2. The boundary hardening must be complete before changing agent behavior, because behavior changes could expose permission gaps.

---

## Phase 4 — Parallel Lane A: True External Adapter Framework

Purpose: Build the framework that allows a real external agent brain (Codex, OpenCode, or any future agent) to plug into JuLia as a first-class orchestrator with its own reasoning loop.

### 4.1 Define the external adapter connector protocol

- Define a protocol for external agent runtimes to communicate with JuLia.
- The external agent sends reasoning/orchestration decisions. JuLia executes tool calls, enforces permissions, and returns results.
- Choose one canonical transport for the first implementation:
  - REST + streaming (recommended: simplest, compatible with most agent runtimes).
  - WebSocket session protocol (alternative: better for long-running sessions).
  - MCP-style tool server bridge (alternative: if MCP adoption is a goal).

The protocol must expose:

- `POST /agent/respond` — submit a query, receive streaming orchestration decisions.
- `POST /agent/tool-call` — external agent requests JuLia to execute a tool.
- `GET /agent/tools` — external agent discovers available tools and their schemas.
- `GET /agent/context` — external agent retrieves current workspace context.
- `GET /agent/health` — JuLia checks if the external agent is alive.
- `POST /agent/lifecycle/{action}` — enable, disable, pause, resume.

### 4.2 Implement the external adapter base class

- Create `agents/implementations/external/base_external_adapter.py`.
- This base class implements the `AgentAdapter` protocol from Phase 1.
- It handles: connection management, health monitoring, request/response serialization, timeout handling, error reporting.
- Specific external adapters (Codex, OpenCode) subclass this and provide connection details.

### 4.3 Build the first real external adapter

Choose one target for the first implementation:

Option A: Real OpenCode adapter that connects to the OpenCode engine service (`dev/backend/services/opencode_engine_service.py`) at port 4096 and uses its reasoning capabilities, not just its workspace features.

Option B: Codex adapter that connects to an OpenAI Codex runtime as an external brain.

Option C: A reference/demo external adapter that connects to any OpenAI-compatible chat completions endpoint and runs its own simple orchestration loop.

Recommended: Option C first (simplest to verify the framework works), then Option A or B as follow-up.

### 4.4 Register external adapters through the registry

- External adapters register at runtime bootstrap just like embedded adapters.
- They appear in the adapter registry with `mode: "external"` and honest health reporting.
- The user can switch to an external adapter through the same agent switching flow.

### Repository targets

- `agents/adapter_contract.py` (no changes expected, just verify)
- `agents/implementations/external/` (new directory)
- `agents/implementations/external/base_external_adapter.py` (new)
- `agents/implementations/external/reference_adapter.py` (new, Option C)
- `agents/runtime/adapter_registry.py`
- `dev/backend/runtime.py`
- `dev/backend/routers/agent.py` (new connector endpoints)
- `dev/backend/services/agent_service.py`

### Exit criteria

- An external agent runtime can drive JuLia through the connector protocol.
- Tool execution still goes through JuLia's `ToolManager` with full capability enforcement.
- The external adapter reports honest health and connection state.
- The user can switch between the embedded ReactAgent and the external adapter.
- At least one reference external adapter exists and passes integration tests.

### Parallelization note

This lane may start only after Phase 3 is complete. It depends on the hardened boundary and the honest adapter protocol.

---

## Phase 5 — Parallel Lane B: Frontend Agent Contract Alignment

Purpose: Make the frontend agent UX driven by backend contracts instead of hardcoded assumptions.

### 5.1 Generate frontend agent types from backend contracts

- Replace the handwritten agent types in `dev/frontend/src/hooks/useAgents.ts` with types generated from the backend OpenAPI spec or from `agents/contracts.py`.
- Add adapter manifest types to the generated contract surface.
- Add adapter health types to the generated contract surface.

### 5.2 Schema-driven agent settings UI

- Replace hardcoded adapter options in `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx` with adapter manifests fetched from the backend.
- Add settings forms generated from the adapter's `get_settings_schema()` output.
- Support secret refs and profile selection without exposing raw secrets.
- Show adapter mode (`embedded`, `external`, `fallback`), health, and feature support.

### 5.3 Agent lifecycle UX

- Add create, edit, delete, enable, disable, switch, and health display flows to the frontend.
- Split lifecycle actions (enable/disable/switch) from configuration editing (update settings).
- Show clear warnings when an adapter is in degraded, disconnected, or misconfigured state.

### 5.4 Remove hardcoded adapter assumptions

- The frontend must not assume only `react` and `opencode` exist.
- The adapter list must come from the backend registry.
- New adapters added to the backend must appear in the frontend without frontend code changes.

### Repository targets

- `dev/frontend/src/hooks/useAgents.ts`
- `dev/frontend/src/components/workspace/sidebar/AgentsPanel.tsx`
- `dev/frontend/src/lib/generated/contracts.ts`
- `dev/frontend/src/lib/generated/openapi.json`
- `dev/backend/routers/agent.py` (verify manifest/schema endpoints exist)

### Exit criteria

- Frontend agent types are generated, not handwritten.
- The agent settings UI renders from backend schema metadata.
- A new adapter added to the backend appears in the frontend without frontend code changes.
- No frontend code references specific adapter names (`react`, `opencode`) as hardcoded constants.
- Adapter health is displayed honestly in the UI.

### Parallelization note

This lane may run in parallel with Phase 4 after Phase 3 is complete. It depends on the backend adapter protocol and registry being stable from Phase 1.

---

## Phase 6 — Convergence, Verification, and Cleanup

Purpose: Merge all lanes, verify end-to-end correctness, remove dead code.

### 6.1 End-to-end test scenarios

Write and pass tests for each of these flows:

1. User creates a new agent with custom settings through the API.
2. User switches the active agent from ReactAgent to an external adapter.
3. User asks "how many visions?" and the agent calls `list_visions` and returns the correct count.
4. User asks "list all files" and the agent calls `list_files` and returns the correct list.
5. Agent attempts to spawn a child agent. The child agent's capability envelope does not exceed the parent's.
6. Agent attempts a CRUD operation it does not have permission for. The operation is rejected.
7. External adapter loses connection. The platform reports the failure and does not silently fall back.
8. User views agent settings in the frontend. Settings come from the backend manifest, not from hardcoded frontend code.
9. Agent lifecycle change (register, enable, disable, switch, delete) produces an audit log entry.
10. No secret values appear in any API response from health, manifest, or settings endpoints.

### 6.2 Dead code removal

- Remove the old `OpenCodeFallbackAdapter` if it was replaced in Phase 1.
- Remove any compatibility shims added during migration.
- Remove the `agent_attachments` key from `settings.json` if persistence was consolidated in Phase 1.
- Remove any unused imports, test fixtures, or helper functions that referenced the old adapter.

### 6.3 Contract freeze

- Freeze the adapter protocol from Phase 1.
- Freeze the external connector protocol from Phase 4.
- Regenerate the OpenAPI spec and frontend contracts.
- Update `extra/docs/external-connector.md` to match the final protocol.

### 6.4 Documentation update

- Update `README.md` agent sections to reflect the real adapter architecture.
- Update `extra/docs/julia.md` if it references the old OpenCode adapter behavior.
- Document how to add a new external adapter (step-by-step guide).

### Repository targets

- `dev/tests/` (new and updated test files)
- `dev/backend/routers/` (verify all endpoints)
- `dev/frontend/src/lib/generated/` (regenerate)
- `README.md`
- `extra/docs/`

### Exit criteria

- All 10 end-to-end test scenarios pass.
- No dead adapter code remains.
- The OpenAPI spec matches the actual runtime.
- Frontend generated types match backend contracts.
- Documentation reflects the real architecture, not the old pass-through model.
- The repo does not contain any adapter labeled with a name that does not match its behavior.

### Serial dependency

This phase starts only after both Phase 4 and Phase 5 are complete.

---

# Ultimate Addendum — Phases 7 through 10

Status: Complete
Purpose: Close the four remaining gaps that prevent JuLia from being a fully self-crudable multi-agent platform where any attached agent can CRUD all resource types under user-governed permissions.

### Scope change from original plan

The original plan (Phases 0-6) explicitly declared "Vision/file/view object model changes" and "broader JuLia product model" as out of scope. This addendum brings the agent-CRUD-relevant parts of those resources INTO scope. Specifically: the ability for any agent (embedded or external) to create, read, update, and delete items, files, visions, views, and agents — all gated by granular permissions.

The original Phase 4 recommended building a reference adapter first and deferring real external brains. This addendum makes at least one real external brain a required deliverable.

---

## Phase 7 — Permission Matrix Granularity

Purpose: Extend `CapabilityEnvelope` so that each resource type has its own permission flag, replacing the current overloaded flags.

### Why this phase exists

`can_register_tools` currently gates both tool registration AND agent spawning (`tool_manager.py:3404`). There are no separate flags for `can_manage_agents`, `can_manage_files`, or `can_manage_items`. This means the platform cannot express "this agent can create files but not spawn other agents" or "this agent can manage items but not register tools." Without granular permissions, self-CRUD is either all-or-nothing, which defeats the purpose of permission governance.

### 7.1 Define the extended permission flags

Add the following flags to `CapabilityEnvelope` in `system/contracts.py`:

- `can_manage_agents` — gates `spawn_agent`, `disable_agent`, `delete_agent`. Currently gated by `can_register_tools`.
- `can_manage_files` — gates `register_file`, `update_file`, `delete_file`. Currently no gate exists because these tools do not exist yet.
- `can_manage_items` — gates `create_item`, `update_item`, `delete_item`. Currently no gate exists because these tools do not exist yet.
- `can_manage_views` — gates `save_view`, `apply_saved_view`, `delete_saved_view`. Currently gated loosely or not at all.

Keep the existing flags (`can_toggle_tools`, `can_change_settings`, `can_manage_plugins`, `can_manage_visions`, `can_manage_store`, `can_self_configure`, `can_register_tools`) unchanged for backward compatibility. `can_register_tools` retains its meaning for tool registration only. Agent spawning migrates to `can_manage_agents`.

### 7.2 Update child-cannot-exceed-parent enforcement

Extend the enforcement logic at `system/contracts.py:261` to cover all new flags. The rule is the same: a child agent's capability envelope cannot have a True flag where its parent's envelope has False.

### 7.3 Update all tool handlers to use the correct flags

In `tools/runtime/tool_manager.py`:

- `spawn_agent` (line ~1784): change gate from `can_register_tools` to `can_manage_agents`.
- `disable_agent`, `delete_agent`: gate with `can_manage_agents`.
- `save_view`, `apply_saved_view`, `delete_saved_view`: gate with `can_manage_views`.
- All new file tools (Phase 8): gate with `can_manage_files`.
- All new item tools (Phase 8): gate with `can_manage_items`.

### 7.4 Migration and defaults

- Existing agents that have `can_register_tools: True` get `can_manage_agents: True` as a migration default, preserving backward compatibility.
- New flags default to `False` for newly spawned agents unless explicitly granted by the parent.
- Update `registry.json` persistence to include the new flags.
- Update the OpenAPI spec to expose the new flags.

### Repository targets

- `system/contracts.py` (CapabilityEnvelope, enforcement logic)
- `tools/runtime/tool_manager.py` (gate changes)
- `agents/runtime/agent_manager.py` (spawn with new flags)
- `user/profiles/local/state/agents/registry.json` (schema update)
- `dev/backend/routers/agent.py` (API exposure)
- `dev/tests/test_phase7_convergence.py` (update existing permission tests)

### Exit criteria

- `CapabilityEnvelope` has 11 flags (7 original + 4 new).
- Child-cannot-exceed-parent enforcement covers all 11 flags.
- `spawn_agent` is gated by `can_manage_agents`, not `can_register_tools`.
- Each resource type (files, items, views, agents) has its own dedicated permission flag.
- Existing agents with `can_register_tools: True` retain agent management ability through migration.
- All existing permission tests still pass. New tests cover the new flags.

### Serial dependency

This phase starts only after Phase 6 is complete. The contracts from Phases 0-6 must be frozen before new flags are added.

---

## Phase 8 — Resource CRUD Completion

Purpose: Wire every resource type as agent-callable tools so that any attached agent can CRUD items, files, visions, views, and agents — all through JuLia's `ToolManager` with capability enforcement.

### Why this phase exists

The following operations exist in `ContextStore` (`system/storage/context_store.py`) or backend services but are NOT wired as agent-callable tools in `ToolManager`:

- `create_item` — items can be created through backend services but not by agent tool call.
- `update_item` — same.
- `delete_item` — same.
- `register_file` / `create_file` — files can be listed but not created by agent tool call.
- `update_file` — not available as agent tool.
- `delete_file` — not available as agent tool.

Without these tools, an agent cannot self-CRUD the full resource surface. The platform is only partially self-manageable.

### 8.1 Add item CRUD tools

Add the following tool handlers to `tools/runtime/tool_manager.py`:

- `create_item(title, content, metadata?)` — creates a work item in the context store. Gated by `can_manage_items`.
- `update_item(item_id, title?, content?, metadata?)` — updates an existing item. Gated by `can_manage_items`.
- `delete_item(item_id)` — deletes an item. Gated by `can_manage_items`.

Each handler calls the existing `ContextStore` method. The tool schema must include clear parameter descriptions so agents can discover and use them.

### 8.2 Add file CRUD tools

Add the following tool handlers to `tools/runtime/tool_manager.py`:

- `register_file(path, metadata?)` — registers a file reference in the context store. Gated by `can_manage_files`. This does not upload file content; it registers the file's existence and metadata.
- `update_file(file_id, path?, metadata?)` — updates file metadata. Gated by `can_manage_files`.
- `delete_file(file_id)` — removes a file reference. Gated by `can_manage_files`.

### 8.3 Verify existing CRUD tools have correct permission gates

Audit every existing agent tool for correct permission gating against the Phase 7 flags:

| Tool | Required flag |
|------|---------------|
| `spawn_agent` | `can_manage_agents` |
| `list_agents` | no gate (read-only) |
| `disable_agent` | `can_manage_agents` |
| `delete_agent` | `can_manage_agents` |
| `register_tool` | `can_register_tools` |
| `update_tool` | `can_register_tools` |
| `delete_tool` | `can_register_tools` |
| `list_files` | no gate (read-only) |
| `register_file` | `can_manage_files` |
| `update_file` | `can_manage_files` |
| `delete_file` | `can_manage_files` |
| `list_visions` | no gate (read-only) |
| `create_vision` | `can_manage_visions` |
| `update_vision` | `can_manage_visions` |
| `delete_vision` | `can_manage_visions` |
| `create_item` | `can_manage_items` |
| `update_item` | `can_manage_items` |
| `delete_item` | `can_manage_items` |
| `save_view` | `can_manage_views` |
| `apply_saved_view` | `can_manage_views` |
| `delete_saved_view` | `can_manage_views` |
| `list_saved_views` | no gate (read-only) |

### 8.4 Tool discovery for external agents

Verify that all new tools appear in the `GET /agent/tools` endpoint from Phase 4, with full JSON schemas. External agents must be able to discover `create_item`, `update_item`, `delete_item`, `register_file`, `update_file`, `delete_file` through the tool discovery protocol.

### Repository targets

- `tools/runtime/tool_manager.py` (new handlers, gate corrections)
- `system/storage/context_store.py` (verify existing methods are sufficient; add if missing)
- `dev/backend/services/items_service.py` (verify item CRUD methods exist)
- `dev/backend/routers/agent.py` (verify tool discovery exposes new tools)
- `dev/tests/` (new tests for each CRUD tool)

### Exit criteria

- An agent can call `create_item`, `update_item`, `delete_item` through tool execution.
- An agent can call `register_file`, `update_file`, `delete_file` through tool execution.
- Every mutating tool is gated by the correct Phase 7 permission flag.
- Read-only tools (`list_*`) are accessible without mutation permissions.
- All new tools appear in tool discovery for external agents.
- An agent without `can_manage_items` gets a permission-denied error when calling `create_item`.

### Serial dependency

This phase starts only after Phase 7 is complete. The permission flags must be in place before tools are wired to them.

---

## Phase 9 — Mandatory Real External Brain

Purpose: Deliver at least one real external agent brain (OpenCode or Codex) that drives JuLia through the connector protocol from Phase 4, proving the platform is truly multi-brain.

### Why this phase exists

Phase 4 recommended building a reference adapter first and deferring real external brains. That approach verifies the framework but does not prove the ultimate vision. A reference adapter that wraps a generic chat completions endpoint is not a real orchestrator brain — it has no tool-use reasoning, no multi-step planning, no memory. The platform cannot claim to be a multi-agent system until at least one non-ReactAgent brain actually works.

### 9.1 Choose the target brain

Pick one:

- **OpenCode brain**: Connect the OpenCode engine service (`dev/backend/services/opencode_engine_service.py`) as a real agent brain, not just a workspace feature provider. The adapter uses the Phase 4 connector protocol. The OpenCode engine's reasoning capabilities drive orchestration, and JuLia executes tool calls.

- **Codex brain**: Connect an OpenAI Codex runtime as an external brain through the Phase 4 connector protocol.

The choice depends on availability and runtime requirements. At least one MUST be delivered, not deferred.

### 9.2 Implement the real external adapter

- Subclass the `base_external_adapter.py` from Phase 4.
- Implement real connection management (startup, health, reconnection, graceful shutdown).
- Map the external brain's tool-call format to JuLia's tool execution surface.
- Handle streaming responses through the connector protocol.
- Implement error handling for: brain unavailable, brain timeout, brain returns invalid tool call, brain exceeds permission boundary.

### 9.3 Verify full tool surface access

The real external brain must be able to:

- Discover all tools through `GET /agent/tools`.
- Call any tool it has permission for, including the new Phase 8 CRUD tools.
- Receive capability-denied errors for tools it does not have permission for.
- Spawn child agents (if it has `can_manage_agents`).

### 9.4 Verify brain switching

- User can switch from ReactAgent to the real external brain and back without losing workspace state.
- The external brain picks up the current workspace context (visions, files, items, views) on switch.
- Health reporting is honest: if the external brain process dies, the platform reports it.

### Repository targets

- `agents/implementations/external/` (real adapter implementation)
- `agents/implementations/external/base_external_adapter.py` (from Phase 4, no changes expected)
- `agents/runtime/adapter_registry.py` (register real adapter)
- `dev/backend/runtime.py` (bootstrap real adapter)
- `dev/backend/services/opencode_engine_service.py` (if OpenCode brain is chosen)
- `dev/backend/routers/agent.py` (verify connector endpoints work for real brain)

### Exit criteria

- At least one real external brain (not a reference/demo adapter) is registered and functional.
- The external brain can discover tools, execute multi-step reasoning, and call CRUD tools.
- Brain switching between ReactAgent and the external brain works without state loss.
- The external brain respects capability enforcement — it cannot exceed its permission envelope.
- Health reporting accurately reflects the external brain's actual state.
- Integration tests pass for the real external brain driving a multi-step CRUD workflow.

### Parallelization note

This phase MAY run in parallel with Phase 8 if both of the following are true:
1. Phase 7 (permission flags) is complete and frozen.
2. The Phase 4 connector protocol is stable (it should be, since Phase 6 froze it).

If the external brain needs to call Phase 8 CRUD tools during testing, Phase 8 must complete first for those specific tests. The adapter implementation itself does not depend on Phase 8.

---

## Phase 10 — Self-Growth End-to-End Verification

Purpose: Prove the full self-CRUD loop works end-to-end. An attached external agent discovers tools, CRUDs all resource types, spawns child agents, all under permission governance.

### Why this phase exists

Individual phases verify their own components. No phase verifies the complete loop: external agent → discovers tools → CRUDs every resource type → spawns child agents → child agents are permission-constrained → the platform remains consistent. Without this verification, the "self-growing platform" claim is untested.

### 10.1 Full-loop test scenarios

Write and pass tests for each of these flows:

1. **Agent self-inventory**: An external brain calls `list_agents`, `list_visions`, `list_files`, `list_saved_views` and returns accurate counts matching the actual store state.
2. **Agent creates all resource types**: An external brain with full permissions calls `create_vision`, `register_file`, `create_item`, `save_view`, `spawn_agent` in sequence. All succeed. The store reflects the new resources.
3. **Agent updates all resource types**: The same brain calls `update_vision`, `update_file`, `update_item`, `update_tool` on the resources it created. All updates persist.
4. **Agent deletes all resource types**: The brain deletes the resources it created using `delete_vision`, `delete_file`, `delete_item`, `delete_saved_view`, `delete_agent`. The store no longer contains them.
5. **Permission boundary enforcement**: A brain with `can_manage_visions: True` but `can_manage_items: False` tries to call `create_item`. The call is rejected with a capability-denied error. The same brain successfully calls `create_vision`.
6. **Child agent permission inheritance**: A brain spawns a child agent with `can_manage_files: True, can_manage_agents: False`. The child cannot spawn further agents. The child can register files. The child-cannot-exceed-parent rule holds.
7. **Cross-brain consistency**: User switches from ReactAgent to external brain. External brain lists resources created by ReactAgent. Counts match. External brain creates a new item. User switches back to ReactAgent. ReactAgent lists the item created by the external brain. Data is shared, not brain-specific.
8. **Degraded state handling**: External brain connection drops mid-operation. The platform does not leave partial state. The operation either completes or rolls back. The platform reports the failure honestly.
9. **Audit trail completeness**: Every CRUD operation across scenarios 2-4 produces an audit log entry with: agent identity, operation type, resource type, resource ID, timestamp, success/failure.
10. **Tool discovery completeness**: External brain calls `GET /agent/tools`. The response includes all Phase 8 CRUD tools with correct JSON schemas. The brain can parse the schemas and construct valid tool calls without hardcoded knowledge of JuLia's internals.

### 10.2 Stress and edge cases

- Agent attempts to delete itself. Expected: rejected or handled gracefully.
- Agent attempts to spawn an agent with higher permissions than itself. Expected: rejected by child-cannot-exceed-parent.
- Agent calls `create_item` with missing required fields. Expected: validation error, not a crash.
- Two agents call `update_item` on the same item concurrently. Expected: one succeeds, no data corruption.
- Agent creates 100 items in a loop. Expected: all 100 persist, no performance degradation that breaks the agent's reasoning loop.

### 10.3 Documentation verification

- Every agent-callable tool is documented in the API spec.
- The tool schemas in `GET /agent/tools` match the actual parameter contracts.
- The external connector protocol docs from Phase 6 are still accurate after Phases 7-9 changes.
- The permission flag list in docs matches the actual `CapabilityEnvelope`.

### Repository targets

- `dev/tests/test_self_crud_e2e.py` (new, comprehensive)
- `dev/tests/test_cross_brain_consistency.py` (new)
- `dev/tests/test_permission_matrix.py` (new)
- `extra/docs/` (update if discrepancies found)

### Exit criteria

- All 10 full-loop test scenarios pass.
- All 5 stress/edge-case scenarios pass.
- Documentation matches the actual runtime for tools, permissions, and protocols.
- A single external brain can complete the full create-read-update-delete cycle for every resource type in one session.
- The platform does not require any hardcoded knowledge of specific agents to function. A new agent type added through the registry can CRUD all resources if it has the permissions.

### Serial dependency

This phase starts only after Phase 8 and Phase 9 are both complete. It is the final verification gate.

---

## Execution Order

### Strictly serial foundation (Rounds 1-4)

- **Round 1**: Phase 0 (decision lock)
- **Round 2**: Phase 1 (adapter protocol cleanup)
- **Round 3**: Phase 2 (agent behavior correctness)
- **Round 4**: Phase 3 (persistence and settings consolidation)

### First parallel fork (Round 5)

After Phase 3 exit criteria are met:

- **Lane A**: Phase 4 (external connector protocol + reference adapter)
- **Lane B**: Phase 5 (frontend agent contract alignment)

These two lanes run in parallel. They do not edit the same contracts.

### First convergence (Round 6)

- **Phase 6**: Starts only after Phase 4 AND Phase 5 both meet exit criteria. Merges all lanes, runs end-to-end tests, freezes contracts, removes dead code.

### Serial extension (Round 7)

After Phase 6 exit criteria are met:

- **Phase 7**: Permission matrix granularity. Must complete and freeze before any new CRUD tools are wired.

### Second parallel fork (Round 8)

After Phase 7 exit criteria are met:

- **Lane C**: Phase 8 (resource CRUD completion — new tools wired to new permission flags)
- **Lane D**: Phase 9 (mandatory real external brain — adapter implementation does not depend on Phase 8 tools)

Phase 9 adapter implementation can proceed in parallel with Phase 8. However, Phase 9's tool-access integration tests that exercise Phase 8 CRUD tools must wait for Phase 8 to complete.

### Final convergence (Round 9)

- **Phase 10**: Starts only after Phase 8 AND Phase 9 both meet exit criteria. Full self-CRUD end-to-end verification.

### Summary

```
Round 1:  Phase 0 (serial)
Round 2:  Phase 1 (serial)
Round 3:  Phase 2 (serial)
Round 4:  Phase 3 (serial)
Round 5:  Phase 4 + Phase 5 (parallel)
Round 6:  Phase 6 (convergence)
Round 7:  Phase 7 (serial)
Round 8:  Phase 8 + Phase 9 (parallel)
Round 9:  Phase 10 (final convergence)
```

---

## Definition of Done

This plan is complete only when ALL of the following are true:

### Adapter integrity (Phases 0-3)

- Every adapter is labeled honestly. No pass-through is named after a product it does not represent.
- The adapter registry is the single resolution path. No hardcoded branching exists.
- The agent uses tools for data queries. It does not guess from context metadata.
- Agent persistence is consolidated into one surface with working settings resolution.

### External connectivity (Phases 4, 9)

- At least one real external brain (not a reference/demo adapter) exists and works through the connector protocol.
- The external brain can drive multi-step reasoning and call CRUD tools through JuLia.
- Brain switching works without state loss.

### Frontend alignment (Phase 5)

- Frontend agent types are generated from backend contracts.
- No frontend code references specific adapter names as hardcoded constants.

### Permission governance (Phase 7)

- `CapabilityEnvelope` has 11 flags with per-resource-type granularity.
- Child-cannot-exceed-parent enforcement covers all 11 flags.
- Each resource type has its own dedicated permission flag.
- CapabilityEnvelope is enforced uniformly at runtime, not just at definition time.

### Full resource CRUD (Phase 8)

- Every resource type (agents, tools, visions, files, items, views) has agent-callable create, read, update, and delete tools.
- Every mutating tool is gated by its correct permission flag.
- Read-only tools are accessible without mutation permissions.
- All tools appear in external agent tool discovery.

### Self-growth verification (Phase 10)

- All 10 end-to-end self-CRUD test scenarios pass.
- All stress and edge-case tests pass.
- A single external brain can complete the full CRUD cycle for every resource type in one session.
- The platform does not require hardcoded knowledge of specific agents. A new agent type added through the registry can CRUD all resources if it has the permissions.
- Documentation matches reality for all tools, permissions, protocols, and contracts.

---

## How to Execute It

This section is outside the plan itself. It tells you how to run the phases.

### Round structure

| Round | Phases | Mode | What must be stable before starting |
|-------|--------|------|-------------------------------------|
| 1 | Phase 0 | Serial | Nothing — this is the starting point |
| 2 | Phase 1 | Serial | Phase 0 decisions locked |
| 3 | Phase 2 | Serial | Phase 1 adapter protocol frozen |
| 4 | Phase 3 | Serial | Phase 2 behavior fixes complete |
| 5 | Phase 4 + Phase 5 | Parallel | Phase 3 persistence and boundary hardened |
| 6 | Phase 6 | Serial (convergence) | Phase 4 AND Phase 5 complete |
| 7 | Phase 7 | Serial | Phase 6 contracts frozen |
| 8 | Phase 8 + Phase 9 | Parallel | Phase 7 permission flags frozen |
| 9 | Phase 10 | Serial (final convergence) | Phase 8 AND Phase 9 complete |

### Model recommendations per phase

| Phase | Type of work | Recommended model |
|-------|-------------|-------------------|
| Phase 0 | Decision documentation | Any model (text-only) |
| Phase 1 | Backend contracts, Python | Backend/general model |
| Phase 2 | Backend agent behavior, Python | Backend/general model |
| Phase 3 | Backend persistence, Python | Backend/general model |
| Phase 4 | Backend API, Python | Backend/general model |
| Phase 5 | Frontend TypeScript, React UI | **Frontend model** |
| Phase 6 | Full-stack testing and cleanup | Backend/general model |
| Phase 7 | Backend contracts, Python | Backend/general model |
| Phase 8 | Backend tool handlers, Python | Backend/general model |
| Phase 9 | Backend integration, Python | Backend/general model |
| Phase 10 | Full-stack testing | Backend/general model |

### Key rules

- Never start a round until the previous round's exit criteria are fully met.
- Parallel lanes within a round do not edit the same contracts or interfaces.
- If a parallel lane discovers it needs a contract change, stop and resolve it before continuing.
- Phase 5 (frontend) is the only phase that should use a frontend-specialized model.
- Phases 7-10 extend the platform. They must not break anything frozen in Phase 6.
