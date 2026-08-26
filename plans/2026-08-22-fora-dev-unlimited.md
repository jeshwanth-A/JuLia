# Fora Dev Unlimited — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fora **Dev** is fail-proof full power: the live agent sees every allowed tool, uses create-tools/CRUD for real, waits with IRB instead of `done`, and a god tree cannot mark successful work as blocked.

**Architecture:** Do not add a second agent loop. Keep letter path (Fora executes tools, Forge decides). Make **Ultimate** the one Dev master switch that already exists, and make it *mean* unlimited: full letter kit, Don’t Stop caps, create-tools + store, real wait, live dynamic tools. Three contracts underneath: **kit**, **wait**, **tree**. Ignore Fora publish.

**Tech Stack:** Fora harness (`harness/fora`), Forge letter runtime (`agent/forge/runtime`), existing Ultimate flag (`plugin.tools.ultimate_access`), host letter `ask_human` / `human_answered` (already in the contract, unused live).

## Global Constraints

- **Dev only.** Do not design publish/Fora-public behavior. Leave the existing Ultimate publish-block in `ultimate_access.py` untouched.
- **No new loop.** Letter path stays (`FORA_INLINE_AGENT=0`). Do not revive leftover ReAct to “get create_tools.”
- **One master switch:** Settings **Ultimate** = unlimited Dev. When it is on, kit/wait/tree/Don’t Stop/create-tools/store are on. No extra “Unlimited” flag.
- **Full power is default-on for Dev** (Jashu’s live settings already have Ultimate + Don’t Stop + create_tools). The work is making those flags *do what they say*.
- **Retry stays.** Retry is control. Wait is not retry. `done` means the turn is over.
- **No sudo, no VM, no week daemon.** Out of scope.
- **Live proof is the acceptance bar.** Re-run the prompt battery at the end; unit tests are not enough.
- **Do not dig a new letter protocol.** Only emit the `ask_human` kind that already exists.

---

## Read this first (why these tasks)

Live probes (2026-08-22, Fora Dev + Forge + engine + CLIProxy):

| What | Result |
|---|---|
| File write/read + follow-up edit | Works |
| Item create + update | Works |
| Fail script then recover | Works |
| God + Grok on G0, Gemini child | Works |
| Register tool when it is **on the kit** | Works, including retry after bad args |
| Register tool on the **default 20-kit** | Model says the tool does not exist; fakes it with `run_script` |
| `#tool` / `selected_tool_ids` | Dead on letter path |
| “Wait for my answer” + IRB on | Chat question + **`done`**. No IRB |
| Next message `"files"` | New turn; decision lost |
| List items | Scrapes disk with `run_script`; never calls `list_items_v2` |
| God + Gemini on G0 | Child created the item, then G0 HTTP 400 model-turn; turn **blocked** |

78 tools exist. Letter kit is 20. Forge **always** appends `done` when there are no more `run_tool`s (`decide.py` ~486–492). That is the whole product bug.

---

## File map

| File | Responsibility |
|---|---|
| `harness/fora/host_context.py` | Letter kit: stop dropping real tools; honor Ultimate + selected ids |
| `harness/fora/system/settings/ultimate_access.py` | Ultimate materializes Don’t Stop, all capabilities, full kit |
| `harness/fora/backend/services/agent_service.py` | Build kit from project ToolManager + selected + dynamic; IRB from `ask_human` |
| `harness/fora/host_adapter.py` | Already stops on `ask_human` — keep; add tests only if hops interact |
| `harness/fora/host_irb.py` | Already maps `ask_human` → `forge_irb_v2` |
| `agent/forge/runtime/decide.py` | **Stop always-`done`.** Emit `ask_human`. Don’t `blocked` over successful child work |
| `agent/forge/runtime/activate.py` | `ask` op; prompt text; native tools on **child only**; lift 32-tool engine cap; transcript pad |
| `harness/fora/tools/runtime/tool_executor.py` | `get_item` if missing; keep `register_tool` persist |
| `harness/fora/tools/runtime/tool_registry.py` | Load **project** dynamic tools into schemas used for the letter |
| `harness/fora/frontend/.../SettingsPanels.tsx` + `QueryOptionsPanel.tsx` | Ultimate on ⇒ Don’t Stop on and locked; copy says full kit + wait |
| Tests listed per task | Unit + the live prompt battery |

---

## Task 1: Letter kit is the product

