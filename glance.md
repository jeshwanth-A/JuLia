# JuLia — Definitive Project Context

> Repo only. Not a product. Three **separate** products live here.
> They do not share Python. They talk over HTTP.

## Snapshot

| Fact | Value |
| --- | --- |
| Last audited | 2026-11-11 |
| Folder / repo | `JuLia/` |
| GitHub | Private **`jeshwanth-A/JuLia`** — https://github.com/jeshwanth-A/JuLia (`origin`) |
| Branch / HEAD | `main` only (autonomy sweep merged 2026-11-11; old Oct 1 UI nightrun kept as tag `archive/nightrun-fora-frontend-20261001`, not merged) |
| Working tree | clean on `main`; sweep report `docs/autonomy-sweep-2026-11-11.md` |
| Products | **Fora** (harness: web/desktop) · **Forge** (agent) · **OpenCode** (engine) |
| Primary run command | `python harness/fora/scripts/dev.py dev` from JuLia root |
| Latest change | **Autonomy sweep (2026-11-11)**: long unattended runs. Forge: Don't Stop continues until `done:true` (verify-first nudge), repeat guard, compaction rebuilt (160k ceiling, task kept, model summary), engine 5xx/outage retries, `plan` op, mid-run letters reach n0. Fora: runs survive a closed tab (server-owned, re-attach), parallel tools, process-group kill on timeout, 16-tool Don't Stop coding kit, paged `read_file`. Report: `docs/autonomy-sweep-2026-11-11.md`. |
| Previous change | **Workspace UI polish (2026-11-05, branch `cloud-ui-2026-11-05`)**: CSS + tokens only. `tokens.css` gained `--fx-shadow-sm/-lg`, `--fx-ring`, motion tokens (`--fx-ease`, `--fx-dur-fast` 150 ms, `--fx-dur` 200 ms, `--fx-transition`; zeroed under `prefers-reduced-motion`). `polish/workspace.css` adds soft transitions, keyboard focus rings, shell depth, send-button hover/press, message fade-in, thin scrollbars, tabular numbers. No markup, label or test-hook changes. |
| Previous change | **Cloud sweep (2026-11-05)**: agent-down chat error is a plain sentence (still 503); accept_candidate idempotent; run_script truncation keeps the JSON result line; engine re-reads the Grok token on a 401 (one retry); Fora workspace (chat, sessions sidebar, query bar) uses one `--fx-*` token set, dark + light; e2e specs updated to current screens. Report: `docs/cloud-sweep-2026-11-05.md`. |
| Previous change | **Claude 5.5 + live test on Haiku 5.5 (2026-10-08)**: engine catalog gained `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` (see `engine/opencode/glance.md`); CLIProxy now presents Claude Code 2.1.294 so Opus 5.5 answers (see workspace `glance.md`). A scripted run through Fora's real WebSocket found faults that are **not fixed**: (1) the thinking level never reaches the provider on the letter path; (2) an empty model reply is retried without end in Don't Stop, and the run keeps calling the model after the client disconnects (those calls are missing from token usage); (3) Fora's API process spikes about 2.3 GB while four tools run at once, and four sessions at once got it OOM-killed; (4) with parallel tool calls Forge re-pulses a node per finished tool and prunes the calls still running, so Haiku, Sonnet and Opus all lose track; (5) every pulse carries about 33k tokens (121 tool schemas plus a 12k-char system prompt); (6) inline `Speech:` lines and an empty activation block leak into `public_text`; (7) hitting `max_nodes` ends silently with a worker's text as the reply; (8) IRB surface produced no canvas. Worked: single chat, tools, memory across turns, headings (worker on another model), stop, follow-up mid-run, bad-model worker. Left from the test: Fora project `haiku-test` bound to `~/fora-test-sandbox`. |
| Previous change | **Nodes follow-up (2026-10-01)**: Forge repairs tool-call/result pairing before every engine call (recovery used to put results after the user nudge); Stop answers open calls; Redo after Stop runs fresh instead of parking on the stopped tree. |
| Previous change | **Nodes hardening (2026-09-30)**: sibling tools no longer dropped on `more_world` (no more forever-`waiting` children); follow-up letters actually park (broken import fixed) and never start a second think; Stop really stops (Fora cancel event + Forge `you_may_continue {op: abort}`); restart mid-think no longer wedges a run; workers start from their task letter; deleted node codes never reused; tool output capped in events/wire. See Forge + Fora glances. |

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
- **Runtime resilience:** follow-up letters in the same session park on n0's train (`latest.body.park`, only while the harness exchange is open or a pulse is live in Forge); Stop sends `you_may_continue {op: abort}`; cross-session queries execute independently; orphaned `waiting` nodes drain on next turn; stale `activating` after a Forge restart re-queues; tool calls time out (default 120s); runs require verification (`get_run_status`) before claiming done.
- **Appearance & font roles:** UI font (`core.font_family`, Cerebri Sans), Content font (`core.font_family_content`, Roboto Mono), Code font (`core.font_family_code`, Roboto Mono/JetBrains Mono), with default 18px size.
- **Voice & TTS:** dual-mode voice queries (direct `.webm` recording and Groq Whisper STT) and voice replies via Deepgram TTS (`aura-2-delia-en`).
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

Hub (`/mnt/data/workspace/tools/server-hub`): command rows **restart all of fora** / **restart all of foraoffora with resync**; **Fora (dev)**, **Fora (publish)**, **Fora Electron**, **Forge (agent)**, **Engine (opencode)**, **forge_test**, **Fora/Forge/Engine (foraoffora)**.

Instance glances: `harness/fora/glance.md`, `harness/fora/reports/glance.md` (session-feedback inbox), `harness/foracli/glance.md`, `harness/forge_test/glance.md`, `agent/forge/glance.md`, `engine/opencode/glance.md`. Hub: `workspace/tools/server-hub/glance.md`.

## Development Workflow

- Fora: `python harness/fora/scripts/dev.py dev` from JuLia root.
- Forge alone: `python -m agent.forge.forge_server` from JuLia root.
- Engine alone: `cd engine/opencode && bun run serve.ts`.
- Tests: `.venv/bin/python -m pytest` (see `pytest.ini`).
- Hub: `python3 workspace/tools/server-hub/hub.py` from `/mnt/data`.

## Environment Variables

| Name | Purpose |
| --- | --- |
| `FORA_AGENT_URL` | Fora → Forge HTTP |
| `FORA_INLINE_AGENT` | `1` = leftover in-process ReAct inside Fora |
| `FORGE_ENGINE_URL` | Forge → engine |
| `FORGE_AGENT_PORT` | Forge listen (7201) |
| `JULIA_OPENCODE_PORT` | Engine listen (4096) |
| `OPENROUTER_API_KEY` | Engine OpenRouter auth (ox-alpha). Also in Fora settings + `~/.local/share/opencode/auth.json`. |
| `TOKENHARBOR_API_KEY` | Engine Token Harbor auth (`th-orchestra`, `gpt-6-luna`, `gpt-6-luna-fast`). |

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
