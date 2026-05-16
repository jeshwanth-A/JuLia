# codex/nightly-memory-irb-session-continuity

Run date: 2026-05-05
Automation ID: 4
Repository: C:\Users\jeshw\Downloads\dev\JuLia

## Summary

This pass hardened Forge's continuity loop around memory authority, attachment context, Plan/Build safety, IRB approval replay, and session-adjacent regressions.

The repo was already heavily dirty before this automation. This report only claims the files listed in "Exact files changed by this pass".

## Regression Matrix Results

| Area | Case | Result | Evidence |
| --- | --- | --- | --- |
| Memory authority | "My name is X" identity memory persists across sessions | Pass by existing gate | Full memory pack and memory gate stayed green. |
| Memory authority | Project-scoped notes stay project-scoped | Pass by existing gate | `test_memory_context_builder_phase2.py` and memory gate. |
| Memory authority | All-project identity memory resolves in a new project session | Pass by existing gate | Memory phase pack plus prior context-authority coverage. |
| Memory authority | Forget/delete tombstones block resurrection | Pass | Memory phase pack `29 passed`. |
| Memory authority | Failed memory resolve produces warning annotation, not fake success | Strengthened | Added regression that failed resolve sets `memory_context_error` without legacy fallback. |
| Memory authority | Final user request wins over older memories | Strengthened | Added ReAct prompt regression that the current user message remains final when memory contains old request text. |
| Session continuity | First send materializes a project-owned conversation | Pass | Existing runtime-session materialization regression stayed green after API strictness fix. |
| Session continuity | `/new` creates and switches without aborting old work | Covered by existing frontend/backend contract | No new implementation change in this pass. |
| Session continuity | Transcript arrow forks from correct boundary | Covered by existing frontend tests | No backend change needed. |
| Session continuity | Stale old-session messages cannot repaint new sessions | Covered by existing workspace/session tests in memory gate | No new implementation change in this pass. |
| IRB behavior | `forge_irb_v2` is canonical | Pass | `test_phase4_response_interaction_contract.py` stayed green after expectations were updated for current Build/Plan continuity. |
| IRB behavior | Optional IRB hides when IRB toggle is off | Pass by existing coverage | Existing IRB/Settings tests in memory gate. |
| IRB behavior | Blocked safety approval cards still render | Pass by existing coverage | Existing approval-card coverage plus response-bar simplification contract. |
| IRB behavior | Approve and continue resumes once without repeated approval | Strengthened | Added scoped permission override regression for selected tool only. |
| IRB behavior | Selected project/session/model/resource continuity is preserved | Pass | Phase 4 IRB contract tests passed. |
| Plan/Build mode | Plan mode routes to planning/chat path | Pass | Turn orchestrator pack passed. |
| Plan/Build mode | Plan mode blocks mutating calls | Strengthened | Parametrized regression now covers file writes/deletes, script execution, and dynamic-tool mutation APIs. |
| Plan/Build mode | Build mode remains unchanged | Pass | React structure and response interaction packs passed. |
| Attachments/context | `@` file refs resolve into prompt-safe parts | Pass | Query attachment service tests passed. |
| Attachments/context | Draw-dispatched images submit as real file parts | Pass by existing frontend gate | Memory gate frontend pack covered QueryBar/AgentChatPanel path. |
| Attachments/context | Attachment paths respect project scope | Strengthened | Added missing/out-of-scope path traversal annotation regression. |
| Attachments/context | Missing/unsupported/binary attachments fail safely | Strengthened | Added annotations and ReAct prompt warning block. |

## Fixes Made

- Added `attachment_annotations` to attachment enrichment so missing, out-of-scope, invalid data URL, unsupported, or binary context is carried forward instead of silently disappearing.
- Added `attachment_annotations` to `AgentContext` and prompt assembly, including an `ATTACHMENT_CONTEXT_WARNINGS` block and `attachment_context_warnings` runtime-state count.
- Kept `/api/memory/saved-context-notes` strict: API creates now require an existing session, while direct runtime memory resolution can still materialize first-send WebSocket sessions.
- Tightened ordinary `forge_choose` behavior so plain informational turns do not emit optional IRB payloads unless there is real continuation/resource/approval context.
- Removed duplicate `work_mode` / `agent_mode` entries from IRB continuation overrides after scoped ruff found them.
- Updated Phase 4 response-interaction expectations to include the current Build/Plan continuity state.

## Tests Added Or Changed

- `dev/tests/test_query_attachment_service.py`
  - Added missing runtime-file annotation coverage.
  - Added unsupported/binary runtime-file annotation coverage.
  - Added path traversal/out-of-scope annotation coverage.
- `dev/tests/test_react_agent_structure.py`
  - Expanded Plan-mode mutation guard into a parametrized destructive-tool matrix.
  - Added scoped IRB permission override regression.
  - Added attachment warning prompt regression.
  - Added final-user-message authority regression when old memory contains request-like text.
