"""Activation parse + event loop. Fake complete only."""

from __future__ import annotations

import json

from agent.forge.runtime.activate import (
    _clear_inflight,
    _record_inflight,
    _sanitize_inflight,
    _split_tool_results,
    _tool_identity_key,
    _tools_for_engine,
    apply_ops,
    build_prompt,
    op_done_flag,
    parse_activation,
    render_lns,
    run_activations,
    tree_is_quiescent,
)
from agent.forge.runtime.run_store import RunStore
from agent.forge.runtime.tree import NODE_MODEL, create_node, seed_tree


def test_parse_activation_fence_and_plain_text():
    ops = parse_activation(
        """thinking...\n```activation\n"""
        """[{"op":"create","heading":"Frontend"},"""
        """{"op":"letter","to":"n0.0","text":"Build the hero"},"""
        """{"op":"up","text":"Allocated frontend"}]\n```"""
    )
    assert [item["op"] for item in ops] == ["create", "letter", "up"]
    assert ops[0]["heading"] == "Frontend"
    fallback = parse_activation("just a reply")
    assert fallback == [{"op": "up", "text": "just a reply"}]
    nested = parse_activation(
        "```activation\n"
        '[{"op":"up","text":"save as index.html\\n\\n```html\\n<h1>Hi</h1>\\n```"}]\n'
        "```"
    )
    assert nested[0]["op"] == "up"
    assert "<h1>Hi</h1>" in nested[0]["text"]
    flagged = parse_activation(
        '```activation\n[{"op":"up","text":"Hello.","done":true}]\n```'
    )
    assert flagged[0]["op"] == "up"
    assert flagged[0]["text"] == "Hello."
    assert op_done_flag(flagged[0]) is True
    lettered = parse_activation(
        '```activation\n[{"op":"letter","to":"n0.0","text":"go","model":"cp/grok-4.6","thinking":"high"}]\n```'
    )
    assert lettered[0]["model"] == "cp/grok-4.6"
    assert lettered[0]["thinking"] == "high"


def test_multi_activation_creates_and_letters_child():
    store = RunStore()
    run = store.create("rt_test", mode="multi")
    run["nodes"] = seed_tree("multi")

    replies = [
        {
            "text": """```activation
[
  {"op":"create","heading":"Frontend"},
  {"op":"letter","to":"n0.0","text":"Build the homepage"},
  {"op":"up","text":"I made a frontend node"}
]
```"""
        },
        {
            "text": """```activation
[
  {"op":"up","text":"Homepage sketched"}
]
```"""
        },
    ]
    used_models = []

    def complete(**kwargs):
        used_models.append(kwargs.get("model_token"))
        return replies.pop(0)

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="build a website",
    )
    ids = {n["id"] for n in run["nodes"]}
    assert {"U0", "n0", "n0.0"} <= ids
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0.0"]["heading"] == "Frontend"
    assert by_id["n0.0"]["boss_id"] == "n0"
    assert "I made a frontend node" in result["public_text"]
    ups = [item["text"] for item in run["activations"] if item.get("op") == "up"]
    assert "Homepage sketched" in ups
    assert used_models and used_models[0] == NODE_MODEL

    picked = []

    def complete_pick(**kwargs):
        picked.append(kwargs.get("model_token"))
        return {"text": '```activation\n[{"op":"up","text":"ok"}]\n```'}

    store2 = RunStore()
    run2 = store2.create("rt_model", mode="single")
    run_activations(
        run2,
        engine_url="http://engine.test",
        complete_fn=complete_pick,
        start_id="n0",
        user_text="hi",
        model_token="cp/grok-4.6",
    )
    assert picked == ["cp/grok-4.6"]


