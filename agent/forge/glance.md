# Forge — Definitive Project Context

> Agent. Orchestration only. No Fora UI. No project disk.
> Not a harness. Not the engine.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-09-30 |
| Latest change | **Node lifecycle hardening (2026-09-30)**: (1) **Park vs live** — `decide.py` keeps an in-process live-run registry (`_live_run` / `run_is_live`). A `user_said` parks on n0's train only when a pulse is live here **or** the harness sends `latest.body.park: true` (Fora does while its exchange is open); parking never touches turn state, never starts a second think, never fakes `tool result lost` for live tools. (2) **Stale thinks heal** — a non-parked `user_said` with nothing live re-queues nodes left `activating`/`running_tools` (Forge restart mid-think used to wedge the run: every letter parked forever). (3) **Stop** — `you_may_continue` + `{"op":"abort"}` sets `abort_requested`; engine calls run off-thread and the pulse loop polls every 0.25s, then `settle_aborted` idles in-motion nodes and drops queue/trains/inflight. Late `tool_finished` after a stop is refused (`blocked`); the next human letter clears the flag. (4) **Workers get their task** — a worker's first user turn is its boss's letter(s), not the human's whole request; worker prompt says the human request is context only. (5) **Delete** — deleted codes go to `retired_ids` and are never reused; their transcript/train/inbox/inflight are purged. (6) **Bloat** — events cap tool outputs at 4 KB (`compact_event`), train tool rows at 8 KB, runs saved without indent + retry on concurrent mutation (one run had grown to 288 MB). Mail/activation appends are in place under the run lock. Tests: `runtime/test_node_lifecycle.py`. |
| Latest change | **Stuck-`waiting` recovery (2026-09-19)**: orphaned `waiting` nodes drain on the next fresh user turn — resume synthesizes loud `tool result lost` failures for dead inflight rows (tagged ids + recovered args, no fake assistant turn) so the train drains; mid-turn `tool_finished`/`you_may_continue` resumes never poison still-running nodes (`latest_kind` gate); `user_said` while top is stuck-`waiting` resumes instead of parking another letter behind a dead think; live `activating` still parks. Previous: inflight ledger fix. |
| Latest change | **Verify-before-done prompt (2026-09-17)**: `role_work_guidance` now tells every node that completion means verified, not attempted — exercise the user-facing path (start_run → get_run_status → check served behavior), read status/exit/stdout/stderr, fix and retry before reporting ready; unit tests or a different command do not prove a Run-panel entry works; never re-run destructive/expensive ops just to verify; label plan/save-only or blocked work instead of claiming done. Regression: `test_build_prompt_requires_verification_before_claiming_ready`. |
| Folder | `JuLia/agent/forge/` |
| Kind | agent |
| Listen | `FORGE_AGENT_PORT` default **7201** |
| Primary run | From JuLia root: `python -m agent.forge.forge_server` |
| Latest change | **Train inbox (2026-09-18)**: Letters to a busy node park on an explicit train (ids in LNS). On yield the node pulses immediately with the ready pile. `done` refused while the train is nonempty. User follow-up while n0 is thinking parks instead of starting a second think. Previous: letters+tools in one pulse. |

## Part 1: What This Actually Is

Forge is the **agent server**. It mints `runtime_id`, decides, asks a harness to execute tools, and calls the engine for tokens.

Harnesses never import this as a library for production turns. HTTP: `POST /v1/letter`.

## Part 4: Flow

