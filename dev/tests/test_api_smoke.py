from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from dev.backend.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies() -> None:
    client.cookies.clear()


def _signup_token(prefix: str) -> str:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Smoke User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return token


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json().get("status") == "ok"


def test_models_endpoint_requires_auth_without_dev_mode(monkeypatch) -> None:
    monkeypatch.delenv("JULIA_DEV_MODE", raising=False)
    response = client.get("/api/models")
    assert response.status_code == 401


def test_models_endpoint_accepts_dev_bypass_header_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    response = client.get("/api/models", headers={"X-Julia-Dev-Bypass": "1"})
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload.get("models"), list)


def test_models_endpoint_rejects_dev_bypass_when_dev_mode_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("JULIA_DEV_MODE", raising=False)
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    response = client.get("/api/models", headers={"X-Julia-Dev-Bypass": "1"})
    assert response.status_code == 401


def test_models_endpoint_accepts_valid_bearer_token() -> None:
    token = _signup_token("smoke-models")
    response = client.get("/api/models", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload.get("models"), list)
    assert len(payload["models"]) >= 1


def test_packages_endpoint_requires_auth_without_dev_mode(monkeypatch) -> None:
    monkeypatch.delenv("JULIA_DEV_MODE", raising=False)
    response = client.get("/api/packages")
    assert response.status_code == 401


def test_packages_endpoint_accepts_valid_bearer_token() -> None:
    token = _signup_token("smoke-plugins")
    response = client.get("/api/packages", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload.get("packages"), list)


def test_legacy_plugins_endpoint_alias_remains_available() -> None:
    token = _signup_token("smoke-plugins-legacy")
    response = client.get("/api/plugins", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload.get("plugins"), list)


def test_auth_signup_returns_bearer_token() -> None:
    token = _signup_token("smoke-auth")
    assert token


def test_logout_revokes_token_access() -> None:
    token = _signup_token("smoke-logout")
    logout = client.post(
        "/api/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert logout.status_code == 200
    assert logout.json().get("logged_out") is True

    after = client.get("/api/models", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401


def test_expired_token_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("JULIA_TOKEN_TTL_SECONDS", "0")
    token = _signup_token("smoke-expired")
    response = client.get("/api/models", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_http_error_schema_is_standardized() -> None:
    response = client.get("/api/models/not-real-model")
    assert response.status_code == 401
    payload = response.json()
    assert isinstance(payload.get("detail"), str)
    error = payload.get("error")
    assert isinstance(error, dict)
    assert error.get("code") == "http_401"
    assert error.get("retryable") is False


def test_signup_returns_service_unavailable_when_supabase_auth_is_unconfigured(
    monkeypatch,
) -> None:
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    response = client.post(
        "/api/auth/signup",
        json={
            "email": f"blocked-{uuid.uuid4().hex[:8]}@example.com",
            "password": "password123",
            "name": "Blocked User",
        },
    )
    assert response.status_code == 503
