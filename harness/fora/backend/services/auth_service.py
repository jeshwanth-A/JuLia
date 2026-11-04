"""Lightweight auth bridge for API scaffolding."""

from __future__ import annotations

import bcrypt
import base64
from datetime import datetime, timezone
import hashlib
import httpx
import hmac
import ipaddress
import json
import os
import smtplib
import socket
import secrets
import ssl
import time
import uuid
from email.message import EmailMessage
from threading import RLock
from typing import Any, Dict

from harness.fora.backend.adapters.supabase_adapter import get_supabase_client
from harness.fora.backend.forge_config import FORGE_ADMIN_EMAIL
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.persistence_service import PersistenceService


_USERS_BY_EMAIL: Dict[str, Dict[str, Any]] = {}
_SESSIONS: Dict[str, Dict[str, Any]] = {}
_REFRESH_SESSIONS: Dict[str, Dict[str, Any]] = {}
_PASSWORD_RESET_TOKENS: Dict[str, Dict[str, Any]] = {}
_SECURITY_SESSIONS: Dict[str, Dict[str, Any]] = {}
_EMAIL_OTP_CHALLENGES: Dict[str, Dict[str, Any]] = {}
_AUTH_RATE_BUCKETS: Dict[str, list[float]] = {}
_AUTH_LOCK = RLock()

