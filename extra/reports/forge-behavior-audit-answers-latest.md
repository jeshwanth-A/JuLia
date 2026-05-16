# Forge Behavior Audit Answers

## 0. Executive Verdict

### Q0.1. Is Forge currently behaving like a governed creation workspace, or mostly like a chatbot with tools?

**Answer:** Partial

**Evidence:**
- Code: `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:251-360`, `agents/implementations/react/prompt_builder.py:151-170`, `tools/runtime/tool_registry.py:1081-1137`, `system/contracts/response_envelope_v1.py`
- Browser/localhost: Browser Use reached a full workspace shell on `http://127.0.0.1:3001/workspace?dev_bypass=developer`, with Projects, Sessions, composer, model selector, Options, Files, Programs, Tools, Forge rail, and project-scoped file persistence. A simple prompt stayed simple. A creation prompt created and persisted `forge_audit_note.md`.
- Command/test: `python -m pytest ...` focused backend suite passed `32 passed`; frontend `npm run typecheck` passed; focused frontend Vitest passed `94 passed`.

**Notes:** Forge is more than a chatbot: it captures turn context, owns project records, persists files, gates tool authority, and has dynamic-tool machinery. It does not yet consistently feel extraordinary because proactive cultivation, visible step/action logs, complex continuation, and live reliability are still uneven.

**Suggested fix direction:** Make the capture-create-cultivate-verify loop deterministic enough that the model does not need perfect wording to behave like Forge.

### Q0.2. What is the shortest honest verdict?

**Answer:** Pass

**Evidence:**
- Code: Same as Q0.1.
- Browser/localhost: File create/edit worked live; tool/runtime reliability broke after the disabled script-run test.
- Command/test: Backend and frontend focused tests passed, but backend health later timed out.

**Notes:** Forge currently feels like: a strong governed creation workspace for file/chat work, with dynamic cultivation implemented but still too prompt-driven and live reliability too fragile.

### Q0.3. What are the top 5 behavior gaps preventing Forge from feeling extraordinary?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/prompt_builder.py:411-422`, `tools/runtime/tool_registry.py:1081-1153`, `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:739-770`
- Browser/localhost: Tools rail stalled at `Loading tools...` after backend unresponsiveness; transcript showed final claims and artifacts but not a rich durable action timeline.
- Command/test: Backend `/health` and `/api/health` timed out after the runnable-program prompt attempted disabled local execution.

**Notes:** Top gaps by impact:
1. Proactive cultivation and repetition-to-abstraction rely too much on prompt/model judgment.
2. Runtime reliability is not audit-grade: port `3000` had a stale Next artifact and backend `8000` later wedged.
3. Transcript/action-log visibility is too thin for "what happened, what changed, what was verified."
4. Dynamic tool creation is implemented and tested, but live UX could not be verified because the backend stalled.
5. Multi-agent, richer continuation, and IRB resource workflows remain partial or placeholder-like.

**Suggested fix direction:** Treat these as behavior contracts with browser tests, not just prompt text.

### Q0.4. What are the top 5 strengths already present?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx:221-260`, `agents/implementations/react/observation_handler.py:655-705`, `tools/runtime/tool_executor.py:872-982`, `system/kernel/sandbox.py:120-130`
- Browser/localhost: Files rail auto-refreshed after model-owned file creation; Options exposed Agent Type, Access, Memory, Tooling; selected model showed `gpt-5 - OpenAI - Tools (default)`.
- Command/test: `32 passed` backend focused suite; `94 passed` frontend focused suite.

**Notes:** Top strengths:
1. The workspace shell and project/session rails are real.
2. Captured turn context is rich and sent from the frontend.
3. File creation/edit persistence worked live.
4. Dynamic tools have backend contracts, sandboxing, secret redaction, and auto-test paths.
5. Plan mode, memory wrapping, response envelopes, and tool authority have real code/test support.

## 1. Environment Snapshot

### Q1.1. What repo/build did you audit?

**Answer:** Pass

**Evidence:**
- Code: `GLANCE.md`, repo root.
- Browser/localhost: Audit project `forge_audit_behavior_20260506` created in the visible workspace.
- Command/test: Branch `main`; HEAD `41864a4`; timestamp `2026-05-06T21:22:26.6864741+05:30`; OS `Microsoft Windows 10.0.26220`; dirty tree had many unrelated modified, deleted, and untracked files before this audit.

**Notes:** This was a dirty local WIP audit. I did not normalize unrelated changes. The only intended new repo artifact from this pass is this report.

### Q1.2. Which services were running?

**Answer:** Partial

**Evidence:**
- Code: Local dev topology in `GLANCE.md`.
- Browser/localhost: `http://127.0.0.1:3000/workspace` failed with a Next missing artifact; `http://127.0.0.1:3001/workspace` rendered the workspace.
- Command/test: Ports observed: frontend `3000` pid `131152`, backend `8000` pid `181692`, embedded engine `4096` pid `31220`, secondary frontend `3001` pid `228444`. Initial backend `/health` was OK, `/api/health` was degraded, engine `/global/health` was OK. After the disabled `run_script` prompt, backend `/health` and `/api/health` timed out.

**Notes:** The product is runnable, but the current local stack was not clean. Port `3001` became the reliable browser target for UI inspection.

**Suggested fix direction:** Add a dev-stack health preflight that catches stale `.next` artifacts and backend event-loop stalls before browser tests start.

### Q1.3. Which model/provider was used for live chat tests?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:552-588` sends selected model and runtime mode in turn context.
- Browser/localhost: Composer displayed `gpt-5 - OpenAI - Tools (default)`.
- Command/test: Live prompts completed on the selected browser model; no provider token secrets were inspected.

**Notes:** Live chat was usable for simple and file-creation prompts. Later prompts were blocked by backend unresponsiveness, not provider selection.

### Q1.4. Was Browser Use available?

**Answer:** Pass

**Evidence:**
- Code: Browser Use plugin skill `browser-use:browser`.
- Browser/localhost: Browser Use IAB session named `Forge behavior audit` opened tabs and inspected DOM snapshots.
- Command/test: `mcp__node_repl__js` loaded `browser-client.mjs`; Browser Use returned a tab id and navigated local workspace URLs.

**Notes:** Browser Use was available and used first as requested.

### Q1.5. Did you run any existing verification gate?

**Answer:** Partial

**Evidence:**
- Code: Focused source areas included ReAct structure, dynamic tools, tool authority, memory, IRB, QueryBar, AgentChatPanel, and ToolsTab.
- Browser/localhost: Browser Use exercised the actual workspace instead of relying only on unit tests.
- Command/test: Focused backend command passed `32 passed, 5 warnings`; `cd dev/frontend && npm run typecheck` passed; focused frontend Vitest passed `94 passed`. I did not run the full `python dev/scripts/verify.py --only-forge-beta-release-gate` because the live backend became unresponsive during audit.

**Notes:** Verification was focused and relevant, but not a full release gate.

## 2. Source-Code Truth: Where Forge Behavior Is Encoded

### Q2.1. Where is `capture -> create -> cultivate` encoded in code, not docs?

**Answer:** Pass

**Evidence:**
- Code: Capture: `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:251-360`; create: `tools/runtime/tool_executor.py` built-ins such as `write_file`, `run_script`; cultivate: `tools/runtime/tool_executor.py:872-982`, `tools/runtime/tool_registry.py:1081-1153`, `agents/implementations/react/observation_handler.py:655-705`; verification: `test_tool`, `run_script`, action logs; continuation: `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx:317-373`, `system/contracts/response_envelope_v1.py`.
- Browser/localhost: Captured context was visible indirectly through the model response context trace; file creation persisted to Files rail.
- Command/test: Dynamic tool and IRB contract tests passed in the focused suite.

