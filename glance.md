# JuLia — Definitive Project Context

> Repo only. Not a product. Three **separate** products live here.
> They do not share Python. They talk over HTTP.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-09-16 |
| Latest change | **Figma Bridge fileKey (2026-09-16)**: `enablePrivatePluginApi` on Fora Bridge — `figma.fileKey` was undefined without it, so comments had no file. Re-run the plugin after the manifest change. |
| Latest change | **Figma live bridge loop hop (2026-09-16)**: Fora canvas tools wait on the uvicorn WebSocket loop instead of a fresh `asyncio.run()` loop, so plugin Success replies complete the tool instead of 15s timeouts after a blank `create_frame`. |
| Latest change | **Fora plugin # mentions + kit (2026-09-16)**: QueryBar filters kernel `base-*`/`preset-*` from `#` suggestions; letter kit expands plugin tokens; enabled plugins announced and kept in the agent tool kit; scoped runtimes sync plugin load on toggle. |
| Folder / repo | `JuLia/` |
| GitHub | Private **`jeshwanth-A/JuLia`** — https://github.com/jeshwanth-A/JuLia (`origin`). Renamed from `forgefora`. |
| House | Forgefora (`forgefora.com`) |
| Harnesses | **Fora** (web/desktop) · **foracli** · **forge_test** |
| Agent | **Forge** — not printed in Fora chrome |
| Engine | **OpenCode** — complete only |
| Builder UI label | **Dev** (`dev`) · publish tab **Fora** |
| Fora run | `python harness/fora/scripts/dev.py dev` from JuLia root |
| Forge run | `python -m agent.forge.forge_server` from JuLia root |
| Engine run | `cd engine/opencode && bun run serve.ts` |
| Latest change | **Deepgram TTS (2026-09-16)**: Fora voice reply posts to Deepgram `v1/speak` (`aura-2-delia-en`) instead of OpenRouter flux-tts. |
| Latest change | **Fast Direct-Mic Voice Query Workflow, Auto-Send & State Persistence (2026-09-16)**: Added direct multimodal mic workflow in QueryBar recording `.webm` audio and auto-sending to multimodal Gemini 3.7 Flash High on CLIProxy (`cp/gemini-3.7-flash-high`) with thinking levels and OpenRouter TTS voice replies. Added dedicated `Mic Button` tab in `QueryOptionsPanel.tsx` configuring target session mode (`fixed_session` to Dev "Voice Assistant" vs `current_session`), capture mode (`direct_audio` vs `stt`), voice model, thinking effort, auto-send on record stop, and voice reply. Fixed state persistence across reloads/switches for model, thinking, plugins, and voice reply in `queryDefaults.ts` and `OpenCodeProvider.tsx`. |
| Latest change | **Sentry Error Tracking & In-App Plugin Integration (2026-09-16)**: Integrated Sentry error capture into FastAPI backend, Forge agent, and Next.js frontend (`@sentry/nextjs` with `withSentryConfig`). Added in-app `sentry` seed plugin with 5 REST tools, OpenCode Sentry MCP configuration, and dynamically surfaced Sentry in Fora's Plugins UI. |
| Latest change | **Figma System Plugin, Live Bridge & Canvas Edit Integration (2026-09-16)**: Added Figma seed package (`system/packages/seed/figma/` with `plugin.json` and `main.py`) and FastAPI WebSocket bridge router (`backend/routers/figma_bridge.py` on `/api/figma/bridge/ws`) paired with browser client plugin (`workspace/tools/figma-fora-plugin/`). Exposes 16 Figma tools covering both live canvas editing (`figma_get_selection`, `figma_edit_node`, `figma_create_frame`, `figma_create_text`, `figma_create_shape`, `figma_delete_node`, `figma_execute_code`) and cloud REST inspection (`figma_get_me`, `figma_get_file`, `figma_get_file_nodes`, `figma_get_images`, `figma_get_image_fills`, `figma_get_comments`, `figma_post_comment`, `figma_get_components`, `figma_get_styles`), with frontend settings card (`FigmaSettingsSection`), PluginsTab integration, and Personal Access Token management (`figd_...`). |

## How To Read This File

1. **Stable baseline** — three kinds, separate processes.
2. **Current snapshot** — paths and ports below.

## Part 1: What This Actually Is

JuLia is the **repo**. Products inside it are not one program:

| Kind | Instance | Path | Job |
| --- | --- | --- | --- |
| Harness | Fora | `harness/fora/` | User app. UI, tools, persist. May **start** agent+engine. |
| Harness | foracli | `harness/foracli/` | Terminal harness. Not Fora web. |
| Harness | forge_test | `harness/forge_test/` | Thin harness for working on Forge. |
| Agent | Forge | `agent/forge/` | Letters, `runtime_id`, decide. Calls engine. |
| Engine | OpenCode | `engine/opencode/` | Models, `POST /provider/chat`. No Fora tools. |

Public: user talks to **Fora**. House is **Forgefora**. Forge is not a second app. Engine is not an agent.

**Separate means:** no `import` across kind folders. Fora does not import `agent.forge`. Forge does not import `harness.fora`. Engine is TypeScript and knows neither. The only crossing is JSON over HTTP.

## Part 2: Who Uses This

- **Jashu** in **Dev** (builder chrome) — full shell, stack picker on Monitor.
- **End users** in **Fora** (publish) — no stack picker.
- Other harnesses sit beside `harness/fora/` and speak the same letter JSON.

## Part 3: Core Concepts

