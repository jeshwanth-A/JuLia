"""Activation parse + event loop. Fake complete only."""

from __future__ import annotations

import json

from agent.forge.runtime.activate import (
    _tools_for_engine,
    build_prompt,
    op_done_flag,
    parse_activation,
    run_activations,
)
from agent.forge.runtime.run_store import RunStore
from agent.forge.runtime.tree import NODE_MODEL, create_node, seed_tree


def test_parse_activation_fence_and_plain_text():
    ops = parse_activation(
        """thinking...\n```activation\n"""
        """[{"op":"create","role":"parent","heading":"Frontend"},"""
        """{"op":"letter","to":"g0p0","text":"Build the hero"},"""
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


def test_god_activation_creates_and_letters_child():
    store = RunStore()
    run = store.create("rt_test", mode="god")
    run["nodes"] = seed_tree("god")

    replies = [
        {
            "text": """```activation
[
  {"op":"create","role":"parent","heading":"Frontend"},
  {"op":"letter","to":"g0p0","text":"Build the homepage"},
  {"op":"up","text":"I made a frontend parent"}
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
        {
            "text": """```activation
[
  {"op":"done"}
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
        start_id="G0",
        user_text="build a website",
    )
    ids = {n["id"] for n in run["nodes"]}
    assert {"U0", "G0", "g0p0"} <= ids
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0p0"]["heading"] == "Frontend"
    assert by_id["g0p0"]["boss_id"] == "G0"
    assert "I made a frontend parent" in result["public_text"]
    ups = [item["text"] for item in run["activations"] if item.get("op") == "up"]
    assert "Homepage sketched" in ups
    assert used_models and used_models[0] == NODE_MODEL

    picked = []

    def complete_pick(**kwargs):
        picked.append(kwargs.get("model_token"))
        return {"text": '```activation\n[{"op":"up","text":"ok"}]\n```'}

    store2 = RunStore()
    run2 = store2.create("rt_model", mode="child")
    run_activations(
        run2,
        engine_url="http://engine.test",
        complete_fn=complete_pick,
        start_id="C0",
        user_text="hi",
        model_token="cp/grok-4.6",
    )
    assert picked == ["cp/grok-4.6"]


def test_activation_records_token_usage_on_the_actor():
    store = RunStore()
    run = store.create("rt_tokens", mode="child")

    def complete(**_kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"ok"}]\n```',
            "usage": {"inputTokens": 120, "outputTokens": 30},
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="hi",
        model_token="cp/grok-4.6",
    )
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["C0"]["tokens"] == 150
    assert by_id["C0"]["input_tokens"] == 120
    assert by_id["C0"]["output_tokens"] == 30
    assert by_id["C0"]["usage_by_model"]["cp/grok-4.6"] == {
        "input_tokens": 120,
        "output_tokens": 30,
        "tokens": 150,
    }
    assert run["last_prompt_tokens"] == 120

    def complete_again(**_kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"again"}]\n```',
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete_again,
        start_id="C0",
        user_text="again",
        model_token="cp/grok-4.6",
    )
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["C0"]["tokens"] == 165
    assert by_id["C0"]["usage_by_model"]["cp/grok-4.6"]["tokens"] == 165
    assert "tokens" not in by_id["U0"]


def test_activation_counts_write_file_and_tool_resume_pulses():
    store = RunStore()
    run = store.create("rt_write_tokens", mode="child")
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
        start_id="C0",
        user_text="write index.html",
        model_token="cp/grok-4.6",
    )
    assert first["tool_calls"][0]["name"] == "write_file"
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["C0"]["tokens"] == 280

    run["last_tools"] = [{"name": "write_file", "output": "wrote index.html", "ok": True}]
    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="write index.html",
        model_token="cp/grok-4.6",
        resume=True,
    )
    assert second["tool_calls"] == []
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["C0"]["tokens"] == 560
    assert by_id["C0"]["input_tokens"] == 460
    assert by_id["C0"]["output_tokens"] == 100
    assert by_id["C0"]["usage_by_model"]["cp/grok-4.6"]["tokens"] == 560


def test_god_up_is_speech_not_done():
    store = RunStore()
    run = store.create("rt_speak", mode="god")
    run["nodes"] = seed_tree("god")

    pulses = {"n": 0}

    def complete(**_kwargs):
        pulses["n"] += 1
        if pulses["n"] == 1:
            return {
                "text": """```activation
[
  {"op":"create","role":"child","heading":"Writer"},
  {"op":"letter","to":"g0c0","text":"Write it"},
  {"op":"up","text":"Starting the site."}
]
```"""
            }
        return {"text": '```activation\n[{"op":"up","text":"wrote it"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["G0"]["status"] != "done"
    spoken = " ".join(
        str(item.get("text") or "")
        for item in run.get("mail") or []
        if item.get("to") == "U0"
    )
    assert "Starting the site." in spoken


def test_up_done_true_closes_top_node():
    store = RunStore()
    run = store.create("rt_done_flag", mode="god")
    run["nodes"] = seed_tree("god")

    def complete(**_kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"Hello.","done":true}]\n```'
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="hi fora",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["G0"]["status"] == "done"
    spoken = " ".join(
        str(item.get("text") or "")
        for item in run.get("mail") or []
        if item.get("to") == "U0"
    )
    assert "Hello." in spoken


def test_tool_pause_keeps_sibling_children_on_the_queue():
    store = RunStore()
    run = store.create("rt_sib", mode="god")
    run["nodes"] = seed_tree("god")
    replies = [
        {
            "text": """```activation
[
  {"op":"create","role":"parent","heading":"Chess"},
  {"op":"letter","to":"g0p0","text":"Plan three slices"}
]
```"""
        },
        {
            "text": """```activation
[
  {"op":"create","role":"child","heading":"engine"},
  {"op":"create","role":"child","heading":"ui"},
  {"op":"letter","to":"g0p0c0","text":"Write engine.js"},
  {"op":"letter","to":"g0p0c1","text":"Write index.html"}
]
```"""
        },
        {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"chess/js/engine.js","content":"x"}}]'
            )
        },
    ]

    def complete(**_kwargs):
        return replies.pop(0)

    first = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="make chess",
    )
    assert first["tool_calls"][0]["name"] == "write_file"
    assert run.get("waiting_id") == "g0p0c0"
    assert "g0p0c1" in list(run.get("queue") or [])
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0p0c1"]["status"] == "queued"

    seen = []

    def complete_resume(**kwargs):
        messages = kwargs.get("messages") or []
        blob = str(messages[0].get("content") or "") if messages else ""
        seen.append(blob[:80])
        if "You are g0p0c0" in blob:
            return {"text": '```activation\n[{"op":"up","text":"engine written"}]\n```'}
        return {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"chess/index.html","content":"y"}}]'
            )
        }

    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete_resume,
        start_id="g0p0c0",
        user_text="make chess",
        resume=True,
    )
    assert second["tool_calls"][0]["args"]["path"] == "chess/index.html"
    assert run.get("waiting_id") == "g0p0c1"


def test_child_stop_does_not_kill_the_node_or_siblings():
    store = RunStore()
    run = store.create("rt_stop", mode="god")
    run["nodes"] = seed_tree("god")
    create_node(run["nodes"], boss_id="G0", role="child", heading="a")
    create_node(run["nodes"], boss_id="G0", role="child", heading="b")
    run["queue"] = ["g0c1"]

    def complete(**_kwargs):
        return {
            "text": '```activation\n[{"op":"stop","to":"g0c0"}]\n```'
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="g0c0",
        user_text="build",
        resume=True,
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0c0"]["status"] != "stopped"
    # sibling still gets a chance — queued leftover is restored
    assert by_id["g0c1"]["id"] == "g0c1"


def test_native_tool_calls_pause_for_host():
    store = RunStore()
    run = store.create("rt_tools", mode="child")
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
        seen["messages"] = kwargs.get("messages")
        return {
            "text": "",
            "toolCalls": [{"id": "c1", "name": "search_code", "arguments": {"pattern": "TODO"}}],
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="find todos",
    )
    assert result["tool_calls"][0]["name"] == "search_code"
    assert result["tool_calls"][0]["args"]["pattern"] == "TODO"
    assert seen["tools"][0]["name"] == "search_code"
    assert any(item.get("role") == "assistant" for item in run["transcripts"]["C0"])


def test_tool_results_stay_on_transcript():
    store = RunStore()
    run = store.create("rt_hist", mode="child")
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
        start_id="C0",
        user_text="find x",
    )
    assert first["tool_calls"]
    run["last_tools"] = [
        {"call_id": "c1", "name": "search_code", "ok": True, "output": "src/a.py:1:x"}
    ]
    second = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="find x",
        resume=True,
    )
    assert "found it" in second["public_text"]
    roles = [item.get("role") for item in captured[1]]
    assert "tool" in roles
    assert captured[1][-1]["role"] == "tool"
    assert any("src/a.py" in str(item.get("content") or "") for item in captured[1])


def test_created_parent_uses_availability_when_note():
    store = RunStore()
    run = store.create("rt_when", mode="god")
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
        if kwargs.get("model_token") == "cp/gemini-3.7-flash-high":
            return {
                "text": (
                    "```activation\n"
                    '[{"op":"create","role":"parent","heading":"Review the API"},'
                    '{"op":"letter","to":"g0p0","text":"review it"},'
                    '{"op":"up","text":"spawned"}]\n'
                    "```"
                )
            }
        return {"text": '```activation\n[{"op":"up","text":"reviewed"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="review the api",
        model_token="cp/gemini-3.7-flash-high",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["G0"]["model_token"] == "cp/gemini-3.7-flash-high"
    assert by_id["g0p0"]["model_token"] == "cp/claude-sonnet"
    assert used[0] == "cp/gemini-3.7-flash-high"
    assert "cp/claude-sonnet" in used
    ops = [item["op"] for item in run["activations"]]
    assert "create" in ops
    assert "letter" in ops


def test_top_prompt_uses_query_bar_model_and_when_notes():
    store = RunStore()
    run = store.create("rt_prompt", mode="god")
    run["nodes"] = seed_tree("god", model_token="cp/gemini-3.7-flash-high")
    run["model_token"] = "cp/gemini-3.7-flash-high"
    run["thinking"] = "high"
    run["model_availability"] = {
        "parent": ["cp/grok-4.6"],
        "child": ["cp/gemini-3.7-flash-high"],
        "parent_specializations": {"cp/grok-4.6": "planning"},
        "child_specializations": {},
    }
    prompt = build_prompt(run, "G0", "plan the site")
    assert "model selected in the query bar: cp/gemini-3.7-flash-high" in prompt
    assert "Query-bar thinking: high" in prompt
    assert "when: planning" in prompt


def test_child_cannot_create_parent_via_activation():
    store = RunStore()
    run = store.create("rt_kid", mode="child")
    run["nodes"] = seed_tree("child")

    def complete(**_kwargs):
        return {
            "text": """```activation
[{"op":"create","role":"parent","heading":"Nope"},{"op":"up","text":"done"}]
```"""
        }

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="do it",
    )
    assert {n["id"] for n in run["nodes"]} == {"U0", "C0"}


