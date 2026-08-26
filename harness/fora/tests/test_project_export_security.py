from __future__ import annotations

import json
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from harness.fora.backend.services.project_service import ProjectService
import harness.fora.backend.services.project_service as project_service_module


def _write_project_export(archive_path: Path, *, project_id: str) -> None:
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps({"project_id": project_id}))
        archive.writestr("project.json", json.dumps({"id": project_id}))


def test_resolve_project_export_requires_owned_project_id(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runtime = SimpleNamespace(lock=RLock(), exports_root=tmp_path / "exports")
    monkeypatch.setattr(project_service_module, "get_runtime", lambda: runtime)

    archive_path = (
        runtime.exports_root
        / "projects"
        / "deadbeef-shared-prefix-project-12345678.zip"
    )
    _write_project_export(archive_path, project_id="owner-project-id")

    service = ProjectService()
    service.persistence = SimpleNamespace(
        get_project=lambda user_id, project_id: (_ for _ in ()).throw(
            KeyError((user_id, project_id))
        )
    )

    with pytest.raises(PermissionError, match="not available for this user"):
        service.resolve_project_export_file(
            "deadbeef-attacker-user",
            archive_path.name,
        )


def test_resolve_project_export_accepts_verified_owned_project(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runtime = SimpleNamespace(lock=RLock(), exports_root=tmp_path / "exports")
    monkeypatch.setattr(project_service_module, "get_runtime", lambda: runtime)

    archive_path = runtime.exports_root / "projects" / "custom-export-name.zip"
    _write_project_export(archive_path, project_id="owned-project-id")

    service = ProjectService()
    service.persistence = SimpleNamespace(
        get_project=lambda user_id, project_id: {
            "id": project_id,
            "user_id": user_id,
        }
    )

    resolved = service.resolve_project_export_file("owner-user-id", archive_path.name)

    assert resolved == archive_path


def test_resolve_project_export_rejects_unverifiable_archive(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runtime = SimpleNamespace(lock=RLock(), exports_root=tmp_path / "exports")
    monkeypatch.setattr(project_service_module, "get_runtime", lambda: runtime)

    archive_path = runtime.exports_root / "projects" / "broken-export.zip"
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    archive_path.write_text("not a zip archive", encoding="utf-8")

    service = ProjectService()
    service.persistence = SimpleNamespace(
        get_project=lambda user_id, project_id: {
            "id": project_id,
            "user_id": user_id,
        }
    )

    with pytest.raises(PermissionError, match="could not be verified"):
        service.resolve_project_export_file("owner-user-id", archive_path.name)