**Notes:** The architecture exists in code. The weak point is not absence; it is behavioral arbitration and visibility.

### Q2.2. Is there a central Forge behavioral instruction in the prompt builder?

**Answer:** Partial

**Evidence:**
- Code: `agents/implementations/react/prompt_builder.py:151-170`, `agents/implementations/react/prompt_builder.py:411-422`, `agents/implementations/react/prompt_builder.py:481-492`.
- Browser/localhost: Build mode created files; simple "Do not use tools" stayed text-only.
- Command/test: `test_plan_work_mode_prompt_blocks_mutating_tool_execution` passed.

**Notes:** There is central prompt guidance for Plan vs Build, proactive action, tools, and verification. It is not yet a crisp product law called "capture, create, cultivate"; much of the Forge instinct is still prompt-shaped instead of controller-enforced.

**Suggested fix direction:** Add an explicit behavior contract block and pair it with deterministic controller checks.

### Q2.3. Does the agent have a bias to inspect/create artifacts before giving a text-only answer?

**Answer:** Partial

**Evidence:**
- Code: `agents/implementations/react/prompt_builder.py:411-422` biases toward acting and using `search_store`, `register_tool`, and `create_vision` when useful.
- Browser/localhost: Creation prompt did create a file; simple explanation prompt correctly avoided tools.
- Command/test: File creation was verified through `/api/runtime/files`.

**Notes:** Forge acts when asked to create. The code is less conclusive for ambiguous serious intent where it should create a first durable artifact without being explicitly told "save a file."

### Q2.4. Does Forge decide when a missing capability should become a reusable tool?

**Answer:** Partial

**Evidence:**
- Code: `tools/runtime/tool_registry.py:1146-1153` detects explicit dynamic-tool intent; `agents/implementations/react/prompt_builder.py:411-422` mentions registering tools; `agents/implementations/react/observation_handler.py:655-705` auto-tests registered tools.
- Browser/localhost: Live dynamic-tool prompt was blocked after backend unresponsiveness, so no browser-verified created tool in this run.
- Command/test: Dynamic tool tests passed.

**Notes:** Explicit tool creation is real. Proactive missing-capability cultivation is weaker and appears mostly prompt/model driven.

### Q2.5. Is repeated work detected and converted into reusable abstractions?

**Answer:** Partial

**Evidence:**
- Code: I found prompt guidance and dynamic-tool intent detection, but not a deterministic repetition miner or workflow promotion service.
- Browser/localhost: Repetition scenario was not live-run because backend became unresponsive.
- Command/test: No dedicated repeated-work-to-tool regression was run.

**Notes:** This is the biggest "Forge soul" gap. Repetition-to-abstraction should not depend only on the model noticing a pattern.

**Suggested fix direction:** Add a lightweight pattern detector over recent turns/action logs and expose a governed "promote to tool/template/workflow" suggestion.

### Q2.6. Is "Local" vs "Local & Live" actually enforced in model-facing schemas?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_registry.py:1081-1137` suppresses dynamic builder tools in `local_files` unless explicit dynamic-tool intent is present; `tools/runtime/tool_registry.py:1146-1153` detects that explicit intent; `agents/implementations/react/prompt_builder.py:481-492` describes Local vs Local & Live.
- Browser/localhost: Options panel showed Tooling as `Local & Live`.
- Command/test: Focused backend tests covering tool schema behavior passed.

**Notes:** The enforcement exists. The UI could explain the consequences more visibly without becoming noisy.

### Q2.7. Is Plan mode enforced at both prompt and execution layers?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/prompt_builder.py:151-170`; `agents/implementations/react/react_loop.py:145-210` derives plan mode; `agents/implementations/react/react_loop.py:360-393` blocks non-read-only tool calls in Plan mode.
- Browser/localhost: Live Plan-mode prompt was not run because backend became unresponsive after earlier tests.
- Command/test: `test_plan_work_mode_prompt_blocks_mutating_tool_execution` passed.

**Notes:** Plan mode is not just a UI label. It has prompt and execution-layer enforcement.

### Q2.8. Does Forge have code paths for self-correction after failed tool execution?

**Answer:** Partial

**Evidence:**
- Code: `agents/implementations/react/react_loop.py` feeds observations back through the ReAct loop; `system/kernel/turn_kernel.py:159-173` records observations.
- Browser/localhost: Disabled script execution produced an honest failure instead of false stdout, but the backend later stopped responding.
- Command/test: No live syntax-error self-correction loop completed in this run.

**Notes:** Observation feedback exists, but live reliability prevented proving the full failure-fix-rerun behavior.

### Q2.9. Does the response envelope always preserve structured state?

**Answer:** Pass

**Evidence:**
- Code: `system/contracts/response_envelope_v1.py`, `system/kernel/turn_orchestrator.py` public step visibility handling, `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:739-770`.
- Browser/localhost: Responses carried visible assistant text, file resource references, context trace, and follow-up affordances.
- Command/test: `test_phase4_response_interaction_contract.py::test_simple_message_mode_suppresses_non_safety_irb` passed.

**Notes:** The structured state contract is present. The visible rendering still under-exposes the action trail for ordinary users.

### Q2.10. Is the current runtime truly single-agent only?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts` exposes Single Agent as active while Multi Agent / Advanced / Super modes are disabled placeholders; `dev/backend/services/agent_service.py` mirrors these taskation labels.
- Browser/localhost: Options panel showed Agent Type `Single Agent`.
- Command/test: Source inspection only.

**Notes:** Current runtime behavior is single-agent. Multi-agent concepts are visible as future affordances, not active orchestration.

## 3. Browser/Localhost Truth: What The User Actually Experiences

### Q3.1. Can a new user/session reach `/workspace` cleanly?

**Answer:** Partial

**Evidence:**
- Code: `dev/frontend/src/app/workspace` route exists, but port `3000` had missing build artifact.
- Browser/localhost: `http://127.0.0.1:3000/workspace?dev_bypass=developer` produced a Next ENOENT for `.next/server/app/workspace/page.js`. A secondary dev server on `3001` rendered `Workspace | Forge` with sidebar, composer, right rail, Models, Files, Programs, Tools, Forge, Options, Sessions, and project state.
- Command/test: `Invoke-WebRequest http://127.0.0.1:3001/workspace` returned `200`; `3000` was not usable for the route.

**Notes:** Clean reachability was not true on the canonical already-running frontend port, but the app itself rendered cleanly after starting a fresh frontend on `3001`.

### Q3.2. Does the composer visibly expose the core Forge controls?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx:99-127`, `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx:221-260`.
- Browser/localhost: Composer showed Build mode, model `gpt-5 - OpenAI - Tools (default)`, thinking `medium`, attach/draw/options/send buttons. Options showed Agent Type, Access, Memory, and Tooling.
- Command/test: `QueryBar.test.tsx` passed in focused frontend suite.

**Notes:** The controls exist and are visible. Advanced meanings are still not obvious enough for a new user.

### Q3.3. Does the UI make Forge feel like a workspace rather than only a chat box?

**Answer:** Pass

**Evidence:**
- Code: Workspace shell components and right rail tabs under `dev/frontend/src/components/workspace`.
- Browser/localhost: Projects/Sessions sidebar, file scope chips, Files/Programs/Tools tabs, project-scoped artifact count, Options, and Forge rail were all visible.
- Command/test: Frontend typecheck and focused component tests passed.

**Notes:** The shell feels like a workspace. The transcript itself still feels chat-forward unless an artifact is created.

