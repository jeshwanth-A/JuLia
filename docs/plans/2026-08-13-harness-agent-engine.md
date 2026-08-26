# Three-server split — harness / agent / engine

> **Status:** trees live and are **separate** (2026-08-13). Fora / foracli / forge_test = harnesses. Forge = agent. OpenCode = engine. No `JuLia/dev`. No shared Python. HTTP letters + complete only.
>
> **Next goal:** execute this file from Task 0, in order. Do not big-bang `git mv` the repo first.
>
> **For agentic workers:** implement task-by-task. Each task has files, a test, and a stop condition. Update `JuLia/GLANCE.md` in the same pass when a task changes runtime truth.

**Goal:** Any **harness** (Fora first) can attach to any **agent** (Forge first) on any **engine** (OpenCode first). The three are separate servers. The only thing that crosses a process boundary is a payload. You can work on Forge without opening Fora.

**Date:** 2026-08-13  
**Repo:** `JuLia/` (repo name only — not a product)  
**House:** Forgefora. **App/UI:** Fora. **Agent:** Forge (not printed in Fora UI). **Builder view:** Dev.

---

## 0. The question — are they three servers?

**Yes.** End state:

| Server | Process | Owns | Does not own |
|---|---|---|---|
| **Harness** (Fora) | Fora API + Fora web | User, UI, context, tool execution, starting the other two | LLM calls, agent loop |
| **Agent** (Forge) | Forge HTTP/WS | Runtime id, orchestration, letters, engine client | Disk of the project, Fora UI |
| **Engine** | OpenCode (or a later engine) | Models, credentials, `POST /provider/chat` | Fora, tools, Forge graph |

**Context-to-server is the whole game.** No shared memory. No `import` across the three. Kill one; the others only see a down health check.

Two payload languages (do not collapse them):

```
Human
  │
Fora (harness)     ← user node. Owns context. Executes tools. Shows IRB.
  │  host_letter_v1
  ▼
Forge (agent)      ← runtime only. Mints runtime_id. Asks. Completes via engine.
  │  complete_v1  (today: POST /provider/chat)
  ▼
engine             ← tokens in, tokens out. Fora never calls this.
```

Fora **wraps** engine onto the agent (starts engine, starts agent, passes `ENGINE_URL`). Fora **never** sends prompts to engine.

A new harness points at **one** thing: the agent URL. The agent already knows its engine.

---

## 1. Goals and non-goals

### Goals

1. Top-level folders `harness/`, `agent/`, `engine/` so a later harness/agent/engine is a new subfolder + manifest.
2. Three listen ports. Supervisor in Dev can **select** agent + engine and **start both**.
3. Fora UI never says **Forge**. Builder tab says **Dev**. User talks to **Fora**.
4. Host letter is the Fora↔Forge language. Engine complete is the Forge↔engine language.
5. After Task 3, Forge is a startable server you can run and test **without** the Fora UI.

### Non-goals (this plan)

- New consumer app named Forge.
- Moving `node_modules/`, `user/`, `dynamic_tools/`, `system/packages/available/`.
- Rewriting OpenCode internals.
- Marketplace / Stripe / auth redesign.
- Making OpenCode's own agent loop a second Forge (engine = complete-only).
- Changing internal ids: `dev`/`publish`, `forge_runtime_mode` cookie, `X-Forge-Runtime-Mode`, `forge-dev.db`.

### Alternatives rejected

