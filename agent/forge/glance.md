# Forge — Definitive Project Context

> Agent. Orchestration only. No Fora UI. No project disk.
> Not a harness. Not the engine.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-11-11 |
| Folder | `JuLia/agent/forge/` |
| Kind | agent |
| Listen | `FORGE_AGENT_PORT` default **7201** |
| Primary run | From JuLia root: `python -m agent.forge.forge_server` |
| Working tree | Committed on branch `autonomy-fixes-2026-11-11` |
| Latest change | Autonomy sweep (2026-11-11, branch `autonomy-fixes-2026-11-11`): Don't Stop runs until n0 sends `done:true` (or asks / ends on a question), with a verify-first nudge after unverified edits; repeat guard; compaction rebuilt (160k-token ceiling, old results cleared first, task + prior digest kept, model-written summary); engine 5xx / unreachable retried, n0 rides out ~30 min outages; context overflow compacts and retries; `plan` op; mid-run human letters reach n0; broken activation lists read op by op. See Part 4c. Previous: fix sweep 2026-11-04 (empty-reply budget, worker down after 3 failures, `{env:...}` keys). |

## Part 1: What This Actually Is

Forge is the **agent server**. It mints `runtime_id`, decides, asks a harness to execute tools, and calls the engine for tokens.

Harnesses never import this as a library for production turns. HTTP: `POST /v1/letter`.

## Part 4: Flow

