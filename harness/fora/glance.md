# Fora — Definitive Project Context

> Harness. User talks to **Fora**. No **Forge** in chrome.
> Not the agent. Not the engine. Not foracli.
> Older "Latest change" rows (Sept–Oct 2026: fonts, voice, Figma, Sentry, ToolsTab, session sorting, run verification) were cut for the 2,000-word cap; git history keeps them. The facts still live are in Part 3 and the map.

## Snapshot

| Fact | Value |
| --- | --- |
| Folder | `JuLia/harness/fora/` |
| Kind / Product | harness / Fora |
| Primary run | From JuLia root: `python harness/fora/scripts/dev.py dev` (tasks: `dev`, `publish`, `api`, `web`, `engine`, `doctor`, `clean-web`, `clean-api`, `verify`; `--dry-run` prints the commands) |
| Last audited | 2026-11-04 (fix sweep) |
| Latest change | **Backend fix sweep (2026-11-04)**: hermetic tests, abort-on-disconnect, memory caps, models-route `agent_reachable`, safer memory/conversation writes, scope restore, no memory resurrection. Details under Known Risks. |

## Part 1: What This Actually Is

Fora is the **user node**. It packs context, shows the workspace, executes tool asks, persists files/sessions, and can **start** Forge + engine (wrap `FORGE_ENGINE_URL` onto the agent).

It does **not** complete LLM calls. It **remembers** the last letter `runtime_id` for a session (under `JuLia/user`) so follow-up briefs and `human_answered` resume the same run. Forge still mints the id and persists the tree by that id, so a restart reloads the run.

## Part 3: Core Concepts

- **Letter.** Brief (`host_letter_v1` JSON) to the agent URL (`FORA_AGENT_URL`, `:7201`). Codec: `host_letter.py`. Modes: **single** / **multi** (old child/parent/god aliases). `post_letter` waits max(600s, complete timeout + 30s) for `POST /v1/letter`; Don't Stop / Ultimate: no HTTP timeout. `exchange` fulfills up to **24** `run_tool` hops (Don't Stop / Ultimate: no ceiling; Esc or a new letter stops) and refreshes `world.tool_schemas` after each hop. Per-tool timeout `world.tool_timeout_seconds` (default 120s): a hung tool posts `ok:false` and the turn goes on. Tool output posted to Forge is capped at 64 KB (`cap_tool_output`). Finished tools are posted together, not one by one. Complete timeout (default 300s) is an Options toggle (`world.complete_timeout_seconds`). Don't Stop (`world.dont_stop`) removes hop/pulse/node ceilings; Ultimate also turns on Don't Stop, create-tools and store. Blocked letter errors show as assistant text. The query bar is always a letter down (abort-and-send if a turn runs).
- **Fulfill asks:** `run_tool` (scoped with `project_id` / `access_scope`), `ask_human` (IRB), `done`. IRB surface: `host_irb.canvas_from_letter_ask` turns `ask_human` into a `forge_irb_v2` canvas (string options become option rows, mode `i_choose`), saved as `open_irb` in the session runtime; Simple: the question and its options become text. The answer's `human_answered` text names the pick (`answer_text_from_irb`), not the button label, and inherits the IRB surface (`test_host_irb_letter.py`, `tests/test_irb_wire.py`).
- **Stop is real.** Each WS query carries `cancel_event`; cancel stops `exchange` posting (within 0.25s) and `AgentService.abort_letter_run` posts `you_may_continue {op: abort}` (5s timeout) so Forge settles the tree. A follow-up while the tree thinks **parks** on n0's train (`park_user_letter`, `park: true`; View work shows `train: N waiting`); if parking fails or the exchange has closed it runs as the next turn (`_execute_after`). Redo sends cancel + the question together and runs as the next turn. Sessions run concurrently on one agent WebSocket (`_execute_query` per query, shared send lock); the frontend resets transcript/status/`letterRuntime` immediately on session switch.
- **Self Read** (Options → Toggles, `plugin.loop.self_read`): when on, the `self_read` tool joins the letter kit so the agent can read JuLia's own source. Read-only; paths jailed to `julia_edit_root()` (symlinks resolved first), `.env*`/key/credential names refused, 256 KB per read. When off it is hidden from the kit **and** refused at `run_tool`.
- **Run tools.** `create_run` without `start` returns `execution.status="untested"`; read-only tool `get_run_status` (`forge_run_status_v1`) returns a run's live snapshot without starting it.
- **Plugins.** Seed packages `github`, `figma`, `sentry` (`system/packages/seed/`) are auto-seeded into `system/packages/installed/`. The query bar `#` hides `base-*`/`preset-*` kernel packages; `#github` expands to `github_*` tools; enabled plugins stay in the tool kit. Figma: 16 tools over a WebSocket bridge (`backend/routers/figma_bridge.py`, `/api/figma/bridge/ws`) to the plugin in `/mnt/data/workspace/tools/figma-fora-plugin/`; its tools hop onto the uvicorn loop with `run_coroutine_threadsafe` (never `asyncio.run`); the manifest must not list `127.0.0.1` in `allowedDomains`. Sentry: REST inspection tools. Tokens are set in Settings.
- **Voice.** `/mic` (Mic button): Groq Whisper STT via `POST /api/voice/stt` (`plugin.loop.stt_model`, default `whisper-large-v3-turbo`). `/voice` (AudioLines button): records `.webm` and attaches it for audio-capable models. Voice Reply (`plugin.loop.voice_reply`) reads replies with Deepgram Aura TTS (`POST /api/voice/tts`); each assistant message has a speaker button. Keys: provider settings (`plugin.providers.groq|deepgram.api_key`), `GROQ_API_KEY` / `DEEPGRAM_API_KEY`, or `workspace/tools/voicetype/.groq_key` / `.deepgram_key` (never paste). Voice errors: no key = 400 with the fix, non-audio type 415, over 12 MB 413, provider timeout/failure 424 with the reason (not 5xx: the app masks 5xx text and the frontend retries 5xx); keys are redacted from messages; `/tts` reads `speech_text`, then `text`, then `public_text`. Options → `PMB` tab (`plugin.micbutton`) routes a physical mic button (target session, capture mode, voice model, auto-send). The model may send a short `speech` digest on its final `up`; Forge ships it as `speech_text` → `AgentMessage.speechText`; read-aloud prefers it, else `resolveSpokenText()` strips Markdown (`frontend/src/lib/publicText.ts`).
- **Appearance.** Three font roles (`core.font_family` UI default **Sono**, `core.font_family_content` and `core.font_family_code` default Roboto Mono) and three sizes (`core.font_size`, `core.font_size_query`, `core.font_size_response`, default 18). Defaults are in `frontend/src/lib/workspaceAppearance.ts`, `globals.css` and `system/settings/settings_registry.py`. `--workspace-font-size` sets the `html` rem root.
- **Chrome:** **Dev** / **Fora** / difference / monitor. Monitor (Dev only) picks Agent + Engine.
- **Models:** `GET /api/agent/models` → agent HTTP, not the engine. Always HTTP 200 with the same shape plus `agent_reachable` (bool): `false` means no usable catalog (`error: agent_unavailable` or `bad_agent_payload`, empty `all`/`connected`), which is not "no provider connected" (`host_adapter.fetch_models`). The only caller retries 5xx, which is why it is not 503. Options → Model headings: named rows (heading + model + thinking). Self (`__self__`) copies the query-bar model + thinking onto a new node.
- **Focus** is a heading over related sessions in a project; they share instructions and a memory chunk. Sidebar and sessions overview sort newest `time.updated` first.
- **view work** (Dev) is a card tree from the letter `runtime` bag: facts, in/out mail, tokens per node and per model. `GET /api/agent/letter-runtime` reloads the last snapshot. Chat text for a turn is every node→U0 letter after the last user letter, joined in order. The **generating dock** shows the activating node (`useAgent.generatingDetail`). Worker pulse failures mail the parent; the tree keeps going.
- **feedback** (Dev, session heading) saves a note + transcript to `reports/inbox/*.md` via Dev-only `POST /api/dev/session-reports`. Hand `reports/` to an agent; it reads `reports/AGENTS.md`: confirm the issue, fix it, delete the report only if fixed.

