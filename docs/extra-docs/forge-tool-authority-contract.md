# Forge Tool Authority Contract

Status: Phase 1 frozen locally.
Date: 2026-04-29.
Depends on: `extra/reports/tool-authority-inventory-latest.md`.

This document freezes the proposed authority model for Forge tools before runtime metadata, filtering, or removal work begins. It is a contract only: no API field, runtime behavior, frontend filter, prompt exposure, or OpenCode source changed in Phase 1.

## Scope

Phase 0 found 74 enabled Forge built-in tools and 18 local OpenCode primitive candidates. This contract assigns every current Forge built-in to exactly one proposed authority class and classifies all current OpenCode primitive candidates as hidden kernel primitives.

Current Phase 0 facts this contract preserves:

- `/api/tools`, `/api/agent/tools`, `ToolManager.list_tools(include_disabled=True)`, `ToolsService.list_tools()`, and direct managed `list_tools(limit=100)` agree on the same 74 Forge built-ins.
- All 74 Forge built-ins are currently `scope_class=system`, `source=builtin`, and enabled.
- The current frontend API default hides 19 vision-term tools unless `includeHidden` is passed, but the current Tools rail passes `includeHidden: true`.
- The current local project/package/live-generated tool count is 0.
- OpenCode registry primitive candidates have 0 exact ID overlap with Forge backend tool IDs.

## Authority Classes

| Class | Meaning | Normal UI visibility | Agent prompt visibility | Permission posture | Replacement rule | Shadowing rule |
| --- | --- | --- | --- | --- | --- | --- |
| `locked_base` | Core Forge-owned base capabilities every project inherits, such as durable file read/write and local test/format helpers. | Visible in Forge inventory and inherited by All/project scopes. | Visible when selected access scope and model/tool mode allow it. | Governed by existing capability envelopes and confirmation policy; current local default remains `ask`. | May be reimplemented behind the same Forge tool ID by the OpenCode kernel only after scope, persistence, and audit semantics are preserved. | Project/package/live-generated tools cannot reuse or override these IDs. |
| `kernel_primitive` | Low-level OpenCode-derived primitives that may power Forge wrappers internally. | Hidden from normal Tools rail, slash/autocomplete, project/package views, and user-facing command lists. | Hidden from normal Forge agent prompts unless a future internal bridge explicitly routes through a Forge wrapper. | Internal-only; must run under Forge-selected user/project/profile scope when bridged. | Can replace implementation internals, never product authority. Public behavior must remain Forge-owned. | Project/package/live-generated tools cannot reuse these names, even if the primitive is hidden. |
| `forge_domain` | Forge product concepts: projects, agents, files as records, items, visions, saved views, store search, model/routing helpers, and inventory summaries. | Visible as Forge-owned inventory unless later metadata marks a narrower product surface. | Visible when relevant to the selected project, permissions, and tool mode. | Capability-bound; mutations still obey capability envelopes, action logging, and the global confirmation mode. | Can call kernel primitives internally, but Forge keeps scope, persistence, and output-truth authority. | Project/package/live-generated tools cannot shadow these IDs; additions must use distinct IDs. |
| `gated_risky` | Built-ins whose primary authority concern is destructive, external, administrative, dynamic-code, package, routing, or high-impact mutation risk. | Visible only with a risk/gated posture in debug or inventory surfaces; normal product UI may hide or badge them. | Exposed only when the active capability envelope, provider/tool mode, and confirmation policy allow it. | Requires explicit confirmation or an equivalent policy grant before execution; never silently auto-runs from project/package shadowing. | May be wrapped, narrowed, or split, but the risky action stays governed by Forge confirmation and audit. | Project/package/live-generated tools cannot reuse these names or create confusing aliases for the same risky action. |
| `project_package` | Future generated, cultivated, installed, or package-provided tools. Phase 0 found none in the current local workspace. | Visible only in All/project/package scopes that inherit or own the tool. | Visible only for active project/package scope and permission posture. | Additive and capability-bound; package metadata must declare risk, source, and confirmation posture. | Cannot replace base/kernel/domain tools; can build higher-level additions on top of Forge APIs. | Must not shadow `locked_base`, `kernel_primitive`, `forge_domain`, `gated_risky`, `compatibility_hidden`, or `deprecated_remove` IDs. |
| `compatibility_hidden` | Legacy aliases or compatibility wrappers kept for old callers while a newer contract exists. | Hidden from normal UI; allowed in developer/debug inventory with replacement metadata. | Hidden by default from normal prompts; only surfaced for explicit compatibility paths. | Should remain callable only where legacy compatibility requires it and should point to replacements. | Replace with the named canonical tool/API before removal. | Cannot be reused by project/package tools until removal and migration are complete. |
| `deprecated_remove` | Deprecated aliases or surfaces with no future product authority beyond migration safety. | Hidden from normal UI and marked for removal after reference checks. | Hidden from prompts. | Block new usage where possible; keep only long enough to avoid breaking known callers. | Remove after reference checks, migration note, and tests prove no live dependency. | Reserved until removal is complete; project/package tools cannot take the name early. |

## Forge Built-In Classifications

Every current Forge built-in from Phase 0 is listed exactly once below.