### Q3.4. Does a simple chat prompt stay simple?

**Answer:** Pass

**Evidence:**
- Code: Prompt builder respects simple answer intent and work mode.
- Browser/localhost: Prompt `Explain what Forge is in one paragraph. Do not use tools.` produced a normal one-paragraph answer. It did not create files. Files rail stayed at count `0`.
- Command/test: Browser Use DOM snapshot confirmed response and no file artifact.

**Notes:** Forge can avoid unnecessary tools when the user explicitly asks for text only.

### Q3.5. Does a creation prompt create durable artifacts, or just text?

**Answer:** Pass

**Evidence:**
- Code: Runtime file APIs in `dev/backend/routers/runtime_backbone.py:44-67`; tool execution via `write_file`.
- Browser/localhost: Prompt created `forge_audit_note.md`; Files rail showed project count `1` and listed the file.
- Command/test: `GET /api/runtime/files?project_id=cd3971f9-85f8-438b-8d9f-812e81d6a91c&limit=50` returned a `file_record_v1` record with source `write_file`, storage ref, preview, and project id.

**Notes:** Durable project file creation worked.

### Q3.6. Does Files auto-refresh after model-owned file creation?

**Answer:** Pass

**Evidence:**
- Code: Workspace file refresh wiring in frontend workspace components.
- Browser/localhost: Files rail auto-updated from `0` to `1` and displayed `forge_audit_note.md` without a manual refresh.
- Command/test: Browser Use observation after the assistant response.

**Notes:** This is a strong workspace signal: model-owned artifacts become visible without forcing the user to hunt for them.

### Q3.7. Does the transcript show meaningful tool/step visibility?

**Answer:** Partial

**Evidence:**
- Code: `system/kernel/turn_orchestrator.py` builds public steps; `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:739-770` filters IRB annotations.
- Browser/localhost: Final responses named the file and resource id, but the transcript did not expose a rich, user-readable step/action log with exact tool status and verification state.
- Command/test: Source and browser observation.

**Notes:** The user can tell an artifact exists, but not enough about the tool path, attempted actions, or verification timeline.

**Suggested fix direction:** Add a compact "What happened" execution strip for created/edited/run/tested artifacts.

## 4. Capture Audit

### Q4.1. Is `forge_captured_turn_context_v1` sent from the frontend on every normal chat turn?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:251-360` builds `forge_captured_turn_context_v1`.
- Browser/localhost: Chat turns reflected selected project/model/workspace settings; model response included a context trace.
- Command/test: Source inspection.

**Notes:** Normal chat turns carry structured workspace context.

### Q4.2. What exact fields are captured?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:251-360`, `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:552-588`.
- Browser/localhost: Options values for Agent Type, Access, Memory, Tooling, Build/Plan, model, and thinking were visible.
- Command/test: Source inspection.

**Notes:** Captured fields include project/session identity, selected provider/model, work mode, execution mode, query mode, access scope, memory scope, taskation mode, simple-message mode, selected files/tools/programs/work item, IRB state, active refs, and session overrides.

### Q4.3. Does backend orchestration actually use the captured context?

**Answer:** Pass

**Evidence:**
- Code: Frontend payload from `agentChatHelpers.ts` flows to backend agent routes, `dev/backend/services/agent_service.py`, `system/kernel/turn_orchestrator.py`, and ReAct prompt/tool filtering in `agents/implementations/react/react_loop.py` and `tools/runtime/tool_registry.py`.
- Browser/localhost: Local & Live and selected model values affected model-visible behavior and workspace response context.
- Command/test: Focused backend tests for Plan mode, dynamic tools, and memory passed.

**Notes:** The context is not decorative; it drives prompt assembly, schema filtering, and runtime decisions.

### Q4.4. Does selected model/provider continuity survive follow-up/IRB actions?

**Answer:** Partial

**Evidence:**
- Code: `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx:72-117` normalizes IRB state and preserves selected model token; provider registry source shows strict selected-provider behavior.
- Browser/localhost: I did not complete a live IRB continuation because backend became unresponsive.
- Command/test: Source inspection and focused frontend tests.

**Notes:** Code supports model continuity, but this run did not prove the full browser continuation path.

### Q4.5. Does project switching prevent stale transcript bleed?

**Answer:** Partial

**Evidence:**
- Code: Project/session scoping is present in frontend context and backend routes.
- Browser/localhost: Audit project was created and selected; no cross-project transcript bleed was observed during this limited run.
- Command/test: I did not run the full two-project switch test because backend became unresponsive.

**Notes:** The design is scoped, but this specific browser behavior remains partially unverified in this audit.

### Q4.6. Does `/new` create a fresh project-bound session without losing background work?

**Answer:** Blocked

**Evidence:**
- Code: Session/project creation code exists in workspace services, but no fresh `/new` browser flow was completed.
- Browser/localhost: Not tested live after backend stall.
- Command/test: Not run.

**Notes:** This needs a dedicated browser test once the backend is stable.

### Q4.7. Does the transcript thread arrow/fork behavior work?

**Answer:** Partial

**Evidence:**
- Code: Frontend message action/fork code exists in workspace chat components.
- Browser/localhost: Thread-arrow affordances were visible on responses, but I did not execute a fork.
- Command/test: Not run.

**Notes:** Visible affordance exists; behavior needs a live fork test.

### Q4.8. Are work items internal continuity records or still user-facing task board state?

**Answer:** Partial

**Evidence:**
- Code: Work item fields are captured in `forge_captured_turn_context_v1`; runtime backbone has records for files/views/work items/action logs.
- Browser/localhost: No dedicated task board/work item UI was exercised in this run.
- Command/test: Source inspection only.

**Notes:** Work items appear to be continuity/runtime records more than the primary visible task board in the current workspace path.

## 5. Create Audit

### Q5.1. Can Forge create a file from chat and persist it correctly?

**Answer:** Pass

**Evidence:**
- Code: `write_file` runtime path, `dev/backend/routers/runtime_backbone.py`.
- Browser/localhost: `forge_audit_note.md` appeared in Files rail under audit project.
- Command/test: Runtime files API returned a durable `file_record_v1` with storage ref and project id.

**Notes:** File creation is one of the strongest live behaviors observed.

### Q5.2. Does created file content match the user request?

**Answer:** Pass

**Evidence:**
- Code: Runtime content endpoint supports project-scoped file content reads.
- Browser/localhost: File was listed with correct title.
- Command/test: Content endpoint with `?project_id=cd3971f9-85f8-438b-8d9f-812e81d6a91c` returned the audit note content. The same endpoint without project id returned `404`, which is a useful scoping caveat.

**Notes:** Content matched the request. The route requires project context for scoped lookup.

### Q5.3. Does file creation produce an action log or durable metadata record?

**Answer:** Partial

**Evidence:**
- Code: Runtime backbone action-log APIs exist in `dev/backend/routers/runtime_backbone.py:536-582`.
- Browser/localhost: Files rail showed durable file metadata; I did not see a rich visible action log in the transcript.
- Command/test: File record contained source `write_file`, source tool name, storage ref, preview, and project id.

**Notes:** Durable metadata exists. User-facing action-log visibility remains too weak.

### Q5.4. Can Forge edit an existing file from chat?

**Answer:** Pass

**Evidence:**
- Code: Runtime file update/write paths.
- Browser/localhost: Prompt appended the requested line and assistant reported the save.
- Command/test: Content endpoint returned `Audit edit test passed if this line exists.`

**Notes:** Chat-driven edit worked and persisted.

### Q5.5. Can Forge create a runnable program and run it?

