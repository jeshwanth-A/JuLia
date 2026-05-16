# Forge / OpenCode Execution Kernel Decision

Status: active direction, documentation-frozen through Phase 8 of `extra/plans/forge-tool-authority-opencode-kernel-plan.md`. This document records implemented local tool-authority truth after the Phase 7 verification gate; it does not claim future bridge migrations or dynamic package-tool work are complete.

## Decision

Forge should use the OpenCode-derived embedded engine as the low-level execution and provider kernel instead of trying to outbuild that substrate from scratch.

Forge should keep owning the product brain:

- request capture and continuity
- project/session/work-item state
- memory and compaction
- IRB/response controls
- capability envelopes and confirmation policy
- package and cultivated tool lifecycle
- audit, verification, and user-visible governance

The useful split is:

```text
OpenCode-derived kernel: low-level execution, provider/model plumbing, hardened primitive tools
Forge runtime: product semantics, scope, permission, persistence, orchestration, verification
Project cultivation: generated or installed tools that add capability without replacing the locked base
```

## Frozen Tool Authority State

As of the Phase 8 documentation freeze, the final verified local counts are:

| Surface or class | Count | Normal UI exposure | Normal model-facing exposure |
| --- | ---: | --- | --- |
| Full Forge built-in inventory | 74 | Developer/debug/full inventory only | `get_tool_schemas(include_hidden=True)` compatibility/debug path |
| Normal visible/model-facing set | 65 | Visible in the Tools rail | Visible to normal prompt/tool-schema surfaces |
| `locked_base` | 7 | Visible | Visible when scope and tool mode allow |
| `forge_domain` | 36 | Visible | Visible when scope and tool mode allow |
| `gated_risky` | 22 | Visible with gated/risk posture | Visible only with Forge confirmation policy still governing execution |
| `compatibility_hidden` | 8 | Hidden from normal UI/search | Hidden from normal prompts/catalogs |
| `deprecated_remove` | 1 | Hidden from normal UI/search | Hidden from normal prompts/catalogs |
| OpenCode `kernel_primitive` candidates | 18 | Reserved and hidden | Reserved and hidden unless a future Forge-owned bridge wraps them |
| Global `project_package` tools | 0 | None in the current global catalog | None in the current global catalog |

The Phase 7 proof lives in `extra/reports/tool-authority-verification-latest.md`. Phase 8 changed documentation only.

## Tool Authority Layers

### 1. Locked Base Tools

These are the non-negotiable execution primitives. They should be curated, versioned, and hard to shadow. Over time this layer should move toward the OpenCode kernel's mature file/search/shell/git-style primitives where they fit Forge's safety model.

Locked does not mean always enabled. It means project tools cannot replace their identity or bypass their policy path.

### 2. Forge Domain Tools

Forge-owned tools express product concepts that OpenCode should not own directly: projects, files as runtime records, memory, IRB actions, work items, package lifecycle, account scope, billing, and policy. These tools may call the kernel underneath, but Forge remains the authority for scope and persistence.

### 3. Project And Package Tools

Cultivated tools are generated, installed, or package-provided capabilities. They are additive. They live under project/package scope, need permission metadata, and must not shadow locked base tools.

## Phase 4 Kernel Boundary

Phase 4 keeps all current local OpenCode primitive candidates hidden as `kernel_primitive` names and records their Forge owner before any wrapper replacement happens. The current boundary table lives in `tools/runtime/tool_authority.py` and the latest report is `extra/reports/tool-authority-phase4-kernel-boundary-latest.md`.

| Primitive group | OpenCode primitive IDs | Current Forge owner | Phase 4 decision |
| --- | --- | --- | --- |
| File read | `read` | `read_file` | Defer bridge until workspace/project bounds and runtime-file semantics are preserved. |
| File write | `write` | `write_file` | Defer bridge until durable file registration and output-truth metadata are preserved. |
| File edit / patch | `edit`, `apply_patch` | `/api/runtime/files/{file_id}/content` | Defer bridge until file IDs, action logs, confirmations, and project ownership are preserved. |
| File/code search | `glob`, `grep`, `codesearch` | `list_files_v2`, `/api/runtime/files` | Defer bridge until results map back to scoped Forge runtime records. |
| Shell | `bash` | `run_script` | Defer bridge until Forge sandbox, confirmation, scope, and audit semantics are preserved. |
| Web fetch/search | `webfetch`, `websearch` | `read_url`, `web_search` | Defer bridge until URL validation, provider/cost/source policy, confirmation, and audit are preserved. |
| Clarification / plan control | `question`, `plan_exit` | `forge_irb_v2`, `/api/agent/irb/actions` | Wrap behind Forge IRB semantics; do not expose raw engine controls. |
| Tasking / work tracking / skills | `task`, `todowrite`, `skill` | `spawn_agent`, work items, packages/plugins | Keep hidden unused because Forge owns orchestration, durable work state, and package lifecycle. |
| Experimental/internal | `invalid`, `lsp`, `batch` | Forge validation or no product owner yet | Keep hidden or defer; no normal product path. |

