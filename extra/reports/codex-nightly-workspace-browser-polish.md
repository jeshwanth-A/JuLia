# codex/nightly-workspace-browser-polish

Run time: 2026-05-05 04:29 Asia/Calcutta

## Browser Method

- Requested Browser plugin: attempted.
- Result: Browser Use IAB was unavailable with `No Codex IAB backends were discovered`.
- Fallback used: Playwright CLI.
- Final Playwright artifacts were written from the repo root so Next did not watch browser-log files under `dev/frontend`.

## Services And URLs

- API: `python -m uvicorn dev.backend.main:app --host 0.0.0.0 --port 8010`
- Web: `npm run dev -- --hostname 0.0.0.0 --port 3030`
- Tested:
  - `http://localhost:3030/workspace`
  - `http://127.0.0.1:3030/workspace`
  - Earlier fallback checks also used `http://127.0.0.1:3010/workspace` and `http://127.0.0.1:3030/workspace` under Turbopack while isolating cache trouble.

## Console And Network Findings

- Final `localhost:3030` and `127.0.0.1:3030` workspace boots rendered sidebar, composer, and right rail.
- Final console logs were limited to React DevTools / Fast Refresh informational entries.
- Final dev-server access showed `GET /workspace 200` and `GET /favicon.ico 200`.
- Found and cleared a generated-cache failure: stale/mixed `.next` artifacts caused 500s such as missing `webpack-runtime.js`, missing Turbopack runtime, and missing app manifests.
- Found a local-loopback workflow trap: running Playwright from `dev/frontend` created `dev/frontend/.playwright-cli`, which Next watched and repeatedly rebuilt against. The generated folder was removed and Playwright was rerun from the repo root.
- Remaining signal: when both `localhost` and `127.0.0.1` hit one Next dev server, Next warns that future versions may require `allowedDevOrigins` for mixed `_next` resource origins.

## UI Flows Tested

- Cold boot: workspace shell, left Projects sidebar, center composer, right rail, and no Runtime Offline banner on healthy services.
- Sidebar: Projects list renders, current project is marked, Sessions tab is present.
- Slash/overlays: `/sessions` opened the centered Sessions overview; `/memory` opened Memory Manager.
- Composer/options: Build/Plan mode controls rendered; Tab and Shift+Tab switched modes; Options opened and outside-click closed; visible tabs were `Toggles`, `Personalisation`, `Appearance`, and `Keyboard Shortcuts`.
- Models rail: Provider & Model Runtime rendered, Runtime Online state rendered, OpenAI selected for the active chat model, browser-auth API-key field stayed disabled.
- Files rail: `All Projects | beta | test 3` scopes rendered; file click opened the centered File overview with title/save/content and without removed path/transfer controls.
- Programs rail: scoped runnable files rendered as files, not tools; HTML rows were labeled `Preview`; JavaScript rows remained `Run`; final browser check clicked `Programs -> Preview`.
- Tools rail: project scope showed scoped additions only; Forge scope showed Forge-owned built-ins and counts.
- E2E mock coverage passed workspace boot, project switching, Files/Programs resources, and the IRB toggle.
- Mutating local user-data flows such as upload/delete/favorite were visually inspected but not executed against the live local records.

## Fixes Made

- `dev/frontend/src/components/workspace/ProgramsPanel.tsx`
  - HTML/HTM runnable files now use the `Preview` label and a `Sandboxed preview` detail chip.
  - After the governed runnable-file run completes, the panel fetches file content and renders a sandboxed inline `HTML preview` iframe.
  - The preview strips `<script>` elements and inline event-handler attributes before rendering.
  - `Open source` remains a separate action into Files.
- `dev/frontend/src/app/globals.css`
  - Added styling for the inline HTML preview container, iframe, status text, and failure state.
- `dev/frontend/src/components/workspace/ProgramsPanel.test.tsx`
  - Added regression coverage that HTML preview loads file content, strips script tags, and does not switch to the Files source editor.
- `GLANCE.md`
  - Updated current Programs rail truth, verification status, and `ProgramsPanel.tsx` size.
- Generated local cleanup:
  - Removed stale `dev/frontend/.next`.
  - Removed misplaced generated `dev/frontend/.playwright-cli`.

## Verification

- `npm run typecheck` — passed.
- `npm test -- src/components/workspace/QueryBar.test.tsx src/components/workspace/AgentChatPanel.test.tsx src/components/workspace/WorkspaceShell.test.tsx --pool=threads --poolOptions.threads.singleThread=true` — passed, 96 tests.
- `npm test -- src/components/workspace/ProgramsPanel.test.tsx --pool=threads --poolOptions.threads.singleThread=true` — passed, 3 tests.
- `npm run e2e -- e2e/workspace.spec.ts` — passed, 3 tests.
- Final Playwright browser check on `http://localhost:3030/workspace` confirmed `Programs -> Preview -> HTML preview` with the `Contact Form` iframe.
- Final Playwright browser check on `http://127.0.0.1:3030/workspace` confirmed workspace boot.

## Evidence

- Screenshot: `C:\Users\jeshw\Downloads\dev\JuLia\.playwright-cli\page-2026-05-04T22-58-32-832Z.png`
- DOM evidence from final browser snapshot:
  - `Programs are runnable files, not Forge tools.`
  - `index.html simple-form · html · Preview`
  - `Sandboxed preview`
  - `HTML preview`
  - iframe content heading: `Contact Form`
- Console evidence:
  - `C:\Users\jeshw\Downloads\dev\JuLia\.playwright-cli\console-2026-05-04T22-55-59-754Z.log`
  - `C:\Users\jeshw\Downloads\dev\JuLia\.playwright-cli\console-2026-05-04T22-56-15-089Z.log`

## Remaining UI Issues

- Browser Use IAB was unavailable in this Codex session, so the browser audit used Playwright CLI fallback.
- Next dev emits a future-facing mixed-origin warning when both `localhost` and `127.0.0.1` hit the same dev server.
- Live destructive/mutating file flows were not executed against local records; they should be covered next with a disposable test project or the mock e2e server.

## DONE

- HTML Programs preview behavior is implemented and browser-verified.
- Local generated cache/watch artifacts were cleaned so both loopback hostnames render again.
- Report and `GLANCE.md` were updated.

## VERIFIED

- Typecheck, focused workspace Vitest, ProgramsPanel regression, workspace e2e, and final Playwright browser checks all passed.

## REMAINING

- Decide whether to add explicit Next `allowedDevOrigins` for the local `localhost` / `127.0.0.1` dev loop.
- Add mock-backed create/upload/edit/delete/favorite browser coverage for Files if this should be fully automated.

## RECOMMENDED NEXT TASK

- Add a mock e2e spec that exercises Files create/edit/favorite/delete and Programs add-template flows without touching real local records.
