"""Project skill persistence across sqlite modes."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.stores.sqlite_store import (
    clear_sqlite_persistence_state,
)


@pytest.fixture
def sqlite_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    clear_sqlite_persistence_state(db_path)
    yield db_path
    clear_sqlite_persistence_state(db_path)


def _project(persistence: PersistenceService) -> tuple[str, str]:
    user_id = "user-skills"
    project = persistence.create_project(user_id, "Skills", "d", {}, {})
    return user_id, project["id"]


def test_save_list_get_delete_roundtrip(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)

    saved = p.save_skill(
        user_id,
        project_id,
        {
            "name": "whatif",
            "trigger_description": "propose a strange idea upward",
            "body": "# Whatif\nPetition format...",
        },
    )
    assert saved["id"]
    assert saved["enabled"] is True
    assert saved["name"] == "whatif"

    listed = p.list_skills(user_id, project_id)
    assert [s["name"] for s in listed] == ["whatif"]

    got = p.get_skill(user_id, project_id, "whatif")
    assert got is not None and got["id"] == saved["id"]

    assert p.delete_skill(user_id, project_id, saved["id"]) is True
    assert p.list_skills(user_id, project_id) == []
    assert p.get_skill(user_id, project_id, "whatif") is None


def test_unique_name_upserts_within_project(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)
    first = p.save_skill(user_id, project_id, {"name": "glancing", "body": "v1"})
    second = p.save_skill(user_id, project_id, {"name": "glancing", "body": "v2"})
    assert first["id"] == second["id"]
    assert p.get_skill(user_id, project_id, "glancing")["body"] == "v2"
    assert len(p.list_skills(user_id, project_id)) == 1


def test_enabled_filter_and_project_isolation(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)
    other = p.create_project(user_id, "Other", "d", {}, {})
    p.save_skill(user_id, project_id, {"name": "a", "enabled": False})
    p.save_skill(user_id, other["id"], {"name": "b"})
    assert [s["name"] for s in p.list_skills(user_id, project_id, enabled_only=True)] == []
    assert [s["name"] for s in p.list_skills(user_id, project_id)] == ["a"]
    assert [s["name"] for s in p.list_skills(user_id, other["id"])] == ["b"]


def test_invalid_name_rejected(sqlite_db: Path) -> None:
    p = PersistenceService()
    user_id, project_id = _project(p)
    with pytest.raises(ValueError):
        p.save_skill(user_id, project_id, {"name": "Bad Name!"})