The authenticated backend proxy now filters raw kernel primitives from proxied OpenCode experimental tool-catalog responses (`/api/runtime/opencode/experimental/tool/ids` and `/api/runtime/opencode/experimental/tool`). Engine session/provider traffic remains proxied through `/api/runtime/opencode/*`; no browser-direct engine path is introduced.

## Current UI Contract

Phase 5 makes the normal Tools rail reflect backend authority metadata:

- `Forge` shows visible Forge-owned built-ins: `locked_base`, `forge_domain`, and `gated_risky`.
- `All` shows those Forge tools plus project/package/live-generated additions.
- A project chip shows the inherited Forge tools plus that project's additions.
- Header count chips explain the current normal total as `Visible 65`, `Locked 7`, `Domain 36`, `Gated 22`, and `Scoped 0` for the current global catalog.
- Search in the normal Tools rail searches visible public inventory only; `kernel_primitive`, `compatibility_hidden`, and `deprecated_remove` remain hidden.

Slash/autocomplete can stay more opinionated than the Tools rail. The rail is inventory truth; slash/autocomplete is an ergonomic command surface.

## Current Agent Exposure Contract

Phase 6 makes normal model-facing catalogs reflect the same authority metadata:

- `ToolManager.get_tool_schemas()` defaults to the 65 prompt-visible tools only: `locked_base`, `forge_domain`, `gated_risky`, and any active scoped `project_package` tools.
- `ToolManager.get_tool_schemas(include_hidden=True)` remains the compatibility/debug path for the full 74-tool inventory.
- `/api/agent/tools`, React native tool schemas, strict `TOOL_CALLS` text-protocol payloads, and model-facing capability matrices expose the current 65 prompt-visible Forge tools.
- `compatibility_hidden`, `deprecated_remove`, and `kernel_primitive` entries stay out of normal model-facing catalogs.
- Gated-risky tools may be visible to tool-capable models, but execution remains governed by Forge confirmation policy and direct-tool project/user scoping.

## Migration Rules

1. Do not measure quality by raw tool count. A smaller, locked, coherent base is better than a large ambiguous list.
2. Do not expose browser-to-engine tool/file/session calls directly in the product path. Use `/api/runtime/opencode/*` so backend auth binds user scope.
3. Keep `/api/agent/tool` and `/api/agent/tool-call` scoped by authenticated user and validated project access.
4. Classify existing built-ins before deleting them: locked base, Forge domain, gated risky, compatibility, or deprecated.
5. When importing upstream OpenCode changes, do it as a pinned, reviewable engine update in a clean branch. Do not pull upstream blindly into a dirty Forge worktree.

## Implemented Path And Remaining Work

Completed locally through Phase 8:

1. Inventory truth is frozen in `extra/reports/tool-authority-inventory-latest.md`.
2. Authority classes are frozen in `extra/docs/forge-tool-authority-contract.md`.
3. Backend catalog/schema/capability-matrix payloads carry authority metadata.
4. Built-ins are reconciled, reserved names block project/package shadowing, and `gated_risky` confirmation posture is aligned.
5. OpenCode primitive candidates are reserved as hidden kernel primitives and filtered from proxied experimental tool catalogs.
6. The normal Tools rail exposes the 65 visible tools and hides compatibility/deprecated/kernel internals.
7. Normal model-facing schemas and prompt capability matrices expose the same 65 prompt-visible tools.
8. The Phase 7 gate proved backend, frontend, model-facing, permission/scoping, and browser-visible counts agree.
9. Phase 8 froze the final handoff state in `GLANCE.md`, this document, the plan, and `extra/reports/tool-authority-phase8-documentation-freeze-latest.md`.

Remaining deferred work:

1. Remove compatibility/deprecated aliases only after reference checks prove no live caller depends on them.
2. Move a low-level Forge wrapper onto an OpenCode primitive only where the Phase 4 boundary table says scope, permission, persistence, and audit behavior can be preserved.
3. Build dynamic `project_package` tool generation/store redesign as a separate feature; the current global catalog has zero project-package tools.

This keeps Forge aligned with the `capture -> create -> cultivate` direction: OpenCode supplies the hard execution floor, while Forge compounds capability through governed product state and project-level cultivation.