def test_activation_records_token_usage_on_the_actor():
    store = RunStore()
    run = store.create("rt_tokens", mode="single")

    def complete(**_kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"ok"}]\n```',
            "usage": {"inputTokens": 120, "outputTokens": 30},
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="hi",
        model_token="cp/grok-4.6",
    )
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["n0"]["tokens"] == 150
    assert by_id["n0"]["input_tokens"] == 120
    assert by_id["n0"]["output_tokens"] == 30
    assert by_id["n0"]["usage_by_model"]["cp/grok-4.6"] == {
        "input_tokens": 120,
        "output_tokens": 30,
        "tokens": 150,
    }


def test_tool_resume_pulses():
    store = RunStore()
    run = store.create("rt_write_tokens", mode="single")
    replies = [
        {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"index.html","content":"<h1>Hi</h1>"}}]'
            ),
            "usage": {"inputTokens": 200, "outputTokens": 80},
        },
        {
            "text": '```activation\n[{"op":"up","text":"wrote it"}]\n```',
            "usage": {"inputTokens": 260, "outputTokens": 20},
        },
    ]

    def complete(**_kwargs):
        return replies.pop(0)

    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="write index.html",
        model_token="cp/grok-4.6",
    )
    assert first["tool_calls"][0]["name"] == "write_file"
    assert first["tool_calls"][0]["call_id"].startswith("n0::")
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["n0"]["tokens"] == 280

    run["last_tools"] = [
        {"call_id": first["tool_calls"][0]["call_id"], "name": "write_file", "output": "wrote", "ok": True}
    ]
    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="write index.html",
        model_token="cp/grok-4.6",
        resume=True,
    )
    assert second["tool_calls"] == []
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["n0"]["tokens"] == 560


def test_inflight_clears_tagged_row_on_stripped_result():
    run = {
        "nodes": [{"id": "n0", "role": "node", "status": "waiting"}],
        "waiting_ids": ["n0"],
        "waiting_id": "n0",
    }
    _record_inflight(run, [{"call_id": "n0::c1", "name": "read_file", "args": {"path": "a.py"}}])
    assert len(run["inflight_tools"]) == 1
    bags = _split_tool_results(
        [{"call_id": "n0::c1", "name": "read_file", "output": "ok", "ok": True}],
        "n0",
    )
    _clear_inflight(run, bags["n0"][0]["call_id"], actor="n0")
    assert run["inflight_tools"] == []


def test_inflight_clear_is_actor_scoped():
    run = {
        "nodes": [
            {"id": "n0", "role": "node", "status": "waiting"},
            {"id": "n0.0", "role": "node", "status": "waiting"},
        ],
        "waiting_ids": ["n0", "n0.0"],
        "waiting_id": "n0",
    }
    _record_inflight(
        run,
        [
            {"call_id": "n0::c1", "name": "read_file", "args": {}},
            {"call_id": "n0.0::c1", "name": "read_file", "args": {}},
        ],
    )
    _clear_inflight(run, "c1", actor="n0")
    assert [row["call_id"] for row in run["inflight_tools"]] == ["n0.0::c1"]


def test_sanitize_inflight_drops_settled_nodes():
    run = {
        "nodes": [
            {"id": "n0", "role": "node", "status": "idle"},
            {"id": "n0.0", "role": "node", "status": "waiting"},
        ],
        "waiting_ids": ["n0.0"],
        "waiting_id": "n0.0",
        "inflight_tools": [
            {"call_id": "n0::c9", "node_id": "n0", "name": "read_file", "status": "running"},
            {"call_id": "n0.0::c1", "node_id": "n0.0", "name": "read_file", "status": "running"},
        ],
    }
    _sanitize_inflight(run)
    assert [row["call_id"] for row in run["inflight_tools"]] == ["n0.0::c1"]


def test_same_tool_reemit_is_deduped_in_one_turn():
    store = RunStore()
    run = store.create("rt_dedupe", mode="single")
    pulses = {"n": 0}

    def complete(**_kwargs):
        pulses["n"] += 1
        return {"text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"a.py"}}]'}

    out = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="go",
    )
    assert len(out["tool_calls"]) == 1
    assert len(run["inflight_tools"]) == 1


def test_different_tool_args_still_pass():
    store = RunStore()
    run = store.create("rt_diff_args", mode="single")

    def complete(**_kwargs):
        return {"text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"b.py"}}]'}

    out = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="go",
    )
    assert len(out["tool_calls"]) == 1


def test_resume_clears_inflight_ledger():
    store = RunStore()
    run = store.create("rt_resume_clear", mode="single")

    def ask_tool(**_kwargs):
        return {"text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"a.py"}}]'}

    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=ask_tool,
        start_id="n0",
        user_text="go",
    )
    assert len(run["inflight_tools"]) == 1
    run["last_tools"] = [
        {
            "call_id": first["tool_calls"][0]["call_id"],
            "name": "read_file",
            "args": {"path": "a.py"},
            "output": "content",
            "ok": True,
        }
    ]

    def answer(**_kwargs):
        return {"text": '```activation\n[{"op":"up","text":"done"}]\n```'}

    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=answer,
        start_id="n0",
        user_text="go",
        resume=True,
    )
    assert run["inflight_tools"] == []
    assert second["tool_calls"] == []


def test_lns_lists_still_running_tools():
    store = RunStore()
    run = store.create("rt_lns_inflight", mode="single")
    run["nodes"] = seed_tree("single")
    _record_inflight(run, [{"call_id": "n0::c1", "name": "read_file", "args": {"path": "a.py"}}])
    lns = render_lns(run, "n0")
    assert "still running" in lns
    assert "read_file" in lns
    assert "a.py" in lns


def test_tool_identity_key_ignores_call_id_position():
    same_a = _tool_identity_key("n0", "read_file", {"path": "a.py"})
    same_b = _tool_identity_key("n0", "read_file", {"path": "a.py"})
    different = _tool_identity_key("n0", "read_file", {"path": "b.py"})
    assert same_a == same_b
    assert same_a != different


def test_orphaned_waiting_drains_on_fresh_user_turn():
    store = RunStore()
    run = store.create("rt_orphan_drain", mode="single")

    def ask_tools(**_kwargs):
        return {
            "text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"a.py"}},'
            '{"name":"list_dir","arguments":{"path":"fun"}}]'
        }

    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=ask_tools,
        start_id="n0",
        user_text="go",
    )
    assert len(first["tool_calls"]) == 2
    assert len(run["inflight_tools"]) == 2
    # Dead harness turn: no results will ever arrive. Fresh user query.
    run["last_tools"] = []
    run["latest_kind"] = "user_said"

    def answer(**_kwargs):
        return {"text": '```activation\n[{"op":"up","text":"tools died, moving on"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=answer,
        start_id="n0",
        user_text="status?",
        resume=True,
    )
    assert run["inflight_tools"] == []
    assert run["waiting_ids"] == [] and run["waiting_id"] == ""
    tools = [m for m in run["transcripts"]["n0"] if m.get("role") == "tool"]
    assert len(tools) == 2
    assert all("lost" in str(item.get("content")) for item in tools)
    # Synthetic rows reuse the model's own call ids — no fake assistant turn.
    assert {item.get("tool_call_id") for item in tools} == {"c1", "c2"}


def test_midturn_resume_does_not_poisons_running_node():
    store = RunStore()
    run = store.create("rt_midturn_safe", mode="multi")

    def ask_tool(**_kwargs):
        return {"text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"a.py"}}]'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=ask_tool,
        start_id="n0",
        user_text="go",
    )
    assert run["waiting_ids"] == ["n0"]
    # Another actor's results arrive; n0's tool still legitimately running.
    run["last_tools"] = []
    run["latest_kind"] = "tool_finished"

    def idle_answer(**_kwargs):
        return {"text": '```activation\n[{"op":"up","text":"nothing"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=idle_answer,
        start_id="n0.0",
        user_text="go",
        resume=True,
    )
    assert len(run["inflight_tools"]) == 1
    n0_msgs = run["transcripts"].get("n0", [])
    assert not [
        m for m in n0_msgs if m.get("role") == "tool" and "lost" in str(m.get("content"))
    ]


def test_up_to_user_does_not_block_quiescence():
    store = RunStore()
    run = store.create("rt_speak", mode="multi")
    run["nodes"] = seed_tree("multi")

    def complete(**_kwargs):
        return {
            "text": """```activation
[
  {"op":"create","heading":"Writer"},
  {"op":"letter","to":"n0.0","text":"Write it"},
  {"op":"up","text":"Starting the site."}
]
```"""
        }

    # first pulse creates; second is the child
    replies = [
        {
            "text": """```activation
[
  {"op":"create","heading":"Writer"},
  {"op":"letter","to":"n0.0","text":"Write it"},
  {"op":"up","text":"Starting the site."}
]
```"""
        },
        {"text": '```activation\n[{"op":"up","text":"wrote it"}]\n```'},
        {"text": '```activation\n[{"op":"up","text":"site is up"}]\n```'},
    ]

    def complete_seq(**_kwargs):
        return replies.pop(0)

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete_seq,
        start_id="n0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["status"] in {"idle", "done"}
    spoken = " ".join(
        str(item.get("text") or "")
        for item in run.get("mail") or []
        if item.get("to") == "U0"
    )
    assert "Starting the site." in spoken
    assert tree_is_quiescent(run)


def test_up_done_true_closes_top_node():
    store = RunStore()
    run = store.create("rt_done_flag", mode="multi")
    run["nodes"] = seed_tree("multi")

    def complete(**_kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"Hello.","done":true}]\n```'
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="hi fora",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["status"] in {"idle", "done"}
    spoken = " ".join(
        str(item.get("text") or "")
        for item in run.get("mail") or []
        if item.get("to") == "U0"
    )
    assert "Hello." in spoken


def test_sibling_tool_pause_keeps_other_child_queued_or_waiting():
    store = RunStore()
    run = store.create("rt_sib", mode="multi")
    run["nodes"] = seed_tree("multi")
    replies = [
        {
            "text": """```activation
