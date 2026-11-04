"""Regressions for the faults found by the live tests of 2026-10-08 and 2026-11-04.

Each test reproduces a real run's shape with a fake engine (no network).
"""

from __future__ import annotations

import threading
import time

from agent.forge.contract.host_letter_v1 import make_brief
from agent.forge.runtime.activate import (
    EMPTY_REPULSE_LIMIT,
    NODE_FAILURE_LIMIT,
    _tools_for_engine,
    format_work_tools,
    parse_activation,
    run_activations,
    train_push_tool,
)
from agent.forge.runtime.decide import decide_letter
from agent.forge.runtime.run_store import RunStore
from agent.forge.runtime.tree import create_node, get_node, seed_tree

ENGINE = "http://engine.test"
GEMINI = "cp/gemini-3-flash"
EMPTY = 'engine complete failed HTTP 400: {"message":"CLIProxy (cp) returned an empty response."}'


def _brief(runtime_id, latest, *, mode="single", text="hi", **world):
    return make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=runtime_id,
        who={},
        underway={"process": "chat_turn", "mode": mode},
        world={"user_text": text, "model_token": GEMINI, **world},
        latest=latest,
    )


def _say(text, **body):
    return {"kind": "user_said", "body": {"text": text, **body}}


def _results(*rows):
    return {"kind": "tool_finished", "body": {"results": list(rows)}}


def _up(text, done=True):
    flag = "true" if done else "false"
    return {"text": '```activation\n[{"op":"up","text":"%s","done":%s}]\n```' % (text, flag)}


def _status(run, ident):
    return str((get_node(run.get("nodes") or [], ident) or {}).get("status") or "")


def _system(kw):
    return str((kw.get("messages") or [{}])[0].get("content") or "")


def _pairing_ok(messages):
    """Every assistant tool call is answered immediately after it; no orphans."""
    for index, row in enumerate(messages):
        calls = row.get("tool_calls") if row.get("role") == "assistant" else None
        if not calls:
            continue
        want = {call["id"] for call in calls}
        got = set()
        for nxt in messages[index + 1 :]:
            if nxt.get("role") != "tool":
                break
            got.add(nxt.get("tool_call_id"))
        if not want <= got:
            return False
    declared = {c["id"] for r in messages if r.get("role") == "assistant" for c in (r.get("tool_calls") or [])}
    return all(r.get("tool_call_id") in declared for r in messages if r.get("role") == "tool")


# --- Fault 1: the thinking level reaches the engine call -------------------------