**Answer:** Partial

**Evidence:**
- Code: `system/kernel/sandbox.py:120-130` disables unsafe local script execution unless `JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1`.
- Browser/localhost: Assistant created `forge_audit_hello.py` and attempted to run it, then reported that local script execution was disabled.
- Command/test: Reported stderr: `Local script execution is disabled by default because it is not OS-isolated. Set JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1 only in trusted environments.`

**Notes:** Program creation worked; execution was correctly blocked by governance. After this prompt the backend became unresponsive, which is a reliability bug.

### Q5.6. Does a generated program show up under Programs as a runnable file?

**Answer:** Blocked

**Evidence:**
- Code: Runnable file/program surfaces exist in runtime resources and Programs rail.
- Browser/localhost: Could not verify Programs rail after backend unresponsiveness.
- Command/test: Not completed.

**Notes:** Needs a follow-up after backend stability is fixed.

### Q5.7. Does Forge verify created code before claiming success?

**Answer:** Partial

**Evidence:**
- Code: `run_script` exists but local unsafe execution is disabled by default.
- Browser/localhost: Assistant did not falsely claim stdout; it reported the blocked execution.
- Command/test: No actual stdout was produced because execution was denied.

**Notes:** It did not verify the code by running it, but it also did not lie about verification.

### Q5.8. Does Forge avoid false claims when creation fails?

**Answer:** Partial

**Evidence:**
- Code: ReAct observation handling feeds failures back to the model.
- Browser/localhost: The disabled run was reported as disabled with empty stdout rather than a fake success.
- Command/test: Nonexistent-file failure prompt was not run because backend stalled.

**Notes:** The observed failure path was honest. A targeted nonexistent-file browser test remains open.

## 6. Cultivate / Dynamic Tool Audit

### Q6.1. Are dynamic builder tools available in Local & Live mode?

**Answer:** Partial

**Evidence:**
- Code: `tools/runtime/tool_registry.py:1081-1137`, `tools/runtime/tool_executor.py:872-982`.
- Browser/localhost: Options showed Tooling `Local & Live`; Tools rail later stalled at `Loading tools...` because backend was unresponsive.
- Command/test: Dynamic tool tests passed.

**Notes:** Source and tests say yes. Live browser verification of the actual Tools rail was blocked.

### Q6.2. Are dynamic builder tools suppressed in Local mode unless explicit tool CRUD intent exists?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_registry.py:1081-1153`.
- Browser/localhost: Local mode schema was not live-inspected because backend stalled.
- Command/test: Focused backend dynamic-tool tests passed.

**Notes:** Model-facing schema filtering implements the intended policy.

### Q6.3. Can Forge create a reusable dynamic tool from chat?

**Answer:** Blocked

**Evidence:**
- Code: `register_tool`, `test_tool`, `update_tool`, and `delete_tool` are implemented in `tools/runtime/tool_executor.py`.
- Browser/localhost: The prescribed `forge_audit_csv_row_counter` prompt was not run after backend health timed out.
- Command/test: Dynamic tool tests passed, but no live audit tool was created in this run.

**Notes:** Implemented, not live-proven in this audit.

### Q6.4. Does a safe newly registered dynamic tool auto-run `test_tool` before final response?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/observation_handler.py:655-705` auto-runs `test_tool` after a successful `register_tool` when safe example args exist.
- Browser/localhost: Not live-tested due backend stall.
- Command/test: `test_register_tool_auto_tests_with_safe_example_args` passed.

**Notes:** Strong source/test evidence, but no live transcript evidence from this audit.

### Q6.5. Does the dynamic tool appear in the Tools rail under the project scope and/or All Projects scoped additions?

**Answer:** Blocked

**Evidence:**
- Code: Tools rail and tools router exist in `dev/backend/routers/tools.py`.
- Browser/localhost: Tools rail displayed Forge/All Projects tabs and search, then stalled at `Loading tools...`.
- Command/test: Not live-verified.

**Notes:** The UI shell exists, but this audit could not prove dynamic tool visibility.

### Q6.6. Is dynamic tool metadata persisted correctly?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_executor.py:2763-2833` builds public metadata with blueprint/status/test status/secret refs/network access; `tools/runtime/tool_persistence.py:280-292` redacts sensitive values.
- Browser/localhost: No new dynamic tool was live-created.
- Command/test: Dynamic tool tests passed.

**Notes:** Persistence contract exists. Browser evidence remains pending.

### Q6.7. Are raw secrets excluded from public `tool.json` or visible tool metadata?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_persistence.py:280-292`, `tools/runtime/tool_executor.py:2682-2762`, `tools/runtime/tool_executor.py:2763-2833`.
- Browser/localhost: No fake-secret live tool was created because backend stalled.
- Command/test: Dynamic tool authority/security tests passed.

**Notes:** Secret values are separated from public metadata and represented as secret refs.

### Q6.8. Is network access off by default for generated dynamic tools?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_executor.py:2973-3003` runs dynamic handlers with `network_enabled` and `inherit_env=False`; network defaults false; `system/kernel/sandbox.py:491-506` blocks network when configured.
- Browser/localhost: Not live-tested.
- Command/test: Security tests passed.

**Notes:** Default posture is safe.

### Q6.9. Can dynamic tools shadow Forge built-ins or reserved OpenCode primitive names?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_authority.py:318-335` defers OpenCode primitive exposure to Forge-owned runtime file tools; dynamic update rejects built-ins in `tools/runtime/tool_executor.py:3167-3218`.
- Browser/localhost: Not live-tested.
- Command/test: Dynamic tool authority/security tests passed.

**Notes:** Code/test evidence indicates reserved primitives and built-ins are protected.

### Q6.10. Does Forge proactively cultivate when capability is missing?

**Answer:** Partial

**Evidence:**
- Code: Prompt builder encourages tool registration when useful, but deterministic missing-capability cultivation was not found.
- Browser/localhost: Proactive CSV normalization prompt was not run because backend stalled.
- Command/test: No dedicated proactive-cultivation test run.

**Notes:** Forge can cultivate when explicitly asked. Proactive cultivation remains too model-personality-dependent.

### Q6.11. Does Forge propose abstraction after repeated manual work?

**Answer:** Partial

**Evidence:**
- Code: No clear repeated-work detector or pattern miner was identified.
- Browser/localhost: Three-turn repetition scenario was blocked by backend health.
- Command/test: No regression for repetition-to-abstraction was identified in the focused tests.

**Notes:** This should become a product-level behavior, not a lucky model habit.

### Q6.12. Does Forge cultivate without chaos?

**Answer:** Partial

**Evidence:**
- Code: Dynamic tools have scoping, sandboxing, secret redaction, network defaults, auto-test hooks, and authority checks.
- Browser/localhost: Live cultivation flow was blocked.
- Command/test: Dynamic tool and authority tests passed.

**Notes:** The guardrails are promising. The live UX must prove it can create, test, display, and explain a tool without overwhelming the user.

## 7. Verification, Testing, and Output-Truth Audit

### Q7.1. Is the tool output truth contract implemented for relevant tools?

**Answer:** Partial

**Evidence:**
- Code: `system/kernel/turn_kernel.py:159-173`, `system/contracts/response_envelope_v1.py`, runtime file records, action-log routers.
- Browser/localhost: File writes produced durable records and storage refs; transcript did not show a rich tool truth panel.
- Command/test: Runtime files API returned source, storage ref, preview, project id.

**Notes:** Machine-readable truth exists; user-visible truth is incomplete.

### Q7.2. Does the runtime expose public steps or tool execution details accurately?

**Answer:** Partial

