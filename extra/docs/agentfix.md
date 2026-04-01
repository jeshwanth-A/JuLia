# JuLia Orchestration Kernel Rebuild Plan

Status: Active canonical execution plan
Last updated: 2026-03-20
Canonical inputs:
- `work/docs/julia.md`
- `extra/docs/hopeofjulia.md`
- `extra/docs/julia-current-state-failure-report-2026-03-20.md`
- `extra/reports/whatagentprosaid.md`

## Progress Board

Verified phase completion: `10/10`

Latest verification snapshot (`2026-03-20`):
- `469` Python tests passed via `python -m pytest -q`
- `158` phase-focused orchestration tests passed
- `27` frontend tests passed via `npm run test`
- `python dev/scripts/export_openapi.py` passed
- `python dev/scripts/verify.py` passed
- `npm run lint -- --no-cache` passed with one existing `<img>` advisory in `ToolsTab.tsx`
- `npm run build` passed

- [x] Phase 0 - Freeze Contracts and Regression Truth
- [x] Phase 1 - Build the Visibility Firewall
- [x] Phase 2 - Introduce Turn Kernel and Dual-Write State
- [x] Phase 3 - Replace Unsafe Inventory Semantics and Add Intent and Referent Resolution
- [x] Phase 4 - Turn Tool and Agent Selection Into Enforced Backend Scope
- [x] Phase 5 - Build Proposal and Approval UI
- [x] Phase 6 - Add Task Graph Execution and Child-Agent Orchestration
- [x] Phase 7 - Converge Brain Adapters Onto the Kernel
- [x] Phase 8 - Full Verification and Legacy Cleanup
- [x] Phase 9 - Final UI Polish and Interaction Clarity

## Score Board

Current verified score: `88/100`
Target score after full execution: `88/100`

### Score progression

| Phase complete | Expected score |
| --- | ---: |
| Baseline before Phase 1 | 35 |
| After Phase 1 | 45 |
| After Phase 2 | 54 |
| After Phase 3 | 66 |
| After Phase 4 | 74 |
| After Phase 5 | 78 |
| After Phase 6 | 83 |
| After Phase 7 | 86 |
| After Phase 8 | 86 |
| After Phase 9 | 88 |

## Mission

Rebuild JuLia so it behaves like the platform described in the docs:

- JuLia owns state, truth, permissions, continuity, and execution.
- Brains propose work, but JuLia decides scope and executes.
- Follow-up turns reuse authoritative observations, not prose memory.
- Tool and agent selection are enforced runtime scopes, not prompt hints.
- Internal planner and control text can never leak into user-visible output.
- Multi-agent orchestration becomes a real supervised runtime, not a flat tool loop.

## Core Rule

Brains propose. JuLia scopes, records, executes, and presents.

If any implementation choice violates that rule, the implementation is wrong even if the prompt quality improves.

## Non-Negotiable Outcomes

This plan is complete only when all of these are true:

1. JuLia has a platform-owned Turn Kernel.
2. JuLia has platform-owned turn state and observation continuity across turns.
3. Inventory answers are exact, typed, and never based on silent partial subsets.
4. User tool selection is enforced by the executor.
5. Child-agent work runs through a task graph with governed scope.
6. Public response payloads cannot contain raw planner thought or `<system-reminder>` text.
7. `react`, `opencode`, and future brains can all drive the same orchestration kernel.

## Hard Anti-Goals

Do not spend this refactor on any of the following as primary fixes:

- adding more regexes to inventory routing
- adding more prompt text to explain selection behavior
- growing `_last_inventory_results` or similar adapter-local caches
- keeping `thought` fields in public payloads and hoping UI filtering is enough
- treating `_strip_system_reminders()` as the architectural fix
- patching `runtime_agent.py` forever without moving authority into JuLia

## Contracts Already Frozen In Phase 0

Phase 0 is treated as completed.