## Part 5: Map

| Path | What |
| --- | --- |
| `frontend/` | Next.js workspace; `src/components/workspace/` holds `work/` (view work), `FilesPanel.tsx`, `ToolsTab.tsx`, `PluginsTab.tsx`, `RunsPanel.tsx`, `queryBar/`, `settings/SettingsPanels.tsx`, `sidebar/ProjectSettingsDialog.tsx` |
| `backend/` | FastAPI host: `routers/` (`projects.py`, `agent.py`, `runtime_backbone.py`, `drawings.py`, `voice.py`, `figma_bridge.py`), `services/` (`agent_service.py`, `memory_service.py`, `run_command.py`, `run_process_manager.py`, `voice_service.py`) |
| `tools/`, `tools/runtime/` | Tool execution (`tool_sandbox.py` scope binding, `self_read_tools.py`) |
| `host_letter.py`, `host_adapter.py`, `host_context.py` | Letter codec; POST `/v1/letter` + fulfill tools + reshape Forge models; composer model/thinking/tool scope. Also `host_irb.py`, `session_runtime.py` |
| `system/` | Fora kernel (`import system`); packages here; **user persist is `JuLia/user`** (drawings in `user/profiles/local/drawings/`) |
| `supervisor/` | Discover manifests, start agent+engine |
| `apps/desktop/` | Electron (starts Fora; wrap starts agent+engine) |
| `scripts/dev.py` | Launch |
| `reports/` | Session-feedback inbox + leftover generator; `reports/AGENTS.md` + `reports/glance.md`; `reports/inbox/*.md` gitignored: verify → fix → delete |
| `session_report.py` | Writes Dev feedback markdown into `reports/inbox/` |
| `tests/` | Hermetic env in `conftest.py` + `tests/hermetic_env.py`; e.g. `test_run_process_hardening.py`, `test_self_read_tools.py`, `test_project_workspace_files_route.py` |