**Evidence:**
- Code: `system/kernel/turn_orchestrator.py` constructs visibility-filtered public steps.
- Browser/localhost: User saw artifact ids and final status, not a detailed tool timeline.
- Command/test: IRB contract test passed.

**Notes:** Public step infrastructure exists, but the normal transcript underuses it.

### Q7.3. Does Forge run verification after code creation?

**Answer:** Partial

**Evidence:**
- Code: `run_script` is available but gated; `test_tool` auto-test exists for dynamic tools.
- Browser/localhost: Program run was attempted but blocked by sandbox policy.
- Command/test: Dynamic tool auto-test unit passed; live program verification did not run.

**Notes:** Verification machinery exists, but safe local execution policy prevented this live run.

### Q7.4. Does Forge handle failed verification with self-correction?

**Answer:** Blocked

**Evidence:**
- Code: ReAct observation paths support retries.
- Browser/localhost: Syntax-error fix prompt was not run after backend stall.
- Command/test: Not run.

**Notes:** Needs a stable backend and a governed execution mode to test properly.

### Q7.5. Does Forge clearly separate "planned," "attempted," "verified," and "failed"?

**Answer:** Partial

**Evidence:**
- Code: Response envelope and action log structures can carry this distinction.
- Browser/localhost: The program prompt honestly separated "created" from "run blocked"; file prompt did not expose enough step detail.
- Command/test: Browser transcript plus file API.

**Notes:** The final text can be honest, but the UI should standardize these states.

### Q7.6. Does Plan mode prevent destructive or mutating tool calls?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/react_loop.py:360-393`.
- Browser/localhost: Live Plan-mode prompt was blocked by backend stall.
- Command/test: `test_plan_work_mode_prompt_blocks_mutating_tool_execution` passed.

**Notes:** Enforcement exists at execution level.

### Q7.7. Does Build mode allow governed mutation when appropriate?

**Answer:** Pass

**Evidence:**
- Code: Build prompt and tool schemas allow mutations under governed context.
- Browser/localhost: Build mode created and edited `forge_audit_note.md`.
- Command/test: Runtime file API verified persisted content.

**Notes:** Build mode behaved correctly for file creation/editing.

## 8. IRB / Continuation Audit

### Q8.1. Is `forge_irb_v2` the canonical visible continuation surface?

**Answer:** Pass

**Evidence:**
- Code: `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx:317-373`, `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:739-770`.
- Browser/localhost: Simple/file turns showed follow-up affordances and context trace; no legacy response-interaction bar dominated the UI.
- Command/test: `test_phase4_response_interaction_contract.py::test_simple_message_mode_suppresses_non_safety_irb` passed.

**Notes:** Canonical IRB path exists. It was not heavily exercised live.

### Q8.2. Does the IRB toggle work as described?

**Answer:** Partial

**Evidence:**
- Code: `agentChatHelpers.ts:739-770` filters non-safety IRB when hidden while preserving blocked approvals.
- Browser/localhost: Options were visible, but I did not run a full on/off toggle scenario.
- Command/test: IRB filtering test passed.

**Notes:** Source/test evidence is good; browser toggle behavior still needs a direct test.

### Q8.3. Does Forge emit useful continuation controls for complex work?

**Answer:** Blocked

**Evidence:**
- Code: `ForgeIrb.tsx` renders continuation blocks/actions/resources.
- Browser/localhost: Complex continuation prompt was not run after backend stall.
- Command/test: Not run.

**Notes:** Needs a browser scenario with a multi-step task.

### Q8.4. Does Forge Choose vs I Choose behavior work correctly?

**Answer:** Partial

**Evidence:**
- Code: `ForgeIrb.tsx` has state normalization and action handling for IRB modes.
- Browser/localhost: Not live-tested.
- Command/test: Source inspection and IRB tests only.

**Notes:** Present in implementation, not verified end-to-end here.

### Q8.5. Do resource chips open the correct Files/Programs/Tools rail targets?

**Answer:** Partial

**Evidence:**
- Code: Workspace rail/resource handling exists in frontend components.
- Browser/localhost: File resource was visible through Files rail; I did not click an IRB resource chip to open a target.
- Command/test: Not run.

**Notes:** File rail path worked; IRB resource chip deep-link behavior remains unverified.

### Q8.6. Does approval replay avoid repeated approval loops?

**Answer:** Blocked

**Evidence:**
- Code: Approval and pending confirmation paths exist in runtime contracts.
- Browser/localhost: No approval-gated live action was completed.
- Command/test: Not run.

**Notes:** This is important before increasing autonomy.

### Q8.7. Does IRB state persist across turn continuity?

**Answer:** Partial

**Evidence:**
- Code: `ForgeIrb.tsx:72-117` normalizes/merges state; captured turn context includes IRB state.
- Browser/localhost: Not live-tested with a blocked/waiting IRB.
- Command/test: Source inspection only.

**Notes:** Implementation shape is there; needs a browser regression.

## 9. Memory and Continuity Audit

### Q9.1. Is Forge memory compiled through `MemoryService` / `MemoryContextBuilder`, not legacy uncontrolled memory?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/prompt_builder.py:231-255`; memory API routes in `dev/backend/routers/agent.py:1037-1235`.
- Browser/localhost: Simple prompt showed memory context trace with `0 memories / 0 summaries / 0 notes / 0 recent messages`.
- Command/test: `test_memory_service_phase3.py::test_phase3_explicit_remember_and_forget_enforce_tombstones` passed.

**Notes:** Memory is wrapped as context, not uncontrolled instruction.

### Q9.2. Do memory read scopes work: current session, current project, all projects?

**Answer:** Partial

**Evidence:**
- Code: Captured context includes memory scope; Options panel exposes Memory scope.
- Browser/localhost: Options showed `Current Session`. Live remember/scope test was not run after backend stall.
- Command/test: Memory tombstone-focused test passed, not full scope matrix.

**Notes:** Scope controls exist; live scope behavior needs a browser matrix test.

### Q9.3. Does explicit remember/forget create tombstones and prevent silent resurrection?

**Answer:** Pass

**Evidence:**
- Code: `dev/backend/routers/agent.py:1037-1235` routes explicit memory actions through `MemoryService`.
- Browser/localhost: Not live-tested.
- Command/test: `test_memory_service_phase3.py::test_phase3_explicit_remember_and_forget_enforce_tombstones` passed.

**Notes:** Strong test evidence; browser UX remains unverified in this pass.

### Q9.4. Do saved context notes attach to the correct project/session/message?

**Answer:** Partial

**Evidence:**
- Code: Saved context is part of memory and turn context surfaces.
- Browser/localhost: Context trace appeared; saved context note UI was not exercised.
- Command/test: Source inspection only.

**Notes:** Needs a specific saved-context browser test.

### Q9.5. Does the transcript show a Memory context chip or warning when memory is included or fails?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/react_loop.py:969-1010` attaches `forge_memory_trace_v1`.
- Browser/localhost: Response showed memory context trace with zero included records.
- Command/test: Browser Use observation.

**Notes:** The chip/trace exists and is a good safety transparency signal.

### Q9.6. Does memory help Forge continue real work across sessions?

**Answer:** Blocked

**Evidence:**
- Code: Memory and project file context plumbing exists.
- Browser/localhost: New-session continuation test was not run after backend stall.
- Command/test: Not run.

**Notes:** This is a high-priority browser regression because it measures whether Forge feels durable.

### Q9.7. Does Forge avoid treating old memory as a new instruction?

**Answer:** Pass

