"""Shipped stack defaults + discovery (temp tree, not live JuLia)."""

from __future__ import annotations

import json
from pathlib import Path

from stack import (
    DEFAULT_AGENT_HEALTH,
    DEFAULT_AGENT_PORT,
    DEFAULT_ENGINE_HEALTH,
    DEFAULT_ENGINE_PORT,
    default_selected_ids,
    discover_stack,
)


def test_default_selected_ids_are_forge_and_opencode():
    selected = default_selected_ids()
    assert selected["agent_id"] == "forge"
    assert selected["engine_id"] == "opencode"
    assert DEFAULT_AGENT_PORT == 7201
    assert DEFAULT_ENGINE_PORT == 4096
    assert DEFAULT_AGENT_HEALTH == "/health"
    assert DEFAULT_ENGINE_HEALTH == "/global/health"


def test_discover_live_julia_tree_when_present():
    root = Path("/mnt/data/JuLia")
    if not (root / "agent" / "forge" / "MANIFEST.json").is_file():
        return
    found = discover_stack(root)
    assert any(item["id"] == "forge" for item in found["agents"])
    assert any(item["id"] == "opencode" for item in found["engines"])
    forge = next(item for item in found["agents"] if item["id"] == "forge")
    engine = next(item for item in found["engines"] if item["id"] == "opencode")
    assert int(forge["start"]["default_port"]) == 7201
    assert forge["start"]["health"] == "/health"
    assert int(engine["start"]["default_port"]) == 4096
    assert engine["start"]["health"] == "/global/health"


def test_discover_stack_reads_manifests_under_kind_folders(tmp_path: Path):
    agent_dir = tmp_path / "agent" / "forge"
    engine_dir = tmp_path / "engine" / "opencode"
    agent_dir.mkdir(parents=True)
    engine_dir.mkdir(parents=True)
    (agent_dir / "MANIFEST.json").write_text(
        json.dumps(
            {
                "id": "forge",
                "kind": "agent",
                "title": "Forge",
                "needs_engine": True,
                "start": {
                    "default_port": 7201,
                    "health": "/health",
                },
            }
        ),
        encoding="utf-8",
    )
    (engine_dir / "MANIFEST.json").write_text(
        json.dumps(
            {
                "id": "opencode",
                "kind": "engine",
                "title": "OpenCode",
                "start": {
                    "default_port": 4096,
                    "health": "/global/health",
                },
            }
        ),
        encoding="utf-8",
    )
    found = discover_stack(tmp_path)
    assert [item["id"] for item in found["agents"]] == ["forge"]
    assert [item["id"] for item in found["engines"]] == ["opencode"]
    assert found["agents"][0]["start"]["default_port"] == 7201
    assert found["engines"][0]["start"]["health"] == "/global/health"