[
  {"op":"create","heading":"engine"},
  {"op":"create","heading":"ui"},
  {"op":"letter","to":"n0.0","text":"Write engine.js"},
  {"op":"letter","to":"n0.1","text":"Write index.html"}
]
```"""
        },
        {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"chess/js/engine.js","content":"x"}}]'
            )
        },
        {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"chess/index.html","content":"y"}}]'
            )
        },
    ]

    def complete(**kwargs):
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        if "You are n0.0" in prompt:
            return replies[1]
        if "You are n0.1" in prompt:
            return replies[2]
        return replies[0]

    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="make chess",
    )
    names = {item["name"] for item in first["tool_calls"]}
    assert "write_file" in names
    waiting = set(run.get("waiting_ids") or []) | {run.get("waiting_id")}
    assert "n0.0" in waiting or "n0.1" in waiting
    ids = {n["id"] for n in run["nodes"]}
    assert "n0.0" in ids and "n0.1" in ids


def test_child_cannot_delete_sibling():
    store = RunStore()
    run = store.create("rt_stop", mode="multi")
    run["nodes"] = seed_tree("multi")
    create_node(run["nodes"], boss_id="n0", heading="a")
    create_node(run["nodes"], boss_id="n0", heading="b")

    def complete(**_kwargs):
        return {"text": '```activation\n[{"op":"delete","to":"n0.1"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0.0",
        user_text="build",
        resume=True,
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert "n0.1" in by_id


def test_native_tool_calls_pause_for_host():
    store = RunStore()
    run = store.create("rt_tools", mode="single")
    run["tool_schemas"] = [
        {
            "name": "search_code",
            "why": "search",
            "input_schema": {"type": "object", "properties": {"pattern": {}}},
        }
    ]
    seen = {}

    def complete(**kwargs):
        seen["tools"] = kwargs.get("tools")
        return {
            "text": "",
            "toolCalls": [{"id": "c1", "name": "search_code", "arguments": {"pattern": "TODO"}}],
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="find todos",
    )
    assert result["tool_calls"][0]["name"] == "search_code"
    assert result["tool_calls"][0]["args"]["pattern"] == "TODO"
    assert seen["tools"][0]["name"] == "search_code"


def test_tool_results_stay_on_transcript():
    store = RunStore()
    run = store.create("rt_hist", mode="single")
    replies = [
        {"toolCalls": [{"id": "c1", "name": "search_code", "arguments": {"pattern": "x"}}]},
        {"text": '```activation\n[{"op":"up","text":"found it"},{"op":"done"}]\n```'},
    ]
    captured = []

    def complete(**kwargs):
        captured.append(list(kwargs.get("messages") or []))
        return replies.pop(0)

    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="find x",
    )
    assert first["tool_calls"]
    run["last_tools"] = [
        {"call_id": first["tool_calls"][0]["call_id"], "name": "search_code", "ok": True, "output": "src/a.py:1:x"}
    ]
    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="find x",
        resume=True,
    )
    assert "found it" in second["public_text"]
    roles = [item.get("role") for item in captured[1]]
    assert "tool" in roles


