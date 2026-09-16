# Fora — Definitive Project Context

> Harness. User talks to **Fora**. No **Forge** in chrome.
> Not the agent. Not the engine. Not foracli.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-09-16 |
| Latest change | **Three font sizes (2026-09-16)**: Appearance has **UI**, **Query bar**, and **Response** sizes (`core.font_size`, `core.font_size_query`, `core.font_size_response`). UI still drives `html` rem; query textarea uses `--query-bar-font-size`; transcript/markdown uses `--response-font-size`. Missing query/response sizes fall back to UI size. |
| Latest change | **Workspace font size actually scales (2026-09-16)**: `--workspace-font-size` now sets `html` font-size (rem root). Body was 15px while the rest of the UI used rem against the browser 16px html, so the Font size control looked dead. |
| Latest change | **Cerebri Sans Book (2026-09-16)**: Local TTF `frontend/src/app/fonts/CerebriSans-Book.ttf` loaded via `next/font/local` as `--font-cerebri-sans`. Appearance picker + default `core.font_family` is **Cerebri Sans**. |
| Latest change | **Deepgram TTS (2026-09-16)**: Voice reply uses Deepgram `POST /v1/speak?model=aura-2-delia-en&speed=1` instead of OpenRouter flux-tts. Key from `plugin.providers.deepgram.api_key`, `DEEPGRAM_API_KEY`, or `workspace/tools/voicetype/.deepgram_key`. |
| Latest change | **Figma Bridge manifest: no 127.0.0.1 in allowedDomains (2026-09-16)**: Figma rejects `http://127.0.0.1:8000` as an invalid allowedDomains URL. Dropped `networkAccess`; kept `enablePrivatePluginApi` for `figma.fileKey`. |
| Latest change | **Figma live bridge: tool-thread loop hop (2026-09-16)**: `send_command_sync` no longer `asyncio.run()`s a new loop. Canvas commands were applied in Figma (`create_frame` Success) while Fora waited 15s on a future the plugin reply could not wake. Tools now `run_coroutine_threadsafe` onto the uvicorn loop that owns `/api/figma/bridge/ws`. |
| Latest change | **User-facing plugins in # menu + agent kit (2026-09-16)**: QueryBar `#` hides `base-*`/`preset-*` kernel packages so `#github`/`#figma`/`#sentry` show. Letter kit expands `#github` to `github_*` tools (category/package_id too). Enabled plugins are announced in YOUR HANDS THIS SHIFT and kept in the tool kit without a mention. Scoped runtimes load/unload plugins on toggle. |
| Latest change | **Physical Mic Button (PMB) Options Tab & Clean Voice Query Serialization (2026-09-16)**: Renamed Options tab from `Mic Button` to `PMB` (Physical Mic Button workflow & routing) to distinguish physical hardware mic buttons from the UI `<Mic />` (STT) and `<AudioLines />` (direct audio) buttons. Fixed a query text fallback bug in `useAgentChatController.ts` where empty structured text fell back to the entire raw JSON string with Base64 audio instead of clean `Voice query (recording-....webm)` message labeling. |
| Latest change | **Fast Direct-Mic Voice Query Workflow, Auto-Send & State Persistence (2026-09-16)**: Added direct multimodal mic workflow in QueryBar recording `.webm` audio and auto-sending to multimodal Gemini 3.7 Flash High on CLIProxy (`cp/gemini-3.7-flash-high`) with thinking levels and OpenRouter TTS voice replies. Added dedicated `PMB` tab in `QueryOptionsPanel.tsx` configuring target session mode (`fixed_session` to Dev "Voice Assistant" vs `current_session`), capture mode (`direct_audio` vs `stt`), voice model, thinking effort, auto-send on record stop, and voice reply. Fixed state persistence across reloads/switches for model, thinking, plugins, and voice reply in `queryDefaults.ts` and `OpenCodeProvider.tsx`. |
| Latest change | **Sentry System Plugin & In-App UI Integration (2026-09-16)**: Added Sentry seed package (`system/packages/seed/sentry/`) exposing REST inspection tools (`sentry_list_projects`, `sentry_list_issues`, `sentry_get_issue`, `sentry_get_latest_event`, `sentry_update_issue`) paired with Next.js `@sentry/nextjs` instrumentation and FastAPI/Forge Sentry error capturing. Updated `PluginsTab.tsx` and `SettingsTab.tsx` with dynamic plugin/schema discovery, Sentry cards, and permission rule set (`sentry-access`). |
| Latest change | **Figma System Plugin, Live Bridge & Canvas Edit Integration (2026-09-16)**: Added Figma seed package (`system/packages/seed/figma/` with `plugin.json` and `main.py`) and FastAPI WebSocket bridge router (`backend/routers/figma_bridge.py` on `/api/figma/bridge/ws`) paired with browser client plugin (`workspace/tools/figma-fora-plugin/`). Exposes 16 Figma tools covering both live canvas editing (`figma_get_selection`, `figma_edit_node`, `figma_create_frame`, `figma_create_text`, `figma_create_shape`, `figma_delete_node`, `figma_execute_code`) and cloud REST inspection (`figma_get_me`, `figma_get_file`, `figma_get_file_nodes`, `figma_get_images`, `figma_get_image_fills`, `figma_get_comments`, `figma_post_comment`, `figma_get_components`, `figma_get_styles`), with frontend settings card (`FigmaSettingsSection`), PluginsTab integration, and Personal Access Token management (`figd_...`). |
| Latest change | **ToolsTab FilesPanel Parity & Alignment (2026-09-16)**: Redesigned the right-rail Tools panel (`ToolsTab.tsx`) to match `FilesPanel.tsx` architecture: top project/Fora scope switcher, search bar with quick dynamic tool creator (`New`) and refresh button, segmented Tree/Grid view mode switcher, categorized collapsible folder groups with tool counts, live toggle buttons, drag-and-drop `#tool` reference encoding (`application/x-julia-context-file`), custom context menu on right-click, and full inspector modal with Overview & Schema, Test Runner, and Raw JSON Schema tabs. |
| Folder | `JuLia/harness/fora/` |
| Kind | harness |
| Product | Fora |
| Primary run | From JuLia root: `python harness/fora/scripts/dev.py dev` |
| Latest change | **Unified Curved Boxes & Controls Pass**: Aligned all UI boxes, cards (messages, tools, items), panels, dialogs, inputs, and buttons to use consistent curved border radii matching the query bar (`8px`/`10px`) and buttons (`6px`), eliminating flat/brutalist square (`border-radius: 0`) corners across `globals.css`, `tokens.css`, and core UI components. |