1. Brief in (`user_said` / `tool_finished` / `human_answered`).
2. Create or load runtime (persists agent-local keyed by `runtime_id` so a restart reloads the same tree). Seed `U0` (harness) above the mode’s top node.
3. If engine URL set: activate `n0` on the query-bar `model_token`. Each complete uses `world.complete_timeout_seconds` (default 300, clamp 60–600) and adds that pulse’s usage onto the actor node. `world.dont_stop` skips pulse/node/depth ceilings; the user aborts. `world.model_availability.headings` are named model+thinking tags `n0` may put on a down-letter. Empty / `__self__` is the query-bar model on a new node. Ops: create / letter / delete / up. Letter targets: parent, direct children, U0. LNS is self+descendants. Sibling activations run concurrently; same node is one-at-a-time. `tool_finished` resumes `waiting_ids`. `human_answered` mails U0 → n0. Snapshot includes `mail`.
   - Transient engine failures retry with backoff 2/6/15/30s (5 attempts): HTTP 429, 500/502/503/504/529, an unreachable engine (connection refused), "provider returned error", "temporarily rate-limited", "overloaded". An **empty reply** gets 3 short tries; per human turn one nudged re-pulse (reset when n0 makes progress), then a plain message. **Auth errors never retry** (`is_hard_auth_error`, incl. TokenHarbor's 429 lockout). A context-overflow error is not retried by the client (see Part 4c). `should_stop` is checked before each retry and during backoff.
   - **Don't Stop top-node self-heal:** a transient failure on n0 re-queues it up to `TOP_TRANSIENT_RETRY_LIMIT` (8) times in a row, waiting `TOP_REPULSE_BACKOFF_SECONDS` (0,0,0,60,120,300,600,600 s, stop-aware) first. A good pulse ends the streak. Non-dont_stop runs return the error.
   - A **worker** pulse failure no longer ends the exchange: node → `error`, mail goes to its boss, boss is enqueued when its children settle and decides (re-letter / stop). Only a **top-node** failure returns the error to the harness.
   - A top-node failure keeps only what was said **this exchange**: `last_public` is snapshotted at loop start and reused only if it changed during the run (a child finishing work still reports). A stale prior reply is never re-served as the answer; if nothing was said, the letter is `blocked` with the engine error text.
   - Top-node `up` to U0 is the user message and may carry `done: true|false` on the same op. `done: true` (or a following `{"op":"done"}`) ends the node. `done: false` means the tree is still working. A lone user `up` with no workers is the reply — do not pulse the top node again for a second letter. After workers settle, god may report. Every harness-bound `up` this exchange ships in `public_text`. Regression: `test_up_done_true_closes_top_node`, `test_lone_top_up_does_not_repulse`, `test_all_top_node_ups_reach_public_text`.
   - **Spoken digest (`speech`):** n0's `up` may carry `speech`, a short plain read-aloud version; it ships as `speech_text` on the ask letter beside `public_text` (fallback `run.last_speech`, cleared each human turn). Full Markdown stays in `public_text`.
   - **Ask (IRB):** `{"op":"ask","text":…,"options":[…]}` from n0 sets `asking_human`; `decide_letter` answers with one `ask_human` ask (prompt + options) and the turn waits for `human_answered`. The top prompt teaches `ask` only when `world.response_surface_mode` is `irb`. A question written as an `up` stays a letter and the turn ends. Regression: `runtime/test_irb_ask.py`.
   - **Question state resets on human input:** `asking_human` / `ask_prompt` clear at every `user_said` / `human_answered`, so an old prompt is never re-served.
4. `GET /v1/models` flattens engine `/provider` into `[{id, name, provider, variants?}]` and keeps the raw `all` catalog.
5. Unknown `runtime_id` + `tool_finished` → `blocked`.
6. Engine `toolCalls` (or fallback `TOOL_CALLS` text) become `run_tool`. Prompts prefer `search_code` / `list_dir` / `search_replace` over whole-file rewrite. Fora injects a compact live schema list when the tool manager is available. Each node keeps a transcript across pulses. Gemini/CLIProxy reject a request that ends on a model turn, so a follow-up `user_said` is appended as a user row, `human_answered` is too, and a same-node re-pulse pads `Continue.` if the last row is still assistant.

## Part 4b: Node lifecycle rules

- **Tool pairs:** `repair_tool_pairs` runs on every node transcript right before each engine call: each assistant tool call is answered immediately after it (late results moved into place, missing ones stubbed, undeclared results turned into user text).
- **Park vs live:** `decide.py` keeps an in-process live-run registry (`run_is_live`). A `user_said` parks on n0's train only while a pulse is live here or the harness sends `latest.body.park: true` (Fora does while its exchange is open). Parking never touches turn state, never starts a second think and never fakes `tool result lost` for live tools.
- **Train inbox:** letters to a busy node park on its train (ids in LNS). On yield the node pulses at once with up to 12 of them (`TRAIN_TAKE_LIMIT`; tool output in train rows capped at 8,000 chars). `done` is refused while the train is non-empty.
- **Stale thinks heal:** a non-parked `user_said` with nothing live re-queues nodes left `activating` / `running_tools` (a Forge restart mid-think used to wedge the run). Orphaned `waiting` nodes drain on the next fresh user turn: dead inflight rows get loud `tool result lost` failures (tagged ids, recovered args, no fake assistant turn). Mid-turn `tool_finished` / `you_may_continue` resumes never touch still-running nodes (`latest_kind` gate).
- **Stop:** `you_may_continue` + `{"op":"abort"}` sets `abort_requested`. Engine calls run off-thread and the pulse loop polls every 0.25 s; `settle_aborted` idles in-motion nodes, answers open calls "stopped by user" and drops queue, trains and inflight. A late `tool_finished` after a stop is refused (`blocked`). A `user_said` after a stop never parks, even with `park: true` (Redo = cancel + resend): wait for the old pulse, settle, clear the flag, run fresh.
- **Exchange gone:** `forge_server._client_gone` probes the harness socket; a hung-up harness sets `abort_requested`, which stops decide, the activation loop and the engine retries (tokens of the abandoned call are still counted). Unexpected errors answer as a JSON 500, and a negative or oversized `Content-Length` gets a 400.
- **Failing workers and the node cap:** a worker whose pulses fail 3 times in one turn is `down`: letters to it are refused and its boss is told. A refused `create` (`max_nodes`), a letter to a missing node or a bad delete becomes a note to the sender (at most 2 re-pulses). `last_public` is set only by text sent to U0; if n0 never answers, the reply says so and names the node limit.
- **Parallel tools:** calls still running stay in the node's turn as `[still running]`; late results land as one tagged user row with their full output; call ids are unique across pulses; a re-emitted running call is answered `[already running]`; a node with calls out stays `waiting`.
- **Activation parsing:** an empty ```` ```activation ```` block is dropped, a trailing `Speech:` paragraph moves to `speech_text`, raw quotes inside `text` are salvaged, and invalid or stray backslash escapes (`\$`, `\(`, `\forty-three`, lone `\ud800`) are repaired so the reply and the other ops survive (`_repair_escapes`, `_tidy_strings`).
- **Workers get their task:** a worker's first user turn is its boss's letter(s), not the human's whole request; the worker prompt says the human request is context only.
- **Delete:** deleted codes go to `retired_ids` and are never reused; their transcript, train, inbox and inflight are purged.
- **Size:** events cap tool outputs at 4,000 chars (`compact_event`, `run_store.py`). Runs are saved without indent, with a retry when the run changes mid-save; mail and activation appends happen in place under the run lock.
- **Auto-compaction** (`runtime/compact.py`): each node folds at the lower of `auto_compact_percent` (default 80, 50–95) of its own model's window and `COMPACT_TOKEN_CEILING` (160k; `world.compact_at_tokens` overrides). Past half that, old tool results (all but the last 6) are first cleared to a 300-char stub. A fold keeps the system row, the node's task verbatim, the previous digest, and the last 8 rows; the rest becomes a model-written summary (goal, done, decisions, open failures, next) with a mechanical fallback (newest 60 steps with paths). `world.force_compact` or `{"op":"compact"}` folds at once.
- **Verify before done:** the prompt says done means verified on the user-facing path; Part 4c adds the verify-first nudge.
- **Project context:** `world` may carry `project_title`, `workspace_path`, `project_instructions`, `project_goals`, `work_state`, `abilities_note`, `creator_name` / `creator_note` / `creator_block`, `is_creator_home`, `audio_parts` / `has_audio`; decide stores them on the run and the prompt adds them as context sections.

## Part 4c: Long autonomous runs (2026-11-11)

- **Don't Stop ends only on `done:true`:** n0 going quiet with a progress `up` is re-pulsed with `CONTINUE_NUDGE` (max 40 per turn, and only 3 in a row without a tool call or new work). An `ask`, a closing question, unfinished workers or a train also end the nudging. A `done` after a write tool with no later run/check tool gets one `VERIFY_NUDGE`.
- **Repeat guard:** the same node asking for the same tool + args 3 times in a row (12 for status/poll tools) gets `[repeat blocked]` instead of a run; 3 more blocked tries stop the node (a worker goes down, its boss is told).
- **Tool output:** 12,000 chars per result, head + last 5,000 kept with a cut marker; base64 blobs and `_`-prefixed harness keys dropped.
- **`plan` op:** `{"op":"plan","text":…}` stores the node's plan; it is shown in the node's prompt every pulse with its `charter`. Workers also get the project instructions. The run-wide last tool results are no longer copied into every system prompt.
- **Mid-run letters:** an idle node with letters on its train is queued each batch. Broken activation lists are parsed op by op and the node is told what was applied. At most 8 engine calls run at once.
- Tests: `runtime/test_autonomy.py`. Live check 2026-11-11: Gemini 3 Flash fixed a 4-bug, 3-file project plus a new module through `decide_letter` + the real engine (19 tools, 74 s, all tests green).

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
| `runtime/compact.py` | Auto-compaction of node transcripts |
| `engine_client.py` | Engine complete + catalog |
| `agents/` | Leftover in-process ReAct (used only if a harness sets `FORA_INLINE_AGENT=1`) |
| `MANIFEST.json` | Supervisor start |

## Environment Variables

`FORGE_AGENT_PORT`, `FORGE_ENGINE_URL`, `FORGE_RUNTIME_DIR`. No secrets here. The writers (`grok_build_provider.py`, `cliproxy_catalog.py`, `tokenharbor_catalog.py`) put `{env:NAME}` references in `opencode.json`; the engine's `serve.ts` fills the variables at start (see `engine/opencode/glance.md`). Tests: `runtime/test_provider_secrets.py`.

## Known Risks

Letter server must not import `harness.fora`. Completions go only to `FORGE_ENGINE_URL`. `agents/` still has old `system` imports; those run only on the leftover inline path inside Fora, not on `POST /v1/letter`. Gemini 3.x via CLIProxy returns HTTP 400 `Requests ending with a model turn are not supported` if a complete ends on assistant — letter-path transcripts must end on user or tool.
