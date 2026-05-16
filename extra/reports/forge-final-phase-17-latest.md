# Forge Final Dev Build - Phase 17 Report

Status: Pass
Date: 2026-05-12
Plan: `extra/docs/theplan.md`
Guide: `extra/docs/codeguideforplan.md`
Depends on: Phase 16 Nonstop backend/runtime implementation

## Phase Objective

Make Single Agent + Nonstop usable and inspectable from `/workspace` using the Phase 16 `/api/nonstop/runs` lifecycle APIs, while preserving model inheritance, capability selection, project/session/user scope, memory/access scope, response-control governance, and the later-phase boundary for Multi Agent and Super Multi Agent topology.

## Files Changed

- `dev/frontend/src/lib/api.ts`
- `dev/frontend/src/components/workspace/chat/NonstopRunPanel.tsx`
- `dev/frontend/src/components/workspace/chat/useAgentChatController.ts`
- `dev/frontend/src/components/workspace/AgentChatPanel.tsx`
- `dev/frontend/src/components/workspace/queryBar/queryBarTypes.ts`
- `dev/frontend/src/components/workspace/queryBar/AttachmentManager.tsx`
- `dev/frontend/src/components/workspace/queryBar/useQueryBarController.ts`
- `dev/frontend/src/app/globals.css`
- `dev/frontend/src/components/workspace/AgentChatPanel.test.tsx`
- `extra/docs/theplan.md`
- `GLANCE.md`
- `extra/reports/forge-final-phase-17-latest.md`

## Implementation Summary

- Added typed frontend Nonstop API helpers for list/get/start/iteration/pause/resume/stop/retry/recover on `/api/nonstop/runs`.
- Added `NonstopRunPanel` for the workspace center pane, including armed state, current status, iteration/checkpoint display, stop/failure state, last action-truth summary/details, linked resource count, Files/Programs/Tools/Options buttons, and backend-driven lifecycle controls.
- Routed `Run Policy: Nonstop` submits through `startNonstopRun` instead of the normal chat send path, preserving selected model token, taskation, capability selection, control policy, memory scope, access scope, selected project/session, selected files/tools/programs, recent context, and captured turn context.
- Ingested the first Nonstop iteration envelope/text into the transcript so a started run leaves visible user-facing output instead of only background state.
- Added run refresh and lifecycle-control handlers for Pause, Resume, Stop, Retry, and Recover, with resource buttons dispatching into the existing Files/Programs/Tools/Options workspace surfaces.
- Changed the composer submit label to `Start Nonstop` when the `nonstop` run policy is selected.
- Fixed the initial frontend render-loop regression by keeping the mutable Julia agent reference stable across Nonstop refresh callbacks.
- Kept the phase bounded to Single Agent + Nonstop. No Multi Agent, Super Multi Agent, background scheduler, or agent-topology implementation was added.

## Verification

- `npm test -- src/components/workspace/AgentChatPanel.test.tsx --pool=threads --poolOptions.threads.singleThread=true`
  - Result: `57 passed`.
- `npm test -- src/lib/api.test.ts --pool=threads --poolOptions.threads.singleThread=true`
  - Result: `9 passed`.
- `npm run typecheck`
  - Result: passed.
- Live stack checks:
  - Frontend `http://127.0.0.1:3000/workspace` returned `200`.
  - Backend `http://127.0.0.1:8000/health` returned OK.
  - Frontend/backend/engine ports were listening on `3000`, `8000`, and `4096`.
- Browser plugin proof:
  - Loaded `http://127.0.0.1:3000/workspace` with title `Workspace | Forge`.
  - Opened Options, selected `Run Policy: Nonstop`, and verified the Nonstop panel appeared with resource links and `Start Nonstop`.
  - After the render-loop fix, fresh browser logs for the verified flow stayed at `0` warnings/errors.
  - Filled a prompt and verified the `Start Nonstop` control became enabled without sending a live model-costing run.
- Screenshot proof:
  - Browser plugin screenshot capture timed out on CDP `Page.captureScreenshot`.
  - Fallback Playwright screenshot succeeded: `C:\tmp\forge-phase17-nonstop-ui.png`.
- `git diff --check -- dev/frontend/src/lib/api.ts dev/frontend/src/components/workspace/chat/useAgentChatController.ts dev/frontend/src/components/workspace/AgentChatPanel.tsx dev/frontend/src/components/workspace/queryBar/queryBarTypes.ts dev/frontend/src/app/globals.css dev/frontend/src/components/workspace/AgentChatPanel.test.tsx GLANCE.md`
  - Result: passed; Git printed existing LF-to-CRLF working-copy warnings on this Windows checkout.
- `rg -n "[ \t]+$" extra/reports/forge-final-phase-17-latest.md`
  - Result: no matches.

## Notes

- The browser proof intentionally stopped before submitting a real Nonstop run through the live model provider to avoid unintended model spend and state mutation; the unit test verifies the exact start payload and control dispatch against mocked Phase 16 APIs.
- The Playwright screenshot was taken from a separate browser profile, so provider state in that image is not a provider-connectivity assertion. It is visual proof of the Nonstop workspace panel and controls.
- Supabase deployments still need the Phase 16 `nonstop_runs` table before relying on database-backed durable Nonstop state.

## Next Phase

Phase 18 - Single Agent final gate.