def test_query_bar_thinking_reaches_every_n0_call():
    store = RunStore()
    seen: list = []

    def complete(**kw):
        seen.append(kw.get("thinking"))
        return _up("ok")

    first = decide_letter(
        _brief(None, _say("one"), thinking="medium"), store=store, engine_url=ENGINE, complete_fn=complete
    )
    decide_letter(
        _brief(first["runtime_id"], _say("two"), thinking="high"),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    assert seen == ["medium", "high"]


def test_worker_thinking_from_its_heading_reaches_its_call():
    run = {
        "runtime_id": "rt_think_worker",
        "mode": "multi",
        "model_token": GEMINI,
        "thinking": "high",
        "model_availability": {"headings": [{"heading": "lookup", "model": "cp/claude-haiku-5-5", "thinking": "low"}]},
    }
    seen: dict = {}

    def complete(**kw):
        if "You are n0," in _system(kw):
            if "n0" in seen:
                return _up("done")
            seen["n0"] = kw.get("thinking")
            return {"text": '```activation\n[{"op":"create","heading":"lookup","text":"find it"}]\n```'}
        seen["worker"] = (kw.get("model_token"), kw.get("thinking"))
        return _up("found")

    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
    assert seen["n0"] == "high"
    assert seen["worker"] == ("cp/claude-haiku-5-5", "low")


# --- Fault 2: empty replies are bounded, per turn, with a clear message -------------


def test_dont_stop_second_turn_with_empty_replies_settles_quickly():
    """Live 2026-11-04 (lane Q, B1): turn 1 fine, turn 2 blocked by Gemini's
    recitation filter (engine: "returned an empty response"). Forge re-asked
    in 5-try cycles for minutes. Now: one nudged re-pulse, then a clear stop."""
    store = RunStore()
    first = decide_letter(
        _brief(None, _say("Reply with exactly the word: pong"), dont_stop=True),
        store=store,
        engine_url=ENGINE,
        complete_fn=lambda **_kw: _up("pong"),
    )
    sent: list = []

    def blocked(**kw):
        sent.append([dict(m) for m in kw["messages"]])
        raise RuntimeError(EMPTY)

    ask = decide_letter(
        _brief(first["runtime_id"], _say("Write the numbers 1 to 80 as words."), dont_stop=True),
        store=store,
        engine_url=ENGINE,
        complete_fn=blocked,
    )
    assert len(sent) == 1 + EMPTY_REPULSE_LIMIT
    assert "reply was empty" in sent[-1][-1]["content"]  # the re-pulse carries a nudge
    assert [item["kind"] for item in ask["asks"]] == ["blocked"]
    public = ask["public_text"]
    assert "empty reply" in public and "Rephrase" in public
    assert "engine complete failed" not in public
    assert "pong" not in public
    assert ask.get("error")


def test_empty_reply_budget_is_per_turn_not_per_tool_hop():
    """Live 2026-10-08: each `tool_finished` restarted the Don't Stop budget."""
    store = RunStore()
    calls = {"n": 0}

    def complete(**_kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "toolCalls": [
                    {"id": "a", "name": "read_file", "arguments": {"path": "data1.txt"}},
                    {"id": "b", "name": "read_file", "arguments": {"path": "data2.txt"}},
                ]
            }
        raise RuntimeError(EMPTY)

    first = decide_letter(
        _brief(None, _say("sum both"), dont_stop=True), store=store, engine_url=ENGINE, complete_fn=complete
    )
    rid = first["runtime_id"]
    assert [item["kind"] for item in first["asks"]] == ["run_tool", "run_tool"]
    decide_letter(
        _brief(rid, _results({"call_id": "n0::a", "name": "read_file", "output": "value=17"}), dont_stop=True),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    after_first_hop = calls["n"]
    decide_letter(
        _brief(rid, _results({"call_id": "n0::b", "name": "read_file", "output": "value=34"}), dont_stop=True),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    assert after_first_hop == 1 + 1 + EMPTY_REPULSE_LIMIT
    assert calls["n"] == after_first_hop + 1  # budget spent: no re-pulse on the next hop


def test_worker_that_keeps_failing_goes_down_and_the_boss_cannot_loop_on_it():
    store = RunStore()
    pulses = {"n0": 0, "worker": 0}

    def complete(**kw):
        if "You are n0," in _system(kw):
            pulses["n0"] += 1
            if pulses["n0"] > 40:  # old code looped; end it so the test fails instead of hanging
                return _up("gave up")
            if pulses["n0"] == 1:
                return {"text": '```activation\n[{"op":"create","heading":"w","text":"read data1.txt"}]\n```'}
            return {"text": '```activation\n[{"op":"letter","to":"n0.0","text":"try again"}]\n```'}
        pulses["worker"] += 1
        raise RuntimeError(EMPTY)

    ask = decide_letter(
        _brief(None, _say("use a worker"), mode="multi", dont_stop=True),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    assert pulses["worker"] == NODE_FAILURE_LIMIT
    assert pulses["n0"] < 10
    run = store.live(ask["runtime_id"])
    notes = [str(r.get("content")) for r in run["transcripts"]["n0"] if r.get("role") == "user"]
    assert any("down for this turn" in note for note in notes)


# --- Fault 3: parallel tool calls stay paired; nothing in flight is lost ---------------


def test_parallel_calls_stay_declared_and_late_results_land():
    """Live 2026-10-08 (rt_ac4a…): 4 reads, the first result re-pulsed n0 and the
    3 still-running calls were pruned from its own turn."""
    store = RunStore()
    sent: list = []
    step = {"n": 0}

    def complete(**kw):
        sent.append([dict(m) for m in kw["messages"]])
        step["n"] += 1
        if step["n"] == 1:
            return {
                "toolCalls": [
                    {"id": "toolu_1", "name": "read_file", "arguments": {"path": "data1.txt"}},
                    {"id": "toolu_2", "name": "read_file", "arguments": {"path": "data2.txt"}},
                    {"id": "toolu_3", "name": "read_file", "arguments": {"path": "data3.txt"}},
                ]
            }
        if step["n"] == 2:
            return {"text": "data1 is 17; waiting for the other two."}
        return _up("102")

    first = decide_letter(_brief(None, _say("sum three files")), store=store, engine_url=ENGINE, complete_fn=complete)
    rid = first["runtime_id"]
    run = store.live(rid)
    second = decide_letter(
        _brief(rid, _results({"call_id": "n0::toolu_1", "name": "read_file", "output": "value=17"})),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    pulse2 = sent[1]
    assert _pairing_ok(pulse2)
    turn = next(m for m in pulse2 if m.get("role") == "assistant" and m.get("tool_calls"))
    assert [c["id"] for c in turn["tool_calls"]] == ["toolu_1", "toolu_2", "toolu_3"]
    stand_ins = [m for m in pulse2 if m.get("role") == "tool" and "still running" in str(m.get("content"))]
    assert {m["tool_call_id"] for m in stand_ins} == {"toolu_2", "toolu_3"}
    assert all("forge_note" not in m for m in pulse2)  # Forge marks never reach the engine
    assert _status(run, "n0") == "waiting"  # its other two calls are still out
    assert len(run["inflight_tools"]) == 2
    assert "done" not in [item["kind"] for item in second["asks"]]

    third = decide_letter(
        _brief(
            rid,
            _results(
                {"call_id": "n0::toolu_2", "name": "read_file", "output": "value=34"},
                {"call_id": "n0::toolu_3", "name": "read_file", "output": "value=51"},
            ),
        ),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    pulse3 = sent[2]
    assert _pairing_ok(pulse3)
    late = [m for m in pulse3 if m.get("role") == "user" and "[tool results]" in str(m.get("content"))]
    assert late and "value=34" in late[-1]["content"] and "value=51" in late[-1]["content"]
    assert "toolu_2" in late[-1]["content"] and "data2.txt" in late[-1]["content"]
    # No made-up assistant call with empty args for the late results.
    assert not any(
        c.get("arguments") == {} for m in pulse3 if m.get("role") == "assistant" for c in (m.get("tool_calls") or [])
    )
    assert "102" in third["public_text"]
    assert run["inflight_tools"] == []


def test_result_landing_mid_think_keeps_its_full_output():
    """A result parked on the train used to reach the model as 240 chars of LNS."""
    store = RunStore()
    run = store.create("rt_train_full", mode="single")
    first = run_activations(
        run,
        engine_url=ENGINE,
        complete_fn=lambda **_k: {"toolCalls": [{"id": "c1", "name": "read_file", "arguments": {"path": "big.py"}}]},
        start_id="n0",
        user_text="read big.py",
    )
    big = "x" * 3000 + "THE_END"
    train_push_tool(run, "n0", {"call_id": "c1", "name": "read_file", "output": big, "ok": True})
    run["inflight_tools"] = []
    run["waiting_ids"], run["waiting_id"] = [], ""
    for node in run["nodes"]:
        if node["id"] == "n0":
            node["status"] = "queued"
    seen: list = []

    def complete(**kw):
        seen.append(kw["messages"])
        return _up("read it")

    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="read big.py", resume=True)
    assert first["tool_calls"]
    tool_rows = [m for m in seen[0] if m.get("role") == "tool"]
    assert tool_rows and "THE_END" in tool_rows[0]["content"]
    assert _pairing_ok(seen[0])


def test_reused_call_ids_across_pulses_do_not_drop_results():
    """TOOL_CALLS text fallback numbers calls per reply: every pulse said `c1`."""
    store = RunStore()
    run = store.create("rt_ids", mode="single")
    step = {"n": 0}
    sent: list = []

    def complete(**kw):
        sent.append(kw["messages"])
        step["n"] += 1
        if step["n"] == 1:
            return {"text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"a.py"}}]'}
        if step["n"] == 2:
            return {"text": 'TOOL_CALLS: [{"name":"read_file","arguments":{"path":"b.py"}}]'}
        return _up("both read")

    first = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="read a then b")
    run["last_tools"] = [{"call_id": first["tool_calls"][0]["call_id"], "name": "read_file", "output": "A-BODY"}]
    second = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="x", resume=True)
    assert second["tool_calls"][0]["call_id"] != first["tool_calls"][0]["call_id"]
    run["last_tools"] = [{"call_id": second["tool_calls"][0]["call_id"], "name": "read_file", "output": "B-BODY"}]
    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="x", resume=True)
    last = sent[-1]
    assert _pairing_ok(last)
    bodies = [m["content"] for m in last if m.get("role") == "tool"]
    assert "A-BODY" in bodies and "B-BODY" in bodies


def test_reemitted_running_call_is_answered_not_left_open():
    store = RunStore()
    run = store.create("rt_reemit", mode="single")
    first = run_activations(
        run,
        engine_url=ENGINE,
        complete_fn=lambda **_k: {
            "toolCalls": [
                {"id": "c1", "name": "read_file", "arguments": {"path": "a.py"}},
                {"id": "c2", "name": "run_script", "arguments": {"command": "make"}},
            ]
        },
        start_id="n0",
        user_text="build",
    )
    # The fast read lands while `make` still runs; n0 asks for `make` again.
    run["last_tools"] = [{"call_id": first["tool_calls"][0]["call_id"], "name": "read_file", "output": "A"}]
    again = {"toolCalls": [{"id": "c9", "name": "run_script", "arguments": {"command": "make"}}]}
    out = run_activations(
        run, engine_url=ENGINE, complete_fn=lambda **_k: again, start_id="n0", user_text="x", resume=True
    )
    assert out["tool_calls"] == []  # not started twice
    rows = run["transcripts"]["n0"]
    answer = [r for r in rows if r.get("role") == "tool" and r.get("tool_call_id") == "c9"]
    assert answer and "already running" in answer[0]["content"]
    assert _status(run, "n0") == "waiting"  # `make` is still out
    assert [row["name"] for row in run["inflight_tools"]] == ["run_script"]


# --- Fault 6: node cap is told to the node, and the reply is honest ---------------------


def _squares_tree(n0_reply):
    """The live run rt_31cd…: max_nodes=3, n0 tries to create six workers."""
    store = RunStore()
    creates = ",".join(
        '{"op":"create","heading":"%d","text":"You are worker %d. Reply with %d squared."}' % (i, i, i)
        for i in range(1, 7)
    )
    seen: list = []

    def complete(**kw):
        system = _system(kw)
        if "You are n0," in system:
            seen.append(kw["messages"])
            if len(seen) == 1:
                return {"text": "```activation\n[" + creates + "]\n```"}
            return n0_reply(kw)
        import re

        users = " ".join(str(m.get("content") or "") for m in kw["messages"] if m.get("role") == "user")
        found = re.search(r"You are worker (\d+)", users)
        number = int(found.group(1)) if found else 0
        return _up(str(number * number))

    ask = decide_letter(
        _brief(None, _say("Create six worker nodes, numbered 1 to 6."), mode="multi", max_nodes=3, max_pulses=12),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    return ask, seen, store


def test_node_cap_refusal_reaches_the_node_that_hit_it():
    ask, seen, _store = _squares_tree(lambda kw: _up("Workers 1-2 said 1 and 4; I hit the node limit."))
    notes = [str(m.get("content")) for msgs in seen[1:] for m in msgs if m.get("role") == "user"]
    assert any("node limit reached" in note and "max_nodes=3" in note for note in notes)
    assert "node limit" in ask["public_text"]


def test_node_cap_run_never_ends_with_a_worker_report_as_the_reply():
    # n0 never writes to U0 again: it only letters nodes that do not exist.
    ask, _seen, store = _squares_tree(
        lambda kw: {"text": '```activation\n[{"op":"letter","to":"n0.2","text":"you are worker 3"}]\n```'}
    )
    public = ask["public_text"]
    assert public.strip() not in {"1", "4"}
    assert "node limit" in public and "max_nodes=3" in public
    assert "n0.0 reported: 1" in public and "n0.1 reported: 4" in public
    run = store.live(ask["runtime_id"])
    assert run.get("last_public") in (None, "")  # a worker's report never becomes the reply


# --- Side bugs found while reading the pulse loop -------------------------------------------


def test_fatal_top_error_does_not_strand_a_sibling_in_the_same_batch():
    run = {"runtime_id": "rt_fatal_batch", "mode": "multi", "model_token": GEMINI, "nodes": seed_tree("multi")}
    create_node(run["nodes"], boss_id="n0", heading="w")
    for node in run["nodes"]:
        if node["id"] in {"n0", "n0.0"}:
            node["status"] = "queued"
    run["transcripts"] = {
        "n0": [{"role": "system", "content": "s"}, {"role": "user", "content": "go"}],
        "n0.0": [{"role": "system", "content": "s"}, {"role": "user", "content": "work"}],
    }
    run["queue"] = ["n0", "n0.0"]

    def complete(**kw):
        if "You are n0," in _system(kw):
            raise RuntimeError("engine complete failed: timed out")
        return {"toolCalls": [{"id": "c1", "name": "read_file", "arguments": {"path": "x"}}]}

    result = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go", resume=True)
    assert result.get("error")
    status = _status(run, "n0.0")
    assert status not in {"activating", "queued"}
    if status == "waiting":
        assert run["inflight_tools"], "a waiting node must have a ledger row"


def test_child_deleted_in_the_same_batch_cannot_report_to_the_human():
    run = {"runtime_id": "rt_zombie", "mode": "multi", "model_token": GEMINI, "nodes": seed_tree("multi")}
    create_node(run["nodes"], boss_id="n0", heading="w")
    for node in run["nodes"]:
        if node["id"] in {"n0", "n0.0"}:
            node["status"] = "queued"
    run["transcripts"] = {
        "n0": [{"role": "system", "content": "s"}, {"role": "user", "content": "go"}],
        "n0.0": [{"role": "system", "content": "s"}, {"role": "user", "content": "work"}],
    }
    run["queue"] = ["n0", "n0.0"]

    def complete(**kw):
        if "You are n0," in _system(kw):
            return {"text": '```activation\n[{"op":"delete","to":"n0.0"},{"op":"up","text":"cleaned up"}]\n```'}
        return _up("ZOMBIE REPORT")

    result = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go", resume=True)
    assert "ZOMBIE" not in result["public_text"]
    assert not any("ZOMBIE" in str(m.get("text")) for m in run["mail"])


def test_worker_failure_does_not_replay_the_previous_turns_answer():
    store = RunStore()
    run = store.create("rt_stale", mode="multi")
    run["nodes"] = seed_tree("multi")
    run["last_public"] = "OLD ANSWER FROM LAST TURN"
    calls = {"n": 0}

    def complete(**_kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"text": '```activation\n[{"op":"create","heading":"w","text":"do it"}]\n```'}
        if calls["n"] == 2:
            raise RuntimeError("engine complete failed: timed out")
        return _up("the worker timed out; nothing changed")

    result = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="new question")
    assert "OLD ANSWER" not in result["public_text"]


def test_stop_counts_the_tokens_of_the_call_it_abandoned():
    store = RunStore()
    release = threading.Event()
    started = threading.Event()

    def slow(**_kw):
        started.set()
        release.wait(5)
        return {"text": "late", "usage": {"inputTokens": 900, "outputTokens": 100}}

    out: dict = {}
    run = store.create("rt_usage", mode="single")

    def turn():
        out["r"] = run_activations(run, engine_url=ENGINE, complete_fn=slow, start_id="n0", user_text="go")

    worker = threading.Thread(target=turn)
    worker.start()
    assert started.wait(5)
    run["abort_requested"] = True
    worker.join(5)
    assert out["r"].get("aborted")
    release.set()
    deadline = time.time() + 5
    while time.time() < deadline and not (get_node(run["nodes"], "n0") or {}).get("tokens"):
        time.sleep(0.05)
    assert (get_node(run["nodes"], "n0") or {}).get("tokens") == 1000


def test_harness_gone_stops_the_run_and_the_retries():
    store = RunStore()
    run = store.create("rt_gone", mode="single")
    gone = {"flag": False}
    probes: list = []

    def complete(**kw):
        probes.append(kw.get("should_stop"))
        gone["flag"] = True  # the harness closed its request mid-call
        return {"toolCalls": [{"id": "c1", "name": "read_file", "arguments": {"path": "a"}}]}

    result = run_activations(
        run,
        engine_url=ENGINE,
        complete_fn=complete,
        start_id="n0",
        user_text="go",
        should_stop=lambda: gone["flag"],
    )
    assert result.get("aborted")
    assert result["tool_calls"] == []
    assert callable(probes[0]) and probes[0]() is True  # the engine client sees the stop too
    assert run.get("abort_requested")


def test_letters_do_not_resend_the_voice_recording():
    run = {
        "runtime_id": "rt_voice",
        "mode": "multi",
        "model_token": GEMINI,
        "audio_parts": [{"base64": "UklGRg==", "format": "wav"}],
    }
    sent: list = []

    def complete(**kw):
        if "You are n0," in _system(kw):
            sent.append(kw["messages"])
            if len(sent) == 1:
                return {"text": '```activation\n[{"op":"create","heading":"w","text":"transcribe"}]\n```'}
            return _up("done")
        return _up("the worker heard it")

    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="listen")
    letters = [m for m in sent[-1] if m.get("role") == "user" and "from n0.0" in str(m.get("content"))]
    assert letters and all(isinstance(m["content"], str) for m in letters)


# --- Fault 5: Speech: lines and empty activation blocks never reach public_text ----------


def test_empty_activation_block_is_not_part_of_the_reply():
    # Live 2026-10-08 (rt_ac4a…), verbatim shape.
    from agent.forge.runtime.activate import parse_activation

    text = (
        "I've read data1.txt, which has value=17. I can't give the sum yet because the reads "
        "of data2.txt, data3.txt and data4.txt haven't come back.\n\n```activation\n[]\n```"
    )
    ops = parse_activation(text)
    assert ops == [{"op": "up", "text": text.split("\n\n```")[0]}]
    assert parse_activation("```activation\n[]\n```") == []


def test_inline_speech_line_moves_to_the_spoken_digest():
    store = RunStore()
    for reply, shown, spoken in (
        ("7\n\nSpeech: The answer is seven.", "7", "The answer is seven."),
        ("7\n\n**Speech:** The answer is seven.", "7", "The answer is seven."),
        (
            '```activation\n[{"op":"up","text":"Created delta.txt.\\n\\nSpeech: I created it.","done":true}]\n```',
            "Created delta.txt.",
            "I created it.",
        ),
    ):
        ask = decide_letter(
            _brief(None, _say("q")), store=store, engine_url=ENGINE, complete_fn=lambda r=reply, **_kw: {"text": r}
        )
        assert ask["public_text"] == shown
        assert ask["speech_text"] == spoken


def test_speech_word_inside_a_document_is_left_alone():
    from agent.forge.runtime.activate import parse_activation

    text = "Outline.\n\nSpeech: the opening line goes here.\n\nThen the body."
    assert parse_activation(text) == [{"op": "up", "text": text}]


def test_broken_activation_json_still_yields_the_reply_not_raw_json():
    """Live rt_dd647ab9…: raw quotes inside `text` made the block invalid JSON
    and the human got the whole ```activation block as the answer."""
    from agent.forge.runtime.activate import parse_activation

    text = (
        '```activation\n[{"op":"up","speech":"Short spoken version.","text":"### Title\\n\\n'
        'Why "Living on Their Own" Is Not an Available Choice\\n\\nEnd.","done":true}]\n```'
    )
    ops = parse_activation(text)
    assert len(ops) == 1 and ops[0]["op"] == "up"
    assert ops[0]["text"] == '### Title\n\nWhy "Living on Their Own" Is Not an Available Choice\n\nEnd.'
    assert ops[0]["speech"] == "Short spoken version."
    assert ops[0].get("done") is True


# --- fix sweep 2026-11-04 (F2): stray backslashes in model JSON ---


def test_stray_backslash_escapes_do_not_drop_the_reply_or_the_other_ops():
    # Live: the model wrote `\forty-three` (the valid JSON escape \f = form feed).
    live = '```activation\n[{"op":"up","text":"The total is \\forty-three units","done":true}]\n```'
    (op,) = parse_activation(live)
    assert op["text"] == "The total is \\forty-three units"
    assert "\x0c" not in op["text"]

    # An invalid escape used to break the whole block: the letter op vanished
    # and only a salvaged `up` was left.
    two = (
        '```activation\n[{"op":"up","text":"cost \\$5 and \\(x\\)","done":true},'
        '{"op":"letter","to":"n1","text":"go \\q"}]\n```'
    )
    ops = parse_activation(two)
    assert [o["op"] for o in ops] == ["up", "letter"]
    assert ops[0]["text"] == "cost \\$5 and \\(x\\)"
    assert ops[1]["to"] == "n1" and ops[1]["text"] == "go \\q"

    # A lone surrogate must not reach the UTF-8 encoder.
    (lone,) = parse_activation('```activation\n[{"op":"up","text":"x \\ud800 y","done":true}]\n```')
    lone["text"].encode("utf-8")

    # Valid escapes still decode.
    (ok,) = parse_activation('```activation\n[{"op":"up","text":"a \\"b\\"\\nc \\\\ d","done":true}]\n```')
    assert ok["text"] == 'a "b"\nc \\ d'


def test_prompt_tool_list_names_tools_only_while_native_schemas_keep_descriptions():
    rows = [
        {
            "name": "read_file",
            "args": "path, max_chars",
            "why": "Read a file from workspace. A long description the schema already carries.",
            "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}},
        }
    ]
    run = {"tool_schemas": rows}
    listed = format_work_tools(run)
    assert listed.startswith("- read_file(")
    assert "Read a file" not in listed
    sent = _tools_for_engine(run)
    assert sent[0]["description"].startswith("Read a file from workspace")


RATE = 'engine complete failed HTTP 429: {"message":"rate limit exceeded"}'


def test_dont_stop_survives_rate_limit_bursts_between_good_pulses():
    """Review 2026-11-04: the per-turn budget made a long Don't Stop turn end
    after a few separate rate-limit bursts. Only a consecutive streak counts."""
    from agent.forge.runtime.activate import TOP_TRANSIENT_RETRY_LIMIT

    store = RunStore()
    script = (
        [RuntimeError(RATE)] * TOP_TRANSIENT_RETRY_LIMIT
        + [{"toolCalls": [{"id": "a", "name": "read_file", "arguments": {"path": "x.txt"}}]}]
        + [RuntimeError(RATE)] * TOP_TRANSIENT_RETRY_LIMIT
        + [_up("all done")]
    )

    def complete(**_kw):
        step = script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    first = decide_letter(
        _brief(None, _say("read x"), dont_stop=True), store=store, engine_url=ENGINE, complete_fn=complete
    )
    assert [item["kind"] for item in first["asks"]] == ["run_tool"]
    second = decide_letter(
        _brief(first["runtime_id"], _results({"call_id": "n0::a", "name": "read_file", "output": "ok"}), dont_stop=True),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    text = " ".join(str(a.get("public_text") or a.get("body", {}).get("text") or a) for a in second["asks"])
    assert "stopped retrying" not in text
    assert "all done" in text
    assert script == []
