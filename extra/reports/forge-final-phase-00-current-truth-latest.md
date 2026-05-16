# Forge Final Dev Build - Phase 00 Current Truth Baseline

Phase status: Complete
Product baseline: Partial / not final-build ready
Date: 2026-05-08
Executor: GPT-5.5 xhigh Codex
Scope: Phase 0 only. No product implementation was performed.

## Summary

Phase 0 completed the current-truth baseline requested by `extra/docs/theplan.md` and `extra/docs/codeguideforplan.md`.

The local stack is usable enough for real inspection: frontend `3000`, backend `8000`, and engine `4096` are live; Browser Use works; Playwright fallback is installed; GPT-5.5 text-only and tool turns both worked through the backend. The final dev build itself is not yet implemented: public UI still exposes stale semantics (`Advanced Multi Agent`, `Local` / `Local & Live`, visible `IRB` toggle), backend taskation still normalizes to Single Agent only, local script/dynamic handler execution is disabled, and the active dev account is already at its 3-project free-tier limit.

## Top Blockers

1. Public options still show stale final-build blockers:
   - `Advanced Multi Agent` is visible as a disabled fourth agent option.
   - `Multi Agent` and `Super Multi Agent` are visible but disabled.
   - Tooling still shows `Local` and `Local & Live`.
   - A visible `IRB` checkbox still controls response controls/simple mode.

2. Backend taskation is Single Agent only:
   - `dev/backend/services/agent_service.py` has `_TASKATION_MODES = {"agent"}`.
   - `system/kernel/turn_orchestrator.py` has `_TASKATION_MODES = {"agent"}`.

3. Trusted dev execution profile is not active:
   - `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX` is unset.
   - Dynamic handler execution fails with the sandbox-disabled message.
   - Runnable program execution fails with the same sandbox-disabled message.

4. Project fixture creation is currently blocked:
   - `/api/account/limits` reports free tier `max_active_projects: 3`.
   - `/api/projects` reports 3 active projects.
   - Creating a fourth project returns HTTP 403 `Active project limit reached for this account.`

5. Dev stack reliability has obvious cleanup work:
   - Port `3000` has two Node listeners (`::` PID `282964`, `127.0.0.1` PID `261012`).
   - `/api/health` and `/ready` return HTTP 200 but readiness is `degraded` because persistence and SMTP are degraded.

## Environment And Git Truth

| Check | Current truth |
| --- | --- |
| Branch | `main` |
| HEAD | `41864a4` |
| Working tree | Dirty, with many modified/deleted/untracked files before Phase 0 |
| Node | `v24.15.0` |
| Bun | `1.3.10` |
| `OPENAI_API_KEY` | unset in shell |
| `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX` | unset |

Phase 0 changed only this report and a small `GLANCE.md` documentation sync. A temporary dynamic tool was created/tested/used/deleted as a runtime probe; no product code was changed.

## Port And Health Baseline

| Surface | Evidence |
| --- | --- |
| Frontend | `http://127.0.0.1:3000/workspace` returned HTTP 200 and loaded `Workspace | Forge` |
| Backend liveness | `GET /health` returned HTTP 200 `{"status":"ok","service":"forge-api"}` |
| Backend readiness | `GET /api/health` and `GET /ready` returned HTTP 200, `ready: true`, `readiness: degraded` |
| Engine | PID `31220` (`bun`) listens on `4096`; `GET /` returns OpenCode HTML |
| Engine proxy health | `GET /api/runtime/opencode/health` with dev bypass returned HTTP 200 `{"ok":true}` |

Listening processes:

```text
3000  node    PID 282964  LocalAddress ::
3000  node    PID 261012  LocalAddress 127.0.0.1
8000  python  PID 235868  LocalAddress 0.0.0.0
4096  bun     PID 31220   LocalAddress 0.0.0.0
```

## Browser Baseline

Browser Use was available through the Codex in-app browser. It opened `http://127.0.0.1:3000/workspace`, loaded the workspace, and console error/warn collection returned no browser logs.

Visible workspace observations:

- Current project: `forge_audit_behavior_20260506`.
- Chat is empty for this project: `No response in this project yet`.
- Default model trigger shows `gpt-5 - OpenAI - Tools`.
- Thinking trigger shows `medium`.
- Model dropdown includes `gpt-5.5 - OpenAI - Tools` and `gpt-5.5-pro - OpenAI - Tools`.
- Thinking dropdown includes `minimal`, `low`, `medium`, and `high`.
- Options dialog has tabs `Toggles`, `Personalisation`, `Appearance`, and `Keyboard Shortcuts`.
- Options `Agent Type` dropdown currently shows:
  - `Single Agent` selected
  - `Multi Agent` disabled
  - `Advanced Multi Agent` disabled
  - `Super Multi Agent` disabled
- Options `Tooling` dropdown currently shows:
  - `Local`
  - `Local & Live` selected
- Options still shows a visible `IRB` checkbox.