Frozen or approved-for-freeze outputs from Phase 0:
- `turn_state_v1`
- `observation_record_v1`
- `inventory_page_v1`
- `inventory_aggregate_v1`
- `proposal_selection_v1`
- `execution_scope_v1`
- `task_graph_v1`
- `response_envelope_v1`
- `public_step_summary_v1`

Still flexible after Phase 0:
- planner prompt text
- internal trace schema details
- merge heuristics
- scheduler heuristics
- adapter-specific prompting

## Target Module Map

### `system/contracts/`
- `turn_state_v1.py`
- `observation_record_v1.py`
- `inventory_page_v1.py`
- `inventory_aggregate_v1.py`
- `proposal_selection_v1.py`
- `execution_scope_v1.py`
- `task_graph_v1.py`
- `response_envelope_v1.py`
- `public_step_summary_v1.py`

### `system/kernel/`
- `turn_kernel.py`
- `intent_normalizer.py`
- `discourse_resolver.py`
- `inventory_query_service.py`
- `proposal_manager.py`
- `scheduler.py`
- `task_graph_service.py`
- `presentation_composer.py`
- `visibility_firewall.py`

### `system/storage/`
- `turn_state_store.py`
- `observation_store.py`
- `task_graph_store.py`
- `proposal_store.py`

### `tools/runtime/`
- `inventory_tools_v2.py` or equivalent contract layer
- `governed_executor.py`
- `tool_manager.py` compatibility layer and deprecation bridge

### `agents/runtime/`
- `brain_adapter.py`
- `brain_bridge.py` or equivalent adapter-facing kernel API

### Existing files to shrink or reroute
- `agents/implementations/react/runtime_agent.py`
- `dev/backend/services/agent_service.py`
- `dev/frontend/src/hooks/useAgent.ts`
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/engine/src/tool/read.ts`

## Phase Plan

## Phase 0 - Freeze Contracts and Regression Truth

Completion: `- [x] Phase 0 complete`

Status: completed
Model: `opus(4.6 thinking)`

Checkpoint:
Freeze the architecture floor and define the failure regressions.

Completed outputs:
- contract set defined for turn state, observations, inventory, proposal, scope, task graph, and response envelope
- failure-report regressions identified
- visibility tiers identified
- compatibility review identified for legacy inventory and response paths

Completed checkpoint:
Phase 0 is treated as done and is now the gate for all later work.

## Phase 1 - Build the Visibility Firewall

Completion: `- [x] Phase 1 complete`

Model: `gpt xhigh`
Depends on: `Phase 0`

Checkpoint:
Separate internal trace from public response and make leakage impossible by construction.

Scope:
- create `response_envelope_v1` as the only public response shape
- move planner trace, system reminders, debug text, and raw tool internals into non-public channels
- replace public `thought` exposure with safe public progress summaries
- stop renderable tool output from carrying raw `<system-reminder>` blocks
- update backend and frontend to use only public-safe fields

Main targets:
- `system/kernel/visibility_firewall.py`
- `system/kernel/presentation_composer.py`
- `agents/implementations/react/runtime_agent.py`
- `dev/backend/services/agent_service.py`
- `dev/frontend/src/hooks/useAgent.ts`
- `dev/engine/src/tool/read.ts`

Exit criteria:
- user-visible responses cannot contain raw planner text
- user-visible responses cannot contain `<system-reminder>` text
- UI no longer depends on raw `thought`
- leakage regressions pass

Execution:
- strictly serial

## Phase 2 - Introduce Turn Kernel and Dual-Write State

Completion: `- [x] Phase 2 complete`

Model: `gpt xhigh`
Depends on: `Phase 1`

Checkpoint:
Make JuLia own turn lifecycle and continuity without cutting over all behavior at once.

Scope:
- add `TurnKernel.start_turn()`, `update_turn()`, and `finish_turn()`
- persist `turn_state_v1` per session
- persist `observation_record_v1` references for each governed execution
- dual-write legacy step data and new authoritative turn state
- link turns to work items and action truth records

Main targets:
- `system/kernel/turn_kernel.py`
- `system/storage/turn_state_store.py`
- `system/storage/observation_store.py`
- `dev/backend/services/agent_service.py`
- adapter integration entrypoints

Exit criteria:
- every turn creates a `turn_state_v1` record
- every governed tool execution emits an observation record
- legacy path still works during migration
- turn continuity survives refresh and session reload through platform state, not adapter memory

Execution:
- strictly serial

## Phase 3 - Replace Unsafe Inventory Semantics and Add Intent and Referent Resolution

Completion: `- [x] Phase 3 complete`

Model: `gpt xhigh`
Depends on: `Phase 2`

Checkpoint:
Make read-only truth questions exact, typed, and deterministic.

Scope:
- replace ambiguous count-plus-partial inventory semantics
- add `list_*_v2` enumeration contracts with explicit completeness and cursor metadata
- add `summarize_*` aggregate contracts for counts and grouping
- add typed intent normalization and discourse resolution
- route inventory and follow-up questions through kernel services, not adapter regex heuristics
- resolve follow-up references through observation-backed inventory snapshots

Main targets:
- `system/kernel/intent_normalizer.py`
- `system/kernel/discourse_resolver.py`
- `system/kernel/inventory_query_service.py`
- `tools/runtime/tool_manager.py`
- inventory contract layer in `tools/runtime/`
- `agents/implementations/react/runtime_agent.py` inventory offload points

Exit criteria:
- inventory answers are consistent across wording variants
- no inventory answer can speak for a full set while holding a silent partial subset
- follow-up inventory reuse resolves through observation ledger and freshness rules
- old unsafe inventory behavior is deprecated or compatibility-wrapped with explicit partial markers

Execution:
- strictly serial

## Phase 4 - Turn Tool and Agent Selection Into Enforced Backend Scope

Completion: `- [x] Phase 4 complete`

Model: `gpt xhigh`
Depends on: `Phase 3`

Checkpoint:
Promote user selection from prompt hint to executor-enforced policy.

Scope:
- add `proposal_selection_v1` and `execution_scope_v1` backend support
- create proposal state machine support in the kernel
- enforce approved tool and agent IDs at executor time
- make `#tool` references seed selection proposals rather than merely influence prompts
- persist approvals so follow-up turns know what is in scope