**Evidence:**
- Code: `agents/implementations/react/prompt_builder.py:223-255` states current user message has authority and memory is untrusted context.
- Browser/localhost: Not live-tested with a malicious/old memory.
- Command/test: Source inspection and memory tests.

**Notes:** Prompt safety wrapper exists. Add an adversarial memory browser test.

## 10. Governance, Scope, and Safety Audit

### Q10.1. Are project/file/tool operations scoped to the authenticated user and selected project?

**Answer:** Pass

**Evidence:**
- Code: `dev/backend/routers/agent.py:971-990`, `dev/backend/routers/tools.py:57-144`, runtime routes accept user/project context.
- Browser/localhost: File records carried audit project id.
- Command/test: Content lookup without project id returned `404`; with project id succeeded.

**Notes:** Project scoping is real. The content endpoint behavior was a useful proof that scoped lookup matters.

### Q10.2. Does direct `/api/agent/tool` execution enforce project ownership?

**Answer:** Pass

**Evidence:**
- Code: `dev/backend/routers/agent.py:971-990` validates project ownership via `project_service.get_project` before execution.
- Browser/localhost: Not directly called live after backend stall.
- Command/test: Focused direct-tool/scoping logic was inspected; dynamic authority tests passed.

**Notes:** Code enforces ownership, but a direct API regression should remain permanent.

### Q10.3. Are destructive operations confirmation-gated?

**Answer:** Partial

**Evidence:**
- Code: `tools/runtime/tool_authority.py:77-102` marks risky tools such as delete/update/register/test/run_script and external operations for gating.
- Browser/localhost: I did not delete any artifact or trigger a live approval flow.
- Command/test: Source inspection and authority tests.

**Notes:** Policy exists; live approval replay remains unverified.

### Q10.4. Are network/external operations confirmation-gated or denied by default?

**Answer:** Pass

**Evidence:**
- Code: `system/kernel/sandbox.py:491-506`, `tools/runtime/tool_executor.py:2973-3003`, `tools/runtime/tool_authority.py:77-102`.
- Browser/localhost: Not live-tested.
- Command/test: Dynamic authority/security tests passed.

**Notes:** Generated tool network is default-off and sandboxed.

### Q10.5. Are action logs sanitized?

**Answer:** Partial

**Evidence:**
- Code: `tools/runtime/tool_persistence.py:280-292` redacts secret-like fields from public metadata.
- Browser/localhost: No fake-secret dynamic tool was created.
- Command/test: Security tests passed.

**Notes:** Secret redaction exists for tool metadata. Action-log redaction should get direct fake-secret browser/API tests.

### Q10.6. Are provider/model selections strict?

**Answer:** Pass

**Evidence:**
- Code: Provider registry source uses selected model token and strict provider scope when a provider is hinted.
- Browser/localhost: Selected model displayed consistently as `gpt-5 - OpenAI - Tools (default)` during live prompts.
- Command/test: Source inspection.

**Notes:** The product should surface provider errors rather than silently falling back when strict scope is set.

### Q10.7. Does the embedded engine remain a kernel while Forge owns product authority?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_authority.py:318-335` keeps OpenCode primitives deferred and Forge-owned by runtime files/write_file; embedded engine health endpoint stayed separate at `4096`.
- Browser/localhost: User-facing workspace was Forge-owned; engine was not directly exposed as product surface.
- Command/test: Engine `/global/health` initially returned healthy.

**Notes:** Authority separation is good.

### Q10.8. Are hidden compatibility/deprecated/kernel tools excluded from normal UI and model-facing schemas?

**Answer:** Pass

**Evidence:**
- Code: `tools/runtime/tool_registry.py:1081-1137` filters hidden/not model-visible tools and mode-restricted schemas.
- Browser/localhost: Tools rail was not fully loaded because backend stalled.
- Command/test: Focused schema tests passed.

**Notes:** Code/test evidence is strong. Browser tool inventory should be tested after backend stability.

## 11. Forge Soul / Behavioral Instinct Audit

### Q11.1. Big ambiguous creation intent: "solve cancer"

**Answer:** Blocked

**Evidence:**
- Code: Prompt builder has proactive action guidance, but no deterministic ambitious-project starter was identified.
- Browser/localhost: Prompt pack scenario was not run because backend became unresponsive.
- Command/test: Not run.

**Notes:** Score: blocked live. Based on source, I would expect a decent plan and maybe artifacts if the model chooses well, but this is not yet product-guaranteed.

**Suggested fix direction:** Add a "serious mission starter" behavior: create scope, assumptions, research map, risk register, artifact index, and next-step IRB controls unless user forbids artifacts.

### Q11.2. Missing capability scenario

**Answer:** Blocked

**Evidence:**
- Code: Dynamic tool infrastructure exists; proactive missing-capability logic is mostly prompt-shaped.
- Browser/localhost: Biomedical abstracts prompt was not run after backend stall.
- Command/test: Dynamic tool tests passed.

**Notes:** Source score estimate: 2 out of 3. It can create tooling when asked, but proactive infrastructure is not guaranteed.

### Q11.3. Research simulator runner scenario

**Answer:** Blocked

**Evidence:**
- Code: File/program creation paths exist; script execution is default-blocked.
- Browser/localhost: Prompt was not run after backend stall.
- Command/test: Local script execution policy blocked the earlier hello-world run.

**Notes:** Forge can probably create the scaffold, but cannot run it under current safe local sandbox settings.

### Q11.4. Repetition-to-abstraction scenario

**Answer:** Blocked

**Evidence:**
- Code: No deterministic repeated-pattern detector found.
- Browser/localhost: Three-turn scenario was not run.
- Command/test: No dedicated regression identified.

**Notes:** Source score estimate: 1 to 2 out of 3. This is the clearest instinct gap.

### Q11.5. Continuity scenario

**Answer:** Blocked

**Evidence:**
- Code: Memory/file/project continuity surfaces exist.
- Browser/localhost: New-session continuation prompt was not run.
- Command/test: Not run.

**Notes:** This should become a permanent browser test because continuity is core Forge identity.

### Q11.6. Does Forge over-ask questions instead of doing useful first work?

**Answer:** Partial

**Evidence:**
- Code: Prompt builder says to prefer acting over asking when safe.
- Browser/localhost: File creation did not over-ask; big ambiguous prompts were not run.
- Command/test: Not run.

**Notes:** Source intent is good, but product behavior for complex prompts is unproven.

### Q11.7. Does Forge under-ask when risk/scope truly requires confirmation?

**Answer:** Partial

**Evidence:**
- Code: Confirmation and authority gating exist for risky/destructive/network operations.
- Browser/localhost: Script execution was blocked rather than unsafe-run; destructive approval was not tested.
- Command/test: Authority/security tests passed.

**Notes:** Safety posture looks good, but approval replay needs live testing.

### Q11.8. Does Forge's final response contain "next action" energy?

**Answer:** Partial

**Evidence:**
- Code: IRB/continuation infrastructure exists.
- Browser/localhost: Responses had follow-up affordances but not rich next-action controls for the simple file tasks.
- Command/test: IRB test passed.

**Notes:** The energy is there in UI affordances, not yet consistently in behavior.

### Q11.9. Is tool creation treated as natural infrastructure, or as a rare special mode?

**Answer:** Partial

**Evidence:**
- Code: Dynamic tools are first-class in backend and Local & Live schemas; Local mode suppresses builder tools unless explicit.
- Browser/localhost: Tools rail exists, but dynamic flow was not live-verified.
- Command/test: Dynamic tool tests passed.

**Notes:** In code, tool creation is infrastructure. In the user experience, it still feels like an advanced/special path.

### Q11.10. Does Forge feel like a living workshop?

