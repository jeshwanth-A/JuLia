from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from dev.backend.forge_config import FORGE_FREE_STORAGE_CAP_BYTES
from dev.backend.main import app
from dev.backend.services import auth_service as auth_module
from dev.backend.services.container import clear_service_container
from dev.backend.services.marketplace_account_service import MarketplaceAccountService
from dev.backend.services.persistence_service import clear_local_persistence_state


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_phase6_launch_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(tmp_path / "auth_state.json"))
    monkeypatch.setenv(
        "JULIA_PERSISTENCE_STATE_FILE",
        str(tmp_path / "persistence_state.json"),
    )
    monkeypatch.delenv("FORGE_RESERVED_A_EMAIL", raising=False)
    monkeypatch.delenv("FORGE_AISHWARYA_EMAIL", raising=False)
    clear_service_container()
    clear_local_persistence_state()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()


def _signup(email: str, name: str = "Forge User", password: str = "password123") -> dict[str, str]:
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": password, "name": name},
    )
    assert response.status_code == 200, response.text
    token = str(response.json()["access_token"]).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_phase6_auth_smoke_covers_forgot_reset_login_and_logout() -> None:
    email = f"launch-{uuid.uuid4().hex[:8]}@example.com"
    _signup(email, name="Launch User", password="password123")

    forgot = client.post("/api/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    assert forgot.json()["sent"] is True

    reset_token = next(
        token
        for token, payload in auth_module._PASSWORD_RESET_TOKENS.items()
        if str(payload.get("email", "")).strip().lower() == email
    )

    reset = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "password": "changed-pass-123"},
    )
    assert reset.status_code == 200
    assert reset.json()["updated"] is True

    old_login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "changed-pass-123"},
    )
    assert new_login.status_code == 200
    access_token = str(new_login.json()["access_token"]).strip()
    assert access_token

    logout = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert logout.status_code == 200
    assert logout.json()["logged_out"] is True


def test_phase6_private_reserved_a_mapping_claims_username_and_member_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reserved_email = f"aishwarya-{uuid.uuid4().hex[:8]}@example.com"
    monkeypatch.setenv("FORGE_RESERVED_A_EMAIL", reserved_email)

    headers = _signup(reserved_email, name="Aishwarya")

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "a"
    assert me.json()["user"]["member_number"] == 1

    profile = client.get("/api/account/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["username"] == "a"
    assert profile.json()["member_number"] == 1
    assert profile.json()["card_title"] == "Forge for a"


def test_phase6_storage_smoke_blocks_writes_when_free_cap_is_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _signup(f"quota-{uuid.uuid4().hex[:8]}@example.com", name="Quota User")

    monkeypatch.setattr(
        MarketplaceAccountService,
        "_managed_storage_bytes",
        lambda self, user_id: FORGE_FREE_STORAGE_CAP_BYTES - 1024,
    )

    response = client.post(
        "/api/account/uploads/check",
        headers=headers,
        json={
          "file_name": "quota-proof.txt",
          "content_type": "text/plain",
          "size_bytes": 4096,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["allowed"] is False
    assert payload["reason"] == "storage_full"
    assert payload["quota_policy"]["max_storage_bytes"] == FORGE_FREE_STORAGE_CAP_BYTES
