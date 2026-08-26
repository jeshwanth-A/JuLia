"""Discovery must list the shipped forge agent and opencode engine."""

from pathlib import Path

from harness.fora.supervisor.discover import discover_stack


def test_discovers_shipped_forge_and_opencode():
    root = Path(__file__).resolve().parents[3]  # JuLia
    found = discover_stack(root)
    ids = {a["id"] for a in found["agents"]}
    eids = {e["id"] for e in found["engines"]}
    assert "forge" in ids
    assert "opencode" in eids
    forge = next(a for a in found["agents"] if a["id"] == "forge")
    assert forge["needs_engine"] is True
    assert any(h["id"] == "fora" for h in found["harnesses"])
