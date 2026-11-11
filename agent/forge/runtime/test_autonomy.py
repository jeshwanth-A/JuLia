"""Regressions for long autonomous runs (2026-11-11 sweep).

Fake engine, no network.
"""

from __future__ import annotations

from agent.forge.runtime.activate import (
    REPEAT_GIVE_UP,
    REPEAT_LIMIT,
    _tool_output_text,
    run_activations,
)
from agent.forge.runtime.run_store import RunStore

ENGINE = "http://engine.test"


def _read_call(n):
    return {"toolCalls": [{"id": f"c{n}", "name": "read_file", "arguments": {"path": "notes.md"}}]}


def test_identical_call_loop_is_blocked_then_stopped():
    """A worker read one file 886 times (live run 2026-09-19)."""
    store = RunStore()
    run = store.create("rt_loop", mode="single")
    step = {"n": 0}

    def complete(**_kw):
        step["n"] += 1
        return _read_call(step["n"])

    out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="read it")
    executed = 0
    for _ in range(40):
        if not out["tool_calls"]:
            break
        executed += len(out["tool_calls"])
        run["last_tools"] = [
            {"call_id": c["call_id"], "name": "read_file", "ok": True, "output": "SAME BODY"}
            for c in out["tool_calls"]
        ]
        out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="x", resume=True)
    assert executed == REPEAT_LIMIT  # only the first three really ran
    assert step["n"] <= REPEAT_LIMIT + REPEAT_GIVE_UP + 2  # bounded model calls
    rows = run["transcripts"]["n0"]
    assert any("[repeat blocked]" in str(r.get("content")) for r in rows if r.get("role") == "tool")
    assert "stopped" in out["public_text"]


def test_different_calls_reset_the_streak():
    store = RunStore()
    run = store.create("rt_alt", mode="single")
    paths = ["a", "a", "b", "a", "a", "b"]
    step = {"n": 0}

    def complete(**_kw):
        i = step["n"]
        step["n"] += 1
        if i >= len(paths):
            return {"text": '```activation\n[{"op":"up","text":"done","done":true}]\n```'}
        return {"toolCalls": [{"id": f"c{i}", "name": "read_file", "arguments": {"path": paths[i]}}]}

    out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
    executed = 0
    while out["tool_calls"]:
        executed += len(out["tool_calls"])
        run["last_tools"] = [
            {"call_id": c["call_id"], "name": "read_file", "ok": True, "output": "x"} for c in out["tool_calls"]
        ]
        out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="x", resume=True)
    assert executed == len(paths)


def test_tool_output_keeps_tail_and_drops_base64():
    body = "HEAD\n" + ("x" * 50_000) + "\nFAILED tests/test_a.py::test_b - AssertionError"
    text = _tool_output_text(body)
    assert text.startswith("HEAD") and text.endswith("AssertionError")
    assert "chars cut from the middle" in text
    img = "see data:image/png;base64," + ("A" * 5000) + " end"
    assert "base64 data" in _tool_output_text(img) and "AAAA" * 100 not in _tool_output_text(img)


def test_compaction_keeps_task_paths_and_newest_work():
    from agent.forge.runtime.compact import compact_messages

    rows = [{"role": "system", "content": "sys"}, {"role": "user", "content": "TASK: port the parser to Rust"}]
    for i in range(80):
        rows.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "name": "read_file", "arguments": {"path": f"src/file_{i}.py"}}]})
        rows.append({"role": "tool", "name": "read_file", "tool_call_id": f"c{i}", "content": "body " * 50})
    first, _ = compact_messages(rows)
    text = first[1]["content"]
    assert "TASK: port the parser to Rust" in text
    assert "src/file_" in text  # args survive
    # Second fold keeps the task and the earlier digest.
    more = first + [{"role": "user", "content": "also add tests"}]
    for i in range(80, 100):
        more.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "name": "read_file", "arguments": {"path": f"src/file_{i}.py"}}]})
        more.append({"role": "tool", "name": "read_file", "tool_call_id": f"c{i}", "content": "x"})
    second, _ = compact_messages(more)
    text2 = second[1]["content"]
    assert "TASK: port the parser to Rust" in text2 and "also add tests" in text2
    assert "src/file_8" in text2