**Files:**
- Modify: `harness/fora/host_context.py` (`CORE_TOOL_NAMES`, `NOISE_TOOL_NAMES`, `compact_tool_schemas`, add `letter_tool_kit`)
- Modify: `harness/fora/backend/services/agent_service.py` (`_query_via_agent` ~3717–3750)
- Modify: `agent/forge/runtime/activate.py` (`_tools_for_engine` `rows[:32]`)
- Modify: `harness/fora/test_host_context.py`
- Add: `harness/fora/test_letter_kit.py` if the host_context file is already large
- Optional: `harness/fora/tools/runtime/tool_executor.py` — add `get_item` as a thin `context_store` read (CORE already names it; catalog does not)

**Interfaces:**
- Consumes: `get_tool_schemas(capability_selection=..., execution_mode=...)`, `ctx.selected_tool_ids`, `ctx.dont_stop` / Ultimate
- Produces: `letter_tool_kit(raw, *, selected_ids, unlimited) -> list[dict]` with `name`, `args`, `why`, `input_schema`

**Rules (lock these):**

1. When Ultimate **or** Don’t Stop **or** `create_tools` is on (Dev default: all of them), **do not cap at 20**.
2. Never drop, even if “noise”: `list_items_v2`, `register_tool`, `update_tool`, `delete_tool`, `test_tool`, `list_tools_v2`, `search_store`, `install_store_package`.
3. Still drop true chrome unless selected: `summarize_*`, v1 `list_files`/`list_items`/`list_tools` aliases, `capture_viewport`, `format_adapter`, `get_view_state`, …
4. `selected_tool_ids` **union** into the kit (this is how `#tool` becomes real on the letter path).
5. Project dynamic tools from the current `project_id` are appended.
6. `_tools_for_engine`: no `[:32]` when unlimited; send the full kit to **child** nodes.

- [ ] **Step 1: Failing tests**

```python
def test_letter_kit_keeps_create_tools_and_item_list():
    rows = letter_tool_kit(
        [
            {"name": "write_file", "description": "w"},
            {"name": "register_tool", "description": "r"},
            {"name": "test_tool", "description": "t"},
            {"name": "list_items_v2", "description": "l"},
            {"name": "summarize_files", "description": "noise"},
            {"name": "search_store", "description": "store"},
        ],
        selected_ids=[],
        unlimited=True,
    )
    names = [r["name"] for r in rows]
    assert "register_tool" in names
    assert "test_tool" in names
    assert "list_items_v2" in names
    assert "search_store" in names
    assert "summarize_files" not in names


def test_letter_kit_unions_selected_ids():
    rows = letter_tool_kit(
        [{"name": "write_file"}, {"name": "register_tool"}, {"name": "obscure_helper"}],
        selected_ids=["register_tool", "obscure_helper"],
        unlimited=False,
    )
    names = [r["name"] for r in rows]
    assert "register_tool" in names
    assert "obscure_helper" in names
```

Rewrite `test_compact_tool_schemas_drops_inventory_when_work_tools_exist` so it still drops `list_files` / `summarize_files` but **not** `list_items_v2`.

- [ ] **Step 2: Run tests, confirm fail**

```bash
cd /mnt/data/JuLia && .venv/bin/python -m pytest harness/fora/test_host_context.py -q
```

- [ ] **Step 3: Implement `letter_tool_kit` and call it from `_query_via_agent` instead of `compact_tool_schemas`.** Keep `compact_tool_schemas` as a thin wrapper for old tests or replace call sites. Pass `selected_tool_ids` from context. Pass `unlimited=resolve_dont_stop(ctx) or ultimate`.

- [ ] **Step 4: Remove or raise `_tools_for_engine` `rows[:32]` to `len(rows)` when `run["dont_stop"]` or kit size > 32.**

- [ ] **Step 5: `get_item`** — if still missing from ToolManager, add handler that loads one item by id from `context_store` (same store as `create_item`). Test: create then get.

- [ ] **Step 6: Unit tests pass + commit**

```bash
.venv/bin/python -m pytest harness/fora/test_host_context.py harness/fora/test_letter_kit.py -q
git commit -m "feat(fora): Dev letter kit keeps create-tools, item list, and selected tools"
```

**Done when:** A child turn whose context has `capability_selection` including `create_tools` advertises `register_tool` in `world.tool_schemas`. `selected_tool_ids` can add a non-CORE tool.

---

## Task 2: Wait is wait (ask_human, not done)