def test_html_tool_calls_are_not_swallowed_by_brackets_or_json_fence():
    store = RunStore()
    run = store.create("rt_html_tools", mode="god")
    run["nodes"] = seed_tree("god")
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
        start_id="G0",
        user_text="build index.html",
    )
    assert result["tool_calls"]
    assert result["tool_calls"][0]["name"] == "write_file"
    assert result["tool_calls"][0]["args"]["path"] == "index.html"
    assert "[kawaii]" in result["tool_calls"][0]["args"]["content"]
    assert run.get("waiting_id") == "G0"


def test_default_prompt_lists_crud_and_file_tools_for_every_mode():
    for mode, actor in (("child", "C0"), ("parent", "P0"), ("god", "G0")):
        store = RunStore()
        run = store.create(f"rt_{mode}_tools", mode=mode)
        run["nodes"] = seed_tree(mode)
        prompt = build_prompt(run, actor, "save a note and a file")
        assert "TOOL_CALLS" in prompt
        assert "write_file" in prompt
        assert "create_item" in prompt
        assert "list_items" in prompt
        assert "update_item" in prompt
        assert "delete_item" in prompt


def test_provided_tool_schemas_win_over_defaults():
    store = RunStore()
    run = store.create("rt_schema", mode="child")
    run["nodes"] = seed_tree("child")
    run["tool_schemas"] = [
        {
            "name": "create_item",
            "args": "title, content",
            "why": "create a workspace item",
        },
        {"name": "search_items", "args": "query", "why": "find items"},
    ]
    prompt = build_prompt(run, "C0", "save a note")
    assert "create_item(title, content)" in prompt
    assert "search_items(query)" in prompt