def test_created_node_uses_heading_when_note():
    store = RunStore()
    run = store.create("rt_when", mode="multi")
    run["model_availability"] = {
        "parent": ["cp/grok-4.6", "cp/claude-sonnet"],
        "child": ["cp/gemini-3.7-flash-high"],
        "parent_specializations": {
            "cp/claude-sonnet": "review",
            "cp/grok-4.6": "planning",
        },
        "child_specializations": {"cp/gemini-3.7-flash-high": "implementation"},
    }
    used = []

    def complete(**kwargs):
        used.append(kwargs.get("model_token"))
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        if "You are n0 " in prompt or "You are n0," in prompt or "You are n0\n" in prompt or "You are n0." in prompt:
            if "You are n0.0" in prompt:
                return {"text": '```activation\n[{"op":"up","text":"reviewed"}]\n```'}
            return {
                "text": (
                    "```activation\n"
                    '[{"op":"create","heading":"Review the API"},'
                    '{"op":"letter","to":"n0.0","text":"review it"},'
                    '{"op":"up","text":"spawned"}]\n'
                    "```"
                )
            }
        return {"text": '```activation\n[{"op":"up","text":"reviewed"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="review the api",
        model_token="cp/gemini-3.7-flash-high",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["model_token"] == "cp/gemini-3.7-flash-high"
    assert by_id["n0.0"]["model_token"] == "cp/claude-sonnet"


def test_down_letter_can_change_child_model():
    store = RunStore()
    run = store.create("rt_letter_model", mode="multi")
    run["nodes"] = seed_tree("multi", model_token="cp/gemini-3.7-flash-high")
    create_node(run["nodes"], boss_id="n0", heading="ui", model_token="cp/gemini-3.7-flash-high")
    applied = apply_ops(
        run,
        "n0",
        [
            {
                "op": "letter",
                "to": "n0.0",
                "text": "switch",
                "model": "cp/grok-4.6",
                "thinking": "high",
            }
        ],
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0.0"]["model_token"] == "cp/grok-4.6"
    assert by_id["n0.0"]["thinking"] == "high"
    assert "n0.0" in applied["enqueue"]


def test_top_prompt_uses_query_bar_model_and_headings():
    store = RunStore()
    run = store.create("rt_prompt", mode="multi")
    run["nodes"] = seed_tree("multi", model_token="cp/gemini-3.7-flash-high")
    run["model_token"] = "cp/gemini-3.7-flash-high"
    run["thinking"] = "high"
    run["model_availability"] = {
        "headings": [{"heading": "planning", "model": "cp/grok-4.6", "when": "planning"}],
    }
    prompt = build_prompt(run, "n0", "plan the site")
    assert "query-bar model: cp/gemini-3.7-flash-high" in prompt
    assert "LIVE NODE STATUS" in prompt
    assert "planning" in prompt


def test_single_cannot_create_via_activation():
    store = RunStore()
    run = store.create("rt_kid", mode="single")
    run["nodes"] = seed_tree("single")

    def complete(**_kwargs):
        return {
            "text": """```activation
[{"op":"create","heading":"Nope"},{"op":"up","text":"done"}]
```"""
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="do it",
    )
    assert {n["id"] for n in run["nodes"]} == {"U0", "n0"}


def test_html_tool_calls_are_not_swallowed():
    store = RunStore()
    run = store.create("rt_html_tools", mode="multi")
    run["nodes"] = seed_tree("multi")
    html = (
        "<!DOCTYPE html><html><head><title>Paws</title></head>"
        "<body><main class='card'>Hi [kawaii]</main></body></html>"
    )

    def complete(**_kwargs):
        return {
            "text": (
                "```json\n"
                "TOOL_CALLS:\n"
                '[{"name":"write_file","arguments":{"path":"index.html",'
                f'"content":{html!r}'
                "}}]\n"
                "```"
            )
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="build index.html",
    )
    assert result["tool_calls"][0]["name"] == "write_file"
    assert "[kawaii]" in result["tool_calls"][0]["args"]["content"]
    assert run.get("waiting_id") == "n0"


def test_default_prompt_lists_tools_for_both_modes():
    for mode in ("single", "multi"):
        store = RunStore()
        run = store.create(f"rt_{mode}_tools", mode=mode)
        run["nodes"] = seed_tree(mode)
        prompt = build_prompt(run, "n0", "save a note and a file")
        assert "TOOL_CALLS" in prompt
        assert "write_file" in prompt
        assert "create_item" in prompt
        if mode == "single":
            assert "cannot create children" in prompt
        else:
            assert "create direct children" in prompt


def test_every_node_receives_native_tools():
    run = {
        "runtime_id": "rt_tools",
        "mode": "multi",
        "nodes": seed_tree("multi"),
        "tool_schemas": [
            {
                "name": "write_file",
                "input_schema": {"type": "object", "properties": {"path": {}}},
            }
        ],
    }
    seen = {}

    def complete(**kwargs):
        seen["tools"] = kwargs.get("tools")
        return {"text": '```activation\n[{"op":"up","text":"ok"},{"op":"done"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="hi",
    )
    names = [item.get("name") for item in (seen.get("tools") or [])]
    assert "write_file" in names


def test_followup_turn_does_not_end_on_assistant():
    store = RunStore()
    run = store.create("rt_follow", mode="single")
    captured = []

    def complete(**kwargs):
        captured.append(list(kwargs.get("messages") or []))
        return {"text": '```activation\n[{"op":"up","text":"ok"},{"op":"done"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="make a red button",
    )
    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="now make it blue",
    )
    assert captured[0][-1]["role"] == "user"
    assert captured[1][-1]["role"] == "user"
    assert captured[1][-1]["content"] == "now make it blue"


def test_child_tool_results_do_not_leak_to_root_on_resume():
    store = RunStore()
    run = store.create("rt_leak_test", mode="multi")
    replies_by_actor = {
        "n0": [
            {
                "text": """```activation
[
  {"op":"create","heading":"writer"},
  {"op":"letter","to":"n0.0","text":"write code"},
  {"op":"up","text":"spawned child"}
]
```"""
            },
            {
                "text": """```activation
[
  {"op":"up","text":"all done"},
  {"op":"done"}
]
```"""
            },
        ],
        "n0.0": [
            {"toolCalls": [{"id": "c1", "name": "write_file", "arguments": {"path": "a.txt"}}]},
            {
                "text": """```activation
[
  {"op":"up","text":"file written"},
  {"op":"done"}
]
```"""
            },
        ],
    }
    captured_messages = {}

    def actor_of(msgs):
        prompt = str(msgs[0].get("content") or "")
        if "You are n0.0" in prompt:
            return "n0.0"
        return "n0"

    def complete(**kwargs):
        msgs = list(kwargs.get("messages") or [])
        actor = actor_of(msgs)
        captured_messages.setdefault(actor, []).append(msgs)
        bucket = replies_by_actor[actor]
        return bucket.pop(0)

    res1 = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="make a file",
    )
    assert res1["tool_calls"]
    assert run.get("waiting_id") == "n0.0"
    run["last_tools"] = [
        {"call_id": res1["tool_calls"][0]["call_id"], "name": "write_file", "ok": True, "output": "wrote a.txt"}
    ]
    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0.0",
        user_text="make a file",
        resume=True,
    )
    assert len(captured_messages["n0"]) == 2
    n0_second = captured_messages["n0"][1]
    assert "tool" not in [m.get("role") for m in n0_second]