_DEV_USERS: Dict[str, Dict[str, Any]] = {
    "developer": {
        # One dev identity. Dev builder history (forge-dev.db) is owned by
        # local-owner; the persona must resolve to the same id.
        "id": "local-owner",
        "email": "owner@forge.local",
        "name": "Forge User",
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

_AUTH_SECURITY_SESSION_TABLE = "auth_security_session"
_AUTH_SESSION_TOKEN_TABLE = "auth_session_token"
_AUTH_PASSWORD_RESET_TOKEN_TABLE = "auth_password_reset_token"
_AUTH_EMAIL_OTP_CHALLENGE_TABLE = "auth_email_otp_challenge"
_AUTH_RATE_LIMIT_EVENT_TABLE = "auth_rate_limit_event"
_AUTH_RATE_LIMIT_RPC = "consume_auth_rate_limit"
_ACCESS_TOKEN_KIND = "access"
_REFRESH_TOKEN_KIND = "refresh"
DEV_BYPASS_HEADER_NAME = "X-Julia-Dev-Bypass"
DEV_BYPASS_COOKIE_NAME = "julia_dev_bypass"
DEV_BYPASS_QUERY_PARAM = "dev_bypass"

LOCAL_OWNER_USER = {
    "id": "local-owner",
    "email": "owner@forge.local",
    "name": "Forge User",
    "roles": ["admin", "buyer"],
    "is_admin": True,
    "is_seller": False,
    "is_local_owner": True,
    "auth_mode": "none",
}


def _load_auth_state() -> None:
    # Auth state no longer persists to local JSON files.
    return None


def _persist_auth_state() -> None:
    # Auth state no longer persists to local JSON files.
    return None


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
    if token == "desktop":
        return False
    return token in {"prod", "production"}


def is_production_mode() -> bool:
    return _is_production_mode()


def is_desktop_mode() -> bool:
    return os.getenv("JULIA_ENV", "").strip().lower() == "desktop"


def is_auth_mode_none() -> bool:
    return str(os.getenv("JULIA_AUTH_MODE", "")).strip().lower() == "none"


def is_dev_bypass_enabled() -> bool:
    if _is_production_mode():
        return False
    if is_desktop_mode():
        return False
    return is_dev_mode_enabled() or _auth_mode() == "mock"


def is_loopback_client(host: str | None) -> bool:
    """True for a client that connected from this machine.

    ``testclient`` is Starlette's synthetic peer name; a real socket always
    reports an IP address, so it cannot be spoofed over the network.
    """
    token = str(host or "").strip().lower()
    if not token:
        return False
    if token in {"localhost", "testclient"}:
        return True
    try:
        return ipaddress.ip_address(token.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _dev_bypass_remote_allowed() -> bool:
    # Explicit opt-in for LAN use of a dev stack (e.g. docker compose dev).
    return _is_truthy_flag(os.getenv("JULIA_DEV_BYPASS_ALLOW_REMOTE"))


def dev_bypass_client_allowed(client_host: str | None) -> bool:
    """The bypass needs no secret, so only this machine may use it."""
    return is_loopback_client(client_host) or _dev_bypass_remote_allowed()


def resolve_dev_bypass_user(
    flag: str | None, *, client_host: str | None = None, check_client: bool = False
) -> Dict[str, Any] | None:
    if not is_dev_bypass_enabled():
        return None
    if check_client and not dev_bypass_client_allowed(client_host):
        return None
    persona = _normalize_dev_bypass_persona(flag)
    if persona is None:
        return None
    return dict(_DEV_USERS[persona])


def _assert_dev_bypass_disabled_in_production() -> None:
    if not _is_production_mode():
        return
    if (
        resolve_dev_bypass_user("developer") is not None
        or resolve_dev_bypass_user("buyer") is not None
    ):
        raise RuntimeError("Development auth bypass must never resolve in production.")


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


def _auth_shared_state_mode() -> str:
    token = str(os.getenv("JULIA_AUTH_SHARED_STATE_MODE", "")).strip().lower()
    if token in {"memory", "supabase", "auto"}:
        return token
    return "auto"


def _shared_auth_state_enabled() -> bool:
    mode = _auth_shared_state_mode()
    if mode == "memory":
        return False
    if mode == "supabase":
        return True
    return _auth_mode() != "mock"


def validate_auth_guardrails() -> None:
    """Reject unsafe auth configuration in production-like environments."""
    if is_desktop_mode():
        if not is_auth_mode_none():
            raise RuntimeError(
                "Desktop mode requires JULIA_AUTH_MODE=none. "
                "Do not set JULIA_AUTH_MODE to another value when JULIA_ENV=desktop."
            )
        return
    if is_auth_mode_none():
        raise RuntimeError(
            "JULIA_AUTH_MODE=none is only valid in desktop mode (JULIA_ENV=desktop)."
        )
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
    _assert_dev_bypass_disabled_in_production()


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
    """Email password login always requires OTP (product rule: Google + OTP only)."""
    token = str(user_id).strip()
    return bool(token)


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
    client = _auth_session_store_client()
    if client is None:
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
        return
    (
        client.table(_AUTH_EMAIL_OTP_CHALLENGE_TABLE)
        .delete()
        .lte("expires_at", _utc_now())
        .execute()
    )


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
        _store_email_otp_challenge(challenge)
        _persist_auth_state()
    return _email_otp_challenge_response(challenge, code=code)


def _require_email_otp_challenge(challenge_id: str, *, mode: str) -> Dict[str, Any]:
    token = str(challenge_id).strip()
    expected_mode = str(mode).strip().lower()
    if not token:
        raise ValueError("challenge_id is required.")
    with _AUTH_LOCK:
        _cleanup_email_otp_challenges()
        challenge = _get_email_otp_challenge(token)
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
        challenge = _get_email_otp_challenge(token)
        if not isinstance(challenge, dict):
            raise PermissionError("Verification code is invalid or expired.")
        if str(challenge.get("mode", "")).strip().lower() != str(mode).strip().lower():
            raise PermissionError("Verification code is invalid or expired.")
        if float(challenge.get("expires_at", 0.0) or 0.0) <= time.time():
            _delete_email_otp_challenge(token)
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
                _delete_email_otp_challenge(token)
            else:
                _store_email_otp_challenge(challenge)
            _persist_auth_state()
            raise PermissionError("Verification code is invalid or expired.")
        _delete_email_otp_challenge(token)
        _persist_auth_state()
        return dict(challenge)


def _revoke_user_sessions(user_id: str) -> bool:
    token = str(user_id).strip()
    if not token:
        return False

    cleared = False
    stale_session_ids = [
        str(payload.get("id", "")).strip()
        for payload in _list_security_session_records(token)
        if str(payload.get("id", "")).strip()
    ]
    for session_id in stale_session_ids:
        cleared = _clear_security_session(session_id) or cleared
    for store in (_SESSIONS, _REFRESH_SESSIONS):
        stale_records = _list_session_records_for_user(token, store)
        for payload in stale_records:
            cleared = (
                _delete_session_record_by_hash(
                    str(payload.get("token_hash", "")).strip().lower(),
                    store,
                    session_id=str(payload.get("session_id", "")).strip(),
                    prune_session=True,
                )
                or cleared
            )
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


def _auth_session_store_client() -> Any | None:
    if not _shared_auth_state_enabled():
        return None
    return _supabase_service_auth_client()


def _session_store_kind(session_store: Dict[str, Dict[str, Any]]) -> str:
    if session_store is _REFRESH_SESSIONS:
        return _REFRESH_TOKEN_KIND
    return _ACCESS_TOKEN_KIND


def _session_token_hash_secret() -> str:
    token = str(
        os.getenv("JULIA_AUTH_TOKEN_HASH_SECRET")
        or _supabase_service_key()
        or _supabase_public_key()
        or "julia-auth-dev-session-secret"
    ).strip()
    return token or "julia-auth-dev-session-secret"


def _hash_session_token(token: str) -> str:
    raw = str(token).strip()
    if not raw:
        return ""
    return hmac.new(
        _session_token_hash_secret().encode("utf-8"),
        raw.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _timestamp_to_iso(value: float) -> str:
    return (
        datetime.fromtimestamp(float(value), tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _timestamp_from_value(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    token = str(value or "").strip()
    if not token:
        return 0.0
    try:
        return float(token)
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(token.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).timestamp()


def _json_object(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    return {}


def _normalize_session_record(
    payload: Dict[str, Any],
    *,
    token_type: str,
) -> Dict[str, Any]:
    return {
        "token_hash": str(payload.get("token_hash", "")).strip().lower(),
        "user_id": str(payload.get("user_id", "")).strip(),
        "session_id": str(payload.get("session_id", "")).strip(),
        "token_type": token_type,
        "expires_at": float(_timestamp_from_value(payload.get("expires_at"))),
        "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
    }


def _normalize_security_session_record(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(payload.get("id", "")).strip(),
        "user_id": str(payload.get("user_id", "")).strip(),
        "provider": str(payload.get("provider", "")).strip().lower(),
        "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
        "last_active_at": str(payload.get("last_active_at", "")).strip() or _utc_now(),
    }


def _normalize_password_reset_record(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "token_hash": str(payload.get("token_hash", "")).strip().lower(),
        "user_id": str(payload.get("user_id", "")).strip(),
        "email": str(payload.get("email", "")).strip().lower(),
        "expires_at": float(_timestamp_from_value(payload.get("expires_at"))),
        "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
    }


def _normalize_email_otp_challenge_record(payload: Dict[str, Any]) -> Dict[str, Any]:
    attempts_raw = payload.get("attempts_remaining", _email_otp_max_attempts())
    try:
        attempts_remaining = max(0, int(attempts_raw or 0))
    except (TypeError, ValueError):
        attempts_remaining = _email_otp_max_attempts()
    return {
        "id": str(payload.get("id", "")).strip(),
        "mode": str(payload.get("mode", "")).strip().lower() or "login",
        "email": str(payload.get("email", "")).strip().lower(),
        "user_id": str(payload.get("user_id", "")).strip(),
        "display_name": str(payload.get("display_name", "")).strip(),
        "requested_username": str(payload.get("requested_username", "")).strip(),
        "user": _json_object(payload.get("user_payload", payload.get("user"))),
        "pending_signup": _json_object(payload.get("pending_signup")),
        "pending_auth_result": _json_object(payload.get("pending_auth_result")),
        "code_hash": str(payload.get("code_hash", "")).strip(),
        "attempts_remaining": attempts_remaining,
        "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
        "last_sent_at": float(_timestamp_from_value(payload.get("last_sent_at"))),
        "expires_at": float(_timestamp_from_value(payload.get("expires_at"))),
    }


def _cleanup_password_reset_tokens() -> None:
    client = _auth_session_store_client()
    if client is None:
        now = time.time()
        stale_tokens = [
            token
            for token, payload in _PASSWORD_RESET_TOKENS.items()
            if float(payload.get("expires_at", 0.0) or 0.0) <= now
        ]
        changed = False
        for token in stale_tokens:
            _PASSWORD_RESET_TOKENS.pop(token, None)
            changed = True
        if changed:
            _persist_auth_state()
        return
    (
        client.table(_AUTH_PASSWORD_RESET_TOKEN_TABLE)
        .delete()
        .lte("expires_at", _utc_now())
        .execute()
    )


def _store_password_reset_token(
    raw_token: str,
    *,
    user_id: str,
    email: str,
    expires_at: float,
) -> Dict[str, Any]:
    payload = _normalize_password_reset_record(
        {
            "token_hash": _hash_session_token(raw_token),
            "user_id": str(user_id).strip(),
            "email": str(email).strip().lower(),
            "expires_at": expires_at,
            "created_at": _utc_now(),
        }
    )
    client = _auth_session_store_client()
    if client is None:
        _PASSWORD_RESET_TOKENS[str(raw_token).strip()] = payload
        return dict(payload)
    client.table(_AUTH_PASSWORD_RESET_TOKEN_TABLE).upsert(
        {
            "token_hash": payload["token_hash"],
            "user_id": payload["user_id"],
            "email": payload["email"],
            "expires_at": _timestamp_to_iso(payload["expires_at"]),
            "created_at": payload["created_at"],
        },
        on_conflict="token_hash",
    ).execute()
    return dict(payload)


def _get_password_reset_token_record(raw_token: str) -> Dict[str, Any] | None:
    token = str(raw_token).strip()
    if not token:
        return None
    client = _auth_session_store_client()
    if client is None:
        payload = _PASSWORD_RESET_TOKENS.get(token)
        if not isinstance(payload, dict):
            return None
        return dict(payload)
    response = (
        client.table(_AUTH_PASSWORD_RESET_TOKEN_TABLE)
        .select("*")
        .eq("token_hash", _hash_session_token(token))
        .limit(1)
        .execute()
    )
    rows = response.data or []
    if not rows or not isinstance(rows[0], dict):
        return None
    return _normalize_password_reset_record(rows[0])


def _delete_password_reset_token_record(raw_token: str) -> bool:
    token = str(raw_token).strip()
    if not token:
        return False
    client = _auth_session_store_client()
    if client is None:
        return isinstance(_PASSWORD_RESET_TOKENS.pop(token, None), dict)
    response = (
        client.table(_AUTH_PASSWORD_RESET_TOKEN_TABLE)
        .delete()
        .eq("token_hash", _hash_session_token(token))
        .execute()
    )
    return bool(response.data)


def _delete_password_reset_tokens_for_user(user_id: str) -> bool:
    token = str(user_id).strip()
    if not token:
        return False
    client = _auth_session_store_client()
    if client is None:
        stale_tokens = [
            raw_token
            for raw_token, payload in _PASSWORD_RESET_TOKENS.items()
            if str(payload.get("user_id", "")).strip() == token
        ]
        for raw_token in stale_tokens:
            _PASSWORD_RESET_TOKENS.pop(raw_token, None)
        return bool(stale_tokens)
    response = (
        client.table(_AUTH_PASSWORD_RESET_TOKEN_TABLE)
        .delete()
        .eq("user_id", token)
        .execute()
    )
    return bool(response.data)


def _store_email_otp_challenge(challenge: Dict[str, Any]) -> Dict[str, Any]:
    normalized = _normalize_email_otp_challenge_record(challenge)
    client = _auth_session_store_client()
    if client is None:
        _EMAIL_OTP_CHALLENGES[normalized["id"]] = normalized
        return dict(normalized)
    client.table(_AUTH_EMAIL_OTP_CHALLENGE_TABLE).upsert(
        {
            "id": normalized["id"],
            "mode": normalized["mode"],
            "email": normalized["email"],
            "user_id": normalized["user_id"],
            "display_name": normalized["display_name"],
            "requested_username": normalized["requested_username"],
            "user_payload": normalized["user"],
            "pending_signup": normalized["pending_signup"],
            "pending_auth_result": normalized["pending_auth_result"],
            "code_hash": normalized["code_hash"],
            "attempts_remaining": normalized["attempts_remaining"],
            "created_at": normalized["created_at"],
            "last_sent_at": _timestamp_to_iso(normalized["last_sent_at"]),
            "expires_at": _timestamp_to_iso(normalized["expires_at"]),
        },
        on_conflict="id",
    ).execute()
    return dict(normalized)


def _get_email_otp_challenge(challenge_id: str) -> Dict[str, Any] | None:
    token = str(challenge_id).strip()
    if not token:
        return None
    client = _auth_session_store_client()
    if client is None:
        payload = _EMAIL_OTP_CHALLENGES.get(token)
        if not isinstance(payload, dict):
            return None
        return dict(payload)
    response = (
        client.table(_AUTH_EMAIL_OTP_CHALLENGE_TABLE)
        .select("*")
        .eq("id", token)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    if not rows or not isinstance(rows[0], dict):
        return None
    return _normalize_email_otp_challenge_record(rows[0])


def _delete_email_otp_challenge(challenge_id: str) -> bool:
    token = str(challenge_id).strip()
    if not token:
        return False
    client = _auth_session_store_client()
    if client is None:
        return isinstance(_EMAIL_OTP_CHALLENGES.pop(token, None), dict)
    response = (
        client.table(_AUTH_EMAIL_OTP_CHALLENGE_TABLE).delete().eq("id", token).execute()
    )
    return bool(response.data)


def _store_session_record(
    raw_token: str,
    session_store: Dict[str, Dict[str, Any]],
    *,
    user_id: str,
    expires_at: float,
    session_id: str = "",
) -> Dict[str, Any]:
    token_hash = _hash_session_token(raw_token)
    token_type = _session_store_kind(session_store)
    payload = _normalize_session_record(
        {
            "token_hash": token_hash,
            "user_id": user_id,
            "session_id": session_id,
            "expires_at": expires_at,
            "created_at": _utc_now(),
        },
        token_type=token_type,
    )
    client = _auth_session_store_client()
    if client is None:
        session_store[token_hash] = payload
        return dict(payload)
    client.table(_AUTH_SESSION_TOKEN_TABLE).upsert(
        {
            "token_hash": payload["token_hash"],
            "user_id": payload["user_id"],
            "session_id": payload["session_id"] or None,
            "token_type": token_type,
            "expires_at": _timestamp_to_iso(payload["expires_at"]),
            "created_at": payload["created_at"],
        },
        on_conflict="token_hash",
    ).execute()
    return dict(payload)


def _get_session_record(
    raw_token: str,
    session_store: Dict[str, Dict[str, Any]],
) -> Dict[str, Any] | None:
    token_hash = _hash_session_token(raw_token)
    if not token_hash:
        return None
    token_type = _session_store_kind(session_store)
    client = _auth_session_store_client()
    if client is None:
        record = session_store.get(token_hash)
        if not isinstance(record, dict):
            return None
        return dict(record)
    response = (
        client.table(_AUTH_SESSION_TOKEN_TABLE)
        .select("*")
        .eq("token_hash", token_hash)
        .eq("token_type", token_type)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    if not rows or not isinstance(rows[0], dict):
        return None
    return _normalize_session_record(rows[0], token_type=token_type)


def _bind_session_to_token(
    raw_token: str,
    session_store: Dict[str, Dict[str, Any]],
    session_id: str,
) -> None:
    token = str(session_id).strip()
    if not token:
        return
    record = _get_session_record(raw_token, session_store)
    if not isinstance(record, dict):
        return
    record["session_id"] = token
    token_type = _session_store_kind(session_store)
    client = _auth_session_store_client()
    if client is None:
        session_store[str(record.get("token_hash", "")).strip().lower()] = record
        return
    (
        client.table(_AUTH_SESSION_TOKEN_TABLE)
        .update({"session_id": token})
        .eq("token_hash", str(record.get("token_hash", "")).strip().lower())
        .eq("token_type", token_type)
        .execute()
    )


def _delete_security_session_if_orphaned(session_id: str) -> None:
    token = str(session_id).strip()
    if not token:
        return
    if _list_session_records_for_session(token, _SESSIONS):
        return
    if _list_session_records_for_session(token, _REFRESH_SESSIONS):
        return
    _delete_security_session_record(token)


def _delete_session_record_by_hash(
    token_hash: str,
    session_store: Dict[str, Dict[str, Any]],
    *,
    session_id: str = "",
    prune_session: bool = True,
) -> bool:
    hash_token = str(token_hash).strip().lower()
    if not hash_token:
        return False
    token_type = _session_store_kind(session_store)
    session_token = str(session_id).strip()
    client = _auth_session_store_client()
    if client is None:
        removed = session_store.pop(hash_token, None)
        if not isinstance(removed, dict):
            return False
        if not session_token:
            session_token = str(removed.get("session_id", "")).strip()
        if prune_session:
            _delete_security_session_if_orphaned(session_token)
        return True
    (
        client.table(_AUTH_SESSION_TOKEN_TABLE)
        .delete()
        .eq("token_hash", hash_token)
        .eq("token_type", token_type)
        .execute()
    )
    if prune_session:
        _delete_security_session_if_orphaned(session_token)
    return True


def _delete_session_record(
    raw_token: str,
    session_store: Dict[str, Dict[str, Any]],
    *,
    prune_session: bool = True,
) -> bool:
    record = _get_session_record(raw_token, session_store)
    if not isinstance(record, dict):
        return False
    return _delete_session_record_by_hash(
        str(record.get("token_hash", "")).strip().lower(),
        session_store,
        session_id=str(record.get("session_id", "")).strip(),
        prune_session=prune_session,
    )


def _delete_session_records_for_session(
    session_id: str,
    session_store: Dict[str, Dict[str, Any]],
) -> bool:
    token = str(session_id).strip()
    if not token:
        return False
    token_type = _session_store_kind(session_store)
    client = _auth_session_store_client()
    if client is None:
        stale_hashes = [
            key
            for key, payload in session_store.items()
            if str(payload.get("session_id", "")).strip() == token
        ]
        for key in stale_hashes:
            session_store.pop(key, None)
        return bool(stale_hashes)
    response = (
        client.table(_AUTH_SESSION_TOKEN_TABLE)
        .delete()
        .eq("session_id", token)
        .eq("token_type", token_type)
        .execute()
    )
    return bool(response.data)


def _list_session_records_for_user(
    user_id: str,
    session_store: Dict[str, Dict[str, Any]],
) -> list[Dict[str, Any]]:
    token = str(user_id).strip()
    if not token:
        return []
    token_type = _session_store_kind(session_store)
    client = _auth_session_store_client()
    if client is None:
        return [
            dict(payload)
            for payload in session_store.values()
            if str(payload.get("user_id", "")).strip() == token
        ]
    response = (
        client.table(_AUTH_SESSION_TOKEN_TABLE)
        .select("*")
        .eq("user_id", token)
        .eq("token_type", token_type)
        .execute()
    )
    return [
        _normalize_session_record(row, token_type=token_type)
        for row in (response.data or [])
        if isinstance(row, dict)
    ]


def _list_session_records_for_session(
    session_id: str,
    session_store: Dict[str, Dict[str, Any]],
) -> list[Dict[str, Any]]:
    token = str(session_id).strip()
    if not token:
        return []
    token_type = _session_store_kind(session_store)
    client = _auth_session_store_client()
    if client is None:
        return [
            dict(payload)
            for payload in session_store.values()
            if str(payload.get("session_id", "")).strip() == token
        ]
    response = (
        client.table(_AUTH_SESSION_TOKEN_TABLE)
        .select("*")
        .eq("session_id", token)
        .eq("token_type", token_type)
        .execute()
    )
    return [
        _normalize_session_record(row, token_type=token_type)
        for row in (response.data or [])
        if isinstance(row, dict)
    ]


def _store_security_session_record(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized = _normalize_security_session_record(payload)
    client = _auth_session_store_client()
    if client is None:
        _SECURITY_SESSIONS[normalized["id"]] = normalized
        return dict(normalized)
    client.table(_AUTH_SECURITY_SESSION_TABLE).upsert(
        {
            "id": normalized["id"],
            "user_id": normalized["user_id"],
            "provider": normalized["provider"],
            "created_at": normalized["created_at"],
            "last_active_at": normalized["last_active_at"],
        },
        on_conflict="id",
    ).execute()
    return dict(normalized)


def _get_security_session_record(session_id: str) -> Dict[str, Any] | None:
    token = str(session_id).strip()
    if not token:
        return None
    client = _auth_session_store_client()
    if client is None:
        payload = _SECURITY_SESSIONS.get(token)
        if not isinstance(payload, dict):
            return None
        return dict(payload)
    response = (
        client.table(_AUTH_SECURITY_SESSION_TABLE)
        .select("*")
        .eq("id", token)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    if not rows or not isinstance(rows[0], dict):
        return None
    return _normalize_security_session_record(rows[0])


def _list_security_session_records(user_id: str) -> list[Dict[str, Any]]:
    token = str(user_id).strip()
    if not token:
        return []
    client = _auth_session_store_client()
    if client is None:
        return [
            dict(payload)
            for payload in _SECURITY_SESSIONS.values()
            if str(payload.get("user_id", "")).strip() == token
        ]
    response = (
        client.table(_AUTH_SECURITY_SESSION_TABLE)
        .select("*")
        .eq("user_id", token)
        .execute()
    )
    return [
        _normalize_security_session_record(row)
        for row in (response.data or [])
        if isinstance(row, dict)
    ]


def _delete_security_session_record(session_id: str) -> bool:
    token = str(session_id).strip()
    if not token:
        return False
    client = _auth_session_store_client()
    if client is None:
        return isinstance(_SECURITY_SESSIONS.pop(token, None), dict)
    response = (
        client.table(_AUTH_SECURITY_SESSION_TABLE).delete().eq("id", token).execute()
    )
    return bool(response.data)


def _touch_security_session(session_id: str) -> None:
    token = str(session_id).strip()
    if not token:
        return
    client = _auth_session_store_client()
    if client is None:
        payload = _SECURITY_SESSIONS.get(token)
        if isinstance(payload, dict):
            payload["last_active_at"] = _utc_now()
            _SECURITY_SESSIONS[token] = payload
        return
    (
        client.table(_AUTH_SECURITY_SESSION_TABLE)
        .update({"last_active_at": _utc_now()})
        .eq("id", token)
        .execute()
    )


def _active_security_session_ids_for_user(user_id: str) -> set[str]:
    session_ids: set[str] = set()
    now = time.time()
    for session_store in (_SESSIONS, _REFRESH_SESSIONS):
        for record in _list_session_records_for_user(user_id, session_store):
            expires_at = float(record.get("expires_at", 0.0) or 0.0)
            session_id = str(record.get("session_id", "")).strip()
            if expires_at <= now:
                _delete_session_record_by_hash(
                    str(record.get("token_hash", "")).strip().lower(),
                    session_store,
                    session_id=session_id,
                    prune_session=True,
                )
                continue
            if session_id:
                session_ids.add(session_id)
    return session_ids


def _issue_session_token(
    user_id: str,
    session_store: Dict[str, Dict[str, Any]],
    ttl_seconds: int,
) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    expires_at = now + ttl_seconds if ttl_seconds > 0 else now - 1
    _store_session_record(
        token,
        session_store,
        user_id=str(user_id).strip(),
        expires_at=float(expires_at),
    )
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
    session = _get_session_record(token, session_store)
    if not isinstance(session, dict):
        return None
    expires_at = float(session.get("expires_at", 0.0))
    if expires_at <= time.time():
        _delete_session_record_by_hash(
            str(session.get("token_hash", "")).strip().lower(),
            session_store,
            session_id=str(session.get("session_id", "")).strip(),
            prune_session=True,
        )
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
    _store_security_session_record(
        {
            "id": session_id,
            "user_id": str(user_id).strip(),
            "provider": str(provider or "").strip().lower(),
            "created_at": _utc_now(),
            "last_active_at": _utc_now(),
        }
    )
    _bind_session_to_token(access_token, _SESSIONS, session_id)
    _bind_session_to_token(refresh_token, _REFRESH_SESSIONS, session_id)
    return session_id


def _clear_security_session(session_id: str) -> bool:
    token = str(session_id).strip()
    if not token:
        return False
    exists = _get_security_session_record(token) is not None
    cleared_access = _delete_session_records_for_session(token, _SESSIONS)
    cleared_refresh = _delete_session_records_for_session(token, _REFRESH_SESSIONS)
    cleared_session = _delete_security_session_record(token)
    return bool(exists or cleared_access or cleared_refresh or cleared_session)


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
    session = _get_session_record(token, session_store)
    if not isinstance(session, dict):
        raise PermissionError("Invalid or expired token.")
    expires_at = float(session.get("expires_at", 0.0))
    if expires_at <= time.time():
        _delete_session_record_by_hash(
            str(session.get("token_hash", "")).strip().lower(),
            session_store,
            session_id=str(session.get("session_id", "")).strip(),
            prune_session=True,
        )
        raise PermissionError("Invalid or expired token.")
    user_id = str(session.get("user_id", "")).strip()
    if not user_id:
        _delete_session_record_by_hash(
            str(session.get("token_hash", "")).strip().lower(),
            session_store,
            session_id=str(session.get("session_id", "")).strip(),
            prune_session=True,
        )
        raise PermissionError("Invalid or expired token.")
    user = _find_user_by_id(user_id)
    if user is None:
        _delete_session_record_by_hash(
            str(session.get("token_hash", "")).strip().lower(),
            session_store,
            session_id=str(session.get("session_id", "")).strip(),
            prune_session=True,
        )
        raise PermissionError("Session user no longer exists.")
    session_id = str(session.get("session_id", "")).strip()
    if session_id:
        _touch_security_session(session_id)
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


def _auth_state_rest_headers() -> Dict[str, str] | None:
    if not _shared_auth_state_enabled():
        return None
    key = _supabase_service_key()
    if not _looks_like_jwt(key) or not _supabase_url():
        return None
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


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
) -> Any:
    try:
        response = httpx.request(
            method.upper(),
            f"{_supabase_url().rstrip('/')}{path}",
            json=payload,
            headers=dict(headers or {}),
            timeout=15.0,
        )
        response.raise_for_status()
        raw = response.text
        if not raw:
            return {}
        return response.json()
    except httpx.HTTPStatusError as exc:
        raw = exc.response.text if exc.response is not None else ""
        detail = raw
        if raw:
            try:
                parsed = (
                    exc.response.json() if exc.response is not None else json.loads(raw)
                )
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
    except (httpx.RequestError, socket.gaierror) as exc:
        raise RuntimeError(str(exc)) from exc


def _auth_state_rpc_request(function_name: str, payload: Dict[str, Any]) -> Any:
    headers = _auth_state_rest_headers()
    if headers is None:
        return None
    return _supabase_rest_request(
        "POST",
        f"/rest/v1/rpc/{function_name}",
        payload=payload,
        headers=headers,
    )


def consume_auth_rate_limit(
    rate_key: str,
    *,
    window_seconds: int,
    max_attempts: int,
) -> Dict[str, Any]:
    key = str(rate_key).strip()
    window = max(1, int(window_seconds))
    attempts_limit = max(1, int(max_attempts))
    headers = _auth_state_rest_headers()
    if headers is not None:
        response = _auth_state_rpc_request(
            _AUTH_RATE_LIMIT_RPC,
            {
                "p_rate_key": key,
                "p_window_seconds": window,
                "p_max_attempts": attempts_limit,
            },
        )
        row: Dict[str, Any]
        if isinstance(response, list) and response and isinstance(response[0], dict):
            row = dict(response[0])
        elif isinstance(response, dict):
            row = dict(response)
        else:
            raise RuntimeError("Auth rate-limit RPC returned an invalid response.")
        return {
            "allowed": bool(row.get("allowed", False)),
            "attempt_count": max(0, int(row.get("attempt_count", 0) or 0)),
            "retry_after_seconds": max(0, int(row.get("retry_after_seconds", 0) or 0)),
        }

    now = time.time()
    window_start = now - window
    with _AUTH_LOCK:
        recent_attempts = [
            stamp for stamp in _AUTH_RATE_BUCKETS.get(key, []) if stamp >= window_start
        ]
        allowed = len(recent_attempts) < attempts_limit
        retry_after_seconds = 0
        if not allowed and recent_attempts:
            retry_after_seconds = max(1, int(recent_attempts[0] + window - now))
        if allowed:
            recent_attempts.append(now)
            _AUTH_RATE_BUCKETS[key] = recent_attempts
        else:
            _AUTH_RATE_BUCKETS[key] = recent_attempts
        return {
            "allowed": allowed,
            "attempt_count": len(recent_attempts),
            "retry_after_seconds": retry_after_seconds,
        }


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
    active_session_ids = _active_security_session_ids_for_user(token)
    sessions = [
        dict(payload)
        for payload in _list_security_session_records(token)
        if str(payload.get("id", "")).strip() in active_session_ids
    ]
    sessions.sort(key=lambda row: str(row.get("last_active_at", "")), reverse=True)
    return sessions


def revoke_security_session(user_id: str, session_id: str) -> bool:
    token = str(user_id).strip()
    session_token = str(session_id).strip()
    if not token or not session_token:
        return False
    session = _get_security_session_record(session_token)
    if not isinstance(session, dict):
        return False
    if str(session.get("user_id", "")).strip() != token:
        return False
    return _clear_security_session(session_token)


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
            challenge = _get_email_otp_challenge(token)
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
            _store_email_otp_challenge(challenge)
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
            access_session = _get_session_record(token, _SESSIONS)
            if not isinstance(access_session, dict):
                raise PermissionError("Invalid or expired token.")
            expires_at = float(access_session.get("expires_at", 0.0) or 0.0)
            if expires_at <= time.time():
                _delete_session_record_by_hash(
                    str(access_session.get("token_hash", "")).strip().lower(),
                    _SESSIONS,
                    session_id=str(access_session.get("session_id", "")).strip(),
                    prune_session=True,
                )
                raise PermissionError("Invalid or expired token.")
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
                user_payload = _supabase_user_payload(user)
                session_user_id = str(access_session.get("user_id", "")).strip()
                if (
                    session_user_id
                    and session_user_id != str(user_payload.get("id", "")).strip()
                ):
                    _delete_session_record_by_hash(
                        str(access_session.get("token_hash", "")).strip().lower(),
                        _SESSIONS,
                        session_id=str(access_session.get("session_id", "")).strip(),
                        prune_session=True,
                    )
                    raise PermissionError("Invalid or expired token.")
                _touch_security_session(
                    str(access_session.get("session_id", "")).strip()
                )
                return user_payload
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
            previous_refresh_record = _get_session_record(
                refresh_token_value,
                _REFRESH_SESSIONS,
            )
            try:
                response = client.auth.refresh_session(refresh_token_value)
            except Exception as exc:
                raise PermissionError(str(exc)) from exc
            previous_session_id = (
                str(previous_refresh_record.get("session_id", "")).strip()
                if isinstance(previous_refresh_record, dict)
                else ""
            )
            if previous_session_id:
                _clear_security_session(previous_session_id)
            result = _supabase_auth_response_payload(response, provider="password")
            return result

        with _AUTH_LOCK:
            if refresh_token_value:
                refresh_record = _get_session_record(
                    refresh_token_value,
                    _REFRESH_SESSIONS,
                )
                if not isinstance(refresh_record, dict):
                    raise PermissionError("Invalid or expired token.")
                user = _lookup_user_from_refresh_token(refresh_token_value)
                session_id = str(refresh_record.get("session_id", "")).strip()
                if session_id:
                    _clear_security_session(session_id)
                else:
                    _delete_session_record_by_hash(
                        str(refresh_record.get("token_hash", "")).strip().lower(),
                        _REFRESH_SESSIONS,
                        prune_session=True,
                    )
                payload = _auth_response_payload(user)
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
            access_session_id = ""
            if authorization and authorization.strip():
                access_token = _parse_bearer_token(authorization)
                self.current_user(authorization)
                access_record = _get_session_record(access_token, _SESSIONS)
                if isinstance(access_record, dict):
                    access_session_id = str(access_record.get("session_id", "")).strip()
            refresh_token_value = str(refresh_token or "").strip()
            refresh_session_id = ""
            if refresh_token_value:
                refresh_record = _get_session_record(
                    refresh_token_value,
                    _REFRESH_SESSIONS,
                )
                if isinstance(refresh_record, dict):
                    refresh_session_id = str(
                        refresh_record.get("session_id", "")
                    ).strip()
            if access_token and refresh_token_value:
                try:
                    client.auth.set_session(access_token, refresh_token_value)
                    client.auth.sign_out()
                except Exception:
                    pass
            for session_id in {access_session_id, refresh_session_id}:
                if session_id:
                    _clear_security_session(session_id)
            return {"logged_out": True}

        with _AUTH_LOCK:
            cleared = False
            cleared_refresh_token_hash = ""
            if authorization and authorization.strip():
                token = _parse_bearer_token(authorization)
                access_record = _get_session_record(token, _SESSIONS)
                if isinstance(access_record, dict):
                    session_id = str(access_record.get("session_id", "")).strip()
                    if session_id:
                        refresh_records = _list_session_records_for_session(
                            session_id,
                            _REFRESH_SESSIONS,
                        )
                        if refresh_records:
                            cleared_refresh_token_hash = (
                                str(refresh_records[0].get("token_hash", ""))
                                .strip()
                                .lower()
                            )
                        _clear_security_session(session_id)
                    else:
                        _delete_session_record_by_hash(
                            str(access_record.get("token_hash", "")).strip().lower(),
                            _SESSIONS,
                            prune_session=True,
                        )
                    cleared = True
                else:
                    self.current_user(authorization)

            refresh_token_value = str(refresh_token or "").strip()
            if refresh_token_value:
                refresh_record = _get_session_record(
                    refresh_token_value,
                    _REFRESH_SESSIONS,
                )
                refresh_token_hash = _hash_session_token(refresh_token_value)
                if (
                    cleared_refresh_token_hash
                    and refresh_token_hash
                    and refresh_token_hash == cleared_refresh_token_hash
                ):
                    refresh_token_value = ""
                if refresh_token_value:
                    if not isinstance(refresh_record, dict):
                        raise PermissionError("Invalid or expired refresh token.")
                    session_id = str(refresh_record.get("session_id", "")).strip()
                    if session_id:
                        _clear_security_session(session_id)
                    else:
                        _delete_session_record_by_hash(
                            str(refresh_record.get("token_hash", "")).strip().lower(),
                            _REFRESH_SESSIONS,
                            prune_session=True,
                        )
                    cleared = True

            if not cleared and not (authorization and authorization.strip()):
                raise PermissionError("Missing Authorization header.")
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
            _cleanup_password_reset_tokens()
            user = _USERS_BY_EMAIL.get(normalized_email)
            if user is None:
                return {"sent": True, "expires_in_seconds": ttl_seconds}
            token = secrets.token_urlsafe(36)
            _store_password_reset_token(
                token,
                user_id=str(user["id"]),
                email=normalized_email,
                expires_at=time.time() + ttl_seconds,
            )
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
            _cleanup_password_reset_tokens()
            reset_state = _get_password_reset_token_record(reset_token)
            if not isinstance(reset_state, dict):
                raise PermissionError("Reset token is invalid or expired.")
            expires_at = float(reset_state.get("expires_at", 0.0))
            if expires_at <= now:
                _delete_password_reset_token_record(reset_token)
                raise PermissionError("Reset token is invalid or expired.")
            user = _find_user_by_id(str(reset_state.get("user_id", "")))
            if user is None:
                _delete_password_reset_token_record(reset_token)
                raise PermissionError("Reset token is invalid or expired.")
            user["password_hash"] = hashed_password
            user["hash_version"] = _HASH_VERSION_BCRYPT
            _delete_password_reset_token_record(reset_token)
            _delete_password_reset_tokens_for_user(str(user["id"]))
            _revoke_user_sessions(str(user["id"]))
            _persist_auth_state()
            return {"updated": True}
