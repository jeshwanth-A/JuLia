"""Disk work tools: list a folder, search contents, edit a hunk."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.runtime.tool_manager import ToolManager


def _manager(tmp_path: Path) -> ToolManager:
    return ToolManager(working_dir=tmp_path)


def test_list_dir_lists_files_and_folders(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("hi\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("x\n", encoding="utf-8")

    result = _manager(tmp_path).execute("list_dir", {"path": "."})

    names = {str(row.get("name")) for row in result["entries"]}
    assert "src" in names
    assert "README.md" in names
    assert ".git" not in names
    types = {row["name"]: row["type"] for row in result["entries"]}
    assert types["src"] == "dir"
    assert types["README.md"] == "file"


def test_grep_finds_line_in_workspace(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "main.py").write_text("def greet():\n    return 'hello'\n", encoding="utf-8")
    (tmp_path / "pkg" / "skip.txt").write_text("nope\n", encoding="utf-8")

    result = _manager(tmp_path).execute(
        "search_code",
        {"pattern": "greet", "path": ".", "glob": "*.py"},
    )

    assert result["count"] >= 1
    assert any("greet" in str(hit.get("text") or "") for hit in result["hits"])
    assert all(str(hit.get("path") or "").endswith(".py") for hit in result["hits"])


def test_search_replace_edits_one_hunk(tmp_path: Path) -> None:
    target = tmp_path / "note.txt"
    target.write_text("alpha\nbeta\nalpha\n", encoding="utf-8")
    manager = _manager(tmp_path)

    with pytest.raises(ValueError, match="occurs 2 times"):
        manager.execute(
            "search_replace",
            {
                "path": str(target),
                "old_string": "alpha",
                "new_string": "gamma",
            },
        )

    result = manager.execute(
        "search_replace",
        {
            "path": str(target),
            "old_string": "beta",
            "new_string": "delta",
        },
    )
    assert result["replaced"] == 1
    assert target.read_text(encoding="utf-8") == "alpha\ndelta\nalpha\n"

    again = manager.execute(
        "search_replace",
        {
            "path": str(target),
            "old_string": "alpha",
            "new_string": "gamma",
            "replace_all": True,
        },
    )
    assert again["replaced"] == 2
    assert target.read_text(encoding="utf-8") == "gamma\ndelta\ngamma\n"


def test_list_dir_depth_recursion_and_tree(tmp_path: Path) -> None:
    # Create directory hierarchy
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "nested").mkdir()
    (tmp_path / "pkg" / "nested" / "deep.py").write_text("print('deep')\n", encoding="utf-8")
    (tmp_path / "pkg" / "sub.py").write_text("print('sub')\n", encoding="utf-8")
    (tmp_path / "root.txt").write_text("hello root\n", encoding="utf-8")
    (tmp_path / "$RECYCLE.BIN").mkdir()
    (tmp_path / "$RECYCLE.BIN" / "trash.bin").write_text("junk", encoding="utf-8")
    (tmp_path / "System Volume Information").mkdir()

    mgr = _manager(tmp_path)

    # Root listing: skips $RECYCLE.BIN and System Volume Information
    res_root = mgr.execute("list_dir", {"path": "."})
    names_root = {entry["name"] for entry in res_root["entries"]}
    assert "pkg" in names_root
    assert "root.txt" in names_root
    assert "$RECYCLE.BIN" not in names_root
    assert "System Volume Information" not in names_root
    root_entry = next(e for e in res_root["entries"] if e["name"] == "root.txt")
    assert root_entry["size_formatted"] == "11 B"

    # depth=1 on pkg: lists only immediate children of pkg
    res1 = mgr.execute("list_dir", {"path": "pkg"})
    names1 = {entry["name"] for entry in res1["entries"]}
    assert "nested" in names1
    assert "sub.py" in names1
    assert "deep.py" not in names1
    assert res1["dirs_count"] == 1
    assert res1["files_count"] == 1
    assert "tree" in res1
    assert "nested/" in res1["tree"]
    assert "sub.py" in res1["tree"]

    # depth=2 on pkg: recurse into nested/ and find deep.py
    res2 = mgr.execute("list_dir", {"path": "pkg", "depth": 2})
    names2 = {entry["name"] for entry in res2["entries"]}
    assert "nested" in names2
    assert "sub.py" in names2
    assert "deep.py" in names2
    assert res2["dirs_count"] == 1
    assert res2["files_count"] == 2
    assert "deep.py" in res2["tree"]


