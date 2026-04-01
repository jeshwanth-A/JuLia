# JuLia User Personalization and Collaboration Polish Plan

Status: Complete
Owner: JuLia core team
Mode: Personalization foundation first, then UX polish, then adaptive collaboration convergence

---

## Mission

Make JuLia feel meaningfully tailored to the user without weakening JuLia's platform authority.

After this track:

1. JuLia captures what a user usually means, not just what they literally typed.
2. JuLia stores durable user and project preferences in JuLia-owned state, not inside one agent brain.
3. Any attached brain (React, Codex, OpenCode, future) receives the same user profile, project profile, and collaboration policy on each turn.
4. JuLia asks better questions, asks fewer unnecessary questions, and explains its actions more clearly.
5. The UI makes agent identity, confidence, permissions, and next actions legible to the user.
6. Preference learning from user corrections is safe, explicit, and reversible.
7. Personalization remains compatible with the agent-brain platform plan and does not hardcode assumptions about specific brains.

---

## Scope

### In scope

- User preference modeling.
- Project preference modeling.
- Turn-time personalization context injection from JuLia to the active agent.
- Clarification policy and ask-vs-infer behavior.
- Collaboration style, explanation style, and autonomy settings.
- Frontend UX for preferences, collaboration controls, and agent transparency.
- Evaluation of personalization quality and collaboration feel.

### Out of scope

- Replacing the agent-brain platform hardening plan.
- New external brain implementations.
- Deep storage backend redesign unrelated to preference/profile state.
- Large visual redesign of the entire product shell unrelated to personalization or collaboration UX.

---

## Current State Summary

### What exists and helps

- JuLia already has settings surfaces and runtime settings propagation.
- Agent manifests and settings schemas are already visible in the frontend, even if still partly handwritten.
- The main platform plan is hardening the JuLia-to-agent boundary so context injection can become stable.

### What is missing

- No canonical user preference profile for collaboration style, autonomy, clarification, or coding preferences.
- No canonical project preference profile for project-local defaults.
- No explicit turn payload that injects durable user intent preferences into every brain.
- No structured policy for learning from user corrections.
- UI does not yet clearly show what JuLia understood, what it inferred, why it asked a question, or which defaults are active.
- Personalization behavior is mostly implicit prompt behavior, not explicit system architecture.

---

## Phase 0 - Decision Lock and Personalization Authority Freeze

Status: **Complete**

ADR: `extra/docs/adr/ADR-0007-personalization-ownership-and-memory-boundaries.md`

Purpose:

Freeze the ownership model before implementing any preference memory, UI flows, or adaptive behavior.

Decisions locked:

- JuLia owns durable personalization state.
- Agent brains consume personalization context; they do not become the source of truth for it.
- User profile and project profile are separate but composable.
- Preference learning from corrections is explicit, reviewable, and reversible.
- Permissions and safety policy remain outside personalization. Personalization changes tone and workflow, not authority.
- Personalization must be brain-agnostic: switching from one brain to another preserves user fit.

Concrete work:

- [x] Written ADR-0007 for personalization ownership and memory boundaries.
- [x] Defined the canonical list of preference categories (user profile and project profile).
- [x] Defined what is remembered automatically vs only when explicitly confirmed.
- [x] Frozen terminology for user profile, project profile, collaboration policy, and turn injection payload.

Repository targets:

- `JuLia/extra/jplan/user-personalization-polish-plan.md` (this file)
- `JuLia/extra/docs/adr/ADR-0007-personalization-ownership-and-memory-boundaries.md`

Exit criteria:

- [x] Personalization authority model is written and frozen.
- [x] JuLia, not the active brain, owns durable preference memory — recorded in ADR-0007.
- [x] No implementation work begins until this checkpoint is frozen.

---

## Phase 1 - Canonical Preference and Collaboration Contract

Status: **Complete**

Purpose:

Define the stable data model that personalization will use across backend, runtime, and frontend.

Required outputs:

- A canonical user profile schema including:
  - autonomy preference
  - clarification tolerance
  - explanation depth
  - coding style preferences
  - validation/test preference
  - risk tolerance
  - preferred models/brains if any
  - communication style
- A canonical project profile schema including:
  - project defaults
  - repository conventions
  - preferred verification flow
  - preferred planning style
  - tool/model defaults for the project
- A canonical collaboration policy schema including:
  - ask-vs-infer rules
  - when to summarize
  - when to propose options
  - when to auto-run validation
- A canonical turn injection payload combining:
  - active user profile slice
  - active project profile slice
  - active collaboration policy slice
  - ephemeral session hints

Concrete work:

- Define JSON-serializable contracts for user profile, project profile, and collaboration policy.
- Define merge precedence: system defaults -> user profile -> project profile -> session overrides.
- Define which fields are safe to expose to frontend and which remain backend-only.
- Define migration/versioning strategy for these profiles.

Repository targets:

- `JuLia/system/contracts.py`
- `JuLia/dev/backend/services/contracts.py`
- `JuLia/extra/docs/`

Exit criteria:

- One stable schema exists for user profile.
- One stable schema exists for project profile.
- One stable schema exists for collaboration policy.
- Merge precedence and versioning rules are frozen.

Serial dependency:

This phase is strictly serial after Phase 0.

---

## Phase 2 - Backend Personalization Store and Runtime Injection

Purpose:

Implement JuLia-owned storage and turn-time delivery of personalization context to any active brain.

Concrete work:

- Add a canonical persistence surface for user profile and project profile.
- Add backend read/write services for these profiles.
- Add runtime merge logic for defaults, user profile, project profile, and session overrides.
- Inject the merged collaboration payload into every agent turn through the JuLia-to-agent boundary.
- Ensure connector-based external brains receive the same personalization payload as embedded brains.
- Add masking/filtering rules if any profile field should not be echoed back raw.

Repository targets:

- `JuLia/dev/backend/services/`
- `JuLia/dev/backend/routers/`
- `JuLia/agents/runtime/agent_manager.py`
- `JuLia/agents/implementations/react/runtime_agent.py`
- `JuLia/extra/docs/`

Exit criteria:

- JuLia can persist user profile and project profile.
- Every active brain receives the same merged personalization payload for a turn.
- Switching brains does not lose personalization state.
- Backend tests cover merge precedence and injection correctness.

Serial dependency:

This phase is strictly serial after Phase 1.

---

## Phase 3 - Clarification and Collaboration Policy Engine

**Status: COMPLETE**

Purpose:

Make JuLia's ask-vs-infer behavior explicit instead of leaving it to vague prompt drift.

Concrete work:

- Define a collaboration policy engine that answers:
  - when the agent should ask a clarifying question ✓
  - when it should choose a reasonable default ✓
  - when it should present options ✓
  - when it should execute immediately ✓
- Add policy hooks for user preferences such as:
  - "ask me less" ✓
  - "show options before risky work" ✓
  - "always run tests" ✓
  - "prefer speed over explanation" ✓
- Add runtime annotations so the agent can tell the user what it inferred vs what it confirmed. ✓
- Add explicit rules for how user corrections update future behavior. ✓

Implementation summary:

- **Core engine**: `system/collaboration/policy_engine.py` (696 lines) — `CollaborationPolicyEngine` with
  `ActionClassification` enum (ASK/INFER/PRESENT_OPTIONS/EXECUTE), `ActionContext`, `PolicyDecision`,
  `ActionAnnotation`, `CorrectionRecord`, `POLICY_PRESETS` (6 presets), cascading `evaluate()` logic,
  `format_policy_prompt_block()`, and `record_correction()`.
- **Service layer**: `dev/backend/services/personalization_service.py` — Added `evaluate_policy()`,
  `list_policy_presets()`, `get_policy_preset()`, `apply_policy_preset()`, `record_correction()`,
  and `get_collaboration_prompt_block()` methods.
- **Service contract**: `dev/backend/services/contracts.py` — `PersonalizationServicePort` extended with
  Phase 3 method signatures.
- **API endpoints**: `dev/backend/routers/preferences.py` — Added 6 endpoints under `/api/preferences/policy/`:
  evaluate, list presets, get preset, apply preset, record correction, prompt block.
- **Agent integration**: `agents/runtime/agent_manager.py` — `create_policy_engine()` and
  `get_collaboration_prompt_block()` methods for turn-scoped engine creation.
- **Tests**: `dev/tests/test_collaboration_policy_engine.py` (engine unit tests),
  `dev/tests/test_phase3_collaboration_policy.py` (service + API integration tests).
- **Documentation**: `extra/docs/collaboration-policy-engine-phase3.md`.

Repository targets:

- `JuLia/agents/runtime/agent_manager.py`
- `JuLia/dev/backend/services/`
- `JuLia/extra/docs/`

Exit criteria:

- Ask-vs-infer policy is represented as code/data, not only prompt wording.
- Runtime can explain why it asked, inferred, or acted.
- Correction handling rules are documented and testable.

Serial dependency:

This phase is strictly serial after Phase 2.

---

## Phase 4 - Personalization UI and Collaboration Controls

**Status: COMPLETE**

Purpose:

Give the user clear, editable controls for personalization without tying the UI to specific agent names.

Concrete work:

- Design and implement user preference UI surfaces. ✓
- Design and implement project preference UI surfaces. ✓
- Add controls for:
  - autonomy level ✓
  - explanation depth ✓
  - ask-vs-infer preference ✓
  - test/verification preference ✓
  - preferred model/brain defaults ✓
  - response style preferences ✓
- Add visibility for active merged policy and where each preference came from. ✓
- Make the UX schema-driven where possible, not hardcoded around current adapters. ✓

Repository targets:

- `JuLia/dev/frontend/src/components/`
- `JuLia/dev/frontend/src/hooks/`
- `JuLia/dev/frontend/src/lib/generated/`

Exit criteria:

- Users can view and edit user-level preferences. ✓
- Users can view and edit project-level preferences. ✓
- UI shows the active effective policy and its sources. ✓
- No UI flow assumes only one specific brain or adapter set. ✓

Serial dependency:

This phase starts only after Phase 2 is stable enough for frontend integration.

---

## Phase 5 - Conversation Transparency and UX Polish

**Status: COMPLETE**

Purpose:

Improve how JuLia feels in conversation and how clearly it shows its reasoning boundaries without exposing hidden chain-of-thought.

Concrete work:

- Design and implement user-facing cues for:
  - which brain is active ✓
  - why JuLia asked a question ✓
  - what defaults it inferred ✓
  - what tools it used ✓
  - what will happen next ✓
- Improve the wording and microcopy for collaboration. ✓
- Add polished states for:
  - degraded brain ✓
  - missing configuration ✓
  - permission-denied action ✓
  - uncertain intent ✓
  - pending confirmation ✓
- Improve visual hierarchy in agent and workspace sidebars so active policies and status are easier to understand. ✓

Repository targets:

- `JuLia/dev/frontend/src/components/`
- `JuLia/dev/frontend/src/hooks/`
- `JuLia/extra/docs/`

Exit criteria:

- The user can see which brain is active and what state it is in. ✓
- JuLia clearly distinguishes inferred defaults from confirmed instructions. ✓
- Collaboration UX feels intentional rather than opaque. ✓

Parallelization note:

This phase may run in parallel with Phase 4 once Phase 2 is stable and the needed frontend contracts are frozen enough.

---

## Phase 6 - Adaptive Preference Learning and Review Loop

**Status: COMPLETE**

Purpose:

Let JuLia learn from repeated user corrections without becoming unpredictable.

Concrete work:

- Add a structured correction capture flow:
  - user correction observed
  - candidate preference update proposed
  - update accepted automatically or explicitly depending on policy
- Add review and revert flows for learned preferences.
- Add confidence thresholds so one-off corrections do not overfit the profile.
- Separate durable preferences from temporary session behavior.
- Add event logging for preference learning operations.

Implementation summary:

- **Backend learning loop**: `dev/backend/services/personalization_service.py` now persists correction records,
  counts matching corrections, creates pending proposals only after threshold/confidence gates, applies accepted
  updates to the correct profile tier, and logs reversible learning events.
- **Persistence**: `dev/backend/services/persistence_service.py` now stores correction records, proposals, and
  preference-learning event entries in both local fallback mode and Supabase-backed mode.
- **API routes**: `dev/backend/routers/preferences.py` now exposes proposal review, event history, revert, and
  category reset endpoints under `/api/preferences/learning/*`.
- **Frontend review UI**: `dev/frontend/src/app/settings/personalization/page.tsx` now shows pending learned
  preference proposals, confidence/evidence, recent learning history, and revert actions.
- **Docs/tests**: `extra/docs/personalization-phase6-learning-loop.md` documents the new flow, and
  `dev/tests/test_phase6_personalization_learning.py` covers the core review/revert behavior.

Repository targets:

- `JuLia/dev/backend/services/`
- `JuLia/dev/backend/routers/`
- `JuLia/dev/frontend/src/components/`
- `JuLia/extra/docs/`

Exit criteria:

- JuLia can learn from corrections through an explicit mechanism. ✓
- Learned preferences are reviewable and reversible. ✓
- One-off user statements do not silently become permanent personality changes. ✓

Serial dependency:

This phase starts only after Phase 4 and Phase 5 are complete enough that review UX and backend profile storage are stable.

---

## Phase 7 - Evaluation, Tuning, and Convergence

**Status: COMPLETE**

Purpose:

Verify that personalization and polish actually improve collaboration rather than just adding more settings.

Concrete work:

- Add evaluation scenarios for:
  - low-question users
  - high-explanation users
  - speed-first coding users
  - safety-first users
  - project-specific conventions
  - brain switching with preserved user fit
- Measure:
  - unnecessary questions reduced
  - successful default inference increased
  - user override frequency reduced
  - consistency across brains improved