def test_parent_child_tool_calls_set_waiting_id():
    store = RunStore()
    run = store.create("rt_parent_wait", mode="parent")
    run["nodes"] = seed_tree("parent")
    replies = [
        {
            "text": """```activation
[
  {"op":"create","role":"child","heading":"Writer"},
  {"op":"letter","to":"p0c0","text":"Write hello.txt"}
]
```"""
        },
        {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"hello.txt","content":"hi"}}]'
            )
        },
    ]

    def complete(**_kwargs):
        return replies.pop(0)

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="P0",
        user_text="write hello.txt",
    )
    assert result["tool_calls"][0]["name"] == "write_file"
    assert run.get("waiting_id") == "p0c0"
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["p0c0"]["status"] == "waiting"


def test_child_mode_tool_calls_set_waiting_id():
    store = RunStore()
    run = store.create("rt_child_wait", mode="child")
    run["nodes"] = seed_tree("child")

    def complete(**_kwargs):
        return {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"create_item","arguments":{"title":"Note","content":"hi"}}]'
            )
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="save a note",
    )
    assert result["tool_calls"][0]["name"] == "create_item"
    assert run.get("waiting_id") == "C0"


def test_child_prompt_teaches_tool_calls():
    store = RunStore()
    run = store.create("rt_tools", mode="child")
    run["nodes"] = seed_tree("child")
    prompt = build_prompt(run, "C0", "write hello.txt")
    assert "TOOL_CALLS" in prompt
    assert "write_file" in prompt
    assert "path" in prompt
    assert "content" in prompt


