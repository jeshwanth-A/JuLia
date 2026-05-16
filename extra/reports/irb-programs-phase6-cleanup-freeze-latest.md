# IRB / Programs Phase 6 Cleanup Freeze

Date: 2026-04-27

Phase 6 of `extra/plans/irb-programs-crud-plan.md` is complete locally. This pass freezes the IRB, Files, Tools, and runnable Programs work after Phases 0-5 and removes the stale visible frontend assumptions left over from `response_interaction_v1`.

## What Changed

- Removed the dead legacy IRB frontend files: `ResponseInteractionView.tsx`, `ResponseInteractionView.test.tsx`, `queryBar/QueryInteractionDock.tsx`, and `src/types/interaction.ts`.
- Removed old frontend response-interaction API wrappers from `dev/frontend/src/lib/api.ts`; frontend IRB actions now use the canonical Phase 4 `/api/agent/irb/*` helpers.
- Narrowed frontend canvas detection/rendering to canonical `forge_irb_v2` payloads. Legacy backend storage/API fields still exist only as transitional backend compatibility.
- Renamed frontend composer-dock state and props to `showIrb`. The persisted setting is `plugin.loop.show_irb`; `plugin.loop.show_response_interaction_bar` remains only as a legacy fallback/mirror.
- Removed stale `.ric-*` / query interaction dock CSS that no longer backs shipped visible UI.
- Regenerated OpenAPI and frontend generated contracts after the backend IRB/resource route work.
- Added mock-backed Playwright coverage proving the workspace exposes Files, runnable Programs, and the Options `Show IRB` toggle in the same browser path.

## Supported Now

- New responses carry canonical `forge_irb_v2` under `irb`.
- Inline and composer-dock IRB rendering uses `dev/frontend/src/components/workspace/irb/`.
- IRB actions submit through `/api/agent/irb/actions`.
- IRB file/tool/runnable resource chips route into Files, Tools, and Programs.
- Files supports preview/content loading, text/code editing, metadata edits, favorite/archive, delete, upload, transfer, refresh, and targeted IRB resource open.
- Programs treats programs as project-scoped runnable files, opens source in Files, runs through `/api/runtime/runnable-files/{id}/run`, and displays stdout/stderr/status/error details.
- Tools remains intentionally narrow: list, details, toggle/config where current backend support exists.

## Deferred

- First-class `ProgramRecord` is still intentionally deferred.
- Dynamic tool create/edit/delete UI remains agent/backend-only and is not part of this plan.
- Legacy response-interaction backend routes/storage fields remain transitional migration surfaces, but no visible compatibility UI is kept for old canvases.
- Broad marketplace, memory-system, and provider-runtime work remains outside this plan.

## Verification

- `python -m pytest dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_direct_agent_tool_scoping.py dev/tests/test_runtime_resources_phase2.py dev/tests/test_project_scoping.py -q` -> `16 passed, 5 warnings`
- `npm test -- src/components/workspace/FilesPanel.test.tsx src/components/workspace/QueryBar.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/SettingsTab.test.tsx src/hooks/useAgent.test.tsx` -> `5 passed`, `100 tests passed`
- `npm run typecheck` -> passed
- `python -m py_compile system/settings/settings_registry.py system/settings/settings_registry_defaults.py system/settings/settings_registry_transform.py dev/backend/services/runtime_backbone_service.py dev/backend/routers/runtime_backbone.py dev/backend/routers/agent.py dev/backend/services/agent_service.py system/contracts/forge_irb_v2.py system/contracts/response_envelope_v1.py system/kernel/turn_orchestrator.py dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_direct_agent_tool_scoping.py dev/tests/test_runtime_resources_phase2.py` -> passed
- `python -m pytest dev/tests/test_settings_structure.py -q` -> `9 passed, 1 warning`
- `python -m ruff check dev/backend/services/runtime_backbone_service.py dev/backend/routers/runtime_backbone.py dev/backend/routers/agent.py dev/backend/services/agent_service.py system/contracts/forge_irb_v2.py system/contracts/response_envelope_v1.py system/kernel/turn_orchestrator.py dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_direct_agent_tool_scoping.py dev/tests/test_runtime_resources_phase2.py dev/tests/test_settings_structure.py` -> passed
- `python dev/scripts/export_openapi.py` -> passed with the existing duplicate opencode proxy operation-id warning
- `npx playwright test e2e/workspace.spec.ts` -> `3 passed`
