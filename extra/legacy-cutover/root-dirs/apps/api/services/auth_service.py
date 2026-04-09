"""Lightweight auth bridge for API scaffolding."""

from __future__ import annotations

import bcrypt
import base64
import hashlib
import json
import os
from pathlib import Path
import smtplib
import socket
import secrets
import ssl
import time
import uuid
from email.message import EmailMessage
from threading import RLock
from typing import Any, Dict
import urllib.error
import urllib.request

from dev.backend.adapters.supabase_adapter import get_supabase_client
from dev.backend.forge_config import FORGE_ADMIN_EMAIL
from dev.backend.runtime import get_runtime
from dev.backend.services.persistence_service import PersistenceService
from system.kernel.paths import USER_SETTINGS_ROOT, ensure_canonical_roots


_USERS_BY_EMAIL: Dict[str, Dict[str, Any]] = {}
_SESSIONS: Dict[str, Dict[str, Any]] = {}
_REFRESH_SESSIONS: Dict[str, Dict[str, Any]] = {}
_PASSWORD_RESET_TOKENS: Dict[str, Dict[str, Any]] = {}
_SECURITY_SESSIONS: Dict[str, Dict[str, Any]] = {}
_EMAIL_OTP_CHALLENGES: Dict[str, Dict[str, Any]] = {}
_AUTH_LOCK = RLock()

_DEV_USERS: Dict[str, Dict[str, Any]] = {
    "developer": {
        "id": "dev-local-user",
        "email": "dev@julia.local",
        "name": "Local Developer",
        "roles": ["admin", "seller", "buyer"],
        "is_admin": True,
        "is_seller": True,
    },
    "buyer": {
        "id": "buyer-local-user",
        "email": "buyer@julia.local",
        "name": "Local Buyer",
        "roles": ["buyer"],
        "is_admin": False,
        "is_seller": False,
    },
}

_HASH_VERSION_SHA256 = "sha256-v1"
_HASH_VERSION_BCRYPT = "bcrypt-v1"


def _auth_state_file() -> Path:
    override = str(os.getenv("JULIA_AUTH_STATE_FILE", "")).strip()
    if override:
        return Path(override).expanduser().resolve()
    ensure_canonical_roots()
    return USER_SETTINGS_ROOT / "auth_state.json"