Playwright fallback availability was also confirmed with `npx playwright --version` in `dev/frontend`: `Version 1.59.1`.

## Settings And Runtime Axes

Live `GET /api/settings` with `X-Julia-Dev-Bypass: 1` returned:

```json
{
  "plugin": {
    "tools": {
      "execution_mode": "dynamic_both"
    },
    "loop": {
      "query_mode": "forge_choose",
      "simple_message_mode": true,
      "show_irb": false,
      "show_response_interaction_bar": false,
      "thinking_display": "expanded"
    }
  }
}
```

Source evidence:

- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts` defines `ExecutionMode = "local_files" | "dynamic_both"` and labels them `Local` / `Local & Live`.
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts` defines `TaskationMode = "agent" | "multi_agent" | "advanced_multi_agent" | "super_multi_agent"` and renders the disabled `Advanced Multi Agent` option.
- `dev/frontend/src/components/workspace/settings/SettingsPanels.tsx` derives `irbEnabled` from `show_irb`, legacy `show_response_interaction_bar`, and `simple_message_mode`; toggling `IRB` writes both IRB keys and inversely writes `simple_message_mode`.
- `dev/backend/services/agent_service.py` returns no IRB payload when `simple_message_mode` is true and no approval is required.
- `system/kernel/turn_orchestrator.py` forces `query_mode = "forge_choose"` when `simple_message_mode` is true and persists `simple_message_mode` into the turn payload.

## Tool And Capability Baseline

Live `GET /api/runtime/capability-matrix` with dev bypass returned:

| Field | Current truth |
| --- | --- |
| Total enabled tools | 75 |
| `locked_base` | 7 |
| `forge_domain` | 36 |
| `gated_risky` | 23 |
| `compatibility_hidden` | 8 |
| `deprecated_remove` | 1 |
| Builder tools present | `register_tool`, `update_tool`, `delete_tool`, `test_tool` |
| Current availability tools | available |
| Current availability custom tests | unavailable: `Custom tests are disabled for this turn.` |
| Current availability network | unavailable by sandbox policy |

## GPT-5.5 Smoke Baseline

GPT-5.5 was available through the running app/runtime even though the shell `OPENAI_API_KEY` environment variable is unset.

### Text-only prompt

Request:

```text
Reply exactly PHASE0_TEXT_ONLY_OK.
```

Context selected `openai/gpt-5.5`, project scope, current-session memory, `simple_message_mode: true`, and `persist: false`.

Result:

```text
status: complete
model_used: gpt-5.5
public_text: PHASE0_TEXT_ONLY_OK
steps: respond only, no tool calls
irb: null
```

Interpretation: current GPT-5.5 text-only behavior works and does not require `TOOL_CALLS` JSON.

### Tool prompt

Request:

```text
Use the available workspace tool to list the current project files, then answer with only the file names you found.
```

Context selected `openai/gpt-5.5`, project scope, `selected_tool_ids: ["list_files_v2"]`, `simple_message_mode: false`, and `persist: false`.

Result:

```text
status: complete
model_used: gpt-5.5
tool step: list_files_v2 succeeded
public_text:
forge_audit_hello.py
forge_audit_note.md
irb: forge_irb_v2, status continued, actions Continue / Refine / Verify
```

Interpretation: current GPT-5.5 tool behavior works for at least a scoped file-listing tool call and finalizes into user-facing text without leaking raw `TOOL_CALLS` / `TOOL_RESULTS`.

## Dynamic Tool Baseline

### No-handler project tool

A temporary project-scoped dynamic tool was created under project `cd3971f9-85f8-438b-8d9f-812e81d6a91c`.

Result:

```text
created: registered true
test: passed
direct use through /api/agent/tool: succeeded
action truth: action log and machine-readable truth refs were attached
backend health after use: /health 200 ok
cleanup: deleted true after retrying a malformed PowerShell URI
```

The first cleanup attempt malformed the DELETE URL in PowerShell and hit a 404 for a bogus tool id. The corrected DELETE request removed `phase0_echo_20260508_3987` successfully.

### Handler-backed project tool

A temporary handler-backed dynamic tool was created and then tested.

Result:

```text
created: registered true
test: failed
error: Tool execution failed: Local script execution is disabled by default because it is not OS-isolated. Set JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1 only in trusted environments.
backend health after test: /health 200 ok
cleanup: deleted true
```

Interpretation: dynamic tool CRUD is live, no-handler dynamic tool execution works, but handler execution is blocked by the missing trusted dev execution profile. No backend health hang reproduced.

## Runnable Program Baseline

Live runnable-file listing for project `cd3971f9-85f8-438b-8d9f-812e81d6a91c` returned:

```text
count: 1
runnable_file_id: file_dd12429d1bc3
title: forge_audit_hello.py
runner: python
run_requires_confirmation: false
```

Running that file returned:

```text
status: failed
exit_code: 126
stderr: Local script execution is disabled by default because it is not OS-isolated. Set JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1 only in trusted environments.
backend health after run: /health 200 ok
```