def test_god_prompt_requires_files_not_specs():
    store = RunStore()
    run = store.create("rt_god_prompt", mode="god")
    run["nodes"] = seed_tree("god")
    prompt = build_prompt(run, "G0", "build a cute website")
    assert '"done":true' in prompt
    assert "write_file" in prompt
    assert "TOOL_CALLS" in prompt
    lowered = prompt.lower()
    assert "spec" in lowered or "markdown" in lowered or "essay" in lowered
    assert "You may TOOL_CALLS yourself for a small job." not in prompt
    assert "TOOL_CALLS yourself only for one path / one fact." in prompt
    assert "work planners" in prompt
    assert "work doers" in prompt


def test_god_prompt_self_availability_hires_same_llm_new_nodes():
    store = RunStore()
    run = store.create("rt_god_self", mode="god")
    run["nodes"] = seed_tree("god", model_token="cp/gemini-3.7-flash-high")
    run["model_token"] = "cp/gemini-3.7-flash-high"
    run["model_availability"] = {"parent": [], "child": ["__self__"]}
    prompt = build_prompt(run, "G0", "patch the query bar")
    assert "Self (cp/gemini-3.7-flash-high)" in prompt
    assert "not this node" in prompt
    assert "do not skip them because they share your llm" in prompt.lower()
    assert "work planners" in prompt
    assert "work doers" in prompt
    assert "You may TOOL_CALLS yourself for a small job." not in prompt


def test_created_self_parent_uses_query_bar_llm():
    store = RunStore()
    run = store.create("rt_self_node", mode="god")
    run["model_token"] = "cp/gemini-3.7-flash-high"
    run["thinking"] = "high"
    run["model_availability"] = {"parent": ["self"], "child": ["__self__"]}
    used = []

    def complete(**kwargs):
        used.append(kwargs.get("model_token"))
        if len(used) == 1:
            return {
                "text": (
                    "```activation\n"
                    '[{"op":"create","role":"parent","heading":"Plan","model":"self"},'
                    '{"op":"letter","to":"g0p0","text":"plan it"},'
                    '{"op":"up","text":"spawned"}]\n'
                    "```"
                )
            }
        return {"text": '```activation\n[{"op":"up","text":"planned"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="plan the site",
        model_token="cp/gemini-3.7-flash-high",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["G0"]["model_token"] == "cp/gemini-3.7-flash-high"
    assert by_id["g0p0"]["model_token"] == "cp/gemini-3.7-flash-high"
    assert by_id["g0p0"]["thinking"] == "high"
    assert by_id["G0"]["id"] != by_id["g0p0"]["id"]


def test_god_prompt_hires_selected_child_models():
    store = RunStore()
    run = store.create("rt_god_hire", mode="god")
    run["nodes"] = seed_tree("god", model_token="cp/grok-4.6")
    run["model_availability"] = {
        "parent": ["cp/grok-4.6"],
        "child": ["cp/gemini-3.7-flash-high"],
    }
    prompt = build_prompt(run, "G0", "patch the query bar")
    assert "cp/gemini-3.7-flash-high" in prompt
    assert "ultimate decision maker and distributor" in prompt
    assert "work planners" in prompt
    assert "work doers" in prompt
    assert "about 80%" in prompt
    assert "same activation" in prompt
    assert "You may TOOL_CALLS yourself for a small job." not in prompt


def test_parent_prompt_hires_selected_child_models():
    store = RunStore()
    run = store.create("rt_parent_hire", mode="parent")
    run["nodes"] = seed_tree("parent", model_token="cp/grok-4.6")
    run["model_availability"] = {"child": ["cp/gemini-3.7-flash-high"]}
    prompt = build_prompt(run, "P0", "write hello.txt")
    assert "You are a work planner." in prompt
    assert "work doers" in prompt
    assert "You may TOOL_CALLS yourself for a small job." not in prompt


def test_child_prompt_still_does_the_tools():
    store = RunStore()
    run = store.create("rt_child_hire", mode="child")
    run["nodes"] = seed_tree("child")
    run["model_availability"] = {"child": ["cp/gemini-3.7-flash-high"]}
    prompt = build_prompt(run, "C0", "write hello.txt")
    assert "You are a work doer." in prompt
    assert "Implement with tools" in prompt
    assert "ultimate decision maker" not in prompt


def test_created_parent_is_told_to_plan_not_do():
    store = RunStore()
    run = store.create("rt_parent_duty", mode="god")
    run["nodes"] = seed_tree("god", model_token="cp/grok-4.6")
    create_node(run["nodes"], boss_id="G0", role="parent", heading="Backend")
    run["model_availability"] = {
        "parent": ["cp/grok-4.6"],
        "child": ["cp/gemini-3.7-flash-high"],
    }
    prompt = build_prompt(run, "g0p0", "patch the api")
    assert "Plan the work." in prompt
    assert "You are a work planner." in prompt
    assert "Do the work. Do not change your model." not in prompt


def test_child_tool_calls_set_waiting_id():
    store = RunStore()
    run = store.create("rt_wait", mode="god")
    run["nodes"] = seed_tree("god")
    replies = [
        {
            "text": """```activation
[
  {"op":"create","role":"child","heading":"Writer"},
  {"op":"letter","to":"g0c0","text":"Write index.html"}
]
```"""
        },
        {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"index.html","content":"<h1>Hi</h1>"}}]'
            )
        },
    ]

    def complete(**_kwargs):
        return replies.pop(0)

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="build index.html",
    )
    assert result["tool_calls"]
    assert result["tool_calls"][0]["name"] == "write_file"
    assert run.get("waiting_id") == "g0c0"
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0c0"]["status"] == "waiting"


