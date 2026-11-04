"""Shipped host_letter_v1 + apply_ask — no golden letter blobs."""

from __future__ import annotations

from letter import apply_ask, make_ask, make_brief, mint_runtime_id, parse_letter


def _first_brief(text: str = "hello forge"):
    return make_brief(
        harness_id="forge_test",
        agent_id="forge",
        runtime_id=None,
        who={"user_id": "local-owner", "session_id": "s1"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"user_text": text},
        latest={"kind": "user_said", "body": {"text": text}},
    )


def test_first_brief_schema_direction_user_said_empty_runtime():
    letter = _first_brief()
    parsed = parse_letter(letter)
    assert parsed["schema"] == "host_letter_v1"
    assert parsed["direction"] == "brief"
    assert parsed["latest"]["kind"] == "user_said"
    assert parsed["runtime_id"] is None


def test_followup_brief_echoes_minted_rt_id():
    runtime_id = mint_runtime_id()
    assert runtime_id.startswith("rt_")
    letter = make_brief(
        harness_id="forge_test",
        agent_id="forge",
        runtime_id=runtime_id,
        who={"user_id": "local-owner", "session_id": "s1"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"user_text": "again"},
        latest={"kind": "user_said", "body": {"text": "again"}},
    )
    parsed = parse_letter(letter)
    assert parsed["runtime_id"] == runtime_id
    assert parsed["direction"] == "brief"
    assert parsed["latest"]["kind"] == "user_said"


def test_apply_ask_public_text_and_runtime_nodes():
    god = {
        "id": "n_god",
        "role": "god",
        "status": "running",
        "heading": "God",
        "summary": "owns the run",
        "charter": "decide",
        "artifacts": [],
    }
    child = {
        "id": "n_child",
        "role": "child",
        "status": "waiting",
        "heading": "Child",
        "summary": "does the work",
        "boss_id": "n_god",
    }
    ask = make_ask(
        agent_id="forge",
        harness_id="forge_test",
        runtime_id=mint_runtime_id(),
        asks=[
            {"kind": "public_text", "text": "the river is wide"},
            {"kind": "done"},
        ],
        runtime={
            "status": "done",
            "mode": "god",
            "nodes": [god, child],
            "activations": [
                {"from": "U0", "op": "letter", "to": "n_god", "text": "hello"},
                {"from": "n_god", "op": "create", "to": "n_child", "text": "Child"},
            ],
        },
        public_text="the river is wide",
    )
    applied = apply_ask(ask)
    assert "the river is wide" in applied["response_text"]
    ids = {node["id"] for node in applied["nodes"]}
    assert ids == {"n_god", "n_child"}
    assert [item["op"] for item in applied["activations"]] == ["letter", "create"]
    assert applied["mode"] == "multi"  # wire vocabulary: single|multi, "god" is an alias
    assert applied["status"] == "done"
    assert applied["done"] is True


def test_apply_ask_surfaces_other_kinds_without_executing():
    ask = make_ask(
        agent_id="forge",
        harness_id="forge_test",
        runtime_id=mint_runtime_id(),
        asks=[
            {"kind": "run_tool", "call_id": "c1", "name": "read_file", "args": {"path": "a.py"}},
            {"kind": "ask_human", "prompt": "ok?"},
            {"kind": "more_world", "want": ["file"]},
            {"kind": "blocked", "reason": "wait"},
        ],
        runtime={"status": "running", "mode": "child", "nodes": []},
    )
    applied = apply_ask(ask)
    kinds = {item["kind"] for item in applied["other_asks"]}
    assert kinds == {"run_tool", "ask_human", "more_world", "blocked"}
    assert applied["done"] is False


def test_ask_carries_speech_text_like_the_forge_contract():
    ask = make_ask(
        agent_id="forge",
        harness_id="forge_test",
        runtime_id=mint_runtime_id(),
        asks=[{"kind": "done"}],
        public_text="shown",
        speech_text="spoken",
    )
    assert ask["speech_text"] == "spoken"
    assert apply_ask(ask)["speech_text"] == "spoken"
    # an ask from an older agent without the field still parses
    bare = {k: v for k, v in ask.items() if k != "speech_text"}
    assert parse_letter(bare)["speech_text"] == ""


def test_abort_brief_is_a_valid_you_may_continue():
    letter = make_brief(
        harness_id="forge_test",
        agent_id="forge",
        runtime_id="rt_abc",
        who={},
        underway={"process": "chat_turn", "mode": "god"},
        world={},
        latest={"kind": "you_may_continue", "body": {"op": "abort"}},
    )
    assert letter["latest"] == {"kind": "you_may_continue", "body": {"op": "abort"}}
    assert letter["underway"]["mode"] == "multi"
