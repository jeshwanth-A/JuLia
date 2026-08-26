# Forge IRB, Files, Tools, And Runnable Programs Plan

This plan replaces the current Interactive Response Bar / response-interaction experience with a clean single-agent interaction system, fixes scoped tool safety, turns the Files panel into a real file manager, keeps Tools user-facing scope intentionally narrow, and fixes the current Programs surface as runnable files rather than introducing first-class Program records.

The plan follows `extra/instructions/plany.md`: phases are complete checkpoints, dependency gates are explicit, and frontend implementation waits until backend/contracts are stable enough to avoid churn.

## Product Decisions Locked For This Plan

- Programs remain the current runnable-file concept for this plan. Forge will not add `ProgramRecord` yet.
- The Programs panel should be treated as runnable files: discover supported script files, open/view the source file, run through governed/scoped execution, and show results.
- `/api/agent/tool` scoping is a blocking safety gate before new resource work relies on agent tool execution.
- Dynamic tool create/edit/delete remains agent/backend-only. The user-facing Tools panel remains list/toggle/details/config where supported.
- Files become a full frontend file manager: open/view PDFs/images/text/code, edit text/code content, edit metadata, delete, upload, refresh, and transfer.
- The IRB gets a complete backend and frontend makeover. This is not a half-polish pass over the existing UI.
- Old `response_interaction_v1` persisted session compatibility is not required because this is still development-stage work.
- Governance and tool approval stay inside the new IRB instead of moving to a separate approval surface.
- Forge Chooses should auto-fill and continue whenever policy allows. It must still stop when confirmation policy blocks execution.

## Phase 0: Scoped Tool Safety Gate

- `Goal:` Prevent direct agent tool calls from leaking global, legacy, or wrong-project records.
- `Includes:` Scope `/api/agent/tool` and `/api/agent/tool-call` with authenticated `current_user.id`; carry `project_id` into direct tool execution where applicable; make direct `list_files` agree with `/api/runtime/files` for the selected project; audit direct file-management tool paths for user/project store binding; add regression tests for scoped direct `list_files`, `read_file`, `register_file`, `update_file`, and `delete_file` behavior using temporary project-owned resources only.
- `Excludes:` IRB redesign; file manager UI; Programs/runnable-files UI; dynamic tool UI; broad tool-runtime refactors that are unrelated to scoping.
- `Depends on:` None.
- `Produces:` A safe scoped direct-agent-tool execution path and regression coverage proving it does not leak global records.
- `Done when:` Direct `POST /api/agent/tool` cannot return files outside the authenticated user's selected project scope; `/api/runtime/files` and direct `list_files` agree for a controlled test project; scoped file-tool tests pass; existing project-scoping and response-interaction tests still pass.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 1: New IRB And Resource Contract Freeze

- `Status:` Complete locally on 2026-04-27. Frozen contract: `extra/docs/forge-irb-v2-resource-contract.md`.
- `Goal:` Freeze the backend/frontend contract shape before implementation work begins.
- `Includes:` Define the new IRB contract, tentatively `forge_irb_v2`; define canonical IRB block types: `text`, `resource`, `choose`, `toggle`, `configuration`, and `tool_approval`; define IRB modes: `forge_choose` and `user_choose`; define IRB statuses: `waiting`, `filled`, `submitted`, `continued`, and `blocked`; define action semantics for apply-state, fill-with-recommendations, submit-and-continue, continue, open-resource, approve-tools, and deny-tools; define resource payload shape for file/tool/runnable-file chips/cards; define full file manager API needs for content view/edit and preview; define runnable-file list/run behavior without `ProgramRecord`; define what current `response_interaction_v1` code paths are removed, replaced, or ignored.
- `Excludes:` Backend implementation; frontend implementation; first-class Program records; dynamic tool CRUD UI; visual polish beyond contract-level interaction states.
- `Depends on:` Phase 0.
- `Produces:` A frozen implementation contract and boundary decision document inside this plan or a linked contract note; clear route/API/state semantics for backend and frontend agents.
- `Done when:` Backend and frontend implementers can build without guessing schema names, fields, route behavior, continuation metadata, or product semantics; the contract explicitly states that old persisted response-interaction canvases do not require compatibility.
- `Execution:` Serial.
- `Model:` `Opus 4.6`.

## Phase 2: Resource Backend Implementation