Interpretation: runnable program discovery works; actual local script execution is blocked until the trusted dev execution profile exists. No backend health hang reproduced.

## Project Limit Baseline

Live project state:

```text
active projects: 3
max_active_projects: 3
plan_tier: free
```

Creating `phase0_project_limit_probe_20260508` returned:

```text
HTTP 403
detail: Active project limit reached for this account.
error.code: http_403
```

Interpretation: audit/verification fixture creation is currently blocked by the free-tier active project cap.

## Commands Run

Representative commands and probes:

```text
Get-Content -Raw GLANCE.md
Get-Content -Raw extra/docs/theplan.md
Get-Content -Raw extra/docs/codeguideforplan.md
git status --short --branch
git rev-parse --short HEAD
Get-NetTCPConnection -LocalPort 3000,8000,4096 -State Listen
Invoke-WebRequest http://127.0.0.1:8000/health
Invoke-WebRequest http://127.0.0.1:8000/api/health
Invoke-WebRequest http://127.0.0.1:8000/ready
Invoke-WebRequest http://127.0.0.1:3000/workspace
Invoke-WebRequest http://127.0.0.1:4096
Invoke-WebRequest http://127.0.0.1:8000/api/runtime/opencode/health -Headers X-Julia-Dev-Bypass
Invoke-WebRequest http://127.0.0.1:8000/api/projects -Headers X-Julia-Dev-Bypass
Invoke-WebRequest http://127.0.0.1:8000/api/account/limits -Headers X-Julia-Dev-Bypass
Invoke-WebRequest http://127.0.0.1:8000/api/settings -Headers X-Julia-Dev-Bypass
Invoke-WebRequest http://127.0.0.1:8000/api/runtime/capability-matrix -Headers X-Julia-Dev-Bypass
POST /api/projects project-limit probe
POST /api/agent/query GPT-5.5 text-only probe
POST /api/agent/query GPT-5.5 tool probe
POST /api/tools temporary dynamic no-handler tool
POST /api/tools/{tool}/test temporary no-handler tool
POST /api/agent/tool temporary no-handler tool
DELETE /api/tools/{tool} cleanup
POST /api/tools temporary handler-backed tool
POST /api/tools/{tool}/test handler sandbox probe
DELETE /api/tools/{tool} cleanup
GET /api/runtime/runnable-files
POST /api/runtime/runnable-files/file_dd12429d1bc3/run
npx playwright --version
```

## Recommended Next Files To Edit

Do not edit these in Phase 0. These are the likely first implementation targets once the required design/contract phases exist.

Phase 1:

- `extra/docs/forge-final-dev-doctrine.md` (new)
- `GLANCE.md` (sync after doctrine freeze)

Phase 2:

- `extra/docs/forge-final-runtime-contract.md` (new)
- Later implementation will likely touch `system/contracts/*`, `dev/frontend/src/lib/generated/*`, and API tests, but Phase 2 itself is contract-only.

Phase 4:

- `dev/scripts/dev.py`
- `system/kernel/sandbox.py`
- `dev/backend/services/project_service.py`
- `dev/backend/services/marketplace_account_service.py`
- `dev/backend/services/runtime_backbone_service.py`
- `tools/runtime/tool_sandbox.py`
- `tools/runtime/tool_executor.py`
- targeted runtime health tests under `dev/tests/`

Phase 5:

- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx`
- `dev/frontend/src/components/workspace/settings/SettingsPanels.tsx`
- `dev/frontend/src/components/workspace/QueryBar.test.tsx`
- `dev/frontend/src/components/workspace/SettingsTab.test.tsx`
- `dev/backend/services/agent_service.py`
- `system/kernel/turn_orchestrator.py`
- `system/settings/settings_registry.py`
- `system/settings/settings_registry_defaults.py`
- generated API/frontend contract files if backend schemas change

Phase 6:

- `agents/implementations/react/react_loop.py`
- `agents/implementations/react/prompt_builder.py`
- `agents/implementations/react/observation_handler.py`
- `agents/providers/tool_capabilities.py`
- `dev/tests/test_react_agent_structure.py`
- `dev/tests/test_provider_registry.py`

## Where Phase 1 Should Begin

Begin with Phase 1 only: freeze `extra/docs/forge-final-dev-doctrine.md`.

Do not implement Phase 5 cleanup yet. The current repo still needs the Phase 1 doctrine and Phase 2 runtime contract before public labels, enum migrations, response-control behavior, capability selection, and Nonstop semantics are safely changed.

## Do Not Implement Yet

- Do not remove `Advanced Multi Agent` yet.
- Do not rename or migrate backend taskation values yet.
- Do not replace `Local` / `Local & Live` yet.
- Do not remove the visible `IRB` checkbox yet.
- Do not enable unsafe local sandbox execution yet.
- Do not change project quota behavior yet.
- Do not build Nonstop, Multi Agent, or Super Multi Agent yet.