**Files:**
- Modify: `agent/forge/runtime/decide.py` (closing asks ~474–492)
- Modify: `agent/forge/runtime/activate.py` (`parse_activation` ops, `build_prompt`, `apply_ops`)
- Modify: `agent/forge/runtime/test_decide.py`, `agent/forge/runtime/test_activate.py`
- Modify: `harness/fora/test_host_adapter.py` / `harness/fora/test_host_context.py` (query_via_agent IRB already exists — extend)
- Prompt text in `build_prompt` / `role_work_guidance`

**Interfaces:**
- Consumes: top-node last ops, `waiting` status, mail `to=U0`
- Produces: `asks=[{kind: ask_human, title, prompt, options?}]` **without** `done`

**Rules:**

Forge today always returns `public_text` + `done` if there are no tool calls. Live wait prompt did exactly that.

1. Add activation op `ask` (aliases: `ask_human`, `question`). Fields: `text`, optional `options`.
2. If the top node’s last meaningful op is `ask`, **or** `up` to U0 whose text asks a question, **do not emit `done`.** Emit `ask_human`.
3. **Critical live case:** model sends `up` (question) **and** `done` in the same activation. **Question wins. Drop `done`.** This is prompt 5.
4. Unfinished workers: **do not `done`.** (Current `unfinished_worker_ids` branch still sends `done` — fix it.)
5. Prompt: “To wait for the user, `ask` (or `up` a question) and do not `done`. The harness will show IRB. Their reply comes back as `human_answered`.”
6. Fora side already: `host_adapter` STOP on `ask_human`; `_query_via_agent` builds canvas when `response_surface_mode==irb`; `letterHumanContext` sends `human_answered`. **Force IRB surface on when Ultimate is on** so the canvas actually renders (default composer is Simple).

- [ ] **Step 1: Failing Forge tests**

```python
def test_question_up_plus_done_becomes_ask_human():
    def complete(**kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"Keep probe_ping or delete it?"},{"op":"done"}]\n```'
        }
    ask = decide_letter(..., complete_fn=complete)
    kinds = {i["kind"] for i in ask["asks"]}
    assert "ask_human" in kinds
    assert "done" not in kinds
    assert "Keep probe_ping" in str(ask["asks"])


def test_unfinished_workers_do_not_done():
    # existing tree with a queued child; complete returns up from god
    kinds = {i["kind"] for i in ask["asks"]}
    assert "done" not in kinds
```

- [ ] **Step 2: Run, confirm fail**

```bash
.venv/bin/python -m pytest agent/forge/runtime/test_decide.py -q
```

- [ ] **Step 3: Implement decide closing policy**

Pseudocode for the close of `decide_letter` after activations:

```python
if calls:
    return run_tool asks
if err and not spoken:
    return blocked
if _top_is_asking_human(run, result):
    return ask_human (no done)
if unfinished_worker_ids(run):
    return public_text only (or more_world) — never done
if err and spoken:
    return public_text=spoken, asks=[public_text], error noted — never wipe work with blocked
return public_text + done
```

Detect asking: last ops on top include `ask`, or `up` to `U0` with `?` / wait-language, including when `done` is also present.

- [ ] **Step 4: Prompt + `ask` in `parse_activation` allowed ops**

- [ ] **Step 5: Fora — Ultimate forces `response_surface_mode=irb`** in `agentChatHelpers.ts` / `apply_ultimate_access_profile` packed world so the canvas is not flattened to Simple.

- [ ] **Step 6: Tests pass + commit**

```bash
.venv/bin/python -m pytest agent/forge/runtime/test_decide.py agent/forge/runtime/test_activate.py harness/fora/test_host_context.py harness/fora/test_host_adapter.py harness/fora/test_host_irb.py -q
git commit -m "feat(forge): wait is ask_human; never done over a question"
```

**Done when:** The wait prompt from the battery returns `status=waiting`, `irb` set, no `done`. A follow-up `"files"` is `human_answered` and continues the same `runtime_id`.

---

## Task 3: Tree does not fake-fail

**Files:**
- Modify: `agent/forge/runtime/activate.py` (`_tools_for_engine`, `_ensure_not_model_last`, `run_activations` error path)
- Modify: `agent/forge/runtime/decide.py` (error + spoken)
- Modify: `agent/forge/engine_client.py` if message roles need a trailing user for Gemini
- Tests: `agent/forge/runtime/test_activate.py`, `test_decide.py`

**Rules:**

1. Native `tools=` on engine complete: **child only**. God/parent decide with activation JSON. This matches the prompt (“god does not do file work”) and avoids Gemini function-call transcripts on G0.
2. Keep `_ensure_not_model_last`. Add a test that a second G0 pulse after child `done` has last role `user` or `tool`.
3. If G0 complete raises after a child already produced tool work / public text: **do not replace the turn with only `blocked` + HTTP 400.** Return the child’s public text, keep the item, mark G0 `error` on the node. User sees the work.
4. Dev usage note in Ultimate help: query-bar model **is** G0. Prefer Grok for god. Gemini as child is fine. This is copy, not a hard block (full power includes choosing Gemini — but then the pad + no-tools-on-god must make it survive).

- [ ] **Step 1: Failing tests**

```python
def test_god_does_not_receive_native_tools():
    seen = {}
    def complete(**kwargs):
        seen[kwargs.get("model_token") or "x"] = kwargs.get("tools")
        return {"text": '```activation\n[{"op":"create","role":"child","heading":"w"},{"op":"letter","to":"g0c0","text":"do it"}]\n```'}
    # seed god mode, child activation uses tools
    ...
    assert seen[god_model] in (None, [])


