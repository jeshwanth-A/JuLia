from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.persistence_service import clear_local_persistence_state


client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def reset_phase2_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(tmp_path / "auth_state.json"))
    monkeypatch.setenv(
        "JULIA_PERSISTENCE_STATE_FILE",
        str(tmp_path / "persistence_state.json"),
    )
    clear_service_container()
    clear_local_persistence_state()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()


def test_phase2_identity_migration_exists() -> None:
    migration_path = ROOT / "backend" / "sql" / "supabase_forge_phase2_identity.sql"
    text = migration_path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS forge_account_identity" in text
    assert "username_normalized TEXT NOT NULL UNIQUE" in text
    assert "member_number BIGINT NOT NULL UNIQUE" in text


def test_phase3_forge_name_migration_exists() -> None:
    migration_path = ROOT / "backend" / "sql" / "supabase_forge_phase3_forge_name.sql"
    text = migration_path.read_text(encoding="utf-8")
    assert "ADD COLUMN IF NOT EXISTS forge_name TEXT NOT NULL DEFAULT ''" in text
    assert (
        "ADD COLUMN IF NOT EXISTS forge_name_normalized TEXT NOT NULL DEFAULT ''"
        in text
    )
    assert (
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_forge_account_identity_forge_name"
        in text
    )


def test_auth_shared_state_migration_exists() -> None:
    migration_path = ROOT / "backend" / "sql" / "supabase_auth_session_store.sql"
    text = migration_path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS auth_password_reset_token" in text
    assert "CREATE TABLE IF NOT EXISTS auth_email_otp_challenge" in text
    assert "CREATE TABLE IF NOT EXISTS auth_rate_limit_event" in text
    assert "CREATE OR REPLACE FUNCTION consume_auth_rate_limit" in text


def _signup(
    email: str,
    name: str = "Forge User",
    username: str = "",
) -> dict[str, str]:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": name,
            "username": username,
        },
    )
    assert response.status_code == 200, response.text
    token = str(response.json()["access_token"]).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_founder_bootstrap_assigns_admin_role_and_first_member_number() -> None:
    headers = _signup("aiearngrok@gmail.com", name="Founder")

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["is_admin"] is True
    assert me.json()["user"]["member_number"] == 0

    profile = client.get("/api/account/profile", headers=headers)
    assert profile.status_code == 200
    body = profile.json()
    assert body["member_number"] == 0
    assert body["card_title"] == f"Forge for {body['username']}"
    assert "admin" in body["roles"]


def test_signup_accepts_username_and_marks_forge_setup_as_required() -> None:
    email = f"signup-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "Username User",
            "username": "maker",
        },
    )
    assert response.status_code == 200, response.text

    payload = response.json()
    assert payload["user"]["username"] == "maker"
    assert payload["user"]["needs_forge_setup"] is True

    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    profile = client.get("/api/account/profile", headers=headers)
    assert profile.status_code == 200
    body = profile.json()
    assert body["username"] == "maker"
    assert body["forge_name"] == ""
    assert body["needs_forge_name"] is True


def test_username_rules_are_case_insensitive_and_on_cooldown() -> None:
    first_headers = _signup(
        f"first-{uuid.uuid4().hex[:8]}@example.com", name="First User"
    )
    second_headers = _signup(
        f"second-{uuid.uuid4().hex[:8]}@example.com", name="Second User"
    )

    first_change = client.patch(
        "/api/account/profile",
        headers=first_headers,
        json={"username": "maker"},
    )
    assert first_change.status_code == 200, first_change.text
    assert first_change.json()["username"] == "maker"

    duplicate = client.patch(
        "/api/account/profile",
        headers=second_headers,
        json={"username": "MAKER"},
    )
    assert duplicate.status_code == 400

    cooldown = client.patch(
        "/api/account/profile",
        headers=first_headers,
        json={"username": "builder"},
    )
    assert cooldown.status_code == 403


def test_forge_name_is_immutable_and_globally_unique() -> None:
    first_headers = _signup(
        f"forge-one-{uuid.uuid4().hex[:8]}@example.com",
        name="First Forge User",
        username="makerone",
    )
    second_headers = _signup(
        f"forge-two-{uuid.uuid4().hex[:8]}@example.com",
        name="Second Forge User",
        username="makertwo",
    )

    first_lock = client.post(
        "/api/account/forge-name",
        headers=first_headers,
        json={"forge_name": "Alpha Forge"},
    )
    assert first_lock.status_code == 200, first_lock.text
    assert first_lock.json()["forge_name"] == "Alpha Forge"
    assert first_lock.json()["card_title"] == "Forge for Alpha Forge"
    assert first_lock.json()["needs_forge_name"] is False

    repeat_lock = client.post(
        "/api/account/forge-name",
        headers=first_headers,
        json={"forge_name": "Beta Forge"},
    )
    assert repeat_lock.status_code == 403

    duplicate_lock = client.post(
        "/api/account/forge-name",
        headers=second_headers,
        json={"forge_name": "alpha forge"},
    )
    assert duplicate_lock.status_code == 400


def test_free_plan_project_quota_blocks_fourth_active_project() -> None:
    headers = _signup(f"quota-{uuid.uuid4().hex[:8]}@example.com", name="Quota User")

    for index in range(3):
        create_response = client.post(
            "/api/projects",
            headers=headers,
            json={"name": f"Project {index + 1}"},
        )
        assert create_response.status_code == 200, create_response.text

    blocked = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "Project 4"},
    )
    assert blocked.status_code == 403

    limits = client.get("/api/account/limits", headers=headers)
    assert limits.status_code == 200
    assert limits.json()["quota_policy"]["max_storage_bytes"] == 500 * 1024 * 1024


def test_account_sessions_surface_and_revoke_current_session() -> None:
    headers = _signup(
        f"sessions-{uuid.uuid4().hex[:8]}@example.com", name="Session User"
    )

    sessions = client.get("/api/account/sessions", headers=headers)
    assert sessions.status_code == 200
    assert sessions.json()["count"] >= 1
    session_id = str(sessions.json()["sessions"][0]["id"]).strip()
    assert session_id

    revoked = client.delete(f"/api/account/sessions/{session_id}", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True

    me_after_revoke = client.get("/api/auth/me", headers=headers)
    assert me_after_revoke.status_code == 401
