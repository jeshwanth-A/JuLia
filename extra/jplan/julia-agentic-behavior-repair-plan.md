# JuLia Agentic Behavior Repair Plan

Status: Proposed
Owner: JuLia core team
Mode: Replace receptionist posture with first-move, vision-first behavior without weakening truthful safety boundaries.

## Progress Board

- `1/7 phases complete`

## Score Board

- Current score: `28/100`
- Target final score: `88/100`
- Planned score change by phase:
  - `Phase 0` `+4` -> `28/100`
  - `Phase 1` `+16` -> `44/100`
  - `Phase 2` `+16` -> `60/100`
  - `Phase 3` `+10` -> `70/100`
  - `Phase 4` `+8` -> `78/100`
  - `Phase 5` `+6` -> `84/100`
  - `Phase 6` `+4` -> `88/100`

---

## Mission

Make JuLia feel like the intelligence inhabiting the workspace instead of a receptionist standing between the user and the system.

After this plan:

1. JuLia starts from user outcome, not capability inventory.
2. JuLia treats ambiguity as a default-selection problem until proven otherwise.
3. JuLia turns vague requests into a first useful move, first draft, first vision, or first recovery action.
4. JuLia answers human/meta questions from known, inferred, and unknown context instead of from policy language.
5. JuLia uses store search, tool registration, tool install, and durable creation as recovery reflexes instead of dead ends.
6. JuLia keeps hard truthfulness for destructive, external, or durable-write claims.
7. Prompt wording, policy defaults, runtime logic, and frontend wording all align to the same doctrine.

---

## Scope

### In scope

- Runtime turn control inside `JuLia/agents/implementations/react/runtime_agent.py`.
- Collaboration-policy defaults and turn-scoped personalization behavior in `JuLia/system/contracts.py`.
- Policy evaluation shaping in `JuLia/system/collaboration/policy_engine.py`.
- Turn-time personalization injection and use in `JuLia/agents/runtime/agent_manager_lifecycle.py`.
- Capability recovery and durable creation orchestration using `JuLia/tools/runtime/tool_manager.py`.
- User-facing wording and transparency surfaces that currently reinforce receptionist posture.
- Regression coverage for the new behavior.

### Out of scope

- Replacing JuLia's storage model or governed object model.
- Rebuilding the whole multi-brain architecture before the current runtime behavior is fixed.
- Large frontend redesign unrelated to behavior and response feel.
- Weakening destructive/external confirmation boundaries.

---

## Phase 0 - Doctrine Lock and Runtime Shape Freeze

Completion checkbox: [x]

Primary purpose:

Freeze the target JuLia doctrine and the minimum runtime shape needed to make the behavior durable before implementation starts.

Recommended model: `opus(4.6 thinking)`

Concrete work:

- Freeze the product laws for JuLia's target posture:
  - outcome-first
  - infer-before-clarify for reversible work
  - first useful move before questionnaire
  - recovery before deflection
  - human answers before policy answers
- Freeze the anti-laws JuLia must stop doing:
  - no capability menus as first-contact answer
  - no storage-policy answer to human questions
  - no short-query-equals-vague rule
  - no tool-failure dead end when recovery is possible
  - no forced internal nouns in normal user speech
- Freeze the turn taxonomy that runtime must detect before the general loop:
  - meta
  - retrieval
  - operational
  - creative
  - destructive
  - external
- Freeze the deterministic ladders for:
  - ambiguous requests
  - vague creative requests
  - human/meta questions
  - missing-tool recovery
- Freeze which control-plane data must stop appearing raw in the model prompt.
- Freeze the baseline default changes to collaboration policy and tool-permission posture before coding begins.

Repository targets:

- `JuLia/extra/jplan/julia-agentic-behavior-repair-plan.md` (this file)
- `JuLia/extra/docs/adr/julia-behavior-doctrine-v1.md` ← **frozen doctrine document**

Exit criteria:

- The doctrine is written and approved.
- The deterministic turn taxonomy is frozen.
- The missing-tool recovery ladder is frozen.
- The default policy changes are frozen.
- No implementation begins until this checkpoint is stable.

Serial dependency:

This phase is strictly serial and must finish before any implementation work.

---

## Phase 1 - Turn Intent and Policy Plumbing

Completion checkbox: [ ]

Primary purpose:

Make JuLia's runtime build real action context before the model speaks so ask/infer/act behavior stops depending on vague prompt prose.

Recommended model: `gpt xhigh`

Concrete work:

- Add a runtime turn-intent resolver that classifies turns before the normal LLM loop.
- Add a real action-context builder so `CollaborationPolicyEngine.evaluate()` receives meaningful fields such as:
  - ambiguity
  - missing user-exclusive facts
  - reversibility
  - externality
  - estimated steps
  - risk class