## Part 1: What This Actually Is

Fora is the **user node**. It packs context, shows the workspace, executes tool asks, persists files/sessions, and can **start** Forge + engine (wrap `FORGE_ENGINE_URL` onto the agent).

It does **not** complete LLM calls. It **remembers** the last letter `runtime_id` for a session (under `JuLia/user`) so follow-up briefs and `human_answered` resume the same run. Forge still mints the id.

## Part 3: Core Concepts

- Brief (`host_letter_v1` JSON) to whatever agent URL is set. Codec: `host_letter.py` in this folder. `post_letter` waits **max(600s, complete timeout + 30s)** for `POST /v1/letter` (god trees need more than one engine pulse). Don't Stop / Ultimate: **no HTTP timeout** on that post. `exchange` fulfills up to **24** `run_tool` hops by default (Don't Stop / Ultimate: **no hop ceiling**; Esc or a new letter stops) and refreshes `world.tool_schemas` after each hop so a just-registered tool is on the next pulse. Blocked letter errors are shown as assistant text, not a blank “stuck” turn. Complete timeout (default **300s**) is an Options toggle packed as `world.complete_timeout_seconds`. Don't Stop (`world.dont_stop`) removes hop/pulse/node ceilings; you abort to stop. The letter kit keeps item/tool CRUD (`list_items_v2`, `register_tool`, `test_tool`, …) instead of dropping them as inventory noise; Ultimate also turns Don't Stop, create-tools, and store on. IRB sheets only when the IRB toggle is on; Simple flattens `ask_human` to chat. The query bar is always a letter down (abort-and-send if a turn is already running).
- Fulfill asks: `run_tool` (scoped with `project_id` / `access_scope`), `ask_human` (IRB), `done`.
- **Self Read** (Options → Toggles, persists as `plugin.loop.self_read`): when on, the `self_read` tool joins the letter kit (core-ranked) so the agent can read JuLia's own source — harness/agent/engine. Read-only by construction; paths jailed to `julia_edit_root()` (symlinks resolved before containment), `.env*`/key/credential names refused, 256 KB per-read cap. Its description tells the model to begin at each folder's `AGENTS.md`. When off it is hidden from the kit **and** refused at `run_tool` (defense in depth).
- **Voice Input & Direct Audio**: Dual-mode voice support in QueryBar right controls:
  1. **Direct Voice Record** (AudioLines button, `/voice` slash command, aliases: `/audio`, `/record`): Records microphone input using client-side `MediaRecorder` into `.webm` (or `.mp4`) audio files, attaching them as `@recording-YYYYMMDDHHmmss.webm` for multimodal models (e.g. Gemini via CLIProxy) to hear directly. Gated by `isAudioCapableModel(model)`. Supports instant `autoSend` upon recording stop.
  2. **STT Transcription** (Mic button, `/mic` slash command): Transcribes spoken query into text using Groq Whisper (`POST /api/voice/stt`) and appends transcribed text directly into the query box. Dedicated **Voice** tab in Options (`QueryOptionsPanel.tsx`): STT model selector (`whisper-large-v3-turbo` [default], `whisper-large-v3`, `distil-whisper-large-v3-en`, persists as `plugin.loop.stt_model`), Groq API key manager, Voice Reply toggle (`plugin.loop.voice_reply`), and Deepgram API key manager. Voice Reply auto-reads the latest assistant reply out loud via Deepgram TTS (`aura-2-delia-en`, `POST /api/voice/tts` → `https://api.deepgram.com/v1/speak`); auto-aborts on new generation or toggle off. Each assistant message also has a speaker button (header, next to fork) that synthesizes just that message on demand (no storage, click again / new turn stops it). API keys resolved from Fora provider settings (`plugin.providers.groq`/`deepgram.api_key`), environment variables (`GROQ_API_KEY`/`DEEPGRAM_API_KEY`), or workspace tool secret files (`workspace/tools/voicetype/.groq_key` and `.deepgram_key`).
  3. **Physical Mic Button (PMB) Options** (Options → `PMB` tab, `plugin.micbutton` / `queryDefaults.ts`): Configures workflow and routing when physical mic button / hardware trigger is used: target session mode (`fixed_session` to Dev "Voice Assistant" session vs `current_session`), capture mode (`direct_audio` vs `stt`), voice model (`cp/gemini-3.7-flash-high`), thinking effort (`high`/`medium`/`low`/`default`), auto-send on record stop, and voice reply. State persists across session/project switches and page reloads.
