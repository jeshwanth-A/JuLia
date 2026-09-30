from agent.forge.contract.host_letter_v1 import make_brief
from agent.forge.runtime.decide import _live_run, decide_letter, parse_native_tool_calls
from agent.forge.runtime.run_store import RunStore


def test_force_compact_folds_transcript_without_engine():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="",
    )
    run = store.live(first["runtime_id"])
    assert run is not None
    run["transcripts"] = {
        "n0": [
            {"role": "system", "content": "sys"},
            *[{"role": "user", "content": f"turn-{i}"} for i in range(16)],
        ]
    }
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"force_compact": True, "auto_compact_percent": 80},
            latest={"kind": "you_may_continue", "body": {"op": "compact"}},
        ),
        store=store,
        engine_url="",
    )
    assert "Compacted" in (ask.get("public_text") or "")
    assert run["transcripts"]["n0"][1]["content"].startswith("[compacted earlier work]")


def test_parse_native_tool_calls_reads_engine_shape():
    calls = parse_native_tool_calls(
        {
            "toolCalls": [
                {"id": "c9", "name": "search_replace", "arguments": {"path": "a.py"}}
            ]
        }
    )
    assert calls == [
        {
            "kind": "run_tool",
            "call_id": "c9",
            "name": "search_replace",
            "args": {"path": "a.py"},
        }
    ]


def test_tool_finished_resumes_when_engine_returns_done():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {"text": '```activation\n[{"op":"up","text":"need tool"}]\n```'},
    )
    rid = first["runtime_id"]

    calls = {"n": 0}

    def complete(**kw):
        calls["n"] += 1
        return {"text": '```activation\n[{"op":"up","text":"done after tool"},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={
                "kind": "tool_finished",
                "body": {"results": [{"call_id": "c1", "name": "echo", "ok": True, "output": "ok"}]},
            },
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert calls["n"] == 1
    assert "done after tool" in (ask.get("public_text") or "")
    mail = (ask.get("runtime") or {}).get("mail") or []
    assert isinstance(mail, list)


def test_human_answered_resumes_activations():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {"text": '```activation\n[{"op":"up","text":"ask"}]\n```'},
    )
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={"kind": "human_answered", "body": {"text": "use dark theme", "irb_id": "irb.a"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {
            "text": '```activation\n[{"op":"up","text":"theme set"},{"op":"done"}]\n```'
        },
    )
    assert "theme set" in (ask.get("public_text") or "")
    mail = (ask.get("runtime") or {}).get("mail") or []
    assert any(item.get("from") == "U0" and "dark theme" in str(item.get("text")) for item in mail)


def test_world_availability_and_thinking_stick_on_the_run():
    store = RunStore()
    seen = {}

    def complete(**kwargs):
        seen["model"] = kwargs.get("model_token")
        seen["timeout"] = kwargs.get("timeout_seconds")
        return {"text": '```activation\n[{"op":"up","text":"ok"},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "plan it",
                "model_token": "cp/gemini-3.7-flash-high",
                "thinking": "high",
                "complete_timeout_seconds": 480,
                "model_availability": {
                    "parent": ["cp/grok-4.6"],
                    "child": ["cp/gemini-3.7-flash-high"],
                    "parent_specializations": {"cp/grok-4.6": "planning"},
                },
            },
            latest={"kind": "user_said", "body": {"text": "plan it"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    run = store.live(ask["runtime_id"])
    assert run["model_token"] == "cp/gemini-3.7-flash-high"
    assert run["thinking"] == "high"
    assert run["complete_timeout_seconds"] == 480
    assert seen["timeout"] == 480
    assert run["model_availability"]["parent"] == ["cp/grok-4.6"]
    assert run["model_availability"]["parent_specializations"]["cp/grok-4.6"] == "planning"
    assert seen["model"] == "cp/gemini-3.7-flash-high"
    by_id = {n["id"]: n for n in run["nodes"]}
    assert by_id["n0"]["model_token"] == "cp/gemini-3.7-flash-high"


def test_tool_finished_resumes_parent_worker_not_p0():
    store = RunStore()
    seen_child = {"ok": False}

    def first_complete(**kwargs):
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        if "You are n0," in system:
            return {
                "text": """```activation
[
  {"op":"create","role":"child","heading":"Writer"},
  {"op":"letter","to":"n0.0","text":"Write hello.txt"}
]
```"""
            }
        return {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"hello.txt","content":"hi"}}]'
            )
        }

    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "write hello.txt", "model_token": "cp/gemini-3.6-flash-high"},
            latest={"kind": "user_said", "body": {"text": "write hello.txt"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=first_complete,
    )
    rid = first["runtime_id"]
    assert store.live(rid)["waiting_id"] == "n0.0"

    def after_tool(**kwargs):
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        if "You are n0.0" in system:
            seen_child["ok"] = True
        return {
            "text": '```activation\n[{"op":"up","text":"wrote hello.txt"},{"op":"done"}]\n```'
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "write hello.txt"},
            latest={
                "kind": "tool_finished",
                "body": {
                    "results": [
                        {
                            "call_id": "c1",
                            "name": "write_file",
                            "ok": True,
                            "output": "wrote hello.txt",
                        }
                    ]
                },
            },
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=after_tool,
    )
    assert seen_child["ok"]
    assert "wrote hello.txt" in (ask.get("public_text") or "")