def test_followup_turn_does_not_end_on_assistant():
    """Gemini rejects a complete whose last role is the model."""
    store = RunStore()
    run = store.create("rt_follow", mode="child")
    captured = []

    def complete(**kwargs):
        captured.append(list(kwargs.get("messages") or []))
        return {"text": '```activation\n[{"op":"up","text":"ok"},{"op":"done"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="make a red button",
    )
    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="now make it blue",
    )
    assert captured[0][-1]["role"] == "user"
    assert captured[1][-1]["role"] == "user"
    assert captured[1][-1]["content"] == "now make it blue"


def test_same_node_second_pulse_does_not_end_on_assistant():
    store = RunStore()
    run = store.create("rt_god_again", mode="god")
    replies = [
        {
            "text": """```activation
[
  {"op":"create","role":"parent","heading":"Frontend"},
  {"op":"letter","to":"g0p0","text":"Build it"},
  {"op":"up","text":"spawned"}
]
```"""
        },
        {"text": '```activation\n[{"op":"up","text":"child done"}]\n```'},
        {"text": '```activation\n[{"op":"done"}]\n```'},
    ]
    captured = []

    def complete(**kwargs):
        captured.append(list(kwargs.get("messages") or []))
        return replies.pop(0)

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="build a website",
    )
    assert len(captured) >= 3
    assert captured[0][-1]["role"] == "user"
    assert captured[2][-1]["role"] != "assistant"
    assert captured[2][-1]["role"] in {"user", "tool"}


def test_child_tool_results_do_not_leak_to_god_node_on_resume():
    """Child tool results must not be injected into god node transcript when resumed."""
    store = RunStore()
    run = store.create("rt_leak_test", mode="god")
    replies = [
        # 1. G0 creates child and letters it
        {
            "text": """```activation
[
  {"op":"create","role":"child","heading":"writer"},
  {"op":"letter","to":"g0c0","text":"write code"},
  {"op":"up","text":"spawned child"}
]
```"""
        },
        # 2. Child calls tool
        {
            "toolCalls": [{"id": "c1", "name": "write_file", "arguments": {"path": "a.txt"}}]
        },
        # 3. Child resumes after tool, completes and reports up to G0
        {
            "text": """```activation
[
  {"op":"up","text":"file written"},
  {"op":"done"}
]
```"""
        },
        # 4. G0 is re-enqueued to report to user
        {
            "text": """```activation
[
  {"op":"up","text":"all done"},
  {"op":"done"}
]
```"""
        },
    ]
    captured_messages = {}

    def complete(**kwargs):
        msgs = list(kwargs.get("messages") or [])
        # Determine actor from prompt content
        prompt = str(msgs[0].get("content") or "")
        actor = "G0" if "You are G0" in prompt else "g0c0"
        captured_messages.setdefault(actor, []).append(msgs)
        return replies.pop(0)

    # Initial turn: G0 spawns child, child asks for tool
    res1 = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="make a file",
    )
    assert res1["tool_calls"]
    assert run.get("waiting_id") == "g0c0"

    # Tool finishes: resume g0c0
    run["last_tools"] = [
        {"call_id": "c1", "name": "write_file", "ok": True, "output": "wrote a.txt"}
    ]
    res2 = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="g0c0",
        user_text="make a file",
        resume=True,
    )
    # G0 was activated on pulse 4
    assert len(captured_messages["G0"]) == 2
    g0_second_pulse = captured_messages["G0"][1]
    # G0's messages on second pulse must NOT have the tool result
    g0_roles = [m.get("role") for m in g0_second_pulse]
    assert "tool" not in g0_roles
    # G0's last message must be user (padded with Continue.), not assistant or tool
    assert g0_second_pulse[-1]["role"] == "user"
    assert g0_second_pulse[-1]["content"] == "Continue."


