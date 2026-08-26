"""Shipped view-toggle functions."""

from __future__ import annotations

from views import default_view_after_turn, toggle_view


def test_toggle_view_flips_response_and_node():
    assert toggle_view("response") == "node"
    assert toggle_view("node") == "response"
    assert toggle_view(toggle_view("response")) == "response"


def test_default_view_after_finished_turn_is_response():
    assert default_view_after_turn([{"kind": "public_text"}, {"kind": "done"}]) == "response"
    assert default_view_after_turn([{"kind": "done"}]) == "response"
