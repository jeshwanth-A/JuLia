"""Node lifecycle regressions: park vs live, stale thinks, stop, child tasks, delete."""

from __future__ import annotations

import threading
import time

from agent.forge.contract.host_letter_v1 import make_brief
from agent.forge.runtime.activate import run_activations, train_peek
from agent.forge.runtime.decide import _live_run, decide_letter, run_is_live
from agent.forge.runtime.run_store import RunStore, compact_event
from agent.forge.runtime.tree import get_node

ENGINE = "http://engine.test"
MODEL = "cp/gemini-3.7-flash-high"


def _brief(runtime_id, latest, *, mode="single", text="hi", **world):
    return make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=runtime_id,
        who={},
        underway={"process": "chat_turn", "mode": mode},
        world={"user_text": text, "model_token": MODEL, **world},
        latest=latest,
    )


def _say(text, **body):
    return {"kind": "user_said", "body": {"text": text, **body}}


def _up(text="ok"):
    return {"text": '```activation\n[{"op":"up","text":"%s","done":true}]\n```' % text}


def _tool_call(name="read_file", path="a.py"):
    return {"text": "", "toolCalls": [{"id": "c1", "name": name, "arguments": {"path": path}}]}


def _status(run, ident):
    return str((get_node(run.get("nodes") or [], ident) or {}).get("status") or "")


