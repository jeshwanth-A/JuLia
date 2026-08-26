from harness.fora.host_irb import canvas_from_letter_ask


def test_maps_ask_human_prompt():
    ask = {
        "runtime_id": "rt_1",
        "asks": [{"kind": "ask_human", "title": "Pick", "prompt": "A or B?"}],
        "public_text": "Need a choice",
    }
    canvas = canvas_from_letter_ask(ask, session_id="s1", project_id="p1", sequence=1)
    assert canvas["schema"] == "forge_irb_v2"
    assert canvas["session_id"] == "s1"
    assert canvas["title"] == "Pick"
    assert canvas["status"] == "waiting"
    assert canvas["blocks"][0]["text"] == "A or B?"


def test_no_human_ask_returns_none():
    ask = {"asks": [{"kind": "done"}], "public_text": "ok"}
    assert canvas_from_letter_ask(ask, session_id="s", project_id="p", sequence=1) is None
