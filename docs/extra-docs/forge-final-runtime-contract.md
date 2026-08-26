# Forge Final Dev Build — Runtime Contract Architecture

Status: **Frozen**
Phase: 2 — Runtime Contract Architecture
Date: 2026-05-08
Author: Opus 4.6 (Architecture)
Authority: This document defines all schemas, payloads, migrations, and ownership boundaries. Backend, frontend, and tests implement from this single contract.
Depends on: Phase 1 doctrine (`extra/docs/forge-final-dev-doctrine.md`)

---

## 0. Contract scope

This document defines the **data shapes** that flow between frontend, backend, kernel, and agent layers. It does not define visual layout (Phase 3) or implementation details (Phase 5+). Every schema here is the authoritative specification.

---

## 1. Agent structure enum — `AgentStructureMode`

### 1.1 Final enum

```text
Schema name: agent_structure_mode_v1

Values:
  "single_agent"        — One owner agent directly owns the work
  "multi_agent"         — One owner dynamically allocates child agents
  "super_multi_agent"   — Recursive governed ownership
```

### 1.2 Backend constant

```python
# system/contracts/runtime_axes_v1.py (NEW)
AGENT_STRUCTURE_MODES = {"single_agent", "multi_agent", "super_multi_agent"}
DEFAULT_AGENT_STRUCTURE = "single_agent"
```

### 1.3 Frontend type

```typescript
// Replace existing TaskationMode
export type AgentStructureMode = "single_agent" | "multi_agent" | "super_multi_agent";
```

### 1.4 Internal alias: `taskation_mode`

The existing `taskation_mode` key in payloads, settings, and `forge_captured_turn_context_v1` continues to carry this value. Renaming the wire key is not required, but the **enum value set** must change to the three final values only.

### 1.5 Migration: `advanced_multi_agent`

```text
Migration rule:
  "advanced_multi_agent" → "multi_agent"
  "agent"                → "single_agent"   (alias — accept both)

Where to migrate:
  - persisted settings (settings.json)
  - session_overrides in stored context
  - any persisted forge_captured_turn_context_v1

Migration code location:
  - Backend: settings_registry_transform.py (add remap)
  - Frontend: normalizeTaskationMode() in agentChatHelpers.ts
  - Kernel: turn_orchestrator.py _normalize_taskation()

Migration behavior:
  - Silent remap, no user notification
  - Log migration at debug level
  - After remap, old values must not reappear
```

### 1.6 Backend taskation mode set

```python
# Replace existing _TASKATION_MODES = {"agent"}
# In: agent_service.py, turn_orchestrator.py
_TASKATION_MODES = {"single_agent", "multi_agent", "super_multi_agent"}

# Accept "agent" as alias for "single_agent" during migration
def _normalize_taskation(value: str) -> str:
    token = str(value or "").strip().lower()
    ALIASES = {"agent": "single_agent", "advanced_multi_agent": "multi_agent"}
    token = ALIASES.get(token, token)
    return token if token in _TASKATION_MODES else "single_agent"
```

---

## 2. Capability selection enum — `CapabilitySelection`

### 2.1 Final schema

```text
Schema name: capability_selection_v1

Type: Set[str] (multi-select, zero or more)

Values:
  "use_existing_tools"  — expose existing Forge/project tools
  "create_tools"        — expose governed tool creation/update/test/delete
  "use_store"           — expose store/package capability discovery and install
```

### 2.2 Wire format

```json
{
  "capability_selection": ["use_existing_tools", "create_tools"]
}
```

An empty array means text-only behavior (no tools exposed).

### 2.3 Backend constant

```python
CAPABILITY_SELECTION_VALUES = {"use_existing_tools", "create_tools", "use_store"}
DEFAULT_CAPABILITY_SELECTION = {"use_existing_tools", "create_tools"}
```

### 2.4 Frontend type

```typescript
export type CapabilityFlag = "use_existing_tools" | "create_tools" | "use_store";
export type CapabilitySelection = Set<CapabilityFlag>;
```

### 2.5 Migration from `execution_mode`