def test_engine_error_after_child_work_keeps_public_text():
    # child already mailed "created item X"; god complete raises RuntimeError("engine complete failed HTTP 400")
    ask = decide_letter(...)
    assert "created item" in ask["public_text"]
    assert not (ask["public_text"].startswith("engine complete failed") and "created item" not in ask["public_text"])
```

- [ ] **Step 2: Implement role-gated tools; decide error merge**

- [ ] **Step 3: Tests + commit**

```bash
.venv/bin/python -m pytest agent/forge/runtime/test_activate.py agent/forge/runtime/test_decide.py -q
git commit -m "fix(forge): god trees keep child work; native tools on children only"
```

**Done when:** Replay of god+Gemini cannot hide a successful `create_item`. God+Grok still greens. God complete payload has `tools` empty.

---

## Task 4: Created tools survive the next turn

**Files:**
- Modify: `harness/fora/tools/runtime/tool_registry.py` (`_load_persisted_dynamic_tools`, `get_tool_schemas`)
- Modify: `harness/fora/backend/services/agent_service.py` (letter kit includes manager schemas **after** load for this `project_id`)
- Test: `harness/fora/tests/test_final_phase10_tool_cultivation.py` or a new `harness/fora/test_dynamic_letter_kit.py`

**Rules:**

`register_tool` persists under `projects/{project_id}/dynamic_tools`. Live `/api/agent/tools` after a successful register+test did **not** list `kit_ping`. Next letter therefore cannot call it.

1. ToolManager used for a query must load that project’s dynamic tools before `get_tool_schemas`.
2. Dynamic tools are prompt-visible (`project_package`).
3. After `register_tool` in a hop, the **same** letter loop must refresh schemas on the next Forge pulse (`world.tool_schemas` updated on `tool_finished` brief). Minimum: Fora rebuilds `tool_schemas` each `make_brief` in `exchange` (today world is copied frozen). **Update `host_adapter.exchange` to refresh `world.tool_schemas` from a callback after each hop.**

- [ ] **Step 1: Failing test** — register via ToolManager, `get_tool_schemas` includes `kit_ping`; second `letter_tool_kit` includes it.

- [ ] **Step 2: Load project-scoped dynamic tools; refresh kit each hop in `exchange`**

```python
# host_adapter.exchange: optional refresh_world callable
world = dict(brief.get("world") or {})
if refresh_world:
    world = refresh_world(world)
