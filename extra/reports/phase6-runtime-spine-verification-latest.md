# Phase 6 Runtime Spine Verification

- Generated: `2026-04-15T08:42:14+00:00`
- Status: `passed`
- Command: `C:\Users\jeshw\AppData\Local\Programs\Python\Python310\python.exe -m pytest -q dev/tests/test_phase0_orchestration_regression.py dev/tests/test_phase1_visibility_firewall.py dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_phase4_selection_scope.py dev/tests/test_phase5_behavior_regressions.py dev/tests/test_phase6_task_graph_kernel.py`

## Focused Coverage

| Area | Expectation | Covered by |
| --- | --- | --- |
| interaction round-trip and continuation | Canonical response_interaction applies state patches, rehydrates the active canvas, and continues the same work item by default. | dev/tests/test_phase4_response_interaction_contract.py::test_phase4_api_routes_apply_and_continue_response_interaction<br>dev/tests/test_phase5_behavior_regressions.py::test_phase5_response_interaction_rehydrates_media_and_continues_after_user_steering |
| proposal and execution-scope inheritance | Approved scope is reused across follow-up turns and still hard-blocks out-of-scope execution. | dev/tests/test_phase4_selection_scope.py::test_phase4_proposal_manager_reuses_locked_scope_across_follow_up_turns<br>dev/tests/test_phase4_selection_scope.py::test_phase4_tool_manager_enforces_current_execution_scope |
| task-graph planning and scheduler governance | Graphs are planned before execution, parallel reads batch safely, and conflicting writes serialize. | dev/tests/test_phase6_task_graph_kernel.py::test_phase4_task_graph_service_plans_graph_before_governed_execution<br>dev/tests/test_phase6_task_graph_kernel.py::test_phase6_scheduler_batches_parallel_reads_and_serializes_conflicting_writes |
| child-agent envelope and governed golden path | Child scope narrows to the parent envelope and a governed continuation turn reconciles child work into the final task graph and response envelope. | dev/tests/test_phase6_task_graph_kernel.py::test_phase6_child_agent_envelope_narrows_scope_and_output_contract<br>dev/tests/test_phase6_task_graph_kernel.py::test_phase6_governed_turn_golden_path_locks_scope_reuses_canvas_and_reconciles_child_work |
| public/private payload firewall and compatibility window | Canonical envelope fields remain user-safe while legacy response/steps compatibility fields stay in sync during migration. | dev/tests/test_phase1_visibility_firewall.py::test_agent_service_query_returns_safe_public_payload_and_safe_compat_steps<br>dev/tests/test_phase1_visibility_firewall.py::test_agent_service_dual_shape_payload_keeps_legacy_fields_in_sync_with_canonical_envelope |
| output normalization and route-candidate hygiene | Agent outputs normalize cleanly from mappings or dataclasses, and RouteCandidateRecord survives export/import into turn-intent payloads. | dev/tests/test_phase6_task_graph_kernel.py::test_phase6_agent_service_accepts_dataclass_agent_output<br>dev/tests/test_phase6_task_graph_kernel.py::test_phase6_route_candidate_records_round_trip_through_turn_intent_contract |

## Focused Targets

- `dev/tests/test_phase0_orchestration_regression.py`
- `dev/tests/test_phase1_visibility_firewall.py`
- `dev/tests/test_phase4_response_interaction_contract.py`
- `dev/tests/test_phase4_selection_scope.py`
- `dev/tests/test_phase5_behavior_regressions.py`
- `dev/tests/test_phase6_task_graph_kernel.py`

## Pytest Output

### stdout

```text
.............................................................            [100%]
============================== warnings summary ===============================
..\..\..\AppData\Local\Programs\Python\Python310\lib\site-packages\supabase\__init__.py:1
  C:\Users\jeshw\AppData\Local\Programs\Python\Python310\lib\site-packages\supabase\__init__.py:1: DeprecationWarning: The `gotrue` package is deprecated, is not going to receive updates in the future. Please, use `supabase_auth` instead.
    from gotrue.errors import (

dev\backend\main.py:316
  C:\Users\jeshw\Downloads\dev\JuLia\dev\backend\main.py:316: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    @app.on_event("startup")

..\..\..\AppData\Local\Programs\Python\Python310\lib\site-packages\fastapi\applications.py:4495
..\..\..\AppData\Local\Programs\Python\Python310\lib\site-packages\fastapi\applications.py:4495
  C:\Users\jeshw\AppData\Local\Programs\Python\Python310\lib\site-packages\fastapi\applications.py:4495: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    return self.router.on_event(event_type)

dev\backend\main.py:325
  C:\Users\jeshw\Downloads\dev\JuLia\dev\backend\main.py:325: DeprecationWarning: 
          on_event is deprecated, use lifespan event handlers instead.
  
          Read more about it in the
          [FastAPI docs for Lifespan Events](https://fastapi.tiangolo.com/advanced/events/).
          
    @app.on_event("shutdown")

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
61 passed, 5 warnings in 131.74s (0:02:11)
```

### stderr

```text
(empty)
```
