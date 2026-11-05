# Cloud sweep 2026-11-05

Branch `cloud-sweep-2026-11-05`, started from `fix-sweep-2026-11-04` (`0baa85c`). Run in a fresh cloud container; no live model calls; keys stay `{env:...}` refs.
Review: `git log --oneline origin/fix-sweep-2026-11-04..origin/cloud-sweep-2026-11-05`.

## Before / after

| Item | Before | After |
|---|---|---|
| Agent down while sending | Chat showed raw `agent letter failed: <urlopen error [Errno 111] …>` | Plain sentence ("The agent isn't reachable right now. Check that it's running and try again."); detail goes to the log; still HTTP 503. The chat's agent-down state (Retry) recognises the new sentence as well as the old text. Tests: `harness/fora/tests/test_post_letter_plain_errors.py` (3), one vitest case in `AgentChatPanel.test.tsx` |
| Double-click "accept candidate" | Two concurrent accepts created two memories | Check-create-mark runs under the store lock; exactly one memory. Test: `test_memory_accept_candidate_idempotent.py` (two-thread case failed before) |
| `run_script` output over 500 KB | Truncation could cut the `JULIA_RESULT:` line, result came back raw | `_BoundedPipe` (in `harness/fora/system/kernel/sandbox.py`, where the cap actually lives) keeps the last complete result line (< 1 MB) and appends it whole. Test: `test_sandbox_result_line_survives_truncation.py` (2 cases, both failed before) |
| Grok token | Read once at engine start (~6 h expiry) | `withGrokTokenRefresh` (in `engine/opencode/serve-secrets.ts`, wired in `src/provider/provider.ts`): a 401 on a Grok-token request re-reads `auth.json`, retries once with a new token, no loop; other providers untouched. 3 new tests in `serve-secrets.test.ts` (failed before) |
| Engine test load crash | `chat-route.test.ts`, `provider-audio.test.ts` crashed on load (`Global.Path` read before init in `src/global/index.ts` when `XDG_*` unset) | `xdgPath` uses `OPENCODE_TEST_HOME \|\| os.homedir()` directly; both files load and pass |
| Workspace UI (chat, sessions sidebar, query bar) | Mixed hard-coded colours and sizes | One `--fx-*` token set (colour, type scale, spacing 4–32 px, radius) with dark + light values in `src/styles/tokens.css`; `src/styles/polish/workspace.css` restyles the three surfaces from tokens only. No markup, test ids, labels or flows changed. Screenshots checked at 1440 / 800 / 420 px, dark and light, against the mock server |
| e2e specs (access-control, auth, workspace) | 12 of 17 Playwright tests failed (stale screens) | access-control (7) and auth (5) pass against current screens (seller/admin consoles are gone and now forward; login is "Continue with email OTP"; new OTP-login and signed-out-redirect tests); workspace boot, project switching and Run panel pass; Phase 26 / Phase 27 still fail (below) |

## Test counts

| Suite | Before (`fix-sweep-2026-11-04`) | After (this branch) |
|---|---|---|
| pytest (repo root, `-p no:cacheprovider`) | 1487 pass / 6 fail / 100 skip | 1496 pass / 4 fail / 100 skip |
| Frontend `tsc --noEmit` | 0 errors | 0 errors |
| Frontend `vitest run` | 551 pass / 0 fail | 552 pass / 0 fail |
| Frontend `playwright test` (mock server) | 5 pass / 12 fail | 20 pass / 2 fail |
| Engine `bun test serve-host.test.ts serve-secrets.test.ts src/server src/provider` | 24 pass / 2 fail / 1 error | 37 pass / 0 fail |

The "before" pytest run was in a worktree not named `JuLia`, which adds 2 location-only failures (`test_creator_home`, `test_project_workspace`); the other 4 below are the same before and after.

## Still broken / open

- pytest, failing before and after (not touched): `test_forge_phase1_topology_freeze.py::test_phase1_artifacts_exist`, `::test_final_dev_plan_marks_phase1_complete`, `test_phase7_integration_freeze.py::test_phase7_rollout_notes_name_required_sections` (they look for docs that are not in this repo checkout), `test_run_process_hardening.py::test_second_start_opens_existing_script_server`.
- e2e `workspace.spec.ts`: "Super Multi Agent phase 26 gate…" and "Phase 27 memory scope choices…" time out waiting for a `Super Multi Agent` option in the taskation-mode menu, which the current UI no longer offers. They failed before too; they need either the mode back or a rewrite against the current mode list (your call: feature removed or spec stale).
- Light theme: tokens exist and render, but `src/lib/themePreference.ts` still pins the app to dark, so users can't pick light yet.
- `tailwind.config.ts` is not loaded by the Tailwind v4 build; the tokens reach Tailwind through `tokens.css`. The config mirrors them only.
- Redesign flows checked by unit tests + screenshots (send, reply, model/thinking/options, voice, attach, session list); stop / rename / delete / right-click / Retry were not clicked through by hand (CSS-only change, no markup touched).
- e2e config: `NEXT_PUBLIC_JULIA_DEV_MODE=false` for the e2e web server (dev mode auto-bypasses `/login`, so auth forms can't be tested otherwise). Chromium path falls back to `/opt/pw-browsers/chromium` when Playwright's own browser is missing; ports overridable with `E2E_APP_PORT` / `E2E_MOCK_PORT`. Two Playwright runs in `frontend` at once share `.next` and break each other.
- Carried over from 2026-11-04, not attempted: a/s/d/f nav vs query bar (your call), foracli untested, docker-compose `dev/*/Dockerfile` missing, Fora tool-kit size (product call), the key rotations and `~/.grok/auth.json` login listed in `fix-sweep-2026-11-04.md`.
