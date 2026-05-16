# Forge Tool Authority Phase 3 Built-In Reconciliation

Status: Phase 3 complete locally.
Date: 2026-04-30.
Scope: current local workspace only.

This report implements Phase 3 of `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.
It reconciles the current Forge built-in catalog against the frozen Phase 1 authority contract and the Phase 2 metadata surface. It does not pull upstream OpenCode changes, redesign the Tools rail, change model-facing exposure rules, or implement an OpenCode primitive bridge.

## Reconciled Catalog

The current backend catalog still has 74 enabled Forge built-ins, all system-scoped and source-owned by Forge. Every built-in is classified exactly once:

| Authority class | Count | Phase 3 outcome |
| --- | ---: | --- |
| `locked_base` | 7 | Kept visible as the inherited Forge base set. |
| `forge_domain` | 36 | Kept visible as Forge product/domain tools. |
| `gated_risky` | 22 | Kept but aligned with the confirmation gate posture. |
| `compatibility_hidden` | 8 | Kept hidden with replacement metadata for old callers. |
| `deprecated_remove` | 1 | Kept hidden and marked `remove_after_reference_checks`; not removed in Phase 3 because references still exist. |
| `project_package` | 0 | No current project/package/generated tools were found in the global built-in set. |
| `kernel_primitive` | 0 | OpenCode primitive names remain reserved and absent from the Forge built-in catalog. |

Compatibility-hidden tools:

`list_agents`, `list_files`, `list_items`, `list_projects`, `list_tools`, `list_visions`, `memory_store`, `suggest_param_fix`.

Deprecated-remove tool:

`register_vision_tool`.

## Runtime Changes

- `tools/runtime/tool_authority.py` now exposes the reserved project-tool name set, combining all Forge built-ins and all current OpenCode kernel primitive IDs.
- `tools/runtime/tool_executor.py` blocks dynamic/project/package tool registration from using reserved Forge or OpenCode kernel names, including case-insensitive attempts such as `Apply_Patch`.
- `tools/runtime/tool_confirmation.py` now treats the frozen `gated_risky` class as confirmation-requiring when runtime permissions resolve to `ask`.
- The copied confirmation-name sets in the split runtime modules were updated to include the Phase 1 contract gaps: `fetch_reference`, `run_custom_test`, and `toggle_tool`.

## Reference Checks And Removal Decision

No built-in tool was removed in Phase 3.

Reference checks found active tests and compatibility paths for the hidden/deprecated aliases, especially the legacy `list_*` inventory wrappers, `memory_store`, `suggest_param_fix`, and `register_vision_tool`. That means Phase 3 keeps them callable for legacy compatibility while hiding them from normal UI/prompt metadata and preserving replacement/deprecation targets.

`register_vision_tool` remains `deprecated_remove` with `deprecation_target=remove_after_reference_checks`; actual removal is deferred until a later pass proves no live caller depends on it.

## Direct Tool Scope

The existing `/api/agent/tool` and `/api/agent/tool-call` scope boundary remains intact. Direct execution still binds the authenticated user, validates any supplied `project_id`, and runs against the user/project-scoped runtime. The Phase 3 verification reran the focused direct-tool scoping regression.

## Verification

Passed:

- `python -m py_compile tools/runtime/tool_authority.py tools/runtime/tool_confirmation.py tools/runtime/tool_executor.py tools/runtime/tool_audit.py tools/runtime/tool_registry.py tools/runtime/tool_sandbox.py dev/tests/test_tool_authority_phase3_reconciliation.py`
- `python -m pytest dev/tests/test_tool_authority_phase3_reconciliation.py -q` (`9 passed, 1 warning`)
- `python -m pytest dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_tool_authority_phase3_reconciliation.py -q` (`12 passed, 1 warning`)
- `python -m pytest dev/tests/test_direct_agent_tool_scoping.py -q` (`2 passed, 5 warnings`)
- `python -m ruff check tools/runtime/tool_authority.py tools/runtime/tool_confirmation.py tools/runtime/tool_executor.py tools/runtime/tool_audit.py tools/runtime/tool_registry.py tools/runtime/tool_sandbox.py dev/tests/test_tool_authority_phase3_reconciliation.py`

## Phase 3 Gate

Phase 3 is complete because:

- Every backend built-in is kept visible, kept hidden, gated risky, or deprecated-remove with metadata proof.
- No backend built-in remains unclassified.
- The deprecated alias is not removed without reference-check proof.
- Dynamic/project/package tools cannot shadow Forge built-ins or OpenCode kernel primitive names.
- All gated-risky tools now require confirmation when runtime permission policy asks.
- Direct `/api/agent/tool` scoping regressions still pass.

Deferred to later phases:

- Phase 4: OpenCode kernel primitive boundary and bridge decisions.
- Phase 5: Tools rail UI alignment.
- Phase 6: model-facing agent tool exposure alignment.
- Phase 7: full catalog/UI/agent/runtime verification gate.