- **Spoken digest (read-aloud version)**: the model can send a short `speech` digest on its final `up`; Forge ships it as the ask letter's `speech_text` and Fora surfaces it as `payload.speech_text`, carried onto the chat message as `AgentMessage.speechText` → `DisplayRecord.speechText` (persists in the local session history). Read-aloud prefers the digest, else `resolveSpokenText()` strips Markdown (code fences, tables, headings, link URLs, emphasis) from the full reply. Helpers live in `frontend/src/lib/publicText.ts` (`stripForSpeech`, `resolveSpokenText`, `SPOKEN_TEXT_MAX_CHARS`); the button and auto-reply paths in `AgentChatPanel.tsx` both use them. Protocol-failure surface clears `speech_text` so a rewritten error is never spoken as the old digest.
- Chrome: **Dev** / **Fora** / difference / monitor. Monitor (Dev only) picks Agent + Engine.
- Models: `GET /api/agent/models` → agent HTTP, not the engine. Options → Model availability Self (`__self__` or empty) copies the query-bar model + thinking onto a new parent/child node. God vs Child is the role, not the LLM.
- **Focus** is a heading over related sessions in a project. Those sessions share instructions and a memory chunk. It is not a right-rail mode. Prompt injection uses the current session's group.
- **view work** (Dev) is a card tree from the letter `runtime` bag. Click a node for facts + in/out mail. Node cards show tokens used and % of the tree when the snapshot has recorded usage (old sessions cannot be backfilled). **token usage** (heading button or the overlay tab) lists each node and each model with the same share. The right rail is the full activation order. `GET /api/agent/letter-runtime` reloads the last snapshot for the session. Chat text for a turn is every G0→U0 up after the last user letter, joined in order — not only `last_public`.
- **Generating dock** (chat bottom) is fed by `useAgent.generatingDetail`: while a `hierarchy_progress` snapshot has a node with `status: "activating"`, it shows `id · role · heading`; otherwise it falls back to status text. Worker pulse failures no longer kill the turn — Forge mails the boss and the tree keeps going.
- **feedback** (Dev, session heading) copies the session and saves a note + transcript to `reports/inbox/*.md`. `POST /api/dev/session-reports` is Dev-only. Hand `reports/` to an existing agent. That agent reads `reports/AGENTS.md`: confirm the issue is still there, fix it, delete the report only if fixed.