```text
Migration rule:
  "local_files"    → ["use_existing_tools"]
  "dynamic_both"   → ["use_existing_tools", "create_tools"]

Wire key change:
  Old: "execution_mode": "dynamic_both"
  New: "capability_selection": ["use_existing_tools", "create_tools"]

The old "execution_mode" key is accepted during migration and remapped.
After migration, "execution_mode" must not appear in new payloads.
```

### 2.6 Settings path migration

```text
Old: plugin.tools.execution_mode = "dynamic_both"
New: plugin.tools.capability_selection = ["use_existing_tools", "create_tools"]
```

### 2.7 Captured turn context update

The `forge_captured_turn_context_v1` schema adds `capability_selection` and deprecates `execution_mode`:

```json
{
  "schema": "forge_captured_turn_context_v1",
  "capability_selection": ["use_existing_tools", "create_tools"],
  "execution_mode": null
}
```

---

## 3. Continuation mode enum — `ContinuationMode`

### 3.1 Final enum

```text
Schema name: continuation_mode_v1

Values:
  "reply_once"           — single turn, single response
  "checkpoint"           — continue until natural checkpoint
  "until_blocked"        — continue until blocked
  "objective_complete"   — continue until objective met
  "nonstop"              — self-recursive governed loop
```

### 3.2 Backend constant

```python
CONTINUATION_MODES = {
    "reply_once", "checkpoint", "until_blocked",
    "objective_complete", "nonstop",
}
DEFAULT_CONTINUATION_MODE = "reply_once"
```

### 3.3 Frontend type

```typescript
export type ContinuationMode =
  | "reply_once"
  | "checkpoint"
  | "until_blocked"
  | "objective_complete"
  | "nonstop";
```

### 3.4 Wire key

```text
Key: "continuation_mode"
Location: session_overrides, forge_captured_turn_context_v1, turn payload
```

### 3.5 No migration needed

This is a new axis. Default is `"reply_once"`. No old values to migrate.

---

## 4. Control policy enum — `ControlPolicy`

### 4.1 Final enum

```text
Schema name: control_policy_v1

Values:
  "forge_chooses"   — Forge proceeds under governance
  "i_choose"        — Forge proposes, user decides
```

### 4.2 Migration from `query_mode`

```text
Migration rule:
  "forge_choose"  → "forge_chooses"   (add trailing 's')
  "user_choose"   → "i_choose"

Wire key change:
  Old: "query_mode": "forge_choose"
  New: "control_policy": "forge_chooses"

The old "query_mode" key is accepted during migration and remapped.
```

### 4.3 Backend constant

```python
CONTROL_POLICIES = {"forge_chooses", "i_choose"}
DEFAULT_CONTROL_POLICY = "forge_chooses"
```

### 4.4 Frontend type

```typescript
export type ControlPolicy = "forge_chooses" | "i_choose";
```

### 4.5 IRB mode alignment

The existing `forge_irb_v2.py` uses `IRB_MODES = {"forge_choose", "user_choose"}`. Update:

```python
IRB_MODES = {"forge_chooses", "i_choose"}

# _mode() migration:
def _mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    ALIASES = {
        "agent_choose": "forge_chooses",
        "forge_choose": "forge_chooses",
        "user_choose": "i_choose",
    }
    token = ALIASES.get(token, token)
    return token if token in IRB_MODES else "forge_chooses"
```

---

## 5. Response control schema updates

### 5.1 Schema identity

Internal schema name remains `forge_irb_v2`. No rename needed. User-facing surfaces must not display "IRB".

### 5.2 Always-present behavior

The response control surface is **always produced** by the backend when the turn has meaningful controls. There is no `show_irb` or `simple_message_mode` gate on whether to produce it.

```text
Removed settings keys (from user-facing surfaces):
  - plugin.loop.show_irb
  - plugin.loop.show_response_interaction_bar
  - plugin.loop.simple_message_mode

Backend behavior:
  - Always produce IRB payload when the turn has controls
  - Never suppress IRB based on simple_message_mode
  - simple_message_mode is removed from the turn payload
```

### 5.3 Extended block types

