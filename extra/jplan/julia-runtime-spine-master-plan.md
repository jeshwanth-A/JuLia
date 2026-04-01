# JuLia Runtime Spine Master Plan

Status: Proposed
Owner: JuLia core team
Mode: Use actual repo truth as the source of authority, keep the good runtime pieces, and reorder ownership so one runtime spine owns the turn.
Historical inputs:
- `JuLia/extra/reports/julia5.4master.md`
- `JuLia/extra/reports/julia-gpt54-master-planning-prompt.md`
- `C:/Users/jeshw/Downloads/dev/plany.md`
- `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md`
- `JuLia/extra/jplan/julia-agentic-behavior-repair-plan.md`

Active source of truth for this track:

- This file is the active source of truth for runtime-spine repair and integration from the current repository state.
- Earlier `extra/jplan/` files remain useful historical inputs, but they do not override the actual code now present in `JuLia/`.

## Progress Board

- `1/8 phases complete`
- No phase counts as complete until its exit criteria and freeze gate are satisfied.

## Score Board

- Current score: `60/100`
- Target final score: `95/100`
- Planned score change by phase:
  - `Phase 0` `+4` -> `64/100`
  - `Phase 1` `+6` -> `70/100`
  - `Phase 2` `+8` -> `78/100`
  - `Phase 3` `+6` -> `84/100`
  - `Phase 4` `+4` -> `88/100`
  - `Phase 5` `+3` -> `91/100`
  - `Phase 6` `+2` -> `93/100`
  - `Phase 7` `+2` -> `95/100`

---

## Mission

Turn JuLia from a contract-rich workspace runtime wrapped around a ReAct-style loop into a capability-native runtime spine that owns the turn in the right order.

After this plan:

1. JuLia chooses the action class before broad model initiative.
2. Capability, scope, proposal state, task graph, and public-response composition sit above the reasoning model, not beside it.
3. Meaningful turns open a durable work anchor early instead of wrapping the result after the fact.
4. Interactive responses become the normal continuation and capture surface.
5. Follow-up turns reuse prior interaction state, work items, previews, and approved scope by default.
6. Parent-agent orchestration becomes governed graph execution with bounded child-agent envelopes.
7. Safe parallelism is preserved through locks and read-only classification, not through ad hoc tool batches.
8. Public output always passes through a clean response envelope and visibility firewall.
9. Store and marketplace concerns remain deferred for a later track.

---

## Out of Scope

- Store and marketplace integration beyond explicitly preserving current hard walls and deferring deeper design.
- Replacing JuLia's durable object model for files, visions, items, views, tools, and work items.
- Weakening destructive or external confirmation boundaries.
- Replacing the entire multi-brain system before the runtime spine is repaired.
- A broad visual redesign outside the interaction and continuation surfaces required by this track.

---

## Current Repo Truth That Drives This Plan

- `JuLia/agents/implementations/react/runtime_agent.py` still owns the live turn loop and remains model-led for most turns.
- `JuLia/dev/backend/services/agent_service.py` still wraps the result post hoc, calls `asdict(output)` unconditionally, and creates the work item late.
- `JuLia/system/contracts/response_interaction_v1.py` already defines a rich interaction canvas with typed blocks, state, actions, and rehydrate behavior.
- `JuLia/system/kernel/proposal_manager.py` already provides proposal locking and execution-scope inheritance.
- `JuLia/system/kernel/task_graph_service.py` already provides governed batching, child-agent envelopes, merge semantics, and parallel execution primitives.
- `JuLia/system/kernel/presentation_composer.py` already provides the correct public-response boundary, but it is not yet the mandatory last mile of the hot path.
- Current focused test signals already show drift between intended contracts and the hot path:
  - `AgentService() takes no arguments`
  - `asdict() should be called on dataclass instances`
  - `RouteCandidateRecord` export/import mismatch in the turn-intent path

---

## Locked Decisions For This Track