1. Brief in (`user_said` / `tool_finished` / `human_answered`).
2. Create or load runtime (persists agent-local keyed by `runtime_id` so a restart reloads the same tree). Seed `U0` (harness) above the mode’s top node.
3. If engine URL set: activate `n0` on the query-bar `model_token`. Each complete uses `world.complete_timeout_seconds` (default 300, clamp 60–600) and adds that pulse’s usage onto the actor node. `world.dont_stop` skips pulse/node/depth ceilings; the user aborts. `world.model_availability.headings` are named model+thinking tags `n0` may put on a down-letter. Empty / `__self__` is the query-bar model on a new node. Ops: create / letter / delete / up. Letter targets: parent, direct children, U0. LNS is self+descendants. Sibling activations run concurrently; same node is one-at-a-time. `tool_finished` resumes `waiting_ids`. `human_answered` mails U0 → n0. Snapshot includes `mail`.
   - Transient engine failures retry up to 5 attempts with backoff 2/6/15/30s (`engine_client.complete`, `sleeper` injectable for tests): "returned an empty response", "provider returned error" (OpenRouter upstream 429 shared-pool saturation on `stealth/ox-alpha`), "temporarily rate-limited", or any HTTP 429. **Auth errors never retry** (`is_hard_auth_error`: failed/invalid/revoked key, 401/unauthorized — including TokenHarbor's 429 `Too many failed authentication attempts` lockout, which each retry extends). Hard failures (timeout, non-transient HTTP, any auth error) raise immediately on attempt 1.
   - **Don't Stop top-node self-heal:** a transient failure on the top node no longer ends the turn — the node is re-queued up to `TOP_TRANSIENT_RETRY_LIMIT` (3) times and the loop continues. Cap exceeded, hard failures, or non-dont_stop runs still return the error to the harness.
   - A **worker** pulse failure no longer ends the exchange: node → `error`, mail goes to its boss, boss is enqueued when its children settle and decides (re-letter / stop). Only a **top-node** failure returns the error to the harness.
   - A top-node failure keeps only what was said **this exchange**: `last_public` is snapshotted at loop start and reused only if it changed during the run (a child finishing work still reports). A stale prior reply is never re-served as the answer; if nothing was said, the letter is `blocked` with the engine error text.
   - Top-node `up` to U0 is the user message and may carry `done: true|false` on the same op. `done: true` (or a following `{"op":"done"}`) ends the node. `done: false` means the tree is still working. A lone user `up` with no workers is the reply — do not pulse the top node again for a second letter. After workers settle, god may report. Every harness-bound `up` this exchange ships in `public_text`. Regression: `test_up_done_true_closes_top_node`, `test_lone_top_up_does_not_repulse`, `test_all_top_node_ups_reach_public_text`.
   - **Spoken digest (`speech`):** a top-node `up` may also carry `speech`, a short plain-prose read-aloud version of the reply. `apply_ops` collects it into `speech` (also `run.last_speech`); `run_activations` returns it as `speech_text`; `decide_letter` ships it on the ask letter beside `public_text`. `_speech_digest` falls back to `run.last_speech`. The digest is cleared at the start of every `user_said`/`human_answered`, and the prompt asks only the top node for it. Full Markdown stays in `text`/`public_text`; `speech` is the TTS surface.
   - **Question state resets on human input:** any top-node speech containing `?` sets `asking_human` + `ask_prompt`; those are cleared at the start of every `user_said` / `human_answered` brief so an old prompt can never be re-served as a later reply.
4. `GET /v1/models` flattens engine `/provider` into `[{id, name, provider, variants?}]` and keeps the raw `all` catalog.
5. Unknown `runtime_id` + `tool_finished` → `blocked`.
6. Engine `toolCalls` (or fallback `TOOL_CALLS` text) become `run_tool`. Prompts prefer `search_code` / `list_dir` / `search_replace` over whole-file rewrite. Fora injects a compact live schema list when the tool manager is available. Each node keeps a transcript across pulses. Gemini/CLIProxy reject a request that ends on a model turn, so a follow-up `user_said` is appended as a user row, `human_answered` is too, and a same-node re-pulse pads `Continue.` if the last row is still assistant.

## Part 5: Map

| Path | What |
| --- | --- |
| `forge_server.py` | HTTP `/health`, `/v1/letter`, `/v1/models`, `/v1/engine/bind` |
| `contract/host_letter_v1.py` | Agent-side letter codec |
| `runtime/decide.py` | Decide; never executes harness tools |
| `runtime/tree.py` | Codes (`U0`, `n0`, `n0.0`…), depth/children caps, subtree LNS, delete cascade |
| `runtime/models.py` | Named headings + Self; pick created-node / letter model |
| `runtime/activate.py` | One LLM pulse → ops; event loop |
| `runtime/run_store.py` | Agent-local persisted runtimes keyed by runtime_id (nodes, mail, activations) |
| `engine_client.py` | Engine complete + catalog |
| `agents/` | Leftover in-process ReAct (used only if a harness sets `FORA_INLINE_AGENT=1`) |
| `MANIFEST.json` | Supervisor start |

## Environment Variables

`FORGE_AGENT_PORT`, `FORGE_ENGINE_URL`, `FORGE_RUNTIME_DIR`. No secrets here.

## Known Risks

Letter server must not import `harness.fora`. Completions go only to `FORGE_ENGINE_URL`. `agents/` still has old `system` imports; those run only on the leftover inline path inside Fora, not on `POST /v1/letter`. Gemini 3.x via CLIProxy returns HTTP 400 `Requests ending with a model turn are not supported` if a complete ends on assistant — letter-path transcripts must end on user or tool.
