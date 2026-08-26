"""Compatibility for projects created before workspace stopped being a model kind."""

from __future__ import annotations

from copy import deepcopy

from harness.fora.backend.services.project_service import ProjectService


class _Persistence:
    def __init__(self) -> None:
        self.changes: list[dict] = []

    def update_project(self, user_id: str, project_id: str, changes: dict) -> dict:
        self.changes.append(
            {"user_id": user_id, "project_id": project_id, "changes": deepcopy(changes)}
        )
        return {"id": project_id, "model_type": changes["model_type"]}


def test_workspace_model_type_is_migrated_to_default_model() -> None:
    service = ProjectService()
    persistence = _Persistence()
    service.persistence = persistence  # type: ignore[assignment]

    project = service._migrate_project_model_type(
        "user-1", {"id": "project-1", "model_type": "workspace"}
    )

    assert project["model_type"] == "chair"
    assert persistence.changes == [
        {
            "user_id": "user-1",
            "project_id": "project-1",
            "changes": {"model_type": "chair"},
        }
    ]


def test_unknown_model_type_is_not_migrated() -> None:
    service = ProjectService()
    persistence = _Persistence()
    service.persistence = persistence  # type: ignore[assignment]

    project = service._migrate_project_model_type(
        "user-1", {"id": "project-1", "model_type": "unknown"}
    )

    assert project["model_type"] == "unknown"
    assert persistence.changes == []
