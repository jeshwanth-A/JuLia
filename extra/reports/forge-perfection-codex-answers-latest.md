# Forge Perfection Investigation Answers - Latest

Audit timestamp: 2026-05-06 22:32 IST
Repo: `C:\Users\jeshw\Downloads\dev\JuLia`
Branch / HEAD: `main` / `41864a4`
Browser URL: `http://127.0.0.1:3000/workspace?dev_bypass=developer`
Fixture used: fallback existing project `forge_audit_behavior_20260506` (`cd3971f9-85f8-438b-8d9f-812e81d6a91c`), session `ses_201ccfec2ffecYjwrNRZtZlZzn`

## Method And Scope

Status: Partial.

I used Browser Use first through the in-app browser runtime. No Playwright fallback or external web browsing was used. I inspected `GLANCE.md`, the investigation request, frontend/backend/source contracts, API routes, tests, live localhost services, and the live workspace UI. I did not modify product code. This report is the only repo file intentionally added.

The exact requested clean fixture project `forge_perfection_audit_20260506` could not be created because `POST /api/projects` returned 403: active project limit reached. I used the existing audit project instead and avoided archiving or deleting user projects without permission.

## Commands Run

- `git branch --show-current`: pass, `main`.
- `git rev-parse --short HEAD`: pass, `41864a4`.
- `git status --short`: pass, very dirty tree with broad unrelated WIP across docs, backend, frontend, system, tools, and reports.
- `Get-Date -Format o` and OS query: pass, Windows 11 Home Insider Preview Single Language, build 26220, local timezone India Standard Time.
- Port/process checks for `3000`, `3001`, `8000`, `4096`: pass, found two frontend dev servers and one engine; backend was initially hung.
- `GET /health`, `GET /api/health`, `GET /global/health`: partial. Backend health timed out before restart, passed after restart, hung again after dynamic-tool API exercise, then passed after another restart. Engine passed.
- Browser Use `Workspace | Forge` inspection: pass. Workspace loaded, console log count observed as 0 in the Browser Use session.
- Browser Use model/thinking check: pass. UI was set to `gpt-5.5 OpenAI Tools` with `high` thinking after user correction.
- Browser Use text-only prompt on GPT-5.5 high: fail. Response was `This model connection did not return a valid TOOL_CALLS JSON block, so Forge did not execute workspace tools.`
- Browser Use tool-capable prompt on GPT-5.5 high: pass. Forge listed `forge_audit_hello.py` and `forge_audit_note.md` from the current project.
- Focused backend pytest pack: pass, `14 passed, 5 warnings in 29.49s`.
- Focused frontend Vitest pack: pass, 3 files, 4 selected tests passed, 90 skipped.
- Dynamic-tool pytest pack: pass, `3 passed, 5 warnings in 6.60s`.
- Dynamic-tool REST throwaway handler test: partial/fail. Create passed and delete passed, but handler test failed because `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX` is intentionally disabled.

Generated/changed files: `extra/reports/forge-perfection-codex-answers-latest.md` only. Throwaway dynamic tools were deleted; final `/api/tools` showed `DYNAMIC=0`.

## 1. Environment And Reliability Truth

### Q1.1 Repo Snapshot

Status: Partial.

Branch is `main`, HEAD is `41864a4`, audit time is 2026-05-06 evening IST, OS is Windows 11 Home Insider Preview Single Language build 26220. The working tree is not clean. The dirty tree includes `AGENTS.md`, `GLANCE.md`, many backend/frontend/system/tool files, deleted legacy files, and many untracked reports/docs. This audit did not attempt to normalize unrelated WIP.

### Q1.2 Service Boot Truth

Status: Partial.

Canonical frontend for this audit is `3000`; `/workspace?dev_bypass=developer` returned 200 and loaded in Browser Use. Port `3001` also returned the same workspace HTML, so there is a stale/secondary frontend risk. Engine health on `4096` passed. Backend on `8000` timed out at the start, passed after restart, hung again after dynamic-tool REST testing, and passed after a second restart. `.next` artifacts existed and were recent, including `routes-manifest.json` and `react-loadable-manifest.json`.

I did not reproduce a stall specifically after a denied `run_script`. I did reproduce a backend hang around dynamic-tool API exercise, especially no-code/handler test paths under local sandbox gating.

### Q1.3 Browser Automation Truth

