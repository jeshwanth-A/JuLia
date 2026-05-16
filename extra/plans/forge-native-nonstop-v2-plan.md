# Forge / JuLia Continuum Plan Through V2

## Purpose

Implement JuLia/Forge Nonstop through V2 correctly.

Unlike `opfocus`, JuLia does not yet have the local V1 `.opencode` Continuum harness. Therefore this plan first installs and tests a JuLia-local V1, then proceeds to Forge-native V2.

## Runtime Model Rule

Nonstop runtime cycles must use whatever model the user selected when starting Nonstop. Do not hardcode `gpt-5.3-codex-spark`, `gpt-5.5`, or any other model in the product path. If the user starts Nonstop while a given model is selected in the composer/session, Nonstop continues with that model until normal model controls change it.

## Implementation Model Rule

The `Model:` field in each phase is for the Codex/planning agent executing that phase. It is not the runtime model used by Forge Nonstop.

## Source References

- V1 architecture prompt: `extra/docs/nonstop-autonomy-gpt55-prompt.md`
- V1 GPT-5.5 recommendation: `extra/docs/nonstop-autonomy-gpt55-response.md`
- Forge source of truth: `GLANCE.md`
- Agent operating contract: `AGENTS.md`
- Phase planning rules: `extra/instructions/plany.md`

## Product Boundary

Forge V2 is not an uncontrolled agent sandbox. Forge remains the authority for project scope, memory, tools, confirmation policy, IRB approvals, persistence, action logs, and budget controls.

The loop should feel autonomous, but every workspace effect must still flow through existing Forge-governed systems.

## Phase 0

Goal: Install the JuLia-local V1 Continuum harness.

Includes:

- Read `AGENTS.md` and `GLANCE.md` first.
- Create `.opencode/agent/continuum.md` for a primary `continuum` agent.
- Create `.opencode/command/nonstop.md` for `/nonstop`.
- Create `.opencode/continuum/memory.md`, `journal.md`, `current.md`, `next_prompt.md`, `runner.ts`, and a short `README.md`.
- Adapt the V1 prompt to JuLia/Forge rules: read `GLANCE.md`, preserve Forge governance, avoid destructive actions, and update `GLANCE.md` when project truth changes.
- Ensure no `PAUSE` or `PAUSE.md` exists initially.
- Keep V1 project-local under `.opencode/`; do not edit Forge runtime code in this phase.

Excludes:

- No Forge backend code.
- No frontend code.
- No native V2 continuation.
- No commit.

Depends on: Archived V1 design docs and current JuLia repo instructions.

Produces:

- JuLia-local V1 Continuum harness under `.opencode/`.
- Initial durable Continuum state tailored to Forge.

Done when:

- The JuLia repo has the same V1 file shape that opfocus proved.
- The agent prompt explicitly respects Forge's `AGENTS.md` and `GLANCE.md` requirements.
- `runner.ts` builds or syntax-checks without launching an unintended loop.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 1

Goal: Prove JuLia V1 before native Forge work begins.

Includes:

- Verify the selected runtime model inheritance through the normal OpenCode model selection or CLI model path.
- Run `/nonstop` once and confirm it routes to `continuum`.
- Confirm the cycle reads or creates memory and updates `memory.md`, `journal.md`, `current.md`, and `next_prompt.md`.
- Test pause behavior by creating `.opencode/continuum/PAUSE.md`, invoking `/nonstop`, confirming no new work starts, and removing the pause file.
- Run a bounded external runner test, preferably `CONTINUUM_MAX_CYCLES=3`, with the tester-selected model.
- Record failures and fixes in `.opencode/continuum/memory.md` and `journal.md`.

Excludes:

- No backend Forge code changes.
- No frontend code changes.
- No native scheduler.
- No broad release gate.

Depends on: Phase 0.

Produces:

- V1 acceptance evidence inside `.opencode/continuum/`.
- A clear decision that JuLia is ready for native V2.

Done when:

- `/nonstop` works in JuLia.
- Pause works.
- Bounded runner cycles work or any blocker is documented with a fix.
- Required durable files update every normal cycle.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 2

Goal: Freeze the Forge-native V2 architecture boundary.

Includes:

- Inspect Build/Plan mode capture, slash command handling, `AgentService`, `TurnOrchestrator`, ReAct loop, memory assembly, work-item persistence, task graph service, IRB actions, tool confirmation, and action logs.
- Identify where a completed Forge turn can safely trigger another Forge turn.
- Identify how project/session scope is preserved during first sends, session switches, and background sessions.
- Decide whether the scheduler lives in backend service code, turn kernel/orchestrator code, or a new small service that calls existing agent APIs.
- Confirm what `GLANCE.md` sections must be updated after implementation.

Excludes:

- No implementation.
- No frontend design.
- No new API yet.

Depends on: Phase 1.