## Part 5: Map

| Path | What |
| --- | --- |
| `frontend/` | Next.js workspace |
| `backend/` | FastAPI host |
| `tools/` | Tool execution |
| `tools/runtime/self_read_tools.py` | `self_read` builtin — read-only JuLia self-introspection (jail, denylist, size cap) |
| `apps/desktop/` | Electron (starts Fora; wrap starts agent+engine) |
| `system/` | Fora kernel (`import system`) — packages here; **user persist is `JuLia/user`** |
| `supervisor/` | Discover manifests, start agent+engine |
| `host_letter.py` | Harness-side letter codec |
| `host_adapter.py` | POST `/v1/letter`, fulfill tools, reshape Forge models for the query bar |
| `host_context.py` | Composer `selected_model_token`, thinking, model availability, tool scope |
| `scripts/dev.py` | Launch |
| `session_report.py` | Writes Dev feedback markdown into `reports/inbox/` |
| `reports/` | Session-feedback inbox + leftover manufacturing generator. Pair: `reports/AGENTS.md` + `reports/glance.md` |
| `reports/inbox/` | Saved session-feedback reports (`*.md` gitignored). Drain: verify → fix → delete |
| `frontend/src/components/workspace/work/` | view work tree, node detail, events rail, token usage |
| `frontend/src/components/workspace/FilesPanel.tsx` | Files tree/grid. Right-click: Download, favorite, delete |
| `frontend/src/components/workspace/ToolsTab.tsx` | Tools tree/grid. Right-click: Attach to prompt, copy tag, inspect & test |
| `backend/routers/runtime_backbone.py` | Runtime files API including `GET /files/{file_id}/download` |
| `frontend/src/components/workspace/sidebar/ProjectSettingsDialog.tsx` | Project directory attachment/detachment and project-scoped setup |
| `frontend/src/components/workspace/queryBar/` | Query bar controller, `@`/`#`/`/` suggestion menus (`useQueryBarController.ts`: `@` context files/folders/drawings, `#` capabilities tools/skills/plugins) |
| `backend/routers/projects.py` | Project CRUD + `GET /{id}/workspace-files` (attached-dir listing for the `@` menu) |
| `tests/test_project_workspace_files_route.py` | Workspace-files route tests (list/filter/limit/unattached/404/stale path) |
| `user/profiles/local/drawings/` | Persisted draw tabs (`drawing.json` + `preview.png`) until X delete |
| `backend/routers/drawings.py` | Drawing CRUD + preview API |
| `backend/services/run_command.py` | Named-run rewrite / missing-file / on_setup helpers |
| `backend/services/run_process_manager.py` | Named-run process lifecycle (venv python, busy-port open, setup retry) |
| `frontend/src/components/workspace/RunsPanel.tsx` | Run panel: start, open URL, install-deps when `on_setup=ask` |
| `frontend/src/components/workspace/PluginsTab.tsx` | Right-rail Plugins tab matching ToolsTab layout with search, toggle controls, and schema inspection |
| `system/packages/seed/` | Seed packages (`github`, `figma`, `sentry`) auto-seeded to `system/packages/installed/` by `PluginManager.discover()` under system trust |
| `frontend/src/components/workspace/settings/SettingsPanels.tsx` | `GitHubSettingsSection` and `FigmaSettingsSection` for personal access tokens, default repositories/file keys, base URLs, and timeouts |
| `frontend/src/lib/publicText.ts` | Visible-text sanitize + `stripForSpeech` / `resolveSpokenText` (read-aloud digest fallback) |
| `backend/routers/voice.py` | Voice endpoints (`POST /api/voice/stt`, `POST /api/voice/tts`) |
| `backend/services/voice_service.py` | Groq STT (turbo/v3 fallback, silence cleaning) + Deepgram Aura TTS |
| `frontend/src/components/workspace/queryBar/useQueryMic.ts` | MediaRecorder hook, base64 encoding, `/mic` toggle dispatch |
| `frontend/src/components/workspace/chat/useVoiceReply.ts` | HTMLAudioElement playback hook, `/api/voice/tts` fetch, abort control |
| `tests/test_run_process_hardening.py` | Named-run rewrite, missing file, busy port, setup policy |