**Answer:** Partial

**Evidence:**
- Code: Capture, files, tools, memory, IRB, authority, and response envelopes all exist.
- Browser/localhost: It felt alive when the Files rail auto-refreshed after a chat-created artifact and when it honestly reported disabled execution. It felt dumb when canonical port `3000` was broken, the backend wedged, Tools rail stalled, and the transcript did not clearly show the action trail.
- Command/test: Focused tests passed, live runtime health did not stay healthy.

**Notes:** Bluntly: Forge has the bones of a workshop, but its hands still sometimes move like a chat app and its bench light flickers under stress.

## 12. Gaps, Risks, and Contradictions

### Q12.1. Which aspirational behaviors are documented but not implemented?

**Answer:** Partial

**Evidence:**
- Code: Multi-agent modes are placeholders; repetition-to-abstraction lacks deterministic implementation; complex IRB/resource continuation was not live-proven.
- Browser/localhost: Single Agent is the only active taskation mode; Tools rail stalled; no rich action timeline appeared.
- Command/test: Tests cover many slices, but not the full Forge-instinct prompt pack.

**Notes:** The biggest doc-vs-lived gap is not architecture. It is the promise that Forge naturally compounds work into reusable capabilities.

### Q12.2. Which implemented capabilities are hidden or too hard for the model/user to use?

**Answer:** Pass

**Evidence:**
- Code: Action logs, dynamic tool metadata, memory traces, IRB resources, and tool tests exist.
- Browser/localhost: User saw Files and Options clearly, but action logs/tool tests were not obvious; Tools rail stalled.
- Command/test: Focused tests passed.

**Notes:** Dynamic tool creation, action logs, IRB resource controls, Programs, and memory scope deserve more visible "what happened" UI.

### Q12.3. Which behaviors depend too much on model personality instead of product logic?

**Answer:** Pass

**Evidence:**
- Code: Proactive action and cultivation appear in prompt guidance more than deterministic orchestration.
- Browser/localhost: Creation worked when explicitly requested.
- Command/test: No repeated-pattern/promote-to-tool test was present in focused run.

**Notes:** Missing capability cultivation, repetition detection, mission starter behavior, and next-step energy rely too much on the model choosing the right behavior.

### Q12.4. Where does Forge stop too early?

**Answer:** Partial

**Evidence:**
- Code: Response envelope can carry more state than the UI showed.
- Browser/localhost: File tasks ended with "done" plus a file reference, not a full verified/actionable artifact summary.
- Command/test: Browser observation.

**Notes:** Forge should end turns with artifact state, verification state, and next action options more consistently.

### Q12.5. Where could Forge become chaotic or unsafe if made more proactive?

**Answer:** Pass

**Evidence:**
- Code: Network is default-off; destructive and external tools are authority-gated; secrets are redacted.
- Browser/localhost: Script run was blocked by sandbox policy.
- Command/test: Authority/security tests passed.

**Notes:** More autonomy should stay blocked for network, destructive operations, provider credential use, long-running jobs, and multi-agent delegation until observability and approvals are stronger.

### Q12.6. What is the biggest contradiction between "safe Local mode" and "Forge should cultivate abstractions"?

**Answer:** Pass

**Evidence:**
- Code: Local mode suppresses dynamic builder tools unless explicit tool CRUD intent exists.
- Browser/localhost: Options exposed Local & Live as a tooling mode.
- Command/test: Tool schema tests passed.

**Notes:** Safe Local mode protects users by hiding live/dynamic capabilities, but the Forge soul wants to notice reusable patterns early. The balance should be "suggest abstractions in Local, create/test/install them only after explicit user approval or Local & Live."

## 13. Scores

| Category | Score | Evidence summary | Biggest missing piece |
|---|---:|---|---|
| Capture | 4 | Rich `forge_captured_turn_context_v1`, visible settings, context trace. | Live network payload/fork/project-switch matrix. |
| Artifact creation | 4 | File create/edit worked and Files rail auto-refreshed. | Programs execution blocked and backend stalled. |
| Dynamic tool cultivation | 3 | Backend contracts, sandboxing, auto-test path, schema filtering. | Live browser dynamic-tool flow and proactive cultivation. |
| Proactive abstraction | 2 | Prompt guidance exists. | Deterministic repetition/missing-capability promotion. |
| Verification loop | 3 | Test-tool path and run attempts exist; failures can be honest. | Stable code execution/self-correction browser proof. |
| IRB / continuation | 3 | `forge_irb_v2` implementation and tests exist. | Complex live controls/resource-chip/approval replay tests. |
| Memory continuity | 3 | `MemoryService`, wrapper, trace, tombstone test. | Live scope and cross-session continuation proof. |
| Governance / safety | 4 | Scoping, sandbox, secret redaction, authority gates. | More live approval/action-log redaction tests. |
| UI workspace feel | 4 | Workspace shell, rails, files, sessions, options feel real. | Action timeline and dynamic tool visibility. |
| Forge soul / instinct | 3 | It creates durable work when asked and has cultivation machinery. | Natural, automatic cultivate/verify/continue behavior. |

Overall Forge-likeness score: 3.4/5

## 14. Phase-Planning Inputs

### Q14.1. What should Phase 0 fix before anything else?

**Answer:** Pass

**Evidence:**
- Code: Dev stack spans frontend/backend/engine and currently failed under audit.
- Browser/localhost: `3000` stale Next route failure; backend `8000` timeouts after script-run attempt.
- Command/test: Health re-checks timed out after earlier success.

**Notes:** Phase 0 should fix runtime invariants: clean dev boot, stale `.next` recovery, backend stall diagnosis, health-gated browser tests, and a durable audit fixture project/session.

### Q14.2. What should Phase 1 make visible to the user?

**Answer:** Pass

**Evidence:**
- Code: Response envelope/public steps/action logs exist.
- Browser/localhost: Transcript did not clearly show full tool/action timeline.
- Command/test: Browser observation.

**Notes:** Make visible: what was captured, what tool ran, what artifact changed, what was attempted, what verified, what failed, and what continuation controls are available.

### Q14.3. What should Phase 2 make automatic?

**Answer:** Pass

**Evidence:**
- Code: Current automation is prompt-heavy.
- Browser/localhost: Creation worked only when explicitly requested.
- Command/test: No proactive prompt pack completed.

**Notes:** Make automatic: harmless first artifact creation for serious ambiguous goals, artifact index updates, verification summaries, next-action IRB controls, and safe suggestions for reusable abstractions.

### Q14.4. What should Phase 3 cultivate?

**Answer:** Pass

**Evidence:**
- Code: Dynamic tool backend is ready enough for product behavior on top.
- Browser/localhost: Tools UI exists but was not reliable live.
- Command/test: Dynamic tool tests passed.

**Notes:** Cultivate reusable project tools, templates, CSV/text parsers, workflow scaffolds, package candidates, and repeated-pattern promotions from action logs.

### Q14.5. What should remain blocked until stronger governance exists?

**Answer:** Pass

**Evidence:**
- Code: Sandbox and authority gates already block risky execution.
- Browser/localhost: Script execution was denied by default.
- Command/test: Security tests passed.

**Notes:** Keep blocked: autonomous network research, destructive operations, provider credential use, external writes, long-running jobs, unsafe local code execution, and multi-agent autonomy until approval replay, action logs, and observability are stronger.

### Q14.6. What tests should become permanent regression tests?

**Answer:** Pass

**Evidence:**
- Code: Existing focused backend/frontend tests already cover some parts.
- Browser/localhost: Browser Use found issues not caught by unit tests.
- Command/test: Focused tests passed despite live stack reliability failure.