- `Status:` Complete locally on 2026-04-27. Implemented in `dev/backend/services/runtime_backbone_service.py`, `dev/backend/routers/runtime_backbone.py`, generated frontend API contracts, and typed helpers in `dev/frontend/src/lib/api.ts`; covered by `dev/tests/test_runtime_resources_phase2.py`.
- `Goal:` Build the scoped backend resource APIs required by the new file manager, runnable-file panel, and IRB resource chips.
- `Includes:` Add file content read/view endpoint; add file content update endpoint for text/code files; preserve and test metadata/path/delete/upload/transfer behavior; return safe preview metadata for text/code/PDF/image files; implement scoped runnable-file listing from runtime files by supported extensions; implement scoped runnable-file run path through governed execution rather than unscoped direct `/api/agent/tool`; expose enough typed API payloads for the frontend to open a file, preview a file, edit a text/code file, delete a file, and run a runnable file; keep Tools backend list/toggle/details behavior stable for frontend use.
- `Excludes:` First-class `ProgramRecord`; user-facing dynamic tool create/delete UI; new IRB frontend; broad file storage migration unrelated to required view/edit/delete/run flows.
- `Depends on:` Phase 1.
- `Produces:` Scoped backend APIs for file viewing/editing/deleting and runnable-file listing/running; backend tests for file previews, text/code edits, delete safety, and runnable-file run scoping.
- `Done when:` Frontend has typed, scoped API support for full file manager behavior; runnable files can be listed and run safely inside the current project; file content edit tests pass for text/code and reject unsupported binary edits; dynamic tool CRUD remains available only through backend/agent paths, not required by user-facing UI.
- `Execution:` Parallel lane Backend Resources.
- `Model:` `gpt-5.4 xhigh`.

## Phase 3: IRB Visual Direction

- `Status:` Complete locally on 2026-04-27. Grounded visual direction spec: `extra/docs/forge-irb-v2-visual-direction.md`. Previous exploratory artifacts in `extra/demos/irb-v2/` are superseded. Spec covers component placement inside real `/workspace` (WorkspaceShell → AgentChatPanel → MessageStream inline + dock), component replacement map (ResponseInteractionView → ForgeIrb, QueryInteractionDock → ForgeIrbDock), CSS variable mapping to existing `globals.css` system, state-by-state behavior for all five statuses × both modes, block type visual specs for all six canonical types, action button hierarchy, interaction copy guide, compact/expanded rules, mobile layout, animation guidance, CSS class naming convention (`.irb-` prefix), and Phase 5 file structure.
- `Goal:` Design the actual replacement IRB inside the real Forge workspace before React implementation.
- `Includes:` Browser inspection of the local `/workspace`; current composer/chat-message/IRB dock/right-rail behavior; existing `dev/frontend/src/components/workspace` component boundaries; existing `dev/frontend/src/app/globals.css` styling constraints; exact placement for compact IRB, expanded IRB, Forge Chooses filled/continued state, I Choose empty state, Fill with Forge recommendations flow, submit-and-continue flow, blocked/governance state, tool approval inside IRB, resource chips/cards for files/tools/runnable files, and copy for apply versus continue semantics; desktop and mobile behavior within the real workspace shell.
- `Excludes:` Standalone HTML demos; fake mock pages outside Forge; React implementation; backend implementation; contract changes after Phase 1 except explicitly reported contract defects; broad workspace redesign unrelated to the IRB.
- `Depends on:` Phase 1.
- `Produces:` A real Forge UI implementation spec for Phase 5, including component placement, replacement/removal map for old IRB frontend pieces, CSS guidance, mobile behavior, interaction copy, and state-by-state screenshots or browser notes from `/workspace` when available.
- `Done when:` The frontend implementer can build the IRB inside Forge without inventing UX; the design is explicitly grounded in current `/workspace`; the design has no standalone HTML dependency, no agent type selector, no model picker, no multi-agent controls, and no old taskation language.
- `Execution:` Parallel lane UI Design.
- `Model:` `Gemini 3.1 Pro`.

## Phase 4: IRB Backend Runtime Implementation