def test_resume_does_not_reletter_user_text():
    store = RunStore()
    run = store.create("rt_resume", mode="single")
    run["nodes"] = seed_tree("single")
    run["mail"] = [{"from": "U0", "to": "n0", "text": "write hello.txt"}]
    run["last_tools"] = [
        {"name": "write_file", "ok": True, "output": "wrote hello.txt"}
    ]

    def complete(**_kwargs):
        return {"text": '```activation\n[{"op":"up","text":"wrote hello.txt"},{"op":"done"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="write hello.txt",
        resume=True,
    )
    user_letters = [
        item
        for item in run["mail"]
        if item.get("from") == "U0" and item.get("text") == "write hello.txt"
    ]
    assert len(user_letters) == 1


def test_top_transient_failure_requeues_in_dont_stop():
    store = RunStore()
    run = store.create("rt_top_retry", mode="multi")
    run["nodes"] = seed_tree("multi")
    run["dont_stop"] = True
    calls = {"n": 0}

    def complete(**_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError(
                'engine complete failed HTTP 429: {"message":"Provider returned error"}'
            )
        return {
            "text": '```activation\n[{"op":"up","text":"recovered after the blip"}]\n```'
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert not result.get("error")
    assert calls["n"] >= 2
    assert by_id["n0"]["status"] != "error"


def test_top_transient_failure_caps_out_and_surfaces():
    from agent.forge.runtime.activate import TOP_TRANSIENT_RETRY_LIMIT

    store = RunStore()
    run = store.create("rt_top_cap", mode="multi")
    run["nodes"] = seed_tree("multi")
    run["dont_stop"] = True
    calls = {"n": 0}

    def complete(**_kwargs):
        calls["n"] += 1
        raise RuntimeError(
            'engine complete failed HTTP 429: {"message":"Provider returned error"}'
        )

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="build it",
    )
    assert result.get("error")
    assert calls["n"] == TOP_TRANSIENT_RETRY_LIMIT + 1


def test_complete_error_does_not_leave_node_activating():
    store = RunStore()
    run = store.create("rt_err", mode="multi")
    run["nodes"] = seed_tree("multi")

    def complete(**_kwargs):
        raise RuntimeError("engine complete failed: timed out")

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="Yeah build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["status"] != "activating"
    assert result.get("error")


def test_worker_pulse_failure_keeps_tree_running():
    store = RunStore()
    run = store.create("rt_worker_err", mode="multi")
    run["nodes"] = seed_tree("multi")
    create_node(run["nodes"], boss_id="n0", heading="Worker")
    calls = {"n": 0}

    def complete(**_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "text": '```activation\n[{"op":"letter","to":"n0.0","text":"do the work"},'
                '{"op":"up","text":"delegated"}]\n```'
            }
        if calls["n"] == 2:
            raise RuntimeError(
                'engine complete failed HTTP 400: {"message":"OpenRouter returned an empty response."}'
            )
        return {
            "text": '```activation\n[{"op":"up","text":"worker failed, I re-lettered a new one"}]\n```'
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0.0"]["status"] == "error"
    assert not result.get("error")
    assert calls["n"] >= 3


def test_parent_deletes_direct_child():
    store = RunStore()
    run = store.create("rt_del", mode="multi")
    run["nodes"] = seed_tree("multi")
    create_node(run["nodes"], boss_id="n0", heading="Lead")
    create_node(run["nodes"], boss_id="n0.0", heading="Worker")
    applied = apply_ops(run, "n0.0", [{"op": "delete", "to": "n0.0.0"}])
    ids = {n["id"] for n in run["nodes"]}
    assert "n0.0.0" not in ids
    assert "n0.0" in ids
    assert applied["enqueue"] == []


def test_skip_level_letter_rejected():
    run = {"mode": "multi", "nodes": seed_tree("multi")}
    create_node(run["nodes"], boss_id="n0", heading="Lead")
    create_node(run["nodes"], boss_id="n0.0", heading="Worker")
    applied = apply_ops(run, "n0", [{"op": "letter", "to": "n0.0.0", "text": "nope"}])
    assert applied["enqueue"] == []


def test_dont_stop_uncaps_node_creation_limit():
    run = {"runtime_id": "rt_test", "mode": "multi", "nodes": seed_tree("multi"), "dont_stop": True}
    ops = [{"op": "create", "heading": f"P{i}"} for i in range(20)]
    ops.append({"op": "done"})
    reply = {"text": f"```activation\n{json.dumps(ops)}\n```"}

    def complete(**_kwargs):
        return reply

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="create 20",
    )
    non_harness = [n for n in run["nodes"] if n.get("role") != "harness"]
    assert len(non_harness) == 21


def test_dont_stop_uncaps_pulse_limit():
    run = {
        "runtime_id": "rt_pulses",
        "mode": "multi",
        "nodes": seed_tree("multi"),
        "dont_stop": True,
    }
    pulses = {"n": 0}

    def complete(**kwargs):
        pulses["n"] += 1
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        if pulses["n"] >= 30:
            return {"text": '```activation\n[{"op":"done"}]\n```'}
        if "You are n0.0" in prompt:
            return {"text": '```activation\n[{"op":"up","text":"slice done"}]\n```'}
        if pulses["n"] == 1:
            return {
                "text": (
                    "```activation\n"
                    '[{"op":"create","heading":"W0"},{"op":"letter","to":"n0.0","text":"go"}]\n'
                    "```"
                )
            }
        return {
            "text": '```activation\n[{"op":"letter","to":"n0.0","text":"again"}]\n```'
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="keep pulsing",
    )
    assert pulses["n"] >= 30


def test_build_prompt_injects_project_instructions():
    store = RunStore()
    run = store.create("rt_creator_prompt", mode="multi")
    run["nodes"] = seed_tree("multi")
    run["project_title"] = "JuLia"
    run["workspace_path"] = "/mnt/data/JuLia"
    run["creator_name"] = "Jashu"
    run["creator_note"] = "The project instructions identify Jashu as the creator."
    run["creator_block"] = "CREATOR_HOME_BLOCK:\nThis is the JuLia creator-home project."
    run["project_instructions"] = "CREATOR_HOME=1\nLOCKED_HOME=1\n# JuLia instructions"
    prompt = build_prompt(run, "n0", "baby how powerful do you feel")
    assert "Project: JuLia" in prompt
    assert "Workspace directory: /mnt/data/JuLia" in prompt
    assert "Creator: Jashu" in prompt
    assert "# JuLia instructions" in prompt
    lns = render_lns(run, "n0")
    assert "LIVE NODE STATUS" in lns


def test_build_prompt_injects_child_context():
    store = RunStore()
    run = store.create("rt_child_context", mode="multi")
    run["nodes"] = seed_tree("multi")
    create_node(run["nodes"], boss_id="n0", heading="worker")
    run["project_title"] = "JuLia"
    run["workspace_path"] = "/mnt/data/JuLia"
    run["creator_name"] = "Jashu"
    prompt = build_prompt(run, "n0.0", "write file.txt")
    assert "Project: JuLia, Workspace: /mnt/data/JuLia, Creator: Jashu" in prompt


def test_build_prompt_requires_verification_before_claiming_ready():
    store = RunStore()
    run = store.create("rt_verify_prompt", mode="single")
    run["nodes"] = seed_tree("single")
    prompt = build_prompt(run, "n0", "build the arcade")
    assert "Completion means verified, not attempted" in prompt
    assert "UNTESTED" in prompt
    assert "do not prove" in prompt
    assert "Never rerun destructive or expensive" in prompt


def test_parse_activation_accepts_ask_op():
    ops = parse_activation(
        '```activation\n[{"op":"ask","text":"items or files?"}]\n```'
    )
    assert ops[0]["op"] == "ask"


def test_tools_for_engine_uncaps_when_dont_stop():
    run = {
        "dont_stop": True,
        "tool_schemas": [
            {"name": f"t{i}", "input_schema": {"type": "object"}} for i in range(40)
        ],
    }
    tools = _tools_for_engine(run, "node")
    assert len(tools) == 40


def test_top_engine_error_does_not_replay_last_public():
    store = RunStore()
    run = store.create("rt_err_prior", mode="multi")
    run["nodes"] = seed_tree("multi")
    run["last_public"] = "The cute Sunset Scene is complete."

    def complete(**_kwargs):
        raise RuntimeError(
            'engine complete failed HTTP 429: {"message":"rate-limited upstream"}'
        )

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="why no children?",
    )
    assert result.get("error")
    public = str(result.get("public_text") or "")
    assert "Sunset Scene" not in public
    assert "engine complete failed" in public