- **host_letter_v1** — JSON between a harness and an agent. Each side keeps its **own** codec (`harness/fora/host_letter.py`, `agent/forge/contract/host_letter_v1.py`, `harness/forge_test/letter.py`). Same schema string, no shared package. Ask letters may carry `speech_text` (short read-aloud digest) beside `public_text`; Fora + Forge codecs default it to `""` so old letters stay valid, and `forge_test` ignores the unknown key.
- **complete** — Forge ↔ engine. `POST /provider/chat`. Fora never sends a prompt to the engine.
- **Wrap** — a harness may start the engine, start Forge, and set `FORGE_ENGINE_URL`. That is the only harness–engine relationship.
- **Context in the harness, runtime in the agent.**
- **No root aliases.** `agents` / `tools` / `apps` / `system` / `dev` at JuLia root are gone.

## Part 4: How The Main Flow Works

```
Human → Fora (pack context, execute tools)
         → Forge POST /v1/letter
              → engine POST /provider/chat
         ← asks (run_tool / IRB / done)
```

Models list: Fora `GET /api/agent/models` → Forge `GET /v1/models` → engine catalog.

`dev.py` defaults `FORA_INLINE_AGENT=0` so Dev talks to Forge on `:7201`. If the agent is down, the query is an error (HTTP 503) — no silent fallback to in-process ReAct. `FORA_INLINE_AGENT=1` still exists as leftover.

## Part 5: Architecture / Map

```
JuLia/
  harness/fora/      Fora app (UI, API, tools, desktop, system kernel)
  harness/foracli/   Fora CLI harness
  harness/forge_test thin harness for Forge
  agent/forge/       Forge agent
  engine/opencode/   complete server
  docs/              extra markdown (not AGENTS.md / glance.md)
  tests/             JuLia-level wire tests (HTTP between products)
```

| Listen | Port | Env |
| --- | --- | --- |
| Fora web | 3000 | `FORGE_FRONTEND_PORT` |
| Fora API | 8000 | `FORGE_BACKEND_PORT` |
| Forge agent | 7201 | `FORGE_AGENT_PORT` |
| Engine | 4096 | `JULIA_OPENCODE_PORT` |
| forge_test | 7300 | — |
| Fora-for-Fora web | 3040 | copy stack |
| Fora-for-Fora API | 8040 | `forge-foraoffora.db` |
| Forge (copy) | 7211 | — |
| Engine (copy) | 4196 | — |

Hub (`/mnt/data/work/server-hub`): command rows **restart all of fora** / **restart all of foraoffora with resync**; **Fora (dev)**, **Fora (publish)**, **Fora Electron**, **Forge (agent)**, **Engine (opencode)**, **forge_test**, **Fora/Forge/Engine (foraoffora)**.

Instance glances: `harness/fora/glance.md`, `harness/fora/reports/glance.md` (session-feedback inbox), `harness/foracli/glance.md`, `harness/forge_test/glance.md`, `agent/forge/glance.md`, `engine/opencode/glance.md`. Hub: `work/server-hub/glance.md`.

## Development Workflow

- Fora: `python harness/fora/scripts/dev.py dev` from JuLia root.
- Forge alone: `python -m agent.forge.forge_server` from JuLia root.
- Engine alone: `cd engine/opencode && bun run serve.ts`.
- Tests: `.venv/bin/python -m pytest` (see `pytest.ini`).
- Hub: `python3 work/server-hub/hub.py` from `/mnt/data`.

## Environment Variables

| Name | Purpose |
| --- | --- |
| `FORA_AGENT_URL` | Fora → Forge HTTP |
| `FORA_INLINE_AGENT` | `1` = leftover in-process ReAct inside Fora |
| `FORGE_ENGINE_URL` | Forge → engine |
| `FORGE_AGENT_PORT` | Forge listen (7201) |
| `JULIA_OPENCODE_PORT` | Engine listen (4096) |
| `OPENROUTER_API_KEY` | Engine OpenRouter auth (ox-alpha). Also in Fora settings + `auth.json`. |

No secret values in this file.

## Current Local Working-Tree State

- `JuLia/dev` deleted. Launch is `harness/fora/scripts/dev.py`.
- Fora letter codec is local. Forge `sys.path` is JuLia root only.
- User persist is `JuLia/user` (not `harness/fora/user`). Creator `repo_root()` is JuLia.
- Leftover: Fora `system/` + Forge `agents/` still couple **only** when `FORA_INLINE_AGENT=1`.
- Git remote `origin` is `https://github.com/jeshwanth-A/JuLia.git` (private). `gh` logged in as `jeshwanth-A`.

## Known Risks And Caveats

- Inline ReAct (`FORA_INLINE_AGENT=1`) is leftover. Dev launch default is now `0` (letter path).
- OpenCode auth/slash-find may still proxy `/api/runtime/opencode/*` from Fora for engine **process** wrap, not for complete.
- Fora frontend still path-aliases `@opencode/sdk` to `engine/opencode/sdk` for that leftover workspace client. It is not a Python import and not complete.
- `system/` lives under Fora. Forge letter server does not import it.

## Quick Reference

| Question | Answer |
| --- | --- |
| Where is Fora? | `harness/fora/` |
| Where is Fora CLI? | `harness/foracli/` |
| Where is Forge? | `agent/forge/` |
| Where is the engine? | `engine/opencode/` |
| Who does the user talk to? | Fora |
| Does Fora call the engine? | No. It may wrap `FORGE_ENGINE_URL` onto Forge. |
| Do they share Python? | No. JSON over HTTP only. |