| Alternative | Why not |
|---|---|
| Library import (`from forge import Agent`) inside Fora | Cannot swap agent. Cannot run Forge alone. |
| Fora → engine directly (today's `/api/runtime/opencode` + `OpenCodeProvider`) | Skips the agent. Locks Fora to one engine. |
| One process, three folders only | Folders without processes are a rename. You cannot attach a second harness. |
| Shared DB between the three | Breaks "any on any". |

---

## 2. Naming (lock)

| Word | Meaning | Who sees it |
|---|---|---|
| **Fora** | The harness / app. User talks to Fora. | UI, product |
| **Dev** | Builder runtime view (`dev`). Was labeled "Forge" on 2026-08-09. | Fora chrome |
| **Fora** (publish tab) | Publish runtime view (`publish`). Unchanged. | Fora chrome |
| **Forge** | The agent implementation under `agent/forge`. | Code, Dev stack picker, logs. **Not** Fora chat chrome. |
| **engine** | Provider server. First instance: `engine/opencode`. | Dev picker, ops |
| **JuLia** | Repo that contains the three folders. | You + agents |
| **Forgefora** | House / site. Unchanged. | Site, About |

Identity prompt in the **agent** may still say it is Forge when talking to a model. The **user** never reads that word in Fora chrome, composer, or assistant byline. Assistant byline = **Fora**.

---

## 3. Target tree

```text
JuLia/
  harness/
    README.md
    registry discovery = each */MANIFEST.json
    fora/                         # first harness
      MANIFEST.json
      frontend/                   # from dev/frontend
      backend/                    # from dev/backend (host + tools + persist)
      tools/                      # from tools/
      apps/desktop/               # Electron starts Fora, which starts agent+engine
      supervisor/                 # start/stop/select agent+engine
  agent/
    forge/                        # first agent
      MANIFEST.json
      contract/                   # host_letter_v1 (canonical)
      server/                     # HTTP listen
      runtime/                    # from agents/ + hierarchy + turn loop
      engine_client/              # only talks to ENGINE_URL
  engine/
    opencode/                     # first engine (today's dev/engine)
      MANIFEST.json
      …                           # bun serve.ts, /global/health, /provider/chat
```

Add another of any kind by adding a folder + `MANIFEST.json`. Do not fork Fora into a second product to do that.

Until code moves, **create these folders and manifests first** (Task 0). Keep running from `dev/` via shims.

---

## 4. Three servers, designed separately

### 4.1 Engine (`engine/opencode`) — complete-only

**Job:** list models, hold provider auth, run one completion.

**Already exists.** Do not rewrite. Treat as the engine instance.

| Item | Today (keep) |
|---|---|
| Listen | `JULIA_OPENCODE_PORT` default **4096** (`dev/engine/serve.ts`) |
| Health | `GET /global/health` |
| Catalog | `GET /provider` and `/config/providers` (`dev/engine/src/server/routes/provider.ts`) |
| Complete | `POST /provider/chat` |
| Auth | engine `auth.json` (stay on engine) |
| Start | `cd dev/engine && bun run serve.ts` (later `engine/opencode`) |

**Request (already implemented):**

```json
{
  "providerID": "openai",
  "modelID": "gpt-5",
  "messages": [{"role": "user", "content": "…"}],
  "timeoutSeconds": 60,
  "sessionID": "optional"
}
```

**Response:** `{ "text", "providerID", "modelID", "finishReason?", "usage?" }`

**Rules**

- Engine does not execute Fora tools.
- Engine does not know Fora exists.
- Do **not** use OpenCode's session/agent loop as Forge. Complete only.
- Direct Python providers in `agents/providers/` (`openai`, `nvidia`, `cp`, `gb`, …) are a **compatibility engine inside Forge** until they move behind this server or a second `engine/*`. Task 4 may keep them behind Forge's engine client as `legacy-local` so chat does not die. They are not Fora's business.

**Health contract every engine must implement** (so a later engine swaps):

- `GET {url}/health` or `/global/health` → 200
- `POST {url}/provider/chat` with the body above → `{ text, providerID, modelID }`
- `GET {url}/provider` → catalog (or a thin adapter in Forge maps a different catalog)

### 4.2 Agent (`agent/forge`) — runtime, not context

**Job:** read a host letter, mint/load `runtime_id`, decide, write asks. Call engine for tokens.

**Does not store Fora's world.** Next letter must carry context again. Forge may keep **ephemeral runtime** keyed by `runtime_id` (nodes, who waits, last engine messages for this run). Drop it on `done` or TTL (default 24h).

**Listen:** `FORGE_AGENT_PORT` default **7201**  
**Bind:** `127.0.0.1`  
**Env:** `FORGE_ENGINE_URL` (set by Fora supervisor; default `http://127.0.0.1:4096`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | `{ ok, id: "forge", engine: { url, ok } }` |
| GET | `/v1/models` | Proxy/normalize engine catalog. Fora calls **this**, not engine. |
| POST | `/v1/letter` | Host letter in → host letter out (one event) |
| POST | `/v1/engine/bind` | Optional live wrap: `{ "engine_url": "http://127.0.0.1:4096" }` (also set at start) |

**Runtime id**

- First brief has `runtime_id: null`. Forge writes `rt_<hex>` on the first ask.
- Every later brief **must** echo that id. Forge loads that runtime and applies `latest`.
- New user process → new id. Same god/parent run, many tool/IRB trips → same id.

**What lives in Forge (move later, call now)**

| Current path | Role in Forge |
|---|---|
| `agents/implementations/react/` | Decide loop (child) |
| `agents/runtime/` | Adapter manager (becomes internal) |
| `agents/providers/` | Engine client + legacy-local transports |
| `system/kernel/turn_orchestrator.py` | Decide / finish gates (strip Fora persist) |
| `system/kernel/turn_kernel.py` | Ephemeral turn, not Fora DB |
| `system/contracts/hierarchy_agent_v1.py` | child / parent / god physics |
| `dev/backend/services/hierarchy_agent_service.py` | Mailroom |
| `dev/backend/services/multi_agent_service.py` | Parent wrapper |
| `dev/backend/services/super_multi_agent_service.py` | God wrapper |
| `extra/docs/forgeagenting.md` | Doctrine: models decide, runtime routes |

**What does *not* live in Forge**

`tools/`, files API, SQLite projects, Next.js, IRB React components, marketplace, `OpenCodeProvider.tsx`.

### 4.3 Harness (`harness/fora`) — user node

**Job:** pack context, show UI, execute tools, persist, **start** the chosen agent + engine.

**Listen (unchanged):** web **3000**, API **8000**.

**Fora never calls engine HTTP.** Cut list is in §8.

**Fora always talks to the selected agent:**

- `POST {agent}/v1/letter`
- `GET {agent}/v1/models`
- `GET {agent}/health`

**Owns**

| Current path | Role |
|---|---|
| `dev/frontend/` | UI (no Forge word) |
| `dev/backend/` minus hierarchy/agent-loop brains | Host API, persist, auth |
| `tools/` | Execute `run_tool` asks |
| `system/storage/` | Fora context store |
| `system/contracts/forge_irb_v2.py` | How Fora *renders* ask_human (schema can stay named) |
| `apps/desktop/main.js` | Spawn Fora; Fora supervisor spawns agent+engine |

**Letter 1 every time:** who I am, what is underway, world, latest event. If Forge asked `run_tool`, the next letter's `latest.kind` is `tool_finished`. If `ask_human`, wait; then `human_answered`.

---

## 5. Wire: `host_letter_v1`

Canonical implementation: `agent/forge/contract/host_letter_v1.py`.  
Fora imports that file (or a vendored copy of the same schema id). Do not invent a second schema.

### 5.1 Brief — Fora → Forge

```json
{
  "schema": "host_letter_v1",
  "direction": "brief",
  "from": { "kind": "harness", "id": "fora" },
  "to": { "kind": "agent", "id": "forge" },
  "runtime_id": null,
  "who": {
    "user_id": "local-owner",
    "project_id": "…",
    "session_id": "…"
  },
  "underway": {
    "process": "chat_turn",
    "mode": "child"
  },
  "world": {
    "user_text": "fix the login",
    "model_token": "openai/gpt-5",
    "tool_schemas": [],
    "capability_selection": ["use_existing_tools"],
    "memory": "",
    "files": [],
    "attachments": []
  },
  "latest": {
    "kind": "user_said",
    "body": { "text": "fix the login" }
  }
}
```

`underway.mode`: `child` | `parent` | `god` (aliases: `single_agent`→child, `multi_agent`→parent, `super_multi_agent`→god). Same physics as `system/contracts/hierarchy_agent_v1.py`.

`latest.kind`: `user_said` | `tool_finished` | `human_answered` | `you_may_continue`

`tool_finished.body`: `{ "call_id", "name", "ok", "output" }`  
`human_answered.body`: `{ "irb" }` (existing `forge_irb_v2` canvas)

### 5.2 Ask — Forge → Fora

```json
{
  "schema": "host_letter_v1",
  "direction": "ask",
  "from": { "kind": "agent", "id": "forge" },
  "to": { "kind": "harness", "id": "fora" },
  "runtime_id": "rt_ab12",
  "runtime": {
    "status": "running",
    "mode": "god",
    "nodes": []
  },
  "asks": [
    { "kind": "run_tool", "call_id": "c1", "name": "read_file", "args": { "path": "a.py" } }
  ],
  "public_text": "",
  "error": null
}
```

Allowed `asks[].kind`:

| kind | Fora does |
|---|---|
| `run_tool` | `ToolManager` / `AgentService.run_tool` under current policy |
| `more_world` | Attach requested file/memory into next brief.world |
| `ask_human` | Render IRB; do not reply until submit |
| `public_text` | Show in transcript as Fora |
| `done` | Finish process; keep `runtime_id` only for history |
| `blocked` | Surface error; wait for a new user_said or stop |

Forge **must not** ask Fora to call the model.

One HTTP `POST /v1/letter` = one brief in, one ask letter out. Streaming tokens later = SSE on the same route; not required for Task 3.

### 5.3 Python contract (ship this; tests call these functions)

File: `agent/forge/contract/host_letter_v1.py`

```python
SCHEMA = "host_letter_v1"
ASK_KINDS = frozenset({"run_tool", "more_world", "ask_human", "public_text", "done", "blocked"})
LATEST_KINDS = frozenset({"user_said", "tool_finished", "human_answered", "you_may_continue"})
MODES = frozenset({"child", "parent", "god"})

def mint_runtime_id() -> str: ...
def parse_letter(payload: dict) -> dict: ...          # raises ValueError
def make_brief(*, harness_id, agent_id, runtime_id, who, underway, world, latest) -> dict: ...
def make_ask(*, agent_id, harness_id, runtime_id, asks, runtime=None, public_text="", error=None) -> dict: ...
def normalize_mode(value: str) -> str: ...            # aliases → child|parent|god
```

`parse_letter` rejects wrong `schema`, unknown `direction`, unknown `latest.kind` / `asks[].kind`, and an ask letter with empty `runtime_id`.

---

## 6. Manifests and Dev picker (wrap engine onto agent)

### 6.1 Manifest shape

`agent/forge/MANIFEST.json`

```json
{
  "id": "forge",
  "kind": "agent",
  "title": "Forge",
  "version": "0.1.0",
  "start": {
    "cwd": "agent/forge",
    "command": ["python", "-m", "forge_server"],
    "port_env": "FORGE_AGENT_PORT",
    "default_port": 7201,
    "health": "/health"
  },
  "needs_engine": true
}
```

`engine/opencode/MANIFEST.json`

```json
{
  "id": "opencode",
  "kind": "engine",
  "title": "OpenCode",
  "version": "0.1.0",
  "start": {
    "cwd": "dev/engine",
    "command": ["bun", "run", "serve.ts"],
    "port_env": "JULIA_OPENCODE_PORT",
    "default_port": 4096,
    "health": "/global/health"
  }
}
```

After the engine move, `cwd` becomes `engine/opencode`. Until then the manifest **points at the live path**.

`harness/fora/MANIFEST.json`

```json
{
  "id": "fora",
  "kind": "harness",
  "title": "Fora",
  "version": "0.1.0",
  "start": {
    "cwd": ".",
    "command": ["python", "dev/scripts/dev.py", "dev"],
    "default_ports": { "web": 3000, "api": 8000 }
  }
}
```

Discovery: any immediate child of `harness/`, `agent/`, `engine/` that contains `MANIFEST.json`.

### 6.2 Supervisor (Fora, not Forge)

New: `harness/fora/supervisor/stack.py` (can live at `dev/backend/services/stack_supervisor.py` until the folder move).

```
select(agent_id, engine_id)
  → persist in Fora settings (not Forge)
  → start engine if needs_engine
  → wait health
  → start agent with FORGE_ENGINE_URL=engine_url  (the wrap)
  → wait agent health
  → Fora thereafter only uses agent_url
```

API (Fora, Dev only):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/dev/stack` | `{ agents, engines, selected, statuses }` |
| POST | `/api/dev/stack` | `{ agent_id, engine_id }` → select + start |
| POST | `/api/dev/stack/stop` | stop agent (engine optional; leave up if shared) |

Gate: only when runtime mode is `dev`. Publish does not show the picker; it uses last-selected or defaults `forge` + `opencode`.

### 6.3 UI — Dev admin / monitor

User-visible **Forge → Dev** first (Task 1). Picker second (Task 5).

Place the picker on the existing **Dev monitor** surface (`WorkspaceModeSwitcher` tab `monitor` → `MonitorPanel.tsx`). That is the Dev admin panel. Do not put it on Publish.

UI copy:

- Shell tabs: **Dev** | **Fora** | difference | monitor
- Monitor: **Agent** dropdown (ids from `agent/*/MANIFEST.json`) and **Engine** dropdown (`engine/*/MANIFEST.json`)
- Button: **Apply & start**
- Status: agent url/health, engine url/health, “Fora talks only to agent”

Also rename the right-rail tab currently labeled **Forge** (`ContextPanel.tsx` `id: "agent"`) to **Agent**. That tab can deep-link the same stack status; the start controls stay on Monitor.

Difference tab title today: `"What Fora includes vs Forge"` → `"What Fora includes vs Dev"`.

---

## 7. UI rename inventory (Fora must not say Forge)

Change **user-visible strings only**. Keep identifiers.

| File | Today | Target |
|---|---|---|
| `dev/frontend/src/lib/forgeRuntimeMode.ts` | `{ value: "dev", label: "Forge" }`; fallback `"Forge"` | `"Dev"` |
| `dev/frontend/src/components/workspace/WorkspaceModeSwitcher.tsx` | tab `label: "Forge"`; title `vs Forge` | `Dev` / `vs Dev` |
| `dev/frontend/src/components/workspace/MonitorPanel.tsx` | `mode === "dev" ? "Forge"` (3 places) | `"Dev"` |
| `dev/frontend/src/lib/forgeConfig.ts` | `FORGE_PRODUCT_NAME` / `FORGE_ASSISTANT_NAME` = `"Forge"` | `"Fora"` |
| `dev/frontend/src/lib/juliaRuntime.ts` | `JULIA_RUNTIME_COPY` “Forge runtime…” | “Agent runtime…” / Fora wording (never “Forge”) |
| `dev/frontend/src/components/workspace/ContextPanel.tsx` | `{ id: "agent", label: "Forge" }` | `"Agent"` |
| `dev/frontend/src/components/workspace/chat/MessageStream.tsx` | `productName: "Forge"` | `"Fora"` |
| `dev/frontend/src/components/workspace/chat/useAgentChatController.ts` | `productName: "Forge"` | `"Fora"` |
| `dev/frontend/src/components/workspace/chat/agentChatHelpers.ts` | default `"Forge"` | `"Fora"` |
| `dev/frontend/src/lib/workspaceAppearance.ts` | `label: "Forge"` | `"Dev"` or `"Fora"` (appearance name — use `"Dev"` if it is the builder theme) |
| `dev/frontend/src/app/(auth)/signup/page.tsx` | brand `Forge` | `Fora` |
| `dev/frontend/src/app/(auth)/auth/callback/page.tsx` | `aria-label="Forge"` | `Fora` |
| `dev/frontend/src/components/admin/AdminAppShell.tsx` | `title="Forge Admin"` | `"Dev Admin"` |
| `system/kernel/turn_orchestrator.py` | `"I'm Forge…"` / `"Hi. I'm Forge."` | Fora-facing: `"I'm Fora."` (model identity can mention it works with Fora; do not print Forge to the user) |
| `agents/implementations/react/react_loop.py` | `"I'm Forge, the intelligence…"` | same as above |
| `dev/backend/forge_config.py` | `FORGE_ASSISTANT_NAME = "Forge"` | `"Fora"` |

Tests that assert the word Forge in **visible** copy must flip (examples):

- `dev/frontend/src/lib/juliaRuntime.test.ts`
- `dev/frontend/src/components/workspace/chat/agentChatHelpers.test.ts`
- `dev/tests/test_phase1_visibility_firewall.py`
- `dev/tests/test_phase3_turn_intent_kernel.py`

Do **not** rename: cookies, headers, `forge_irb_v2`, Python class names, `GET /api/agent/loops` ids, until a later cleanup PR.

`GET /api/agent/loops` today lists Forge / OpenCode / Grok Build **inside one process**. After Task 5 the Dev picker replaces that as the way to choose an **agent process**. Keep the old loops endpoint until Forge-as-server is default; then map `opencode` / `grok_build` to future `agent/*` or drop them. Do not teach Fora to call engine because the OpenCode loop used to.

---

## 8. Current coupling to cut (Fora → engine)

These are the leaks. Each must become Fora → Forge or disappear.

| Leak | File | Cut |
|---|---|---|
| Frontend engine SDK | `dev/frontend/src/hooks/OpenCodeProvider.tsx` | Models/catalog via `GET {agent}/v1/models` (Fora API proxy to agent). No `/api/runtime/opencode/*` from the browser for chat. |
| Backend engine proxy | `dev/backend/routers/opencode_runtime.py` | Stop using for chat/models. May remain briefly for engine **auth** if auth UI stays in Fora — better: agent exposes `POST /v1/providers/auth` and Fora only shows forms. Task 6. |
| Autostart engine from API | `dev/backend/main.py` `startup_autostart_opencode` | Supervisor starts engine, not random API boot. |
| `NEXT_PUBLIC_OPENCODE_URL` | `dev/scripts/dev.py`, compose, Electron | Remove from frontend env. Frontend only knows Fora API. |
| `EngineProvider` called from ReAct inside Fora process | `agents/providers/engine_provider.py` | Moves with Forge server; Fora does not import it. |
| docker-compose `web` depends_on `engine` | `docker-compose.yml` | `web` → `api` (Fora); `api`/supervisor → `agent`; `agent` → `engine`. |
| Electron comment “3 services, engine via backend” | `apps/desktop/main.js` | Four processes: web, Fora API, agent, engine. Fora supervisor owns the last two. |

CLIProxy `127.0.0.1:8317` stays an **engine backend**, not a fourth product server.

---

## 9. Move map (do this last)

Do **not** move until Tasks 0–6 work in place.

| From | To |
|---|---|
| `dev/engine/` | `engine/opencode/` (source only; reinstall bun deps) |
| `agents/` | `agent/forge/runtime/agents/` |
| `system/kernel/turn_*.py`, `model_router.py`, `capability_resolver.py`, hierarchy services | `agent/forge/runtime/` |
| `system/contracts/hierarchy_agent_v1.py`, `multi_agent_run_graph_v1.py`, `super_multi_agent_run_graph_v1.py` | `agent/forge/contract/` |
| `dev/frontend/` | `harness/fora/frontend/` |
| `dev/backend/` (host routers/services) | `harness/fora/backend/` |
| `tools/` | `harness/fora/tools/` |
| `apps/desktop/` | `harness/fora/apps/desktop/` |
| `system/storage/`, files/visions contracts | stay with Fora |

Keep at repo root: `Makefile`, `extra/`, `GLANCE.md`, `AGENTS.md`, compose files (paths updated).

Shims during move: `dev/engine` → symlink `../engine/opencode` so old `dev.py` still works one PR.

---

## 10. Ports and env

| Process | Default | Env |
|---|---|---|
| Fora web | 3000 | `FORGE_FRONTEND_PORT` / `JULIA_FRONTEND_PORT` (keep names) |
| Fora API | 8000 | `FORGE_BACKEND_PORT` / `JULIA_BACKEND_PORT` |
| **Forge agent** | **7201** | `FORGE_AGENT_PORT` |
| Engine | 4096 | `JULIA_OPENCODE_PORT` / `FORGE_ENGINE_PORT` |
| Agent → engine | — | `FORGE_ENGINE_URL=http://127.0.0.1:4096` |
| Fora → agent | — | `FORA_AGENT_URL=http://127.0.0.1:7201` |

Hub stacks that already shift 3000/8000/4096 must also shift 7201 (publish example +10 on engine already; use **7211** next to 4106, **7221** next to 4116).

---

## 11. Execution tasks

Do in order. Do not skip to folder move.

### Task 0: Three folders + manifests + letter contract

**Creates**

- `harness/README.md`, `harness/fora/MANIFEST.json`
- `agent/README.md`, `agent/forge/MANIFEST.json`
- `engine/README.md`, `engine/opencode/MANIFEST.json` (`start.cwd` = `dev/engine` until move)
- `agent/forge/contract/__init__.py`
- `agent/forge/contract/host_letter_v1.py` (full parse/make/mint/normalize_mode)
- `agent/forge/contract/test_host_letter_v1.py`
- `harness/fora/supervisor/discover.py` — list manifests by kind
- `harness/fora/supervisor/test_discover.py`

**`discover.py` must**

- Walk `JuLia/{harness,agent,engine}/*/MANIFEST.json`
- Ignore folders without a valid `kind`
- Return `{ "agents": [...], "engines": [...], "harnesses": [...] }`

**Test (real functions, not hardcoded expected catalogs):**

```python
# agent/forge/contract/test_host_letter_v1.py
from agent.forge.contract.host_letter_v1 import (
    mint_runtime_id, parse_letter, make_brief, make_ask, normalize_mode,
)

def test_mint_runtime_id_is_prefixed_and_unique():
    a, b = mint_runtime_id(), mint_runtime_id()
    assert a.startswith("rt_") and b.startswith("rt_") and a != b

def test_first_brief_may_omit_runtime_id():
    letter = make_brief(
        harness_id="fora", agent_id="forge", runtime_id=None,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "single_agent"},
        world={"user_text": "hi"},
        latest={"kind": "user_said", "body": {"text": "hi"}},
    )
    parsed = parse_letter(letter)
    assert parsed["runtime_id"] is None
    assert parsed["underway"]["mode"] == "child"

def test_ask_requires_runtime_id():
    try:
        parse_letter(make_ask(
            agent_id="forge", harness_id="fora", runtime_id="",
            asks=[{"kind": "done"}],
        ))
    except ValueError:
        return
    raise AssertionError("empty runtime_id must fail")

def test_round_trip_tool_event():
    rid = mint_runtime_id()
    ask = parse_letter(make_ask(
        agent_id="forge", harness_id="fora", runtime_id=rid,
        asks=[{"kind": "run_tool", "call_id": "c1", "name": "read_file", "args": {"path": "a.py"}}],
    ))
    brief = parse_letter(make_brief(
        harness_id="fora", agent_id="forge", runtime_id=rid,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "child"},
        world={},
        latest={"kind": "tool_finished", "body": {"call_id": "c1", "name": "read_file", "ok": True, "output": "ok"}},
    ))
    assert brief["runtime_id"] == ask["runtime_id"] == rid