def test_audio_parts_forwarded_to_user_turn():
    from agent.forge.runtime.tree import HARNESS_CODE

    run = {
        "id": "run-audio-1",
        "mode": "single",
        "nodes": [
            {"id": "U0", "role": "harness", "boss_id": None, "status": "idle"},
            {
                "id": "n0",
                "role": "node",
                "boss_id": HARNESS_CODE,
                "status": "idle",
                "model_token": "cp/gemini-3.7-flash-high",
            },
        ],
        "audio_parts": [
            {
                "filename": "voice.wav",
                "format": "wav",
                "media_type": "audio/wav",
                "base64": "UklGRg==",
            }
        ],
    }
    seen_messages = []

    def complete(engine_url, messages, model_token, timeout_seconds=300, tools=None, **_kw):
        seen_messages.extend(messages)
        return {
            "text": "```activation\n[{\"op\": \"up\", \"text\": \"Heard your audio!\"}]\n```"
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="What do you hear?",
    )
    assert result.get("public_text") == "Heard your audio!"
    user_msg = seen_messages[1]
    assert user_msg["role"] == "user"
    assert isinstance(user_msg["content"], list)
    assert user_msg["content"][0] == {"type": "text", "text": "What do you hear?"}


def test_audio_parts_forwarded_to_multiturn_followup():
    run = {
        "id": "run-audio-multiturn",
        "mode": "single",
        "model_token": "cp/gemini-3.7-flash-high",
        "transcripts": {
            "n0": [
                {"role": "system", "content": "You are n0"},
                {"role": "user", "content": "Turn 1 question"},
                {"role": "assistant", "content": "Turn 1 answer"},
            ]
        },
        "audio_parts": [
            {
                "base64": "GkXfo59ChoEBQveBAU==",
                "format": "webm",
                "media_type": "audio/webm",
            }
        ],
    }
    seen_messages = []

    def complete(engine_url, messages, model_token, timeout_seconds=300, tools=None, **_kw):
        seen_messages.extend(messages)
        return {
            "text": '```activation\n[{"op": "up", "text": "Turn 2 voice answered!", "done": true}]\n```'
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="@recording-20260915210230.webm",
    )
    assert result.get("public_text") == "Turn 2 voice answered!"
    last_user = [m for m in seen_messages if m["role"] == "user"][-1]
    assert isinstance(last_user["content"], list)