def test_world_tool_schemas_stick_on_the_run():
    store = RunStore()
    seen = {}

    def complete(**kwargs):
        messages = kwargs.get("messages") or []
        seen["prompt"] = str(messages[0].get("content") or "") if messages else ""
        return {"text": '```activation\n[{"op":"up","text":"ok"},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={
                "user_text": "save a note",
                "model_token": "cp/gemini-3.6-flash-high",
                "thinking": "medium",
                "tool_schemas": [
                    {
                        "name": "create_item",
                        "description": "create a workspace item",
                        "input_schema": {"properties": {"title": {}, "content": {}}},
                    }
                ],
            },
            latest={"kind": "user_said", "body": {"text": "save a note"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    run = store.live(ask["runtime_id"])
    assert run["tool_schemas"][0]["name"] == "create_item"
    assert "create_item" in seen["prompt"]
    assert "Query-bar thinking: medium" in seen["prompt"]


def test_tool_finished_resumes_waiting_child_not_god():
    store = RunStore()
    pulses = []

    def complete(**kwargs):
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        pulses.append(system[:80])
        if "You are n0," in system:
            return {
                "text": """```activation
[
  {"op":"create","role":"child","heading":"Writer"},
  {"op":"letter","to":"n0.0","text":"Write hello.txt with HELLO_PAWS"}
]
```"""
            }
        return {
            "text": (
                "TOOL_CALLS: "
                '[{"name":"write_file","arguments":{"path":"hello.txt","content":"HELLO_PAWS"}}]'
            )
        }

    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "write hello.txt", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "write hello.txt"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert any(item.get("kind") == "run_tool" for item in first["asks"])
    rid = first["runtime_id"]
    run = store.live(rid)
    assert run["waiting_id"] == "n0.0"

    seen_child = {"ok": False}

    def after_tool(**kwargs):
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        pulses.append("resume:" + system[:40])
        if "You are n0.0" in system:
            seen_child["ok"] = True
        return {
            "text": '```activation\n[{"op":"up","text":"wrote hello.txt"},{"op":"done"}]\n```'
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "write hello.txt"},
            latest={
                "kind": "tool_finished",
                "body": {
                    "results": [
                        {
                            "call_id": "c1",
                            "name": "write_file",
                            "ok": True,
                            "output": "wrote hello.txt",
                        }
                    ]
                },
            },
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=after_tool,
    )
    assert "wrote hello.txt" in (ask.get("public_text") or "")
    assert seen_child["ok"]
    assert any(item.startswith("resume:") for item in pulses)


def test_followup_user_said_does_not_send_trailing_model_turn():
    store = RunStore()
    last_roles = []

    def complete(**kwargs):
        rows = list(kwargs.get("messages") or [])
        last_roles.append(rows[-1].get("role") if rows else None)
        return {"text": '```activation\n[{"op":"up","text":"ok"},{"op":"done"}]\n```'}

    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "make a red button", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "make a red button"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "now make it blue", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "now make it blue"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert last_roles == ["user", "user"]


def test_all_top_node_ups_reach_public_text():
    """Two ups in one fence: both must ship, not last-up-wins."""
    store = RunStore()
    pulses = {"n": 0}

    def complete(**_kwargs):
        pulses["n"] += 1
        return {
            "text": (
                "```activation\n"
                '[{"op":"up","text":"Hey! Fora here."},'
                '{"op":"up","text":"Ready when you are.","done":true}]\n'
                "```"
            )
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi fora"},
            latest={"kind": "user_said", "body": {"text": "hi fora"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    spoken = str(ask.get("public_text") or "")
    assert "Hey! Fora here." in spoken
    assert "Ready when you are." in spoken
    assert spoken.index("Hey! Fora here") < spoken.index("Ready when you are")
    assert pulses["n"] == 1


def test_lone_top_up_does_not_repulse():
    """An up to the user without done is the message. Do not write a second letter."""
    store = RunStore()
    pulses = {"n": 0}

    def complete(**_kwargs):
        pulses["n"] += 1
        if pulses["n"] == 1:
            return {
                "text": '```activation\n[{"op":"up","text":"Hey! Fora here, ready when you are."}]\n```'
            }
        return {
            "text": '```activation\n[{"op":"up","text":"second letter"},{"op":"done"}]\n```'
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi fora"},
            latest={"kind": "user_said", "body": {"text": "hi fora"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    spoken = str(ask.get("public_text") or "")
    assert pulses["n"] == 1
    assert "Hey! Fora here, ready when you are." in spoken
    assert "second letter" not in spoken


def test_top_up_speech_digest_reaches_ask():
    """`speech` on the top up is the read-aloud version; text stays the output."""
    store = RunStore()
    pulses = {"n": 0}

    def complete(**_kwargs):
        pulses["n"] += 1
        return {
            "text": (
                "```activation\n"
                '[{"op":"up","text":"## Done\\n\\n- fixed `a.py`\\n- tests pass",'
                '"speech":"Fixed a dot pie and the tests pass now.","done":true}]\n'
                "```"
            )
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "fix it"},
            latest={"kind": "user_said", "body": {"text": "fix it"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert "fixed `a.py`" in str(ask.get("public_text") or "")
    assert ask.get("speech_text") == "Fixed a dot pie and the tests pass now."


def test_ask_has_empty_speech_when_model_omits_it():
    """No speech field → harness-side fallback handles it; letter stays valid."""
    store = RunStore()

    def complete(**_kwargs):
        return {"text": '```activation\n[{"op":"up","text":"All good.","done":true}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert ask.get("speech_text") == ""
    assert ask.get("public_text") == "All good."


def test_stale_speech_does_not_survive_new_human_input():
    """A prior turn's digest must never be spoken for a later reply."""
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "one"},
            latest={"kind": "user_said", "body": {"text": "one"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **_k: {
            "text": (
                "```activation\n"
                '[{"op":"up","text":"First answer.","speech":"Spoken first answer.","done":true}]\n'
                "```"
            )
        },
    )
    assert first.get("speech_text") == "Spoken first answer."
    second = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "two"},
            latest={"kind": "user_said", "body": {"text": "two"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **_k: {
            "text": '```activation\n[{"op":"up","text":"Second answer.","done":true}]\n```'
        },
    )
    assert second.get("public_text") == "Second answer."
    assert second.get("speech_text") == ""


def test_question_up_does_not_repulse_top():
    """A '?' up is already asking the user. Do not poke n0 again this turn."""
    store = RunStore()
    pulses = {"n": 0}

    def complete(**_kwargs):
        pulses["n"] += 1
        if pulses["n"] == 1:
            return {
                "text": '```activation\n[{"op":"up","text":"Hello! What kind of model?"}]\n```'
            }
        return {
            "text": '```activation\n[{"op":"up","text":"To get started on your 3D model."},{"op":"done"}]\n```'
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "hi fora"},
            latest={"kind": "user_said", "body": {"text": "hi fora"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    spoken = str(ask.get("public_text") or "")
    assert pulses["n"] == 1
    assert "Hello! What kind of model?" in spoken
    assert "To get started" not in spoken
    kinds = {str(item.get("kind")) for item in ask.get("asks") or []}
    assert "done" in kinds


def test_ask_human_public_text_keeps_earlier_ups():
    """Two ups in one fence, last one a question: chat still gets both."""
    store = RunStore()

    def complete(**_kwargs):
        return {
            "text": (
                "```activation\n"
                '[{"op":"up","text":"Hello! I\'m ready to help."},'
                '{"op":"up","text":"What kind of model?"}]\n'
                "```"
            )
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "hi fora"},
            latest={"kind": "user_said", "body": {"text": "hi fora"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    spoken = str(ask.get("public_text") or "")
    assert "Hello! I'm ready to help." in spoken
    assert "What kind of model?" in spoken
    assert spoken.index("Hello! I'm ready") < spoken.index("What kind of model")
    kinds = {str(item.get("kind")) for item in ask.get("asks") or []}
    assert "done" in kinds


def test_engine_error_surfaces_public_text():
    store = RunStore()

    def complete(**_kwargs):
        raise RuntimeError("engine complete failed: timed out")

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "Yeah build it"},
            latest={"kind": "user_said", "body": {"text": "Yeah build it"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    assert ask.get("public_text")
    assert "timed out" in str(ask.get("public_text") or ask.get("error") or "")
    assert any(item.get("kind") == "blocked" for item in ask.get("asks") or [])
    by_id = {n["id"]: n for n in (ask.get("runtime") or {}).get("nodes") or []}
    assert by_id.get("n0", {}).get("status") != "activating"


def test_decide_does_not_close_a_tree_with_bare_ok():
    from agent.forge.runtime.decide import _user_facing_text

    run = {
        "last_public": "Started Chess Arena in chess/.",
        "mail": [{"from": "n0", "to": "U0", "text": "Started Chess Arena in chess/."}],
        "activations": [{"op": "create"}, {"op": "up", "text": "ok"}],
        "nodes": [],
    }
    assert _user_facing_text(run, "ok") == "Started Chess Arena in chess/."
    assert _user_facing_text(run, "") == "Started Chess Arena in chess/."


def test_decide_does_not_ok_done_while_a_sibling_is_queued():
    store = RunStore()
    pulses = {"n": 0}

    def complete(**kwargs):
        pulses["n"] += 1
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        if "You are n0," in system:
            return {
                "text": """```activation
[
  {"op":"create","role":"child","heading":"engine"},
  {"op":"create","role":"child","heading":"ui"},
  {"op":"letter","to":"n0.0","text":"write engine"},
  {"op":"letter","to":"n0.1","text":"write ui"}
]
```"""
            }
        if "You are n0.0" in system:
            return {
                "text": (
                    "TOOL_CALLS: "
                    '[{"name":"write_file","arguments":{"path":"e.js","content":"1"}}]'
                )
            }
        if "You are n0.1" in system:
            return {
                "text": (
                    "TOOL_CALLS: "
                    '[{"name":"write_file","arguments":{"path":"ui.js","content":"2"}}]'
                )
            }
        return {"text": '```activation\n[{"op":"up","text":"ok"}]\n```'}

    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "chess site", "model_token": "gb/grok-4.6"},
            latest={"kind": "user_said", "body": {"text": "chess site"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    kinds = {str(item.get("kind")) for item in first.get("asks") or []}
    assert "run_tool" in kinds
    assert "done" not in kinds
    run = store.live(first["runtime_id"])
    waiting = set(run.get("waiting_ids") or []) | {run.get("waiting_id")}
    queued = set(run.get("queue") or [])
    assert "n0.0" in waiting or "n0.0" in queued
    assert "n0.1" in waiting or "n0.1" in queued

    def after_first_child(**kwargs):
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        if "You are n0.0" in system:
            return {"text": '```activation\n[{"op":"up","text":"engine written"}]\n```'}
        if "You are n0.1" in system:
            return {
                "text": (
                    "TOOL_CALLS: "
                    '[{"name":"write_file","arguments":{"path":"ui.js","content":"2"}}]'
                )
            }
        return {"text": '```activation\n[{"op":"up","text":"ok"}]\n```'}

    second = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "chess site"},
            latest={
                "kind": "tool_finished",
                "body": {
                    "results": [
                        {
                            "call_id": "c1",
                            "name": "write_file",
                            "ok": True,
                            "output": "wrote e.js",
                        }
                    ]
                },
            },
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=after_first_child,
    )
    kinds2 = {str(item.get("kind")) for item in second.get("asks") or []}
    assert "done" not in kinds2
    live = store.live(first["runtime_id"])
    waiting2 = set(live.get("waiting_ids") or []) | {live.get("waiting_id")}
    assert "n0.1" in waiting2 or "run_tool" in kinds2
    assert (second.get("public_text") or "") != "ok"


def test_snapshot_includes_mail():
    store = RunStore()
    store.create("rt_x", mode="single")
    run = store.live("rt_x")
    run["mail"] = [{"from": "n0", "to": "U0", "text": "hi"}]
    snap = store.snapshot("rt_x")
    assert snap["mail"][0]["text"] == "hi"


def test_no_engine_tool_finished_stays_stub():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
    )
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={},
            latest={"kind": "tool_finished", "body": {"output": "file-ok"}},
        ),
        store=store,
    )
    assert ask["public_text"] == "file-ok"
    assert any(item.get("kind") == "done" for item in ask["asks"])


def test_no_engine_human_answered_stays_done():
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
    )
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={},
            latest={"kind": "human_answered", "body": {"text": "ok"}},
        ),
        store=store,
    )
    assert any(item.get("kind") == "done" for item in ask["asks"])


def test_decide_letter_transfers_project_instructions_and_creator_context():
    store = RunStore()
    seen = {}

    def complete(**kwargs):
        messages = kwargs.get("messages") or []
        seen["prompt"] = str(messages[0].get("content") or "") if messages else ""
        return {"text": '```activation\n[{"op":"up","text":"Hello Jashu!"},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p"},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "hi fora",
                "project_title": "JuLia",
                "workspace_path": "/mnt/data/JuLia",
                "creator_name": "Jashu",
                "creator_note": "The project instructions identify Jashu as the creator.",
                "creator_block": "CREATOR_HOME_BLOCK:\nThis is the JuLia creator-home project.",
                "project_instructions": "CREATOR_HOME=1\nLOCKED_HOME=1\n# JuLia instructions",
            },
            latest={"kind": "user_said", "body": {"text": "hi fora"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    run = store.live(ask["runtime_id"])
    assert run["project_title"] == "JuLia"
    assert run["workspace_path"] == "/mnt/data/JuLia"
    assert run["creator_name"] == "Jashu"
    assert run["creator_block"] == "CREATOR_HOME_BLOCK:\nThis is the JuLia creator-home project."
    assert run["project_instructions"] == "CREATOR_HOME=1\nLOCKED_HOME=1\n# JuLia instructions"
    assert "Creator: Jashu" in seen["prompt"]
    assert "CREATOR_HOME_BLOCK:" in seen["prompt"]
    assert "# JuLia instructions" in seen["prompt"]


def test_decide_resumes_known_runtime_after_new_run_store_instance(tmp_path):
    store1 = RunStore(root=tmp_path)
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "start job"},
            latest={"kind": "user_said", "body": {"text": "start job"}},
        ),
        store=store1,
        engine_url="",
    )
    rid = first["runtime_id"]
    assert rid.startswith("rt_")

    live1 = store1.live(rid)
    assert live1 is not None
    live1["mail"].append({"from": "U0", "to": "n0", "text": "start job"})
    live1["waiting_id"] = "n0"
    store1.save(rid)

    del store1

    # 2) Second store instance on same root: tool_finished resumes without being blocked
    store2 = RunStore(root=tmp_path)
    tool_letter = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "multi"},
        world={"user_text": "start job"},
        latest={
            "kind": "tool_finished",
            "body": {
                "results": [{"call_id": "c1", "name": "echo", "ok": True, "output": "tool done"}],
            },
        },
    )
    ask2 = decide_letter(tool_letter, store=store2, engine_url="")
    assert ask2.get("error") != "unknown_runtime_id"
    assert not any(
        a.get("kind") == "blocked" and "unknown runtime_id" in str(a.get("reason", ""))
        for a in ask2.get("asks", [])
    )
    snap2 = store2.snapshot(rid)
    node_ids = {n["id"] for n in snap2["nodes"]}
    assert {"U0", "n0"} <= node_ids
    assert snap2["waiting_id"] == "n0"
    assert any(m.get("text") == "start job" for m in snap2["mail"])

    # 3) Third store instance: user_said with the known runtime_id preserves existing tree
    store3 = RunStore(root=tmp_path)
    user_letter = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "multi"},
        world={"user_text": "second query"},
        latest={"kind": "user_said", "body": {"text": "second query"}},
    )
    ask3 = decide_letter(user_letter, store=store3, engine_url="")
    assert ask3["runtime_id"] == rid
    snap3 = store3.snapshot(rid)
    node_ids_3 = {n["id"] for n in snap3["nodes"]}
    assert {"U0", "n0"} <= node_ids_3
    assert any(m.get("text") == "start job" for m in snap3["mail"])


def test_tool_finished_on_unknown_runtime_is_blocked(tmp_path):
    store = RunStore(root=tmp_path)
    tool_letter = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id="rt_missing",
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "single"},
        world={},
        latest={
            "kind": "tool_finished",
            "body": {
                "results": [{"call_id": "c1", "name": "echo", "ok": True, "output": "tool done"}],
            },
        },
    )
    ask = decide_letter(tool_letter, store=store, engine_url="")
    assert ask.get("error") == "unknown_runtime_id"
    assert any(a.get("kind") == "blocked" for a in ask.get("asks", []))



def test_tool_finished_resumes_known_runtime_after_new_store_instance(tmp_path):
    store1 = RunStore(root=tmp_path)
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hello"},
            latest={"kind": "user_said", "body": {"text": "hello"}},
        ),
        store=store1,
        engine_url="",
    )
    rid = first["runtime_id"]
    live = store1.live(rid)
    assert live is not None
    live["waiting_id"] = "n0"
    live["mail"].append({"from": "U0", "to": "n0", "text": "hello"})
    store1.snapshot(rid)
    del store1

    store2 = RunStore(root=tmp_path)
    tool_brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "single"},
        world={},
        latest={
            "kind": "tool_finished",
            "body": {
                "results": [
                    {"call_id": "c1", "name": "echo", "ok": True, "output": "ok"}
                ]
            },
        },
    )
    res = decide_letter(tool_brief, store=store2, engine_url="")
    assert res.get("error") != "unknown_runtime_id"
    asks = res.get("asks") or []
    assert not any(a.get("kind") == "blocked" and a.get("reason") == "unknown_runtime_id" for a in asks)

    snap = store2.snapshot(rid)
    assert snap is not None
    assert snap["waiting_id"] == "n0"
    assert any(m.get("from") == "U0" and m.get("to") == "n0" for m in snap["mail"])
    assert any(n.get("id") == "n0" for n in snap["nodes"])


