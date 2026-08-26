"""@-mention project files: GET /api/projects/{id}/workspace-files."""

from __future__ import annotations

import pytest

from harness.fora.backend.routers import projects as projects_router


class FakeProjectService:
    def __init__(self, project: dict | None = None, error: Exception | None = None):
        self._project = project or {}
        self._error = error

    def get_project(self, user_id: str, project_id: str) -> dict:
        del user_id, project_id
        if self._error is not None:
            raise self._error
        return {"project": self._project}


def _attached_project(tmp_path) -> dict:
    return {"id": "proj-1", "state": {"workspace_path": str(tmp_path)}}


def test_lists_files_inside_attached_directory(tmp_path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / "README.md").write_text("# hi\n")

    payload = projects_router.list_project_workspace_files(
        "proj-1",
        query="",
        limit=50,
        current_user={"id": "user-1"},
        service=FakeProjectService(_attached_project(tmp_path)),
    )

    assert payload["workspace_path"] == str(tmp_path)
    locations = {row["location"] for row in payload["files"]}
    assert "README.md" in locations
    assert "src/main.py" in locations


def test_query_filters_relative_paths(tmp_path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("x = 1\n")
    (tmp_path / "notes.txt").write_text("hello\n")

    payload = projects_router.list_project_workspace_files(
        "proj-1",
        query="main",
        limit=50,
        current_user={"id": "user-1"},
        service=FakeProjectService(_attached_project(tmp_path)),
    )

    assert [row["location"] for row in payload["files"]] == ["src/main.py"]


def test_limit_is_respected(tmp_path) -> None:
    for index in range(5):
        (tmp_path / f"file-{index}.txt").write_text(str(index))

    payload = projects_router.list_project_workspace_files(
        "proj-1",
        query="",
        limit=2,
        current_user={"id": "user-1"},
        service=FakeProjectService(_attached_project(tmp_path)),
    )

    assert len(payload["files"]) == 2


def test_unattached_project_returns_empty_without_error() -> None:
    payload = projects_router.list_project_workspace_files(
        "proj-1",
        query="",
        limit=50,
        current_user={"id": "user-1"},
        service=FakeProjectService({"id": "proj-1", "state": {}}),
    )

    assert payload["files"] == []
    assert payload["workspace_path"] is None


def test_unknown_project_maps_to_404() -> None:
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        projects_router.list_project_workspace_files(
            "missing",
            query="",
            limit=50,
            current_user={"id": "user-1"},
            service=FakeProjectService(error=KeyError("Unknown project 'missing'")),
        )

    assert exc_info.value.status_code == 404


def test_stale_attached_path_returns_empty() -> None:
    payload = projects_router.list_project_workspace_files(
        "proj-1",
        query="",
        limit=50,
        current_user={"id": "user-1"},
        service=FakeProjectService(
            {"id": "proj-1", "state": {"workspace_path": "/nonexistent/dir/xyz"}}
        ),
    )

    assert payload["files"] == []
    assert payload["workspace_path"] is None