def test_resume_does_not_reletter_user_text():
    store = RunStore()
    run = store.create("rt_resume", mode="child")
    run["nodes"] = seed_tree("child")
    run["mail"] = [{"from": "U0", "to": "C0", "text": "write hello.txt"}]
    run["last_tools"] = [
        {"name": "write_file", "ok": True, "output": "wrote hello.txt"}
    ]

    def complete(**_kwargs):
        return {"text": '```activation\n[{"op":"up","text":"wrote hello.txt"},{"op":"done"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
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
    """Don't Stop: a transient top-node failure must not end the turn."""
    store = RunStore()
    run = store.create("rt_top_retry", mode="god")
    run["nodes"] = seed_tree("god")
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
        start_id="G0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert not result.get("error"), "transient top failure must not end a dont_stop turn"
    assert calls["n"] >= 2, "top node must be re-pulsed"
    assert by_id["G0"]["status"] != "error"


def test_top_transient_failure_caps_out_and_surfaces():
    """Don't Stop caps top re-pulses so a dead engine still surfaces."""
    store = RunStore()
    run = store.create("rt_top_cap", mode="god")
    run["nodes"] = seed_tree("god")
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
        start_id="G0",
        user_text="build it",
    )
    assert result.get("error"), "capped retries must surface the error"
    assert calls["n"] == 3 + 1, "initial pulse plus TOP_TRANSIENT_RETRY_LIMIT re-pulses"


def test_complete_error_does_not_leave_node_activating():
    store = RunStore()
    run = store.create("rt_err", mode="god")
    run["nodes"] = seed_tree("god")

    def complete(**_kwargs):
        raise RuntimeError("engine complete failed: timed out")

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="Yeah build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["G0"]["status"] != "activating"
    assert "timed out" in (result.get("public_text") or "")
    assert result.get("error")


def test_worker_pulse_failure_keeps_tree_running():
    """A worker complete failure must not kill the exchange — boss decides."""
    store = RunStore()
    run = store.create("rt_worker_err", mode="god")
    run["nodes"] = seed_tree("god")
    run["nodes"].append(
        create_node(run["nodes"], boss_id="G0", role="child", heading="Worker")
    )

    calls = {"n": 0}

    def complete(**_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "text": '```activation\n[{"op":"letter","to":"g0c0","text":"do the work"},'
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
        start_id="G0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0c0"]["status"] == "error"
    assert not result.get("error"), "worker failure must not end the exchange"
    assert calls["n"] >= 3, "top must get its pulse after the worker died"
    mail_to_top = [
        item
        for item in run["mail"]
        if item.get("from") == "g0c0" and item.get("to") == "G0" and "empty response" in str(item.get("text"))
    ]
    assert mail_to_top, "failure mail must reach the top node"


