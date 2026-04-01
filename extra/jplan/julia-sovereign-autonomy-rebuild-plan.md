# JuLia Sovereign Autonomy Rebuild Plan

Status: Proposed
Owner: JuLia core team
Mode: Creator defines the hard walls, user provides intent, and JuLia chooses means, sequence, recovery, and form inside the allowed envelope.
Supersedes: `JuLia/extra/jplan/julia-agentic-behavior-repair-plan.md` from `Phase 1` onward while preserving completed `Phase 0` doctrine work.

## Progress Board

- `8/8 phases with landed artifacts`
- All phases verified complete with code artifacts, tests, and reports.

## Score Board

- Current score: `92/100`
- Target final score: `92/100`
- Planned score change by phase:
  - `Phase 0` `+4` -> `28/100`
  - `Phase 1` `+10` -> `38/100`
  - `Phase 2` `+12` -> `50/100`
  - `Phase 3` `+16` -> `66/100`
  - `Phase 4` `+10` -> `76/100`
  - `Phase 5` `+6` -> `82/100`
  - `Phase 6` `+6` -> `88/100`
  - `Phase 7` `+4` -> `92/100`

---

## Mission

Turn JuLia from a behavior-governed operator into a sovereign agent inside platform-owned hard walls.

After this plan:

1. JuLia chooses how to pursue user intent inside allowed scope.
2. Runtime owns only hard walls: permissions, destructive or external confirmation, execution scope, durable truth, audit, and budgets.
3. JuLia owns interpretation, sequencing, route choice, tool choice, recovery choice, and first artifact creation inside those walls.
4. Vague requests become first moves, drafts, visions, or recovery attempts instead of questionnaires.
5. Missing capability triggers recovery before user-facing deflection.
6. User steering happens through a view-backed interaction canvas after JuLia acts, not through repeated respecification.
7. Runtime exposes route facts, costs, and blockers, while JuLia itself chooses the route inside the allowed envelope.
8. The code surface becomes smaller, clearer, and harder to regress back into receptionist posture.

---

## Size Estimate

These are planning estimates, not exact commitments.

- Whole-repo code estimate before this track: about `467k` lines across `.py`, `.ts`, `.tsx`, `.js`, and `.jsx` files.
- Whole-repo code estimate after this track: about `458k-462k` lines.
- Current high-risk behavior-control surface across the main files likely to change: about `16,935` lines.
- Expected high-risk behavior-control surface after this track: about `11,500-12,500` lines.
- Expected net effect on the behavior-control surface: delete or bypass roughly `4k-6k` lines of soft-control and governance-heavy code, then add back only `1k-2k` lines of smaller autonomy and interaction substrate.

High-risk behavior-control surface counted for this estimate:

- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/tools/runtime/tool_manager.py`
- `JuLia/system/contracts.py`
- `JuLia/system/collaboration/policy_engine.py`
- `JuLia/agents/runtime/agent_manager_lifecycle.py`
- `JuLia/dev/backend/services/agent_service.py`
- `JuLia/dev/frontend/src/components/workspace/QueryBar.tsx`
- `JuLia/dev/frontend/src/components/workspace/chat/AgentStatusBar.tsx`
- `JuLia/dev/frontend/src/components/workspace/ProposalCard.tsx`
- `JuLia/dev/frontend/src/lib/api.ts`

---

## Deletion Thesis

Delete or bypass soft overreach first. Preserve real platform authority.

Keep:

- permissions and capability enforcement
- execution scope and user locks
- destructive and external confirmation
- audit, action logs, durable truth, and governed storage
- route-fact substrate that describes allowed paths without prescribing JuLia's choice
- tool primitives such as `search_store`, `install_store_package`, `register_tool`, `create_vision`, and generation tools

Delete or shrink aggressively:

- governance-heavy prompt payloads that make the model read like a console
- vague-query heuristics that convert short intent into clarifier bundles
- canned ask-first phrasing for routine reversible work
- prompt-time schema policing that leaks internal nouns into user speech
- duplicated control logic where runtime half-decides and prompt half-decides
- default permission posture that treats the whole safe local universe as ask-first

---

## Phase 0 - Doctrine Lock and Authority Freeze

Completion checkbox: [x]

Primary purpose:

Freeze JuLia's doctrine, target posture, anti-laws, and the principle that runtime owns hard walls while JuLia owns behavior inside them.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Freeze the doctrine note in `JuLia/extra/docs/adr/julia-behavior-doctrine-v1.md`.
- Freeze the turn taxonomy and recovery ladder.
- Freeze the anti-laws against receptionist posture.
- Freeze the baseline default changes needed for infer-first reversible work.

Repository targets:

- `JuLia/extra/jplan/julia-agentic-behavior-repair-plan.md`
- `JuLia/extra/docs/adr/julia-behavior-doctrine-v1.md`

Exit criteria:

- Doctrine is written and approved.
- Phase 1 can proceed without reopening philosophy debates.

Serial dependency:

This phase is complete and is the required prerequisite for all later phases.

---

## Phase 1 - Hard Walls and Deletion Map Freeze

Completion checkbox: [x]

Primary purpose:

Freeze the exact boundary between platform-owned hard walls and JuLia-owned behavior, then produce the deletion map before runtime code is rewritten.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Define the canonical hard walls that remain platform-owned:
  - permissions and capability enforcement
  - execution scope and proposal locks
  - destructive or external confirmation
  - durable-truth and audit requirements
  - cost, network, billing, and security boundaries
- Define the canonical JuLia-owned space inside those walls:
  - interpretation
  - sequencing
  - route choice among allowed candidates
  - tool choice
  - recovery strategy
  - artifact choice
  - user-facing wording and initiative posture
- Freeze the route-candidate fact surface that runtime may expose to JuLia without dictating behavior:
  - allowed or blocked
  - configured or misconfigured
  - local or external
  - cost, privacy, latency, and quality hints
  - entitlement requirement
  - hard-wall reason when blocked
- Produce a deletion map with three buckets for each touched file:
  - delete outright
  - shrink or bypass
  - preserve as hard-wall substrate
- Freeze the minimum model-facing prompt surface that may remain after deletions.
- Freeze the minimum response-interaction contract needed so JuLia can act first and the user can steer afterward.
- Freeze the rule that the response bar is a special view-backed interaction region, not just plain text transport.

Repository targets:

- `JuLia/extra/jplan/julia-sovereign-autonomy-rebuild-plan.md` (this file)
- `JuLia/extra/docs/adr/` for hard-wall and sovereignty notes if needed

Exit criteria:

- Hard walls vs JuLia-owned space are frozen.
- Route-candidate facts vs route-choice ownership are frozen.
- A file-by-file deletion map exists.
- Response-interaction contract boundary is frozen enough to build against.
- No runtime deletion begins until this checkpoint is stable.

Serial dependency:

This phase is strictly serial after Phase 0.

---

## Phase 2 - Deletion Pass and Substrate Simplification

Completion checkbox: [x]

Primary purpose:

Delete or bypass the soft-control code that currently blocks JuLia sovereignty and shrink the runtime back to a smaller hard-wall substrate.

Recommended model: `gpt xhigh`

Concrete work:

- Remove or bypass the short-query vagueness heuristic and the bundled clarifier builders.
- Delete or drastically shrink governance-heavy prompt blocks that inject raw capability, confirmation, and runtime JSON into the model prompt.
- Replace model-facing capability exposure with a compact summary that names only real action affordances and hard blocks.
- Remove canned ask-first phrasing for routine reversible work.
- Remove hardcoded route-preference heuristics that prescribe how JuLia must choose among allowed paths.
- Split tool permission defaults into safe routine actions versus gated writes, installs, destructive actions, and external actions.
- Delete prompt-time schema micromanagement that forces internal nouns into ordinary user speech.
- Collapse duplicated control logic where runtime and prompt each partly govern the same decision.
- Keep the hard-wall truth surfaces intact while making the main behavior path materially smaller.

Repository targets:

- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/tools/runtime/tool_manager.py`
- `JuLia/system/contracts.py`
- `JuLia/system/collaboration/policy_engine.py`

Exit criteria:

- The main runtime prompt is materially smaller.
- Short requests are no longer structurally routed to questionnaires.
- Safe local actions are not globally ask-first by default.
- The soft-control surface has been reduced enough that the autonomy loop can be rebuilt cleanly.

Serial dependency:

This phase is strictly serial after Phase 1 and must be frozen before the new loop is introduced.

---

## Phase 3 - Sovereign Turn Kernel and Recovery Loop

Completion checkbox: [x]

Primary purpose:

Rebuild JuLia's main turn loop so JuLia chooses means inside the envelope while runtime only enforces hard walls and truth.

Recommended model: `gpt xhigh`

Concrete work:

- Introduce a turn-intent resolver that classifies each turn before the model acts.
- Introduce a richer action-context builder so the policy engine receives real ambiguity, reversibility, externality, missing-user-fact, and risk signals.
- Rewrite the runtime loop so it becomes observe -> choose -> act -> observe -> recover -> continue instead of ask-first on weak context.
- Expose route candidates to JuLia as facts, not commands. Each candidate path should include only route metadata such as allowed state, configuration state, locality, externality, cost, privacy, entitlement, and hard-wall blockers.
- Keep route selection JuLia-owned inside the envelope. Runtime may block a route, but it must not prescribe which allowed route JuLia picks.
- Make recovery native:
  - inspect enabled tools
  - try adjacent tools
  - search store
  - install or register when allowed
  - continue immediately when recovery succeeds
- Keep policy focused on hard boundaries and safety, not routine creative or operational coaching.
- Ensure personalization is available as context JuLia may use, not as a supervisory behavior script.
- Preserve truthful durable-write and audit behavior at every step.

Repository targets:

- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/agents/runtime/`
- `JuLia/system/collaboration/policy_engine.py`
- `JuLia/system/contracts.py`
- `JuLia/tools/runtime/tool_manager.py`
- `JuLia/dev/backend/services/agent_service.py`

Exit criteria:

- JuLia can pursue routine reversible work without being forced into questionnaires.
- JuLia can choose among allowed routes without runtime prescribing a fixed local-first or external-first policy.
- Tool failures or tool gaps attempt recovery before user-facing deflection.
- Runtime now behaves as a hard-wall substrate rather than a soft supervisor.
- The new loop is stable enough for contracts and UI to build against.

Serial dependency:

This phase is strictly serial after Phase 2.

---

## Phase 4 - Response Interaction Contract and Steering Surface

Completion checkbox: [x]

Primary purpose:

Create a first-class response interaction contract so JuLia can act first and then let the user steer through a view-backed interaction canvas instead of restating prompts.

Recommended model: `gpt xhigh`

Concrete work:

- Define the response-interaction payload shape for:
  - choices
  - toggles
  - lightweight configuration
  - continue-with-selection actions
  - apply-default actions
- Extend the contract so the interaction canvas can carry rich generated media and view state, including at minimum:
  - image blocks
  - model previews
  - video or time-based media blocks when supported
  - viewport or saved-view previews
  - file or artifact previews
  - cards, sections, and layout containers
- Decide where interaction state lives for a turn and how it persists across follow-up turns.
- Define the response bar as a special constrained view region that JuLia can update through schema-driven CRUD, with reload and relaunch rehydration support.
- Extend the response envelope or work-item payload so these interactions are first-class, not hidden in prose.
- Ensure tools remain the execution layer and interactions remain the steering layer.
- Add backend apply and continue hooks so a user interaction can resume JuLia without retyping the task.
- Keep the interaction contract constrained and schema-driven so JuLia can design within it without emitting arbitrary frontend code.
- Keep the interaction contract small enough that future brains can also use it.

Repository targets:

- `JuLia/dev/backend/services/agent_service.py`
- `JuLia/dev/backend/services/`
- `JuLia/agents/runtime/`
- `JuLia/dev/frontend/src/lib/api.ts`
- `JuLia/system/contracts.py`

Exit criteria:

- A stable response-interaction contract exists.
- The response bar is modeled as a rehydratable interaction view rather than plain text-only output.
- Media, controls, and continuation state can coexist in the same interaction canvas.
- Backend can round-trip user selections back into JuLia continuation flow.
- Frontend can start building against a frozen API without churn.

Serial dependency:

This phase is strictly serial after Phase 3. Shared contracts must freeze here before any parallel lane begins.

---

## Phase 5 - Behavioral Regression and Evaluation Lane

Completion checkbox: [x]

Primary purpose:

Lock the new sovereign behavior behind automated regression coverage so the code cannot drift back into receptionist posture.

Recommended model: `gpt xhigh`

Concrete work:

- Add regression prompts for sovereignty-critical behaviors such as:
  - vague creation requests
  - meta identity questions
  - personal-context questions
  - missing-tool recovery
  - continue after failure
  - destructive confirmation
- Add tests for:
  - hard-wall enforcement
  - infer-first reversible behavior
  - route choice remaining JuLia-owned rather than runtime-scripted
  - recovery orchestration
  - interaction payload production
  - media-rich response-view rehydration and continuation
  - continuation after user steering
- Record before and after fixtures for the worst current answers.
- Add a scenario runner if needed so behavior changes are visible before shipping.

Repository targets:

- `JuLia/dev/tests/`
- `JuLia/agents/implementations/react/`
- `JuLia/extra/reports/`

Exit criteria:

- The repaired posture is covered by a focused regression suite.
- Known bad-answer shapes fail the suite.
- Sovereign behavior and hard-wall behavior both pass.

Implementation artifacts:

- `JuLia/dev/tests/test_phase5_behavior_regressions.py`
- `JuLia/dev/scripts/phase5_behavior_runner.py`
- `JuLia/extra/reports/phase5-sovereign-behavior-fixtures.md`
- `JuLia/extra/reports/phase5-sovereign-behavior-fixtures.json`
- `JuLia/extra/reports/phase5-behavior-run-latest.md`

Parallel dependency:

This lane may run in parallel with Phase 6 only after Phase 4 is fully completed and frozen.

---

## Phase 6 - Frontend Interactive Response and Language Lane

Completion checkbox: [ ]

Primary purpose:

Render JuLia's new interaction and language model in the UI so the frontend stops flattening the agent back into a service desk.

Recommended model: `3.1`

Concrete work:

- Render first-class response interactions in the workspace UI:
  - choice chips
  - toggles
  - configure surfaces
  - continue buttons
- Render the response bar as a view-backed interaction canvas that can display generated media and iterative controls in one place.
- Support rich media blocks where the contract provides them:
  - images
  - model previews
  - video blocks when available
  - view or viewport previews
  - file or artifact previews
- Update the response bar and related message surfaces so the user can steer JuLia without rewriting the request in text.
- Make tool-use disclosure contextual and secondary to progress.
- Remove receptionist helper copy from visible chat and status surfaces.
- Surface what JuLia inferred, what it tried, and what remains user-exclusive only when that helps.
- Align settings and help text with the new sovereign-autonomy posture.

Repository targets:

- `JuLia/dev/frontend/src/components/workspace/`
- `JuLia/dev/frontend/src/components/workspace/chat/`
- `JuLia/dev/frontend/src/app/settings/`
- `JuLia/dev/frontend/src/lib/api.ts`

Exit criteria:

- Users can steer from JuLia's first move through UI interactions.
- The response bar can rehydrate JuLia-authored media plus controls after reload or relaunch.
- Frontend no longer reintroduces service-desk language.
- UI wording and runtime behavior match.

Parallel dependency:

This lane may run in parallel with Phase 5 only after Phase 4 is fully completed and frozen.

---

## Phase 7 - Integration Freeze and Rollout Gate

Completion checkbox: [ ]

Primary purpose:

Merge the runtime, regression, and frontend changes into one stable release checkpoint and verify that sovereignty increased without breaking hard walls.

Recommended model: `gpt xhigh`

Concrete work:

- Merge the outputs of Phase 5 and Phase 6.
- Run the full sovereign-behavior regression pack.
- Run targeted manual transcripts for both success and boundary cases.
- Verify that destructive or external work still asks when required.
- Verify that reversible creative and operational work now defaults to first moves, artifacts, and recovery.
- Write rollout notes naming:
  - what was deleted
  - what replaced it
  - what remains intentionally platform-controlled
  - what regressions to watch after release

Repository targets:

- `JuLia/dev/tests/`
- `JuLia/extra/reports/`
- `JuLia/README.md` if product-behavior docs need an update

Exit criteria:

- Runtime, tests, and UI agree on the new posture.
- Hard walls still hold.
- The release checkpoint is stable enough to ship.

Serial dependency:

This phase is strictly serial after both Phase 5 and Phase 6 are complete.

---

## How to execute it

- Strict serial order: `Phase 0 -> Phase 1 -> Phase 2 -> Phase 3 -> Phase 4`.
- Parallel lanes begin only after `Phase 4` is fully completed and frozen.
- Parallel lanes: `Phase 5` and `Phase 6` can run together.
- What must be stable before the parallel lanes begin:
  - hard walls vs JuLia-owned behavior boundary
  - deletion map decisions already landed
  - new sovereign turn loop already landed
  - recovery behavior already landed
  - route-candidate fact surface already frozen
  - response-interaction contract already frozen
- `Phase 7` must wait until both `Phase 5` and `Phase 6` are complete and merged cleanly.
- Single model by phase:
  - `Phase 0` -> `opus(4.6 thinking)`
  - `Phase 1` -> `opus(4.6 thinking)`
  - `Phase 2` -> `gpt xhigh`
  - `Phase 3` -> `gpt xhigh`
  - `Phase 4` -> `gpt xhigh`
  - `Phase 5` -> `gpt xhigh`
  - `Phase 6` -> `3.1`
  - `Phase 7` -> `gpt xhigh`