## Development Workflow

Hub: **Fora (dev)** → port 3000 (API 8000), engine 4096. Ports are overridable: `JULIA_FRONTEND_PORT`, `JULIA_BACKEND_PORT`, `JULIA_OPENCODE_PORT` (`FORGE_FRONTEND_PORT` / `FORGE_BACKEND_PORT` / `FORGE_ENGINE_PORT` are read first); `JULIA_DEV_BIND_HOST` defaults to loopback. **Fora-for-Fora** → `~/.forge/julia_copy` ports 3040/8040 (DB `forge-foraoffora.db`). Publish: `dev.py publish`. Electron: `apps/desktop`. Python tests, from the JuLia root: `.venv/bin/python -m pytest harness/fora -q -p no:cacheprovider`. Frontend: `cd harness/fora/frontend && npx vitest run <files>` and `npx tsc --noEmit --project tsconfig.json`. `dev.py` kills an existing listener on `:8000` before starting; `clean-api` does only that.

## Known Risks

- **Tests are hermetic** (2026-11-04): `harness/fora/conftest.py` + `tests/conftest.py` load `tests/hermetic_env.py`, pointing `JULIA_USER_ROOT`, `JULIA_SQLITE_DB_PATH`, `JULIA_PERSISTENCE_STATE_FILE` at temp dirs, turning Sentry off, stripping provider keys from the shell, and restoring `os.environ` per test. Older runs left junk in the real dev DB (`~/.forge/data/forge-dev.db`: ~213 test projects) and in `JuLia/user/profiles/local/sessions/kernel` (`session.phase4.*`, `session.phase5.*`, ~5k files); cleanup waits for Jashu's go-ahead.
- **Memory caps:** a tool call used to parse every kernel session JSON (239 MB, 721 MB RSS); stores now rank files by mtime and parse a small window (`system/storage/_recent.py`); turn records and sandbox stdout/stderr are size-bounded (`tests/test_kernel_store_memory.py`).
- **Abort on disconnect:** closing the agent WebSocket or cancelling a turn posts `you_may_continue {op: abort}` to Forge on every exit path; Fora mints the runtime id up front so the first pulse can be aborted; a stopped run's token usage is still saved (`tests/test_agent_ws_disconnect.py`).
- **Durable stores:** `MemoryStore` moves an unreadable memory file aside (`*.corrupt-<id>`) instead of overwriting it. Memory usage counting (`_record_durable_usage`) re-checks the memory under the store lock (`MemoryStore.update_durable_memory`), so a memory forgotten mid-resolve is not written back as active. Conversation appends are serialised per conversation. `GET /api/agent/letter-runtime` is 404 unless the project is the caller's. `GET .../conversations/{id}` is 200 `{"conversation": null}` for a new session (the TS type still says non-null; callers use `conversation?.`).
- **Scope binding:** `access_scope_binding` restores the previous scope and project id before it restores budget settings, so a failure there cannot leave one turn's project bound on the shared ToolManager (`tests/test_access_scope_binding_restore.py`).
- **Self-read gate:** `self_read` is a builtin on every ToolManager; the gate is `host_context.resolve_self_read` at two points: letter-kit filtering (`agent_service._live_letter_tool_schemas`) and `run_tool` refusal. Any new dispatch path must call `ensure_self_read_allowed`. Tests: `test_self_read_tools.py`, `test_host_context.py`.
- **Inline agent:** `FORA_INLINE_AGENT=0` by default in `dev.py`; Dev uses `FORA_AGENT_URL` (`:7201`). Agent-down is HTTP 503 / a visible error, not inline ReAct. `FORA_INLINE_AGENT=1` is leftover.
- **Engine leftovers:** the workspace still uses `OpenCodeProvider` / `/api/runtime/opencode`; webpack resolves `@opencode/sdk/client` from `engine/opencode/sdk` (path alias only), not Fora calling engine complete. `next build` can still fail unrelated typechecks (stale marketplace page tests, `ModelAvailability` fields).
- **Projects and runs:** project directories are explicit bindings in `state.workspace_path`; a title alone grants no filesystem access. A named run is `command` + optional `setup` + `on_setup` (ask/auto/never); execute rewrites module CLIs, refuses missing scripts, opens an already-bound port, then shows ready.
- **Locked JuLia project:** seeded only into `~/.forge/data/forge-foraoffora.db`, always pointing at live `/mnt/data/JuLia`; regular Fora (dev) must not have it. Fora-for-Fora sets `JULIA_EDIT_ROOT` / `JULIA_USER_ROOT` so creator files and persist stay on live JuLia. Locked projects (`frontend/src/lib/projectLock.ts`, matched by name `julia`, `forgefora`, `creator` or a locked flag) cannot be bulk-deleted.
- **`chat/agentChatHelpers.ts`** was truncated on 2026-08-25 and rebuilt from `~/.forge/julia_copy` (2026-08-22) plus re-applied deltas. If a small 08-22→08-25 tweak resurfaces missing, check this file first.
