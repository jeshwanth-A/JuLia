# Forge Tool Authority And OpenCode Kernel Plan

Status: Phase 8 documentation freeze complete locally; all planned phases are complete.
Created: 2026-04-29.

Latest phase note: Phase 8 froze the completed tool-authority model into repo-truth docs without runtime, schema, UI, provider, OpenCode upstream, or bridge changes. `extra/reports/tool-authority-verification-latest.md` remains the behavioral proof: 74 total Forge built-ins, 65 normal UI/model-facing tools, 7 `locked_base`, 36 `forge_domain`, 22 `gated_risky`, 8 `compatibility_hidden`, 1 `deprecated_remove`, 18 hidden/reserved OpenCode kernel primitive candidates, and 0 global `project_package` tools. Backend authority/scoping/proxy tests passed (`31 passed`), supplemental provider/route/brain exposure tests passed (`25 passed`), frontend ToolsTab/QueryBar/API filtering tests passed (`42 passed`), frontend typecheck passed, and Browser Use verified `/workspace` on isolated ports with `Forge`, `All`, `beta`, and `test 3` all showing `Visible 65`, `Locked 7`, `Domain 36`, and `Gated 22`, with `bash`, `list_files`, `register_vision_tool`, `apply_patch`, and `websearch` absent and zero console errors. `GLANCE.md`, `extra/docs/forge-opencode-execution-kernel.md`, this plan, and `extra/reports/tool-authority-phase8-documentation-freeze-latest.md` now carry the final handoff state and remaining deferred work.

This plan turns the current mixed tool inventory into a clean Forge tool authority model:

- OpenCode-derived primitives stay as a locked, mostly hidden execution kernel.
- Forge-owned tools stay visible when they represent real product concepts.
- Project/package/generated tools stay additive and cannot shadow locked base tools.
- The Tools rail becomes inventory truth, not a raw dump of every backend or engine primitive.

The plan follows `extra/instructions/plany.md`: each phase is a complete checkpoint with a clear gate before later work starts.

## Phase 0: Inventory Freeze

- `Goal:` Capture the exact current truth before hiding, deleting, wrapping, or importing any tool behavior.
- `Includes:` Audit backend `/api/tools`, backend `/api/agent/tools`, direct managed `list_tools` with a high limit, current Tools rail behavior, frontend hidden filters, permission defaults, and local OpenCode tool ids from `dev/engine/src/tool/registry.ts`.
- `Excludes:` No tool deletion, no UI redesign, no metadata schema changes, no OpenCode upstream pull, no tool behavior changes.
- `Depends on:` Current local workspace only.
- `Produces:` `extra/reports/tool-authority-inventory-latest.md` with exact counts, raw lists, hidden lists, visible lists, OpenCode primitive list, overlap table, and known mismatch notes.
- `Done when:` The report explains every count difference between backend, agent schema, direct tool execution, and Tools rail; all current non-project/global tools are listed once; OpenCode primitive ids are listed separately from Forge tools.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 1: Authority Contract Freeze

Status: Complete locally in `extra/docs/forge-tool-authority-contract.md`.

- `Goal:` Freeze the tool authority model before implementation.
- `Includes:` Define canonical classes: `locked_base`, `kernel_primitive`, `forge_domain`, `gated_risky`, `project_package`, `compatibility_hidden`, and `deprecated_remove`. Define UI visibility, agent prompt visibility, permission posture, replacement rule, and shadowing rule for each class.
- `Excludes:` No runtime implementation, no API field changes, no actual tool removal.
- `Depends on:` Phase 0 report.
- `Produces:` A frozen contract doc under `extra/docs/` and an updated plan status section in this file.
- `Done when:` Every current built-in tool from Phase 0 has exactly one proposed class, OpenCode primitives are explicitly hidden from normal UI, and the contract states that project/package tools cannot shadow locked base or kernel primitive names.
- `Execution:` Serial.
- `Model:` `Opus 4.6`.

## Phase 2: Backend Authority Metadata

Status: Complete locally in `tools/runtime/tool_authority.py`, `tools/runtime/tool_registry.py`, `tools/runtime/tool_confirmation.py`, `dev/frontend/src/lib/api.ts`, `dev/tests/test_tool_authority_metadata_phase2.py`, and `dev/frontend/src/lib/api.test.ts`.

