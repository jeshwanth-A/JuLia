# Forge Final-Dev Phase 9 - Capability Selector

Date: 2026-05-09
HEAD: 41864a4
Plan: `extra/docs/theplan.md`
Guide: `extra/docs/codeguideforplan.md`

## Result

Phase 9 is implemented locally. `capability_selection` is now treated as the final multi-select capability contract instead of a legacy two-mode wrapper.

- Missing selection still defaults to `["use_existing_tools", "create_tools"]` for compatibility.
- Explicit empty selection is preserved as text-only / no tool capabilities.
- `Use Existing Tools` exposes existing Forge/project tools but does not expose dynamic builder/admin tools.
- `Create Tools` exposes governed builder/admin tools (`register_tool`, `update_tool`, `delete_tool`, `test_tool`).
- `Use Store` exposes the store/package capability surface without implementing new store package behavior.
- Old `execution_mode` values still migrate at the boundary: `local_files` to `["use_existing_tools"]`, and `dynamic_both` / `local_live` / `ai_tool_live_creation` to `["use_existing_tools", "create_tools"]`.

## Files Changed

- `system/contracts/runtime_axes_v1.py`
- `agents/implementations/react/types.py`
- `agents/implementations/react/prompt_builder.py`
- `system/kernel/turn_orchestrator.py`
- `system/kernel/turn_intent_resolver.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/services/contracts.py`
- `dev/backend/services/tools_service.py`
- `dev/backend/routers/agent.py`
- `tools/runtime/tool_authority.py`
- `tools/runtime/tool_registry.py`
- `tools/runtime/tool_confirmation.py`
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx`
- `dev/frontend/src/components/workspace/useWorkspaceHelpDetails.ts`
- `dev/frontend/src/components/workspace/sidebar/WorkItemsPanel.tsx`
- `dev/frontend/src/components/workspace/QueryBar.test.tsx`
- `dev/tests/test_settings_structure.py`
- `dev/tests/test_tool_authority_phase6_agent_exposure.py`
- `GLANCE.md`
- `extra/reports/forge-final-phase-09-capability-selector-latest.md`

## Behavior Notes

Final capability selection is now authoritative when present. A prompt that asks to create, edit, test, or delete a tool no longer bypasses an explicit final selection that omits `create_tools`. That explicit CRUD-intent compatibility path remains only for legacy callers that send old `execution_mode` without final `capability_selection`.

The `/api/agent/tools` schema endpoint now accepts optional `capability_selection` and `execution_mode` query parameters, so API/connector schema exposure can match the selected turn capability model.

The frontend Options checkbox group now emits ordered multi-select values and can emit an explicit empty array. Work item and help surfaces render empty selection as `No tool capabilities` instead of silently showing defaults.

## Verification

Passed:

- `python -m py_compile system/contracts/runtime_axes_v1.py tools/runtime/tool_authority.py tools/runtime/tool_registry.py tools/runtime/tool_confirmation.py agents/implementations/react/types.py agents/implementations/react/prompt_builder.py agents/implementations/react/react_loop.py dev/backend/services/agent_service.py system/kernel/turn_orchestrator.py system/kernel/turn_intent_resolver.py dev/backend/services/tools_service.py dev/backend/services/contracts.py dev/backend/routers/agent.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_settings_structure.py`
- `python -m pytest dev/tests/test_settings_structure.py dev/tests/test_tool_authority_phase6_agent_exposure.py -q` (`20 passed, 5 warnings`)
- `python -m ruff check system/contracts/runtime_axes_v1.py tools/runtime/tool_authority.py tools/runtime/tool_registry.py tools/runtime/tool_confirmation.py agents/implementations/react/types.py agents/implementations/react/prompt_builder.py agents/implementations/react/react_loop.py dev/backend/services/agent_service.py system/kernel/turn_orchestrator.py system/kernel/turn_intent_resolver.py dev/backend/services/tools_service.py dev/backend/services/contracts.py dev/backend/routers/agent.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_settings_structure.py`
- `npm --prefix dev/frontend run typecheck`
- `npm --prefix dev/frontend test -- src/components/workspace/QueryBar.test.tsx --pool=threads --poolOptions.threads.singleThread=true` (`42 passed`, with existing React `act(...)` warnings in two slash-command tests)

Additional source sweep:

- `rg -n "local_files|dynamic_both|Local Files|Dynamic Both|Local & Live|Use Existing Tools|Create Tools|Use Store|capability_selection" dev/frontend/src/components/workspace agents system tools dev/backend -g "*.ts" -g "*.tsx" -g "*.py"`

Browser check:

- Local frontend and backend returned HTTP 200 at `http://127.0.0.1:3000/workspace` and `http://127.0.0.1:8000/health`.
- Browser Use opened `/workspace` with title `Workspace | Forge` and zero warning/error console logs, but the in-app browser stayed on a blank skip-link shell (`navigation "Skip links"` plus `alert`) and did not expose the Options UI for interaction proof in this session. The rendered interaction proof therefore remains covered by the focused `QueryBar.test.tsx` Options test rather than a live Browser click path.

## Remaining Risks

- Store/package implementation is intentionally unchanged; `Use Store` only gates the existing store/package capability surface.
- Legacy `execution_mode` compatibility remains in backend and frontend migration paths by design.
- Browser Use did not reach an interactive workspace shell in this session, so a future pass should rerun a live Options interaction once the local in-app browser/auth shell renders normally.
