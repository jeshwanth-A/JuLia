# Forge Final Dev Build - Phase 20 Report

Status: Pass
Date: 2026-05-12
Plan: `extra/docs/theplan.md`
Guide: `extra/docs/codeguideforplan.md`
Depends on: Phase 19 Multi Agent contract

## Phase Objective

Build the backend/runtime minimum for real Multi Agent orchestration from
`extra/docs/forge-multi-agent-runtime-contract.md`: one owner agent, dynamic
child allocation, child task envelopes, child model assignment, optional guild
preset reading, inspectable child outputs, parent synthesis,
reviewer/verification support, action truth per child and parent, and inherited
capability/continuation/memory/access/control scoping.

Phase 20 intentionally does not implement Phase 21 workspace graph UI or Super
Multi Agent recursive ownership.

## Files Changed

- `system/contracts/multi_agent_run_graph_v1.py`
- `system/contracts/__init__.py`
- `agents/implementations/react/types.py`
- `dev/backend/services/multi_agent_service.py`
- `dev/backend/services/stores/multi_agent_store.py`
- `dev/backend/services/stores/__init__.py`
- `dev/backend/services/stores/_base.py`
- `dev/backend/services/persistence_service.py`
- `dev/backend/services/contracts.py`
- `dev/backend/services/container.py`
- `dev/backend/services/agent_service.py`
- `system/kernel/turn_orchestrator.py`
- `dev/tests/test_final_phase20_multi_agent_runtime.py`
- `extra/reports/forge-final-phase-20-latest.md`
- `extra/docs/theplan.md`
- `GLANCE.md`
- `C:\Users\jeshw\.codex\automations\phases\memory.md`

## Implementation Summary

- Added typed `multi_agent_run_graph_v1` contract helpers for graph records,
  owner/child/reviewer nodes, guild presets, child task envelopes, child
  results, parent synthesis, runtime limits, budget, and normalization.
- Added `MultiAgentRunService` as the Forge-owned graph lifecycle boundary:
  create/list/get, dynamic allocation, child start/result recording, synthesis,
  verification summary, pause/stop/retry/recover helpers, and payload export.
- Added `MultiAgentStore` and wired it into `PersistenceService` local/Supabase
  fallback persistence as project/session/user-scoped graph records.
- Wired `AgentService` / `TurnOrchestrator` so `taskation_mode=multi_agent`
  invokes the graph runtime after normal governance/capability gates pass.
- Child work re-enters `AgentService.query` with `taskation_mode=single_agent`,
  inherited capability/continuation/memory/access/control scope, selected child
  model token, bounded selected tools, and `multi_agent_parent_run_id` /
  `multi_agent_child_task_id` metadata.
- Added `AgentContext` fields for child-run metadata and `multi_agent_spawn_depth`
  so children cannot silently become recursive owner agents in Multi Agent mode.
- Graph payloads now surface `multi_agent_run_id`, `multi_agent_run_graph`, graph
  action truth, response resources, and persisted turn outcome metadata.
- Child memory extraction is skipped until parent synthesis, matching the Phase
  19 memory rule that child outputs become durable memory candidates only after
  governed synthesis/extraction.

## Verification

- `python -m pytest dev/tests/test_final_phase20_multi_agent_runtime.py -q`
  - Result: passed (`3 passed, 1 warning`).
- `python -m pytest dev/tests/test_final_phase18_single_agent_gate.py dev/tests/test_final_phase16_nonstop_runtime.py -q`
  - Result: passed (`10 passed, 1 warning`).
- `python -m ruff check system/contracts/multi_agent_run_graph_v1.py dev/backend/services/multi_agent_service.py dev/backend/services/stores/multi_agent_store.py dev/backend/services/agent_service.py system/kernel/turn_orchestrator.py agents/implementations/react/types.py dev/backend/services/container.py dev/backend/services/contracts.py dev/backend/services/persistence_service.py dev/tests/test_final_phase20_multi_agent_runtime.py`
  - Result: passed.
- `python -m py_compile system/contracts/multi_agent_run_graph_v1.py dev/backend/services/multi_agent_service.py dev/backend/services/stores/multi_agent_store.py dev/backend/services/agent_service.py system/kernel/turn_orchestrator.py agents/implementations/react/types.py dev/backend/services/container.py dev/backend/services/contracts.py dev/backend/services/persistence_service.py dev/tests/test_final_phase20_multi_agent_runtime.py`
  - Result: passed.
- `git diff --check -- GLANCE.md extra/docs/theplan.md system/contracts/__init__.py dev/backend/services/agent_service.py dev/backend/services/container.py dev/backend/services/contracts.py dev/backend/services/persistence_service.py system/kernel/turn_orchestrator.py`
  - Result: no whitespace errors; Git printed LF-to-CRLF working-copy warnings for touched tracked files.
- `rg -n "[ \t]+$" system/contracts/multi_agent_run_graph_v1.py dev/backend/services/multi_agent_service.py dev/backend/services/stores/multi_agent_store.py dev/backend/services/stores/_base.py dev/backend/services/stores/__init__.py agents/implementations/react/types.py dev/tests/test_final_phase20_multi_agent_runtime.py extra/reports/forge-final-phase-20-latest.md`
  - Result: no trailing-whitespace matches.

## Acceptance Coverage

- Dynamic allocation: covered by owner allocator and fallback tests.
- Child model assignment: guild preset, owner-choice, and selected-default
  sources are persisted on child nodes.
- Guild preset hint: enabled preset guides heading/model without forcing all
  children.
- Scope inheritance: child envelopes inherit project/session/user, memory,
  access, capability, continuation, and control policy.
- Capability gating: children cannot receive or use capabilities outside the
  selected parent capabilities.
- Child result contract: complete, blocked, failed, reviewer, and textual report
  results are normalized into inspectable terminal records.
- Parent synthesis: accepted, failed, blocked, and unverified child truth is
  preserved instead of hidden.
- Reviewer child: reviewer output records concrete verification evidence and
  feeds graph verification/action truth.
- Budget limits: `max_children_total` truncates cleanly with
  `budget_exhausted` graph truth.
- Nonstop handoff: graphs persist `nonstop_run_id` and do not complete a
  Nonstop iteration outside the parent turn path.
- No recursion: children are forced to `single_agent` with `max_spawn_depth=1`
  and child metadata.

## Notes

- Browser proof is Phase 21 work because Phase 20 changes backend/runtime data
  and turn payloads, not the workspace graph UI.
- Super Multi Agent recursion, command leases, conflicts, and recursive owner
  agents remain Phase 23+ / Phase 24+ work.
- The existing worktree remains heavily dirty from prior planned work; this pass
  stayed scoped to Phase 20 runtime, tests, report, plan handoff, and `GLANCE.md`
  truth sync.

## Next Phase

Phase 21 - Multi Agent frontend implementation.
