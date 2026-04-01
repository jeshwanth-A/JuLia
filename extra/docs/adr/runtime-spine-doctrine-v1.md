# ADR: Runtime Spine Doctrine — v1

Status: **Frozen**
Date: 2026-03-29
Scope: Defines the canonical runtime-spine ownership model, the frozen per-turn sequence, the frozen action classes, the locked product decisions, the migration invariants, and the explicit store deferral for the runtime-spine repair track.

Master plan reference: `JuLia/extra/jplan/julia-runtime-spine-master-plan.md`
Companion doctrine: `JuLia/extra/docs/adr/julia-behavior-doctrine-v1.md`

---

## 1  Source of Truth

This ADR, together with `julia-runtime-spine-master-plan.md`, is the **active source of truth** for the runtime-spine repair track.

Earlier plan files in `extra/jplan/` (the sovereign-autonomy rebuild plan, the agentic-behavior repair plan, the GPT 5.4 master planning prompt, the `plany.md` generic-agent connection plan) remain useful historical inputs but **do not override** the actual code now present in `JuLia/` or the decisions frozen in this document.

The source of authority is:

1. **Current code** — what is actually committed and importable in the repository today.
2. **Verified tests** — tests that currently collect and reach meaningful assertions.
3. **This ADR and the master plan** — for target-state decisions and migration invariants.

Older partially landed plans are **not** authoritative when they conflict with repo truth.

---

## 2  Current Repo Truth (Verified 2026-03-29)

The following observations are verified against the current repository and drive every decision in this doctrine.

### 2.1  Turn Ownership

`agents/implementations/react/runtime_agent.py` → `ReactAgent.respond()` still owns the live turn loop. It is model-led for most turns: the ReAct loop chooses tools, composes the response, and returns an `AgentOutput` dataclass. Nothing above it arbitrates action class or builds a capability snapshot before the model runs.

### 2.2  Post-Hoc Result Wrapping

`dev/backend/services/agent_service.py` → `AgentService.query()`:

- Calls `runtime.agent_manager.respond(cleaned, agent_context)` and then `asdict(output)` unconditionally.
- Creates the work item **after** the agent finishes, not before the turn begins.
- Does not pass the result through `PresentationComposer` or any public-response boundary.

### 2.3  Rich Interaction Canvas (Already Defined)

`system/contracts/response_interaction_v1.py` already defines:

- `ResponseInteractionCanvas` — a typed, serializable canvas with blocks, actions, state, and rehydrate behavior.
- Typed block types: `choice_group`, `toggle`, `config_form`, `image`, `model_preview`, `video`, `workspace_preview`, `file_preview`, `artifact_preview`, `card`, `section`, `container`.
- Typed action types: `continue_with_selection`, `apply_default`, `apply_selection`.
- `ResponseBarView` for disciplined response-bar rendering.

This contract is **not yet on the hot path**. `AgentService.query()` does not emit or consume it.

### 2.4  Proposal and Execution Scope (Already Defined)

`system/kernel/proposal_manager.py` already provides:

- Proposal creation, locking, and lifecycle (`PROPOSE` → `USER_LOCKED` → `EXECUTING` → `COMPLETE`).
- Execution-scope inheritance across turns.
- Scope enforcement (allowed/denied tool IDs, agent IDs).

This is **not yet on the hot path**. `AgentService.query()` does not create or check proposals before execution.

### 2.5  Task Graph Planning and Governed Execution (Already Defined)

`system/kernel/task_graph_service.py` already provides:

- Graph creation, persistence, and retrieval.
- Child-agent envelope building with `observation_refs_only` output contract.
- Graph execution with scheduling (serial, parallel, mixed), batch building, and executor callbacks.
- Deterministic merge from observation refs.
- Node types: `INVENTORY`, `TOOL_CALL`, `AGENT_TASK`, `APPROVAL_WAIT`, `MERGE`, `WORK_ITEM_UPDATE`.
- Read-only classification and conflict policy (`shared` vs `exclusive`).

This is **not yet on the hot path**. Graphs are materialized retrospectively from raw steps, not planned prospectively before execution.

### 2.6  Presentation Composer and Visibility Firewall (Already Defined)

`system/kernel/presentation_composer.py` already provides:

- `compose_response_envelope()` — builds a `ResponseEnvelope` from raw agent output, sanitizing through the visibility firewall.
- `compose_from_output()` — coerces arbitrary agent output to envelope form.

