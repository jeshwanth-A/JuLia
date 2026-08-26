from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from harness.fora.backend.routers import auth as auth_router
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services.auth_service import AuthService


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


def test_session_tokens_are_stored_by_hash_only() -> None:
    service = AuthService()

    payload = service.signup("hash-only@example.com", "password123", "Hash Only User")

    access_token = str(payload["access_token"])
    refresh_token = str(payload["refresh_token"])
    access_hash = auth_module._hash_session_token(access_token)
    refresh_hash = auth_module._hash_session_token(refresh_token)

    assert access_token not in auth_module._SESSIONS
    assert refresh_token not in auth_module._REFRESH_SESSIONS
    assert access_hash in auth_module._SESSIONS
    assert refresh_hash in auth_module._REFRESH_SESSIONS
    assert all(
        "access_token" not in session and "refresh_token" not in session
        for session in auth_module._SECURITY_SESSIONS.values()
    )


def test_supabase_current_user_rejects_revoked_access_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")

    class _FakeAuth:
        def get_user(self, token: str | None = None, jwt: str | None = None):
            _ = token or jwt
            return SimpleNamespace(
                user=SimpleNamespace(
                    id="supabase-user",
                    email="supabase-user@example.com",
                    user_metadata={"name": "Supabase User"},
                    app_metadata={"provider": "password"},
                )
            )

    class _FakeClient:
        auth = _FakeAuth()

    monkeypatch.setattr(auth_module, "_supabase_auth_client", lambda: _FakeClient())

    service = AuthService()
    access_token = "supabase-access-token"
    refresh_token = "supabase-refresh-token"
    expires_at = time.time() + 3600
    auth_module._store_session_record(
        access_token,
        auth_module._SESSIONS,
        user_id="supabase-user",
        expires_at=expires_at,
    )
    auth_module._store_session_record(
        refresh_token,
        auth_module._REFRESH_SESSIONS,
        user_id="supabase-user",
        expires_at=expires_at,
    )
    session_id = auth_module._register_security_session(
        "supabase-user",
        access_token,
        refresh_token,
        provider="password",
    )

    payload = service.current_user(f"Bearer {access_token}")
    assert payload["id"] == "supabase-user"

    assert auth_module.revoke_security_session("supabase-user", session_id) is True
    with pytest.raises(PermissionError, match="Invalid or expired token."):
        service.current_user(f"Bearer {access_token}")


def test_auth_rate_limit_denial_sets_retry_after_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={},
    )
    monkeypatch.setattr(
        auth_router,
        "consume_auth_rate_limit",
        lambda *_args, **_kwargs: {
            "allowed": False,
            "attempt_count": 20,
            "retry_after_seconds": 17,
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        auth_router._enforce_rate_limit(
            request,
            "login",
            identifier="rate-limit@example.com",
        )

    assert exc_info.value.status_code == 429
    assert exc_info.value.headers == {"Retry-After": "17"}


def test_auth_rate_limit_infra_failure_returns_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={},
    )
    monkeypatch.setattr(
        auth_router,
        "consume_auth_rate_limit",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("rpc missing")),
    )

    with pytest.raises(HTTPException) as exc_info:
        auth_router._enforce_rate_limit(request, "login")

    assert exc_info.value.status_code == 503