```python
IRB_BLOCK_TYPES = {
    "text",
    "resource",
    "choose",
    "toggle",
    "configuration",
    "tool_approval",
    "action_truth",        # NEW — calm summary + detail dropdown
    "continuation",        # NEW — continuation/nonstop controls
}
```

### 5.4 Extended action types

```python
IRB_ACTION_TYPES = {
    "apply_state",
    "fill_with_recommendations",
    "submit_and_continue",
    "continue",
    "open_resource",
    "approve_tools",
    "deny_tools",
    "pause",               # NEW
    "stop",                # NEW
    "retry",               # NEW
    "verify",              # NEW
    "start_nonstop",       # NEW
    "switch_agent_mode",   # NEW
    "configure",           # NEW
}
```

### 5.5 Extended resource kinds

```python
IRB_RESOURCE_KINDS = {"file", "tool", "runnable_file", "option"}
# "option" is NEW — represents a configuration/settings resource
```

### 5.6 Extended IRB statuses

```python
IRB_STATUSES = {
    "waiting", "filled", "submitted", "continued",
    "blocked", "paused", "nonstop_active",
}
```

---

## 6. Action truth record schema

### 6.1 Schema

```text
Schema name: action_truth_v1

{
  "schema": "action_truth_v1",
  "turn_id": str,
  "session_id": str,
  "project_id": str,
  "timestamp": str (ISO 8601),
  "states": [ActionTruthEntry],
  "summary": str,          # calm human-readable summary
  "detail": str | null     # technical detail (expandable)
}
```

### 6.2 ActionTruthEntry

```text
{
  "state": ActionTruthState,
  "description": str,
  "tool_id": str | null,
  "file_ref": str | null,
  "metadata": dict
}
```

### 6.3 ActionTruthState enum

```python
ACTION_TRUTH_STATES = {
    "planned",    # what the model intends to do
    "attempted",  # what was started
    "changed",    # what was actually modified
    "verified",   # what was confirmed correct
    "failed",     # what failed and why
    "blocked",    # what cannot proceed
    "next",       # what is planned next
}
```

### 6.4 Persistence

```text
Scope: project + session
Storage: alongside turn state records
Retention: durable — survives session close
Access: via response summary/detail dropdown, not a primary rail
```

### 6.5 Response envelope integration

The `ResponseEnvelope` gains an `action_truth` field:

```python
@dataclass(frozen=True)
class ResponseEnvelope:
    # ... existing fields ...
    action_truth: Optional[Dict[str, Any]] = None  # NEW
```

---

## 7. Nonstop run-state schema

### 7.1 Schema

```text
Schema name: nonstop_run_state_v1

{
  "schema": "nonstop_run_state_v1",
  "run_id": str,
  "project_id": str,
  "session_id": str,
  "status": NonstopStatus,
  "objective": str,
  "iteration": int,
  "max_iterations": int | null,
  "budget": NonstopBudget,
  "checkpoints": [NonstopCheckpoint],
  "last_action_truth": ActionTruthRecord | null,
  "next_intent": str,
  "continuation_state": dict,      # opaque state for next iteration
  "agent_structure": AgentStructureMode,
  "capability_selection": [str],
  "control_policy": ControlPolicy,
  "started_at": str,
  "updated_at": str,
  "paused_at": str | null,
  "stopped_at": str | null,
  "error": str | null
}
```

### 7.2 NonstopStatus enum

```python
NONSTOP_STATUSES = {
    "active",       # currently iterating
    "paused",       # user paused
    "stopped",      # user stopped
    "completed",    # objective reached
    "failed",       # unrecoverable error
    "budget_exhausted",
}
```

### 7.3 NonstopBudget

```text
{
  "max_iterations": int | null,
  "max_tokens": int | null,
  "max_cost_usd": float | null,
  "iterations_used": int,
  "tokens_used": int,
  "cost_used_usd": float
}
```

### 7.4 NonstopCheckpoint

```text
{
  "checkpoint_id": str,
  "iteration": int,
  "timestamp": str,
  "summary": str,
  "action_truth": ActionTruthRecord
}
```

### 7.5 Persistence