- `Status:` Complete locally on 2026-04-27. Implemented in `system/contracts/forge_irb_v2.py`, `system/contracts/response_envelope_v1.py`, `system/kernel/turn_orchestrator.py`, `dev/backend/services/agent_service.py`, `dev/backend/routers/agent.py`, generated OpenAPI/frontend contracts, and thin frontend API helpers in `dev/frontend/src/lib/api.ts`; covered by `dev/tests/test_phase4_response_interaction_contract.py`.
- `Goal:` Replace current response-interaction generation and continuation behavior with the new IRB runtime contract.
- `Includes:` Implement `forge_irb_v2` contract objects and normalizers; replace old response-interaction builder output for new turns; implement apply/fill/submit/continue behavior for new IRB state; implement Forge Chooses auto-fill and auto-continue whenever confirmation policy allows; implement I Choose waiting state; keep governance/tool approval inside IRB; preserve necessary continuity fields: `session_id`, `turn_id`, `work_item_id`, `work_item_ref`, `project_id`, selected model token, selected file refs, selected tool IDs, selected runnable-file/program refs, state, recommended state, action ID, and canvas/source metadata; remove generated taskation/multi-agent/model-selection IRB controls.
- `Excludes:` Old `response_interaction_v1` persisted-canvas compatibility; frontend IRB implementation; file manager UI; first-class Program records.
- `Depends on:` Phase 1.
- `Produces:` New backend IRB payloads, apply/fill/submit/continue routes or route behavior, and backend tests for Forge Chooses, I Choose, governance approvals, continuation, selected model preservation, and project scoping.
- `Done when:` Backend tests prove new IRB generation no longer emits Agent Type, Change Agent Type, model selectors, or multi-agent placeholders; Forge Chooses continues automatically when allowed; I Choose waits for user submission; governed work pauses inside IRB approval controls; selected model/project/work-item continuity is preserved.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 5: Frontend Resource And IRB Implementation

- `Status:` Complete locally on 2026-04-27. Implemented in the real workspace frontend against Phase 4 `forge_irb_v2` payloads/routes.
- `Goal:` Ship the new frontend surfaces against stable backend behavior and the locked visual direction.
- `Includes:` Replace `ResponseInteractionView`/query dock with the new IRB component using canonical Phase 4 `irb` payloads from `GET /api/agent/irb/current` and `POST /api/agent/irb/actions`; remove old visible IRB affordances; implement Forge Chooses filled/continued UI; implement I Choose empty/fill/edit/submit UI; implement governance/tool approval inside IRB; implement resource chips/cards for files/tools/runnable files; implement full Files panel manager: open/view text/code/PDF/images, edit text/code, edit metadata/title/path/tags/description/archive/favorite, delete with confirmation, upload, transfer, refresh; implement Programs panel as runnable files: list supported runnable files, open source file, run safely, display stdout/stderr/status/errors; keep Tools panel limited to list/toggle/details/config where existing backend supports it.
- `Excludes:` Standalone demo implementation; copying `extra/demos/irb-v2/` HTML/CSS into the app as source of truth; dynamic tool create/delete UI; first-class Program records; multi-agent UI; model selection inside IRB; compatibility UI for old `response_interaction_v1` canvases.
- `Depends on:` Phase 2, corrected Phase 3 final `/workspace` UI spec, and Phase 4.
- `Produces:` New IRB frontend, full file manager frontend, fixed runnable-files Programs panel, and updated frontend tests.
- `Implemented:` Adds `dev/frontend/src/types/forgeIrb.ts` and `dev/frontend/src/components/workspace/irb/ForgeIrb*.tsx`; rewires chat/composer ingestion through canonical `irb` payloads and `POST /api/agent/irb/actions`; routes IRB file/runnable resource chips to the Files and Programs rails; renames the composer visibility setting to `plugin.loop.show_irb` with legacy fallback; expands Files into a preview/content/metadata/delete/transfer manager; and replaces Programs with project-scoped runnable-file list/run/open-source behavior backed by Phase 2 APIs rather than browser-built `/api/agent/tool` calls.
- `Verification:` `npm test -- src/components/workspace/FilesPanel.test.tsx src/components/workspace/QueryBar.test.tsx src/components/workspace/AgentChatPanel.test.tsx` (`83 passed`); `npm run typecheck`; `python -m py_compile system/settings/settings_registry.py system/settings/settings_registry_defaults.py system/settings/settings_registry_transform.py`; `python -m pytest dev/tests/test_settings_structure.py -q` (`9 passed, 1 warning`); Browser Use tools were unavailable in this Codex session, so Playwright CLI fallback verified live `http://localhost:3000/workspace`, Files/Programs rails, `Show IRB` in Options, and zero browser warnings/errors.
- `Done when:` Browser verification shows the old IRB UI no longer appears; the implementation follows the corrected Phase 3 spec rather than standalone demos; frontend requests and renders Phase 4 `forge_irb_v2` payloads through the canonical `irb` field/actions; Files can open/preview/edit/delete/upload/transfer supported resources; runnable files can be opened and run from the Programs panel; Tools remains list/toggle/details only; Forge Chooses and I Choose IRB flows work in browser; focused frontend tests pass.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## Phase 6: Cleanup, Verification, And Documentation Freeze

