"""IRB over the letter path (8 Oct live fault 8): Forge ask_human -> canvas ->
the human's pick back to Forge as words."""

import harness.fora.host_adapter as host_adapter
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.session_runtime import load_session_runtime


class _Dummy:
    _query_via_agent = AgentService._query_via_agent
    _live_letter_tool_schemas = AgentService._live_letter_tool_schemas
    _lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text

    def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
        return "ok"


ASK = {
    "schema": "host_letter_v1",
    "direction": "ask",
    "runtime_id": "rt_irb",
    "runtime": {"nodes": [{"id": "n0"}]},
    "asks": [{"kind": "ask_human", "title": "Question", "prompt": "Which stack?",
              "options": [{"label": "Python 3.13", "value": "py"}, "Rust"]}],
    "public_text": "Which stack?",
}
DONE = {
    "schema": "host_letter_v1",
    "direction": "ask",
    "runtime_id": "rt_irb",
    "runtime": {"nodes": [{"id": "n0"}]},
    "asks": [{"kind": "public_text", "text": "Going with Python."}, {"kind": "done"}],
    "public_text": "Going with Python.",
}


def _run(monkeypatch, reply, text, ctx):
    seen = {}

    def fake_exchange(**kwargs):
        seen["brief"] = kwargs["brief"]
        return reply

    monkeypatch.setattr(host_adapter, "exchange", fake_exchange)
    base = {"user_id": "u", "project_id": "p", "session_id": "s",
            "selected_model_token": "cp/claude-haiku-5-5"}
    payload = _Dummy()._query_via_agent(text, {**base, **ctx}, agent_url="http://agent.test")
    return payload, seen["brief"]


def test_irb_canvas_has_real_choices_and_the_answer_comes_back_as_words(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    payload, _ = _run(monkeypatch, ASK, "pick a stack", {"response_surface_mode": "irb"})
    canvas = payload["irb"]
    assert payload["status"] == "waiting"
    choose = [b for b in canvas["blocks"] if b["block_type"] == "choose"][0]
    assert [o["label"] for o in choose["options"]] == ["Python 3.13", "Rust"]
    assert load_session_runtime("p", "s")["open_irb"]["irb_id"] == canvas["irb_id"]

    # The form's own POST: button label as text, the pick only in state, no surface named.
    payload, brief = _run(monkeypatch, DONE, "Continue", {
        "runtime_id": "rt_irb", "latest_kind": "human_answered", "irb_id": canvas["irb_id"],
        "action_type": "continue", "state": {"choices": {"choice": "py"}},
    })
    assert brief["latest"]["kind"] == "human_answered"
    assert brief["latest"]["body"]["text"] == "Python 3.13"
    assert brief["world"]["user_text"] == "Python 3.13"
    assert brief["world"]["response_surface_mode"] == "irb"
    assert payload["public_text"] == "Going with Python."
    assert "open_irb" not in load_session_runtime("p", "s")


def test_simple_surface_lists_the_choices_under_the_question(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    payload, _ = _run(monkeypatch, ASK, "pick a stack", {"response_surface_mode": "simple"})
    assert not payload.get("irb")
    assert payload["status"] == "complete"
    assert "Which stack?" in payload["public_text"]
    assert "- Python 3.13\n- Rust" in payload["public_text"]


def test_plain_turn_without_open_form_stays_simple(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    _, brief = _run(monkeypatch, DONE, "yes", {
        "runtime_id": "rt_irb", "latest_kind": "human_answered", "state": {},
    })
    assert brief["world"]["response_surface_mode"] == "simple"
    assert brief["latest"]["body"]["text"] == "yes"