Status: Pass.

Browser Use was available and used. The in-app browser loaded the workspace at `http://127.0.0.1:3000/workspace?dev_bypass=developer`, title `Workspace | Forge`. No browser fallback was used. Browser Use snapshots showed the active project, composer, model/thinking controls, Options panel, Files rail, and transcript. I did not observe console errors in the Browser Use session snapshots.

### Q1.4 Fixture Truth

Status: Partial.

Requested fixture creation was blocked by project limit. Fallback project: `forge_audit_behavior_20260506`, id `cd3971f9-85f8-438b-8d9f-812e81d6a91c`. Session used: `ses_201ccfec2ffecYjwrNRZtZlZzn`. Selected model/provider after correction: `gpt-5.5 OpenAI Tools`; thinking: `high`. Work mode: Build. IRB toggle: on in Options. Tooling: `Local & Live`. Memory scope: `Current Session`. Access: `Current Project`.

## 2. 3-Agent Product Truth Audit

### Q2.1 Public Agent Labels

Status: Fail.

The public UI is not limited to `Single Agent`, `Multi Agent`, and `Super Agent`. Browser Use opened the Options agent dropdown and saw:

- `Single Agent`
- `Multi Agent` disabled
- `Advanced Multi Agent` disabled
- `Super Multi Agent` disabled

`Advanced Multi Agent` is public-visible in `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:70` and `145-148`, and backend IRB/options metadata in `dev/backend/services/agent_service.py:737-761`. Under the corrected doctrine, this is a public-visible bug plus an internal enum needing migration. `Super Multi Agent` should be renamed publicly to `Super Agent`.

`GLANCE.md` also currently describes these disabled placeholders at `GLANCE.md:67`, `178`, and `611`; that documentation is now stale relative to the corrected doctrine.

### Q2.2 Runtime Active Agent Truth

Status: Pass.

Current runtime is truly Single Agent only. Backend `_TASKATION_MODES = {"agent"}` appears in `dev/backend/services/agent_service.py:60-63` and `system/kernel/turn_orchestrator.py:51-54`. Non-`agent` taskation normalizes back to `agent` in `agent_service.py:75-96` and `turn_orchestrator.py:175-196`. Frontend exposes the non-agent modes as disabled placeholders. Existing focused tests cover disabled/blocked taskation behavior in the composer and runtime-adjacent packs, but they need a new corrected-doctrine assertion that no public `Advanced Multi Agent` label appears.

### Q2.3 Internal Supervisor Behavior Mapping

Status: Partial.

I did not find a working public Multi Agent supervisor loop. There are task graph and orchestration concepts elsewhere, but active taskation runtime still normalizes to `agent`. The string `advanced_multi_agent` is currently only a disabled/public placeholder and backend metadata value, not a real internal supervisor implementation. Files needing migration if the intended internal concept is `Multi Agent Supervisor Loop`: `agentChatHelpers.ts`, `QueryOptionsPanel.tsx` where labels are surfaced, `agent_service.py` IRB options/action metadata, tests expecting placeholder labels, and `GLANCE.md`.

### Q2.4 Agent Structure Vs Continuation Vs Capability Mode

Status: Partial.

The architecture is trying to keep these separate, but the public UI is muddy because disabled future agent labels sit next to real capability/continuation controls. Capability mode is `Local` / `Local & Live` in `agentChatHelpers.ts` and tool exposure logic in `tools/runtime/tool_registry.py:1081-1293`. Continuation is represented by IRB state, response interaction state, Build/Plan, and follow-up context, not by the agent label. Single Agent can access tool CRUD/cultivation when Tooling permits and intent is explicit.

### Q2.5 Recommended Cleanup

Status: Action Needed.

Enforce public 3-agent semantics in:

- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx`
- `dev/backend/services/agent_service.py`
- `system/kernel/turn_orchestrator.py` only if internal enum names change
- `GLANCE.md`
- tests under `dev/frontend/src/components/workspace/QueryBar.test.tsx` and backend taskation/IRB tests

Remove public `Advanced Multi Agent`. Keep no fourth public mode. If compatibility requires `advanced_multi_agent` internally, map it to hidden legacy/internal metadata and never render it. Rename public `Super Multi Agent` to `Super Agent`. Add tests that the Options dropdown and backend IRB option payload contain exactly `Single Agent`, `Multi Agent`, `Super Agent`.

## 3. IRB Reality Audit

### Q3.1 Visible Continuation Surface

Status: Partial.

Canonical `forge_irb_v2` is built in `dev/backend/services/agent_service.py:1239-1442`, parsed/annotated in `dev/frontend/src/hooks/useAgent.ts:270-340`, and rendered by `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx`. The old visible response-interaction path appears largely compatibility-only; `agentChatHelpers.ts:739-759` filters optional `forge_irb_v2` annotations when IRB is hidden while preserving blocked approvals.

Real user visibility is not fully pass. In the fresh GPT-5.5 high text-only failure, the user saw only the fallback error plus memory context, not a useful IRB recovery surface.

### Q3.2 IRB Toggle Behavior

Status: Partial.

Options shows an `IRB` checkbox. Source says it writes `plugin.loop.show_irb` and legacy `plugin.loop.show_response_interaction_bar` together and inversely maps `plugin.loop.simple_message_mode` in `agentChatHelpers.ts:560-575` and `QueryOptionsPanel.tsx`. IRB off should hide optional continuation UI while preserving blocked approval cards. That policy is sensible, but the visible wording is still developer-ish: a normal user sees `IRB` without a clear product-language explanation.

### Q3.3 Complex Task Continuation

Status: Blocked.

I did not run a large mutating complex-task prompt because the default text-only path failed, the exact requested fixture could not be created, and the backend showed repeat health stalls around dynamic-tool operations. Historical conversation records in the fallback project show previous file creation, but I am not using older records as fresh proof for this question.

### Q3.4 Forge Chooses Vs User Chooses

Status: Source Pass / Browser Partial.

Source supports `forge_choose` and `user_choose` in `agent_service.py:1239-1442`. `forge_choose` can fill recommendations and continue when meaningful; `user_choose` waits. Status handling includes `waiting`, `filled`, `submitted`, `continued`, and `blocked`. Fresh browser verification did not reach a live IRB decision state, so this is source/test-backed rather than end-to-end browser-proven today.

### Q3.5 Approval Replay

Status: Test Pass / Browser Not Reproven.

Backend code in `agent_service.py:2505-2848` handles `apply_irb_action` and continuation. Focused tests passed for scoped approval replay: `test_irb_approval_permission_override_is_scoped_to_selected_tool` and `test_phase4_blocked_irb_approval_resumes_inside_irb`. I did not trigger a fresh browser approval card in this audit.

### Q3.6 IRB State Persistence

Status: Partial.

`forge_captured_turn_context_v1` includes `irb_state` and legacy `response_interaction_state` in `agentChatHelpers.ts:260-348`. Backend continuation uses persisted response/IRB metadata in `agent_service.py:2676-2848`. Browser snapshot showed the IRB toggle state and transcript context, but I did not prove waiting/blocked IRB reload persistence end to end.

## 4. Action Truth / Visible Workbench Audit

### Q4.1 Public Steps And Action Timeline

Status: Partial.

Backend builds public steps and response envelopes in `system/kernel/turn_orchestrator.py:1773-1945`; frontend normalizes public steps in `useAgent.ts:299-340` and streaming steps in `useAgent.ts:999-1018`. The visible transcript in the successful GPT-5.5 high tool prompt showed the final file list answer, but not a rich planned/attempted/changed/verified action timeline or action-log drawer. This remains a visibility gap.

### Q4.2 Backend Truth

Status: Pass.

Backend truth records exist. `turn_orchestrator.py:1915-1945` records `irb`, `response_interaction`, `action_ids`, `action_log_refs`, and `action_truth_record_refs`. The problem is not absence of machine-readable truth; it is that the workspace does not consistently surface this as a user-readable action timeline.

### Q4.3 File Create/Edit Auto-Refresh

Status: Partial.

The fallback project Files rail showed two existing model-created files and `/api/runtime/files` returned both with `source_tool_name` / `source` metadata from `write_file`. Fresh GPT-5.5 high tool prompt correctly summarized those visible files. I did not do a new write/edit in this pass, so auto-refresh after a fresh mutation is not reproven here.

### Q4.4 Program Creation/Run Truth

Status: Blocked.

I did not create or run a program in this audit. Source and prior project records indicate program concepts exist, but fresh runtime reliability was not stable enough to make this a clean browser proof. Local script execution is disabled by default unless `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1`, so any program/run UX must make blocked execution explicit.

## 5. Forge Instinct / Serious Mission Starter Audit

### Q5.1 Big Ambiguous Creation Intent

Status: Blocked.

Not freshly tested. Runtime instability and fixture creation block made a large mutating mission test unsafe for this audit. Source currently leans more on prompt instructions and IRB/tool policy than deterministic serious-intent orchestration.

### Q5.2 Text-Only Exception

Status: Fail.

On GPT-5.5 high, the explicit text-only prompt still failed with `This model connection did not return a valid TOOL_CALLS JSON block...`. It did avoid creating artifacts, but not because serious-intent policy succeeded; it failed before producing a normal text answer. A separate GPT-5.5 high tool-capable prompt succeeded, so this is specifically a no-tool/final-answer protocol brittleness.

### Q5.3 Mission Starter Source Truth

Status: Partial.

`agents/implementations/react/prompt_builder.py:151-170` defines Build vs Plan behavior, and `prompt_builder.py:481-529` tells the model how to use tools and generated tools. `agents/implementations/react/react_loop.py:359-393` blocks mutating tools in Plan mode. I did not find deterministic serious-mission starter logic that guarantees artifact index creation, assumption/risk surfacing, reusable capability detection, and checkpoint IRB independent of prompt luck. Likely implementation targets: `turn_orchestrator.py`, `agent_service.py`, ReAct prompt/loop, and action-log mining services.

## 6. Dynamic Tool / Cultivation Audit

### Q6.1 Live Dynamic Tool Create/Test/Use

Status: Partial.

REST CRUD exists in `dev/backend/routers/tools.py:57-148` and `dev/backend/services/tools_service.py:95-269`. Tool builder schemas exist in `tools/runtime/tool_executor.py:872-982`. I created a throwaway project-scoped dynamic handler tool by API; create returned 200 and delete returned 200. Its handler test failed because `system/kernel/sandbox.py:120-134` disables local script execution unless `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1`.

Focused pytest for dynamic tools passed with the unsafe local sandbox explicitly enabled. Final live tool list showed `TOTAL=75`, `DYNAMIC=0`, so no throwaway dynamic tool remained.

I did not prove the agent-driven `register_tool` -> auto `test_tool` -> later use flow through GPT-5.5 high in the browser today.

### Q6.2 Local Mode Behavior

Status: Pass.

`tools/runtime/tool_registry.py:1081-1293` suppresses dynamic builder tools in Local mode unless explicit dynamic CRUD intent exists, and exposes live creation routes under `dynamic_both` or explicit CRUD. Focused test `test_phase6_local_mode_hides_dynamic_builder_until_explicit_crud` passed. `/api/tools` still lists all 75 management-visible tools, including builder tools, but model-facing exposure is filtered by schema/route selection.

### Q6.3 Repetition-To-Abstraction

Status: Partial.

I did not find deterministic repetition mining that turns repeated user behavior into a suggested tool/template/workflow. Prompt text and dynamic-tool instructions encourage capability cultivation, and action truth records could support a miner, but the detector itself appears not implemented as a hard controller. Likely targets: action-log service, `turn_orchestrator.py`, `agent_service.py`, and a new pattern detector feeding IRB recommendations.

## 7. Verification And Self-Correction Audit

### Q7.1 Code Verification

Status: Partial.

Tests show verification guardrails exist. Plan mode blocks mutating tools, approval replay is scoped, dynamic tool auto-test logic exists, and selected focused test packs passed. Live behavior is mixed: GPT-5.5 high tool prompt succeeded; GPT-5.5 high text-only prompt failed; backend health required restarts. Forge did not visibly self-correct the text-only protocol failure.

### Q7.2 Dynamic Tool Verification

Status: Partial.

`agents/implementations/react/observation_handler.py:655-705` auto-appends dynamic tool tests after successful `register_tool`, and `test_register_tool_auto_tests_with_safe_example_args` passed. Failed tests are recorded in tool metadata by `tools/runtime/tool_registry.py:923-982`. In live REST testing, failed handler execution was visible through API status but not through a polished user-facing flow.

## 8. Memory And Session Continuity Audit

### Q8.1 Same-Session Continuation

Status: Partial.

Same-session transcript persisted. `/api/projects/.../conversations` returned the original failed prompt, the GPT-5.5 high failed text-only prompt, and the GPT-5.5 high successful file-list prompt in one session. The agent recovered the current project file list in the later tool-capable prompt.

### Q8.2 New-Session Same-Project Continuation

Status: Blocked.

I did not create a new session in the same project because the audit already hit project-limit and backend-stability issues. Source indicates project files and memory scopes should support same-project recovery, but this was not freshly browser-proven.

### Q8.3 Project Isolation

Status: Source/Test Partial.

Options showed `Current Project` access and `Current Session` memory. Tool APIs enforce project access in `ToolsService._ensure_project_access`, and focused project-scoping/dynamic-tool tests exist. I did not switch projects in the browser during this audit, so no fresh visual bleed test was completed.

### Q8.4 Memory Authority

Status: Partial.

Memory context is included as context, not direct instruction, through memory context builder/service paths. Tombstones are implemented in `memory_service.py` and filtered by `memory_context_builder.py`; focused test `test_phase3_explicit_remember_and_forget_enforce_tombstones` passed. Browser transcript showed memory context chips/trace labels, but not a full user-facing tombstone warning flow.

## 9. Continuation Mode Audit

### Q9.1 Current Continuation Controls

Status: Partial.

Current controls include Build/Plan, IRB toggle, `forge_choose` / `user_choose`, follow-up buttons, thread-fork controls, and IRB actions. They are mostly independent from agent type in source. I did not find a production-ready public `Nonstop` / continue-until-blocked mode; that appears to be plan/docs territory, not an implemented workspace control.

### Q9.2 Single Agent Continuation

Status: Partial.

Single Agent can continue multi-step work through the normal ReAct loop, tool calls, IRB continuations, and follow-up context. What stops it today: model/final-answer protocol failures, max iterations, missing deterministic mission starter, missing public continuation mode, sandbox gates, and inconsistent visible action truth. Multi Agent is not required for basic checkpointed continuation, but Single Agent needs stronger controller policy and recovery surfaces.

## 10. Final Verdict And Implementation Recommendations

Short honest verdict: Forge is partly acting like Forge, but not reliably enough. The strongest pieces are real: governed tools, Build/Plan, IRB contracts, action truth records, dynamic-tool APIs, memory tombstones, project-scoped files, and live GPT-5.5 high tool use. The gaps are also real: public 3-agent semantics are wrong, text-only final-answer protocol can fail even on GPT-5.5 high, backend health can hang under tool flows, action truth is underexposed, and serious mission behavior is not deterministic.

Top 10 blocking issues:

1. `Advanced Multi Agent` is visible publicly despite the corrected 3-agent doctrine.
2. Public label says `Super Multi Agent` instead of `Super Agent`.
3. GPT-5.5 high text-only turns can fail with invalid `TOOL_CALLS` fallback.
4. Backend health hung before testing and again after dynamic-tool API exercise.
5. Two frontend dev servers (`3000` and `3001`) were serving the workspace.
6. Exact requested clean audit project could not be created because active project limit was reached.
7. IRB exists in source/tests but did not provide useful recovery for the fresh text-only failure.
8. Action truth exists in backend records but is not consistently visible as a rich workbench timeline.
9. Dynamic handler execution is blocked by default sandbox policy and needs clearer UX.
10. Serious mission starter and repetition-to-abstraction are prompt-shaped more than deterministic.

Top 10 strengths:

1. Browser Use worked and loaded the real workspace.
2. GPT-5.5 high tool-capable prompt succeeded and listed current project files.
3. Backend and engine health passed after restart.
4. Build/Plan guardrails are backed by source and tests.
5. Runtime taskation currently normalizes to Single Agent only.
6. Tool exposure filtering for Local vs Local & Live is implemented and tested.
7. Dynamic-tool CRUD routes exist.
8. Dynamic-tool auto-test logic exists and focused tests pass.
9. Memory tombstones are implemented and tested.
10. Response envelope/action truth fields exist in the kernel.

Recommended phase order:

1. Reliability gate: stabilize backend health, remove duplicate dev-server confusion, add health-after-tool-flow regression.
2. Corrected 3-agent cleanup: public labels exactly `Single Agent`, `Multi Agent`, `Super Agent`; hide/migrate `Advanced Multi Agent`.
3. GPT-5.5 high final-answer/no-tool protocol fix.
4. Action truth workbench: expose planned/attempted/changed/verified/failed/action refs.
5. IRB lived UX pass: recovery, blocked approvals, resource chips, persistence.
6. Serious mission starter controller: deterministic artifact index, assumptions, risks, next actions.
7. Dynamic tool live flow UX: create/test/use status and sandbox-gated explanations.
8. Repetition-to-abstraction detector.
9. Continuation mode contract and UI.
10. Multi Agent implementation after Single Agent is solid.
11. Super Agent governance only after Multi Agent command authority is real.

Safe to parallelize:

- 3-agent label cleanup and tests.
- Action truth UI design contract.
- Serious mission starter contract design.
- Visual direction for IRB/action timeline.
- Documentation sync after contracts are accepted.

Must be serial:

- Backend reliability before broad browser E2E claims.
- Final-answer protocol before text-only exception claims.
- Multi Agent after corrected public semantics.
- Super Agent after governance and command authority.

Highest-risk files/tests:

- `tools/runtime/tool_manager.py`
- `agents/implementations/react/runtime_agent.py`
- `system/kernel/turn_orchestrator.py`
- `dev/backend/services/agent_service.py`
- `dev/frontend/src/lib/api.ts`
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts`
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx`
- `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx`
- `tools/runtime/tool_registry.py`
- `system/kernel/sandbox.py`

Where Opus should design contracts: 3-agent public contract, continuation modes, serious mission starter, action truth schema, IRB user-language states, dynamic-tool UX contract, and Super Agent command governance.

Where GPT-5.5 xhigh Codex should implement/test: protocol fix, backend health regression, 3-agent cleanup, frontend/backend tests, dynamic-tool sandbox messaging, action timeline wiring, and Browser Use E2E.

Where Gemini should do visual direction: IRB dock language, action timeline/workbench layout, mission starter progress UI, dynamic-tool test status UI, and agent-structure selector clarity.

Explicit 3-agent cleanup recommendation: remove `Advanced Multi Agent` from public UI/docs now. Keep only `Single Agent`, `Multi Agent`, and `Super Agent` as public labels. Treat `advanced_multi_agent` as a bug/internal enum needing migration, not a disabled public placeholder. Rename public `Super Multi Agent` to `Super Agent`. Add frontend, backend, and docs-search tests so the fourth public label cannot return.

| Area | Pass/Partial/Blocked/Fail | Evidence | Recommended phase | Risk |
| --- | --- | --- | --- | --- |
| 3-agent public semantics | Fail | Browser dropdown showed `Advanced Multi Agent` and `Super Multi Agent`; source and GLANCE contain same labels | Phase 2 | High |
| Runtime reliability | Partial | Backend health timed out before restart and after dynamic-tool API exercise; passed after restart | Phase 1 | High |
| IRB | Partial | `forge_irb_v2` source/tests exist; fresh text-only failure did not show useful IRB recovery | Phase 5 | High |
| Action truth | Partial | Kernel records action refs/public steps; browser did not show rich timeline/drawer | Phase 4 | Medium |
| Serious mission starter | Blocked | Not freshly tested; source appears prompt-shaped, not deterministic | Phase 6 | High |
| Dynamic tool live flow | Partial | REST create/delete worked; handler test blocked by sandbox; agent-driven flow not proven | Phase 7 | High |
| Repetition-to-abstraction | Partial | Tool cultivation instructions exist; deterministic detector not found | Phase 8 | Medium |
| Verification/self-correction | Partial | Focused tests passed; live text-only protocol failure did not self-correct | Phase 3 then 7 | High |
| Memory/session continuity | Partial | Same-session transcript persisted; memory tombstone test passed; new-session/project-switch not reproven | Phase 9 | Medium |
| Continuation modes | Partial | IRB/follow-up controls exist; no public Nonstop/continue-until-blocked implementation found | Phase 9 | Medium |
| Single Agent Forge instinct | Partial | GPT-5.5 high tool prompt worked; text-only exception failed; deterministic mission behavior missing | Phase 3 then 6 | High |
| Multi Agent readiness | Blocked | Runtime normalizes to `agent`; non-agent modes disabled placeholders | Phase 10 | High |
| Super Agent governance readiness | Blocked | Public label wrong; recursive/governed command authority not implemented | Phase 11 | Very high |
