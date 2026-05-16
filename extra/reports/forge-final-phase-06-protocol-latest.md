# Forge Final-Dev Phase 6 Protocol Report

Date: 2026-05-08
Plan: `extra/docs/theplan.md`
Reference guide: `extra/docs/codeguideforplan.md`
Status: complete locally

## Scope

Phase 6 fixes provider/tool protocol correctness for GPT-5.5 and other tool-capable model paths.

Implemented in this pass:
- Normal final text is accepted when a text-tool provider does not need workspace tools.
- Text-tool parsing remains separate from final-text handling; structured tool calls are required only when a turn actually needs tool execution.
- Malformed or leaked `TOOL_CALLS` / `TOOL_RESULTS` control text is stopped before it becomes public response text.
- Required-tool protocol failures now carry a typed `protocol_failure` annotation.
- `forge_irb_v2` response controls now expose protocol-recovery actions: `Retry as text`, `Retry with tools`, and `Adjust options`.
- `Retry as text` continues through the existing response-control path while clearing selected tools for that retry.

Out of scope by plan:
- Multi Agent / Super Multi Agent runtime work.
- Nonstop implementation.
- Final tool creation/test/use browser flow. That belongs to Phase 10, though existing dynamic-tool APIs remain available.

## Files Changed

- `agents/implementations/react/react_loop.py`
- `dev/backend/services/agent_service.py`
- `dev/tests/test_react_agent_structure.py`
- `dev/tests/test_phase4_response_interaction_contract.py`
- `extra/reports/forge-final-phase-06-protocol-latest.md`
- `GLANCE.md`

## Behavior Proved

- Text-only GPT-5.5 live smoke returned exactly `PHASE6_TEXT_ONLY_OK` with no required tool-call JSON and no IRB recovery surface.
- GPT-5.5 selected-tool live smoke executed `list_files_v2` and finalized to:
  - `forge_audit_hello.py`
  - `forge_audit_note.md`
- The selected-tool live smoke returned `forge_irb_v2` controls and did not leak raw `TOOL_CALLS` / `TOOL_RESULTS`.
- Unit regressions cover:
  - text-tool provider normal final text without tools,
  - selected-tool turn returning normal text instead of tool calls,
  - malformed control marker output blocked from public text,
  - protocol failure IRB recovery controls and retry continuation.

## Commands Run

Passed after one expected test-fix iteration:

```text
python -m pytest dev/tests/test_react_agent_structure.py::test_text_tool_protocol_accepts_normal_final_text_without_tool_calls dev/tests/test_react_agent_structure.py::test_text_tool_protocol_missing_required_tool_calls_gets_recovery_annotation dev/tests/test_react_agent_structure.py::test_unparsed_tool_control_marker_gets_recovery_annotation_without_leak dev/tests/test_phase4_response_interaction_contract.py::test_phase6_protocol_failure_irb_exposes_retry_controls -q
```

Result: `4 passed, 5 warnings`.

```text
python -m pytest dev/tests/test_react_agent_structure.py dev/tests/test_phase4_response_interaction_contract.py -q
```

Result: `75 passed, 5 warnings`.

```text
python -m pytest dev/tests/test_provider_registry.py -q
```

Result: `26 passed, 1 warning`.

```text
python -m pytest dev/tests/test_tool_authority_phase6_agent_exposure.py -q
```

Result: `8 passed, 5 warnings`.

```text
python -m ruff check agents/implementations/react/react_loop.py dev/backend/services/agent_service.py dev/tests/test_react_agent_structure.py dev/tests/test_phase4_response_interaction_contract.py
```

Result: `All checks passed!`

```text
python -m py_compile agents/implementations/react/react_loop.py dev/backend/services/agent_service.py dev/tests/test_react_agent_structure.py dev/tests/test_phase4_response_interaction_contract.py
```

Result: passed.

```text
GET http://127.0.0.1:8000/health
GET http://127.0.0.1:3000/workspace
```

Results: backend liveness `200`, workspace HTTP `200`.

```text
POST http://127.0.0.1:8000/api/agent/query
```

Live GPT-5.5 results:
- text-only: `status=complete`, `model_used=gpt-5.5`, response `PHASE6_TEXT_ONLY_OK`, `irb=null`
- selected tool: `status=complete`, `model_used=gpt-5.5`, tool step `list_files_v2`, response contained the two current project files, `irb=forge_irb_v2`

## Browser Proof

Browser Use opened `http://127.0.0.1:3000/workspace`.

Observed:
- title: `Workspace | Forge`
- visible status: `Workspace ready`
- browser console error count: `0`

## Deletions / Migrations

No product labels or stored settings were removed in Phase 6. This pass only adds protocol-failure metadata and recovery controls on top of the final Phase 5 axes.

## Remaining Risks

- Full GPT-5.5 create -> test -> use dynamic-tool browser flow is still a Phase 10 final-capability-flow gate, not a Phase 6 requirement.
- The broader repo remains dirty from many existing local WIP streams; this pass stayed scoped to protocol/runtime recovery.
- Test warnings are existing Supabase/FastAPI deprecations.

## Next Phase Readiness

Phase 7 can start. Backend response payloads now have enough typed protocol-failure truth for the action-truth/response-control runtime to represent retry and recovery without guessing.