## Development Workflow

Hub: **Fora (dev)** → port 3000 (API 8000). **Fora-for-Fora** → `~/.forge/julia_copy` ports 3040/8040 (DB `forge-foraoffora.db`). Publish: `dev.py publish`. Electron: `apps/desktop`.

## Known Risks

pytest does **not** override `JULIA_SQLITE_DB_PATH` / `JULIA_PERSISTENCE_STATE_FILE`, so test runs write straight into the real `~/.forge/data/forge-dev.db` (and memory-mode state JSON). As of 2026-08-25 the dev DB carries heavy test junk (~450 projects, ~1700 users, names like "Phase N"/"Alpha/Beta"). Fix the isolation before trusting counts; a cleanup pass is pending Jashu's go-ahead.

`self_read` is registered as a builtin on every ToolManager; the gate lives in context resolution (`host_context.resolve_self_read`) at two enforcement points — letter-kit filtering (`agent_service._live_letter_tool_schemas`, covers briefs + per-hop refresh) and `run_tool` refusal. Any new tool path that bypasses both could call it with the toggle off; keep new dispatch routes behind `ensure_self_read_allowed`. Tests: `tests/test_self_read_tools.py` + `test_host_context.py`.

`FORA_INLINE_AGENT=0` by default in `dev.py` — Dev uses `FORA_AGENT_URL` (`:7201`). Agent-down is HTTP 503 / visible error, not inline ReAct. `FORA_INLINE_AGENT=1` is leftover. Publish launch env is unchanged.

The workspace still uses leftover `OpenCodeProvider` / `/api/runtime/opencode`. Webpack resolves `@opencode/sdk/client` from `engine/opencode/sdk` (path alias only). That is wrap/runtime leftover, not Fora calling engine complete.

`next build` can still fail later typechecks that are unrelated to the SDK (stale marketplace page tests, `ModelAvailability` fields). Webpack compile of `@opencode/sdk/client` is fixed.

Fora still only remembers the last letter `runtime_id` for a session (under `JuLia/user`); Forge persists the tree agent-local by that id so a restart reloads the run. Forge still mints the id.

Project directories are explicit bindings stored in `state.workspace_path`; a project title alone does not grant filesystem access. Run configurations live under the same project-scoped context store used by the agent tools and the Run panel. A named run is `command` + optional `setup` + `on_setup` (ask/auto/never). Execute rewrites module CLIs, refuses missing scripts, opens an already-bound port, and only then shows a 1-click as ready.

The one locked JuLia project is seeded only into `~/.forge/data/forge-foraoffora.db` and always points at live `/mnt/data/JuLia`. Regular Fora (dev) must not have it. Fora-for-Fora sets `JULIA_EDIT_ROOT` / `JULIA_USER_ROOT` so creator files and persist stay on live JuLia.

`chat/agentChatHelpers.ts` was accidentally truncated on 2026-08-25 and rebuilt from the `~/.forge/julia_copy` copy (2026-08-22) plus re-applied deltas (self-read/creator-context helpers + defaults, captured-turn fields, @ reference kinds). Export surface verified against all importers; full chat/queryBar suites + typecheck pass. If some small 08-22→08-25 tweak resurfaces missing, check this file first.
