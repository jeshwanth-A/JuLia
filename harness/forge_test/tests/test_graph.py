"""Shipped graph layout — ids + parent edge from boss_id."""

from __future__ import annotations

from graph import layout_graph
from letter import apply_ask, make_ask, mint_runtime_id


def test_layout_includes_node_ids_and_boss_parent_edge():
    nodes = [
        {"id": "n_god", "role": "god", "heading": "God", "status": "running"},
        {
            "id": "n_child",
            "role": "child",
            "heading": "Child",
            "status": "waiting",
            "boss_id": "n_god",
        },
    ]
    ask = make_ask(
        agent_id="forge",
        harness_id="forge_test",
        runtime_id=mint_runtime_id(),
        asks=[{"kind": "public_text", "text": "ok"}, {"kind": "done"}],
        runtime={"status": "done", "mode": "god", "nodes": nodes},
        public_text="ok",
    )
    applied = apply_ask(ask)
    layout = layout_graph(applied["nodes"], width=960, height=640)
    laid_ids = {item["id"] for item in layout["nodes"]}
    assert laid_ids == {"n_god", "n_child"}
    edges = {(edge["from"], edge["to"]) for edge in layout["edges"]}
    assert ("n_god", "n_child") in edges
    by_id = {item["id"]: item for item in layout["nodes"]}
    god = by_id["n_god"]
    child = by_id["n_child"]
    assert child["y"] > god["y"]
    assert abs((god["x"] + god["w"] / 2) - (child["x"] + child["w"] / 2)) < 2
    for item in layout["nodes"]:
        assert item["w"] > 0
        assert item["h"] > 0
        assert 0 <= item["x"] < 960
        assert 0 <= item["y"] < 640
