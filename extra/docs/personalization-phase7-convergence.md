# JuLia Phase 7 Personalization Convergence

- Status: Implemented
- Date: 2026-03-14
- Related plan: `extra/jplan/user-personalization-polish-plan.md`
- Phase: `Phase 7 - Evaluation, Tuning, and Convergence`

## What Phase 7 adds

Phase 7 turns the earlier personalization foundation into a measurable convergence pass:

1. JuLia now exposes a benchmark-style convergence report at `GET /api/preferences/evaluation`.
2. The report evaluates six required scenarios:
   - low-question user
   - high-explanation user
   - speed-first coding user
   - safety-first user
   - project-specific conventions
   - brain switching with preserved user fit
3. The report summarizes four aggregate metrics:
   - unnecessary questions reduced
   - successful default inference increased
   - user override frequency reduced
   - consistency across brains improved

## Backend tuning

Phase 7 also tightens the runtime surfaces that feed those evaluations:

- `TurnInjectionPayload.project_profile_slice` now includes `project_conventions`,
  `verification_flow`, and `planning_style`.
- `TurnInjectionPayload.user_profile_slice` now includes `coding_style` and
  `validation_preferences`.
- `get_collaboration_prompt_block()` now appends coding-style guidance, project
  conventions, verification commands, and the active brain to the prompt block.

Primary files:

- `dev/backend/services/personalization_service.py`
- `dev/backend/routers/preferences.py`
- `system/contracts.py`

## Frontend convergence

The personalization settings page now exposes the Phase 7 convergence report and
removes the stale hardcoded brain picker options.

- Brain selectors are populated from `/api/agent/adapters` instead of a fixed
  list of adapter IDs.
- The page shows benchmark metrics, scenario coverage, and the tuning/control
  audit so users can see what JuLia validated.

Primary files:

- `dev/frontend/src/app/settings/personalization/page.tsx`
- `dev/frontend/src/hooks/useAgentAdapters.ts`
- `dev/frontend/src/hooks/usePersonalizationConvergence.ts`
- `dev/frontend/src/lib/api.ts`

## Verification

Focused coverage for Phase 7 personalization lives in:

- `dev/tests/test_phase7_personalization_convergence.py`
- `dev/tests/test_phase3_collaboration_policy.py`
- `dev/tests/test_phase2_personalization.py`