`system/contracts/response_envelope_v1.py` enforces:

- Forbidden patterns in `public_text` (no `<system-reminder>`, no raw thought).
- Forbidden keys in the serialized payload.

This is **not yet the mandatory last mile**. `AgentService.query()` returns raw `asdict(output)` without passing through `PresentationComposer`.

### 2.7  Turn-Intent Resolution (Already Defined)

`system/kernel/turn_intent_resolver.py` already provides:

- Deterministic turn classification: `META`, `RETRIEVAL`, `OPERATIONAL`, `CREATIVE`, `DESTRUCTIVE`, `EXTERNAL`.
- Ambiguity detection, missing-user-fact identification, reversibility checks.
- Route candidate resolution from `ToolManager`.

This is **not yet on the hot path**. `ReactAgent.respond()` does not call the turn-intent resolver or use its classification before the model runs.

### 2.8  Known Drift and Breakage

- `AgentService()` takes no constructor arguments but depends on `get_runtime()` global state — not injectable for tests.
- `asdict(output)` is called unconditionally — will fail if `output` is not a proper dataclass instance.
- `RouteCandidateRecord` export/import mismatch: `turn_intent_resolver.py` imports it from `system.contracts`, but the contract module loads it from the legacy `system/contracts.py` bridge.

---

## 3  Frozen Per-Turn Sequence

The target runtime spine must execute the following canonical sequence for every turn. Each step is a discrete responsibility with a clear owner.

```
 1. OBSERVE REQUEST OR CONTINUATION
    ├─ Parse the incoming user message or continuation action.
    └─ Identify whether this is a new turn or a continuation of an active canvas/work item.

 2. REHYDRATE PRIOR CONTEXT
    ├─ Load the most recent active canvas, work item, and interaction state.
    └─ Bind continuation state as turn context when this is a follow-up.

 3. OPEN WORK ANCHOR
    ├─ For meaningful turns (not trivial chat-only): create or attach a work item early.
    └─ This is the durable anchor for all subsequent state, observations, and interaction.

 4. BUILD CAPABILITY AND SCOPE SNAPSHOT
    ├─ Effective capabilities (from agent definition, capability envelope).
    ├─ Enabled tools (from tool manager, tool-permission posture).
    ├─ First-party CRUD surfaces.
    ├─ Confirmation policy (from collaboration policy, turn class).
    ├─ Current availability (model health, network, tool health).
    └─ Inherited execution scope (from prior turn or proposal).

 5. RESOLVE ACTION CLASS
    ├─ Classify the turn deterministically using TurnIntentResolver.
    ├─ One of: chat-only, inspect/inventory, first-party CRUD, executable tool,
    │         proposal-required, child-agent task, governed task graph,
    │         continuation-only state patch.
    └─ Action class selection happens BEFORE the general LLM loop.

 6. DECIDE INTERACTION TIMING
    ├─ Should the response include interactive blocks?
    ├─ Should the agent proceed immediately or wait for user steering?
    └─ Driven by action class + confirmation policy + ambiguity level.

 7. CREATE PROPOSAL / SCOPE (if needed)
    ├─ When scope widens, multiple mutable resources are involved, child agents are
    │  introduced, work is destructive/external, or user must choose among branches.
    ├─ Lock approved tool IDs and agent IDs into an ExecutionScope.
    └─ Proposal lifecycle: PROPOSE → USER_LOCKED → EXECUTING → COMPLETE.

 8. PLAN GRAPH (if needed)
    ├─ For governed multi-step work: build a prospective TaskGraph BEFORE execution.
    ├─ Nodes represent individual tool calls, agent tasks, approvals, merges.
    └─ Scheduling policy (serial, parallel, mixed) is set before execution starts.

 9. EXECUTE UNDER GOVERNANCE
    ├─ For simple turns: direct tool or CRUD execution within scope.
    ├─ For governed turns: TaskGraphService.execute_graph() with scheduler control.
    ├─ Child agents return observation refs and status; parent owns execution.
    └─ ToolManager remains the authority for all tool execution truth.

10. MERGE AND PERSIST
    ├─ Parent-owned deterministic merge of observation refs.
    ├─ Durable writes require observation-backed truth.
    ├─ Update work item with execution results.
    └─ Record observations with proper completeness annotations.

11. BUILD INTERACTION CANVAS
    ├─ Construct ResponseInteractionCanvas with typed blocks and actions.
    ├─ Bind canvas to work item and turn for rehydration.
    ├─ Include response bar view for the disciplined UI pattern.
    └─ Continuation actions allow follow-up without re-specifying the whole task.

12. COMPOSE PUBLIC ENVELOPE
    ├─ PresentationComposer.compose_response_envelope() is the MANDATORY last step.
    ├─ VisibilityFirewall strips raw thought, internal planner detail, system reminders.
    ├─ ResponseEnvelope validates forbidden patterns and keys.
    └─ This is the ONLY shape that reaches the user.
```

