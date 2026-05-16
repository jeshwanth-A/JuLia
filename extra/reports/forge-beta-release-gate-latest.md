# Forge Beta Release Gate

- Generated: `2026-05-16T21:56:57+00:00`
- Status: `failed`
- Command: `python dev/scripts/verify.py --only-forge-beta-release-gate`

## Checks

| Step | Status | Detail |
| --- | --- | --- |
| git dirty status | `WARN` | 54 changed path(s); review before launch |
| secret diff scan | `FAIL` | blocked secret/sensitive diff finding(s): extra/deploy/forge-production-runbook.md (sensitive path changed) |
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
- Playwright /workspace smoke against the local mock backend through the Forge runtime proxy, including project-scoped boot requests for tool/work-item state and browser WebSocket request-correlation ids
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

```text
(no output)
```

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
- Command: `C:\Users\jeshw\AppData\Local\Programs\Python\Python310\python.exe -m ruff check agents/implementations/external/base_external_adapter.py dev/backend/routers/agent.py dev/backend/routers/runtime_backbone.py dev/backend/services/agent_service.py dev/backend/services/persistence_service.py dev/backend/services/tools_service.py dev/backend/ws/agent_ws.py dev/scripts/dev.py dev/scripts/forge_beta_release_gate.py dev/scripts/forge_phase6_launch_runner.py dev/scripts/forge_phase7_cutover_runner.py dev/scripts/forge_phase8_monetization_runner.py dev/scripts/phase5_behavior_runner.py dev/scripts/phase7_integration_runner.py dev/tests/integration/test_api_routes_integration.py dev/tests/test_agent_capabilities.py dev/tests/test_agent_crud_tools.py dev/tests/test_api_visions_items.py dev/tests/test_builtin_tools_regression.py dev/tests/test_cross_brain_consistency.py dev/tests/test_dev_script_contract.py dev/tests/test_dragdrop_regression.py dev/tests/test_dynamic_tool_authority_security.py dev/tests/test_forge_phase1_topology_freeze.py dev/tests/test_forge_phase5_infrastructure_provisioning.py dev/tests/test_forge_phase6_launch_contract.py dev/tests/test_forge_phase7_cutover_contract.py dev/tests/test_forge_phase8_monetization_contract.py dev/tests/test_frontend_auth_guardrails.py dev/tests/test_marketplace_phase2_contract_freeze.py dev/tests/test_phase0_contract_freeze.py dev/tests/test_phase2_hardening.py dev/tests/test_phase3_guardrails.py dev/tests/test_phase5_behavior_regressions.py dev/tests/test_phase6_task_graph_kernel.py dev/tests/test_phase7_convergence.py dev/tests/test_phase7_integration_freeze.py dev/tests/test_phase9_real_external_brain.py dev/tests/test_self_crud_e2e.py`

### workspace browser smoke

- Cwd: `dev/frontend`
- Exit code: `0`
- Command: `C:\Program Files\nodejs\npm.cmd run e2e -- workspace.spec.ts`