def test_old_tool_results_are_cleared_but_paired():
    from agent.forge.runtime.compact import clear_old_tool_results

    rows = []
    for i in range(10):
        rows.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "name": "read_file"}]})
        rows.append({"role": "tool", "name": "read_file", "tool_call_id": f"c{i}", "content": "y" * 5000})
    assert clear_old_tool_results(rows, keep=6) == 4
    assert rows[1]["content"].startswith("[cleared old result") and rows[1]["tool_call_id"] == "c0"
    assert rows[-1]["content"] == "y" * 5000


def _act(ops):
    import json as _j

    return {"text": "```activation\n" + _j.dumps(ops) + "\n```"}


def test_dont_stop_progress_note_does_not_end_the_run():
    store = RunStore()
    run = store.create("rt_keep", mode="single")
    run["dont_stop"] = True
    replies = [
        _act([{"op": "up", "text": "Read the files. Next I'll edit the parser."}]),
        {"toolCalls": [{"id": "c1", "name": "write_file", "arguments": {"path": "p.py"}}]},
    ]
    step = {"n": 0}

    def complete(**_kw):
        step["n"] += 1
        return replies[min(step["n"] - 1, len(replies) - 1)]

    out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="port it")
    assert step["n"] == 2 and out["tool_calls"], "n0 was re-pulsed and kept working"


def test_dont_stop_ends_on_done_or_question():
    for final in (
        [{"op": "up", "text": "All done and verified.", "done": True}],
        [{"op": "up", "text": "Which database should I use?"}],
    ):
        store = RunStore()
        run = store.create("rt_end", mode="single")
        run["dont_stop"] = True
        step = {"n": 0}

        def complete(**_kw):
            step["n"] += 1
            return _act(final)

        run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
        assert step["n"] == 1


def test_dont_stop_idle_nudges_are_bounded():
    from agent.forge.runtime.activate import IDLE_NUDGE_LIMIT

    store = RunStore()
    run = store.create("rt_idle", mode="single")
    run["dont_stop"] = True
    step = {"n": 0}

    def complete(**_kw):
        step["n"] += 1
        return _act([{"op": "up", "text": f"thinking {step['n']}"}])

    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
    assert step["n"] == 1 + IDLE_NUDGE_LIMIT


def test_engine_client_retries_503_and_unreachable_engine():
    import io
    from urllib.error import HTTPError, URLError

    from agent.forge.engine_client import complete

    script = [
        HTTPError("u", 503, "busy", {}, io.BytesIO(b'{"message":"overloaded"}')),
        URLError(ConnectionRefusedError(111, "refused")),
    ]

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(_req, timeout=None):
        if script:
            raise script.pop(0)
        return _Resp(b'{"text":"ok"}')

    out = complete(
        engine_url=ENGINE, messages=[{"role": "user", "content": "hi"}], model_token="cp/x",
        opener=opener, sleeper=lambda _s: None,
    )
    assert out["text"] == "ok" and script == []


def test_context_overflow_compacts_and_retries_once():
    store = RunStore()
    run = store.create("rt_over", mode="single")
    step = {"n": 0}

    def complete(**_kw):
        step["n"] += 1
        if step["n"] == 1:
            raise RuntimeError('engine complete failed HTTP 400: {"message":"prompt is too long: 250000 tokens"}')
        return _act([{"op": "up", "text": "ok", "done": True}])

    out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
    assert step["n"] == 2 and "ok" in out["public_text"]