```text
Storage: project-scoped, keyed by run_id
Survives: session close, browser refresh
Recovery: on resume, read last checkpoint + continuation_state
```

---

## 8. Multi-agent run graph schema

### 8.1 Schema

```text
Schema name: multi_agent_run_graph_v1

{
  "schema": "multi_agent_run_graph_v1",
  "run_id": str,
  "project_id": str,
  "session_id": str,
  "owner_agent": AgentNode,
  "children": [AgentNode],
  "status": RunGraphStatus,
  "synthesis": str | null,
  "action_truth": ActionTruthRecord | null,
  "guild_preset": GuildPreset | null,
  "created_at": str,
  "updated_at": str
}
```

### 8.2 AgentNode

```text
{
  "agent_id": str,
  "role": "owner" | "child" | "reviewer",
  "task": str,
  "model_token": str,
  "status": "pending" | "active" | "complete" | "failed" | "blocked",
  "output": AgentOutput | null,
  "action_truth": ActionTruthRecord | null,
  "started_at": str | null,
  "finished_at": str | null
}
```

### 8.3 AgentOutput

```text
{
  "artifacts": [str],          # file refs, tool refs, etc.
  "patches": [str],
  "reports": [str],
  "verification_results": [str],
  "tool_outputs": [dict],
  "status_text": str,
  "blocked_reason": str | null,
  "noop_reasoning": str | null
}
```

### 8.4 GuildPreset

```text
{
  "heading": str,
  "default_model": str,
  "guidance": str | null
}
```

### 8.5 RunGraphStatus

```python
RUN_GRAPH_STATUSES = {
    "pending", "active", "synthesizing",
    "complete", "failed", "blocked",
}
```

---

## 9. Super Multi Agent command-governance schema

### 9.1 Schema

```text
Schema name: super_multi_agent_governance_v1

{
  "schema": "super_multi_agent_governance_v1",
  "run_id": str,
  "owner_agents": [OwnerAgentRecord],
  "commands": [CommandRecord],
  "conflicts": [ConflictRecord],
  "audit_log": [AuditEntry]
}
```

### 9.2 OwnerAgentRecord

```text
{
  "agent_id": str,
  "parent_agent_id": str | null,
  "authority_scope": AuthorityScope,
  "priority": int,
  "status": "active" | "paused" | "stopped" | "expired",
  "capability_envelope": [str],
  "budget": NonstopBudget | null
}
```

### 9.3 AuthorityScope

```text
{
  "allowed_tools": [str] | null,   # null = all
  "allowed_files": [str] | null,
  "allowed_child_count": int | null,
  "can_spawn_owners": bool,
  "max_depth": int | null
}
```

### 9.4 CommandRecord

```text
{
  "command_id": str,
  "issuer_agent_id": str,
  "target_agent_id": str | null,
  "action": str,
  "priority": int,
  "status": "pending" | "accepted" | "rejected" | "expired",
  "lease_expires_at": str | null,
  "issued_at": str,
  "resolved_at": str | null,
  "rejection_reason": str | null
}
```

### 9.5 ConflictRecord

```text
{
  "conflict_id": str,
  "command_ids": [str],
  "type": "resource_contention" | "authority_overlap" | "budget_exceeded",
  "resolution": "pending" | "auto_resolved" | "user_resolved" | "rejected",
  "detail": str
}
```

---

## 10. Captured turn context update

### 10.1 Final `forge_captured_turn_context_v1` shape

```json
{
  "schema": "forge_captured_turn_context_v1",
  "project_id": "str | null",
  "session_id": "str | null",
  "selected_model_token": "str",
  "work_mode": "build | plan",
  "agent_mode": "build | plan",
  "taskation_mode": "single_agent | multi_agent | super_multi_agent",
  "capability_selection": ["use_existing_tools", "create_tools"],
  "continuation_mode": "reply_once",
  "control_policy": "forge_chooses",
  "access_scope": "project | workspace",
  "memory_scope": "conversation | project | workspace",
  "selected_file_refs": [],
  "selected_tool_ids": [],
  "selected_program_refs": [],
  "active_work_item_id": "str | null",
  "irb_state": {},
  "nonstop_run_id": "str | null"
}
```