| Authority class | Count | Current Forge tool IDs |
| --- | ---: | --- |
| `locked_base` | 7 | `format_adapter`, `generate_test_code`, `read_file`, `register_file`, `run_test`, `search_tests`, `write_file` |
| `forge_domain` | 36 | `apply_saved_view`, `capture_viewport`, `create_item`, `create_vision`, `export_model`, `favorite_vision`, `generate_image`, `generate_model`, `get_model_info`, `get_view_state`, `get_vision`, `list_agents_v2`, `list_files_v2`, `list_items_v2`, `list_projects_v2`, `list_saved_views`, `list_tools_v2`, `list_visions_v2`, `promote_item`, `promote_to_vision`, `save_view`, `search_store`, `set_parameter`, `set_routing`, `suggest_parameter_fix`, `summarize_agents`, `summarize_files`, `summarize_items`, `summarize_projects`, `summarize_tools`, `summarize_visions`, `update_file`, `update_item`, `update_view_state`, `update_vision`, `update_vision_metadata` |
| `gated_risky` | 22 | `delete_agent`, `delete_file`, `delete_item`, `delete_saved_view`, `delete_tool`, `delete_vision`, `disable_agent`, `disable_plugin`, `enable_plugin`, `fetch_reference`, `install_package`, `install_store_package`, `read_url`, `register_tool`, `run_custom_test`, `run_script`, `spawn_agent`, `toggle_tool`, `uninstall_plugin`, `update_setting`, `update_tool`, `web_search` |
| `compatibility_hidden` | 8 | `list_agents`, `list_files`, `list_items`, `list_projects`, `list_tools`, `list_visions`, `memory_store`, `suggest_param_fix` |
| `deprecated_remove` | 1 | `register_vision_tool` |
| `project_package` | 0 | None found in Phase 0. |

Classification notes:

- Legacy `list_*` tools are compatibility wrappers because the registry already marks them deprecated/compatibility-only in favor of `list_*_v2` and `summarize_*` inventory contracts.
- `memory_store` is compatibility-hidden because Forge memory now owns durable memory and prompt assembly through `/api/memory/*`; this tool remains legacy scratch memory until later removal work proves it is unused.
- `suggest_param_fix` is compatibility-hidden because it is an alias of `suggest_parameter_fix`.
- `register_vision_tool` is `deprecated_remove` because the current registry describes it as a deprecated alias of `register_tool`.
- `fetch_reference`, `run_custom_test`, and `toggle_tool` are classified as `gated_risky` even though they are not all in the current explicit confirmation-name set; Phase 2/3 should align metadata and confirmation behavior with this contract.

## OpenCode Kernel Primitive Classifications

All current local OpenCode primitive candidates from `dev/engine/src/tool/registry.ts` are classified as `kernel_primitive`:

`invalid`, `question`, `bash`, `read`, `glob`, `grep`, `edit`, `write`, `task`, `webfetch`, `todowrite`, `websearch`, `codesearch`, `skill`, `apply_patch`, `lsp`, `batch`, `plan_exit`.

Kernel primitive rules:

- They are hidden from normal Forge UI, slash/autocomplete, and normal model-facing Forge tool schemas.
- They may only become reachable through a Forge-owned wrapper or backend-owned `/api/runtime/opencode/*` proxy path that binds authenticated user scope and project/profile scope.
- Primitive names are reserved. Project, package, and live-generated tools cannot register exact names such as `read`, `write`, `bash`, `apply_patch`, `websearch`, or `task`.
- Semantic near-overlaps stay Forge-authoritative unless Phase 4 implements a scoped bridge: `read` near `read_file`, `write` near `write_file`, `bash` near `run_script`, and `websearch` near `web_search`.
- `todoread` is not in the current registry return list, but if re-enabled it should enter as `kernel_primitive` by default.

## Visibility Contract

Normal Tools rail behavior after implementation should be explainable from authority metadata:

- Show `locked_base` and relevant `forge_domain` tools in the Forge inventory.
- Show `project_package` tools only in All/project/package scopes where they apply.
- Hide `kernel_primitive`, `compatibility_hidden`, and `deprecated_remove` from normal user inventory.
- Badge or filter `gated_risky` tools so risky actions do not appear equivalent to ordinary inspect/create tools.
- Keep a developer/debug route, if any, clearly separate from normal product inventory and backed by metadata rather than hard-coded frontend name lists.

Agent prompt/tool schema behavior should follow the same contract:

- `locked_base` and `forge_domain` may be prompt-visible when the selected provider/model/tool mode can use them and the active scope permits them.
- `gated_risky` tools require policy and confirmation posture before exposure/execution.
- `project_package` tools are additive and scope-limited.
- `kernel_primitive`, `compatibility_hidden`, and `deprecated_remove` stay hidden from normal prompt catalogs.

## Non-Implementation Boundary

Phase 1 does not:

- Add authority fields to API payloads.
- Change frontend filtering.
- Change agent prompt/tool schema generation.
- Remove, rename, wrap, disable, or import any tool.
- Pull upstream OpenCode changes.

Those actions belong to later phases of `extra/plans/forge-tool-authority-opencode-kernel-plan.md`.
