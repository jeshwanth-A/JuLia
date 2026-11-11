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