```

```python
# harness/fora/supervisor/test_discover.py
from pathlib import Path
from harness.fora.supervisor.discover import discover_stack

def test_discovers_shipped_forge_and_opencode():
    root = Path(__file__).resolve().parents[3]  # JuLia
    found = discover_stack(root)
    ids = {a["id"] for a in found["agents"]}
    eids = {e["id"] for e in found["engines"]}
    assert "forge" in ids
    assert "opencode" in eids
    forge = next(a for a in found["agents"] if a["id"] == "forge")
    assert forge["needs_engine"] is True
```

**Run**

```bash
cd /mnt/data/JuLia
python -m pytest agent/forge/contract/test_host_letter_v1.py harness/fora/supervisor/test_discover.py -q
```

**Stop:** tests pass; three top-level folders exist; existing `python dev/scripts/dev.py doctor` still works.

**PYTHONPATH:** add JuLia root so `agent.forge` and `harness.fora` import. Put a one-liner in `dev/backend` path or `pytest.ini` `pythonpath = .`.

---

### Task 1: Fora UI — Forge wording → Dev / Fora

Apply the inventory in §7. No architecture change.

**Tests**

```bash
cd /mnt/data/JuLia/dev/frontend
npx vitest run src/lib/forgeRuntimeMode.test.ts src/components/workspace/WorkspaceModeSwitcher.test.tsx src/lib/juliaRuntime.test.ts --pool=threads
```

Add/adjust an assertion that the **dev** option label is `Dev`, not `Forge`:

```ts
// in forgeRuntimeMode.test.ts
import { FORGE_RUNTIME_MODE_OPTIONS, getForgeRuntimeModeLabel } from "./forgeRuntimeMode";