- Work items become the durable turn anchor early for any meaningful stateful or interactive turn.
- Child agents return observation refs and status by default; parent owns merge and final durable writes.
- Follow-up turns bind to the most recent active canvas/work item by default unless the user explicitly forks the work.
- Proposal locking is required when scope widens, when multiple mutable resources are involved, when child agents are introduced, when work is destructive or external, or when the user must choose among meaningful branches.
- `spawn_agent` remains available as an administrative/runtime-management surface, but ordinary delegation shifts to governed task-graph nodes.
- The UI uses one disciplined response-bar pattern for most turns, with bounded variants by task type instead of unconstrained composition.
- Public output must never expose raw planner trace, raw `thought`, or internal control-plane reminders.
- Store remains deferred for this track even if existing store code paths remain present in the repository.

---

## Non-Negotiable Invariants

- `ToolManager` remains the authority for execution truth, permission checks, confirmation policy, audit, and durable action logging.
- `ProposalManager` remains the authority for proposal selection and execution scope.
- `TaskGraphService` remains the authority for governed graph execution, merge semantics, and child-agent envelopes.
- `ResponseInteractionCanvas` remains the continuation substrate.
- `PresentationComposer` becomes the mandatory public boundary.
- Durable write claims require observation-backed truth and machine-readable records.
- Destructive and external confirmation stays explicit.
- Safe parallelism stays governed by read-only classification and lock conflict rules.

---

## Phase 0 - Runtime Spine Truth Freeze

Completion checkbox: [x]

Primary purpose:

Freeze the actual-repo truth, the target runtime spine, the locked design decisions, and the migration invariants before code changes begin.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Freeze this file as the active source of truth for the runtime-spine track.
- Write an ADR that locks the runtime-spine doctrine and clarifies that the source of truth is current code plus verified tests, not older partially landed plans.
- Freeze the canonical per-turn sequence:
  - observe request or continuation
  - rehydrate prior context
  - open work anchor
  - build capability and scope snapshot
  - resolve action class
  - decide interaction timing
  - create proposal/scope if needed
  - plan graph if needed
  - execute under governance
  - merge and persist
  - build interaction canvas
  - compose public envelope
- Freeze the action classes JuLia is allowed to choose among:
  - chat-only
  - inspect or inventory
  - first-party CRUD
  - executable tool
  - proposal-required
  - child-agent task
  - governed task graph
  - continuation-only state patch
- Freeze the locked answers for this track's open product questions:
  - early work-item anchor for meaningful turns
  - parent-owned merge and final writes
  - default continuation binding to active canvas/work item
  - proposal-lock threshold rules
  - `spawn_agent` repositioning
  - one disciplined response-bar pattern with bounded variants
- Freeze store as explicitly deferred.

Repository targets:

- `JuLia/extra/jplan/julia-runtime-spine-master-plan.md` (this file)
- `JuLia/extra/docs/adr/runtime-spine-doctrine-v1.md`

Exit criteria:

- The target runtime spine is written and approved.
- The action classes are frozen.
- The locked product decisions are frozen.
- The migration invariants are frozen.
- No implementation begins until this checkpoint is stable.

Serial dependency:

This phase is strictly serial and must finish before any implementation work.

---

## Phase 1 - Hot Path Contract And Service Drift Repair

Completion checkbox: [ ]

Primary purpose:

Repair the currently broken or drifting service and contract surfaces so the runtime-spine refactor lands on a stable baseline instead of on top of known breakage.

Recommended model: `gpt xhigh`

Concrete work:

- Refactor `AgentService` so dependency injection is explicit and compatible with the tests and service container.
- Replace unconditional `asdict(output)` behavior with output normalization that accepts either dataclass output or mapping output.
- Reconcile `AgentServicePort`, the concrete `AgentService`, backend routers, and generated frontend API expectations for:
  - interactions current/apply/continue
  - proposal current/lock
  - scope current
  - canonical query/response payloads
- Repair the `RouteCandidateRecord` export/import mismatch in the turn-intent path.
- Repair any missing service methods or router bindings needed for the currently generated frontend API surfaces.
- Make the focused interaction/task-graph tests collect and run on a clean baseline before deeper refactors begin.

Repository targets:

- `JuLia/dev/backend/services/agent_service.py`
- `JuLia/dev/backend/services/contracts.py`
- `JuLia/dev/backend/routers/agent.py`
- `JuLia/system/contracts/__init__.py`
- `JuLia/system/kernel/turn_intent_resolver.py`
- `JuLia/dev/tests/test_phase4_response_interaction_contract.py`
- `JuLia/dev/tests/test_phase5_behavior_regressions.py`
- `JuLia/dev/tests/test_phase6_task_graph_kernel.py`

