# Forge — Definitive Project Context

> Agent. Orchestration only. No Fora UI. No project disk.
> Not a harness. Not the engine.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-09-16 |
| Folder | `JuLia/agent/forge/` |
| Kind | agent |
| Listen | `FORGE_AGENT_PORT` default **7201** |
| Primary run | From JuLia root: `python -m agent.forge.forge_server` |
| Latest change | **Multimodal audio input handling & multi-turn retention (`audio_parts`) (2026-09-16)**: `decide.py` captures `world.audio_parts` and `world.has_audio` onto the active run per exchange. `activate._build_user_content` and `_append_user_turn` format multimodal turns with `text` and `input_audio` blocks (`data` base64 + `format`), preserving attached audio recordings across initial prompts and follow-up exchanges so multimodal models hear and answer spoken queries directly. Previous: **Spoken digest for read-aloud (`speech`)**: top-node `up` may carry an optional `speech` string. |

## Part 1: What This Actually Is

Forge is the **agent server**. It mints `runtime_id`, decides, asks a harness to execute tools, and calls the engine for tokens.

Harnesses never import this as a library for production turns. HTTP: `POST /v1/letter`.

## Part 4: Flow

1. Brief in (`user_said` / `tool_finished` / `human_answered`).
2. Create or load runtime (persists agent-local keyed by `runtime_id` so a restart reloads the same tree). Seed `U0` (harness) above the mode’s top node.
3. If engine URL set: activate that top node on the query-bar `model_token`. Each complete uses `world.complete_timeout_seconds` (default 300, clamp 60–600) and adds that pulse’s usage onto the actor node (`tokens`, `input_tokens`, `output_tokens`, `usage_by_model`). `world.dont_stop` skips pulse and node ceilings; the user aborts. Created parent/child nodes pick from `world.model_availability` (When notes). Empty / `__self__` is the query-bar model + thinking on a new node — God/Parent still create them. Ops: create / letter / up / stop / done. Created nodes stay idle until lettered. God sees its whole tree. `tool_finished` resumes `waiting_id` (the node that asked for the tool), not always G0. `human_answered` mails U0 → top then activates again. Engine errors mark the actor `error` and return public text. Snapshot includes `mail`.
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
| `runtime/tree.py` | Codes (`U0`, `G0`, `g0p0`…), create ceiling, visibility |
| `runtime/models.py` | Parent/child allowlists + When notes; pick created-node model |
| `runtime/activate.py` | One LLM pulse → ops; event loop |
| `runtime/run_store.py` | Agent-local persisted runtimes keyed by runtime_id (nodes, mail, activations) |
| `engine_client.py` | Engine complete + catalog |
| `agents/` | Leftover in-process ReAct (used only if a harness sets `FORA_INLINE_AGENT=1`) |
| `MANIFEST.json` | Supervisor start |

## Environment Variables

`FORGE_AGENT_PORT`, `FORGE_ENGINE_URL`, `FORGE_RUNTIME_DIR`. No secrets here.

## Known Risks

Letter server must not import `harness.fora`. Completions go only to `FORGE_ENGINE_URL`. `agents/` still has old `system` imports; those run only on the leftover inline path inside Fora, not on `POST /v1/letter`. Gemini 3.x via CLIProxy returns HTTP 400 `Requests ending with a model turn are not supported` if a complete ends on assistant — letter-path transcripts must end on user or tool.