### 10.2 Removed fields

```text
Removed from captured turn context:
  - execution_mode          (replaced by capability_selection)
  - simple_message_mode     (removed entirely)
  - response_interaction_state  (consolidated into irb_state)
```

---

## 11. Settings schema migration

### 11.1 Settings path changes

| Old path | New path | Migration |
|---|---|---|
| `plugin.tools.execution_mode` | `plugin.tools.capability_selection` | Remap string → array |
| `plugin.loop.query_mode` | `plugin.loop.control_policy` | Remap values |
| `plugin.loop.simple_message_mode` | *(deleted)* | Drop silently |
| `plugin.loop.show_irb` | *(deleted)* | Drop silently |
| `plugin.loop.show_response_interaction_bar` | *(deleted)* | Drop silently |
| *(new)* | `plugin.loop.continuation_mode` | Default: `"reply_once"` |
| *(new)* | `plugin.loop.agent_structure` | Default: `"single_agent"` |

### 11.2 Migration location

```text
Primary: system/settings/settings_registry_transform.py
Secondary: system/settings/settings_registry.py (defaults)
           system/settings/settings_registry_defaults.py (defaults)
```

### 11.3 Migration order

```text
1. Read old value
2. Remap to new value
3. Write new key
4. Delete old key from active settings
5. Persist
```

---

## 12. API payload migration

### 12.1 Affected endpoints

| Endpoint | Direction | Change |
|---|---|---|
| `POST /api/agent/query` | Request | Accept both old and new keys |
| `GET /api/settings` | Response | Return new keys only |
| `PATCH /api/settings` | Request | Accept both, persist new |
| `POST /api/agent/tool` | Request | Accept both |
| Response envelope | Response | Add `action_truth` field |

### 12.2 Backward compatibility window

During Phase 5 migration:
- Backend accepts BOTH old and new keys
- Backend responds with NEW keys only
- Frontend sends NEW keys only after update
- After Phase 5 completes, old key acceptance can be narrowed

---

## 13. Frontend type migration checklist

| File | Change |
|---|---|
| `agentChatHelpers.ts` | Replace `TaskationMode` type, add `CapabilityFlag`, `ContinuationMode`, `ControlPolicy`. Remove `ExecutionMode`. Update `TASKATION_MODE_OPTIONS` to 3 items. Remove `EXECUTION_MODE_OPTIONS`. Add `CAPABILITY_SELECTION_OPTIONS`, `CONTINUATION_MODE_OPTIONS`, `CONTROL_POLICY_OPTIONS`. Update `buildJuLiaAgentContext()`. Remove `simpleMessageMode` param. |
| `useAgentChatController.ts` | Replace `executionMode` state with `capabilitySelection` (Set). Add `continuationMode` state. Rename `queryMode`→`controlPolicy`. Remove `simpleMessageMode`. |
| `QueryOptionsPanel.tsx` | Replace execution mode dropdown with capability multi-select. Add continuation mode selector. Rename query mode to control policy. Remove agent type 4th option. |
| `SettingsPanels.tsx` | Remove IRB toggle. Remove simple mode checkbox. Add continuation mode control. |
| `readWorkspacePreferences()` | Remove `showIrb` and `simpleMessageMode`. Response controls are always shown. |

---

## 14. Backend type migration checklist

| File | Change |
|---|---|
| `agent_service.py` | Expand `_TASKATION_MODES` to 3. Add capability_selection parsing. Add continuation_mode parsing. Rename query_mode→control_policy. Remove simple_message_mode gating of IRB. |
| `turn_orchestrator.py` | Expand `_TASKATION_MODES` to 3. Remove simple_message_mode logic. Always produce IRB. Add action_truth to turn payload. Add continuation_mode + control_policy. |
| `settings_registry.py` | Update defaults for new keys. |
| `settings_registry_defaults.py` | Update defaults for new keys. |
| `settings_registry_transform.py` | Add migration transforms for old→new. |
| `forge_irb_v2.py` | Update `IRB_MODES`, `IRB_BLOCK_TYPES`, `IRB_ACTION_TYPES`, `IRB_RESOURCE_KINDS`, `IRB_STATUSES`. |
| `response_envelope_v1.py` | Add `action_truth` field to `ResponseEnvelope`. |