def _load_auth_state() -> None:
    state_file = _auth_state_file()
    if not state_file.exists():
        return
    try:
        payload = json.loads(state_file.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(payload, dict):
        return

    users = payload.get("users")
    sessions = payload.get("sessions")
    refresh_sessions = payload.get("refresh_sessions")
    reset_tokens = payload.get("password_reset_tokens")
    security_sessions = payload.get("security_sessions")
    email_otp_challenges = payload.get("email_otp_challenges")
    if isinstance(users, dict):
        _USERS_BY_EMAIL.update(
            {
                str(key): value
                for key, value in users.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
        )
    if isinstance(sessions, dict):
        _SESSIONS.update(
            {
                str(key): value
                for key, value in sessions.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
        )
    if isinstance(refresh_sessions, dict):
        _REFRESH_SESSIONS.update(
            {
                str(key): value
                for key, value in refresh_sessions.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
        )
    if isinstance(reset_tokens, dict):
        _PASSWORD_RESET_TOKENS.update(
            {
                str(key): value
                for key, value in reset_tokens.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
        )
    if isinstance(security_sessions, dict):
        _SECURITY_SESSIONS.update(
            {
                str(key): value
                for key, value in security_sessions.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
        )
    if isinstance(email_otp_challenges, dict):
        _EMAIL_OTP_CHALLENGES.update(
            {
                str(key): value
                for key, value in email_otp_challenges.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
        )


def _persist_auth_state() -> None:
    state_file = _auth_state_file()
    state_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "users": _USERS_BY_EMAIL,
        "sessions": _SESSIONS,
        "refresh_sessions": _REFRESH_SESSIONS,
        "password_reset_tokens": _PASSWORD_RESET_TOKENS,
        "security_sessions": _SECURITY_SESSIONS,
        "email_otp_challenges": _EMAIL_OTP_CHALLENGES,
    }
    state_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _is_dev_mode() -> bool:
    """Return True when running in local dev mode (no auth required)."""
    token = str(os.getenv("JULIA_DEV_MODE", "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


def is_dev_mode_enabled() -> bool:
    return _is_dev_mode()


def _is_truthy_flag(value: str | None) -> bool:
    token = str(value or "").strip().lower()
    return token in {"1", "true", "yes", "on"}


def _normalize_dev_bypass_persona(value: str | None) -> str | None:
    token = str(value or "").strip().lower()
    if not token:
        return None
    if token in {"buyer", "user", "customer"}:
        return "buyer"
    if token in {"developer", "dev", "admin", "seller"} or _is_truthy_flag(token):
        return "developer"
    return None


def _auth_mode() -> str:
    token = str(os.getenv("JULIA_AUTH_MODE", "")).strip().lower()
    if token in {"mock", "supabase"}:
        return token
    return "mock"


def _is_production_mode() -> bool:
    token = (
        str(
            os.getenv("JULIA_ENV")
            or os.getenv("APP_ENV")
            or os.getenv("ENV")
            or os.getenv("PYTHON_ENV")
            or ""
        )
        .strip()
        .lower()
    )
    return token in {"prod", "production"}


def resolve_dev_bypass_user(flag: str | None) -> Dict[str, Any] | None:
    dev_bypass_allowed = is_dev_mode_enabled() or (
        not _is_production_mode() and _auth_mode() == "mock"
    )
    if _is_production_mode() or not dev_bypass_allowed:
        return None
    persona = _normalize_dev_bypass_persona(flag)
    if persona is None:
        return None
    return dict(_DEV_USERS[persona])


def _supabase_url() -> str:
    return str(
        os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or ""
    ).strip()


def _supabase_service_key() -> str:
    return str(
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SERVICE_KEY")
        or ""
    ).strip()


def _supabase_public_key() -> str:
    return str(
        os.getenv("SUPABASE_ANON_KEY")
        or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        or ""
    ).strip()


def _looks_like_jwt(value: str) -> bool:
    token = str(value).strip()
    if not token:
        return False
    parts = token.split(".")
    return len(parts) >= 2 and all(part.strip() for part in parts[:2])


def _supabase_key() -> str:
    return _supabase_service_key() or _supabase_public_key()


def validate_auth_guardrails() -> None:
    """Reject unsafe auth configuration in production-like environments."""
    if not _is_production_mode():
        return
    if _is_dev_mode():
        raise RuntimeError("JULIA_DEV_MODE must be disabled in production.")
    if _auth_mode() != "supabase":
        raise RuntimeError("JULIA_AUTH_MODE must be set to 'supabase' in production.")
    if not _supabase_url():
        raise RuntimeError("SUPABASE_URL is required in production.")
    if not _supabase_service_key():
        raise RuntimeError(
            "SUPABASE_SERVICE_ROLE_KEY or SUPABASE_SERVICE_KEY is required in production."
        )


def _signup_email_otp_required() -> bool:
    raw = os.getenv("JULIA_AUTH_REQUIRE_SIGNUP_EMAIL_OTP")
    if raw is not None and str(raw).strip():
        token = str(raw).strip().lower()
        return token not in {"0", "false", "no", "off"}
    try:
        runtime = get_runtime()
        with runtime.lock:
            payload = runtime.settings_registry.load()
        value = runtime.settings_registry.get_payload_value(
            payload,
            "security.signup_email_otp_required",
            True,
        )
        return bool(value)
    except Exception:
        return True


def _email_otp_ttl_seconds() -> int:
    raw = str(os.getenv("JULIA_EMAIL_OTP_TTL_SECONDS", "600")).strip()
    try:
        return max(120, int(raw))
    except ValueError:
        return 600


def _email_otp_resend_cooldown_seconds() -> int:
    raw = str(os.getenv("JULIA_EMAIL_OTP_RESEND_COOLDOWN_SECONDS", "30")).strip()
    try:
        return max(5, int(raw))
    except ValueError:
        return 30


def _email_otp_max_attempts() -> int:
    raw = str(os.getenv("JULIA_EMAIL_OTP_MAX_ATTEMPTS", "6")).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 6


def _email_otp_debug_enabled() -> bool:
    token = str(os.getenv("JULIA_AUTH_DEBUG_EMAIL_OTP", "")).strip().lower()
    if token in {"1", "true", "yes", "on"}:
        return True
    return not _is_production_mode()


def _hash_email_otp(code: str) -> str:
    return hashlib.sha256(str(code).strip().encode("utf-8")).hexdigest()


def _mask_email(email: str) -> str:
    token = str(email).strip().lower()
    local_part, _, domain = token.partition("@")
    if not local_part or not domain:
        return token
    if len(local_part) <= 2:
        masked_local = f"{local_part[:1]}*"
    else:
        masked_local = (
            f"{local_part[:1]}{'*' * max(1, len(local_part) - 2)}{local_part[-1:]}"
        )
    return f"{masked_local}@{domain}"


def _nested_setting(payload: Dict[str, Any] | None, *path: str) -> Any:
    current: Any = payload if isinstance(payload, dict) else {}
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _email_otp_required_on_login(user_id: str) -> bool:
    token = str(user_id).strip()
    if not token:
        return False
    try:
        settings = _persistence().get_user_settings(token)
    except Exception:
        return False
    return bool(_nested_setting(settings, "security", "email_otp_on_login"))


def _smtp_host() -> str:
    return str(os.getenv("JULIA_SMTP_HOST", "")).strip()


def _smtp_port() -> int:
    raw = str(os.getenv("JULIA_SMTP_PORT", "587")).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 587


def _smtp_username() -> str:
    return str(os.getenv("JULIA_SMTP_USERNAME", "")).strip()


def _smtp_password() -> str:
    return str(os.getenv("JULIA_SMTP_PASSWORD", "")).strip()


def _smtp_from_email() -> str:
    return str(os.getenv("JULIA_SMTP_FROM_EMAIL", "")).strip()


def _smtp_from_name() -> str:
    return str(os.getenv("JULIA_SMTP_FROM_NAME") or "Forge").strip() or "Forge"


def _smtp_use_ssl() -> bool:
    return _is_truthy_flag(os.getenv("JULIA_SMTP_USE_SSL"))


def _smtp_use_tls() -> bool:
    token = str(os.getenv("JULIA_SMTP_USE_TLS", "1")).strip().lower()
    return token not in {"0", "false", "no", "off"}


def _deliver_email(to_email: str, subject: str, text_body: str) -> None:
    host = _smtp_host()
    from_email = _smtp_from_email()
    if not host or not from_email:
        if _is_production_mode():
            raise RuntimeError("Email delivery is not configured.")
        return

    message = EmailMessage()
    message["To"] = str(to_email).strip().lower()
    message["From"] = f"{_smtp_from_name()} <{from_email}>"
    message["Subject"] = subject
    message.set_content(text_body)

    if _smtp_use_ssl():
        with smtplib.SMTP_SSL(
            host,
            _smtp_port(),
            timeout=15,
            context=ssl.create_default_context(),
        ) as smtp:
            username = _smtp_username()
            password = _smtp_password()
            if username or password:
                smtp.login(username, password)
            smtp.send_message(message)
        return

    with smtplib.SMTP(host, _smtp_port(), timeout=15) as smtp:
        if _smtp_use_tls():
            smtp.starttls(context=ssl.create_default_context())
        username = _smtp_username()
        password = _smtp_password()
        if username or password:
            smtp.login(username, password)
        smtp.send_message(message)


def _deliver_email_otp(email: str, code: str, *, mode: str) -> None:
    mode_token = str(mode).strip().lower() or "login"
    subject = "Your Forge verification code"
    body = "\n".join(
        [
            "Forge verification code",
            "",
            f"Use this code to complete your {'signup' if mode_token == 'signup' else 'sign-in'}:",
            "",
            f"  {code}",
            "",
            f"This code expires in {_email_otp_ttl_seconds() // 60} minutes.",
            "If you did not request this, you can ignore this email.",
        ]
    )
    _deliver_email(email, subject, body)


def _cleanup_email_otp_challenges() -> None:
    now = time.time()
    stale_ids = [
        challenge_id
        for challenge_id, payload in _EMAIL_OTP_CHALLENGES.items()
        if float(payload.get("expires_at", 0.0) or 0.0) <= now
    ]
    changed = False
    for challenge_id in stale_ids:
        _EMAIL_OTP_CHALLENGES.pop(challenge_id, None)
        changed = True
    if changed:
        _persist_auth_state()


def _challenge_user_payload(
    *,
    challenge_id: str,
    email: str,
    name: str = "",
    username: str = "",
) -> Dict[str, Any]:
    normalized_email = str(email).strip().lower()
    display_name = str(name).strip()
    requested_username = str(username).strip()
    return {
        "id": f"challenge:{challenge_id}",
        "email": normalized_email,
        "name": display_name,
        "username": requested_username or None,
        "forge_name": None,
        "card_title": None,
        "needs_forge_setup": True,
        "member_number": None,
        "roles": ["admin", "buyer"]
        if normalized_email == FORGE_ADMIN_EMAIL
        else ["buyer"],
        "is_admin": normalized_email == FORGE_ADMIN_EMAIL,
        "is_seller": False,
    }


def _email_otp_challenge_response(
    challenge: Dict[str, Any],
    *,
    code: str | None = None,
) -> Dict[str, Any]:
    email = str(challenge.get("email", "")).strip().lower()
    mode = str(challenge.get("mode", "")).strip().lower() or "login"
    payload: Dict[str, Any] = {
        "access_token": "",
        "refresh_token": "",
        "token_type": "bearer",
        "user": challenge.get("user")
        if isinstance(challenge.get("user"), dict)
        else _challenge_user_payload(
            challenge_id=str(challenge.get("id", "")).strip(),
            email=email,
            name=str(challenge.get("display_name", "")).strip(),
            username=str(challenge.get("requested_username", "")).strip(),
        ),
        "challenge_id": str(challenge.get("id", "")).strip(),
        "challenge_mode": mode,
        "email_otp_required": True,
        "challenge_expires_at": int(float(challenge.get("expires_at", 0.0) or 0.0)),
        "challenge_email": email,
        "challenge_email_hint": _mask_email(email),
    }
    if _email_otp_debug_enabled() and code:
        payload["debug_email_code"] = code
    return payload


def _start_email_otp_challenge(
    *,
    mode: str,
    email: str,
    user: Dict[str, Any],
    user_id: str = "",
    display_name: str = "",
    requested_username: str = "",
    pending_signup: Dict[str, Any] | None = None,
    pending_auth_result: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    normalized_email = _normalize_email(email)
    challenge_id = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = time.time()
    challenge = {
        "id": challenge_id,
        "mode": str(mode).strip().lower() or "login",
        "email": normalized_email,
        "user_id": str(user_id).strip(),
        "display_name": str(display_name).strip(),
        "requested_username": str(requested_username).strip(),
        "user": dict(user),
        "pending_signup": dict(pending_signup or {}),
        "pending_auth_result": dict(pending_auth_result or {}),
        "code_hash": _hash_email_otp(code),
        "attempts_remaining": _email_otp_max_attempts(),
        "created_at": _utc_now(),
        "last_sent_at": now,
        "expires_at": now + _email_otp_ttl_seconds(),
    }
    _deliver_email_otp(normalized_email, code, mode=challenge["mode"])
    with _AUTH_LOCK:
        _cleanup_email_otp_challenges()
        _EMAIL_OTP_CHALLENGES[challenge_id] = challenge
        _persist_auth_state()
    return _email_otp_challenge_response(challenge, code=code)


def _require_email_otp_challenge(challenge_id: str, *, mode: str) -> Dict[str, Any]:
    token = str(challenge_id).strip()
    expected_mode = str(mode).strip().lower()
    if not token:
        raise ValueError("challenge_id is required.")
    with _AUTH_LOCK:
        _cleanup_email_otp_challenges()
        challenge = _EMAIL_OTP_CHALLENGES.get(token)
        if not isinstance(challenge, dict):
            raise PermissionError("Verification code is invalid or expired.")
        if str(challenge.get("mode", "")).strip().lower() != expected_mode:
            raise PermissionError("Verification code is invalid or expired.")
        return dict(challenge)


def _verify_email_otp_challenge(
    challenge_id: str,
    code: str,
    *,
    mode: str,
) -> Dict[str, Any]:
    token = str(challenge_id).strip()
    raw_code = str(code).strip()
    if not token:
        raise ValueError("challenge_id is required.")
    if len(raw_code) < 4:
        raise ValueError("Verification code is required.")

    with _AUTH_LOCK:
        _cleanup_email_otp_challenges()
        challenge = _EMAIL_OTP_CHALLENGES.get(token)
        if not isinstance(challenge, dict):
            raise PermissionError("Verification code is invalid or expired.")
        if str(challenge.get("mode", "")).strip().lower() != str(mode).strip().lower():
            raise PermissionError("Verification code is invalid or expired.")
        if float(challenge.get("expires_at", 0.0) or 0.0) <= time.time():
            _EMAIL_OTP_CHALLENGES.pop(token, None)
            _persist_auth_state()
            raise PermissionError("Verification code is invalid or expired.")
        expected_hash = str(challenge.get("code_hash", "")).strip()
        if not expected_hash or not secrets.compare_digest(
            expected_hash, _hash_email_otp(raw_code)
        ):
            attempts_remaining = max(
                0, int(challenge.get("attempts_remaining", 0) or 0) - 1
            )
            challenge["attempts_remaining"] = attempts_remaining
            if attempts_remaining <= 0:
                _EMAIL_OTP_CHALLENGES.pop(token, None)
            else:
                _EMAIL_OTP_CHALLENGES[token] = challenge
            _persist_auth_state()
            raise PermissionError("Verification code is invalid or expired.")
        _EMAIL_OTP_CHALLENGES.pop(token, None)
        _persist_auth_state()
        return dict(challenge)


def _revoke_user_sessions(user_id: str) -> bool:
    token = str(user_id).strip()
    if not token:
        return False

    cleared = False
    stale_session_ids = [
        session_id
        for session_id, payload in _SECURITY_SESSIONS.items()
        if str(payload.get("user_id", "")).strip() == token
    ]
    for session_id in stale_session_ids:
        cleared = _clear_security_session(session_id) or cleared
    for store in (_SESSIONS, _REFRESH_SESSIONS):
        stale_tokens = [
            session_token
            for session_token, payload in store.items()
            if str(payload.get("user_id", "")).strip() == token
        ]
        for session_token in stale_tokens:
            store.pop(session_token, None)
            cleared = True
    return cleared


def _normalize_email(email: str) -> str:
    token = str(email).strip().lower()
    if not token or "@" not in token:
        raise ValueError("A valid email is required.")
    return token


def _validate_password(password: str) -> str:
    raw = str(password)
    if len(raw) < 8:
        raise ValueError("Password must be at least 8 characters.")
    return raw


def _hash_password(password: str) -> str:
    raw = _validate_password(password)
    hashed = bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def _hash_password_sha256_legacy(password: str) -> str:
    raw = _validate_password(password)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _token_ttl_seconds(env_key: str, fallback: int) -> int:
    raw_ttl = str(os.getenv(env_key, str(fallback))).strip()
    try:
        return max(0, int(raw_ttl))
    except ValueError:
        return fallback


def _access_token_ttl_seconds() -> int:
    return _token_ttl_seconds("JULIA_TOKEN_TTL_SECONDS", 86400)


def _refresh_token_ttl_seconds() -> int:
    return _token_ttl_seconds("JULIA_REFRESH_TOKEN_TTL_SECONDS", 2592000)


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _persistence() -> PersistenceService:
    return PersistenceService()


def _password_hash_version(user: Dict[str, Any]) -> str:
    token = str(user.get("hash_version", "")).strip().lower()
    if token in {_HASH_VERSION_BCRYPT, "bcrypt"}:
        return _HASH_VERSION_BCRYPT
    if token in {_HASH_VERSION_SHA256, "sha256"}:
        return _HASH_VERSION_SHA256
    stored_hash = str(user.get("password_hash", ""))
    if stored_hash.startswith("$2"):
        return _HASH_VERSION_BCRYPT
    return _HASH_VERSION_SHA256


def _verify_password_and_migrate(user: Dict[str, Any], password: str) -> bool:
    raw = _validate_password(password)
    stored_hash = str(user.get("password_hash", ""))
    if not stored_hash:
        return False

    version = _password_hash_version(user)
    if version == _HASH_VERSION_BCRYPT:
        try:
            return bcrypt.checkpw(raw.encode("utf-8"), stored_hash.encode("utf-8"))
        except ValueError:
            return False

    expected = _hash_password_sha256_legacy(raw)
    if not secrets.compare_digest(stored_hash, expected):
        return False
    user["password_hash"] = _hash_password(raw)
    user["hash_version"] = _HASH_VERSION_BCRYPT
    return True


def _issue_session_token(
    user_id: str,
    session_store: Dict[str, Dict[str, Any]],
    ttl_seconds: int,
) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    expires_at = now + ttl_seconds if ttl_seconds > 0 else now - 1
    session_store[token] = {"user_id": user_id, "expires_at": float(expires_at)}
    _persist_auth_state()
    return token


def _issue_access_token(user_id: str) -> str:
    return _issue_session_token(user_id, _SESSIONS, _access_token_ttl_seconds())


def _issue_refresh_token(user_id: str) -> str:
    return _issue_session_token(
        user_id,
        _REFRESH_SESSIONS,
        _refresh_token_ttl_seconds(),
    )


def _session_expiry(
    token: str,
    session_store: Dict[str, Dict[str, Any]],
) -> int | None:
    session = session_store.get(token)
    if not isinstance(session, dict):
        return None
    expires_at = float(session.get("expires_at", 0.0))
    if expires_at <= time.time():
        session_store.pop(token, None)
        _persist_auth_state()
        return None
    return int(expires_at)


def _register_security_session(
    user_id: str,
    access_token: str,
    refresh_token: str,
    *,
    provider: str | None = None,
) -> str:
    session_id = str(uuid.uuid4())
    payload = {
        "id": session_id,
        "user_id": str(user_id).strip(),
        "access_token": str(access_token).strip(),
        "refresh_token": str(refresh_token).strip(),
        "provider": str(provider or "").strip().lower(),
        "created_at": _utc_now(),
        "last_active_at": _utc_now(),
        "revoked": False,
    }
    _SECURITY_SESSIONS[session_id] = payload
    if access_token in _SESSIONS:
        _SESSIONS[access_token]["session_id"] = session_id
    if refresh_token in _REFRESH_SESSIONS:
        _REFRESH_SESSIONS[refresh_token]["session_id"] = session_id
    return session_id


def _clear_security_session(session_id: str) -> bool:
    token = str(session_id).strip()
    if not token:
        return False
    session = _SECURITY_SESSIONS.pop(token, None)
    if not isinstance(session, dict):
        return False
    access_token = str(session.get("access_token", "")).strip()
    refresh_token = str(session.get("refresh_token", "")).strip()
    if access_token:
        _SESSIONS.pop(access_token, None)
    if refresh_token:
        _REFRESH_SESSIONS.pop(refresh_token, None)
    return True


def _reset_token_ttl_seconds() -> int:
    raw_ttl = str(os.getenv("JULIA_RESET_TOKEN_TTL_SECONDS", "3600")).strip()
    try:
        return max(60, int(raw_ttl))
    except ValueError:
        return 3600


def _find_user_by_id(user_id: str) -> Dict[str, Any] | None:
    token = str(user_id).strip()
    if not token:
        return None
    for user in _USERS_BY_EMAIL.values():
        if str(user.get("id", "")).strip() == token:
            return user
    return None


def grant_user_role(user_id: str, role: str) -> Dict[str, Any]:
    token = str(user_id).strip()
    role_token = str(role).strip().lower()
    if not token:
        raise ValueError("user_id is required.")
    if not role_token:
        raise ValueError("role is required.")

    with _AUTH_LOCK:
        user = _find_user_by_id(token)
        if user is None:
            raise KeyError(f"Unknown user '{token}'")
        roles = [
            str(item).strip().lower()
            for item in user.get("roles", [])
            if str(item).strip()
        ]
        if "buyer" not in roles:
            roles.append("buyer")
        if role_token not in roles:
            roles.append(role_token)
        user["roles"] = roles
        user["is_admin"] = "admin" in roles
        user["is_seller"] = "seller" in roles
        try:
            _persistence().ensure_account_identity(
                token,
                email=str(user.get("email", "")).strip().lower(),
                display_name=str(user.get("name", "")).strip(),
                roles=roles,
            )
        except Exception:
            pass
        _persist_auth_state()
        return _public_user_payload(user)


def _merged_roles(explicit_roles: list[str], identity_roles: Any) -> list[str]:
    merged = {str(role).strip().lower() for role in explicit_roles if str(role).strip()}
    merged.update(
        {
            str(role).strip().lower()
            for role in (identity_roles if isinstance(identity_roles, list) else [])
            if str(role).strip()
        }
    )
    if "buyer" not in merged:
        merged.add("buyer")
    return sorted(merged)


def _public_user_payload_from_fields(
    *,
    user_id: str,
    email: str,
    name: str,
    roles: list[str] | None = None,
    requested_username: str | None = None,
    auth_provider: str | None = None,
) -> Dict[str, Any]:
    identity: Dict[str, Any] | None = None
    try:
        identity = _persistence().ensure_account_identity(
            user_id,
            email=str(email).strip().lower(),
            display_name=str(name).strip(),
            requested_username=requested_username,
            auth_provider=auth_provider,
            roles=list(roles or []),
        )
    except Exception:
        pass
    if identity is None:
        identity = {}
    merged_roles = _merged_roles(list(roles or []), identity.get("roles"))
    display_name = str(identity.get("display_name", "")).strip() or str(name).strip()
    payload: Dict[str, Any] = {
        "id": str(user_id).strip(),
        "email": str(identity.get("email", email)).strip().lower(),
        "name": display_name,
        "roles": merged_roles,
        "is_admin": "admin" in merged_roles,
        "is_seller": "seller" in merged_roles,
        "username": str(identity.get("username", "")).strip(),
        "forge_name": str(identity.get("forge_name", "")).strip(),
        "needs_forge_setup": bool(identity.get("needs_forge_name", False)),
        "member_number": int(identity.get("member_number", 0) or 0),
        "card_title": str(identity.get("card_title", "")).strip(),
        "auth_provider_hints": list(identity.get("auth_provider_hints", []) or []),
    }
    if auth_provider and auth_provider not in payload["auth_provider_hints"]:
        payload["auth_provider_hints"].append(auth_provider)
    return payload


def _public_user_payload(
    user: Dict[str, Any],
    *,
    requested_username: str | None = None,
) -> Dict[str, Any]:
    roles = [
        str(role).strip().lower() for role in user.get("roles", []) if str(role).strip()
    ]
    return _public_user_payload_from_fields(
        user_id=str(user["id"]),
        email=str(user.get("email", "")),
        name=str(user.get("name", "")),
        roles=roles,
        requested_username=requested_username,
        auth_provider=str(user.get("auth_provider", "")).strip().lower() or None,
    )


def _parse_bearer_token(authorization: str | None) -> str:
    if authorization is None:
        raise PermissionError("Missing Authorization header.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise PermissionError("Authorization header must be 'Bearer <token>'.")
    token = parts[1].strip()
    if not token:
        raise PermissionError("Bearer token is empty.")
    return token


def _lookup_user_from_session_token(
    token: str,
    session_store: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    session = session_store.get(token)
    if not isinstance(session, dict):
        raise PermissionError("Invalid or expired token.")
    expires_at = float(session.get("expires_at", 0.0))
    if expires_at <= time.time():
        session_store.pop(token, None)
        _persist_auth_state()
        raise PermissionError("Invalid or expired token.")
    user_id = str(session.get("user_id", "")).strip()
    if not user_id:
        session_store.pop(token, None)
        _persist_auth_state()
        raise PermissionError("Invalid or expired token.")
    user = _find_user_by_id(user_id)
    if user is None:
        session_store.pop(token, None)
        _persist_auth_state()
        raise PermissionError("Session user no longer exists.")
    session_id = str(session.get("session_id", "")).strip()
    if session_id and session_id in _SECURITY_SESSIONS:
        _SECURITY_SESSIONS[session_id]["last_active_at"] = _utc_now()
    return user


def _lookup_user_from_token(token: str) -> Dict[str, Any]:
    return _lookup_user_from_session_token(token, _SESSIONS)


def _lookup_user_from_refresh_token(token: str) -> Dict[str, Any]:
    return _lookup_user_from_session_token(token, _REFRESH_SESSIONS)


def _auth_response_payload(
    user: Dict[str, Any],
    *,
    provider: str | None = None,
    requested_username: str | None = None,
) -> Dict[str, Any]:
    access_token = _issue_access_token(str(user["id"]))
    refresh_token = _issue_refresh_token(str(user["id"]))
    session_id = _register_security_session(
        str(user["id"]),
        access_token,
        refresh_token,
        provider=provider,
    )
    payload: Dict[str, Any] = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_at": _session_expiry(access_token, _SESSIONS),
        "refresh_expires_at": _session_expiry(refresh_token, _REFRESH_SESSIONS),
        "user": _public_user_payload(user, requested_username=requested_username),
        "session_id": session_id,
    }
    if provider:
        payload["provider"] = provider
    return payload


def _supabase_auth_client() -> Any | None:
    key = _supabase_auth_key()
    if not _looks_like_jwt(key):
        return None
    return get_supabase_client(_supabase_url(), key)


def _supabase_service_auth_client() -> Any | None:
    key = _supabase_service_key()
    if not _looks_like_jwt(key):
        return None
    return get_supabase_client(_supabase_url(), key)


def _supabase_rest_headers(*, use_service_key: bool = False) -> Dict[str, str]:
    key = _supabase_service_key() if use_service_key else _supabase_auth_key()
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def _supabase_rest_request(
    method: str,
    path: str,
    *,
    payload: Dict[str, Any] | None = None,
    headers: Dict[str, str] | None = None,
) -> Dict[str, Any]:
    request = urllib.request.Request(
        f"{_supabase_url().rstrip('/')}{path}",
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers=dict(headers or {}),
        method=method.upper(),
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8") if response is not None else ""
            if not raw:
                return {}
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8") if exc.fp is not None else ""
        detail = raw
        if raw:
            try:
                parsed = json.loads(raw)
                detail = str(
                    parsed.get("msg")
                    or parsed.get("message")
                    or parsed.get("error_description")
                    or parsed.get("error")
                    or raw
                )
            except Exception:
                detail = raw
        raise ValueError(detail or str(exc)) from exc
    except (urllib.error.URLError, socket.gaierror) as exc:
        raise RuntimeError(str(exc)) from exc


class _DictLikeUser:
    def __init__(self, payload: Dict[str, Any]):
        self.id = payload.get("id")
        self.email = payload.get("email")
        self.user_metadata = payload.get("user_metadata") or payload.get("data") or {}
        self.app_metadata = payload.get("app_metadata") or {}


def _dict_like_user(payload: Dict[str, Any]) -> Any:
    return _DictLikeUser(payload)


def _supabase_rest_sign_up(email: str, password: str, name: str) -> Dict[str, Any]:
    payload = _supabase_rest_request(
        "POST",
        "/auth/v1/signup",
        payload={
            "email": email,
            "password": password,
            "data": {"name": name},
        },
        headers=_supabase_rest_headers(),
    )
    user_payload = payload.get("user") if isinstance(payload, dict) else None
    session_payload = payload.get("session") if isinstance(payload, dict) else None
    if not isinstance(user_payload, dict) or not isinstance(session_payload, dict):
        raise ValueError("Supabase signup did not return a complete session.")
    access_token = str(session_payload.get("access_token", "")).strip()
    refresh_token = str(session_payload.get("refresh_token", "")).strip()
    result = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": str(session_payload.get("token_type", "bearer")).strip()
        or "bearer",
        "user": _supabase_user_payload(
            _dict_like_user(user_payload), fallback_provider="password"
        ),
    }
    expires_at = _decode_jwt_expiry(access_token)
    if expires_at is not None:
        result["expires_at"] = expires_at
    return result


def _supabase_rest_sign_in(email: str, password: str) -> Dict[str, Any]:
    payload = _supabase_rest_request(
        "POST",
        "/auth/v1/token?grant_type=password",
        payload={
            "email": email,
            "password": password,
        },
        headers=_supabase_rest_headers(),
    )
    user_payload = payload.get("user") if isinstance(payload, dict) else None
    if not isinstance(user_payload, dict):
        raise ValueError("Supabase login did not return a user payload.")
    access_token = str(payload.get("access_token", "")).strip()
    refresh_token = str(payload.get("refresh_token", "")).strip()
    result = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": str(payload.get("token_type", "bearer")).strip() or "bearer",
        "user": _supabase_user_payload(
            _dict_like_user(user_payload), fallback_provider="password"
        ),
    }
    expires_at = _decode_jwt_expiry(access_token)
    if expires_at is not None:
        result["expires_at"] = expires_at
    return result


def _supabase_rest_reset_password_email(email: str, redirect_to: str) -> None:
    payload: Dict[str, Any] = {"email": email}
    if redirect_to:
        payload["redirect_to"] = redirect_to
    _supabase_rest_request(
        "POST",
        "/auth/v1/recover",
        payload=payload,
        headers=_supabase_rest_headers(),
    )


def _supabase_admin_create_user(email: str, password: str, name: str) -> Dict[str, Any]:
    client = _supabase_service_auth_client()
    if client is not None:
        try:
            response = client.auth.admin.create_user(
                {
                    "email": email,
                    "password": password,
                    "email_confirm": True,
                    "user_metadata": {"name": name},
                }
            )
            user = getattr(response, "user", None)
            if user is not None:
                return {
                    "id": str(getattr(user, "id", "")).strip(),
                    "email": str(getattr(user, "email", "")).strip().lower(),
                    "user_metadata": getattr(user, "user_metadata", {}) or {},
                    "app_metadata": getattr(user, "app_metadata", {}) or {},
                }
        except Exception as exc:
            message = str(exc)
            if "Temporary failure in name resolution" not in message:
                raise ValueError(message) from exc
    payload = _supabase_rest_request(
        "POST",
        "/auth/v1/admin/users",
        payload={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"name": name},
        },
        headers=_supabase_rest_headers(use_service_key=True),
    )
    if not isinstance(payload, dict):
        raise ValueError("Supabase admin create user did not return a user.")
    user_payload = (
        payload.get("user") if isinstance(payload.get("user"), dict) else payload
    )
    if not isinstance(user_payload, dict):
        raise ValueError("Supabase admin create user did not return a user.")
    return user_payload


def _lookup_supabase_user(token: str) -> Dict[str, Any] | None:
    client = _supabase_auth_client()
    if client is None:
        return None

    try:
        try:
            response = client.auth.get_user(token)
        except TypeError:
            response = client.auth.get_user(jwt=token)
    except Exception as exc:
        raise PermissionError("Invalid or expired token.") from exc

    user = getattr(response, "user", None)
    if user is None:
        raise PermissionError("Invalid or expired token.")

    user_id = str(getattr(user, "id", "")).strip()
    if not user_id:
        raise PermissionError("Invalid or expired token.")

    metadata = getattr(user, "user_metadata", {})
    display_name = ""
    if isinstance(metadata, dict):
        display_name = str(metadata.get("name", "")).strip()

    return {
        "id": user_id,
        "email": str(getattr(user, "email", "")).strip().lower(),
        "name": display_name,
    }


def _supabase_auth_key() -> str:
    return _supabase_public_key() or _supabase_service_key()


def _supabase_user_payload(
    user: Any,
    *,
    fallback_provider: str | None = None,
    requested_username: str | None = None,
) -> Dict[str, Any]:
    user_id = str(getattr(user, "id", "")).strip()
    if not user_id:
        raise PermissionError("Supabase user id is missing.")
    email = str(getattr(user, "email", "")).strip().lower()
    user_metadata = getattr(user, "user_metadata", {}) or {}
    app_metadata = getattr(user, "app_metadata", {}) or {}
    display_name = ""
    if isinstance(user_metadata, dict):
        display_name = str(
            user_metadata.get("name")
            or user_metadata.get("full_name")
            or user_metadata.get("display_name")
            or ""
        ).strip()
    provider = str(fallback_provider or "").strip().lower()
    providers: list[str] = []
    if isinstance(app_metadata, dict):
        raw_providers = app_metadata.get("providers")
        if isinstance(raw_providers, list):
            providers.extend(
                [
                    str(item).strip().lower()
                    for item in raw_providers
                    if str(item).strip()
                ]
            )
        provider = provider or str(app_metadata.get("provider", "")).strip().lower()
    if provider:
        providers.append(provider)
    if not providers:
        providers.append("password")
    return _public_user_payload_from_fields(
        user_id=user_id,
        email=email,
        name=display_name,
        roles=["admin"] if email == FORGE_ADMIN_EMAIL else ["buyer"],
        requested_username=requested_username,
        auth_provider=providers[0],
    )


def _supabase_auth_response_payload(
    response: Any,
    *,
    provider: str | None = None,
    requested_username: str | None = None,
    register_session: bool = True,
) -> Dict[str, Any]:
    user = getattr(response, "user", None)
    if user is None:
        raise PermissionError("Supabase did not return a user.")
    session = getattr(response, "session", None)
    user_payload = _supabase_user_payload(
        user,
        fallback_provider=provider,
        requested_username=requested_username,
    )
    payload: Dict[str, Any] = {
        "token_type": "bearer",
        "user": user_payload,
    }
    if provider:
        payload["provider"] = provider
    if session is None:
        payload["access_token"] = ""
        payload["refresh_token"] = ""
        payload["pending_email_verification"] = True
        return payload

    access_token = str(getattr(session, "access_token", "")).strip()
    refresh_token = str(getattr(session, "refresh_token", "")).strip()
    if access_token:
        payload["access_token"] = access_token
    if refresh_token:
        payload["refresh_token"] = refresh_token
    payload["expires_at"] = getattr(session, "expires_at", None)
    if access_token and refresh_token and register_session:
        payload["session_id"] = _register_security_session(
            user_payload["id"],
            access_token,
            refresh_token,
            provider=provider
            or (
                user_payload.get("auth_provider_hints", [None])[0]
                if isinstance(user_payload.get("auth_provider_hints"), list)
                else None
            ),
        )
        _persist_auth_state()
    return payload


def _finalize_supabase_auth_payload(
    payload: Dict[str, Any],
    *,
    provider: str | None = None,
) -> Dict[str, Any]:
    result = dict(payload)
    access_token = str(result.get("access_token", "")).strip()
    refresh_token = str(result.get("refresh_token", "")).strip()
    user_payload = result.get("user")
    provider_token = str(provider or result.get("provider", "")).strip().lower() or None
    if (
        access_token
        and refresh_token
        and isinstance(user_payload, dict)
        and not str(result.get("session_id", "")).strip()
    ):
        result["session_id"] = _register_security_session(
            str(user_payload.get("id", "")).strip(),
            access_token,
            refresh_token,
            provider=provider_token
            or (
                user_payload.get("auth_provider_hints", [None])[0]
                if isinstance(user_payload.get("auth_provider_hints"), list)
                else None
            ),
        )
        _persist_auth_state()
    if provider_token:
        result["provider"] = provider_token
    return result


def _decode_jwt_expiry(token: str | None) -> int | None:
    value = str(token or "").strip()
    if not value:
        return None
    parts = value.split(".")
    if len(parts) < 2:
        return None
    payload_token = parts[1]
    padding = "=" * (-len(payload_token) % 4)
    try:
        payload_bytes = base64.urlsafe_b64decode(
            f"{payload_token}{padding}".encode("utf-8")
        )
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        return None
    expires_at = payload.get("exp")
    try:
        expiry = int(expires_at)
    except (TypeError, ValueError):
        return None
    return expiry if expiry > 0 else None


_load_auth_state()


def list_security_sessions(user_id: str) -> list[Dict[str, Any]]:
    token = str(user_id).strip()
    if not token:
        raise ValueError("user_id is required.")
    sessions = [
        {
            key: value
            for key, value in payload.items()
            if key not in {"access_token", "refresh_token"}
        }
        for payload in _SECURITY_SESSIONS.values()
        if str(payload.get("user_id", "")).strip() == token
        and not bool(payload.get("revoked"))
    ]
    sessions.sort(key=lambda row: str(row.get("last_active_at", "")), reverse=True)
    return sessions


def revoke_security_session(user_id: str, session_id: str) -> bool:
    token = str(user_id).strip()
    session_token = str(session_id).strip()
    if not token or not session_token:
        return False
    session = _SECURITY_SESSIONS.get(session_token)
    if not isinstance(session, dict):
        return False
    if str(session.get("user_id", "")).strip() != token:
        return False
    revoked = _clear_security_session(session_token)
    if revoked:
        _persist_auth_state()
    return revoked


class AuthService:
    def signup(
        self,
        email: str,
        password: str,
        name: str = "",
        username: str = "",
    ) -> Dict[str, Any]:
        normalized_email = _normalize_email(email)
        display_name = str(name).strip()
        requested_username = str(username).strip()
        if requested_username:
            _persistence().assert_signup_username_available(
                requested_username,
                email=normalized_email,
            )

        if _signup_email_otp_required():
            if _auth_mode() == "mock":
                with _AUTH_LOCK:
                    if normalized_email in _USERS_BY_EMAIL:
                        raise ValueError("An account with this email already exists.")
            return _start_email_otp_challenge(
                mode="signup",
                email=normalized_email,
                user=_challenge_user_payload(
                    challenge_id="pending-signup",
                    email=normalized_email,
                    name=display_name,
                    username=requested_username,
                ),
                display_name=display_name,
                requested_username=requested_username,
                pending_signup={
                    "email": normalized_email,
                    "name": display_name,
                    "username": requested_username,
                },
            )

        if _auth_mode() != "mock":
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            try:
                response = client.auth.sign_up(
                    {
                        "email": normalized_email,
                        "password": _validate_password(password),
                        "options": {"data": {"name": display_name}},
                    }
                )
            except Exception as exc:
                message = str(exc)
                if "Temporary failure in name resolution" not in message:
                    raise ValueError(message) from exc
                try:
                    payload = _supabase_rest_sign_up(
                        normalized_email,
                        _validate_password(password),
                        display_name,
                    )
                except Exception as rest_exc:
                    raise ValueError(str(rest_exc)) from rest_exc
                payload["user"] = _public_user_payload_from_fields(
                    user_id=str(payload["user"]["id"]),
                    email=normalized_email,
                    name=display_name,
                    roles=payload["user"].get("roles", ["buyer"]),
                    requested_username=requested_username or None,
                    auth_provider="password",
                )
                return payload
            payload = _supabase_auth_response_payload(
                response,
                provider="password",
                requested_username=requested_username or None,
            )
            payload["user"] = _public_user_payload_from_fields(
                user_id=str(payload["user"]["id"]),
                email=normalized_email,
                name=display_name,
                roles=payload["user"].get("roles", ["buyer"]),
                requested_username=requested_username or None,
                auth_provider="password",
            )
            return payload

        password_hash = _hash_password(password)

        with _AUTH_LOCK:
            if normalized_email in _USERS_BY_EMAIL:
                raise ValueError("An account with this email already exists.")

            user = {
                "id": str(uuid.uuid4()),
                "email": normalized_email,
                "name": display_name,
                "password_hash": password_hash,
                "hash_version": _HASH_VERSION_BCRYPT,
                "roles": ["admin", "buyer"]
                if normalized_email == FORGE_ADMIN_EMAIL
                else ["buyer"],
                "auth_provider": "password",
            }
            _USERS_BY_EMAIL[normalized_email] = user
            payload = _auth_response_payload(
                user,
                requested_username=requested_username or None,
            )
            payload["user"] = _public_user_payload_from_fields(
                user_id=str(user["id"]),
                email=normalized_email,
                name=display_name,
                roles=user.get("roles", ["buyer"]),
                requested_username=requested_username or None,
                auth_provider="password",
            )
            _persist_auth_state()
            return payload

    def verify_signup_email_code(
        self,
        challenge_id: str,
        code: str,
        email: str,
        password: str,
        name: str = "",
        username: str = "",
    ) -> Dict[str, Any]:
        challenge = _verify_email_otp_challenge(challenge_id, code, mode="signup")
        normalized_email = _normalize_email(email)
        display_name = str(name).strip()
        requested_username = str(username).strip()
        pending_signup = (
            dict(challenge.get("pending_signup"))
            if isinstance(challenge.get("pending_signup"), dict)
            else {}
        )
        challenge_email = (
            str(pending_signup.get("email") or challenge.get("email") or "")
            .strip()
            .lower()
        )
        challenge_username = str(
            pending_signup.get("username") or challenge.get("requested_username") or ""
        ).strip()
        if challenge_email and normalized_email != challenge_email:
            raise PermissionError("Verification code is invalid or expired.")
        if challenge_username and requested_username != challenge_username:
            raise PermissionError("Verification code is invalid or expired.")
        if requested_username:
            _persistence().assert_signup_username_available(
                requested_username,
                email=normalized_email,
            )
        resolved_name = display_name or str(pending_signup.get("name", "")).strip()
        raw_password = _validate_password(password)

        if _auth_mode() != "mock":
            try:
                _supabase_admin_create_user(
                    normalized_email,
                    raw_password,
                    resolved_name,
                )
            except Exception as exc:
                raise ValueError(str(exc)) from exc

            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            try:
                response = client.auth.sign_in_with_password(
                    {
                        "email": normalized_email,
                        "password": raw_password,
                    }
                )
                payload = _supabase_auth_response_payload(
                    response,
                    provider="password",
                    requested_username=requested_username or None,
                )
            except Exception as exc:
                message = str(exc)
                if "Temporary failure in name resolution" not in message:
                    raise PermissionError(message) from exc
                try:
                    payload = _supabase_rest_sign_in(normalized_email, raw_password)
                except Exception as rest_exc:
                    raise PermissionError(str(rest_exc)) from rest_exc
            payload["user"] = _public_user_payload_from_fields(
                user_id=str(payload["user"]["id"]),
                email=normalized_email,
                name=resolved_name,
                roles=payload["user"].get("roles", ["buyer"]),
                requested_username=requested_username or None,
                auth_provider="password",
            )
            return _finalize_supabase_auth_payload(payload, provider="password")

        password_hash = _hash_password(raw_password)
        with _AUTH_LOCK:
            if normalized_email in _USERS_BY_EMAIL:
                raise ValueError("An account with this email already exists.")
            user = {
                "id": str(uuid.uuid4()),
                "email": normalized_email,
                "name": resolved_name,
                "password_hash": password_hash,
                "hash_version": _HASH_VERSION_BCRYPT,
                "roles": ["admin", "buyer"]
                if normalized_email == FORGE_ADMIN_EMAIL
                else ["buyer"],
                "auth_provider": "password",
            }
            _USERS_BY_EMAIL[normalized_email] = user
            payload = _auth_response_payload(
                user,
                requested_username=requested_username or None,
            )
            payload["user"] = _public_user_payload_from_fields(
                user_id=str(user["id"]),
                email=normalized_email,
                name=resolved_name,
                roles=user.get("roles", ["buyer"]),
                requested_username=requested_username or None,
                auth_provider="password",
            )
            _persist_auth_state()
            return payload

    def verify_login_email_code(
        self,
        challenge_id: str,
        code: str,
    ) -> Dict[str, Any]:
        challenge = _verify_email_otp_challenge(challenge_id, code, mode="login")
        pending_auth_result = (
            dict(challenge.get("pending_auth_result"))
            if isinstance(challenge.get("pending_auth_result"), dict)
            else {}
        )
        if pending_auth_result:
            return _finalize_supabase_auth_payload(
                pending_auth_result,
                provider=str(pending_auth_result.get("provider", "")).strip().lower()
                or None,
            )

        user_id = str(challenge.get("user_id", "")).strip()
        with _AUTH_LOCK:
            user = _find_user_by_id(user_id)
            if user is None:
                raise PermissionError("Verification code is invalid or expired.")
            payload = _auth_response_payload(user)
            _persist_auth_state()
            return payload

    def resend_email_code(
        self,
        challenge_id: str,
    ) -> Dict[str, Any]:
        token = str(challenge_id).strip()
        if not token:
            raise ValueError("challenge_id is required.")

        with _AUTH_LOCK:
            _cleanup_email_otp_challenges()
            challenge = _EMAIL_OTP_CHALLENGES.get(token)
            if not isinstance(challenge, dict):
                raise PermissionError("Verification code is invalid or expired.")
            last_sent_at = float(challenge.get("last_sent_at", 0.0) or 0.0)
            now = time.time()
            remaining = _email_otp_resend_cooldown_seconds() - int(now - last_sent_at)
            if remaining > 0:
                raise PermissionError(
                    f"Please wait {remaining} seconds before requesting a new code."
                )
            code = f"{secrets.randbelow(1_000_000):06d}"
            challenge["code_hash"] = _hash_email_otp(code)
            challenge["last_sent_at"] = now
            challenge["expires_at"] = now + _email_otp_ttl_seconds()
            _EMAIL_OTP_CHALLENGES[token] = challenge
            _persist_auth_state()

        _deliver_email_otp(
            str(challenge.get("email", "")).strip().lower(),
            code,
            mode=str(challenge.get("mode", "")).strip().lower(),
        )
        return _email_otp_challenge_response(challenge, code=code)

    def login(self, email: str, password: str) -> Dict[str, Any]:
        normalized_email = _normalize_email(email)

        if _auth_mode() != "mock":
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            try:
                response = client.auth.sign_in_with_password(
                    {
                        "email": normalized_email,
                        "password": _validate_password(password),
                    }
                )
                sessionless_payload = _supabase_auth_response_payload(
                    response,
                    provider="password",
                    register_session=False,
                )
            except Exception as exc:
                message = str(exc)
                if "Temporary failure in name resolution" not in message:
                    raise PermissionError(message) from exc
                try:
                    sessionless_payload = _supabase_rest_sign_in(
                        normalized_email,
                        _validate_password(password),
                    )
                except Exception as rest_exc:
                    raise PermissionError(str(rest_exc)) from rest_exc
            if _email_otp_required_on_login(
                str(sessionless_payload["user"]["id"]).strip()
            ):
                return _start_email_otp_challenge(
                    mode="login",
                    email=normalized_email,
                    user=dict(sessionless_payload.get("user") or {}),
                    user_id=str(sessionless_payload["user"]["id"]).strip(),
                    pending_auth_result=sessionless_payload,
                )
            return _finalize_supabase_auth_payload(
                sessionless_payload,
                provider="password",
            )

        raw_password = _validate_password(password)

        with _AUTH_LOCK:
            user = _USERS_BY_EMAIL.get(normalized_email)
            if user is None or not _verify_password_and_migrate(user, raw_password):
                raise PermissionError("Invalid email or password.")
            if _email_otp_required_on_login(str(user.get("id", "")).strip()):
                return _start_email_otp_challenge(
                    mode="login",
                    email=normalized_email,
                    user=_public_user_payload(user),
                    user_id=str(user.get("id", "")).strip(),
                )
            payload = _auth_response_payload(user)
            _persist_auth_state()
            return payload

    def oauth(self, provider: str) -> Dict[str, Any]:
        token = str(provider).strip().lower()
        if token not in {"google", "github"}:
            raise ValueError("provider must be one of: google, github")

        if _auth_mode() != "mock":
            if token != "google":
                raise PermissionError("Only Google OAuth is supported in beta 0.1.")
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            redirect_to = str(
                os.getenv("JULIA_AUTH_OAUTH_REDIRECT_URL")
                or os.getenv("NEXT_PUBLIC_APP_URL")
                or os.getenv("WEB_BASE_URL")
                or ""
            ).strip()
            options: Dict[str, Any] = {}
            if redirect_to:
                options["redirect_to"] = redirect_to
            try:
                response = client.auth.sign_in_with_oauth(
                    {"provider": token, "options": options}
                )
            except Exception as exc:
                raise PermissionError(str(exc)) from exc
            return {
                "provider": token,
                "url": str(getattr(response, "url", "")).strip(),
                "token_type": "bearer",
                "access_token": "",
            }

        synthetic_email = f"{token}.user@julia.local"
        with _AUTH_LOCK:
            user = _USERS_BY_EMAIL.get(synthetic_email)
            if user is None:
                user = {
                    "id": str(uuid.uuid4()),
                    "email": synthetic_email,
                    "name": f"{token.title()} User",
                    "password_hash": _hash_password(secrets.token_urlsafe(24)),
                    "hash_version": _HASH_VERSION_BCRYPT,
                    "roles": ["buyer"],
                    "auth_provider": token,
                }
                _USERS_BY_EMAIL[synthetic_email] = user

            payload = _auth_response_payload(user, provider=token)
            _persist_auth_state()
            return payload

    def exchange_oauth_session(
        self,
        access_token: str,
        refresh_token: str,
    ) -> Dict[str, Any]:
        if _auth_mode() == "mock":
            raise PermissionError("OAuth session exchange is unavailable in mock mode.")
        client = _supabase_auth_client()
        if client is None:
            raise RuntimeError("Supabase authentication is not configured.")
        access_token_value = str(access_token or "").strip()
        refresh_token_value = str(refresh_token or "").strip()
        if not access_token_value or not refresh_token_value:
            raise ValueError("Both access_token and refresh_token are required.")
        try:
            client.auth.set_session(access_token_value, refresh_token_value)
            try:
                response = client.auth.get_user(access_token_value)
            except TypeError:
                response = client.auth.get_user(jwt=access_token_value)
        except Exception as exc:
            raise PermissionError(str(exc)) from exc
        user = getattr(response, "user", None)
        if user is None:
            raise PermissionError("Supabase did not return a user.")
        user_payload = _supabase_user_payload(user, fallback_provider="google")
        payload: Dict[str, Any] = {
            "token_type": "bearer",
            "provider": "google",
            "access_token": access_token_value,
            "refresh_token": refresh_token_value,
            "user": user_payload,
        }
        expires_at = _decode_jwt_expiry(access_token_value)
        if expires_at is not None:
            payload["expires_at"] = expires_at
        if _email_otp_required_on_login(str(user_payload.get("id", "")).strip()):
            return _start_email_otp_challenge(
                mode="login",
                email=str(user_payload.get("email", "")).strip().lower(),
                user=user_payload,
                user_id=str(user_payload.get("id", "")).strip(),
                pending_auth_result=payload,
            )
        payload["session_id"] = _register_security_session(
            user_payload["id"],
            access_token_value,
            refresh_token_value,
            provider="google",
        )
        _persist_auth_state()
        return payload

    def me(self, authorization: str | None) -> Dict[str, Any]:
        with _AUTH_LOCK:
            payload: Dict[str, Any] = {"user": self.current_user(authorization)}
            if authorization and authorization.strip():
                try:
                    token = _parse_bearer_token(authorization)
                except PermissionError:
                    token = ""
                if token:
                    expires_at = _session_expiry(token, _SESSIONS)
                    if expires_at is not None:
                        payload["expires_at"] = expires_at
            return payload

    def current_user(self, authorization: str | None) -> Dict[str, Any]:
        mode = _auth_mode()
        if mode == "supabase":
            token = _parse_bearer_token(authorization)
            client = _supabase_auth_client()
            if client is None:
                raise PermissionError("Supabase authentication is not configured.")
            try:
                try:
                    response = client.auth.get_user(token)
                except TypeError:
                    response = client.auth.get_user(jwt=token)
            except Exception as exc:
                raise PermissionError("Invalid or expired token.") from exc
            user = getattr(response, "user", None)
            if user is not None:
                return _supabase_user_payload(user)
            raise PermissionError("Invalid or expired token.")

        token = _parse_bearer_token(authorization)
        with _AUTH_LOCK:
            try:
                user = _lookup_user_from_token(token)
                return _public_user_payload(user)
            except PermissionError:
                pass

        supabase_user = _lookup_supabase_user(token)
        if supabase_user is not None:
            return _public_user_payload_from_fields(
                user_id=str(supabase_user.get("id", "")),
                email=str(supabase_user.get("email", "")),
                name=str(supabase_user.get("name", "")),
                roles=["admin"]
                if str(supabase_user.get("email", "")).strip().lower()
                == FORGE_ADMIN_EMAIL
                else ["buyer"],
                auth_provider="password",
            )
        raise PermissionError("Invalid or expired token.")

    def refresh(
        self,
        refresh_token: str | None,
        authorization: str | None = None,
    ) -> Dict[str, Any]:
        refresh_token_value = str(refresh_token or "").strip()

        if _auth_mode() != "mock":
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            if not refresh_token_value:
                raise PermissionError("Missing refresh token.")
            try:
                response = client.auth.refresh_session(refresh_token_value)
            except Exception as exc:
                raise PermissionError(str(exc)) from exc
            for session_id, payload in list(_SECURITY_SESSIONS.items()):
                if str(payload.get("refresh_token", "")).strip() == refresh_token_value:
                    _clear_security_session(session_id)
            result = _supabase_auth_response_payload(response, provider="password")
            _persist_auth_state()
            return result

        with _AUTH_LOCK:
            if refresh_token_value:
                user = _lookup_user_from_refresh_token(refresh_token_value)
                session_id = str(
                    _REFRESH_SESSIONS.get(refresh_token_value, {}).get("session_id", "")
                ).strip()
                if session_id:
                    _clear_security_session(session_id)
                _REFRESH_SESSIONS.pop(refresh_token_value, None)
                payload = _auth_response_payload(user)
                _persist_auth_state()
                return payload
            raise PermissionError("Missing refresh token.")

    def logout(
        self,
        authorization: str | None,
        refresh_token: str | None = None,
    ) -> Dict[str, bool]:
        if _auth_mode() != "mock":
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            access_token = None
            if authorization and authorization.strip():
                access_token = _parse_bearer_token(authorization)
                self.current_user(authorization)
            refresh_token_value = str(refresh_token or "").strip()
            if access_token and refresh_token_value:
                try:
                    client.auth.set_session(access_token, refresh_token_value)
                    client.auth.sign_out()
                except Exception:
                    pass
            for session_id, payload in list(_SECURITY_SESSIONS.items()):
                access_matches = (
                    access_token
                    and str(payload.get("access_token", "")).strip() == access_token
                )
                refresh_matches = (
                    refresh_token_value
                    and str(payload.get("refresh_token", "")).strip()
                    == refresh_token_value
                )
                if access_matches or refresh_matches:
                    _clear_security_session(session_id)
            _persist_auth_state()
            return {"logged_out": True}

        with _AUTH_LOCK:
            cleared = False
            cleared_refresh_token = ""
            if authorization and authorization.strip():
                token = _parse_bearer_token(authorization)
                if token in _SESSIONS:
                    session_id = str(
                        _SESSIONS.get(token, {}).get("session_id", "")
                    ).strip()
                    if session_id:
                        cleared_refresh_token = str(
                            _SECURITY_SESSIONS.get(session_id, {}).get(
                                "refresh_token", ""
                            )
                        ).strip()
                        _clear_security_session(session_id)
                    _SESSIONS.pop(token, None)
                    cleared = True
                else:
                    self.current_user(authorization)

            refresh_token_value = str(refresh_token or "").strip()
            if refresh_token_value:
                if (
                    cleared_refresh_token
                    and refresh_token_value == cleared_refresh_token
                ):
                    refresh_token_value = ""
                if refresh_token_value:
                    if refresh_token_value not in _REFRESH_SESSIONS:
                        raise PermissionError("Invalid or expired refresh token.")
                    session_id = str(
                        _REFRESH_SESSIONS.get(refresh_token_value, {}).get(
                            "session_id", ""
                        )
                    ).strip()
                    if session_id:
                        _clear_security_session(session_id)
                    _REFRESH_SESSIONS.pop(refresh_token_value, None)
                    cleared = True

            if not cleared and not (authorization and authorization.strip()):
                raise PermissionError("Missing Authorization header.")
            if cleared:
                _persist_auth_state()
            return {"logged_out": True}

    def request_password_reset(self, email: str) -> Dict[str, Any]:
        normalized_email = _normalize_email(email)
        ttl_seconds = _reset_token_ttl_seconds()

        if _auth_mode() != "mock":
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            redirect_to = str(
                os.getenv("JULIA_AUTH_RESET_PASSWORD_REDIRECT_URL")
                or os.getenv("NEXT_PUBLIC_APP_URL")
                or os.getenv("WEB_BASE_URL")
                or ""
            ).strip()
            options: Dict[str, Any] = {}
            if redirect_to:
                options["redirect_to"] = redirect_to
            try:
                client.auth.reset_password_email(normalized_email, options)
            except Exception as exc:
                message = str(exc)
                if "Temporary failure in name resolution" not in message:
                    raise ValueError(message) from exc
                try:
                    _supabase_rest_reset_password_email(normalized_email, redirect_to)
                except Exception as rest_exc:
                    raise ValueError(str(rest_exc)) from rest_exc
            return {"sent": True, "expires_in_seconds": ttl_seconds}

        with _AUTH_LOCK:
            user = _USERS_BY_EMAIL.get(normalized_email)
            if user is None:
                return {"sent": True, "expires_in_seconds": ttl_seconds}
            token = secrets.token_urlsafe(36)
            _PASSWORD_RESET_TOKENS[token] = {
                "user_id": str(user["id"]),
                "email": normalized_email,
                "expires_at": time.time() + ttl_seconds,
            }
            _persist_auth_state()
            return {
                "sent": True,
                "expires_in_seconds": ttl_seconds,
            }

    def reset_password(self, token: str, password: str) -> Dict[str, Any]:
        reset_token = str(token).strip()
        if not reset_token:
            raise ValueError("Reset token is required.")

        if _auth_mode() != "mock":
            client = _supabase_auth_client()
            if client is None:
                raise RuntimeError("Supabase authentication is not configured.")
            access_token = reset_token
            refresh_token = reset_token
            if ":" in reset_token:
                access_token, _, refresh_token = reset_token.partition(":")
            try:
                client.auth.set_session(access_token, refresh_token)
                client.auth.update_user({"password": _validate_password(password)})
            except Exception as exc:
                raise PermissionError(str(exc)) from exc
            return {"updated": True}

        hashed_password = _hash_password(password)
        now = time.time()
        with _AUTH_LOCK:
            reset_state = _PASSWORD_RESET_TOKENS.get(reset_token)
            if not isinstance(reset_state, dict):
                raise PermissionError("Reset token is invalid or expired.")
            expires_at = float(reset_state.get("expires_at", 0.0))
            if expires_at <= now:
                _PASSWORD_RESET_TOKENS.pop(reset_token, None)
                raise PermissionError("Reset token is invalid or expired.")
            user = _find_user_by_id(str(reset_state.get("user_id", "")))
            if user is None:
                _PASSWORD_RESET_TOKENS.pop(reset_token, None)
                raise PermissionError("Reset token is invalid or expired.")
            user["password_hash"] = hashed_password
            user["hash_version"] = _HASH_VERSION_BCRYPT
            _PASSWORD_RESET_TOKENS.pop(reset_token, None)
            stale_tokens = [
                key
                for key, payload in _PASSWORD_RESET_TOKENS.items()
                if str(payload.get("user_id", "")) == str(user["id"])
            ]
            for stale in stale_tokens:
                _PASSWORD_RESET_TOKENS.pop(stale, None)
            _revoke_user_sessions(str(user["id"]))
            _persist_auth_state()
            return {"updated": True}
