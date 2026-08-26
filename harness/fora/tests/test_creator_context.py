"""Creator-context toggle + read_project cross-project read tool."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness.fora.host_context import (
    CREATOR_CONTEXT_TOOL_NAME,
    ensure_creator_context_allowed,
    gate_creator_context_schemas,
    resolve_creator_context,
)


def test_creator_context_off_by_default() -> None:
    assert resolve_creator_context({}) is False
    assert resolve_creator_context(None) is False


def test_creator_context_resolves_from_ctx_and_overrides() -> None:
    assert resolve_creator_context({"creator_context": True}) is True
    assert (
        resolve_creator_context({"session_overrides": {"creator_context": True}})
        is True
    )


def test_gate_drops_read_project_when_toggle_off() -> None:
    schemas = [
        {"name": "read_file"},
        {"name": CREATOR_CONTEXT_TOOL_NAME},
    ]
    gated = gate_creator_context_schemas(schemas, {})
    assert [row["name"] for row in gated] == ["read_file"]

    kept = gate_creator_context_schemas(schemas, {"creator_context": True})
    assert [row["name"] for row in kept] == ["read_file", CREATOR_CONTEXT_TOOL_NAME]


def test_run_tool_refusal_names_the_option() -> None:
    with pytest.raises(PermissionError, match="creator"):
        ensure_creator_context_allowed(CREATOR_CONTEXT_TOOL_NAME, {})


def test_ensure_allows_other_tools_when_off() -> None:
    ensure_creator_context_allowed("read_file", {})


@pytest.fixture
def projects_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two registered projects; only 'creator' is attached/allowed."""
    root = tmp_path / "projects"
    creator = root / "creator"
    other = root / "other"
    (creator / "memory").mkdir(parents=True)
    other.mkdir(parents=True)
    (creator / "ourmemory.md").write_text("Jashu — Hyderabad", encoding="utf-8")
    (creator / "AGENTS.md").write_text("# creator pack", encoding="utf-8")
    (other / "secret.txt").write_text("nope", encoding="utf-8")
    return root


def test_read_project_reads_inside_attached_project_only(
    projects_env: Path,
) -> None:
    from tools.runtime.cross_project_reader import CrossProjectReader

    reader = CrossProjectReader(allowed={"creator": projects_env / "creator"})
    out = reader.read("creator", "ourmemory.md")
    assert out["ok"] is True
    assert "Hyderabad" in out["content"]
    assert out["path"].endswith("ourmemory.md")


def test_read_project_refuses_unattached_projects(projects_env: Path) -> None:
    from tools.runtime.cross_project_reader import CrossProjectReader

    reader = CrossProjectReader(allowed={"creator": projects_env / "creator"})
    out = reader.read("other", "secret.txt")
    assert out["ok"] is False
    assert "not attached" in out["error"]


def test_read_project_jail_blocks_escape(projects_env: Path) -> None:
    from tools.runtime.cross_project_reader import CrossProjectReader

    outside = projects_env.parent / "outside.txt"
    outside.write_text("leak", encoding="utf-8")
    reader = CrossProjectReader(allowed={"creator": projects_env / "creator"})

    for attempt in ("../outside.txt", "/etc/passwd", "../../etc/passwd"):
        out = reader.read("creator", attempt)
        assert out["ok"] is False, attempt