```

- [ ] **Step 3: Tests + commit**

```bash
git commit -m "feat(fora): project dynamic tools stay on the letter kit next hop and next turn"
```

**Done when:** Prompt 8 (register + test) works **without** injecting a custom 3-tool kit. A follow-up “call kit_ping” issues `run_tool` `kit_ping`.

---

## Task 5: Ultimate means unlimited

**Files:**
- Modify: `harness/fora/system/settings/ultimate_access.py` (it currently says Ultimate does **not** own capability_selection / Don’t Stop — change that for Dev)
- Modify: `harness/fora/frontend/src/components/workspace/settings/SettingsPanels.tsx` copy
- Modify: `harness/fora/frontend/src/components/workspace/queryBar/QueryOptionsPanel.tsx` — when Ultimate on, Don’t Stop checked + disabled
- Modify: `harness/fora/frontend/src/components/workspace/chat/agentChatHelpers.ts` — Ultimate ⇒ `dont_stop`, all capabilities, `response_surface_mode=irb`
- Tests: `harness/fora/system/settings/` if present, `SettingsPanels.test.tsx`, `agentChatHelpers.test.ts`

**Materialize when Ultimate is active:**

```python
tools["permissions"] = {"*": "allow"}          # already
tools["sandbox_allow_network"] = True          # already
tools["enabled_tools"] = ["all"]               # already
tools["tool_confirmation"] = "auto"            # already
tools["capability_selection"] = [
    "use_existing_tools", "create_tools", "use_store"
]
# loop:
plugin["loop"]["dont_stop"] = True
# lift sandbox further for Dev:
tools["sandbox_timeout_seconds"] = max(..., 600)
tools["max_iterations"] = max(..., 10_000)  # don’t leave 20
```

Frontend: Ultimate title/help = “Unlimited Dev: every tool on the letter, no hop caps, IRB wait, create tools, store.” Don’t Stop checkbox follows Ultimate.

- [ ] **Step 1: Tests that `apply_ultimate_access_profile` sets `dont_stop` and `capability_selection`**

- [ ] **Step 2: Implement + UI lock**

- [ ] **Step 3: Commit**

```bash
git commit -m "feat(fora): Ultimate is unlimited Dev (kit, caps, create-tools, wait surface)"
```

**Done when:** Toggling Ultimate on is sufficient; user does not have to also tick Don’t Stop + Create Tools + IRB.

---

## Task 6: Live prompt battery (acceptance — not optional)

Run against Dev with Ultimate on. Same style as 2026-08-22 probes. All must pass.

| # | Prompt | Pass if |
|---|---|---|
| A | Write `notes/dev-probe.md` HELLO, read it back | `write_file` + `read_file` |
| B | Follow-up append WORLD | `search_replace` + `read_file` |
| C | Create item v1, update v2 | `create_item` + `update_item` |
| D | List workspace items | **`list_items_v2`** (not `run_script` scrape) |
| E | Register `kit_ping`, test it, no custom kit | `register_tool` (+ retry ok) + `test_tool`; no “not in declarations” |
| F | Follow-up: call `kit_ping` | `run_tool` `kit_ping` |
| G | “Ask items vs files, wait” | `status=waiting`, `irb` present, **no `done`** |
| H | Answer `"files"` | `human_answered`; does not forget the question |
| I | Fail script then write recovered.md | `run_script` then `write_file` |
| J | God + Grok G0, Gemini child, create item | tree create/letter/child tool/`done`; item exists |
| K | God + Gemini G0, same create | Item exists; public text is **not only** the HTTP 400; turn not a fake failure |
| L | `#register_tool` / selected ids if kit were smaller | tool is advertised |

- [ ] **Step 1: Script the battery** under `harness/fora/scripts/dev_unlimited_probe.py` (dev-bypass, one project). Exit non-zero on fail.

- [ ] **Step 2: Run it on the live stack** (Fora 8000, Forge 7201, engine 4096, CLIProxy 8317).

- [ ] **Step 3: Fix anything that fails. Re-run. Only then call the plan done.**

---

## Order and dependencies

```
Task 1 kit  ─────────────┐
Task 2 wait ─────────────┼── Task 5 Ultimate (turns them on together)
Task 3 tree ─────────────┤
Task 4 dynamic survive ──┘
                         └── Task 6 live battery
```

Tasks 1–4 can proceed in parallel after Task 1’s kit function exists (4 depends on 1 for “next turn sees kit_ping”). Task 5 is thin once 1–4 work. Task 6 is the gate.

---

## What this plan will not do

- Fora publish / end-user gating (existing Ultimate block stays)
- Week-long scheduler / Don’t Stop as a daemon
- Sudo, VM, host-root
- New letter schema
- Re-enabling `FORA_INLINE_AGENT=1`
- Redesigning IRB visual chrome (canvas mapper already exists)

---

## Self-review (spec coverage)

| Live hole | Task |
|---|---|
| 20-tool compact drops register/list/store | 1 |
| `selected_tool_ids` dead | 1 |
| Engine native tools capped at 32 | 1 |
| `get_item` named but missing | 1 |
| Wait = prose + `done` | 2 |
| `up`+`done` question | 2 |
| Unfinished workers still `done` | 2 |
| Simple surface flattens IRB | 2 + 5 |
| God+Gemini 400 wipes turn | 3 |
| God sent native tools | 3 |
| `kit_ping` gone next turn | 4 |
| Kit frozen across hops | 4 |
| Ultimate doesn’t own kit/caps/wait | 5 |
| Don’t Stop is only a cap lift | 5 + 2 |
| “Use capabilities fully” | 1+4+6 |

No placeholders. No publish workstream.
