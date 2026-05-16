# Forge Final-Dev Phase 24 Report - Super Multi Agent Runtime

Date: 2026-05-13
HEAD: `41864a4`
Status: Pass

## Goal

Build the backend/runtime minimum for Super Multi Agent recursive owner
orchestration from the frozen Phase 23 command-governance contract.

This phase implements runtime data, persistence, command governance, and tests.
It intentionally does not implement the Phase 25 workspace nested graph UI.

## What Changed

- `system/contracts/super_multi_agent_run_graph_v1.py`
  - Added typed `super_multi_agent_run_graph_v1` helpers for owner nodes,
    worker/reviewer nodes, authority scopes, commands, leases, conflicts,
    rejections, overrides, runtime limits, budget, synthesis, verification,
    response resources, and action truth.
- `dev/backend/services/super_multi_agent_service.py`
  - Added `SuperMultiAgentGovernanceService` / `SuperMultiAgentRunService` for
    graph creation, recursive owner spawning, command proposal/accept/reject,
    idempotency, subset-only authority inheritance, lease acquire/heartbeat/
    release/expiry, resource/tool conflict detection, overrides, pause/stop,
    retry/recover, verification, synthesis, and response payloads.
  - Worker/reviewer commands re-enter the normal governed Single Agent turn path
    with `super_multi_agent_*` context metadata instead of bypassing Forge
    runtime/tool/memory policy.
- `dev/backend/services/stores/super_multi_agent_store.py`
  - Added local/Supabase-compatible persistence for project/session-scoped Super
    graph records through `PersistenceService`.
- `dev/backend/services/agent_service.py`
  - Routes `taskation_mode=super_multi_agent` through the new Super runtime while
    keeping existing Multi Agent routing intact.
  - Suppresses parent-turn memory extraction for bounded Super child lanes.
- `system/kernel/turn_orchestrator.py`
  - Lets the existing graph-runner seam handle `multi_agent` and
    `super_multi_agent`, and carries `super_multi_agent_run_id` /
    `super_multi_agent_run_graph` into the public response envelope and turn
    outcome.
- `agents/implementations/react/types.py`
  - Added `super_multi_agent_*` child-lane metadata to `AgentContext`.
- `dev/tests/test_final_phase24_super_multi_agent_runtime.py`
  - Added Phase 24 governance coverage for recursive owner creation, authority
    inheritance, scope expansion rejection, idempotency, lease expiry, write
    conflicts, override audit, budget overcommit, Nonstop pause/stop propagation,
    parent synthesis, and AgentService routing.

## Gate Evidence

The new Phase 24 backend gate proves:

- Root owner can create a bounded sub-owner with an acyclic owner path and
  inherited depth.
- Child authority receives only subset capabilities, allowed tools, memory,
  access, resources, and budget.
- Commands that ask for broader authority are rejected with safe reasons and
  blocked action truth.
- Repeated idempotency keys return the existing command without duplicate ledger
  entries.
- Expired leases terminally expire their commands.
- Concurrent writes to the same resource reject lower-priority work and persist
  a command conflict.
- User pause/stop creates priority-100 command controls, revokes active leases,
  and appends override audit state.
- Budget overcommit prevents hidden continuation and preserves partial
  synthesis truth.
- Super + Nonstop graph metadata persists and pause propagation works.
- Recursive worker/reviewer lanes re-enter the normal governed Forge runtime.

## Verification Commands

```text
python -m pytest dev/tests/test_final_phase24_super_multi_agent_runtime.py -q
```

Result: `5 passed, 1 warning`.

```text
python -m pytest dev/tests/test_final_phase20_multi_agent_runtime.py dev/tests/test_final_phase22_multi_agent_gate.py dev/tests/test_final_phase24_super_multi_agent_runtime.py -q
```

Result: `11 passed, 1 warning`.

```text
python -m ruff check system/contracts/super_multi_agent_run_graph_v1.py dev/backend/services/stores/super_multi_agent_store.py dev/backend/services/super_multi_agent_service.py dev/tests/test_final_phase24_super_multi_agent_runtime.py dev/backend/services/agent_service.py system/kernel/turn_orchestrator.py agents/implementations/react/types.py dev/backend/services/persistence_service.py dev/backend/services/stores/_base.py dev/backend/services/stores/__init__.py system/contracts/__init__.py
```

Result: passed.

```text
python -m py_compile system/contracts/super_multi_agent_run_graph_v1.py dev/backend/services/stores/super_multi_agent_store.py dev/backend/services/super_multi_agent_service.py dev/tests/test_final_phase24_super_multi_agent_runtime.py dev/backend/services/agent_service.py system/kernel/turn_orchestrator.py agents/implementations/react/types.py dev/backend/services/persistence_service.py dev/backend/services/stores/_base.py dev/backend/services/stores/__init__.py system/contracts/__init__.py
```

Result: passed.

## Browser Proof

Browser proof is deferred to Phase 25 by plan boundary. Phase 24 changes backend
runtime and response-envelope data only; it does not implement the visible
recursive owner/command UI.

## Known Boundaries

- Phase 24 does not add the workspace nested graph visualization, command
  timeline, or manual command-resolution UI. That is Phase 25.
- The new Super service exposes enough response resources and graph data for the
  UI to render truthfully, but there are no new dedicated REST graph-management
  endpoints in this phase.
- Live provider/browser smokes were not run because this phase is covered by
  deterministic backend/runtime tests and does not change visible UI.
- The worktree remains heavily dirty from the planned final-dev sequence; this
  pass stayed scoped to Super runtime, persistence, turn routing, tests, report,
  plan handoff, and repo-truth updates.

## Next

Phase 25 - Super Multi Agent frontend implementation.