def test_human_letter_parked_mid_run_reaches_n0():
    from agent.forge.contract.host_letter_v1 import make_brief
    from agent.forge.runtime.decide import decide_letter

    def brief(rid, latest):
        return make_brief(harness_id="fora", agent_id="forge", runtime_id=rid, who={},
                          underway={"process": "chat_turn", "mode": "multi"},
                          world={"user_text": "x", "model_token": "cp/x"}, latest=latest)

    calls = {"n0": 0, "i": 0}

    def model(**kw):
        calls["i"] += 1
        if kw["messages"][0]["content"].startswith("You are n0,"):
            calls["n0"] += 1
            if calls["n0"] == 1:
                return {"text": '```activation\n[{"op":"create","heading":"w","text":"edit files"}]\n```'}
            return {"text": "ack"}
        return {"toolCalls": [{"id": "c1", "name": "read_file", "arguments": {"path": f"f{calls['i']}.py"}}]}

    store = RunStore()
    ask = decide_letter(brief(None, {"kind": "user_said", "body": {"text": "big job"}}), store=store,
                        engine_url=ENGINE, complete_fn=model)
    rid = ask["runtime_id"]
    for hop in range(8):
        if hop == 2:
            decide_letter(brief(rid, {"kind": "user_said", "body": {"text": "switch to g.py", "park": True}}),
                          store=store, engine_url=ENGINE, complete_fn=model)
        res = [{"call_id": c["call_id"], "name": c["name"], "ok": True, "output": "ok"}
               for c in ask["asks"] if c.get("kind") == "run_tool"]
        ask = decide_letter(brief(rid, {"kind": "tool_finished", "body": {"results": res}}), store=store,
                            engine_url=ENGINE, complete_fn=model)
    run = store.live(rid)
    assert calls["n0"] >= 2
    assert not run.get("trains", {}).get("n0")


def test_broken_activation_shows_the_up_text_and_tells_the_node():
    from agent.forge.runtime.activate import parse_activation

    broken = (
        '```activation\n[{"op":"create","heading":"w","text":"TASK FOR CHILD"},'
        '{"op":"up","text":"Hello "human" here","done":true}\n```'
    )
    ops = parse_activation(broken)
    assert [o["op"] for o in ops] == ["create", "up"]
    assert ops[1]["text"] == 'Hello "human" here' and ops[1].get("done")

    store = RunStore()
    run = store.create("rt_broken", mode="single")
    step = {"n": 0}

    def complete(**_kw):
        step["n"] += 1
        return {"text": broken} if step["n"] == 1 else _act([{"op": "up", "text": "fixed", "done": True}])

    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
    notes = [r["content"] for r in run["transcripts"]["n0"] if r.get("role") == "user"]
    assert any("not valid JSON" in str(n) for n in notes)


def test_plan_op_is_kept_and_shown_every_pulse():
    from agent.forge.runtime.activate import build_prompt
    from agent.forge.runtime.tree import get_node

    store = RunStore()
    run = store.create("rt_plan", mode="single")
    out = run_activations(
        run, engine_url=ENGINE, start_id="n0", user_text="go",
        complete_fn=lambda **_k: _act([{"op": "plan", "text": "1. [ ] port lexer"},
                                       {"op": "up", "text": "ok", "done": True}]),
    )
    assert out["public_text"] == "ok"
    assert get_node(run["nodes"], "n0")["plan"] == "1. [ ] port lexer"
    assert "1. [ ] port lexer" in build_prompt(run, "n0", "go")


def test_harness_bookkeeping_is_not_sent_to_the_model():
    text = _tool_output_text({"path": "a", "_cost": {"usd": 1}, "_truth": "x" * 900})
    assert "_cost" not in text and "_truth" not in text and '"path"' in text


def test_done_after_unverified_edit_gets_one_verify_nudge():
    store = RunStore()
    run = store.create("rt_verify", mode="single")
    run["dont_stop"] = True
    script = [
        {"toolCalls": [{"id": "w1", "name": "write_file", "arguments": {"path": "a.py"}}]},
        _act([{"op": "up", "text": "Done.", "done": True}]),
        {"toolCalls": [{"id": "r1", "name": "run_script", "arguments": {"command": "pytest"}}]},
        _act([{"op": "done"}]),
    ]

    def complete(**_kw):
        return script.pop(0)

    out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="fix")
    for _ in range(4):
        if not out["tool_calls"]:
            break
        run["last_tools"] = [{"call_id": c["call_id"], "name": c["name"], "ok": True, "output": "ok"}
                             for c in out["tool_calls"]]
        out = run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="x", resume=True)
    assert script == []  # write, done -> nudged, ran tests, done accepted