def test_park_flag_parks_even_when_n0_is_idle():
    """Harness exchange still open (tools running on its side): ride the train."""
    store = RunStore()
    pulsed = {"n": 0}

    def complete(**_kw):
        pulsed["n"] += 1
        return _up("first answer")

    first = decide_letter(_brief(None, _say("first")), store=store, engine_url=ENGINE, complete_fn=complete)
    rid = first["runtime_id"]
    run = store.live(rid)
    pulsed["n"] = 0
    ask = decide_letter(
        _brief(rid, _say("follow-up", park=True)),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    assert pulsed["n"] == 0
    assert ask["asks"][0]["kind"] == "more_world"
    assert any("follow-up" in str(item.get("text")) for item in train_peek(run, "n0"))


def test_park_while_n0_waits_on_live_tools_does_not_fake_lost_results():
    """A follow-up during a live tool must not synthesize `tool result lost`."""
    store = RunStore()
    first = decide_letter(
        _brief(None, _say("read it")),
        store=store,
        engine_url=ENGINE,
        complete_fn=lambda **_kw: _tool_call(),
    )
    rid = first["runtime_id"]
    run = store.live(rid)
    assert _status(run, "n0") == "waiting"
    assert run["inflight_tools"]
    pulsed = {"n": 0}

    def complete(**_kw):
        pulsed["n"] += 1
        return _up()

    decide_letter(
        _brief(rid, _say("also this", park=True)),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    assert pulsed["n"] == 0
    assert _status(run, "n0") == "waiting"
    assert run["inflight_tools"], "live tool rows must survive a parked letter"
    tool_rows = [
        row
        for row in run["transcripts"]["n0"]
        if row.get("role") == "tool" and "result lost" in str(row.get("content"))
    ]
    assert tool_rows == []


def test_stale_activating_after_restart_heals_instead_of_parking_forever():
    store = RunStore()
    first = decide_letter(
        _brief(None, _say("first")), store=store, engine_url=ENGINE, complete_fn=lambda **_kw: _up("a")
    )
    rid = first["runtime_id"]
    run = store.live(rid)
    for node in run["nodes"]:
        if node["id"] == "n0":
            node["status"] = "activating"  # persisted mid-think; process died
    assert not run_is_live(rid)
    ask = decide_letter(
        _brief(rid, _say("second")), store=store, engine_url=ENGINE, complete_fn=lambda **_kw: _up("fresh")
    )
    assert "Queued" not in str(ask.get("public_text"))
    assert "fresh" in str(ask.get("public_text"))
    assert _status(run, "n0") != "activating"


def test_stop_settles_the_tree_and_ignores_late_results():
    store = RunStore()
    first = decide_letter(
        _brief(None, _say("read it")),
        store=store,
        engine_url=ENGINE,
        complete_fn=lambda **_kw: _tool_call(),
    )
    rid = first["runtime_id"]
    run = store.live(rid)
    assert _status(run, "n0") == "waiting"
    stop = decide_letter(
        _brief(rid, {"kind": "you_may_continue", "body": {"op": "abort"}}),
        store=store,
        engine_url=ENGINE,
    )
    assert stop["public_text"] == "Stopped."
    assert _status(run, "n0") == "idle"
    assert run["inflight_tools"] == []
    assert run["waiting_ids"] == []
    pulsed = {"n": 0}

    def complete(**_kw):
        pulsed["n"] += 1
        return _up("after")

    late = decide_letter(
        _brief(
            rid,
            {
                "kind": "tool_finished",
                "body": {"results": [{"call_id": "n0::c1", "name": "read_file", "output": "x", "ok": True}]},
            },
        ),
        store=store,
        engine_url=ENGINE,
        complete_fn=complete,
    )
    assert pulsed["n"] == 0
    assert late["asks"][0]["kind"] == "blocked"
    nxt = decide_letter(_brief(rid, _say("new question")), store=store, engine_url=ENGINE, complete_fn=complete)
    assert pulsed["n"] == 1
    assert "after" in str(nxt.get("public_text"))
    assert not run.get("abort_requested")


def test_stop_interrupts_a_live_engine_call_quickly():
    store = RunStore()
    started = threading.Event()
    release = threading.Event()

    def slow(**_kw):
        started.set()
        release.wait(10)
        return _up("too late")

    result: dict = {}

    def turn():
        result["ask"] = decide_letter(_brief(None, _say("go")), store=store, engine_url=ENGINE, complete_fn=slow)

    worker = threading.Thread(target=turn)
    worker.start()
    assert started.wait(5)
    rid = next(iter(store._runs))
    assert run_is_live(rid)
    t0 = time.time()
    decide_letter(_brief(rid, {"kind": "you_may_continue", "body": {"op": "abort"}}), store=store, engine_url=ENGINE)
    worker.join(5)
    release.set()
    assert not worker.is_alive()
    assert time.time() - t0 < 3
    assert "Stopped." in str(result["ask"].get("public_text"))
    run = store.live(rid)
    assert _status(run, "n0") == "idle"
    assert not run_is_live(rid)


def test_worker_first_turn_is_its_task_letter_not_the_human_request():
    run = {"runtime_id": "rt_child", "mode": "multi", "model_token": MODEL}
    seen: dict = {}

    def complete(**kw):
        msgs = kw["messages"]
        system = str(msgs[0]["content"])
        if "You are n0," in system:
            if "n0" in seen:
                return _up("all done")
            seen["n0"] = True
            return {
                "text": '```activation\n[{"op":"create","heading":"docs","text":"Write docs/README.md only."}]\n```'
            }
        seen["child"] = msgs
        return {"text": '```activation\n[{"op":"up","text":"docs written","done":true}]\n```'}

    run_activations(
        run,
        engine_url=ENGINE,
        complete_fn=complete,
        start_id="n0",
        user_text="Build the whole app with docs and tests",
    )
    child = seen["child"]
    assert child[1]["role"] == "user"
    assert "Write docs/README.md only." in str(child[1]["content"])
    assert "Build the whole app" not in str(child[1]["content"])
    assert "context only" in str(child[0]["content"])


def test_deleted_codes_are_not_reused_and_leave_no_state():
    run = {"runtime_id": "rt_del", "mode": "multi", "model_token": MODEL}
    step = {"n": 0}

    def complete(**kw):
        system = str(kw["messages"][0]["content"])
        if "You are n0," not in system:
            return {"text": "", "toolCalls": [{"id": "c1", "name": "list_dir", "arguments": {"path": "."}}]}
        step["n"] += 1
        if step["n"] == 1:
            return {"text": '```activation\n[{"op":"create","heading":"a","text":"do a"}]\n```'}
        return _up("n0 idle")

    run_activations(run, engine_url=ENGINE, complete_fn=complete, start_id="n0", user_text="go")
    assert _status(run, "n0.0") == "waiting"
    from agent.forge.runtime.activate import apply_ops

    apply_ops(run, "n0", [{"op": "delete", "to": "n0.0"}])
    assert get_node(run["nodes"], "n0.0") is None
    assert "n0.0" not in (run.get("transcripts") or {})
    assert "n0.0" not in (run.get("trains") or {})
    assert all(row.get("node_id") != "n0.0" for row in run.get("inflight_tools") or [])
    assert "n0.0" not in run.get("waiting_ids", [])
    apply_ops(run, "n0", [{"op": "create", "heading": "b", "text": ""}])
    ids = [node["id"] for node in run["nodes"]]
    assert "n0.1" in ids and "n0.0" not in ids


def test_events_cap_huge_tool_output():
    big = "x" * 1_000_000
    event = compact_event(
        {"kind": "tool_finished", "body": {"output": big, "results": [{"call_id": "c1", "output": {"stdout": big}}]}}
    )
    assert len(event["body"]["output"]) < 5000
    assert len(str(event["body"]["results"][0]["output"])) < 5000
    store = RunStore()
    store.create("rt_evt")
    store.append_event("rt_evt", {"kind": "tool_finished", "body": {"output": big}})
    assert len(str(store.live("rt_evt")["events"][-1])) < 6000


def test_parked_letter_during_live_pulse_lands_in_mail_and_train():
    """Concurrent park append is not lost to a copy-then-reassign race."""
    store = RunStore()
    first = decide_letter(_brief(None, _say("hi")), store=store, engine_url=ENGINE, complete_fn=lambda **_kw: _up("a"))
    rid = first["runtime_id"]
    run = store.live(rid)
    before = len(run["mail"])
    with _live_run(rid):
        decide_letter(_brief(rid, _say("parked one")), store=store, engine_url=ENGINE)
    assert len(run["mail"]) == before + 1
    assert run["mail"][-1]["text"] == "parked one"


def _pairing_ok(messages):
    """Every assistant tool call is answered immediately after it."""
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


def test_repair_tool_pairs_moves_late_results_and_stubs_missing():
    from agent.forge.runtime.activate import repair_tool_pairs

    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "go"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "name": "x"}, {"id": "b", "name": "y"}]},
        {"role": "user", "content": "nudge"},  # the real-run shape: user before results
        {"role": "tool", "name": "x", "tool_call_id": "a", "content": "lost"},
        {"role": "tool", "name": "z", "tool_call_id": "ghost", "content": "orphan"},
    ]
    fixed = repair_tool_pairs(messages, missing_note="NOTE")
    assert _pairing_ok(fixed)
    assert [r["role"] for r in fixed] == ["system", "user", "assistant", "tool", "tool", "user", "user"]
    assert fixed[3]["content"] == "lost"
    assert fixed[4]["tool_call_id"] == "b" and fixed[4]["content"] == "NOTE"
    assert fixed[5]["content"] == "nudge"
    assert "orphan" in fixed[6]["content"]
    assert repair_tool_pairs(fixed) == fixed  # idempotent