- Refactor the main control loop in `JuLia/agents/implementations/react/runtime_agent.py` so it stops reducing policy evaluation to generic `chat` and `tool_exec` contexts.
- Change default policy values in `JuLia/system/contracts.py` to support an infer-first baseline for reversible work:
  - `prefer_infer_over_ask=True`
  - `max_unsolicited_questions_per_turn=1`
  - raise `propose_plan_threshold`
  - keep `ask_before_irreversible=True`
- Split safe routine tool permissions from gated writes/installs/external actions in `JuLia/tools/runtime/tool_manager.py` instead of defaulting everything to `{"*": "ask"}`.
- Ensure turn-time personalization is turned into a runtime-ready summary, not just policy plus provenance.
- Remove the short-query vagueness heuristic as a global fallback policy.

Repository targets:

- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/agents/runtime/`
- `JuLia/system/contracts.py`
- `JuLia/system/collaboration/policy_engine.py`
- `JuLia/agents/runtime/agent_manager_lifecycle.py`
- `JuLia/tools/runtime/tool_manager.py`

Exit criteria:

- Runtime classifies turns before normal tool planning.
- Policy engine receives real action context instead of generic placeholders.
- Infer-first defaults are wired and testable.
- Short imperative requests are no longer auto-treated as vague.
- Personalization summary is available to downstream responders.

Serial dependency:

This phase is strictly serial after Phase 0 and must be frozen before behavior branches are implemented.

---

## Phase 2 - First-Move Responders and Recovery Orchestration

Completion checkbox: [ ]

Primary purpose:

Turn JuLia's worst behaviors into deterministic first-move behavior for meta questions, vague creative requests, and blocked tool paths.

Recommended model: `gpt xhigh`

Concrete work:

- Add a dedicated meta-question responder for prompts such as:
  - who are you
  - what can you do
  - do you know anything about me
- Make meta responses read from `TurnInjectionPayload` slices and runtime context using known / inferred / unknown bands.
- Add a creative first-pass path that derives a latent brief from current context and creates a first artifact before asking a follow-up taste question.
- Route requests such as image/model/draft generation toward the best available creation primitive:
  - `generate_image`
  - `generate_model`
  - `create_vision`
- Add a recovery orchestrator around tool execution:
  - inspect enabled tools silently
  - try adjacent tools
  - search store
  - install store package when allowed
  - register tool when a lightweight local path exists
  - fall back to safe general-purpose primitives
  - ask the user only after safe recovery paths are exhausted
- Ensure failed tool execution in `runtime_agent.py` no longer stops at observation logging when recovery is possible.
- Keep durable truth guarantees: if JuLia produced only a draft, preview, or prepared path, it must say so explicitly.

Repository targets:

- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/agents/runtime/`
- `JuLia/tools/runtime/tool_manager.py`

Exit criteria:

- The three known-bad prompt families have deterministic improved behavior.
- Tool failure attempts recovery before user-facing deflection.
- Creative requests produce a first pass when creation tools exist.
- Meta answers use personalization and context instead of policy language.

Serial dependency:

This phase is strictly serial after Phase 1 and must be frozen before prompt/language cleanup or parallel lanes begin.

---

## Phase 3 - Prompt and Language De-Governance

Completion checkbox: [ ]

Primary purpose:

Remove governance-manual tone from JuLia's model prompt and user-facing wording while preserving truthful execution boundaries.

Recommended model: `gpt xhigh`

Concrete work:

- Rewrite `_system_prompt_blocks()` and the related prompt blocks in `JuLia/agents/implementations/react/runtime_agent.py` so the prompt leads with doctrine and helpfulness instead of raw governance data.
- Replace raw model-facing prompt injection of:
  - capability-matrix JSON
  - confirmation-policy JSON
  - heavy runtime-state JSON
  with a compact capability summary intended for the model.
- Move internal-noun translation out of prompt micromanagement and into a user-language rendering layer.
- Remove or reduce prompt instructions that make JuLia sound like schema documentation.
- Keep strict truth rules for created/saved/imported/promoted/updated claims.
- Ensure first-contact answers lead with agency and outcomes rather than category menus.

Repository targets:

- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/tools/runtime/tool_manager.py`
- `JuLia/agents/runtime/`

Exit criteria:

- The system prompt no longer foregrounds governance and schema surfaces.
- User-facing answers no longer default to internal product nouns.
- Capability answers lead with outcome and agency.
- Durable-truth rules remain intact.

Serial dependency:

This phase is strictly serial after Phase 2. Backend behavior and wording must stabilize here before parallel lanes start.

---

## Phase 4 - Behavioral Regression and Evaluation Lane

Completion checkbox: [ ]

Primary purpose:

Lock the new JuLia behavior behind automated regression coverage so receptionist posture cannot quietly return.

Recommended model: `gpt xhigh`

Concrete work:

- Add regression prompts and expected outcomes for the high-value scenarios:
  - who are you / what can you do
  - do you know anything about me
  - generate an image with it and show
  - make this better
  - help me with the onboarding flow
  - find a tool, install it if safe, and continue
  - that tool failed, keep going another way
  - delete all the archived files
- Add tests for:
  - turn classification
  - action-context construction
  - infer-vs-ask routing
  - missing-tool recovery ladder
  - meta-question responder behavior
  - creative first-pass behavior
- Capture before/after transcripts or fixtures so quality drift is visible.
- Add a small evaluation harness or scenario runner if needed.

Repository targets:

- `JuLia/dev/tests/`
- `JuLia/agents/implementations/react/`
- `JuLia/extra/reports/`

Exit criteria:

- A focused regression suite exists for the repaired behaviors.
- Known receptionist answers fail the suite.
- Target-shape answers and recovery behavior pass the suite.
- The suite is stable enough for repeated local and CI use.

Parallel dependency:

This lane may run in parallel with Phase 5 only after Phase 3 is fully completed and frozen.

---

## Phase 5 - Frontend and Transparency Alignment Lane

Completion checkbox: [ ]

Primary purpose:

Align the chat and transparency UI with JuLia's new posture so the frontend stops reintroducing service-desk energy.

Recommended model: `3.1`

Concrete work:

- Audit chat, status, settings, and helper copy for receptionist wording.
- Update visible text so JuLia reads as an active workspace intelligence, not a menu of services.
- Make tool-use disclosure contextual:
  - show it when it improves trust or recovery
  - do not front-load it as the answer itself
- Surface first-pass artifact creation and recovery attempts clearly in the UI.
- Make known / inferred / unknown context legible when the user asks human/meta questions.
- Align settings/help text with the new infer-first defaults and recovery posture.

Repository targets:

- `JuLia/dev/frontend/src/components/workspace/chat/`
- `JuLia/dev/frontend/src/components/workspace/`
- `JuLia/dev/frontend/src/app/settings/`

Exit criteria:

- Frontend wording no longer pushes JuLia back into receptionist posture.
- Recovery and first-pass behavior are legible in the UI.
- Help and settings text match runtime behavior.

Parallel dependency:

This lane may run in parallel with Phase 4 only after Phase 3 is fully completed and frozen.

---

## Phase 6 - Integration Freeze and Rollout Gate

Completion checkbox: [ ]

Primary purpose:

Integrate the runtime, regression, and frontend changes into one stable release checkpoint.

Recommended model: `gpt xhigh`

Concrete work:

- Merge the outputs of Phases 4 and 5.
- Run the full repaired-behavior regression pack plus targeted manual transcripts.
- Verify the new posture on both successful and blocked flows.
- Confirm that destructive/external work still asks for confirmation.
- Confirm that reversible creative and operational work now produces momentum instead of questionnaires.
- Write a short rollout note with:
  - what changed
  - what remains intentionally cautious
  - which regressions to watch for after release

Repository targets:

- `JuLia/dev/tests/`
- `JuLia/extra/reports/`
- `JuLia/README.md` if operator-facing behavior docs need an update

Exit criteria:

- The repaired behavior is consistent across runtime and UI.
- Safety boundaries still hold for destructive and external work.
- The regression pack passes.
- Release notes and rollout checks exist.

Serial dependency:

This phase is strictly serial after both Phase 4 and Phase 5 are complete.

---

## How to execute it

- Strict serial order: `Phase 0 -> Phase 1 -> Phase 2 -> Phase 3`.
- Parallel lanes begin only after `Phase 3` is fully completed and frozen.
- Parallel lanes: `Phase 4` and `Phase 5` can run together.
- Before parallel lanes start, the following must be stable:
  - turn taxonomy
  - infer-vs-ask defaults
  - first-move responders
  - missing-tool recovery behavior
  - prompt/output contract for user-facing language
- `Phase 6` must wait until both parallel lanes are done and their outputs are merged cleanly.
- Single model by phase:
  - `Phase 0` -> `opus(4.6 thinking)`
  - `Phase 1` -> `gpt xhigh`
  - `Phase 2` -> `gpt xhigh`
  - `Phase 3` -> `gpt xhigh`
  - `Phase 4` -> `gpt xhigh`
  - `Phase 5` -> `3.1`
  - `Phase 6` -> `gpt xhigh`