- `Status:` Complete locally on 2026-04-27. Final report: `extra/reports/irb-programs-phase6-cleanup-freeze-latest.md`.
- `Goal:` Freeze the completed work and remove stale assumptions.
- `Includes:` Remove dead old IRB code and tests where safe; update tests for new IRB behavior; update generated frontend API types/OpenAPI if route contracts changed; update `GLANCE.md`; update any relevant report or plan status notes; run focused backend, frontend, and browser verification; document what is now supported and what remains intentionally deferred.
- `Excludes:` New feature expansion; first-class Program records; dynamic tool UI; broad marketplace or memory-system work.
- `Depends on:` Phase 5.
- `Produces:` Stable verification results, updated project truth, and a final implementation report.
- `Implemented:` Removed the dead visible legacy IRB frontend path (`ResponseInteractionView`, `QueryInteractionDock`, and `@/types/interaction`), removed the old frontend API wrappers for response-interaction submit/apply/continue, narrowed frontend canvas detection to canonical `forge_irb_v2`, renamed frontend state/props around the composer dock to `showIrb`, kept persisted `plugin.loop.show_response_interaction_bar` only as a legacy fallback/mirror for `plugin.loop.show_irb`, regenerated OpenAPI/frontend contracts, and added mock-backed workspace browser coverage for Files, runnable Programs, and the Options `Show IRB` toggle.
- `Verification:` `python -m pytest dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_direct_agent_tool_scoping.py dev/tests/test_runtime_resources_phase2.py dev/tests/test_project_scoping.py -q` (`16 passed, 5 warnings`); frontend focused Vitest pack `FilesPanel.test.tsx`, `QueryBar.test.tsx`, `AgentChatPanel.test.tsx`, `SettingsTab.test.tsx`, and `useAgent.test.tsx` (`5 passed`, `100 tests passed`); `npm run typecheck`; scoped Python `py_compile`; `python -m pytest dev/tests/test_settings_structure.py -q` (`9 passed, 1 warning`); scoped `ruff check`; `python dev/scripts/export_openapi.py` (succeeded with existing duplicate opencode proxy operation-id warning); and `npx playwright test e2e/workspace.spec.ts` (`3 passed`).
- `Done when:` Backend focused tests pass; frontend focused tests pass; browser `/workspace` smoke passes; scoped direct-tool tests pass; file manager and runnable-file browser checks pass; `GLANCE.md` accurately describes new IRB/files/tools/programs behavior and calls out deferred ProgramRecord/dynamic-tool-UI work.
- `Execution:` Serial.
- `Model:` `gpt-5.4 xhigh`.

## How To Execute It

- Run Phase 0 first and do not start IRB/resource implementation until direct agent tool scoping is safe.
- Run Phase 1 second and treat `extra/docs/forge-irb-v2-resource-contract.md` as the contract freeze gate.
- After Phase 1, Phase 2 and Phase 3 can run together because backend resource APIs and UI design direction are independent once the contract is stable.
- Phase 4 can start after Phase 1, but it must stay aligned with Phase 2 resource payloads if resource-chip shape changes. If Phase 2 changes any resource payload contract, freeze that change before Phase 4 finalizes.
- Phase 5 waits for Phase 2, corrected Phase 3, and Phase 4 because broad frontend implementation depends on stable resource APIs, the real `/workspace` visual implementation spec, and stable Phase 4 `forge_irb_v2` backend payloads/routes.
- Phase 6 runs last and freezes the project truth. It is complete locally as of 2026-04-27.
- Model order: Phase 0 uses `gpt-5.4 xhigh`; Phase 1 uses `Opus 4.6`; Phase 2 uses `gpt-5.4 xhigh`; Phase 3 uses `Gemini 3.1 Pro`; Phase 4 uses `gpt-5.4 xhigh`; Phase 5 uses `gpt-5.4 xhigh`; Phase 6 uses `gpt-5.4 xhigh`.
