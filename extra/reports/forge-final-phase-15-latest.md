# Forge Final Dev Build - Phase 15 Report

Status: Pass
Date: 2026-05-10
Plan: `extra/docs/theplan.md`
Guide: `extra/docs/codeguideforplan.md`
Depends on: Phase 14 serious-mission runtime implementation

## Phase Objective

Design the self-recursive Nonstop runtime before implementation.

Phase 15 is contract-only. It intentionally does not implement backend services, loop execution, APIs, scheduler behavior, or UI.

## Files Changed

- `extra/docs/forge-nonstop-runtime-contract.md`
- `extra/reports/forge-final-phase-15-latest.md`
- `extra/docs/theplan.md`
- `GLANCE.md`

## Contract Summary

- Defined the `nonstop_run_id` identity contract, run scoping rules, and idempotency requirements.
- Froze the final `nonstop_run_state_v1` runtime shape for Phase 16, including current state, selected model token, budget, status, pause/stop flags, failure state, next intent, checkpoints, and runtime axes.
- Added explicit `blocked` and `recovering` statuses for the Phase 16 update to the earlier Phase 2 state shape.
- Defined the one-iteration-at-a-time loop algorithm through the existing Forge `AgentService` / `TurnOrchestrator` lifecycle.
- Specified memory and action-truth update rules, including strict scope handling and no hidden chat-only continuity.
- Defined pause, stop, retry, recover, stop reasons, and the no-useful-next-step policy.
- Specified interaction with Single Agent, Multi Agent, Super Multi Agent, `Forge Chooses`, `I Choose`, and capability selection.
- Added Phase 16 acceptance tests and the recommended `NonstopRunService` / `/api/nonstop/runs` lifecycle boundary.
- Advanced the final plan handoff to Phase 16 without adding runtime code.

## Verification

- `rg -n "forge-nonstop-runtime-contract|forge-final-phase-15|Latest final-dev Phase 15|Phase 16 - Nonstop runtime implementation|nonstop_run_id" GLANCE.md extra\docs extra\reports`
  - Result: passed; all expected Phase 15 references and the Phase 16 handoff are present.
- `git diff --check -- GLANCE.md extra/docs/theplan.md extra/docs/forge-nonstop-runtime-contract.md extra/reports/forge-final-phase-15-latest.md`
  - Result: passed; Git printed the existing LF-to-CRLF warning for `GLANCE.md`.
- `rg -n "[ \t]+$" extra\docs\forge-nonstop-runtime-contract.md extra\reports\forge-final-phase-15-latest.md`
  - Result: passed; no trailing whitespace matches.
- `rg -n "Advanced Multi Agent|Super Agent" extra\docs\forge-nonstop-runtime-contract.md`
  - Result: passed; no stale fourth-mode or wrong third-mode label appears in the Nonstop contract.

## Notes

- Phase 15 references the existing `system/contracts/nonstop_state_v1.py` shape but does not edit it. Phase 16 should update that contract and add the runtime service/tests.
- The runtime model rule is explicit: Nonstop stores and uses the selected session/composer model token, not a hardcoded product-path model.
- Browser proof is not required for this phase because no user-facing runtime or UI code changed.

## Next Phase

Phase 16 - Nonstop runtime implementation.
