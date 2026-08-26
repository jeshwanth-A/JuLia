"""Skills CRUD over the API."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def mock_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


@pytest.fixture
def api_env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    from harness.fora.backend.services.stores.sqlite_store import (
        clear_sqlite_persistence_state,
    )
    clear_sqlite_persistence_state(db_path)
    yield
    clear_sqlite_persistence_state(db_path)


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "S"},
    )
    assert signup.status_code == 200, signup.text
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _project_id(headers: dict[str, str]) -> str:
    created = client.post(
        "/api/projects", headers=headers, json={"name": "SkillProj"}
    )
    assert created.status_code == 200, created.text
    return created.json()["project"]["id"]


def test_skill_crud_flow(api_env) -> None:
    headers = _auth_headers("skills")
    project_id = _project_id(headers)

    created = client.post(
        "/api/skills", headers=headers,
        json={"project_id": project_id, "name": "whatif",
              "trigger_description": "petition upward",
              "body": "# Whatif\n..."},
    )
    assert created.status_code == 200, created.text
    skill = created.json()["skill"]
    assert skill["name"] == "whatif"
    assert skill["enabled"] is True

    listed = client.get("/api/skills", headers=headers,
                        params={"project_id": project_id}).json()
    assert [s["id"] for s in listed["skills"]] == [skill["id"]]

    patched = client.patch(
        f"/api/skills/{skill['id']}", headers=headers,
        params={"project_id": project_id},
        json={"enabled": False},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["skill"]["enabled"] is False

    got = client.get(f"/api/skills/{skill['id']}", headers=headers,
                     params={"project_id": project_id})
    assert got.status_code == 200
    assert got.json()["skill"]["body"] == "# Whatif\n..."

    deleted = client.delete(f"/api/skills/{skill['id']}", headers=headers,
                            params={"project_id": project_id})
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get("/api/skills", headers=headers,
                      params={"project_id": project_id}).json()["skills"] == []


def test_invalid_name_rejected_over_api(api_env) -> None:
    headers = _auth_headers("skills-bad")
    project_id = _project_id(headers)
    bad = client.post(
        "/api/skills", headers=headers,
        json={"project_id": project_id, "name": "Bad Name!"},
    )
    assert bad.status_code == 400


def test_builtin_skills_endpoint(api_env) -> None:
    headers = _auth_headers("skills-builtin")
    listed = client.get("/api/skills/builtins/list", headers=headers)
    assert listed.status_code == 200
    skills = listed.json()["skills"]
    names = {s["name"] for s in skills}
    assert {"whatif", "discuss", "glancing"} <= names
    whatif = next(s for s in skills if s["name"] == "whatif")
    assert "Petition Channel" in whatif["body"]
    assert whatif["trigger_description"]