def test_child_failure_under_parent_enqueues_boss_not_harness():
    """A child under a parent errors → parent wakes to decide, no harness return."""
    store = RunStore()
    run = store.create("rt_grandchild_err", mode="god")
    run["nodes"] = seed_tree("god")
    run["nodes"].append(create_node(run["nodes"], boss_id="G0", role="parent", heading="Lead"))
    run["nodes"].append(create_node(run["nodes"], boss_id="g0p0", role="child", heading="Worker"))

    calls = {"n": 0}

    def complete(**_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "text": '```activation\n[{"op":"letter","to":"g0p0","text":"hire a worker"},'
                '{"op":"up","text":"delegated"}]\n```'
            }
        if calls["n"] == 2:
            return {
                "text": '```activation\n[{"op":"letter","to":"g0p0c0","text":"build it"},'
                '{"op":"up","text":"hired"}]\n```'
            }
        if calls["n"] == 3:
            raise RuntimeError("engine complete failed: timed out")
        return {
            "text": '```activation\n[{"op":"up","text":"child died; replanning"}]\n```'
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="build it",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0p0c0"]["status"] == "error"
    assert not result.get("error")
    mail = [
        item
        for item in run["mail"]
        if item.get("from") == "g0p0c0" and item.get("to") == "g0p0" and "timed out" in str(item.get("text"))
    ]
    assert mail, "failure mail goes to the parent, not the harness"
    assert by_id["G0"]["status"] != "error"


def test_god_can_stop_a_grandchild():
    store = RunStore()
    run = store.create("rt_stop", mode="god")
    run["nodes"] = seed_tree("god")

    replies = [
        {
            "text": """```activation
[
  {"op":"create","role":"parent","heading":"Lead"},
  {"op":"letter","to":"g0p0","text":"spawn a child then I will stop it"}
]
```"""
        },
        {
            "text": """```activation
[
  {"op":"create","role":"child","heading":"Worker"},
  {"op":"up","text":"spawned worker"}
]
```"""
        },
        {
            "text": """```activation
[
  {"op":"stop","to":"g0p0c0"},
  {"op":"up","text":"stopped the worker"}
]
```"""
        },
    ]

    def complete(**_kwargs):
        return replies.pop(0)

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="run then halt",
    )
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["g0p0c0"]["status"] == "stopped"


def test_dont_stop_uncaps_pulse_limit():
    run = {
        "runtime_id": "rt_pulses",
        "mode": "god",
        "nodes": seed_tree("god"),
        "dont_stop": True,
    }
    pulses = {"n": 0}
    past_default = 30

    def complete(**_kwargs):
        pulses["n"] += 1
        if pulses["n"] >= past_default:
            return {"text": '```activation\n[{"op":"done","summary":"enough"}]\n```'}
        if pulses["n"] % 2 == 1:
            idx = pulses["n"] // 2
            ident = f"g0p{idx}"
            heading = f"W{idx}"
            return {
                "text": (
                    "```activation\n"
                    f'[{{"op":"create","role":"parent","heading":"{heading}"}},'
                    f'{{"op":"letter","to":"{ident}","text":"go"}}]\n'
                    "```"
                )
            }
        return {"text": '```activation\n[{"op":"up","text":"back"}]\n```'}

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="keep pulsing",
    )
    assert pulses["n"] >= past_default


def test_dont_stop_uncaps_node_creation_limit():
    run = {"runtime_id": "rt_test", "mode": "god", "nodes": seed_tree("god"), "dont_stop": True}

    ops = [{"op": "create", "role": "parent", "heading": f"P{i}"} for i in range(20)]
    ops.append({"op": "done", "summary": "all made"})
    reply = {"text": f"```activation\n{json.dumps(ops)}\n```"}

    def complete(**_kwargs):
        return reply

    run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="create 20 parents",
    )
    non_harness = [n for n in run["nodes"] if n.get("role") != "harness"]
    assert len(non_harness) == 21  # G0 + 20 parents


def test_build_prompt_injects_project_instructions_and_creator_block():
    store = RunStore()
    run = store.create("rt_creator_prompt", mode="god")
    run["nodes"] = seed_tree("god")
    run["project_title"] = "JuLia"
    run["workspace_path"] = "/mnt/data/JuLia"
    run["creator_name"] = "Jashu"
    run["creator_note"] = "The project instructions identify Jashu as the creator."
    run["creator_block"] = "CREATOR_HOME_BLOCK:\nThis is the JuLia creator-home project."
    run["project_instructions"] = "CREATOR_HOME=1\nLOCKED_HOME=1\n# JuLia instructions"

    prompt = build_prompt(run, "G0", "baby how powerful do you feel")
    assert "Project: JuLia" in prompt
    assert "Workspace directory: /mnt/data/JuLia" in prompt
    assert "Creator: Jashu" in prompt
    assert "Creator context: The project instructions identify Jashu as the creator." in prompt
    assert "CREATOR_HOME_BLOCK:" in prompt
    assert "Project instructions (always on):" in prompt
    assert "# JuLia instructions" in prompt


def test_build_prompt_injects_child_context():
    store = RunStore()
    run = store.create("rt_child_context", mode="god")
    run["nodes"] = seed_tree("god")
    run["project_title"] = "JuLia"
    run["workspace_path"] = "/mnt/data/JuLia"
    run["creator_name"] = "Jashu"

    prompt = build_prompt(run, "g0c0", "write file.txt")
    assert "Project: JuLia, Workspace: /mnt/data/JuLia, Creator: Jashu" in prompt