def test_user_said_on_known_persisted_runtime_does_not_mint_new_tree(tmp_path):
    store1 = RunStore(root=tmp_path)
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "first turn"},
            latest={"kind": "user_said", "body": {"text": "first turn"}},
        ),
        store=store1,
        engine_url="",
    )
    rid = first["runtime_id"]
    store1.snapshot(rid)
    del store1

    store3 = RunStore(root=tmp_path)
    second = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "second turn"},
            latest={"kind": "user_said", "body": {"text": "second turn"}},
        ),
        store=store3,
        engine_url="",
    )
    assert second["runtime_id"] == rid
    snap = store3.snapshot(rid)
    assert snap is not None
    node_ids = [n.get("id") for n in snap.get("nodes") or []]
    assert node_ids == ["U0", "n0"]


def test_tool_finished_on_missing_runtime_with_disk_store_blocks(tmp_path):
    store = RunStore(root=tmp_path)
    res = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id="rt_missing",
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={},
            latest={
                "kind": "tool_finished",
                "body": {
                    "results": [
                        {"call_id": "c1", "name": "echo", "ok": True, "output": "ok"}
                    ]
                },
            },
        ),
        store=store,
        engine_url="",
    )
    assert res.get("error") == "unknown_runtime_id"
    asks = res.get("asks") or []
    assert len(asks) > 0
    assert asks[0].get("kind") == "blocked"
    assert "unknown" in asks[0].get("reason", "")