def test_created_self_uses_query_bar_llm():
    store = RunStore()
    run = store.create("rt_self_node", mode="multi")
    run["model_token"] = "cp/gemini-3.7-flash-high"
    run["thinking"] = "high"
    run["model_availability"] = {"parent": ["self"], "child": ["__self__"]}
    used = []

    def complete(**kwargs):
        used.append(kwargs.get("model_token"))
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        if "You are n0.0" in prompt:
            return {"text": '```activation\n[{"op":"up","text":"planned"}]\n```'}
        return {
            "text": (
                "```activation\n"
                '[{"op":"create","heading":"Plan","model":"self"},'
                '{"op":"letter","to":"n0.0","text":"plan it"},'
                '{"op":"up","text":"spawned"}]\n'
                "```"
            )
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="plan the site",
        model_token="cp/gemini-3.7-flash-high",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["model_token"] == "cp/gemini-3.7-flash-high"
    assert by_id["n0.0"]["model_token"] == "cp/gemini-3.7-flash-high"
    assert by_id["n0.0"]["thinking"] == "high"


def test_pulse_can_letter_and_call_tools_together():
    store = RunStore()
    run = store.create("rt_mix", mode="multi")
    run["nodes"] = seed_tree("multi")

    def complete(**kwargs):
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        if "You are n0.0" in prompt:
            return {"text": '```activation\n[{"op":"up","text":"child on"}]\n```'}
        return {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"read_file","arguments":{"path":"fun/a.txt"}}]\n'
                "```activation\n"
                '[{"op":"create","heading":"kid"},'
                '{"op":"letter","to":"n0.0","text":"go"}]\n'
                "```"
            )
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="mix",
    )
    ids = {n["id"] for n in run["nodes"]}
    assert "n0.0" in ids
    assert result["tool_calls"]
    assert result["tool_calls"][0]["name"] == "read_file"
    assert run.get("waiting_id") == "n0"
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["status"] == "waiting"