---

## 4  Frozen Action Classes

JuLia's turn orchestrator must choose among exactly these action classes **before** broad model initiative. Each class has a defined entry condition and execution posture.

| Action Class | Entry Condition | Execution Posture |
|---|---|---|
| **chat-only** | Turn requires no tool execution, no state mutation, no artifact creation. Conversational replies, meta questions, small clarifications. | Direct LLM response. No work anchor required. No proposal. |
| **inspect / inventory** | Turn asks for existing workspace data (files, tools, agents, visions, work items, state). `TurnIntentResolver` classifies as `RETRIEVAL`. | Deterministic inventory tools. Read-only. No confirmation needed. Auto-approve. |
| **first-party CRUD** | Turn requests a create, read, update, or delete on a first-party JuLia object (file, vision, item, view, tool registration). | Direct CRUD execution within scope. Destructive CRUD requires confirmation. |
| **executable tool** | Turn requires one or more tool executions that are not simple CRUD. Single-step or bounded multi-step. | Execute tools under ToolManager authority. Confirmation per tool-permission posture. |
| **proposal-required** | Scope widens, multiple mutable resources, child agents introduced, destructive/external, or user must choose among branches. Proposal threshold rules apply (§5). | Create proposal. Wait for user lock. Execute under locked scope. |
| **child-agent task** | Turn delegates work to a child agent via governed task-graph node. | Parent builds child-agent envelope with narrowed scope. Child returns observation refs only. Parent owns merge and final writes. |
| **governed task graph** | Turn requires multiple coordinated steps that should be planned prospectively. | Build TaskGraph before execution. Execute under TaskGraphService with scheduler control. Parallel reads allowed. Exclusive locks for write conflicts. |
| **continuation-only state patch** | Turn is a follow-up that only updates interaction state on the active canvas/work item. No new tool execution required. | Apply state patch. Rehydrate canvas. Return updated interaction. |

---

## 5  Frozen Product Decisions

### 5.1  Early Work-Item Anchor

For any **meaningful** turn (anything beyond trivial chat-only), the work item is created or attached **early** — at step 3 of the per-turn sequence, not after the agent finishes. This makes the work item the durable anchor for all observations, interaction state, and continuation.

A turn is "meaningful" if any of the following hold:

- Action class is anything other than `chat-only`.
- The turn is a continuation of a prior work item.
- The turn will produce a durable artifact or state change.

### 5.2  Parent-Owned Merge and Final Writes

Child agents do not write durable state directly. They return observation refs and a status indicator. The parent is solely responsible for:

- Deterministic merge of child observation refs.
- Final durable writes (work-item updates, file writes, vision saves).
- Public response composition.

### 5.3  Default Continuation Binding

Follow-up turns bind to the **most recent active canvas/work item** by default. The user must explicitly fork work (e.g., by starting a clearly different task, or using a fork action) to break this binding. This means:

- Prior interaction state, previews, and artifacts are available as context.
- State patches from the prior turn carry forward.
- The agent does not start from scratch on each follow-up.

### 5.4  Proposal-Lock Threshold Rules

A proposal with scope locking is **required** when any of the following conditions hold:

1. Scope widens beyond what was approved for the current turn.
2. Multiple mutable resources are involved in a single turn.
3. Child agents are introduced for the first time in a session.
4. The work is destructive or involves external side effects.
5. The user must choose among meaningful branches (not just minor options).

A proposal is **not required** for:

- Single-step reversible tool execution.
- Read-only inventory queries.
- Chat-only turns.
- Continuation-only state patches.
- CRUD operations within an already-locked scope.

### 5.5  `spawn_agent` Repositioning

`spawn_agent` remains available as an **administrative/runtime-management surface** — it is the API for registering, updating, enabling, and disabling agent definitions.