def test_question_up_plus_done_becomes_ask_human():
    """Questions are letters. The turn still completes; it does not wait on IRB."""
    store = RunStore()

    def complete(**_kwargs):
        return {
            "text": (
                '```activation\n'
                '[{"op":"up","text":"Keep probe_ping or delete it?"},{"op":"done"}]\n'
                "```"
            )
        }

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "wait", "model_token": "cp/grok-4.5"},
            latest={"kind": "user_said", "body": {"text": "wait"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    kinds = {str(item.get("kind")) for item in ask.get("asks") or []}
    assert "done" in kinds
    assert "ask_human" not in kinds
    assert "Keep probe_ping" in str(ask.get("public_text") or "")


def test_engine_error_after_child_work_keeps_public_text():
    store = RunStore()
    pulses = {"n": 0}

    def complete(**kwargs):
        pulses["n"] += 1
        messages = kwargs.get("messages") or []
        system = str(messages[0].get("content") or "") if messages else ""
        if "You are n0," in system and pulses["n"] == 1:
            return {
                "text": """```activation
[
  {"op":"create","role":"child","heading":"item-creator"},
  {"op":"letter","to":"n0.0","text":"create the item"}
]
```"""
            }
        if "You are n0.0" in system:
            return {
                "text": '```activation\n[{"op":"up","text":"created item X"},{"op":"done"}]\n```'
            }
        raise RuntimeError('engine complete failed HTTP 400: {"message":"Requests ending with a model turn are not supported."}')

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "create item", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "create item"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    public = str(ask.get("public_text") or "")
    assert "created item" in public.lower()
    kinds = {str(item.get("kind")) for item in ask.get("asks") or []}
    assert "blocked" not in kinds


def test_followup_user_said_after_question_reply_gets_fresh_answer():
    """Regression (2026-08-24): a '?' in an earlier reply must not brick the
    session into re-serving that old ask_prompt for every later message."""
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "draw something cute",
                "model_token": "cp/gemini-3.7-flash-high",
            },
            latest={"kind": "user_said", "body": {"text": "draw something cute"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {
            "text": '```activation\n[{"op":"up","text":"The cute Sunset Scene is'
            ' complete. Would you like more?"}]\n```'
        },
    )
    assert first.get("public_text")

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "why no parents or child?",
                "model_token": "cp/gemini-3.7-flash-high",
            },
            latest={"kind": "user_said", "body": {"text": "why no parents or child?"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {
            "text": '```activation\n[{"op":"up","text":"Ha, fair question - it was'
            ' a tiny one-shot job."},{"op":"done"}]\n```'
        },
    )
    public = str(ask.get("public_text") or "")
    assert "fair question" in public
    assert "Would you like more" not in public
    kinds = [str(item.get("kind")) for item in ask.get("asks") or []]
    assert "ask_human" not in kinds


def test_human_answered_clears_stale_question_state():
    """Answering via human_answered must also clear the open question."""
    store = RunStore()
    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "hi", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {
            "text": '```activation\n[{"op":"up","text":"Old prompt. Proceed yes or no?"}]\n```'
        },
    )
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "yes", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "human_answered", "body": {"text": "yes"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=lambda **kw: {
            "text": '```activation\n[{"op":"up","text":"Fresh work done."},{"op":"done"}]\n```'
        },
    )
    public = str(ask.get("public_text") or "")
    assert "Fresh work done" in public
    assert "Old prompt" not in public


def test_engine_error_reply_is_not_the_previous_answer():
    """A failed turn must surface the failure, never dress it up as the
    previous successful reply."""
    store = RunStore()

    def ok(**_kwargs):
        return {
            "text": '```activation\n[{"op":"up","text":"OLD REPLY: scene finished."},'
            '{"op":"done"}]\n```'
        }

    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "make the scene",
                "model_token": "cp/gemini-3.7-flash-high",
            },
            latest={"kind": "user_said", "body": {"text": "make the scene"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=ok,
    )

    def dead(**_kwargs):
        raise RuntimeError(
            'engine complete failed HTTP 429: {"message":"Provider returned error"}'
        )

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=first["runtime_id"],
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "now change colors",
                "model_token": "cp/gemini-3.7-flash-high",
            },
            latest={"kind": "user_said", "body": {"text": "now change colors"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=dead,
    )
    public = str(ask.get("public_text") or "")
    assert "OLD REPLY" not in public
    assert "engine complete failed" in public
    kinds = {str(item.get("kind")) for item in ask.get("asks") or []}
    assert "blocked" in kinds



def test_decide_letter_transfers_project_goals_and_work_state():
    store = RunStore()
    seen = {}

    def complete(**kwargs):
        messages = kwargs.get("messages") or []
        seen["prompt"] = str(messages[0].get("content") or "") if messages else ""
        return {"text": '```activation\n[{"op":"up","text":"Working."},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p"},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "continue the mission",
                "project_goals": "Ship the goals pipe end to end.",
                "work_state": "Left off after the write path went green.",
            },
            latest={"kind": "user_said", "body": {"text": "continue the mission"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    run = store.live(ask["runtime_id"])
    assert run["project_goals"] == "Ship the goals pipe end to end."
    assert run["work_state"] == "Left off after the write path went green."
    assert "Project goals" in seen["prompt"]
    assert "Ship the goals pipe end to end." in seen["prompt"]
    assert "Where you left off" in seen["prompt"]
    assert "Left off after the write path went green." in seen["prompt"]


def test_decide_letter_transfers_abilities_note_to_prompt():
    store = RunStore()
    seen = {}

    def complete(**kwargs):
        messages = kwargs.get("messages") or []
        seen["prompt"] = str(messages[0].get("content") or "") if messages else ""
        return {"text": '```activation\n[{"op":"up","text":"Hands on."},{"op":"done"}]\n```'}

    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p"},
            underway={"process": "chat_turn", "mode": "multi"},
            world={
                "user_text": "what can I do",
                "abilities_note": (
                    "YOUR HANDS THIS SHIFT (abilities actually on):\n"
                    "- Don't Stop is ON: no ceilings on this run.\n"
                    "- You maintain your own mission."
                ),
            },
            latest={"kind": "user_said", "body": {"text": "what can I do"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    run = store.live(ask["runtime_id"])
    assert "Don't Stop is ON" in run["abilities_note"]
    assert "YOUR HANDS THIS SHIFT" in seen["prompt"]


def test_user_said_while_busy_parks_on_the_train():
    from agent.forge.runtime.activate import train_peek

    store = RunStore()
    pulsed = {"n": 0}

    def complete(**_kwargs):
        pulsed["n"] += 1
        return {"text": '```activation\n[{"op":"up","text":"thinking"}]\n```'}

    first = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "first", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "first"}},
        ),
        store=store,
        engine_url="http://engine.test",
        complete_fn=complete,
    )
    run = store.live(first["runtime_id"])
    assert run is not None
    for node in run["nodes"]:
        if node.get("id") == "n0":
            node["status"] = "activating"
    pulsed["n"] = 0
    # A pulse for this run is live on another HTTP thread.
    with _live_run(first["runtime_id"]):
        ask = decide_letter(
            make_brief(
                harness_id="fora",
                agent_id="forge",
                runtime_id=first["runtime_id"],
                who={},
                underway={"process": "chat_turn", "mode": "single"},
                world={"user_text": "second", "model_token": "cp/gemini-3.7-flash-high"},
                latest={"kind": "user_said", "body": {"text": "second"}},
            ),
            store=store,
            engine_url="http://engine.test",
            complete_fn=complete,
        )
    assert pulsed["n"] == 0
    assert "Queued" in str(ask.get("public_text") or "")
    parked = train_peek(run, "n0")
    assert any("second" in str(item.get("text") or "") for item in parked)
    assert ask.get("runtime", {}).get("trains")


def test_decide_letter_records_latest_kind_on_the_run():
    store = RunStore()
    ask = decide_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "hi", "model_token": "cp/gemini-3.7-flash-high"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        store=store,
        engine_url="",
        complete_fn=None,
    )
    live = store.live(ask["runtime_id"])
    assert live is not None and live.get("latest_kind") == "user_said"
