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


def test_string_options_become_option_rows():
    """Regression: Forge sends options as plain strings; the UI drops non-objects."""
    ask = {"asks": [{"kind": "ask_human", "prompt": "Which stack?", "options": ["Python", "Rust"]}]}
    canvas = canvas_from_letter_ask(ask, session_id="s", project_id="p", sequence=2)
    choose = [b for b in canvas["blocks"] if b["block_type"] == "choose"][0]
    assert [o["label"] for o in choose["options"]] == ["Python", "Rust"]
    assert all(o["option_id"] and o["value"] for o in choose["options"])
    assert canvas["mode"] == "i_choose"
    assert canvas["irb_id"] == "irb.letter.02"


def test_object_options_keep_label_and_value():
    from harness.fora.host_irb import irb_options

    rows = irb_options([{"label": "Fast", "value": "f"}, {"text": "Slow"}, None, "", 3])
    assert [(r["label"], r["value"]) for r in rows] == [("Fast", "f"), ("Slow", "Slow"), ("3", "3")]


def test_answer_text_names_the_pick_not_the_button():
    """Regression: the button label 'Continue' was the whole answer Forge saw."""
    from harness.fora.host_irb import answer_text_from_irb

    ask = {"asks": [{"kind": "ask_human", "prompt": "Which stack?",
                     "options": [{"label": "Python 3.13", "value": "py"}, "Rust"]}]}
    canvas = canvas_from_letter_ask(ask, session_id="s", project_id="p", sequence=1)
    assert answer_text_from_irb(canvas, {"choices": {"choice": "py"}}, "Continue") == "Python 3.13"
    assert answer_text_from_irb(None, {"choices": {"choice": "Rust"}}, "") == "Rust"
    typed = answer_text_from_irb(canvas, {"choices": {"choice": "py"}}, "go fast")
    assert "go fast" in typed and "Python 3.13" in typed
    assert answer_text_from_irb(canvas, {}, "just do it") == "just do it"
    assert answer_text_from_irb(canvas, {}, "") == "answered"