Exit criteria:

- `AgentService` is injectable and test-compatible.
- Output normalization handles both dataclass and mapping outputs.
- The interaction/proposal/scope surfaces are aligned across backend service, router, and generated API expectations.
- The `RouteCandidateRecord` mismatch is repaired.
- The focused baseline tests collect cleanly and reach meaningful assertions.

Serial dependency:

This phase is strictly serial after Phase 0 and must be frozen before runtime-spine ownership changes begin.

---

## Phase 2 - Turn Orchestrator And Action Arbiter

Completion checkbox: [ ]

Primary purpose:

Install a kernel-owned turn orchestrator that chooses the action class before broad model initiative and demotes the ReAct loop from turn owner to bounded reasoning component.

Recommended model: `gpt xhigh`

Concrete work:

- Add a new kernel orchestrator, for example `system/kernel/turn_orchestrator.py`.
- Add an explicit action-arbiter layer that chooses among the frozen action classes before the normal LLM loop.
- Move the live hot path from `AgentService.query()` -> `runtime.agent_manager.respond(...)` to `AgentService.query()` -> orchestrator -> bounded runtime agent calls.
- Make the orchestrator open or attach the work item early for meaningful turns.
- Make the orchestrator build a capability and authority snapshot from:
  - effective capabilities
  - enabled tools
  - first-party CRUD surfaces
  - confirmation policy
  - current availability
  - inherited execution scope
- Demote `ReactAgent.respond()` so it no longer owns the overall turn sequence.
- Move deterministic inventory routing and other safe direct branches into the orchestrator where possible.

Repository targets:

- `JuLia/system/kernel/turn_orchestrator.py`
- `JuLia/dev/backend/services/agent_service.py`
- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/agents/runtime/agent_manager.py`
- `JuLia/agents/runtime/brain_bridge.py`

Exit criteria:

- The orchestrator owns the start of the turn.
- Action class selection happens before general model initiative.
- Work-item anchoring is early for meaningful turns.
- Simple inspect/CRUD/tool turns route through the orchestrator without depending on free-form model choice.
- `ReactAgent` is no longer the unquestioned top-level owner of the turn.

Serial dependency:

This phase is strictly serial after Phase 1 and must be frozen before canonical interaction and response cutover begins.

---

## Phase 3 - Canonical Interaction, Continuation, And Public Envelope

Completion checkbox: [ ]

Primary purpose:

Make canonical response interaction, continuation state, and public response composition the normal hot path instead of optional side channels or legacy text parsing.

Recommended model: `gpt xhigh`

Concrete work:

- Add canonical `response_interaction` flow to the runtime hot path for meaningful turns.
- Make continuation requests first-class state patches on the active work item/canvas instead of ordinary free-form prompts.
- Make `PresentationComposer` the mandatory last step for all public responses.
- Move raw `thought` and internal planner detail fully into the private runtime layer.
- Preserve a temporary compatibility shape for one transition cycle where needed, but stop using `CLARIFY`, `PROPOSE_TEST`, and `CUSTOM_TEST` as the primary continuation mechanism.
- Ensure `turn_id`, `work_item_id`, `work_item_ref`, `canvas_id`, `state`, and `rehydrate` are always coherent for canonical continuation.
- Align work-item storage and turn continuity so the latest response interaction and latest interaction state are rehydratable by default.

Repository targets:

- `JuLia/system/contracts/response_interaction_v1.py`
- `JuLia/system/contracts/response_envelope_v1.py`
- `JuLia/system/kernel/presentation_composer.py`
- `JuLia/system/kernel/turn_kernel.py`
- `JuLia/dev/backend/services/agent_service.py`
- `JuLia/agents/implementations/react/runtime_agent.py`

Exit criteria:

- Every meaningful turn can emit canonical interaction state.
- Public output always passes through the response envelope path.
- Follow-up continuation rehydrates state from the active work item/canvas by default.
- Raw `thought` is not part of public payloads.
- Legacy text-marker parsing is no longer the primary continuation path.

Serial dependency:

This phase is strictly serial after Phase 2 and must be frozen before proposal/scope and graph execution become the hot path.

---

## Phase 4 - Scope-Governed Execution Graph And Delegation

Completion checkbox: [ ]

Primary purpose:

Put proposal locking, execution scope, task-graph planning, child-agent delegation, and safe parallelism on the hot path before governed execution begins.

Recommended model: `gpt xhigh`

Concrete work:

- Integrate `ProposalManager` into the orchestrator before multi-step governed execution.
- Enforce the locked threshold rules for when proposal/scope is required.
- Refactor `TaskGraphService` so the graph is planned prospectively from action intent instead of primarily materialized retrospectively from raw steps.
- Keep the existing scheduler semantics for:
  - read-only batches
  - exclusive lock conflicts
  - governed parallel execution
- Make parent-owned graph execution the normal path for child delegation.
- Keep child-agent envelopes narrower than the parent scope and preserve the `observation_refs_only` contract.
- Reposition `spawn_agent` as an administrative/runtime-management surface while ordinary delegation shifts to task-graph nodes.
- Ensure parent-owned merge remains the only path to final durable updates and public response composition.

Repository targets:

- `JuLia/system/kernel/proposal_manager.py`
- `JuLia/system/kernel/task_graph_service.py`
- `JuLia/system/kernel/scheduler.py`
- `JuLia/system/kernel/turn_orchestrator.py`
- `JuLia/tools/runtime/tool_manager.py`
- `JuLia/agents/runtime/brain_bridge.py`

Exit criteria:

- Proposal locking and execution scope are hot-path gates for governed multi-step work.
- Task graphs are planned before execution for governed multi-step turns.
- Child-agent delegation uses graph nodes and derived child scope.
- Out-of-scope tools and agents are blocked before execution.
- Parallel reads and non-conflicting governed execution run under scheduler control, not ad hoc tool batches.

Serial dependency:

This phase is strictly serial after Phase 3 and must be fully completed and frozen before any parallel lanes begin.

---

## Phase 5 - Frontend Interaction And Continuation Lane

Completion checkbox: [ ]

Primary purpose:

Render the canonical interaction, continuation, proposal, and preview surfaces in the UI so the frontend matches the repaired runtime spine instead of flattening it back into prose.

Recommended model: `3.1`

Concrete work:

- Expand `ResponseInteractionView` so it supports the canonical block set JuLia already defines or is freezing for this track, including:
  - `choice_group`
  - `toggle`
  - `config_form`
  - `model_preview`
  - `workspace_preview`
  - `artifact_preview`
  - `card`
  - `section`
  - `container`
- Bind follow-up submission to the most recent active canvas/work item by default unless the user explicitly forks the work.
- Render proposal/scope state and governed progress from canonical annotations instead of relying on raw internal step text.
- Keep one disciplined response-bar pattern for most turns, with bounded variants by task type.
- Remove frontend reliance on public raw `thought` or other internal leakage fields.
- Make prior artifacts, previews, and state patches usable as normal context for the next step.

Repository targets:

- `JuLia/dev/frontend/src/components/workspace/ResponseInteractionView.tsx`
- `JuLia/dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `JuLia/dev/frontend/src/components/workspace/MessageRenderer.tsx`
- `JuLia/dev/frontend/src/types/interaction.ts`
- `JuLia/dev/frontend/src/lib/api.ts`
- `JuLia/dev/frontend/src/lib/generated/`

Exit criteria:

- The frontend renders canonical interaction surfaces for the frozen block set.
- Users can continue work by steering the active canvas/work item instead of retyping the whole task.
- Proposal/scope and governed progress are visible through canonical surfaces.
- The frontend no longer depends on public raw `thought` to feel informative.

Parallel dependency:

This lane may run in parallel only after Phase 4 is fully completed and frozen.

---

## Phase 6 - Verification And Behavior Freeze Lane

Completion checkbox: [ ]

Primary purpose:

Lock the repaired runtime spine behind a focused verification pack so the repository cannot silently drift back into the old hot-path posture.

Recommended model: `gpt xhigh`

Concrete work:

- Repair and expand the focused regression suites for:
  - interaction round-trip and continuation
  - proposal and execution-scope inheritance
  - task-graph planning before execution
  - safe parallel reads and serialized conflicts
  - child-agent envelope enforcement
  - public/private payload firewall
  - output normalization for dataclass vs mapping agent outputs
  - route-candidate export and contract hygiene
- Add one end-to-end governed-turn golden path:
  - user asks for multi-option work
  - orchestrator opens the work item
  - interaction canvas returns preview and choices
  - user selects and continues
  - proposal/scope locks
  - graph executes
  - child results merge
  - public envelope composes
- Add compatibility tests for the temporary dual-shape period where legacy fields coexist with canonical envelope fields.
- Write updated verification notes and reports for the repaired runtime spine.

Repository targets:

- `JuLia/dev/tests/test_phase4_response_interaction_contract.py`
- `JuLia/dev/tests/test_phase5_behavior_regressions.py`
- `JuLia/dev/tests/test_phase6_task_graph_kernel.py`
- `JuLia/dev/tests/test_phase1_visibility_firewall.py`
- `JuLia/dev/tests/test_phase0_orchestration_regression.py`
- `JuLia/dev/scripts/verify.py`
- `JuLia/extra/reports/`

Exit criteria:

- The focused runtime-spine suites are green.
- The governed-turn golden path is green.
- Compatibility and canonical payload assertions both pass during the migration window.
- Verification notes exist and reflect the repaired runtime spine rather than the earlier plan assumptions.

Parallel dependency:

This lane may run in parallel only after Phase 4 is fully completed and frozen.

---

## Phase 7 - Integration Cutover And Legacy Removal

Completion checkbox: [ ]

Primary purpose:

Merge the backend/runtime and frontend lanes into one stable release checkpoint, cut over to the canonical runtime spine, and remove the old hot-path compatibility debt.

Recommended model: `gpt xhigh`

Concrete work:

- Switch the main product path to the canonical runtime-spine flow.
- Make `response_envelope` and canonical `response_interaction` the default consumed surfaces for the UI.
- Remove public reliance on raw step/thought compatibility fields.
- Remove legacy text-marker continuation as a hot-path dependency.
- Reduce `ReactAgent` to the bounded reasoning role intended by this track.
- Update the repo docs that describe the main user-visible behavior and response model.
- Run the full verification gate for the repaired runtime spine.

Repository targets:

- `JuLia/dev/backend/services/agent_service.py`
- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/system/kernel/turn_orchestrator.py`
- `JuLia/dev/frontend/src/components/workspace/`
- `JuLia/README.md`
- `JuLia/extra/reports/`

Exit criteria:

- Runtime, backend, frontend, and tests all agree on the canonical flow.
- The old hot-path compatibility debt is removed or formally reduced to a narrow migration shim.
- JuLia's main path now behaves like one runtime spine rather than a set of neighboring subsystems.
- The release checkpoint is stable enough to ship.

Serial dependency:

This phase is strictly serial after both parallel lanes are complete and frozen.

---

## How to execute it

- Strict serial order: `Phase 0 -> Phase 1 -> Phase 2 -> Phase 3 -> Phase 4`.
- Parallel lanes begin only after `Phase 4` is fully completed and frozen.
- Parallel lanes: `Phase 5` and `Phase 6` can run together.
- What must be stable before the parallel lanes start:
  - the runtime-spine doctrine and locked decisions
  - repaired service and contract baseline
  - orchestrator-owned turn start and action arbitration
  - canonical interaction/public-envelope hot path
  - hot-path proposal/scope enforcement
  - prospective task-graph planning and child delegation model
- `Phase 7` must wait until both `Phase 5` and `Phase 6` are complete and merged cleanly.
- Single model by phase:
  - `Phase 0` -> `opus(4.6 thinking)`
  - `Phase 1` -> `gpt xhigh`
  - `Phase 2` -> `gpt xhigh`
  - `Phase 3` -> `gpt xhigh`
  - `Phase 4` -> `gpt xhigh`
  - `Phase 5` -> `3.1`
  - `Phase 6` -> `gpt xhigh`
  - `Phase 7` -> `gpt xhigh`