- `Goal:` Make the backend catalog expose authority truth instead of forcing the frontend to infer from `scope_class`, `tool_type`, names, or categories.
- `Includes:` Add stable tool metadata fields to tool payloads and capability matrix output: authority class, UI visibility, prompt visibility, risk level, replacement/deprecation target, and source owner. Preserve existing `ToolRecord` fields for compatibility.
- `Excludes:` No deletion, no frontend redesign, no OpenCode primitive bridge implementation.
- `Depends on:` Phase 1 contract.
- `Produces:` Backend catalog metadata, typed frontend API support, generated OpenAPI/type updates if route schemas change, and focused backend/frontend contract tests.
- `Done when:` All built-ins return authority metadata; legacy callers still pass; hidden/kernel/deprecated tools can be filtered by metadata instead of hard-coded frontend name lists.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 3: Built-In Tool Reconciliation

Status: Complete locally in `tools/runtime/tool_authority.py`, `tools/runtime/tool_executor.py`, `tools/runtime/tool_confirmation.py`, `dev/tests/test_tool_authority_phase3_reconciliation.py`, and `extra/reports/tool-authority-phase3-builtins-latest.md`.

- `Goal:` Convert the current non-project/global built-ins into the final authority classes.
- `Includes:` Keep essential Forge domain tools; keep risky tools but enforce gate posture; move UI-hidden legacy/model/vision aliases into compatibility or deprecation paths; mark true dead aliases for removal only after reference checks; keep current project/package/generated tools out of the global base set.
- `Excludes:` No OpenCode upstream pull, no broad frontend polish, no project-tool generation redesign.
- `Depends on:` Phase 2 metadata.
- `Produces:` A classified built-in catalog, removed/deprecated compatibility report, updated tests for each removed or hidden tool, and no unclassified built-ins.
- `Done when:` Every backend built-in is one of kept visible, kept hidden, gated risky, compatibility hidden, or removed with proof; no direct `/api/agent/tool` path can bypass project/user scope.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 4: OpenCode Kernel Primitive Boundary

Status: Complete locally in `tools/runtime/tool_authority.py`, `dev/backend/routers/opencode_runtime.py`, `dev/tests/test_tool_authority_phase4_kernel_boundary.py`, `extra/docs/forge-opencode-execution-kernel.md`, and `extra/reports/tool-authority-phase4-kernel-boundary-latest.md`.

- `Goal:` Decide and implement the boundary for the OpenCode-derived primitive tools Forge should rely on internally.
- `Includes:` Classify local OpenCode primitives such as `read`, `write`, `edit`, `grep`, `glob`, `bash`, `apply_patch`, `webfetch`, `websearch`, `task`, `skill`, and `codesearch` as hidden kernel candidates. Map each candidate to one of: keep hidden unused, wrap behind a Forge domain tool, replace a Forge low-level implementation, or defer.
- `Excludes:` No public UI exposure of raw OpenCode primitives, no browser-direct engine calls, no project/package shadowing of primitive names.
- `Depends on:` Phase 3 catalog reconciliation.
- `Produces:` A kernel-boundary table and minimal bridge changes only where a Forge wrapper benefits from OpenCode's implementation while preserving Forge scope and permission control.
- `Done when:` The plan can state which primitive owns file read/write/search/shell/patch/web behavior, and all product paths still go through Forge authority or `/api/runtime/opencode/*` backend proxy.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 5: Tools Rail UI Alignment

Status: Complete locally in `dev/frontend/src/components/workspace/ToolsTab.tsx`, `dev/frontend/src/components/workspace/ToolsTab.test.tsx`, `extra/docs/forge-opencode-execution-kernel.md`, and `extra/reports/tool-authority-phase5-tools-rail-latest.md`.

- `Goal:` Make the visible Tools rail match the authority contract without exposing kernel internals.
- `Includes:` Use backend authority metadata for filtering and badges; show Forge/domain/public tools clearly; show project/package/generated tools only under scoped views; hide `kernel_primitive`, `compatibility_hidden`, and `deprecated_remove` from normal UI; keep a dev/debug path only if already supported by settings.
- `Excludes:` No new tool creation UI, no store/package redesign, no agent prompt changes.
- `Depends on:` Phase 2 metadata and Phase 3 catalog classes.
- `Produces:` Updated Tools rail, focused frontend tests, and browser verification of Forge/All/project counts.
- `Done when:` The user can explain visible tool counts from the UI; hidden OpenCode primitives do not appear as normal tools; search finds intended public inventory without surfacing deprecated/kernel internals.
- `Execution:` Parallel lane `frontend-ui` after Phase 3 gate.
- `Model:` `gpt-5.4 xhigh`.

