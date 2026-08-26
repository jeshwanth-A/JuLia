"""Tree codes, seed, create rules, visibility. No engine."""

from __future__ import annotations

from agent.forge.runtime.tree import (
    NODE_MODEL,
    can_create,
    create_node,
    seed_tree,
    subtree_of,
    top_code,
    visible_to,
)


def test_seed_god_puts_harness_above_g0():
    nodes = seed_tree("god")
    by_id = {n["id"]: n for n in nodes}
    assert set(by_id) == {"U0", "G0"}
    assert by_id["U0"]["role"] == "harness"
    assert by_id["U0"].get("boss_id") in (None, "")
    assert by_id["G0"]["role"] == "god"
    assert by_id["G0"]["boss_id"] == "U0"
    assert by_id["G0"]["model_token"] == NODE_MODEL
    assert NODE_MODEL == "cp/gemini-3.7-flash-high"


def test_seed_parent_and_child_use_p0_c0():
    assert top_code("parent") == "P0"
    assert top_code("child") == "C0"
    parent = {n["id"]: n for n in seed_tree("parent")}
    child = {n["id"]: n for n in seed_tree("child")}
    assert parent["P0"]["boss_id"] == "U0"
    assert child["C0"]["boss_id"] == "U0"
    assert parent["P0"]["model_token"] == NODE_MODEL
    assert child["C0"]["model_token"] == NODE_MODEL


def test_create_codes_are_path_from_boss():
    nodes = seed_tree("god")
    p0 = create_node(nodes, boss_id="G0", role="parent", heading="Frontend")
    assert p0["id"] == "g0p0"
    assert p0["boss_id"] == "G0"
    assert p0["model_token"] == NODE_MODEL
    p1 = create_node(nodes, boss_id="G0", role="parent", heading="Backend")
    assert p1["id"] == "g0p1"
    c0 = create_node(nodes, boss_id="G0", role="child", heading="Copy")
    assert c0["id"] == "g0c0"
    nested = create_node(nodes, boss_id="g0p0", role="child", heading="Hero")
    assert nested["id"] == "g0p0c0"


def test_create_ceiling_god_parent_child():
    assert can_create("god", "parent")
    assert can_create("god", "child")
    assert can_create("parent", "child")
    assert not can_create("parent", "parent")
    assert not can_create("parent", "god")
    assert not can_create("child", "child")
    assert not can_create("harness", "god")


def test_visibility_is_owned_subtree_god_sees_all():
    nodes = seed_tree("god")
    create_node(nodes, boss_id="G0", role="parent", heading="A")
    create_node(nodes, boss_id="G0", role="parent", heading="B")
    create_node(nodes, boss_id="g0p0", role="child", heading="A1")
    create_node(nodes, boss_id="g0p1", role="child", heading="B1")
    assert {n["id"] for n in subtree_of(nodes, "g0p0")} == {"g0p0c0"}
    parent_ids = {n["id"] for n in visible_to(nodes, "g0p0")}
    assert "g0p0c0" in parent_ids
    assert "g0p1" not in parent_ids
    assert "g0p1c0" not in parent_ids
    god_ids = {n["id"] for n in visible_to(nodes, "G0")}
    assert god_ids == {"g0p0", "g0p1", "g0p0c0", "g0p1c0"}
    assert "U0" not in god_ids
