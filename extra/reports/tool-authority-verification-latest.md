# Tool Authority Phase 7 Verification Gate

Date: 2026-05-01.
Status: Passed locally.
Plan: `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.

## Scope

Phase 7 verifies that the Forge tool catalog, normal Tools rail, model-facing agent exposure, and runtime permission/scoping paths agree after Phases 4, 5, and 6.

This pass did not add features, change schemas, change the OpenCode kernel bridge, expose hidden kernel primitives, or clean unrelated dirty-tree work. No test fixes were required.

OpenAPI export was not run because this phase made no API schema changes. Engine-focused bridge tests beyond the existing OpenCode proxy/kernel-boundary regression were not added because no kernel bridge code changed in this phase.

## Verified Counts

| Surface | Count | Proof |
| --- | ---: | --- |
| Full Forge built-in inventory | 74 | `ToolManager.list_tools(include_disabled=True)` |
| Public/UI-visible authority set | 65 | Live count probe plus Browser Use Tools rail verification |
| Normal model-facing tool schemas | 65 | `ToolManager.get_tool_schemas()` |
| Model-facing capability matrix | 65 | `get_capability_matrix(surface="react_runtime")` |
| `locked_base` | 7 | Authority metadata |
| `forge_domain` | 36 | Authority metadata |
| `gated_risky` | 22 | Authority metadata and confirmation posture tests |
| `compatibility_hidden` | 8 | Authority metadata; hidden from normal UI/model catalogs |
| `deprecated_remove` | 1 | Authority metadata; hidden from normal UI/model catalogs |
| OpenCode kernel primitive candidates | 18 | `OPENCODE_KERNEL_PRIMITIVES`; hidden/reserved, not Forge public inventory |
| Global `project_package` tools | 0 | Current local global catalog; scoped additions remain allowed |

Exact live count probe:

```json
{
  "authority_counts": {
    "compatibility_hidden": 8,
    "deprecated_remove": 1,
    "forge_domain": 36,
    "gated_risky": 22,
    "locked_base": 7
  },
  "capability_matrix_count": 65,
  "full_count": 74,
  "opencode_kernel_primitive_count": 18,
  "project_package_global_count": 0,
  "prompt_visible_count": 65,
  "schema_count": 65,
  "ui_public_count": 65
}
```

## Verification Commands

Passed:

- `python -m pytest dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_tool_authority_phase3_reconciliation.py dev/tests/test_tool_authority_phase4_kernel_boundary.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_direct_agent_tool_scoping.py dev/tests/test_opencode_runtime_isolation.py -q` (`31 passed, 5 warnings`)
- `python -m pytest dev/tests/test_provider_registry.py dev/tests/test_phase4_external_adapter_framework.py::test_phase4_api_exposes_external_connector_routes_and_reference_adapter_switch dev/tests/test_self_crud_e2e.py::test_phase10_agent_tools_route_matches_runtime_contracts dev/tests/test_cross_brain_consistency.py::test_phase10_tool_discovery_is_brain_agnostic_across_registry_brains -q` (`25 passed, 5 warnings`)
- `npm test -- src/components/workspace/ToolsTab.test.tsx src/components/workspace/QueryBar.test.tsx src/lib/api.test.ts --pool=threads --poolOptions.threads.singleThread=true` (`42 passed`; existing QueryBar `act(...)` warnings only)
- `npm run typecheck` (passed)

Warnings were the existing Supabase/FastAPI deprecation warnings and existing frontend test `act(...)` warnings, not Phase 7 assertion failures.

## Live Workspace Verification

Isolated verification services were used because the pre-existing `:8000` backend listener timed out during health checks.

- Backend: `python -m uvicorn dev.backend.main:app --host 127.0.0.1 --port 8017`
- Frontend: `npm run dev -- --hostname 127.0.0.1 --port 3017` with frontend API/OpenCode env values pointed at `http://127.0.0.1:8017`
- Backend health: `GET http://127.0.0.1:8017/health` returned `200`
- Frontend route: `GET http://127.0.0.1:3017/workspace` returned `200` after first compile
- Browser Use opened `http://127.0.0.1:3017/workspace` and saw title `Workspace | Forge`
- Existing project `test 3` was selected, then the Context rail Tools tab was opened
- `Forge`, `All`, `beta`, and `test 3` tool scopes each showed `Visible 65`, `Locked 7`, `Domain 36`, and `Gated 22`
- Visible code rows numbered `65`; `read_file`, `generate_image`, and `run_script` were present
- Hidden/internal IDs `bash`, `list_files`, `register_vision_tool`, `apply_patch`, and `websearch` were absent from visible code rows
- Searching `bash` returned `Visible 0` and no `bash` code row
- Browser console error count was `0`

The isolated backend was stopped after verification. Its final `KeyboardInterrupt` / cancelled lifespan lines came from stopping the verification server after the gate had passed, not from an application failure.

## Residual Risks

- Compatibility-hidden tools remain callable by explicit legacy/direct paths where compatibility still requires them; Phase 6/7 only prove they are absent from normal UI and model-facing catalogs.
- Raw OpenCode kernel primitives remain reserved and hidden. Any future bridge that replaces Forge low-level implementations still must preserve Forge scope, confirmation, persistence, and audit semantics.
- Dynamic `project_package` tool generation/store redesign remains future work; the current global catalog has zero project-package tools, while scoped additions remain allowed.
- Phase 8 documentation freeze is now complete in `GLANCE.md`, `extra/docs/forge-opencode-execution-kernel.md`, `extra/plans/forge-tool-authority-opencode-kernel-plan.md`, and `extra/reports/tool-authority-phase8-documentation-freeze-latest.md`; it did not change the Phase 7 behavioral proof.

## Deferred Tools

- OpenCode primitives: `invalid`, `question`, `bash`, `read`, `glob`, `grep`, `edit`, `write`, `task`, `webfetch`, `todowrite`, `websearch`, `codesearch`, `skill`, `apply_patch`, `lsp`, `batch`, `plan_exit`.
- Compatibility aliases: `list_agents`, `list_files`, `list_items`, `list_projects`, `list_tools`, `list_visions`, `memory_store`, `suggest_param_fix`.
- Deprecated alias: `register_vision_tool`.
