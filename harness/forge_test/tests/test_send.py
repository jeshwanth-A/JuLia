"""Send path uses make_brief + agent /v1/letter. Never engine /provider/chat."""

from __future__ import annotations

from pathlib import Path

from session import ChatSession
from stub_agent import STUB_MARKER, STUB_NODES, handle_letter


def test_session_send_first_brief_null_runtime_then_echo(tmp_path: Path):
    store: dict = {}
    posted = []

    def post(letter):
        posted.append(letter)
        return handle_letter(letter, store)

    session = ChatSession()
    assert session.mode == "god"
    first = session.send("hello there", post)
    assert first["brief"]["schema"] == "host_letter_v1"
    assert first["brief"]["direction"] == "brief"
    assert first["brief"]["latest"]["kind"] == "user_said"
    assert first["brief"]["runtime_id"] is None
    assert STUB_MARKER in first["applied"]["response_text"]
    ids = {node["id"] for node in first["applied"]["nodes"]}
    assert ids == {node["id"] for node in STUB_NODES}
    layout_ids = {node["id"] for node in first["layout"]["nodes"]}
    assert layout_ids == ids
    assert any(edge["from"] == "stub_god" and edge["to"] == "stub_child" for edge in first["layout"]["edges"])

    god = ChatSession()
    posted_god = []

    def post_god(letter):
        posted_god.append(letter)
        return handle_letter(letter, {})

    shaped = god.send("tree please", post_god, mode="god", thinking="high", model_token="openai/gpt-5")
    assert shaped["brief"]["underway"]["mode"] == "multi"  # "god" normalizes to the wire value
    assert shaped["brief"]["world"]["thinking"] == "high"
    assert shaped["brief"]["world"]["model_token"] == "openai/gpt-5"

    second = session.send("again", post)
    assert second["brief"]["runtime_id"] == first["runtime_id"]
    assert str(second["brief"]["runtime_id"]).startswith("rt_")
    assert posted[0]["runtime_id"] is None
    assert posted[1]["runtime_id"] == first["runtime_id"]


def test_server_source_never_posts_engine_provider_chat():
    root = Path(__file__).resolve().parents[1]
    for name in ("server.py", "session.py", "stack.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert "/provider/chat" not in text