---

## 15. New contract file

### 15.1 Location

```text
system/contracts/runtime_axes_v1.py (NEW)
```

### 15.2 Contents

All enum constants from this document:
- `AGENT_STRUCTURE_MODES`, `DEFAULT_AGENT_STRUCTURE`
- `CAPABILITY_SELECTION_VALUES`, `DEFAULT_CAPABILITY_SELECTION`
- `CONTINUATION_MODES`, `DEFAULT_CONTINUATION_MODE`
- `CONTROL_POLICIES`, `DEFAULT_CONTROL_POLICY`
- `ACTION_TRUTH_STATES`
- `NONSTOP_STATUSES`
- `RUN_GRAPH_STATUSES`
- Normalizer functions for each enum

### 15.3 Re-export

Add to `system/contracts/__init__.py` and `ORCHESTRATION_SCHEMA_NAMES_V1`.

---

## 16. Test matrix

### 16.1 Enum validation tests

| Test | Validates |
|---|---|
| `test_agent_structure_modes` | All 3 values accepted, `advanced_multi_agent` migrates to `multi_agent`, `agent` migrates to `single_agent`, unknown defaults to `single_agent` |
| `test_capability_selection` | All 3 flags accepted, empty set valid, `local_files` migrates, `dynamic_both` migrates |
| `test_continuation_modes` | All 5 values accepted, unknown defaults to `reply_once` |
| `test_control_policies` | Both values accepted, `forge_choose` migrates to `forge_chooses`, `user_choose` migrates to `i_choose` |
| `test_action_truth_states` | All 7 states accepted |
| `test_nonstop_statuses` | All 6 statuses accepted |

### 16.2 Migration tests

| Test | Validates |
|---|---|
| `test_settings_migration_execution_mode` | `local_files` → `["use_existing_tools"]`, `dynamic_both` → `["use_existing_tools", "create_tools"]` |
| `test_settings_migration_query_mode` | `forge_choose` → `forge_chooses`, `user_choose` → `i_choose` |
| `test_settings_migration_simple_message_mode` | Silently dropped, no crash |
| `test_settings_migration_show_irb` | Silently dropped, no crash |
| `test_settings_migration_taskation` | `advanced_multi_agent` → `multi_agent`, `agent` → `single_agent` |
| `test_captured_turn_context_new_shape` | New fields present, old fields absent |

### 16.3 Integration tests

| Test | Validates |
|---|---|
| `test_response_envelope_always_has_irb` | IRB payload produced regardless of old simple_message_mode |
| `test_response_envelope_action_truth` | action_truth field present when turn has meaningful actions |
| `test_nonstop_run_state_crud` | Create, read, update, pause, resume, stop |
| `test_multi_agent_graph_crud` | Create owner, spawn children, collect outputs, synthesize |
| `test_backward_compat_old_keys` | Old wire keys accepted during migration window |

---

## 17. Ownership boundaries

| Schema | Owned by | Consumed by |
|---|---|---|
| `agent_structure_mode_v1` | Kernel (turn_orchestrator) | Agent service, frontend, agent runtime |
| `capability_selection_v1` | Kernel | Agent service, tool manager, frontend |
| `continuation_mode_v1` | Kernel | Agent service, frontend |
| `control_policy_v1` | Kernel + IRB | Agent service, frontend |
| `action_truth_v1` | Kernel | Response envelope, frontend, persistence |
| `nonstop_run_state_v1` | Kernel | Agent service, frontend |
| `multi_agent_run_graph_v1` | Agent manager | Kernel, frontend |
| `super_multi_agent_governance_v1` | Agent manager | Kernel, frontend |
| `forge_irb_v2` (updated) | Kernel + agent | Frontend |
| `response_envelope_v1` (updated) | Kernel | Frontend |
| `forge_captured_turn_context_v1` (updated) | Frontend | Backend, kernel |

---

*End of runtime contract. This document is frozen. Implementation phases reference this contract alongside the Phase 1 doctrine.*