## Phase 6: Agent Tool Exposure Alignment

Status: Complete locally in `tools/runtime/tool_authority.py`, `tools/runtime/tool_registry.py`, `tools/runtime/tool_confirmation.py`, `dev/tests/test_tool_authority_phase6_agent_exposure.py`, and `extra/reports/tool-authority-phase6-agent-exposure-latest.md`.

- `Goal:` Make model-facing tool exposure match the authority contract.
- `Includes:` Ensure agent prompt/tool schema generation receives only allowed public or governed tools for the active provider, model, project, permission posture, and selected access scope. Keep low-level OpenCode primitives hidden unless called through a Forge wrapper.
- `Excludes:` No UI polish, no provider catalog work unrelated to tool exposure, no new multi-agent orchestration.
- `Depends on:` Phase 2 metadata and Phase 3 catalog classes.
- `Produces:` Updated agent/tool schema filtering, direct-tool scoping regressions, and provider-aware tool exposure tests.
- `Done when:` Safe models receive the right tool schemas or strict text-tool protocol; hidden/deprecated/kernel tools do not leak into normal model-facing catalogs; risky tools still require confirmation.
- `Execution:` Parallel lane `agent-exposure` after Phase 3 gate.
- `Model:` `gpt-5.4 xhigh`.

## Phase 7: Verification Gate

Status: Complete locally in `extra/reports/tool-authority-verification-latest.md`.

- `Goal:` Prove the final catalog, UI, agent exposure, and runtime permissions agree.
- `Includes:` Backend catalog tests, direct `/api/agent/tool` scoping tests, permission matrix tests, frontend ToolsTab/QueryBar tests, frontend typecheck, OpenAPI export if schemas changed, engine-focused tests if kernel bridge code changed, and live `/workspace` browser verification.
- `Excludes:` No new features or cleanup beyond test fixes directly required by this plan.
- `Depends on:` Phases 4, 5, and 6.
- `Produces:` `extra/reports/tool-authority-verification-latest.md` with commands, results, counts, residual risks, and any deferred tools.
- `Done when:` Backend count, public UI count, hidden kernel primitive count, compatibility-hidden count, deprecated/removed count, and project/package count are all documented and verified.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 8: Documentation Freeze

Status: Complete locally in `GLANCE.md`, `extra/docs/forge-opencode-execution-kernel.md`, this plan, and `extra/reports/tool-authority-phase8-documentation-freeze-latest.md`.

- `Goal:` Make the finished tool authority model durable for future agents.
- `Includes:` Update `GLANCE.md`, `extra/docs/forge-opencode-execution-kernel.md`, this plan status, and any handoff/report docs affected by the final tool model.
- `Excludes:` No additional implementation after verification passes.
- `Depends on:` Phase 7 verification gate.
- `Produces:` Final repo-truth docs with implemented status, exact counts, authority classes, OpenCode kernel boundary, and remaining deferred work.
- `Done when:` A web-only model with only `GLANCE.md` can explain which tools are visible, hidden, project-scoped, kernel-owned, gated, deprecated, or removed.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## How To Execute It

Run Phases 0, 1, 2, 3, and 4 strictly in order. These phases define truth, contracts, metadata, catalog behavior, and the OpenCode kernel boundary; parallel work before these gates would cause rework.

After Phase 4 is complete, Phase 5 (`frontend-ui`) and Phase 6 (`agent-exposure`) can run in parallel because both consume the same stable backend authority metadata, catalog classes, and kernel-boundary table. Do not start either lane while Phase 3 classifications or Phase 4 primitive ownership decisions are still changing.

Phase 7 runs after Phases 4, 5, and 6 are complete. Phase 8 runs only after Phase 7 passes. In this checkout, Phase 8 has now run and no further phase remains in this plan.

Model assignment:

- Phase 0: `gpt-5.4 xhigh`
- Phase 1: `Opus 4.6`
- Phase 2: `gpt-5.4 xhigh`
- Phase 3: `gpt-5.4 xhigh`
- Phase 4: `gpt-5.4 xhigh`
- Phase 5 lane: `gpt-5.4 xhigh`
- Phase 6 lane: `gpt-5.4 xhigh`
- Phase 7: `gpt-5.4 xhigh`
- Phase 8: `gpt-5.4 xhigh`

No further execution phase remains in this plan. Future work should be requested explicitly as deferred follow-up work, such as legacy alias removal, a scoped OpenCode-kernel bridge replacement, or dynamic project/package tool generation/store redesign.