Main targets:
- `system/kernel/proposal_manager.py`
- `system/contracts/proposal_selection_v1.py`
- `system/contracts/execution_scope_v1.py`
- governed executor in `tools/runtime/`
- backend proposal endpoints

Exit criteria:
- selected tools are enforced at runtime
- selected agents are enforced at runtime where applicable
- follow-up turns can inspect current approved scope
- prompt-only selection behavior is removed or clearly compatibility-only on the backend path

Execution:
- strictly serial

## Phase 5 - Build Proposal and Approval UI

Completion: `- [x] Phase 5 complete`

Model: `3.1`
Depends on: `Phase 4`

Checkpoint:
Expose tool and agent proposal flow clearly in the product UI.

Scope:
- add proposal and approval UX for tool and agent selection
- show locked execution scope in the chat and workspace UI
- make user-selected tools and approvals legible before execution starts
- render public-safe step and result summaries using the new response envelope

Main targets:
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/hooks/useAgent.ts`
- related frontend proposal and approval components

Exit criteria:
- user can review and lock tool selection in the UI
- UI reflects current approved scope
- frontend no longer relies on prompt-era assumptions for tool choice
- proposal and approval UX is stable against Phase 4 backend contracts

Execution:
- strictly serial

## Phase 6 - Add Task Graph Execution and Child-Agent Orchestration

Completion: `- [x] Phase 6 complete`

Model: `gpt xhigh`
Depends on: `Phase 5`

Checkpoint:
Replace the flat serial loop with a governed supervisor model.

Scope:
- add `task_graph_v1`
- introduce node types for inventory, tool call, agent task, approval wait, merge, and work item update
- add child-agent envelopes with narrowed scopes and explicit output contracts
- add conservative parallel scheduling for read-only and analysis nodes first
- add write locks or conflict policies for shared resources
- add deterministic merge nodes that consume observation references, not raw prompt text

Main targets:
- `system/contracts/task_graph_v1.py`
- `system/kernel/task_graph_service.py`
- `system/kernel/scheduler.py`
- child-agent executor modules
- agent manager integration points
- work item consolidation path

Exit criteria:
- JuLia can supervise multi-step work through task graph execution
- child-agent tasks run with constrained scope
- read-only parallel nodes are supported
- merged results update work items deterministically

Execution:
- strictly serial

## Phase 7 - Converge Brain Adapters Onto the Kernel

Completion: `- [x] Phase 7 complete`

Model: `gpt xhigh`
Depends on: `Phase 6`

Checkpoint:
Demote `runtime_agent.py` from control plane to adapter.

Scope:
- make `ReactAgent.respond()` call kernel services instead of owning orchestration
- remove adapter-local continuity caches and inventory logic
- converge `react`, `opencode`, and future brain adapters onto the same kernel boundary
- define a thin brain adapter contract: propose steps, decompose work, explain governed results

Main targets:
- `agents/runtime/brain_adapter.py`
- `agents/runtime/brain_bridge.py`
- `agents/implementations/react/runtime_agent.py`
- future adapter integration points for `opencode`

Exit criteria:
- React no longer owns authoritative continuity, selection policy, or inventory truth logic
- kernel services are the source of orchestration behavior
- additional brains can plug into the same platform-owned contract

Execution:
- strictly serial

## Phase 8 - Full Verification and Legacy Cleanup

Completion: `- [x] Phase 8 complete`

Model: `gpt xhigh`
Depends on: `Phase 7`

Checkpoint:
Remove unsafe legacy behavior and lock the new architecture in place.

Scope:
- remove or hard-deprecate unsafe old inventory semantics
- remove prompt-era caches and fallback logic that duplicate kernel-owned truth
- remove raw public thought paths
- expand full-stack tests and verification
- update docs and operational runbooks

Main targets:
- legacy cleanup across agent, runtime, backend, and frontend
- docs and runbooks
- full regression and integration suite

Exit criteria:
- end-to-end regression suite passes
- legacy unsafe logic is removed from the default path
- public payloads are stable and safe
- JuLia behaves as a platform-owned orchestrator rather than a prompt-owned loop

Execution:
- strictly serial

## Phase 9 - Final UI Polish and Interaction Clarity

Completion: `- [x] Phase 9 complete`

Model: `3.1`
Depends on: `Phase 8`

Checkpoint:
Polish the visible orchestration experience after the kernel and runtime are already stable.

Scope:
- improve proposal presentation clarity
- improve progress and result readability
- improve scope visibility and approval affordances
- polish copy, layout, and interaction clarity without changing backend contracts

Main targets:
- `dev/frontend/src/components/workspace/`
- other stable frontend UI surfaces that consume the final contracts

Exit criteria:
- frontend polish does not require contract or backend churn
- proposal and execution experience feels coherent and legible
- no architecture or API changes are introduced in this phase

Execution:
- strictly serial

## Parallelization Rule For This Plan

Recommended path: keep the root-fix plan fully serial from `Phase 1` through `Phase 9`.

Reason:
- the work changes system shape, runtime authority, storage truth, and public response semantics
- frontend work would churn if started before backend contracts are actually stable
- child-agent orchestration should not be built against moving state and scope contracts

Optional later optimization:
- only after `Phase 8` is complete, minor docs work and non-contract UI polish may run in parallel with final cosmetic cleanup
- this optimization is optional, not part of the main execution plan

## Definition of Done

This plan is complete only when all of these are true:

- turn continuity is platform-owned and durable
- observation reuse is platform-owned and durable
- inventory truth is exact and explicitly complete or partial
- user tool selection is enforced by executor scope
- child agents run through governed task graphs
- public payloads are safe by construction
- brain adapters are thin drivers over the same JuLia kernel
- JuLia feels like a workspace-native operator, not a chatbot with attached tools
