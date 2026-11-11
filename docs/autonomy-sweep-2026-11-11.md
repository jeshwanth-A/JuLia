# Autonomy sweep 2026-11-11

Branch `autonomy-fixes-2026-11-11` (from `main` `6f88ac9`). Local only: not merged, not pushed.
Goal: one agent working unattended for hours on big tasks (Don't Stop). Found by two read-only audits (Forge loop, Fora tool side), Jashu's 258 saved runs in `~/.forge/agent/runtimes`, and a scan of what current harnesses do.

## Before / after

| Area | Before | After |
|---|---|---|
| Don't Stop ending | Ended the first time n0 wrote text without a tool call ("next I'll edit 12 files" was the final reply) | Continues until `done:true`, an `ask`, or a closing question; bounded nudges (40 per turn, 3 in a row without work) |
| Verification | Prompt text only | `done` after an edit with no later run/check gets one verify-first nudge |
| Loops | Nothing detected a repeated call | Same call + args 3× in a row is blocked (12× for status/poll tools); still looping, the node is stopped and its boss told |
| Engine outage | 5xx, engine restart or a second empty reply ended the night's run | 5xx/529 and an unreachable engine retried; n0 re-pulsed up to 8× with backoff (≈30 min); good pulses reset failure streaks |
| Context | Gemini compacted at 80% of 1M tokens (≈800k re-sent each pulse); fold kept the oldest 40 lines, tool names only, lost the task | Folds at ≤160k tokens per node (its own model's window); old tool results cleared first; task + earlier digest kept verbatim; model-written summary (goal, done, decisions, failures, next), mechanical fallback with paths |
| Context overflow | Error ended the run | Force-compact and retry once |
| Plan state | None the agent could write | `plan` op stored per node, shown every pulse, survives compaction; workers see their charter + project instructions |
| Tool output | First 8,000 chars (test failures at the end lost); base64 and `_cost`/`_truth` padding sent | 12,000 chars, head + last 5,000 with a cut marker; base64 and `_`-keys dropped; Fora's 64 KB cap also keeps head + tail, status first |
| Human message mid-run | Sat unread on n0's train while workers ran (35 hops in the probe) | Idle nodes with letters are pulsed each batch |
| Broken activation JSON | Ops lost; a child's task could be shown as the reply | Parsed op by op; node told what was applied |
| Browser closed / sleep | Run aborted | Run is server-owned (`run_supervisor.py`); tab only subscribes; page re-attaches on reconnect and load; Stop still aborts |
| Fora restart mid-tools | Tree stuck `waiting` forever | Calls in flight are saved (`letter_inflight.json`) and reported lost at startup so Forge carries on |
| Fora→Forge post | Any error ended the run; Don't Stop could hang forever | Retries with backoff; Don't Stop wait checks Forge `/health` instead of hanging |
| Parallel tools | One per project at a time (lock); a timed-out tool kept running and re-applied edits | Safe tools run in parallel; sandbox timeout capped at the tool timeout − 5 s; whole process group killed |
| Result delivery | One `tool_finished` per tool → one re-pulse per tool | One per node per ask; a fast node never waits on a sibling |
| Tool kit in Don't Stop | 120 schemas, 73,184 chars every pulse | 16 coding tools, 11,483 chars (plugins by `#`) |
| Shell | No cwd/env; 512 MB address-space limit crashed node and numpy; "Permission confirmation required" under Don't Stop | `cwd`, `env`; no AS/CPU limits for shell; auto-approved under Don't Stop |
| read_file | First 12,000 chars, no paging | `offset`/`limit` lines, `total_lines` first, numbered lines |
| Edits | Non-atomic, one edit per call | Atomic write; `edits` list all-or-nothing; `find_files` tool; `search_code` context lines |
| Self-editing Fora | Dev API reload killed the agent's own run | Reload off unless `FORGE_API_RELOAD=1` |
| Engine concurrency | Unlimited under Don't Stop | 8 engine calls at once |

## Tests

| Suite | Before | After |
|---|---|---|
| Forge (`pytest agent/forge`) | 190 pass | 205 pass (`runtime/test_autonomy.py` new, 15 tests) |
| Whole repo (`pytest`) | 1496 pass / 4 fail / 100 skip (2026-11-05 report) | 1563 pass / 0 fail / 100 skip |
| Frontend vitest | 552 pass | 552 pass (3 tests rewritten for the new disconnect rule) |
| Frontend tsc | 0 errors | 0 errors |
| Live (Gemini 3 Flash, real engine, `decide_letter`) | — | 4 bugs in 3 files + a new module fixed, tests green, 19 tools, 74 s, 86k input tokens |

## Not done / open

- Restart recovery only half-continues: tools Forge asks for in the recovery think wait for the next user turn.
- The system prompt still changes each pulse (live node status inside it), so provider prefix caching can't help; move live status to a trailing row.
- Each hop rewrites the whole run JSON (Forge) and runtime snapshot (Fora); fine for hundreds of hops, quadratic for thousands.
- Run `status` field is still always "running".
- Tree limits (depth, node count) are still off under Don't Stop.
- Normal (non-Don't-Stop) mode still sends every enabled plugin (82 tools).
- Dynamic-tool sandbox runs (`tool_registry.py`) keep Ultimate's 600 s timeout.
- No long live run (hours) was done; the live check was a 74-second task.
