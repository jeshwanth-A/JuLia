"""self_read: read-only introspection of JuLia's own source code."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.runtime.self_read_tools import (
    DEFAULT_MAX_BYTES,
    register_self_read_tools,
    resolve_self_read_path,
)


class _Manager:
    def __init__(self) -> None:
        self.tools: dict = {}

    def register(self, tool) -> None:
        self.tools[tool.name] = tool


@pytest.fixture()
def julia_root(tmp_path) -> Path:
    root = tmp_path / "JuLia"
    (root / "agent" / "forge").mkdir(parents=True)
    (root / "harness" / "fora").mkdir(parents=True)
    (root / "engine").mkdir()
    (root / "AGENTS.md").write_text("# JuLia contract\n", encoding="utf-8")
    (root / "glance.md").write_text("# JuLia glance\n", encoding="utf-8")
    (root / "agent" / "forge" / "glance.md").write_text("# forge glance\n", encoding="utf-8")
    (root / "harness" / "fora" / "AGENTS.md").write_text("# fora contract\n", encoding="utf-8")
    (root / "harness" / "fora" / "host_letter.py").write_text(
        "LETTER_SCHEMA = 'host_letter_v1'\n", encoding="utf-8"
    )
    return root


def _make_handler(monkeypatch, root: Path):
    from tools.runtime import self_read_tools

    monkeypatch.setattr(self_read_tools, "self_read_root", lambda: root)
    manager = _Manager()
    register_self_read_tools(manager)
    return manager.tools["self_read"].handler


def test_registers_single_read_only_tool_with_agents_md_guidance() -> None:
    manager = _Manager()
    register_self_read_tools(manager)

    assert list(manager.tools) == ["self_read"]
    tool = manager.tools["self_read"]
    assert tool.parameters["path"].required is True
    assert "read-only" in tool.description.lower()
    # The instruction payload rides with the schema: start at AGENTS.md.
    assert "agents.md" in tool.description.lower()


def test_reads_file_relative_to_julia_root(monkeypatch, julia_root) -> None:
    handler = _make_handler(monkeypatch, julia_root)

    result = handler({"path": "harness/fora/AGENTS.md"})

    assert result["content"] == "# fora contract\n"
    assert result["path"] == "harness/fora/AGENTS.md"
    assert result["truncated"] is False


def test_reads_file_by_absolute_path_inside_root(monkeypatch, julia_root) -> None:
    handler = _make_handler(monkeypatch, julia_root)

    result = handler({"path": str(julia_root / "AGENTS.md")})

    assert result["content"] == "# JuLia contract\n"
    assert result["path"] == "AGENTS.md"


def test_rejects_absolute_path_outside_root(monkeypatch, julia_root, tmp_path) -> None:
    handler = _make_handler(monkeypatch, julia_root)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret\n", encoding="utf-8")

    with pytest.raises(ValueError, match="outside"):
        handler({"path": str(outside)})


def test_rejects_traversal_escape(monkeypatch, julia_root) -> None:
    handler = _make_handler(monkeypatch, julia_root)
    escapee = julia_root.parent / "escapee.txt"
    escapee.write_text("nope\n", encoding="utf-8")

    with pytest.raises(ValueError, match="outside"):
        # A leading "../" from the jail root climbs above the repo.
        handler({"path": f"../{escapee.name}"})


def test_rejects_symlink_escape(monkeypatch, julia_root) -> None:
    outside_target = julia_root.parent / "target.txt"
    outside_target.write_text("leaked\n", encoding="utf-8")
    link = julia_root / "harness" / "innocent_name.md"
    link.symlink_to(outside_target)
    handler = _make_handler(monkeypatch, julia_root)

    with pytest.raises(ValueError, match="outside"):
        handler({"path": "harness/innocent_name.md"})


@pytest.mark.parametrize(
    "name",
    [".env", ".env.local", "server.key", "token.pem", "id_rsa", "auth.json"],
)
def test_denies_secret_named_files(monkeypatch, julia_root, name) -> None:
    secret = julia_root / "agent" / name
    secret.write_text("classified\n", encoding="utf-8")
    handler = _make_handler(monkeypatch, julia_root)

    with pytest.raises(ValueError, match="denied"):
        handler({"path": f"agent/{name}"})


def test_rejects_missing_file_and_directory(monkeypatch, julia_root) -> None:
    handler = _make_handler(monkeypatch, julia_root)

    with pytest.raises(ValueError, match="not found"):
        handler({"path": "harness/fora/nope.py"})
    with pytest.raises(ValueError, match="directory"):
        handler({"path": "harness"})


def test_truncates_oversized_file(monkeypatch, julia_root) -> None:
    big = julia_root / "big.md"
    big.write_text("x" * 5000, encoding="utf-8")
    handler = _make_handler(monkeypatch, julia_root)

    result = handler({"path": "big.md", "max_bytes": 1024})

    assert result["truncated"] is True
    assert len(result["content"]) == 1024
    assert result["total_bytes"] == 5000


def test_default_cap_is_reasonable() -> None:
    assert 64 * 1024 <= DEFAULT_MAX_BYTES <= 1024 * 1024


def test_resolve_path_helper_normalizes_relative_paths(julia_root) -> None:
    resolved = resolve_self_read_path(julia_root, "./agent/forge/glance.md")

    assert resolved == julia_root / "agent" / "forge" / "glance.md"


def test_empty_path_is_rejected(monkeypatch, julia_root) -> None:
    handler = _make_handler(monkeypatch, julia_root)

    with pytest.raises(ValueError, match="path"):
        handler({})


def test_tool_manager_registers_self_read_as_builtin(tmp_path) -> None:
    from tools.runtime.tool_manager import ToolManager

    manager = ToolManager(working_dir=tmp_path)
    names = {row["name"] for row in manager.get_tool_schemas()}
    assert "self_read" in names
