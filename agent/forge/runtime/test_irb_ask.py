"""IRB surface (8 Oct live fault 8): the top's `ask` op must reach the harness
as an ask_human, or Fora has nothing to draw a canvas from."""

from agent.forge.contract.host_letter_v1 import make_brief
from agent.forge.runtime.decide import decide_letter
from agent.forge.runtime.run_store import RunStore

ENGINE = "http://engine.test"
MODEL = "cp/claude-haiku-5-5"


def _brief(runtime_id, latest, *, surface="irb", text="pick a stack"):
    return make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=runtime_id,
        who={},
        underway={"process": "chat_turn", "mode": "single"},
        world={"user_text": text, "model_token": MODEL, "response_surface_mode": surface},
        latest=latest,
    )


def _say(text):
    return {"kind": "user_said", "body": {"text": text}}


ASK_REPLY = {
    "text": '```activation\n[{"op":"ask","text":"Which stack?","options":["Python","Rust"]}]\n```'
}


def test_ask_op_becomes_ask_human_with_options():
    store = RunStore()
    ask = decide_letter(_brief(None, _say("pick a stack")), store=store, engine_url=ENGINE,
                        complete_fn=lambda **kw: ASK_REPLY)
    asks = list(ask.get("asks") or [])
    kinds = [str(item.get("kind")) for item in asks]
    assert kinds == ["ask_human"], kinds
    assert asks[0]["prompt"] == "Which stack?"
    assert asks[0]["options"] == ["Python", "Rust"]
    assert "Which stack?" in str(ask.get("public_text") or "")


def test_answer_clears_the_ask_and_reaches_the_top():
    store = RunStore()
    seen = {}
    first = decide_letter(_brief(None, _say("pick a stack")), store=store, engine_url=ENGINE,
                          complete_fn=lambda **kw: ASK_REPLY)

    def answer(**kwargs):
        seen["messages"] = kwargs.get("messages") or []
        return {"text": '```activation\n[{"op":"up","text":"Going with Python."},{"op":"done"}]\n```'}

    ask = decide_letter(
        _brief(first["runtime_id"], {"kind": "human_answered", "body": {"text": "Python"}}, text="Python"),
        store=store, engine_url=ENGINE, complete_fn=answer,
    )
    kinds = [str(item.get("kind")) for item in ask.get("asks") or []]
    assert "ask_human" not in kinds and "done" in kinds
    assert "Going with Python" in str(ask.get("public_text") or "")
    assert any("Python" in str(m.get("content") or "") for m in seen["messages"][1:])
    # A later plain turn must not re-serve the old question.
    later = decide_letter(
        _brief(first["runtime_id"], _say("thanks")), store=store, engine_url=ENGINE,
        complete_fn=lambda **kw: {"text": '```activation\n[{"op":"up","text":"Welcome."},{"op":"done"}]\n```'},
    )
    assert "ask_human" not in [str(item.get("kind")) for item in later.get("asks") or []]


def test_question_up_stays_a_letter_even_on_irb_surface():
    store = RunStore()
    ask = decide_letter(
        _brief(None, _say("hi")), store=store, engine_url=ENGINE,
        complete_fn=lambda **kw: {"text": '```activation\n[{"op":"up","text":"Done. Want more?"},{"op":"done"}]\n```'},
    )
    kinds = [str(item.get("kind")) for item in ask.get("asks") or []]
    assert "ask_human" not in kinds and "done" in kinds


def test_top_prompt_teaches_ask_only_on_irb_surface():
    for surface, expect in (("irb", True), ("simple", False)):
        store = RunStore()
        seen = {}

        def capture(**kwargs):
            seen["system"] = str((kwargs.get("messages") or [{}])[0].get("content") or "")
            return {"text": '```activation\n[{"op":"up","text":"ok then"},{"op":"done"}]\n```'}

        decide_letter(_brief(None, _say("hi"), surface=surface), store=store, engine_url=ENGINE,
                      complete_fn=capture)
        assert ('"op":"ask"' in seen["system"]) is expect, surface
