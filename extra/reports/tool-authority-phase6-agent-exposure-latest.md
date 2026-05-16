# Tool Authority Phase 6 Agent Exposure Report

Date: 2026-04-30.
Status: Passed locally.
Plan: `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.

## Scope

Phase 6 made normal model-facing tool exposure match the frozen authority contract.

Implemented:

- `tools/runtime/tool_authority.py` now defines the model-prompt-visible authority classes and states, plus `is_model_prompt_visible_tool(...)`.
- `tools/runtime/tool_registry.py` now defaults `ToolManager.get_tool_schemas()` to prompt-visible tools only, while `get_tool_schemas(include_hidden=True)` preserves the full compatibility/debug schema inventory.
- `tools/runtime/tool_confirmation.py` now filters capability-matrix `tool_exposure` rows for model-facing surfaces: `agent_prompt`, `react_runtime`, `external_adapter`, and `turn_orchestrator`.
- `dev/tests/test_tool_authority_phase6_agent_exposure.py` covers default model schema filtering, full-schema compatibility inventory, scoped project-package visibility, model-facing capability matrices, `/api/agent/tools`, and React native/text provider payloads.

Not changed:

- No Tools rail UI polish.
- No provider catalog or models.dev behavior changes.
- No OpenCode upstream pull.
- No public exposure of raw OpenCode kernel primitives.
- No new multi-agent orchestration.
- No deletion of compatibility or deprecated tool handlers.

## Counts

Full local Forge built-in inventory remains unchanged:

| Surface | Count | Notes |
| --- | ---: | --- |
| Full `ToolManager.list_tools(include_disabled=True)` / `get_tool_schemas(include_hidden=True)` inventory | 74 | 7 `locked_base`, 36 `forge_domain`, 22 `gated_risky`, 8 `compatibility_hidden`, 1 `deprecated_remove` |
| Normal model-facing schemas and prompt capability matrix | 65 | 7 `locked_base`, 36 `forge_domain`, 22 `gated_risky` |
| Current `project_package` tools in focused local tests | 0 globally, scoped additions allowed | Project/package tools remain visible only in active scope |
| OpenCode kernel primitive candidates | 18 hidden/reserved | Not present in normal Forge model-facing catalogs |

Hidden from normal model-facing catalogs:

- Compatibility aliases: `list_agents`, `list_files`, `list_items`, `list_projects`, `list_tools`, `list_visions`, `memory_store`, `suggest_param_fix`.
- Deprecated alias: `register_vision_tool`.
- OpenCode primitive names such as `bash`, `read`, `write`, `apply_patch`, `websearch`, `task`, and the rest of `OPENCODE_KERNEL_PRIMITIVES`.

Still exposed to normal tool-capable models:

- `locked_base` tools such as `read_file` and `write_file`.
- `forge_domain` tools such as `list_tools_v2`, `create_item`, `save_view`, and `generate_image`.
- `gated_risky` tools such as `run_script`, `register_tool`, `delete_file`, and `web_search`; execution still runs through Forge confirmation policy.

## Verification

Passed:

- `python -m pytest dev/tests/test_tool_authority_phase6_agent_exposure.py -q` (`6 passed, 5 warnings`)
- `python -m pytest dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_tool_authority_phase3_reconciliation.py dev/tests/test_tool_authority_phase4_kernel_boundary.py -q` (`17 passed, 5 warnings`)
- `python -m pytest dev/tests/test_direct_agent_tool_scoping.py -q` (`2 passed, 5 warnings`)
- `python -m pytest dev/tests/test_provider_registry.py -q` (`22 passed, 1 warning`)
- `python -m pytest dev/tests/test_phase4_external_adapter_framework.py::test_phase4_api_exposes_external_connector_routes_and_reference_adapter_switch -q` (`1 passed, 5 warnings`)
- `python -m pytest dev/tests/test_self_crud_e2e.py::test_phase10_agent_tools_route_matches_runtime_contracts -q` (`1 passed, 5 warnings`)
- `python -m pytest dev/tests/test_cross_brain_consistency.py::test_phase10_tool_discovery_is_brain_agnostic_across_registry_brains -q` (`1 passed, 5 warnings` when run serially; an earlier parallel run collided on shared global agent runtime state)
- `python -m ruff check tools/runtime/tool_authority.py tools/runtime/tool_registry.py tools/runtime/tool_confirmation.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_phase3_inventory_kernel.py dev/tests/test_cross_brain_consistency.py dev/tests/test_phase4_external_adapter_framework.py dev/tests/test_self_crud_e2e.py`
- `python -m py_compile tools/runtime/tool_authority.py tools/runtime/tool_registry.py tools/runtime/tool_confirmation.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_cross_brain_consistency.py dev/tests/test_phase4_external_adapter_framework.py dev/tests/test_self_crud_e2e.py`

Warnings were existing dependency/framework deprecations from Supabase/FastAPI test startup, not Phase 6 assertion failures.

## Residual Risks

- Phase 7 still needs the full cross-surface verification gate, including frontend ToolsTab/QueryBar checks, final count documentation, and live `/workspace` browser verification.
- Compatibility-hidden tools are still callable by direct explicit execution where legacy paths require them; Phase 6 only removes them from normal model-facing catalogs.
- Engine primitive bridge work remains deferred until a future pass can preserve Forge scope, persistence, permission, and audit semantics.
