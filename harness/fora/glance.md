# Fora — Definitive Project Context

> Harness. User talks to **Fora**. No **Forge** in chrome.
> Not the agent. Not the engine. Not foracli.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-08-27 |
| Folder | `JuLia/harness/fora/` |
| Kind | harness |
| Product | Fora |
| Primary run | From JuLia root: `python harness/fora/scripts/dev.py dev` |
| Latest change | **Named runs take care of themselves**: CRUD + `setup`/`on_setup`. Busy port: if this app is already listening, open it; if something else (often Fora on :8000) owns the script’s default port, start on a free port via `PORT=` and open that. Peek `os.environ.get("PORT", 8000)` in the entry script when the command has no `--port`. Tests: `tests/test_run_process_hardening.py`. |

## Part 1: What This Actually Is

Fora is the **user node**. It packs context, shows the workspace, executes tool asks, persists files/sessions, and can **start** Forge + engine (wrap `FORGE_ENGINE_URL` onto the agent).

It does **not** complete LLM calls. It **remembers** the last letter `runtime_id` for a session (under `JuLia/user`) so follow-up briefs and `human_answered` resume the same run. Forge still mints the id.

## Part 3: Core Concepts

- Brief (`host_letter_v1` JSON) to whatever agent URL is set. Codec: `host_letter.py` in this folder. `post_letter` waits **max(600s, complete timeout + 30s)** for `POST /v1/letter` (god trees need more than one engine pulse). Don't Stop / Ultimate: **no HTTP timeout** on that post. `exchange` fulfills up to **24** `run_tool` hops by default (Don't Stop / Ultimate: **no hop ceiling**; Esc or a new letter stops) and refreshes `world.tool_schemas` after each hop so a just-registered tool is on the next pulse. Blocked letter errors are shown as assistant text, not a blank “stuck” turn. Complete timeout (default **300s**) is an Options toggle packed as `world.complete_timeout_seconds`. Don't Stop (`world.dont_stop`) removes hop/pulse/node ceilings; you abort to stop. The letter kit keeps item/tool CRUD (`list_items_v2`, `register_tool`, `test_tool`, …) instead of dropping them as inventory noise; Ultimate also turns Don't Stop, create-tools, and store on. IRB sheets only when the IRB toggle is on; Simple flattens `ask_human` to chat. The query bar is always a letter down (abort-and-send if a turn is already running).
- Fulfill asks: `run_tool` (scoped with `project_id` / `access_scope`), `ask_human` (IRB), `done`.
- **Self Read** (Options → Toggles, persists as `plugin.loop.self_read`): when on, the `self_read` tool joins the letter kit (core-ranked) so the agent can read JuLia's own source — harness/agent/engine. Read-only by construction; paths jailed to `julia_edit_root()` (symlinks resolved before containment), `.env*`/key/credential names refused, 256 KB per-read cap. Its description tells the model to begin at each folder's `AGENTS.md`. When off it is hidden from the kit **and** refused at `run_tool` (defense in depth).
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
| `backend/routers/runtime_backbone.py` | Runtime files API including `GET /files/{file_id}/download` |
| `frontend/src/components/workspace/sidebar/ProjectSettingsDialog.tsx` | Project directory attachment/detachment and project-scoped setup |
| `frontend/src/components/workspace/queryBar/` | Query bar controller, `@`/`#`/`/` suggestion menus (`useQueryBarController.ts` merges skills + project files into `@`) |
| `backend/routers/projects.py` | Project CRUD + `GET /{id}/workspace-files` (attached-dir listing for the `@` menu) |
| `tests/test_project_workspace_files_route.py` | Workspace-files route tests (list/filter/limit/unattached/404/stale path) |
| `user/profiles/local/drawings/` | Persisted draw tabs (`drawing.json` + `preview.png`) until X delete |
| `backend/routers/drawings.py` | Drawing CRUD + preview API |
| `backend/services/run_command.py` | Named-run rewrite / missing-file / on_setup helpers |
| `backend/services/run_process_manager.py` | Named-run process lifecycle (venv python, busy-port open, setup retry) |
| `frontend/src/components/workspace/RunsPanel.tsx` | Run panel: start, open URL, install-deps when `on_setup=ask` |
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
