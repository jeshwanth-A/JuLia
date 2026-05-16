# Forge Final-Dev Phase 5 Cleanup Report

Date: 2026-05-08
Plan: `extra/docs/theplan.md`
Reference guide: `extra/docs/codeguideforplan.md`
Status: complete locally

## Scope

Phase 5 deletes stale public labels, options, and compatibility UI while keeping one-way migration for old saved state and older callers.

Implemented in this pass:
- Public agent structure now exposes exactly `Single Agent`, `Multi Agent`, and `Super Multi Agent`.
- Old `advanced_multi_agent` / `agent` taskation values migrate to final `multi_agent` / `single_agent`.
- Composer options no longer expose `Local`, `Local & Live`, `Tooling`, `IRB`, `Show IRB`, `Response Bar`, or `Simple mode`.
- Final visible axes are `Agent Structure`, `Permitted Capabilities`, `Run Policy`, `Decision Policy`, `Access`, and `Memory`.
- Backend, settings, turn-kernel, ReAct context, and IRB contracts now normalize final axes:
  - `capability_selection`: `use_existing_tools`, `create_tools`, `use_store`
  - `control_policy`: `forge_chooses`, `i_choose`
  - `continuation_mode`: `reply_once`, `checkpoint`, `until_blocked`, `objective_complete`, `nonstop`
  - `taskation_mode`: `single_agent`, `multi_agent`, `super_multi_agent`
- Legacy `execution_mode`, `query_mode`, `simple_message_mode`, `show_irb`, and `show_response_interaction_bar` are accepted only as migration/compatibility inputs and stripped from normalized settings.
- Legacy response-interaction frontend paths remain removed; `forge_irb_v2` is the canonical response-control surface.

Out of scope by plan:
- Full Multi Agent / Super Multi Agent runtime behavior.
- Nonstop loop implementation.
- Dynamic-tool redesign beyond replacing the old `Local` / `Local & Live` user-facing axis.

## Key Files Changed

- `system/contracts/runtime_axes_v1.py`
- `system/contracts/forge_irb_v2.py`
- `system/kernel/turn_orchestrator.py`
- `system/settings/settings_registry.py`
- `system/settings/settings_registry_defaults.py`
- `system/settings/settings_registry_transform.py`
- `dev/backend/services/agent_service.py`
- `agents/implementations/react/types.py`
- `agents/implementations/react/prompt_builder.py`
- `agents/implementations/react/react_loop.py`
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`
- `dev/frontend/src/components/workspace/chat/useAgentChatController.ts`
- `dev/frontend/src/components/workspace/queryBar/queryBarTypes.ts`
- `dev/frontend/src/components/workspace/queryBar/useQueryBarController.ts`
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx`
- `dev/frontend/src/components/workspace/QueryBar.tsx`
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/SettingsTab.tsx`
- `dev/frontend/src/components/workspace/settings/SettingsPanels.tsx`
- `dev/frontend/src/components/workspace/ViewsTab.tsx`
- `dev/frontend/src/components/workspace/sidebar/WorkItemsPanel.tsx`
- `dev/frontend/src/components/workspace/useWorkspaceHelpDetails.ts`
- `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx`
- `dev/frontend/src/types/forgeIrb.ts`
- `dev/tests/test_settings_structure.py`
- `dev/tests/test_phase4_response_interaction_contract.py`
- `dev/frontend/src/components/workspace/AgentChatPanel.test.tsx`
- `dev/frontend/src/components/workspace/QueryBar.test.tsx`
- `dev/frontend/src/components/workspace/SettingsTab.test.tsx`
- `GLANCE.md`

## Verification

Passed:
- `npm run typecheck` in `dev/frontend`
- `npm test -- src/components/workspace/QueryBar.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/SettingsTab.test.tsx --pool=threads --poolOptions.threads.singleThread=true`
  - Result: 3 files passed, 112 tests passed
- `python -m pytest dev/tests/test_settings_structure.py dev/tests/test_phase4_response_interaction_contract.py -q`
  - Result: 16 passed, 5 warnings
- `python -m pytest dev/tests/test_react_agent_structure.py -q`
  - Result: 64 passed, 1 warning
- `python -m pytest dev/tests/test_settings_structure.py dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_react_agent_structure.py -q`
  - Result: 80 passed, 5 warnings
- `python -m py_compile system/contracts/runtime_axes_v1.py system/contracts/forge_irb_v2.py system/kernel/turn_orchestrator.py dev/backend/services/agent_service.py system/settings/settings_registry.py system/settings/settings_registry_defaults.py system/settings/settings_registry_transform.py agents/implementations/react/types.py agents/implementations/react/prompt_builder.py agents/implementations/react/react_loop.py dev/tests/test_settings_structure.py dev/tests/test_phase4_response_interaction_contract.py`
- `python -m ruff check system/contracts/runtime_axes_v1.py system/contracts/forge_irb_v2.py system/kernel/turn_orchestrator.py dev/backend/services/agent_service.py system/settings/settings_registry.py system/settings/settings_registry_defaults.py system/settings/settings_registry_transform.py agents/implementations/react/types.py agents/implementations/react/prompt_builder.py agents/implementations/react/react_loop.py dev/tests/test_settings_structure.py dev/tests/test_phase4_response_interaction_contract.py`
  - Result: all checks passed
- Source sweep:
  - `rg -n "Advanced Multi Agent|Local & Live|Show IRB|Response Bar|simple_message_mode|show_irb|show_response_interaction_bar" dev/frontend/src dev/backend system agents tools -g "!*.test.ts" -g "!*.test.tsx" -g "!dev/tests/**" -g "!lib/generated/**"`
  - Result: no public UI hits; only settings migration removal of `simple_message_mode`, `show_irb`, and `show_response_interaction_bar`
- Browser Use live proof against `http://localhost:3000/workspace`
  - Result: title `Workspace | Forge`
  - Options panel visible labels included `Agent Structure`, `Single Agent`, `Permitted Capabilities`, `Use Existing Tools`, `Create Tools`, `Use Store`, `Run Policy`, `Reply once`, `Decision Policy`, and `Forge Chooses`
  - Options panel did not contain `Advanced Multi Agent`, `Local & Live`, `Show IRB`, `Response Bar`, `Simple mode`, or `IRB`
  - Agent Structure dropdown contained `Single Agent`, `Multi Agent`, and `Super Multi Agent`, with no `Advanced Multi Agent` / `Agent Type`

## Remaining Risks

- Multi Agent and Super Multi Agent are now final visible modes, but their full runtime orchestration is still intentionally out of Phase 5 scope.
- Internal compatibility fields still exist where older storage/API contracts require them. They are migration-only and are stripped from normalized settings or converted into final axes at request boundaries.
- Broader repo remains very dirty from prior ongoing phases; this pass only changed the Phase 5 slice and did not normalize unrelated WIP.
