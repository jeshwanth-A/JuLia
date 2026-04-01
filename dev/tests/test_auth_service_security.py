from __future__ import annotations

import pytest

from dev.backend.services import auth_service as auth_module
from dev.backend.services.auth_service import AuthService


@pytest.fixture(autouse=True)
def _reset_auth_state(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.delenv("JULIA_DEV_MODE", raising=False)
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()
    yield
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()


def test_dev_mode_defaults_to_false() -> None:
    assert auth_module._is_dev_mode() is False


def test_signup_uses_bcrypt_with_hash_version() -> None:
    service = AuthService()
    email = "secure-user@example.com"
    service.signup(email, "password123", "Secure User")

    user = auth_module._USERS_BY_EMAIL[email]
    assert user.get("hash_version") == "bcrypt-v1"
    assert str(user.get("password_hash", "")).startswith("$2")


def test_login_migrates_legacy_sha256_hashes() -> None:
    service = AuthService()
    email = "legacy-user@example.com"
    auth_module._USERS_BY_EMAIL[email] = {
        "id": "legacy-user",
        "email": email,
        "name": "Legacy User",
        "password_hash": auth_module._hash_password_sha256_legacy("password123"),
    }

    payload = service.login(email, "password123")
    assert payload.get("access_token")

    migrated = auth_module._USERS_BY_EMAIL[email]
    assert migrated.get("hash_version") == "bcrypt-v1"
    assert str(migrated.get("password_hash", "")).startswith("$2")

