"""Project = real directory."""

from __future__ import annotations

from pathlib import Path

from system.kernel.project_workspace import (
    ensure_workspace_path_in_state,
    is_locked_project,
    list_workspace_files,
    workspace_file_content,
    workspace_path_from_project,
)


def test_workspace_path_from_state(tmp_path: Path) -> None:
    project = {
        "name": "MyApp",
        "state": {"workspace_path": str(tmp_path)},
    }
    assert workspace_path_from_project(project) == tmp_path.resolve()


def test_project_title_does_not_grant_implicit_directory_access() -> None:
    assert workspace_path_from_project({"name": "JuLia", "state": {}}) is None


def test_stale_creator_workspace_remaps_to_julia_repo() -> None:
    path = workspace_path_from_project(
        {
            "name": "JuLia",
            "state": {"workspace_path": "C:/does-not-exist/JuLia", "creator_home": True},
        }
    )
    assert path is not None
    assert path.name == "JuLia"
    assert (path / "harness").is_dir()
    assert (path / "agent").is_dir()
    assert (path / "engine").is_dir()


def test_list_and_read_workspace_files(tmp_path: Path) -> None:
    sample = tmp_path / "hello.txt"
    sample.write_text("hi creator", encoding="utf-8")
    files = list_workspace_files(tmp_path, project_id="p1", limit=10)
    assert any(row["location"] == "hello.txt" for row in files)
    file_id = next(row["file_id"] for row in files if row["location"] == "hello.txt")
    content = workspace_file_content(tmp_path, file_id)
    assert content["content"] == "hi creator"


def test_locked_and_ensure_state(tmp_path: Path) -> None:
    assert is_locked_project({"name": "JuLia", "state": {}})
    assert is_locked_project({"name": "X", "state": {"locked": True}})
    state = ensure_workspace_path_in_state({}, default_path=tmp_path)
    assert state["workspace_path"] == str(tmp_path.resolve())


def test_list_workspace_files_includes_directories(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "child.txt").write_text("hello", encoding="utf-8")
    files = list_workspace_files(tmp_path, query="sub", limit=10)
    assert any(row["location"] == "sub/" and row.get("is_dir") is True for row in files)