def test_engine_never_sees_a_tool_call_without_its_result_after_orphan_recovery():
    """Real run rt_b837…: n0 stuck `waiting`, a fresh message arrives."""
    store = RunStore()
    sent: list = []

    def complete(**kw):
        sent.append([dict(m) for m in kw["messages"]])
        if len(sent) == 1:
            return _tool_call()
        return _up("recovered")

    first = decide_letter(_brief(None, _say("read it")), store=store, engine_url=ENGINE, complete_fn=complete)
    rid = first["runtime_id"]
    run = store.live(rid)
    assert _status(run, "n0") == "waiting"  # harness turn then died
    ask = decide_letter(_brief(rid, _say("nudge")), store=store, engine_url=ENGINE, complete_fn=complete)
    assert "recovered" in str(ask.get("public_text"))
    assert _pairing_ok(sent[-1])
    roles = [m["role"] for m in sent[-1]]
    assert roles.index("tool") < len(roles) - 1 and sent[-1][-1]["role"] == "user"


def test_stop_answers_open_tool_calls_so_the_next_turn_is_valid():
    store = RunStore()
    sent: list = []

    def complete(**kw):
        sent.append([dict(m) for m in kw["messages"]])
        return _tool_call() if len(sent) == 1 else _up("fresh")

    first = decide_letter(_brief(None, _say("read it")), store=store, engine_url=ENGINE, complete_fn=complete)
    rid = first["runtime_id"]
    run = store.live(rid)
    decide_letter(_brief(rid, {"kind": "you_may_continue", "body": {"op": "abort"}}), store=store, engine_url=ENGINE)
    rows = run["transcripts"]["n0"]
    assert _pairing_ok(rows)
    assert any("stopped by user" in str(r.get("content")) for r in rows if r.get("role") == "tool")
    decide_letter(_brief(rid, _say("new question")), store=store, engine_url=ENGINE, complete_fn=complete)
    assert _pairing_ok(sent[-1])


def test_redo_after_stop_runs_fresh_even_if_marked_park():
    """Redo = cancel + the same question back-to-back; it must not park on
    the tree that was just stopped."""
    store = RunStore()
    first = decide_letter(
        _brief(None, _say("read it")), store=store, engine_url=ENGINE, complete_fn=lambda **_kw: _tool_call()
    )
    rid = first["runtime_id"]
    run = store.live(rid)
    decide_letter(_brief(rid, {"kind": "you_may_continue", "body": {"op": "abort"}}), store=store, engine_url=ENGINE)
    pulsed = {"n": 0}

    def complete(**_kw):
        pulsed["n"] += 1
        return _up("redo answer")

    ask = decide_letter(
        _brief(rid, _say("read it", park=True)), store=store, engine_url=ENGINE, complete_fn=complete
    )
    assert pulsed["n"] == 1
    assert "redo answer" in str(ask.get("public_text"))
    assert not run.get("abort_requested")
    assert not any(train_peek(run, "n0"))