- `dev/tests/test_memory_context_builder_phase2.py`
  - Added fail-closed memory resolve regression with no legacy fallback.
- `dev/tests/test_phase4_response_interaction_contract.py`
  - Updated expected continuity payloads for `work_mode` / `agent_mode`.

## Browser Verification Details

- Backend dev server started on `http://127.0.0.1:8000` with mock auth and memory/file-backed local state for the run.
- Frontend dev server started on `http://127.0.0.1:3000`.
- Browser Use was requested, but the in-app backend was unavailable: no Codex IAB browser backends were discovered.
- Playwright CLI fallback opened `http://127.0.0.1:3000/workspace` successfully and observed title `Workspace | Forge`.
- The workspace redirected to `http://127.0.0.1:3000/forge/setup?next=%2Fworkspace` and showed the "Claim your Forge name" setup screen.
- I did not click the permanent Forge-name setup action. Because of that, live browser mutation checks for identity memory, `/new`, `/sessions`, IRB toggle, Plan mutation behavior, and `@` payload inspection were not executed in the browser. Backend/unit/Vitest gates cover those paths for this pass.

## Commands And Results

| Command | Result |
| --- | --- |
| `python -m pytest dev/tests/test_query_attachment_service.py -q` | Passed: `7 passed, 1 warning`. |
| Focused new React regressions in `dev/tests/test_react_agent_structure.py` | Passed: `11 passed, 1 warning`. |
| `python -m pytest dev/tests/test_memory_context_builder_phase2.py::test_phase2_agent_manager_marks_memory_resolve_failure_without_legacy_fallback -q` | Passed: `1 passed, 1 warning`. |
| Focused memory API ownership/runtime materialization check | Passed: `2 passed, 5 warnings`. |
| `python -m pytest dev/tests/test_memory_service_phase1.py dev/tests/test_memory_context_builder_phase2.py dev/tests/test_memory_service_phase3.py dev/tests/test_memory_compaction_phase5.py dev/tests/test_memory_extraction_phase6.py dev/tests/test_memory_phase10_gate.py -q` | Passed: `29 passed, 5 warnings`. |
| `python -m pytest dev/tests/test_react_agent_structure.py -q` | Passed: `61 passed, 1 warning`. |
| `python -m pytest dev/tests/test_phase2_turn_orchestrator.py -q` | Passed after IRB optional-payload fix: `10 passed, 1 warning`. |
| `python -m pytest dev/tests/test_phase4_response_interaction_contract.py -q` | Passed after expectation sync: `7 passed, 5 warnings`. |
| Scoped `python -m py_compile` over changed Python files | Passed. |
| Scoped `python -m ruff check` over changed Python files | Passed after duplicate-key cleanup. |
| `python dev/scripts/verify.py --only-forge-memory-gate` | Passed. The gate also ran the focused frontend memory pack and frontend typecheck. |
| Browser Use in-app backend discovery | Blocked: no IAB backend discovered. |
| Playwright CLI open/snapshot of `/workspace` | Partial pass: page loaded and redirected to Forge setup gate. |

## Remaining Risks

- Browser-level mutation coverage remains incomplete because the local workspace was gated behind Forge-name setup and the in-app Browser Use backend was unavailable.
- The repo remains broadly dirty from prior WIP. This pass did not normalize unrelated files.
- Session continuity items that live mostly in frontend state (`/new`, `/sessions`, transcript fork repaint safety) were validated through existing gate coverage, not new live mutation flows.
- Memory search/vector production work remains future scope; this pass only hardened current local behavior.

## Exact Files Changed By This Pass

- `GLANCE.md`
- `agents/implementations/react/types.py`
- `agents/implementations/react/prompt_builder.py`
- `dev/backend/services/query_attachment_service.py`
- `dev/backend/services/agent_service.py`
- `dev/backend/routers/memory.py`
- `dev/tests/test_query_attachment_service.py`
- `dev/tests/test_react_agent_structure.py`
- `dev/tests/test_memory_context_builder_phase2.py`
- `dev/tests/test_phase4_response_interaction_contract.py`
- `extra/reports/codex-nightly-memory-irb-session-continuity.md`

## DONE

- Continuity hardening patches are in place.
- The required report has been written.
- The transient mock backend state under `.codex/nightly-memory-browser` was removed.

## VERIFIED

- Required backend memory, ReAct, orchestrator, and response-interaction packs passed.
- Scoped `py_compile` and `ruff` passed.
- Forge memory gate passed, including focused frontend memory tests and frontend typecheck.

## REMAINING

- Live browser mutation verification should be repeated after the local Forge-name setup gate is already satisfied or a disposable profile is approved.

## RECOMMENDED NEXT TASK

Run a browser-only continuity probe with a disposable Forge profile: create identity memory, switch sessions with `/new`, open `/sessions`, inspect IRB toggle behavior, and confirm `@` file context in the submitted payload.