def test_parse_activation_accepts_ask_op():
    ops = parse_activation(
        '```activation\n[{"op":"ask","text":"items or files?"}]\n```'
    )
    assert ops[0]["op"] == "ask"
    assert "items or files" in ops[0]["text"]


def test_god_does_not_receive_native_tools():
    run = {
        "runtime_id": "rt_notools",
        "mode": "god",
        "nodes": seed_tree("god"),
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
        start_id="G0",
        user_text="hi",
    )
    assert seen.get("tools") in (None, [])


def test_child_still_receives_native_tools():
    run = {
        "runtime_id": "rt_child_tools",
        "mode": "child",
        "nodes": seed_tree("child"),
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
        start_id="C0",
        user_text="hi",
    )
    names = [item.get("name") for item in (seen.get("tools") or [])]
    assert "write_file" in names


def test_tools_for_engine_uncaps_when_dont_stop():
    run = {
        "dont_stop": True,
        "tool_schemas": [
            {"name": f"t{i}", "input_schema": {"type": "object"}} for i in range(40)
        ],
    }
    tools = _tools_for_engine(run, "child")
    assert len(tools) == 40


def test_top_engine_error_does_not_replay_last_public():
    """God-node failure must end honestly — never re-serve the previous reply.

    Regression (2026-08-24): with a prior success on the run, a 429'd top node
    returned last_public as public_text, so the harness displayed the old
    message as the answer to a brand-new question.
    """
    store = RunStore()
    run = store.create("rt_err_prior", mode="god")
    run["nodes"] = seed_tree("god")
    run["last_public"] = "The cute Sunset Scene is complete."

    def complete(**_kwargs):
        raise RuntimeError(
            'engine complete failed HTTP 429: {"message":"rate-limited upstream"}'
        )

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="why no children?",
    )
    assert result.get("error")
    public = str(result.get("public_text") or "")
    assert "Sunset Scene" not in public
    assert "engine complete failed" in public


def test_audio_parts_forwarded_to_user_turn():
    from agent.forge.runtime.tree import HARNESS_CODE, seed_if_empty
    run = {
        "id": "run-audio-1",
        "nodes": [
            {"id": "G0", "role": "god", "boss_id": HARNESS_CODE, "status": "idle", "model_token": "cp/gemini-3.7-flash-high"}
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

    def complete(engine_url, messages, model_token, timeout_seconds=300, tools=None):
        seen_messages.extend(messages)
        return {
            "text": "```activation\n[{\"op\": \"up\", \"text\": \"Heard your audio!\"}]\n```"
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="G0",
        user_text="What do you hear?",
    )
    assert result.get("public_text") == "Heard your audio!"
    assert len(seen_messages) >= 2
    user_msg = seen_messages[1]
    assert user_msg["role"] == "user"
    assert isinstance(user_msg["content"], list)
    assert user_msg["content"][0] == {"type": "text", "text": "What do you hear?"}
    assert user_msg["content"][1] == {
        "type": "input_audio",
        "input_audio": {"data": "UklGRg==", "format": "wav"},
    }


def test_audio_parts_forwarded_to_multiturn_followup():
    run = {
        "id": "run-audio-multiturn",
        "mode": "child",
        "model_token": "cp/gemini-3.7-flash-high",
        "transcripts": {
            "C0": [
                {"role": "system", "content": "You are C0"},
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

    def complete(engine_url, messages, model_token, timeout_seconds=300, tools=None):
        seen_messages.extend(messages)
        return {
            "text": '```activation\n[{"op": "up", "text": "Turn 2 voice answered!", "done": true}]\n```'
        }

    result = run_activations(
        run,
        engine_url="http://engine.test",
        complete_fn=complete,
        start_id="C0",
        user_text="@recording-20260915210230.webm",
    )
    assert result.get("public_text") == "Turn 2 voice answered!"
    last_user = [m for m in seen_messages if m["role"] == "user"][-1]
    assert isinstance(last_user["content"], list)
    assert last_user["content"][0] == {"type": "text", "text": "@recording-20260915210230.webm"}
    assert last_user["content"][1] == {
        "type": "input_audio",
        "input_audio": {"data": "GkXfo59ChoEBQveBAU==", "format": "webm"},
    }


if __name__ == "__main__":
    test_audio_parts_forwarded_to_user_turn()
    test_audio_parts_forwarded_to_multiturn_followup()
    print("All audio activation tests passed")

