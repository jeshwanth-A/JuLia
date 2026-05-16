# Forge Beta Release Gate

- Generated: `2026-05-16T15:43:46+00:00`
- Status: `passed`
- Command: `python dev/scripts/verify.py --only-forge-beta-release-gate`

## Checks

| Step | Status | Detail |
| --- | --- | --- |
| git dirty status | `WARN` | 421 changed path(s); review before launch |
| secret diff scan | `PASS` | no secret-like added lines or sensitive-path changes/deletions detected |
| frontend health when running | `PASS` | HTTP 200 from http://127.0.0.1:3000/workspace |
| backend health when running | `SKIP` | service is not running |
| engine health when running | `SKIP` | service is not running |
| frontend typecheck | `PASS` | completed successfully |
| focused workspace frontend tests | `PASS` | completed successfully |
| focused backend workspace/provider/runtime tests | `PASS` | completed successfully |
| scoped ruff | `PASS` | completed successfully |
| workspace browser smoke | `PASS` | completed successfully |
| provider respond smoke | `SKIP` | engine is not running |

## Verifies

- dirty working-tree warning
- secret-like added diff, untracked plaintext files, and sensitive-path changes/deletions
- frontend/backend/engine health when local services are already running
- frontend typecheck
- focused workspace frontend regressions, including project/session state hydration, Files/Programs/Tools surfaces, Settings/Task Routing selectors, runtime proxy routing, provider setup recovery, and model/provider labels
- focused backend agent/provider/project/runtime regressions, including REST/WebSocket project-scope preflight checks and direct agent tool scoping
- scoped ruff over touched Python runtime files
- Playwright /workspace smoke against the local mock backend through the Forge runtime proxy, including project-scoped boot requests for tool and work-item state
- live provider response only when the engine reports connected credentials

## Does Not Verify

- production deployment or production data
- production-only secrets or private deployment files
- full repository lint/type/test/build coverage
- marketplace/admin flows outside the workspace launch path
- paid provider quota, latency, or model quality beyond a tiny smoke response

## Commands

### git dirty status

- Cwd: `.`
- Exit code: `None`
- Command: `git status --short`

### secret diff scan

- Cwd: `.`
- Exit code: `None`
- Command: `git diff --unified=0 --no-ext-diff`

### frontend typecheck

- Cwd: `dev/frontend`
- Exit code: `0`
- Command: `C:\Program Files\nodejs\npm.cmd run typecheck`

### focused workspace frontend tests

- Cwd: `dev/frontend`
- Exit code: `0`
- Command: `C:\Program Files\nodejs\npm.cmd run test -- src/components/workspace/WorkspaceShell.test.tsx src/components/workspace/WorkspaceStateContext.test.tsx src/components/workspace/QueryBar.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/sidebar/ProjectsPanel.test.tsx src/components/workspace/sidebar/SessionsPanel.test.tsx src/components/workspace/sidebar/WorkItemsPanel.test.tsx src/components/workspace/ContextPanel.test.tsx src/components/workspace/MessageRenderer.test.tsx src/components/workspace/ProgramsPanel.test.tsx src/components/workspace/SettingsTab.test.tsx src/components/workspace/ToolsTab.test.tsx src/components/workspace/settings/SettingsPanels.test.tsx src/components/workspace/chat/ProviderSetupDialog.test.tsx src/hooks/OpenCodeProvider.test.tsx src/hooks/useOpenCode.test.ts src/lib/juliaRuntime.test.ts src/hooks/useAgent.test.tsx src/lib/projectSessionBindings.test.ts`

### focused backend workspace/provider/runtime tests

- Cwd: `.`
- Exit code: `0`
- Command: `C:\Users\jeshw\AppData\Local\Programs\Python\Python310\python.exe -m pytest -q dev/tests/test_api_contracts.py::test_agent_query_scope_defaults_and_overrides dev/tests/test_api_contracts.py::test_agent_query_verifies_project_before_runtime dev/tests/test_api_contracts.py::test_ws_agent_query_scope_defaults_and_overrides dev/tests/test_api_contracts.py::test_ws_agent_query_verifies_project_before_runtime dev/tests/test_api_contracts.py::test_ws_agent_preserves_multiline_query_and_attachment_parts dev/tests/test_agent_adapter_contract.py dev/tests/test_provider_registry.py dev/tests/test_react_agent_structure.py dev/tests/test_project_scoping.py dev/tests/test_runtime_scope_isolation.py dev/tests/test_opencode_runtime_isolation.py dev/tests/test_direct_agent_tool_scoping.py`

