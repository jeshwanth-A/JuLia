# Forge Tool Authority Phase 0 Inventory Freeze

Status: Phase 0 complete.
Date: 2026-04-29.
Scope: current local workspace only.

This report implements Phase 0 of `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.
It is an inventory freeze only: no tool behavior was deleted, hidden, wrapped, renamed, or imported from upstream OpenCode.

## Audit Method

- Queried `GET /api/tools` through the FastAPI app with the local dev-bypass user.
- Queried `GET /api/agent/tools` through the FastAPI app with the local dev-bypass user.
- Queried direct runtime inventory with `ToolManager.list_tools(include_disabled=True)`.
- Queried direct managed tool execution with `list_tools` at the maximum accepted limit, `limit=100`.
- Tried the requested high-limit probe with `limit=1000`; the current schema rejects it because `limit` has `maximum=100`.
- Queried `GET /api/projects`, then `GET /api/tools?project_id=...` for each local project that the current Tools rail would target.
- Inspected the frontend filters in `dev/frontend/src/lib/api.ts` and `dev/frontend/src/components/workspace/ToolsTab.tsx`.
- Inspected local OpenCode registry source at `dev/engine/src/tool/registry.ts`.
- Inspected current permission defaults from `ToolManager.get_tool_permission_defaults()`.

## Count Summary

| Surface | Count | Notes |
| --- | ---: | --- |
| Backend `GET /api/tools` | 74 | Management/catalog payload. Every tool has `scope_class=system`. |
| Backend `GET /api/agent/tools` | 74 | Model-facing schema payload. Same IDs as `/api/tools`, but it omits management metadata such as `scope_class`, `category`, `project_id`, `package_id`, and `is_dynamic`. |
| `ToolManager.list_tools(include_disabled=True)` | 74 | Same IDs as `/api/tools`. |
| Direct managed `list_tools`, `limit=100` | 74 | Same IDs as `/api/tools`; no truncation because current count is below 100. |
| `ToolsService.list_tools()` | 74 | Same IDs as `/api/tools`. |
| Frontend API default visible list | 55 | `listTools()` without `includeHidden` filters 19 vision-term tools in `api.ts`. |
| Current Tools rail `Forge` visible list | 74 | `ToolsTab` calls `includeHidden: true` and dedupes system tools by ID. |
| Current Tools rail `All` visible list | 74 | Locked base tools only in this local state; no project additions found. |
| Current project chip `test 3` | 74 | Project `3b988b3c-43e4-4f61-9308-4357033659d1`; 0 non-system additions. |
| Current project chip `beta` | 74 | Project `408c7249-4ccf-41c1-b787-1e24ca5ef6bb`; 0 non-system additions. |
| OpenCode registry primitive candidates | 18 | Source-order list from `registry.ts`; excludes custom plugin tools. `todoread` is defined/imported but commented out of the registry return list. |

## Backend Breakdown

| Field | Counts |
| --- | --- |
| `scope_class` | `system=74` |
| `category` | `agent=42`, `design=2`, `execution=2`, `filesystem=2`, `memory=1`, `model=3`, `research=2`, `store=2`, `test=4`, `utility=1`, `vision=13` |
| `tool_type` | `system=65`, `vision=9` |
| `interaction_type` | `configure=63`, `choose=8`, `toggle=3` |
| `enabled` | `true=74` |
| `source` | `builtin=74` |
| Resolved permission mode | `ask=74` from current `plugin.tools.permissions = {"*": "ask"}` |
| Confirmation mode | `tiered` |

## Raw Global Tool List

All current non-project/global tools are listed once below. Every row is currently `scope_class=system`, `source=builtin`, `enabled=true`, and resolved permission mode `ask`.

| Tool ID | Category | Tool Type | Interaction | Requires Model | Hidden By Default `listTools()` |
| --- | --- | --- | --- | --- | --- |
| `apply_saved_view` | vision | vision | configure | no | yes |
| `capture_viewport` | vision | system | toggle | no | yes |
| `create_item` | agent | system | configure | no | no |
| `create_vision` | vision | vision | configure | no | yes |
| `delete_agent` | agent | system | configure | no | no |
| `delete_file` | agent | system | configure | no | no |
| `delete_item` | agent | system | configure | no | no |
| `delete_saved_view` | agent | system | configure | no | no |
| `delete_tool` | agent | system | configure | no | no |
| `delete_vision` | agent | system | configure | no | yes |
| `disable_agent` | agent | system | configure | no | no |
| `disable_plugin` | agent | system | configure | no | no |
| `enable_plugin` | agent | system | configure | no | no |
| `export_model` | model | system | choose | yes | no |
| `favorite_vision` | agent | system | configure | no | yes |
| `fetch_reference` | vision | system | configure | no | yes |
| `format_adapter` | utility | system | configure | no | no |
| `generate_image` | vision | system | configure | no | yes |
| `generate_model` | vision | system | configure | no | yes |
| `generate_test_code` | test | system | choose | no | no |
| `get_model_info` | model | system | toggle | yes | no |
| `get_view_state` | agent | system | configure | no | no |
| `get_vision` | agent | system | configure | no | yes |
| `install_package` | execution | system | choose | no | no |
| `install_store_package` | store | system | configure | no | no |
| `list_agents` | agent | system | toggle | no | no |
| `list_agents_v2` | agent | system | configure | no | no |
| `list_files` | agent | system | configure | no | no |
| `list_files_v2` | agent | system | configure | no | no |
| `list_items` | agent | system | configure | no | no |
| `list_items_v2` | agent | system | configure | no | no |
| `list_projects` | agent | system | configure | no | no |
| `list_projects_v2` | agent | system | configure | no | no |
| `list_saved_views` | agent | system | configure | no | no |
| `list_tools` | agent | system | configure | no | no |
| `list_tools_v2` | agent | system | configure | no | no |
| `list_visions` | agent | system | choose | no | yes |
| `list_visions_v2` | agent | system | configure | no | yes |
| `memory_store` | memory | system | configure | no | no |
| `promote_item` | vision | vision | configure | no | yes |
| `promote_to_vision` | vision | vision | configure | no | yes |
| `read_file` | filesystem | system | configure | no | no |
| `read_url` | research | system | configure | no | no |
| `register_file` | agent | system | configure | no | no |
| `register_tool` | agent | system | configure | no | no |
| `register_vision_tool` | vision | vision | configure | no | yes |
| `run_custom_test` | test | system | choose | no | no |
| `run_script` | execution | system | choose | no | no |
| `run_test` | test | system | configure | no | no |
| `save_view` | vision | vision | configure | no | yes |
| `search_store` | store | system | configure | no | no |
| `search_tests` | test | system | configure | no | no |
| `set_parameter` | model | system | configure | yes | no |
| `set_routing` | agent | system | choose | no | no |
| `spawn_agent` | agent | system | configure | no | no |
| `suggest_param_fix` | design | system | configure | yes | no |
| `suggest_parameter_fix` | design | system | configure | yes | no |
| `summarize_agents` | agent | system | configure | no | no |
| `summarize_files` | agent | system | configure | no | no |
| `summarize_items` | agent | system | configure | no | no |
| `summarize_projects` | agent | system | configure | no | no |
| `summarize_tools` | agent | system | configure | no | no |
| `summarize_visions` | agent | system | configure | no | yes |
| `toggle_tool` | agent | system | configure | no | no |
| `uninstall_plugin` | agent | system | configure | no | no |
| `update_file` | agent | system | configure | no | no |
| `update_item` | agent | system | configure | no | no |
| `update_setting` | agent | system | choose | no | no |
| `update_tool` | agent | system | configure | no | no |
| `update_view_state` | vision | vision | configure | no | yes |
| `update_vision` | vision | vision | configure | no | yes |
| `update_vision_metadata` | vision | vision | configure | no | yes |
| `web_search` | research | system | configure | no | no |
| `write_file` | filesystem | system | configure | no | no |

## Frontend Hidden And Visible Lists

`dev/frontend/src/lib/api.ts` treats a tool as hidden by default when any of `id`, `name`, `description`, `category`, or `tool_type` contains a vision term. That default filter hides these 19 tools when callers do not pass `includeHidden: true`:

`apply_saved_view`, `capture_viewport`, `create_vision`, `delete_vision`, `favorite_vision`, `fetch_reference`, `generate_image`, `generate_model`, `get_vision`, `list_visions`, `list_visions_v2`, `promote_item`, `promote_to_vision`, `register_vision_tool`, `save_view`, `summarize_visions`, `update_view_state`, `update_vision`, `update_vision_metadata`.

`dev/frontend/src/components/workspace/ToolsTab.tsx` currently bypasses that filter by calling `listTools({ includeHidden: true })`.
With the current local projects, the visible Tools rail lists are:

| Rail Scope | Visible Count | Visible List |
| --- | ---: | --- |
| `Forge` | 74 | Same as the raw global list above. |
| `All` | 74 | Same as the raw global list above; no project/package/live-generated additions were found. |
| `test 3` | 74 | Same as the raw global list above; no project-specific additions were found. |
| `beta` | 74 | Same as the raw global list above; no project-specific additions were found. |

## Permission Defaults

Current local permission payload:

```json
{
  "*": "ask"
}
```

Current confirmation mode is `tiered`. Because `*` resolves to `ask`, every listed tool has resolved permission mode `ask`.
The runtime confirmation gate is still narrower than that mode: package tools, dynamic tools, administrative tools, `delete_*` tools, and the explicit confirmation-name set below require approval when no approval override is present.

Explicit confirmation-name set:

`delete_agent`, `delete_file`, `delete_item`, `delete_saved_view`, `delete_tool`, `delete_vision`, `disable_agent`, `disable_plugin`, `enable_plugin`, `install_package`, `install_store_package`, `read_url`, `register_tool`, `register_vision_tool`, `run_script`, `spawn_agent`, `uninstall_plugin`, `update_setting`, `update_tool`, `web_search`.

## OpenCode Registry Primitive IDs

Source: `dev/engine/src/tool/registry.ts`.

Source-order primitive candidates currently returned by the registry code path:

`invalid`, `question`, `bash`, `read`, `glob`, `grep`, `edit`, `write`, `task`, `webfetch`, `todowrite`, `websearch`, `codesearch`, `skill`, `apply_patch`, `lsp`, `batch`, `plan_exit`.

Conditional notes from the registry:

| OpenCode ID | Condition |
| --- | --- |
| `question` | Enabled for app/cli/desktop clients or `OPENCODE_ENABLE_QUESTION_TOOL`. |
| `websearch` | Model-facing only for the OpenCode provider or `OPENCODE_ENABLE_EXA`. |
| `codesearch` | Model-facing only for the OpenCode provider or `OPENCODE_ENABLE_EXA`. |
| `apply_patch` | Model-facing for supported `gpt-*` non-oss, non-gpt-4 model IDs; `edit` and `write` are filtered out in that case. |
| `edit` | Model-facing except when `apply_patch` is selected for the model. |
| `write` | Model-facing except when `apply_patch` is selected for the model. |
| `lsp` | Enabled by `OPENCODE_EXPERIMENTAL_LSP_TOOL`. |
| `batch` | Enabled when `config.experimental.batch_tool` is true. |
| `plan_exit` | Enabled by `OPENCODE_EXPERIMENTAL_PLAN_MODE` for CLI clients. |

`todoread` is defined and imported in the local engine source, but it is commented out of the registry return list, so it is not counted as a current registry primitive candidate.
Custom OpenCode tools may also come from `Config.directories()` files matching `{tool,tools}/*.{js,ts}` or plugin-provided tool definitions; this Phase 0 freeze found no exact overlap with Forge's 74 backend tool IDs.

## Overlap Table

| Comparison | Count | IDs / Notes |
| --- | ---: | --- |
| `/api/tools` minus `/api/agent/tools` | 0 | Same IDs. |
| `/api/agent/tools` minus `/api/tools` | 0 | Same IDs. |
| `/api/tools` minus direct managed `list_tools` | 0 | Same IDs. |
| Direct managed `list_tools` minus `/api/tools` | 0 | Same IDs. |
| `/api/tools` minus `ToolsService.list_tools()` | 0 | Same IDs. |
| `ToolsService.list_tools()` minus `/api/tools` | 0 | Same IDs. |
| Exact Forge/OpenCode ID overlap | 0 | No exact shared tool IDs. |
| OpenCode-only primitive IDs | 18 | `invalid`, `question`, `bash`, `read`, `glob`, `grep`, `edit`, `write`, `task`, `webfetch`, `todowrite`, `websearch`, `codesearch`, `skill`, `apply_patch`, `lsp`, `batch`, `plan_exit`. |
| Forge-only backend IDs | 74 | All raw global Forge IDs listed above. |

Semantic near-overlaps exist but are not exact ID overlaps: OpenCode `read` maps conceptually near Forge `read_file`, OpenCode `write` near Forge `write_file`, OpenCode `websearch` near Forge `web_search`, and OpenCode `bash` near Forge `run_script`. Phase 0 does not classify or reconcile those; that belongs to later phases.

## Known Mismatch Notes

1. The backend catalog and agent schema surfaces agree on IDs and counts, but not on metadata shape. `/api/tools` is the richer management inventory; `/api/agent/tools` is the model-facing schema list.
2. The direct managed `list_tools` tool cannot accept `limit=1000`; current schema caps `limit` at 100. Today this still returns all tools because the count is 74, but future inventories above 100 will need pagination or another audit path.
3. `listTools()` in the frontend API defaults to hiding 19 vision-term tools. The Tools rail does not apply that hiding because it passes `includeHidden: true`.
4. The current local Tools rail has no project/package/live-generated additions. Both visible local projects return the same 74 system tools and 0 non-system tools.
5. OpenCode primitive IDs are currently separate from Forge backend tool IDs. There is no exact ID overlap, only semantic overlap that later phases must classify.
6. No upstream OpenCode pull was performed in this Phase 0 pass.

## Phase 0 Gate

Phase 0 is complete because this report:

- Captures backend `/api/tools`, backend `/api/agent/tools`, direct manager inventory, direct managed `list_tools`, current Tools rail behavior, frontend hidden filtering, permission defaults, and local OpenCode registry IDs.
- Lists all current non-project/global Forge tools exactly once.
- Lists current OpenCode primitive candidates separately from Forge tools.
- Explains every count difference found in this local workspace.
- Leaves behavior unchanged for later authority-contract and implementation phases.