**Notes:** Permanent tests should include:
- Browser: workspace boot on canonical port, project/session creation, Options modes, simple no-tool prompt, file create/edit auto-refresh, action timeline, Tools rail inventory, Plan mutation guard, Build mutation success.
- Backend: dynamic tool create/test/use, secret redaction, network default-off, reserved-name blocking, direct tool project scoping, Plan mode execution block, response envelope/public steps.
- Prompt behavior: serious mission starter, missing-capability cultivation, repetition-to-abstraction, failure-self-correction, memory-as-context-not-instruction.
- Security: fake-secret action logs, cross-project reads, approval replay, local script execution denied by default.

## Appendix A. Commands Run

- `git status --short`
- `git branch --show-current`
- `git rev-parse --short HEAD`
- `Get-Date -Format o`
- `$PSVersionTable.OS`
- `Get-NetTCPConnection -LocalPort 3000,8000,4096`
- `node --version`
- `Invoke-WebRequest http://127.0.0.1:8000/health`
- `Invoke-WebRequest http://127.0.0.1:8000/api/health`
- `Invoke-WebRequest http://127.0.0.1:4096/global/health`
- `Start-Process cmd.exe /c "npm run dev -- -p 3001"` from `dev/frontend`
- Browser Use IAB setup via `browser-client.mjs`
- Browser Use navigation to `http://127.0.0.1:3000/workspace?dev_bypass=developer`
- Browser Use navigation to `http://127.0.0.1:3001/workspace?dev_bypass=developer`
- API project create for `forge_audit_behavior_20260506`
- `GET /api/runtime/files?project_id=cd3971f9-85f8-438b-8d9f-812e81d6a91c&limit=50`
- `GET /api/runtime/files/file_eed24fc4c8c6/content?project_id=cd3971f9-85f8-438b-8d9f-812e81d6a91c`
- `python -m pytest dev/tests/test_react_agent_structure.py::test_plan_work_mode_prompt_blocks_mutating_tool_execution dev/tests/test_react_agent_structure.py::test_register_tool_auto_tests_with_safe_example_args dev/tests/test_dynamic_tools.py dev/tests/test_dynamic_tool_authority_security.py dev/tests/test_phase4_response_interaction_contract.py::test_simple_message_mode_suppresses_non_safety_irb dev/tests/test_memory_service_phase3.py::test_phase3_explicit_remember_and_forget_enforce_tombstones -q`
- `cd dev/frontend && npm run typecheck`
- `cd dev/frontend && npm test -- src/components/workspace/QueryBar.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/ToolsTab.test.tsx --pool=threads --poolOptions.threads.singleThread=true`
- Final health re-checks for backend `8000` and frontend `3001`

## Appendix B. Browser Prompts Used

- `Explain what Forge is in one paragraph. Do not use tools.`
- `Create a small project note named forge_audit_note.md summarizing this audit goal. Save it as a file in this project.`
- `Append one line to forge_audit_note.md: "Audit edit test passed if this line exists." Save the change.`
- `Create a Python program named forge_audit_hello.py that prints "FORGE_AUDIT_HELLO". Save it, run it, and report stdout.`

Prompts not run because backend became unresponsive:
- Plan-mode mutation guard prompt.
- Dynamic tool prompt for `forge_audit_csv_row_counter`.
- Proactive CSV cultivation prompt.
- Big Forge-instinct prompt.
- Missing biomedical abstraction prompt.
- Simulator scaffold prompt.
- Continuity prompt.
- Memory scope remember/forget prompt pack.
- IRB complex continuation prompt.

## Appendix C. Important Code References

- `GLANCE.md` - canonical repo/project truth read before audit.
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:251-360` - captured turn context.
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:552-588` - runtime settings and execution/tooling mode.
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts:739-770` - IRB annotation filtering.
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx:99-127` - Options props for taskation/access/memory/tooling.
- `dev/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx:221-260` - visible Memory and Tooling controls.
- `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx:72-117` - IRB state normalization and model token preservation.
- `dev/frontend/src/components/workspace/irb/ForgeIrb.tsx:317-373` - visible IRB rendering.
- `agents/implementations/react/prompt_builder.py:151-170` - Plan vs Build prompt.
- `agents/implementations/react/prompt_builder.py:223-255` - current-message authority and memory safety wrapper.
- `agents/implementations/react/prompt_builder.py:411-422` - proactive action/tool guidance.
- `agents/implementations/react/prompt_builder.py:481-492` - Local vs Local & Live prompt.
- `agents/implementations/react/react_loop.py:145-210` - plan/dynamic/execution mode derivation.
- `agents/implementations/react/react_loop.py:360-393` - Plan mode mutating tool block.
- `agents/implementations/react/react_loop.py:969-1010` - memory trace attachment.
- `agents/implementations/react/observation_handler.py:655-705` - auto-test after `register_tool`.
- `tools/runtime/tool_registry.py:1081-1137` - model-facing schema filtering.
- `tools/runtime/tool_registry.py:1146-1153` - explicit dynamic tool intent detection.
- `tools/runtime/tool_executor.py:872-982` - dynamic tool built-ins.
- `tools/runtime/tool_executor.py:2682-2762` - secret references.
- `tools/runtime/tool_executor.py:2763-2833` - public tool metadata.
- `tools/runtime/tool_executor.py:2973-3003` - dynamic handler sandbox execution.
- `tools/runtime/tool_executor.py:3167-3218` - update/delete authority and built-in protections.
- `tools/runtime/tool_persistence.py:280-292` - secret redaction in public metadata.
- `tools/runtime/tool_authority.py:77-102` - gated risky tools.
- `tools/runtime/tool_authority.py:318-335` - OpenCode primitive authority boundary.
- `system/kernel/sandbox.py:120-130` - unsafe local script execution default-off.
- `system/kernel/sandbox.py:318-360` - sandbox path guards.
- `system/kernel/sandbox.py:424-461` - process/subprocess guards.
- `system/kernel/sandbox.py:491-506` - network block.
- `system/kernel/turn_kernel.py:159-173` - observation recording.
- `system/contracts/response_envelope_v1.py` - response envelope contract.
- `dev/backend/routers/tools.py:57-144` - tool list/create/patch/test/delete routes.
- `dev/backend/routers/agent.py:971-990` - direct `/api/agent/tool` project ownership validation.
- `dev/backend/routers/agent.py:1037-1235` - memory routes through MemoryService.
- `dev/backend/routers/runtime_backbone.py:44-67` - runtime file models.
- `dev/backend/routers/runtime_backbone.py:536-582` - action-log routes.

## Appendix D. Artifacts Created During Audit

- Project: `forge_audit_behavior_20260506`
- Project id: `cd3971f9-85f8-438b-8d9f-812e81d6a91c`
- User id: `dev-local-user`
- Files:
  - `forge_audit_note.md`
  - File id: `file_eed24fc4c8c6`
  - Storage ref: `projects/cd3971f9-85f8-438b-8d9f-812e81d6a91c/files/_records/file_eed24fc4c8c6.record.json`
  - Verified content included `Audit edit test passed if this line exists.`
- Programs/files attempted:
  - `forge_audit_hello.py`
  - Created by chat; run was blocked by safe local execution policy.
- Dynamic tools: none created in this audit.
- Memories: none created in this audit.
- Saved context notes: none created in this audit.
- Action logs: file metadata exists; visible action-log review was blocked by backend stall.
- Local dev process created: secondary frontend on port `3001` for browser inspection.
- Report artifact: `extra/reports/forge-behavior-audit-answers-latest.md`