- Tune prompts, injection payloads, UI wording, and policy thresholds based on evaluation results.
- Remove dead or confusing controls.

Implementation summary:

- **Evaluation report**: `dev/backend/services/personalization_service.py` now exposes a benchmark-style
  convergence report covering low-question, high-explanation, speed-first, safety-first,
  project-convention, and brain-switching scenarios, with aggregate metrics for question reduction,
  default inference, override reduction, and cross-brain consistency.
- **API surface**: `dev/backend/routers/preferences.py` now exposes `GET /api/preferences/evaluation`
  so the convergence report is available to the frontend and tests.
- **Prompt/payload tuning**: `system/contracts.py` now exposes richer frontend-safe user/project slices,
  and `dev/backend/services/personalization_service.py` now appends coding style, project conventions,
  verification commands, and active-brain context to the collaboration prompt block.
- **Frontend cleanup**: `dev/frontend/src/app/settings/personalization/page.tsx` now shows the Phase 7
  convergence report and uses live adapter registry data for preferred-brain selectors instead of
  hardcoded brain IDs.
- **Docs/tests**: `extra/docs/personalization-phase7-convergence.md` documents the phase, and
  `dev/tests/test_phase7_personalization_convergence.py` covers the new evaluation and tuning surfaces.

Repository targets:

- `JuLia/dev/tests/`
- `JuLia/dev/frontend/`
- `JuLia/extra/docs/`

Exit criteria:

- Personalization behavior is measurable and test-covered. ✓
- User-facing controls are understandable and not bloated. ✓
- Brain switching preserves collaboration feel. ✓
- Documentation matches the real runtime behavior. ✓

Serial dependency:

This phase starts only after Phase 6.

---

## Definition of Done

This plan is complete only when ALL of the following are true:

- JuLia owns durable user and project preference memory.
- Any active brain receives the same merged personalization payload.
- Ask-vs-infer behavior is governed by explicit policy, not prompt drift alone.
- Users can inspect and edit their effective collaboration settings.
- JuLia can learn from user corrections through a reversible mechanism.
- Personalization survives brain switching.
- Personalization and collaboration polish measurably reduce friction.

---

## How to Execute It

This section is outside the plan itself. It tells you how to run the phases.

### Round structure

| Round | Phases | Mode | What must be stable before starting |
|-------|--------|------|-------------------------------------|
| 1 | Phase 0 | Serial | Nothing - starting point |
| 2 | Phase 1 | Serial | Phase 0 decisions locked |
| 3 | Phase 2 | Serial | Phase 1 contracts frozen |
| 4 | Phase 3 | Serial | Phase 2 runtime injection stable |
| 5 | Phase 4 + Phase 5 | Parallel | Phase 2 stable enough for frontend integration; required contracts frozen |
| 6 | Phase 6 | Serial | Phase 4 and Phase 5 complete enough for review UX and backend persistence |
| 7 | Phase 7 | Serial | Phase 6 learning loop stable |

### How this Track B runs alongside the main 10-phase plan

- Safe to start now in parallel with the main plan:
  - Phase 0
  - Phase 1
- Safe to begin after the main plan's JuLia-to-agent and settings contracts are stable enough:
  - Phase 2
  - Phase 3
- Best started after backend contracts are stable enough for frontend work:
  - Phase 4
  - Phase 5
- Best started only after the above work is implemented and testable:
  - Phase 6
  - Phase 7

### Model recommendations per phase

| Phase | Type of work | Recommended model |
|-------|-------------|-------------------|
| Phase 0 | Product/architecture decisions | Backend/general model |
| Phase 1 | Contracts and data model | Backend/general model |
| Phase 2 | Backend persistence, runtime injection | Backend/general model |
| Phase 3 | Policy engine and runtime behavior | Backend/general model |
| Phase 4 | Frontend settings and control surfaces | Frontend-specialized model such as Gemini 3.1 Pro High |
| Phase 5 | UX polish, wording, visual hierarchy | Frontend-specialized model such as Gemini 3.1 Pro High |
| Phase 6 | Backend + frontend adaptive loop | Backend/general model with frontend support where needed |
| Phase 7 | Evaluation and tuning | Backend/general model; use frontend model for UI copy/polish adjustments |

### Key rules

- Do not let personalization redefine platform authority, permissions, or adapter truth.
- Do not hardcode personalization to one specific brain.
- Do not start frontend-heavy phases until backend contracts are stable enough to avoid churn.
- Keep durable preference memory JuLia-owned so brain switching stays consistent.
- Treat prompt wording as one layer only; do not confuse prompt tweaks with finished personalization architecture.