it("labels the builder view Dev, not Forge", () => {
  expect(FORGE_RUNTIME_MODE_OPTIONS.find((o) => o.value === "dev")?.label).toBe("Dev");
  expect(getForgeRuntimeModeLabel("dev")).toBe("Dev");
});
```

Grep gate (must be zero user-facing leftovers in chrome):

```bash
rg -n 'label: "Forge"|'Forge runtime' src/lib/forgeRuntimeMode.ts src/components/workspace/WorkspaceModeSwitcher.tsx src/components/workspace/MonitorPanel.tsx src/components/workspace/ContextPanel.tsx
```

**Stop:** Dev tab says Dev. Publish still says Fora. Chat product name Fora. Internal `dev`/`publish` ids unchanged.

---

### Task 2: Forge server skeleton (no full brain yet)

**Creates** `agent/forge/forge_server.py` — stdlib or FastAPI, listen 7201.

- `GET /health` → `{ "ok": true, "id": "forge", "engine": { "url": env, "ok": <probe /global/health or /health> } }`
- `POST /v1/engine/bind` stores engine url in process memory
- `POST /v1/letter` — **echo runtime**: if brief has no id, mint; return ask `{ kind: "public_text", text: "pong" }` + `{ kind: "done" }` using `make_ask` / `parse_letter` only
- `GET /v1/models` — if engine up, GET `{engine}/provider` (or `/config/providers`); if down, `{ "models": [], "error": "engine_unavailable" }` (do not crash)

**Test** `agent/forge/test_forge_server.py` must start the real `forge_server` app (TestClient or subprocess) and POST a real brief:

```python
def test_letter_mints_runtime_and_does_not_need_fora(client):
    body = make_brief(..., runtime_id=None, latest={"kind": "user_said", "body": {"text": "hi"}})
    r = client.post("/v1/letter", json=body)
    assert r.status_code == 200
    ask = parse_letter(r.json())
    assert ask["runtime_id"].startswith("rt_")
    kinds = {a["kind"] for a in ask["asks"]}
    assert "done" in kinds or "public_text" in kinds
