from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services import billing_service as billing_module
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.persistence_service import clear_local_persistence_state


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state(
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
    clear_local_persistence_state()
    clear_service_container()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    billing_module._SUBSCRIPTIONS.clear()
    billing_module._PURCHASES.clear()
    billing_module._CHECKOUTS.clear()


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Seller Bootstrap User"},
    )
    assert response.status_code == 200
    token = str(response.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_seller_bootstrap_requires_explicit_onboarding_action() -> None:
    headers = _auth_headers("seller-bootstrap")

    before = client.get("/api/auth/me", headers=headers)
    assert before.status_code == 200
    assert before.json()["user"]["is_seller"] is False

    passive = client.get("/api/seller/onboarding", headers=headers)
    assert passive.status_code == 200

    after_passive = client.get("/api/auth/me", headers=headers)
    assert after_passive.status_code == 200
    assert after_passive.json()["user"]["is_seller"] is False

    explicit = client.post("/api/billing/seller/onboarding", headers=headers, json={})
    assert explicit.status_code == 200

    after_explicit = client.get("/api/auth/me", headers=headers)
    assert after_explicit.status_code == 200
    assert after_explicit.json()["user"]["is_seller"] is True
