from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services import persistence_service as persistence_module
from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.settings_service import SettingsService
from harness.fora.backend.runtime import get_runtime


client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_auth_and_persistence(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
):
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_AUTH_DEBUG_EMAIL_OTP", "1")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(tmp_path / "auth_state.json"))
    monkeypatch.setenv(
        "JULIA_PERSISTENCE_STATE_FILE",
        str(tmp_path / "persistence_state.json"),
    )
    monkeypatch.delenv("JULIA_AUTH_REQUIRE_SIGNUP_EMAIL_OTP", raising=False)
    client.cookies.clear()
    clear_service_container()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()
    auth_module._EMAIL_OTP_CHALLENGES.clear()
    with persistence_module._LOCAL_LOCK:
        persistence_module._LOCAL_SETTINGS.clear()
        persistence_module._LOCAL_STATE_LOADED = False
        persistence_module._LOCAL_STATE_PATH = None
    runtime = get_runtime()
    with runtime.lock:
        runtime.settings_registry.save(runtime.settings_registry.default_payload())
    SettingsService().reset_settings("otp-test-user")
    yield
    client.cookies.clear()
    clear_service_container()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()
    auth_module._EMAIL_OTP_CHALLENGES.clear()
    with persistence_module._LOCAL_LOCK:
        persistence_module._LOCAL_SETTINGS.clear()
        persistence_module._LOCAL_STATE_LOADED = False
        persistence_module._LOCAL_STATE_PATH = None
    runtime = get_runtime()
    with runtime.lock:
        runtime.settings_registry.save(runtime.settings_registry.default_payload())


def test_signup_email_code_toggle_can_be_disabled_from_settings() -> None:
    runtime = get_runtime()
    with runtime.lock:
        payload = runtime.settings_registry.load()
        runtime.settings_registry.set_payload_value(
            payload,
            "security.signup_email_otp_required",
            False,
        )
        runtime.settings_registry.save(payload)

    email = f"signup-no-otp-{uuid.uuid4().hex[:8]}@example.com"
    username = f"no-otp-{uuid.uuid4().hex[:8]}"

    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "No OTP User",
            "username": username,
        },
    )

    assert signup.status_code == 200
    signup_payload = signup.json()
    assert signup_payload.get("email_otp_required") is not True
    assert str(signup_payload.get("access_token", "")).strip()
    assert signup_payload.get("user", {}).get("email") == email


def test_signup_email_code_challenge_and_verification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_AUTH_REQUIRE_SIGNUP_EMAIL_OTP", "1")
    email = f"otp-signup-{uuid.uuid4().hex[:8]}@example.com"
    username = f"otp-user-{uuid.uuid4().hex[:8]}"

    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "OTP User",
            "username": username,
        },
    )
    assert signup.status_code == 200
    signup_payload = signup.json()
    assert signup_payload.get("email_otp_required") is True
    assert signup_payload.get("challenge_mode") == "signup"
    assert signup_payload.get("access_token") == ""
    assert signup_payload.get("user", {}).get("username") == username

    verify = client.post(
        "/api/auth/signup/verify-email-code",
        json={
            "challenge_id": signup_payload["challenge_id"],
            "code": signup_payload["debug_email_code"],
            "email": email,
            "password": "password123",
            "name": "OTP User",
            "username": username,
        },
    )
    assert verify.status_code == 200
    verify_payload = verify.json()
    assert str(verify_payload.get("access_token", "")).strip()
    assert verify_payload.get("user", {}).get("email") == email
    assert verify_payload.get("user", {}).get("username") == username

    headers = {"Authorization": f"Bearer {verify_payload['access_token']}"}
    profile = client.get("/api/account/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["username"] == username


def test_login_email_code_challenge_when_toggle_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_AUTH_REQUIRE_SIGNUP_EMAIL_OTP", "0")
    email = f"otp-login-{uuid.uuid4().hex[:8]}@example.com"
    username = f"otp-login-{uuid.uuid4().hex[:8]}"

    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "OTP Login User",
            "username": username,
        },
    )
    assert signup.status_code == 200
    signup_payload = signup.json()
    user_id = str(signup_payload.get("user", {}).get("id", "")).strip()
    assert user_id

    PersistenceService().set_user_settings(
        user_id,
        {"security": {"email_otp_on_login": True}},
    )
    client.cookies.clear()

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert login.status_code == 200
    login_payload = login.json()
    assert login_payload.get("email_otp_required") is True
    assert login_payload.get("challenge_mode") == "login"
    assert login_payload.get("access_token") == ""

    verify = client.post(
        "/api/auth/login/verify-email-code",
        json={
            "challenge_id": login_payload["challenge_id"],
            "code": login_payload["debug_email_code"],
        },
    )
    assert verify.status_code == 200
    verify_payload = verify.json()
    assert str(verify_payload.get("access_token", "")).strip()
    assert verify_payload.get("user", {}).get("email") == email
