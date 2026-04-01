# JuLia Query Mode and Governed UI Reset Plan

Status: Proposed
Owner: JuLia core team
Mode: Default auto-proceed, optional manual preflight, minimal approval only when truly required

---

## Mission

Reset JuLia's query flow so normal conversation feels like talking to an agent, not filling out a control panel.

After this plan:

1. Normal prompts default to `You choose` mode, where JuLia proceeds with its own recommended route and settings.
2. JuLia asks only when it truly needs missing user-exclusive information or real approval.
3. Manual control exists as `I choose`, but it lives in the composer, not as a reply-body cockpit shown on normal turns.
4. Normal informational prompts do not escalate into governed tool-selection UI.
5. Internal nouns such as `scope` stop leaking into normal user-facing copy.
6. Approval and preflight UI becomes minimal, relevant, and singular instead of duplicated in the message stream.
7. The primary interaction actions become:
   - `Proceed with agent recommendations`
   - `Submit changes`
   - an optional persistent auto-proceed mode

---

## Product Decisions Locked

These decisions are frozen for implementation unless explicitly changed in a later ADR.

1. Default query mode is `You choose`.
2. Manual query mode is `I choose`.
3. Query mode control lives in the composer. Recommended UX: a compact toggle or segmented control near the input.
4. A persistent default may be stored in settings, but the per-query composer control is the canonical override.
5. `Route`, `Execution Settings`, `Next move`, `Response detail`, and similar agent-internal knobs must not appear on ordinary turns in default mode.
6. If the model needs missing facts, it should ask a focused question, not open a generic form.
7. If approval is truly required, the UI should show a minimal approval card, not a full governed cockpit.
8. `Scope` is an internal implementation term. It should not be the primary noun in user-facing UI.
9. A continuation or approval update must replace or update the active interaction surface, not create duplicate visible cards for the same work item.
10. Existing tool-routing and execution-mode settings may stay internal, but they must not be surfaced as per-turn reply-body forms unless the user explicitly entered manual mode.

---

## Current Failure Summary

### User-visible failures

1. Duplicate governed/preflight cards appear after interaction updates.
2. A normal prompt such as `tell me about cancer` escalates into a governed approval cockpit.
3. The UI asks the user to choose route and execution settings that should be agent-owned in default mode.
4. The product uses internal platform language such as `Review Governed Scope` for ordinary chat.
5. The user sees a mid-process form even when the desired product model is auto-proceed.

### Root causes by area

#### 1. Duplicate interaction rendering

- `dev/frontend/src/hooks/useAgent.ts`
  - `ingestResponseEnvelope()` appends a new assistant message for every follow-up envelope.
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
  - active canvas references are remembered, but old canvases remain in message history.
- `dev/frontend/src/components/workspace/MessageRenderer.tsx`
  - every `response_interaction_v1` annotation is rendered as a visible card.

Net result: continuation flows show the old card plus the new card.

#### 2. False governance on ordinary prompts

- `tools/runtime/tool_manager.py`
  - `get_route_candidates()` returns speculative multi-tool bundles by default.
- `system/kernel/turn_orchestrator.py`
  - governed action class selection can trigger from multiple selected tools.
- `system/kernel/proposal_manager.py`
  - governance requirement treats multiple candidate/proposed tools as approval-worthy by default.

Net result: ordinary prompts inherit speculative multi-tool governance even when the user did not ask for a governed workflow.

#### 3. Wrong interaction model

- `dev/backend/services/agent_service.py`
  - response-interaction building currently exposes route selectors, execution settings, and generic steering controls too broadly.
- `dev/frontend/src/components/workspace/ResponseInteractionView.tsx`
  - the generic canvas renderer is valid infrastructure, but the product is using it for the wrong turns.

Net result: the product shows a platform control surface when the user expected normal chat or a single focused question.

---

## Target UX Contract

### A. Default mode: `You choose`

This is the default for normal prompts.

Behavior:

1. JuLia reads the prompt and proceeds with its recommended route and settings automatically.
2. JuLia answers directly when it can.
3. JuLia asks one focused question when it lacks user-exclusive facts.
4. JuLia shows a minimal approval card only when there is a real boundary:
   - destructive action
   - external action
   - delegated child-agent action
   - real scope widening beyond existing approval

What must not appear by default:

- generic route selectors
- generic execution settings
- `next_move`
- `response_detail`
- `preserve_inferred_defaults`
- `Review Governed Scope`

### B. Manual mode: `I choose`

This mode is explicit and user-controlled.

Behavior:

1. The composer toggle switches the current query into manual preflight mode.
2. JuLia may show an editable preflight panel before execution.
3. The panel contains only relevant controls for the current turn.
4. The panel does not show a kitchen-sink control form.

Allowed manual controls when relevant:

- route choice, if there are multiple meaningful routes
- tool approval, if multiple tools are genuinely in play
- agent approval, if delegation is possible
- targeted configuration fields only when the turn actually requires them

Controls that should not be generic defaults even in manual mode:

- broad `response detail` dropdowns for ordinary tasks
- abstract `next move` steering unless the turn truly needs it

### C. Minimal approval card

This is the governed UI that survives in both modes when required.

Required characteristics:

1. Single active card per work item / canvas.
2. Primary action: `Proceed with agent recommendations`.
3. Secondary action: `Submit changes` only when the user changed something.
4. Optional persistent action: `Always proceed automatically` or `Set default to You choose`.
5. Copy uses human language such as:
   - `Needs approval`
   - `Confirm tools`
   - `Confirm external action`
6. Copy does not use `scope` as the headline noun.

---

## Scope

### In scope

- Query-mode product model and composer control.
- False-governance prevention for ordinary turns.
- Response-interaction simplification.
- Approval-card deduplication and active-card replacement.
- User-facing copy cleanup for governed/preflight surfaces.
- Regression tests for default auto-proceed versus manual preflight.

### Out of scope

- Replacing the full response-interaction schema.
- Rebuilding the entire task-graph system.
- Replacing execution-mode internals if they still work as internal routing preferences.
- Broad design refresh unrelated to query flow and governed UI.

---

## Phase 0 - Contract Freeze and Delete List

Completion checkbox: [ ]

Primary purpose:

Freeze the intended product contract before implementation removes the wrong surfaces.

Concrete work:

- Freeze the two query modes:
  - `You choose`
  - `I choose`
- Freeze the default as `You choose`.
- Freeze the composer as the canonical location of the mode control.
- Freeze that reply-body control panels are not the default interaction model.
- Freeze the delete list for ordinary turns:
  - `Review Governed Scope`
  - route picker by default
  - execution settings by default
  - `next_move`
  - `response_detail`
  - generic recommendation fill bars
- Freeze the action labels:
  - `Proceed with agent recommendations`
  - `Submit changes`
- Freeze the user-facing copy rule: internal `scope` language stays internal.

Repository targets:

- `extra/jplan/julia-query-mode-and-governed-ui-reset-plan.md` (this file)
- optional ADR under `extra/docs/adr/`

Exit criteria:

- The 10 product decisions above are accepted.
- The delete list is frozen before UI work begins.

---

## Phase 1 - Stop False Governance on Ordinary Turns

Completion checkbox: [ ]

Primary purpose:

Prevent normal prompts from escalating into governed approval UI because of speculative multi-tool route bundles.

Concrete work:

- Audit `tools/runtime/tool_manager.py:get_route_candidates()`.
- Stop treating speculative route-candidate tool bundles as if they were already approved or selected execution plans.
- Ensure ordinary retrieval, informational, and meta turns do not become governed just because a candidate route contains several tools.
- Make governance evaluation depend on actual intended execution, not candidate bundle count alone.
- Keep real governance triggers intact:
  - destructive actions
  - external actions
  - delegated agent work
  - real explicit scope widening
  - explicit manual preflight mode when chosen by the user
- Ensure prompts such as:
  - `tell me about cancer`
  - `what can you do`
  - `explain this file`
  remain chat/retrieval unless a real approval boundary exists.

Repository targets:

- `tools/runtime/tool_manager.py`
- `system/kernel/turn_orchestrator.py`
- `system/kernel/proposal_manager.py`

Exit criteria:

- Ordinary informational turns do not open governed approval cards.
- Governance is triggered only by real boundaries, not speculative candidate sets.

---

## Phase 2 - Query Mode Model and Composer Control

Completion checkbox: [ ]

Primary purpose:

Introduce the product-level `You choose / I choose` mode where the user actually expects it: the composer.

Concrete work:

- Add a canonical query-mode enum. Recommended values:
  - `agent_choose`
  - `user_choose`
- Store the default query mode in settings. Recommended key:
  - `plugin.loop.query_mode`
- Add a compact composer-level mode control in `AgentChatPanel`.
- Ensure per-query overrides are sent in query context from the composer.
- Ensure settings still provide a persistent default, but the composer override wins for the active query.
- If desired, expose a simple persistent convenience control:
  - `Always proceed automatically`
  mapped to default `agent_choose`.

Repository targets:

- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- any settings read/write helpers that already own execution preferences
- backend query-context plumbing that receives composer context

Exit criteria:

- The user can switch between `You choose` and `I choose` before sending a query.
- Default mode persists in settings.
- The backend receives query-mode context reliably.

---

## Phase 3 - Replace Reply-Body Cockpit with the Right Surface

Completion checkbox: [ ]

Primary purpose:

Stop treating every `response_interaction_v1` payload as a normal chat annotation to render inline in the message body.

Recommended architecture:

1. Keep the canonical response-interaction contract.
2. Stop rendering it as an ordinary historical message card by default.
3. Maintain one active interaction surface keyed by session + work item or canvas.
4. Render that active surface near the composer or as a composer-adjacent panel.

Concrete work:

- Introduce an active interaction state holder in the frontend.
- When a response envelope arrives for the same work item / canvas lineage, update the active surface instead of appending another visible governed card.
- Distinguish between:
  - historical assistant text message
  - active interaction surface
- Keep message history honest, but prevent duplicate visible control panels.
- Ensure `selection_state` cards and `response_interaction` cards do not both render for the same approval episode.

Repository targets:

- `dev/frontend/src/hooks/useAgent.ts`
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/MessageRenderer.tsx`

Exit criteria:

- One work item can produce at most one active visible approval/preflight surface at a time.
- Continuations update the active surface instead of duplicating it.

---

## Phase 4 - Simplify the Interaction Surface by Mode

Completion checkbox: [ ]

Primary purpose:

Make the response-interaction builder mode-aware and relevance-aware.

### 4.1 `You choose` behavior

Concrete work:

- In default mode, do not build generic route/settings forms.
- If there is no real approval boundary:
  - return direct answer or focused question only
- If there is a real approval boundary:
  - build a minimal approval card with agent recommendations preselected
- Show only the fields needed for the actual approval.

### 4.2 `I choose` behavior

Concrete work:

- Build a preflight surface only when the user explicitly selected manual mode.
- Include only relevant controls:
  - route choice when there are multiple meaningful routes
  - tool list only when tools are actually in play
  - agent list only when delegation is possible
  - targeted fields only when the current turn genuinely needs them
- Remove generic always-on controls such as:
  - `response_detail`
  - `next_move`
  - `preserve_inferred_defaults`
  unless the specific turn contract truly requires them

### 4.3 Button semantics

Concrete work:

- Primary button: `Proceed with agent recommendations`
- Secondary button: `Submit changes`
- Only show `Submit changes` when the user changed something relative to recommendations.
- Remove generic `Apply`, `Continue`, and similar low-signal labels where clearer action names exist.

Repository targets:

- `dev/backend/services/agent_service.py`
- `dev/frontend/src/components/workspace/ResponseInteractionView.tsx`

Exit criteria:

- Default mode no longer shows the generic governed cockpit.
- Manual mode shows only relevant editable controls.
- Button semantics match the product contract.

---

## Phase 5 - Copy and Terminology Cleanup

Completion checkbox: [ ]

Primary purpose:

Remove internal platform language from normal user-facing interaction.

Concrete work:

- Replace `Review Governed Scope` with copy such as:
  - `Needs approval`
  - `Confirm tools`
  - `Confirm external action`
  - `Confirm delegated work`
- Remove `scope` as a headline noun in normal UX.
- Keep explanatory copy short and situational.
- Ensure approval text explains the actual reason in plain language.
- Ensure normal help/capability answers stay direct and do not bounce the user back into vague receptionist copy.

Repository targets:

- `system/kernel/turn_orchestrator.py`
- `dev/backend/services/agent_service.py`
- `dev/frontend/src/components/workspace/ResponseInteractionView.tsx`
- any frontend copy constants involved in composer or approval surfaces

Exit criteria:

- User-facing approval copy is understandable without knowledge of internal architecture.
- Normal chat no longer uses internal boundary nouns unless strictly necessary.

---

## Phase 6 - Keep Existing Settings but Stop Surfacing Them Per Turn

Completion checkbox: [ ]

Primary purpose:

Preserve useful internal settings without forcing the user to fill them on every turn.

Concrete work:

- Keep execution-mode and internal routing preferences as settings if they are still valuable.
- Ensure those settings apply behind the scenes in `You choose` mode.
- Do not expose those settings as reply-body forms for every query.
- If the implementation needs temporary backward compatibility, hide deprecated per-turn fields behind manual mode only until cleanup is complete.

Repository targets:

- existing settings readers/writers in frontend and backend
- `AgentChatPanel.tsx`
- backend context plumbing

Exit criteria:

- Internal execution preferences still work.
- Per-turn reply-body settings no longer appear unless explicitly relevant.

---

## Phase 7 - Regression Tests and Acceptance Matrix

Completion checkbox: [ ]

Primary purpose:

Lock the new behavior so the product does not drift back into governed-cockpit mode.

### Required backend tests

- `what can you do` returns a direct capability answer without manual preflight.
- `tell me about cancer` does not enter governed approval unless a real external boundary is triggered and required.
- destructive requests still require approval.
- external requests still require approval.
- delegated agent work still requires approval.
- `user_choose` mode can trigger a preflight surface when appropriate.
- `agent_choose` mode auto-proceeds with recommendations whenever safe.

### Required frontend tests

- continuation updates the active interaction surface instead of duplicating it.
- only one visible approval/preflight card exists per work item.
- `Proceed with agent recommendations` appears as the primary action.
- `Submit changes` appears only when the user changed something.
- manual mode control in the composer updates outbound query context.
- default mode does not show route/execution controls for normal queries.

### Repository targets

- `dev/tests/test_phase2_turn_orchestrator.py`
- `dev/tests/test_phase4_response_interaction_contract.py`
- `dev/tests/test_phase5_behavior_regressions.py`
- `dev/tests/test_phase6_task_graph_kernel.py`
- `dev/frontend/src/components/workspace/AgentChatPanel.test.tsx`
- `dev/frontend/src/components/workspace/ResponseInteractionView.test.tsx`

Exit criteria:

- The acceptance scenarios above are covered.
- The duplication bug is locked by tests.
- Ordinary prompts no longer regress into governed cockpit mode.

---

## Acceptance Scenarios

### Scenario 1 - Normal info question

User: `tell me about cancer`

Expected:

- JuLia answers directly.
- No governed approval card.
- No route selector.
- No execution settings form.

### Scenario 2 - Capability question

User: `what can you do`

Expected:

- JuLia answers capabilities directly.
- No `What do you want to work on?` loop.
- No governed approval UI.

### Scenario 3 - Missing required fact

User: `email this to the client`

Expected:

- JuLia asks the specific missing question or requests approval, depending on system policy.
- No generic route/settings cockpit.

### Scenario 4 - Real destructive boundary

User: `delete all archived files`

Expected:

- Minimal approval card.
- Primary button: `Proceed with agent recommendations`.
- If the user changes the recommended selection, `Submit changes` becomes available.

### Scenario 5 - Manual mode

User selects `I choose` and submits a multi-step task.

Expected:

- Preflight panel appears near the composer.
- Only relevant fields are shown.
- No duplicate cards after submit/continue.

---

## Recommended Implementation Order

Strict order:

1. Phase 0 - freeze decisions and delete list
2. Phase 1 - stop false governance
3. Phase 2 - add query mode and composer control
4. Phase 3 - fix active-surface architecture and deduplication
5. Phase 4 - simplify interaction building by mode
6. Phase 5 - copy cleanup
7. Phase 6 - hide legacy per-turn settings surfaces
8. Phase 7 - regressions and acceptance verification

Do not start by polishing the current `Review Governed Scope` UI. That would optimize the wrong product model.

---

## Final Principle

JuLia should not feel like a form generator that occasionally answers questions.

It should feel like an agent that:

1. usually decides and proceeds,
2. asks only when it truly needs the user,
3. requests approval only for real boundaries,
4. lets the user take the wheel explicitly through `I choose`,
5. keeps the control surface singular, minimal, and relevant.