Produces:

- A stable module map for Forge-native Nonstop V2.
- A scheduler ownership decision.

Done when:

- The implementer knows exact backend and frontend files to touch.
- The implementer knows which records represent autonomous session status.
- The implementer knows required tests.

Execution: Serial.

Model: Opus 4.6.

## Phase 3

Goal: Define the Forge Nonstop V2 contract and API shape.

Includes:

- Define the persisted autonomous work session record with objective, project id, session id, selected model, status, cycle count, budget or max-cycle limit, pause state, last action, last verification, blocker, next prompt, and timestamps.
- Define statuses: `idle`, `running`, `paused`, `blocked`, `failed`, and `stopped`.
- Define stop reasons: pause requested, user stop, IRB approval required, confirmation required, budget or cycle limit, repeated failure, no durable update, model/provider unavailable, project/session unavailable.
- Define API endpoints or service methods for start, pause, resume, stop, status, and cycle events.
- Define `/nonstop` and Shift+Tab `Nonstop` as the same mode/control path.
- Define selected-model inheritance from the composer/session.

Excludes:

- No implementation beyond contracts/types if the repo requires them to freeze the contract.
- No UI design.
- No multi-agent scheduling.

Depends on: Phase 2.

Produces:

- Stable backend and frontend contract for Forge Nonstop.
- Stable governance boundary.

Done when:

- Backend and frontend agents can implement without guessing data shape.
- Pause/resume/status behavior is specified.
- Approval-required behavior is specified.

Execution: Serial.

Model: Opus 4.6.

## Phase 4

Goal: Implement backend Nonstop session records and control APIs.

Includes:

- Add persistence/store support for autonomous session state using Forge-owned storage patterns.
- Add backend routes or service methods for start, pause, resume, stop, and status.
- Bind all records to current user and project scope.
- Record action-log or equivalent audit events for lifecycle transitions.
- Add focused tests for ownership, pause/resume/status, and invalid project/session access.

Excludes:

- No automatic loop execution yet.
- No frontend UI.
- No ReAct prompt changes except what tests require.

Depends on: Phase 3.

Produces:

- A working Forge Nonstop control plane.
- Backend tests proving scope and lifecycle transitions.

Done when:

- A user can create, pause, resume, stop, and inspect a Nonstop session through backend calls.
- Wrong-user or wrong-project access is rejected.
- Lifecycle changes are auditable.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 5

Goal: Implement the backend native continuation loop through existing Forge turn execution.

Includes:

- Add a small scheduler/continuation service that starts the next Forge turn only after the previous turn reaches a safe terminal state.
- Reuse `AgentService`, `TurnOrchestrator`, ReAct provider/tool execution, memory assembly, work-item continuity, and tool confirmation policy.
- Ensure every cycle records one durable improvement or durable learning: file/tool result, work-item update, action-log entry, memory update, verification result, or blocker.
- Pause on IRB approval, confirmation-required tool calls, repeated failure, no durable update, budget/cycle limit, provider failure, user pause, or missing project/session scope.
- Add max-cycle and test-mode controls so local verification cannot run forever.
- Never bypass ToolManager, confirmation policy, runtime scope, memory authority, or action logs.

Excludes:

- No frontend UI.
- No multi-agent fanout.
- No auto-commit.
- No destructive action auto-approval.

Depends on: Phase 4.

Produces:

- Native backend loop capable of bounded cycles.
- Tests proving safe stop conditions and no governance bypass.

Done when:

- Backend can run at least three bounded Nonstop cycles in test mode.
- Each cycle remains scoped to the same user/project/session unless explicitly changed through allowed behavior.
- Approval-required work pauses instead of spinning.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 6

Goal: Integrate Nonstop with Forge prompts, memory, work items, and task graph behavior.

Includes:

- Add minimal Nonstop prompt guidance: remember objective, inspect state, decide next useful work, use tools, verify, persist, continue.
- Add memory/status summaries so Nonstop does not rely on chat-only context.
- Create or update a work item for long-running autonomous work.
- Use task graph only when it helps coordinate multi-step work; do not force a rigid planner.
- Preserve Plan mode as non-mutating and Build as ordinary execute-and-verify.
- Ensure Nonstop records cycle status and stop reasons.

Excludes:

- No UI controls.
- No V3 metrics/frontier selection.
- No self-modifying core prompts without durable rationale.

Depends on: Phase 5.

Produces:

- Prompt/memory/work-item behavior that supports many cycles.
- Tests around prompt context, memory assembly, and durable state.

Done when:

- A Nonstop cycle can recover context from durable Forge state after a fresh backend process start.
- Work item/action-log/memory state shows what the loop is doing.
- Repeated cycles do not depend on ephemeral chat-only memory.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 7

Goal: Design the minimal frontend interaction for Nonstop mode.

Includes:

- Define exact Mode behavior for Build, Plan, and Nonstop.
- Define Shift+Tab cycling order and copy.
- Define `/nonstop` slash command behavior.
- Define pause/resume/stop/status controls in the smallest existing UI surface.
- Define running, paused, blocked, failed, and stopped status presentation.
- Preserve the current Forge visual language and avoid a large dashboard.

Excludes:

- No frontend implementation.
- No backend contract changes.
- No new large navigation surface.

Depends on: Phase 6.

Produces:

- Frontend behavior spec for Nonstop.

Done when:

- The UI spec makes Shift+Tab Nonstop and `/nonstop` visibly equivalent.
- The user can see whether Nonstop is running, paused, blocked, failed, or stopped.
- The user can pause, resume, and stop without hunting through settings.

Execution: Serial.

Model: Gemini 3.1 Pro.

## Phase 8

Goal: Implement frontend Mode, slash command, and controls.

Includes:

- Add Nonstop to the composer Mode cycle.
- Ensure Shift+Tab cycles Build, Plan, Nonstop in the agreed order.
- Add `/nonstop` to the slash-command flow and route it to the same captured mode/control path.
- Add minimal status, pause, resume, and stop controls using Phase 7 design.
- Wire frontend API helpers/types for Phase 4 control APIs.
- Add focused Vitest coverage for mode cycling, slash command, status rendering, and pause/resume/stop actions.

Excludes:

- No broad UI redesign.
- No new dashboard route unless Phase 7 explicitly requires it.
- No backend contract changes unless Phase 8 reveals a real Phase 3 bug.

Depends on: Phase 7.

Produces:

- User-facing Nonstop mode in the Forge workspace.
- Shift+Tab and `/nonstop` parity.
- Focused frontend tests.

Done when:

- User can start Nonstop from Shift+Tab.
- User can start Nonstop from `/nonstop`.
- User can pause, resume, stop, and see state.
- Build and Plan behavior are unchanged.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 9

Goal: Verify full Forge Nonstop V2 end to end and sync project truth.

Includes:

- Run focused backend tests for Nonstop lifecycle, loop, governance, tool confirmation, memory, and project/session scoping.
- Run focused frontend tests for QueryBar, AgentChatPanel, Mode controls, and slash command.
- Run frontend typecheck.
- Run scoped Python `py_compile` and `ruff check` for touched files.
- Run a bounded live local smoke with the currently selected model if provider credentials are available; otherwise record provider unavailability and use mocked/focused tests.
- Update `GLANCE.md` in the same pass with current implementation truth and verification results.

Excludes:

- No full beta release gate unless requested.
- No production deploy.
- No V3 features.

Depends on: Phase 8.

Produces:

- Verified Forge-native Nonstop V2.
- Updated `GLANCE.md` and any needed report under `extra/reports/`.

Done when:

- Bounded Nonstop cycles work through Forge-owned governance.
- Shift+Tab and `/nonstop` are equivalent user paths.
- Pause/resume/stop/status work.
- GLANCE accurately describes the new behavior and caveats.

Execution: Serial.

Model: gpt-5.4 xhigh.

## Phase 10

Goal: Freeze handoff and explicitly defer V3.

Includes:

- Record exact run commands and test commands.
- Record remaining risks and known provider/model constraints.
- Record V3 deferrals: multi-agent scheduling, worktrees, experiment branches, frontier metrics, overnight scheduler UI, optional auto-commit in disposable branches, and dashboard.
- Leave commit decision to the user.

Excludes:

- No implementation after verification unless fixing a failed acceptance criterion.
- No V3 scope.

Depends on: Phase 9.

Produces:

- Final handoff documentation for Forge Nonstop V2.

Done when:

- A future Codex agent can pick up from the handoff without guessing.
- V2/V3 boundary is explicit.

Execution: Serial.

Model: gpt-5.4 xhigh.

## How to execute it

Run phases strictly in order: Phase 0, Phase 1, Phase 2, Phase 3, Phase 4, Phase 5, Phase 6, Phase 7, Phase 8, Phase 9, Phase 10.

There are no parallel lanes. JuLia must complete V1 bootstrap and V1 acceptance before Forge-native V2 architecture begins.

Use gpt-5.4 xhigh for Phase 0 and Phase 1 because they are implementation and verification of the JuLia-local V1 harness.

Use Opus 4.6 for Phase 2 and Phase 3 because they define architecture, ownership, API shape, and dependency gates.

Use gpt-5.4 xhigh for Phase 4, Phase 5, Phase 6, Phase 8, Phase 9, and Phase 10 because they are implementation, verification, and implementation-tied documentation.

Use Gemini 3.1 Pro for Phase 7 because it defines UI behavior and visual interaction direction.

Runtime Nonstop cycles inherit the selected user/session model. The phase `Model:` assignments are only for the agent executing the plan.
