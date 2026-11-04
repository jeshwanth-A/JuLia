"""Tests for the shipped host_letter_v1 functions."""

from agent.forge.contract.host_letter_v1 import (
    make_ask,
    make_brief,
    mint_runtime_id,
    normalize_mode,
    parse_letter,
)


def test_mint_runtime_id_is_prefixed_and_unique():
    a, b = mint_runtime_id(), mint_runtime_id()
    assert a.startswith("rt_") and b.startswith("rt_") and a != b


def test_first_brief_may_omit_runtime_id():
    letter = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=None,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "single_agent"},
        world={"user_text": "hi"},
        latest={"kind": "user_said", "body": {"text": "hi"}},
    )
    parsed = parse_letter(letter)
    assert parsed["runtime_id"] is None
    assert parsed["underway"]["mode"] == "single"


def test_single_agent_alias_maps_to_child():
    assert normalize_mode("single_agent") == "single"
    assert normalize_mode("multi_agent") == "multi"
    assert normalize_mode("super_multi_agent") == "multi"


def test_ask_requires_runtime_id():
    try:
        parse_letter(
            make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id="",
                asks=[{"kind": "done"}],
            )
        )
    except ValueError:
        return
    raise AssertionError("empty runtime_id must fail")


def test_round_trip_tool_event():
    rid = mint_runtime_id()
    ask = parse_letter(
        make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[
                {
                    "kind": "run_tool",
                    "call_id": "c1",
                    "name": "read_file",
                    "args": {"path": "a.py"},
                }
            ],
        )
    )
    brief = parse_letter(
        make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "child"},
            world={},
            latest={
                "kind": "tool_finished",
                "body": {
                    "call_id": "c1",
                    "name": "read_file",
                    "ok": True,
                    "output": "ok",
                },
            },
        )
    )
    assert brief["runtime_id"] == ask["runtime_id"] == rid
    assert ask["asks"][0]["kind"] == "run_tool"
    assert brief["latest"]["kind"] == "tool_finished"