For **ordinary task delegation**, the canonical path shifts to governed task-graph nodes. The orchestrator builds a child-agent envelope via `TaskGraphService.build_child_agent_envelope()` and executes it as a task-graph node rather than a raw agent spawn.

### 5.6  Disciplined Response-Bar Pattern

The UI uses **one disciplined response-bar pattern** for most turns:

- The response bar renders blocks from `ResponseInteractionCanvas`.
- Bounded block-type variants exist by task class (choice groups for branching, config forms for settings, previews for artifacts).
- The response bar is **not** an unconstrained composition canvas — it follows the frozen block types from `response_interaction_v1.py`.
- The response bar always binds to the active work item/canvas for continuation.

---

## 6  Non-Negotiable Migration Invariants

These invariants must hold throughout all phases. Violating any of them is a blocking issue.

| # | Invariant | Owner | Verification |
|---|-----------|-------|-------------|
| I1 | `ToolManager` remains the authority for execution truth, permission checks, confirmation policy, audit, and durable action logging. | `tools/runtime/tool_manager.py` | No tool execution bypasses ToolManager. |
| I2 | `ProposalManager` remains the authority for proposal selection and execution scope. | `system/kernel/proposal_manager.py` | No scope lock or enforcement bypasses ProposalManager. |
| I3 | `TaskGraphService` remains the authority for governed graph execution, merge semantics, and child-agent envelopes. | `system/kernel/task_graph_service.py` | No graph planning or execution bypasses TaskGraphService. |
| I4 | `ResponseInteractionCanvas` remains the continuation substrate. | `system/contracts/response_interaction_v1.py` | All interactive responses emit a canvas. |
| I5 | `PresentationComposer` becomes the **mandatory** public boundary. | `system/kernel/presentation_composer.py` | No public response bypasses PresentationComposer. |
| I6 | Durable write claims require observation-backed truth and machine-readable records. | Observation store, turn kernel | No durable write without a recorded observation. |
| I7 | Destructive and external confirmation stays explicit. | Confirmation policy, collaboration policy | `ask_before_irreversible=True` is never overridable. |
| I8 | Safe parallelism stays governed by read-only classification and lock conflict rules. | Scheduler, task graph service | No ad hoc tool batching bypasses the scheduler. |

---

## 7  Store Deferral

**Store and marketplace integration is explicitly deferred** for the runtime-spine track.

- Current store code paths (`system/store/`, marketplace-related contracts in `system/contracts.py`) remain present and untouched.
- No runtime-spine phase will modify, extend, or depend on store behavior.
- The hard walls between runtime-spine and store surfaces remain in place.
- A future track will address deeper store integration after the runtime spine is stable.

---

## 8  Relationship to Behavior Doctrine v1

`julia-behavior-doctrine-v1.md` (already frozen) defines:

- Product laws (Outcome-First, Infer Before Clarify, First Useful Move, Recovery Before Deflection, Human Answers Before Policy).
- Anti-laws (no capability menus, no storage-policy answers, no short-query-equals-vague, no tool-failure dead ends, no forced internal nouns).
- Turn taxonomy (meta, retrieval, operational, creative, destructive, external).
- Deterministic ladders.
- Control-plane data hygiene.
- Baseline default changes.

This runtime-spine doctrine **complements** the behavior doctrine:

- The behavior doctrine defines **what JuLia should do** from the user's perspective.
- This runtime-spine doctrine defines **how the runtime is structured** to achieve that behavior.
- The per-turn sequence (§3) is the runtime implementation of the behavior doctrine's turn taxonomy.
- The action classes (§4) are the runtime's decision vocabulary for the behavior doctrine's deterministic ladders.

---

## 9  Phase Dependencies

```
Phase 0 (this ADR)  ──►  Phase 1 (hot-path contract repair)
                            ──►  Phase 2 (turn orchestrator + action arbiter)
                                    ──►  Phase 3 (canonical interaction + public envelope)
                                            ──►  Phase 4 (scope-governed execution graph)
                                                    ──►  Phase 5 (frontend interaction)  ┐
                                                    ──►  Phase 6 (verification freeze)    ├──►  Phase 7 (cutover)
                                                                                          ┘
```

Strict serial: 0 → 1 → 2 → 3 → 4.
Parallel after 4: 5 ∥ 6.
Serial after parallel: 7.

No implementation work begins until this Phase 0 checkpoint is stable and approved.

---

*Document version: 1.0 — Phase 0 runtime-spine freeze*