```

This is the “work on Forge separately” gate: **no Fora import**.

**Stop:** `python -m pytest agent/forge/test_forge_server.py -q` passes with Fora not imported (`grep forge_server.py` has no `dev.backend` / `harness.fora`).

---

### Task 3: Runtime store + event loop (still no tools)

In Forge only:

- `agent/forge/runtime/run_store.py` — dict `[runtime_id] → { mode, nodes, status, created_at }`
- `POST /v1/letter` loads/creates run, appends `latest`, if `latest.kind == user_said` and text is non-empty, ask `public_text` + `done` (still stub brain)
- Second letter with same id finds the same run (`test_second_brief_same_runtime`)

**Stop:** two-letter test passes; unknown `runtime_id` from Fora on a follow-up creates a **new** run only when `latest.kind == user_said`; a `tool_finished` for unknown id returns `blocked`.

---

### Task 4: Wire real Forge decide (in-process brain behind the server)

Move **calls**, not files yet:

- `POST /v1/letter` with `user_said` / `tool_finished` / `human_answered` invokes existing ReAct + hierarchy **without** Fora `ToolManager`.
- When the brain wants a tool, **do not execute**. Emit `run_tool` ask. Wait for next brief.
- When the brain wants IRB, emit `ask_human`.
- Completions go to `FORGE_ENGINE_URL` via existing `EngineProvider` (copy or import from `agents/providers/engine_provider.py`). If engine down and a legacy-local provider is configured in Forge env, Forge may use it. Fora still does not know.

Adapter: a thin `HostToolGateway` that records intended calls instead of `tools/runtime/tool_manager.py`.

**Test:** mock engine `POST /provider/chat` to return a `TOOL_CALLS` / native tool payload for `read_file`. Assert the HTTP ask letter contains `run_tool` / `read_file` and **no file was read**.

**Stop:** Forge server + fake engine, no Fora, produces a `run_tool` ask.

---

### Task 5: Fora host adapter + Dev stack picker

**Fora**

- Settings persist `selected_agent_id`, `selected_engine_id`, `agent_url`.
- `GET/POST /api/dev/stack` as §6.2. Dev only.
- Supervisor starts engine then agent with `FORGE_ENGINE_URL`.
- Chat path: `AgentService.query` builds `make_brief` from existing `forge_captured_turn_context_v1` + tool schemas, `POST`s to `FORA_AGENT_URL/v1/letter`, fulfills asks (`run_tool` via current ToolManager, `ask_human` via current IRB).
- Keep old in-process ReAct behind a flag `FORA_INLINE_AGENT=1` for one PR so a failure can roll back.

**UI:** Monitor panel picker. Defaults `forge` + `opencode`. Apply & start.

**Tests**

- `dev/tests/test_stack_supervisor.py`: discover + bind env (tmpdir manifests).
- `dev/tests/test_host_adapter_letter.py`: given a stub agent that returns one `run_tool`, Fora adapter executes the real `parse_letter` path and sends `tool_finished`.
- Frontend: Monitor shows Agent + Engine labels; no “Forge” tab label.

**Stop:** `python dev/scripts/dev.py dev` can start Fora; choosing Forge+OpenCode starts 4096 and 7201; a send that needs a tool goes letter → tool → letter. Publish has no picker.

---

### Task 6: Cut Fora → engine for models/chat

- Models rail uses `GET /api/agent/models` → Forge `/v1/models`.
- Browser stops calling `/api/runtime/opencode/provider` for the chat catalog.
- `NEXT_PUBLIC_OPENCODE_URL` unused by frontend chat.
- Provider connect UI may still proxy auth through Fora → Forge → engine (not Fora → engine). If that is too large, hide connect in Dev until Forge exposes auth routes; do not leave a secret Fora→engine chat path.

**Stop:** grep frontend `src/` for `runtime/opencode` in chat/model hooks is zero (auth-only files listed in the PR if any remain).

---

### Task 7: Physical move + compose/Electron

`git mv` per §9. Update `dev/scripts/dev.py` paths, Dockerfiles, `apps/desktop/main.js` (spawn Fora supervisor, not engine directly). Symlink `dev/engine` → `engine/opencode` for one release.

**Stop:** `python dev/scripts/dev.py doctor` and focused agent/host tests pass from new paths.

---

### Task 8: Docs in the same pass

- `JuLia/GLANCE.md` — layer stack is three servers; UI Dev/Fora; Forge is `agent/forge`.
- `JuLia/AGENTS.md` — read GLANCE; three folders.
- `docs/mysituation.md` — already locked 2026-08-13 as **target**; mark “folders exist” only after Task 0, “servers split” only after Task 5.

---

## 12. Definition of done

1. `JuLia/harness`, `JuLia/agent`, `JuLia/engine` each have at least one instance + manifest.
2. Three processes: Fora (web+api), Forge `:7201`, engine `:4096`.
3. Fora Dev monitor can select agent + engine and start both; wrap is `FORGE_ENGINE_URL`.
4. Fora UI builder tab = **Dev**. No user-visible **Forge** in chrome, composer byline, or “who are you” (Fora).
5. A new harness can be a folder that only implements `host_letter_v1` + start picker. A new engine can be a folder that only implements health + `/provider/chat`.
6. Forge tests in `agent/forge/` pass **without** importing Fora.

---

## 13. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Big-bang `git mv` breaks imports for weeks | high | Process split first (Tasks 2–6), move last |
| Frontend still talks to engine | high | Task 6 grep gate |
| Two brains (in-process + server) | high | Flag `FORA_INLINE_AGENT`, delete after Task 5 is green |
| OpenCode agent loop used as Forge | medium | Engine complete-only in doctrine + review |
| Identity “I'm Forge” leaks to users | medium | Task 1 string inventory + tests |
| Port clashes on hub stacks | low | Document 7201 +10/+20 next to existing offsets |
| Hierarchy + ReAct both think they own the loop | medium | Task 4: one `POST /v1/letter` handler; hierarchy mail is internal to Forge |

---

## 14. Current truth (do not lie in GLANCE until tasks land)

Today (2026-08-13, before execute):

- One API process (`dev/backend`, :8000) owns tools **and** ReAct **and** hierarchy.
- Engine is already a second process (`dev/engine`, :4096).
- Frontend calls engine through `/api/runtime/opencode/*`.
- Builder tab label is **Forge** (`forgeRuntimeMode.ts`).
- `GET /api/agent/loops` lists Forge / OpenCode / Grok Build as in-process loops, not servers.

This plan is the cut. Execute from Task 0.

---

## Key decisions

1. **Three servers, two languages** — host letter vs complete. Not one mega-JSON.
2. **Folders are kinds** — `harness/fora`, `agent/forge`, `engine/opencode` so more fit beside them.
3. **Forge mints `runtime_id`** — Fora echoes it. Context stays in Fora.
4. **Fora wraps engine onto agent** — starts both, sets `FORGE_ENGINE_URL`. Never completes through engine.
5. **UI: Dev / Fora** — Forge is not a chrome word.
6. **Extract process before moving trees.**
7. **Engine = complete-only.** OpenCode session-agent is not Forge.

## PR plan (same as tasks, for review)

| PR | Title | Depends |
|---|---|---|
| 0 | Folders, manifests, `host_letter_v1` | — |
| 1 | Fora UI Dev/Fora wording | — (parallel with 0) |
| 2 | Forge server skeleton | 0 |
| 3 | Runtime id store | 2 |
| 4 | Real decide behind `/v1/letter` | 3 |
| 5 | Fora host adapter + Dev stack picker | 4, 1 |
| 6 | Cut Fora→engine chat/models | 5 |
| 7 | Physical `git mv` + compose/Electron | 6 |
| 8 | GLANCE / AGENTS / mysituation shipped-state | 0–7 as they land |