### scoped ruff

- Cwd: `.`
- Exit code: `0`
- Command: `C:\Users\jeshw\AppData\Local\Programs\Python\Python310\python.exe -m ruff check agents/implementations/react/adapter_contract.py agents/implementations/react/observation_handler.py agents/implementations/react/prompt_builder.py agents/implementations/react/react_loop.py agents/implementations/react/runtime_agent.py agents/implementations/react/types.py agents/providers/__init__.py agents/providers/base.py agents/providers/credential_resolver.py agents/providers/dev_provider.py agents/providers/engine_provider.py agents/providers/nvidia_provider.py agents/providers/openai_provider.py agents/providers/provider_registry.py agents/providers/proxy_provider.py agents/providers/tool_capabilities.py agents/runtime/agent_manager.py agents/runtime/agent_manager_catalog.py agents/runtime/agent_manager_helpers.py agents/runtime/agent_manager_lifecycle.py agents/runtime/agent_manager_support.py dev/backend/main.py dev/backend/routers/agent.py dev/backend/routers/auth.py dev/backend/routers/deps.py dev/backend/routers/memory.py dev/backend/routers/nonstop.py dev/backend/routers/opencode_runtime.py dev/backend/routers/runtime_backbone.py dev/backend/routers/super_multi_agent.py dev/backend/routers/tools.py dev/backend/runtime.py dev/backend/services/agent_service.py dev/backend/services/connector_service.py dev/backend/services/container.py dev/backend/services/contracts.py dev/backend/services/marketplace_account_service.py dev/backend/services/memory_compaction.py dev/backend/services/memory_context_builder.py dev/backend/services/memory_extraction.py dev/backend/services/memory_service.py dev/backend/services/multi_agent_service.py dev/backend/services/nonstop_service.py dev/backend/services/opencode_engine_service.py dev/backend/services/persistence_service.py dev/backend/services/personalization_service.py dev/backend/services/plugin_service.py dev/backend/services/project_service.py dev/backend/services/query_attachment_service.py dev/backend/services/runtime_backbone_service.py dev/backend/services/settings_service.py dev/backend/services/stores/__init__.py dev/backend/services/stores/_base.py dev/backend/services/stores/_identity_account.py dev/backend/services/stores/_identity_core.py dev/backend/services/stores/_identity_profile.py dev/backend/services/stores/identity_store.py dev/backend/services/stores/marketplace_listings_store.py dev/backend/services/stores/marketplace_ops_store.py dev/backend/services/stores/marketplace_orders_store.py dev/backend/services/stores/marketplace_seller_store.py dev/backend/services/stores/memory_store.py dev/backend/services/stores/multi_agent_store.py dev/backend/services/stores/nonstop_store.py dev/backend/services/stores/personalization_store.py dev/backend/services/stores/project_store.py dev/backend/services/stores/settings_store.py dev/backend/services/stores/super_multi_agent_store.py dev/backend/services/super_multi_agent_service.py dev/backend/services/tools_service.py dev/backend/ws/agent_ws.py dev/scripts/dev.py dev/scripts/export_openapi.py dev/scripts/forge_beta_release_gate.py dev/scripts/forge_memory_phase10_gate.py dev/scripts/forge_phase6_launch_runner.py dev/scripts/forge_phase7_cutover_runner.py dev/scripts/forge_phase8_monetization_runner.py dev/scripts/phase7_integration_runner.py dev/scripts/seed_marketplace.py dev/scripts/verify.py dev/tests/integration/test_api_routes_integration.py dev/tests/test_agent_adapter_contract.py dev/tests/test_agent_crud_tools.py dev/tests/test_api_contracts.py dev/tests/test_api_smoke.py dev/tests/test_auth_email_otp.py dev/tests/test_builtin_tools_regression.py dev/tests/test_collaboration_policy_engine.py dev/tests/test_cors_guardrails.py dev/tests/test_cross_brain_consistency.py dev/tests/test_direct_agent_tool_scoping.py dev/tests/test_dynamic_tool_authority_security.py dev/tests/test_dynamic_tools.py dev/tests/test_final_phase10_tool_cultivation.py dev/tests/test_final_phase12_capability_resolver.py dev/tests/test_final_phase14_serious_mission.py dev/tests/test_final_phase16_nonstop_runtime.py dev/tests/test_final_phase18_single_agent_gate.py dev/tests/test_final_phase20_multi_agent_runtime.py dev/tests/test_final_phase22_multi_agent_gate.py dev/tests/test_final_phase24_super_multi_agent_runtime.py dev/tests/test_final_phase25_super_multi_agent_api.py dev/tests/test_final_phase26_super_multi_agent_gate.py dev/tests/test_final_phase27_memory_continuity.py dev/tests/test_final_phase28_verification_self_correction.py dev/tests/test_final_phase4_dev_reliability.py dev/tests/test_forge_beta_release_gate.py dev/tests/test_marketplace_phase10_release_gate.py dev/tests/test_marketplace_phase5_store_trust_backend.py dev/tests/test_memory_compaction_phase5.py dev/tests/test_memory_context_builder_phase2.py dev/tests/test_memory_extraction_phase6.py dev/tests/test_memory_phase10_gate.py dev/tests/test_memory_service_phase1.py dev/tests/test_memory_service_phase3.py dev/tests/test_opencode_runtime_isolation.py dev/tests/test_permission_matrix.py dev/tests/test_phase0_contract_freeze.py dev/tests/test_phase1_baseline_changes.py dev/tests/test_phase1_visibility_firewall.py dev/tests/test_phase2_personalization.py dev/tests/test_phase2_turn_orchestrator.py dev/tests/test_phase3_inventory_kernel.py dev/tests/test_phase4_external_adapter_framework.py dev/tests/test_phase4_response_interaction_contract.py dev/tests/test_phase5_behavior_regressions.py dev/tests/test_phase6_external_connector.py dev/tests/test_phase6_task_graph_kernel.py dev/tests/test_project_scoping.py dev/tests/test_provider_registry.py dev/tests/test_query_attachment_service.py dev/tests/test_react_agent_structure.py dev/tests/test_runtime_resources_phase2.py dev/tests/test_runtime_scope_isolation.py dev/tests/test_self_crud_e2e.py dev/tests/test_settings_structure.py dev/tests/test_tool_authority_metadata_phase2.py dev/tests/test_tool_authority_phase3_reconciliation.py dev/tests/test_tool_authority_phase4_kernel_boundary.py dev/tests/test_tool_authority_phase6_agent_exposure.py dev/tests/test_tool_manager_structure.py system/contracts/__init__.py system/contracts/action_truth_v1.py system/contracts/core.py system/contracts/files.py system/contracts/forge_irb_v2.py system/contracts/inventory_aggregate_v1.py system/contracts/inventory_page_v1.py system/contracts/marketplace.py system/contracts/multi_agent_run_graph_v1.py system/contracts/nonstop_state_v1.py system/contracts/observation_record_v1.py system/contracts/personalization.py system/contracts/public_step_summary_v1.py system/contracts/response_envelope_v1.py system/contracts/runtime_axes_v1.py system/contracts/super_multi_agent_run_graph_v1.py system/contracts/tools.py system/contracts/turn_state_v1.py system/contracts/visions.py system/contracts/work_items.py system/kernel/action_truth_service.py system/kernel/capability_resolver.py system/kernel/cost_controller.py system/kernel/paths.py system/kernel/presentation_composer.py system/kernel/sandbox.py system/kernel/scope_tokens.py system/kernel/serious_mission.py system/kernel/turn_intent_resolver.py system/kernel/turn_kernel.py system/kernel/turn_orchestrator.py system/packages/installed/base-providers/main.py system/packages/plugin_manifest.py system/settings/settings_registry.py system/settings/settings_registry_defaults.py system/settings/settings_registry_storage.py system/settings/settings_registry_transform.py system/storage/context_store.py system/storage/context_store_assets.py system/storage/context_store_core.py system/storage/context_store_models.py system/storage/context_store_records.py system/storage/turn_state_store.py tools/contracts/__init__.py tools/runtime/tool_audit.py tools/runtime/tool_authority.py tools/runtime/tool_confirmation.py tools/runtime/tool_executor.py tools/runtime/tool_manager.py tools/runtime/tool_payload_safety.py tools/runtime/tool_persistence.py tools/runtime/tool_registry.py tools/runtime/tool_sandbox.py tools/vision/media_tools.py`

### workspace browser smoke

- Cwd: `dev/frontend`
- Exit code: `0`
- Command: `C:\Program Files\nodejs\npm.cmd run e2e -- workspace.spec.ts`