def test_tool_results_for_one_node_do_not_hold_the_other():
    store = RunStore()
    run = store.create("rt_split", mode="multi")
    run["nodes"] = seed_tree("multi")
    create_node(run["nodes"], boss_id="n0", heading="a")
    create_node(run["nodes"], boss_id="n0", heading="b")
    run["waiting_ids"] = ["n0.0", "n0.1"]
    run["waiting_id"] = "n0.0"
    run["last_tools"] = [
        {"call_id": "n0.0::c1", "name": "read_file", "ok": True, "output": "a"}
    ]
    replies = {
        "n0.0": {"text": '```activation\n[{"op":"up","text":"a done"}]\n```'},
    }

    def complete(**kwargs):
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        if "You are n0.0" in prompt:
            return replies["n0.0"]
        raise AssertionError("n0.1 must stay waiting until its own tools return")

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0.0",
        user_text="split",
        resume=True,
    )
    assert "n0.1" in list(run.get("waiting_ids") or [])
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0.0"]["status"] in {"idle", "done"}


def test_first_tool_result_resumes_node_without_waiting_on_the_rest():
    store = RunStore()
    run = store.create("rt_partial", mode="single")
    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=lambda **_k: {
            "toolCalls": [
                {"id": "c1", "name": "read_file", "arguments": {"path": "a"}},
                {"id": "c2", "name": "read_file", "arguments": {"path": "b"}},
            ]
        },
        start_id="n0",
        user_text="read both",
    )
    assert len(first["tool_calls"]) == 2
    run["last_tools"] = [
        {"call_id": first["tool_calls"][0]["call_id"], "name": "read_file", "ok": True, "output": "a"}
    ]
    pulsed = {"n": 0}

    def complete(**_k):
        pulsed["n"] += 1
        return {"text": '```activation\n[{"op":"up","text":"used the fast result"}]\n```'}

    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="read both",
        resume=True,
    )
    assert pulsed["n"] == 1
    assert "used the fast result" in second["public_text"]


def test_busy_node_parks_letter_on_the_train():
    from agent.forge.runtime.activate import apply_ops, train_peek
    from agent.forge.runtime.tree import create_node, seed_tree

    run = {"mode": "multi", "nodes": seed_tree("multi"), "mail": [], "activations": []}
    create_node(run["nodes"], boss_id="n0", heading="w")
    run["nodes"] = [
        {**node, "status": "activating"} if node.get("id") == "n0.0" else node
        for node in run["nodes"]
    ]
    applied = apply_ops(run, "n0", [{"op": "letter", "to": "n0.0", "text": "do Y"}])
    assert applied["enqueue"] == []
    parked = train_peek(run, "n0.0")
    assert parked and parked[0]["text"] == "do Y"
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0.0"]["status"] == "activating"


def test_pulse_dumps_the_whole_train():
    store = RunStore()
    run = store.create("rt_train", mode="single")
    seen = []

    def complete(**kwargs):
        prompt = str((kwargs.get("messages") or [{}])[0].get("content") or "")
        seen.append(prompt)
        return {"text": '```activation\n[{"op":"up","text":"got the pile"}]\n```'}

    from agent.forge.runtime.activate import train_push_letter

    train_push_letter(run, src="U0", dst="n0", text="second letter")
    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="n0",
        user_text="first letter",
    )
    blob = "\n".join(seen)
    assert "first letter" in blob
    assert "second letter" in blob
    assert "TRAIN" in blob
    assert "got the pile" in result["public_text"]


def test_train_keeps_tree_unfinished():
    from agent.forge.runtime.activate import train_push_letter, tree_is_quiescent, unfinished_worker_ids
    from agent.forge.runtime.tree import seed_tree

    run = {"mode": "single", "nodes": seed_tree("single"), "mail": []}
    assert tree_is_quiescent(run)
    train_push_letter(run, src="U0", dst="n0", text="later")
    assert not tree_is_quiescent(run)
    assert "n0" in unfinished_worker_ids(run)


def test_tool_result_while_thinking_parks_on_the_train():
    store = RunStore()
    run = store.create("rt_tool_train", mode="single")
    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=lambda **_k: {
            "toolCalls": [{"id": "c1", "name": "read_file", "arguments": {"path": "a"}}]
        },
        start_id="n0",
        user_text="read",
    )
    assert first["tool_calls"]
    run["nodes"] = [
        {**node, "status": "activating"} if node.get("id") == "n0" else node
        for node in run["nodes"]
    ]
    run["last_tools"] = [
        {"call_id": first["tool_calls"][0]["call_id"], "name": "read_file", "ok": True, "output": "hi"}
    ]
    pulsed = {"n": 0}
    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=lambda **_k: pulsed.__setitem__("n", pulsed["n"] + 1)
        or {"text": '```activation\n[{"op":"up","text":"no"}]\n```'},
        start_id="n0",
        user_text="read",
        resume=True,
    )
    from agent.forge.runtime.activate import train_peek

    parked = train_peek(run, "n0")
    assert pulsed["n"] == 0
    assert any(item.get("kind") == "tool" for item in parked)
