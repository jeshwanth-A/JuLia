"""Uniform n0 tree: seed, create, visibility, delete, single vs multi."""

from __future__ import annotations

from agent.forge.runtime.tree import (
    NODE_MODEL,
    ROOT_CODE,
    can_create,
    create_node,
    delete_subtree,
    letter_targets,
    next_code,
    normalize_mode,
    seed_tree,
    subtree_of,
    top_code,
    visible_to,
)


def test_modes_collapse_to_single_or_multi():
    assert normalize_mode("child") == "single"
    assert normalize_mode("single_agent") == "single"
    assert normalize_mode("god") == "multi"
    assert normalize_mode("parent") == "multi"
    assert normalize_mode("super_multi_agent") == "multi"
    assert normalize_mode("nope") == "single"


def test_seed_always_puts_harness_above_n0():
    for mode in ("single", "multi", "god", "child"):
        nodes = seed_tree(mode)
        by_id = {n["id"]: n for n in nodes}
        assert set(by_id) == {"U0", "n0"}
        assert by_id["U0"]["role"] == "harness"
        assert by_id["n0"]["role"] == "node"
        assert by_id["n0"]["boss_id"] == "U0"
        assert by_id["n0"]["parent_id"] == "U0"
        assert by_id["n0"]["model_token"] == NODE_MODEL
        assert top_code(mode) == ROOT_CODE


def test_create_codes_are_dotted_from_boss():
    nodes = seed_tree("multi")
    a = create_node(nodes, boss_id="n0", heading="Frontend")
    assert a["id"] == "n0.0"
    assert a["boss_id"] == "n0"
    assert a["depth"] == 1
    b = create_node(nodes, boss_id="n0", heading="Backend")
    assert b["id"] == "n0.1"
    nested = create_node(nodes, boss_id="n0.0", heading="Hero")
    assert nested["id"] == "n0.0.0"
    assert nested["parent_id"] == "n0.0"
    assert next_code(nodes, "n0") == "n0.2"


def test_single_cannot_create():
    run = {"mode": "single", "nodes": seed_tree("single")}
    assert not can_create(run=run, creator_id="n0")
    run_multi = {"mode": "multi", "nodes": seed_tree("multi")}
    assert can_create(run=run_multi, creator_id="n0")
    create_node(run_multi["nodes"], boss_id="n0", heading="A")
    assert can_create(run=run_multi, creator_id="n0.0")


def test_visibility_is_self_and_descendants():
    nodes = seed_tree("multi")
    create_node(nodes, boss_id="n0", heading="A")
    create_node(nodes, boss_id="n0", heading="B")
    create_node(nodes, boss_id="n0.0", heading="A1")
    create_node(nodes, boss_id="n0.1", heading="B1")
    assert {n["id"] for n in subtree_of(nodes, "n0.0")} == {"n0.0.0"}
    parent_ids = {n["id"] for n in visible_to(nodes, "n0.0")}
    assert parent_ids == {"n0.0", "n0.0.0"}
    assert "n0.1" not in parent_ids
    root_ids = {n["id"] for n in visible_to(nodes, "n0")}
    assert root_ids == {"n0", "n0.0", "n0.1", "n0.0.0", "n0.1.0"}
    assert "U0" not in root_ids
    assert letter_targets(nodes, "n0.0") == {"U0", "n0", "n0.0.0"}
    assert "n0.1" not in letter_targets(nodes, "n0.0")


def test_delete_cascades_branch():
    nodes = seed_tree("multi")
    create_node(nodes, boss_id="n0", heading="A")
    create_node(nodes, boss_id="n0", heading="B")
    create_node(nodes, boss_id="n0.0", heading="A1")
    removed = delete_subtree(nodes, "n0.0")
    assert set(removed) == {"n0.0", "n0.0.0"}
    assert {n["id"] for n in nodes} == {"U0", "n0", "n0.1"}
    assert delete_subtree(nodes, "n0") == []
