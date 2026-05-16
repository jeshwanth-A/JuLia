# Forge Final-Dev Phase 28 Report - Verification And Self-Correction Gate

Date: 2026-05-15
HEAD: `41864a4` (`feat: improve frontend auth handling, test infrastructure, and naming cleanup`)
Status: Pass

## Goal

Phase 28 proves Forge verifies and self-corrects instead of claiming success blindly. The gate focuses on generated-code run/test proof under the trusted dev profile, dynamic-tool failed-test repair, file edit verification, program run verification, provider/protocol failure recovery, honest failure states, and action truth that distinguishes attempted, changed, verified, failed, and blocked work.

## What Changed

- `system/kernel/turn_orchestrator.py` now normalizes provider/tool protocol failures to a blocked turn when an adapter returns a `protocol_failure` annotation without an explicit failed status. This prevents a protocol-recovery response from being reported as a successful completed turn.
- `system/contracts/action_truth_v1.py` now treats `register_*` tool actions as mutating work, so dynamic-tool creation/repair appears as `changed` action truth instead of only an attempted action.
- `tools/runtime/tool_registry.py` now stamps the internal permission approval for `test_tool` arguments when the local trusted dev execution profile is active. That keeps handler-backed generated-tool tests executable in the explicit dev profile while preserving the normal confirmation boundary outside that profile.
- `dev/tests/test_final_phase28_verification_self_correction.py` adds the Phase 28 gate: dynamic-tool failed-test repair, verified file edit readback, runnable-program stdout proof, and provider/protocol failure recovery without false success.

## Gate Evidence

- Dynamic tool repair: the first generated handler intentionally fails `test_tool`, persists `failed` test status, then the repaired handler passes `test_tool`, executes directly, and records `changed`, `failed`, and `verified` action-truth states.
- File edit verification: the runtime file API creates a Python file, updates it, reads back the edited content, normalizes CRLF/LF, and proves the source is the expected verified text.
- Program run verification: the runnable-file API executes the edited Python file under the trusted dev profile, returns `completed`, exit code `0`, the expected stdout marker, an action log id, and active execution-profile metadata.
- Protocol recovery: a simulated provider text-tool protocol failure returns a response envelope with status `blocked`, blocked `forge_irb_v2` recovery controls, no leaked `TOOL_CALLS` control text, and blocked action truth persisted into the turn outcome.

## Verification

- `python -m py_compile system/kernel/turn_orchestrator.py system/contracts/action_truth_v1.py tools/runtime/tool_registry.py dev/tests/test_final_phase28_verification_self_correction.py` - passed.
- `python -m ruff check system/kernel/turn_orchestrator.py system/contracts/action_truth_v1.py tools/runtime/tool_registry.py dev/tests/test_final_phase28_verification_self_correction.py` - passed.
- `python -m pytest dev/tests/test_final_phase28_verification_self_correction.py -q` - `3 passed, 5 warnings`.
- Focused adjacent gate pack:

```powershell
python -m pytest dev/tests/test_final_phase28_verification_self_correction.py dev/tests/test_final_phase4_dev_reliability.py dev/tests/test_final_phase18_single_agent_gate.py::test_phase18_failed_verification_stops_honestly_with_recovery_controls dev/tests/test_phase4_response_interaction_contract.py::test_phase6_protocol_failure_irb_exposes_retry_controls dev/tests/test_react_agent_structure.py::test_text_tool_protocol_missing_required_tool_calls_gets_recovery_annotation dev/tests/test_react_agent_structure.py::test_unparsed_tool_control_marker_gets_recovery_annotation_without_leak -q
```

Result: `12 passed, 5 warnings`.

- Adjacent final-dev runtime gate:

```powershell
python -m pytest dev/tests/test_final_phase16_nonstop_runtime.py dev/tests/test_final_phase20_multi_agent_runtime.py dev/tests/test_final_phase24_super_multi_agent_runtime.py dev/tests/test_final_phase27_memory_continuity.py dev/tests/test_final_phase28_verification_self_correction.py -q
```

Result: `22 passed, 5 warnings`.

- `git diff --check -- system/kernel/turn_orchestrator.py system/contracts/action_truth_v1.py tools/runtime/tool_registry.py dev/tests/test_final_phase28_verification_self_correction.py GLANCE.md extra/docs/theplan.md extra/reports/forge-final-phase-28-latest.md` - no whitespace errors; Git reported the existing LF-to-CRLF working-copy warnings for `GLANCE.md`, `system/kernel/turn_orchestrator.py`, and `tools/runtime/tool_registry.py`.

## Browser Proof

No browser proof was required for Phase 28 because this phase changed backend/runtime verification behavior and added deterministic API/runtime tests, not workspace UI. Browser proof should resume in Phase 29, which is explicitly the final workspace polish gate.

## Boundaries

- No new product feature was added.
- No live external provider call was required; provider/protocol recovery is covered with a deterministic annotated failure fixture so the gate proves Forge's runtime response behavior independent of provider availability.
- The repository remains a large dirty final-dev working tree; this pass stayed scoped to Phase 28 runtime correctness, documentation truth, and verification reporting.

## Next

Phase 29 is the final workspace polish gate.
