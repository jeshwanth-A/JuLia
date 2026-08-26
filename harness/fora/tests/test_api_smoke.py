from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend import main as backend_main
from harness.fora.backend.main import app
from harness.fora.backend.routers import account as account_router
from harness.fora.backend.routers import auth as auth_router
from harness.fora.backend.routers import settings as settings_router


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


def test_ready_endpoint_reports_dependencies_and_slos() -> None:
    response = client.get("/ready", headers={"X-Request-ID": "req-ready-smoke"})
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == "req-ready-smoke"
    payload = response.json()
    assert payload.get("status") == "ok"
    assert payload.get("ready") is True
    assert isinstance(payload.get("dependencies"), dict)
    assert isinstance(payload.get("slo"), dict)
    assert "availability_target_percent" in payload["slo"]


def test_metrics_endpoint_exposes_prometheus_metrics() -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "forge_api_requests_total" in response.text
    assert "forge_api_request_duration_seconds_bucket" in response.text
    assert "forge_dependency_health" in response.text


def test_error_payloads_echo_request_id() -> None:
    response = client.get("/api/models", headers={"X-Request-ID": "req-auth-error"})
    assert response.status_code == 401
    assert response.headers.get("X-Request-ID") == "req-auth-error"
    payload = response.json()
    assert payload.get("request_id") == "req-auth-error"
    assert payload.get("error", {}).get("request_id") == "req-auth-error"


def test_ready_endpoint_fails_when_production_dependencies_are_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("JULIA_SMTP_HOST", raising=False)
    monkeypatch.delenv("JULIA_SMTP_FROM_EMAIL", raising=False)

    response = client.get("/ready")
    assert response.status_code == 503
    payload = response.json()
    assert payload.get("status") == "fail"
    assert payload.get("ready") is False
    assert payload.get("dependencies", {}).get("persistence", {}).get("status") == "fail"
    assert payload.get("dependencies", {}).get("smtp", {}).get("status") == "fail"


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


def test_models_endpoint_ignores_dev_bypass_header_and_cookie_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    client.cookies.set("julia_dev_bypass", "developer")

    response = client.get("/api/models", headers={"X-Julia-Dev-Bypass": "1"})

    assert response.status_code == 401


def test_auth_me_ignores_dev_bypass_header_and_cookie_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    client.cookies.set("julia_dev_bypass", "developer")

    response = client.get("/api/auth/me", headers={"X-Julia-Dev-Bypass": "1"})

    assert response.status_code == 401


def test_bootstrap_auth_routes_fail_fast_without_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("JULIA_DEV_MODE", raising=False)
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")

    def unexpected_service_resolution():
        raise AssertionError("protected bootstrap route resolved a service before auth")

    app.dependency_overrides[account_router.get_marketplace_account_service] = (
        unexpected_service_resolution
    )
    app.dependency_overrides[settings_router.get_settings_service] = (
        unexpected_service_resolution
    )
    monkeypatch.setattr(auth_router, "get_auth_service", unexpected_service_resolution)
    try:
        for path in ("/api/account/profile", "/api/settings", "/api/auth/me"):
            response = client.get(path)
            assert response.status_code == 401
            assert response.json().get("detail") == "Missing Authorization header."
    finally:
        app.dependency_overrides.pop(
            account_router.get_marketplace_account_service,
            None,
        )
        app.dependency_overrides.pop(settings_router.get_settings_service, None)


def test_openapi_does_not_expose_dev_bypass_header() -> None:
    paths = app.openapi()["paths"]

    for path, method in (("/api/models", "get"), ("/api/auth/me", "get")):
        parameters = paths[path][method].get("parameters", [])
        assert all(
            parameter.get("name") != "X-Julia-Dev-Bypass"
            for parameter in parameters
        )


def test_production_cors_headers_do_not_advertise_dev_bypass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")

    assert "X-Julia-Dev-Bypass" not in backend_main._allowed_cors_headers()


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
