"""Auth API routes."""

from __future__ import annotations

import hashlib
import os
from typing import Any, Dict

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from harness.fora.backend.routers.deps import ErrorHandlingRoute, resolve_request_dev_bypass_user
from harness.fora.backend.services.container import get_auth_service
from harness.fora.backend.services.auth_service import consume_auth_rate_limit
from harness.fora.backend.services.contracts import AuthServicePort
from system.kernel.logging import get_logger, log_event


router = APIRouter(prefix="/api/auth", tags=["auth"], route_class=ErrorHandlingRoute)
AUTH_COOKIE_NAME = "julia_access_token"
REFRESH_COOKIE_NAME = "julia_refresh_token"
AUTH_RATE_WINDOW_SECONDS = max(
    1, int(str(os.getenv("JULIA_AUTH_RATE_LIMIT_WINDOW_SECONDS", "60")).strip() or 60)
)
AUTH_RATE_MAX_ATTEMPTS = max(
    1, int(str(os.getenv("JULIA_AUTH_RATE_LIMIT_MAX_ATTEMPTS", "20")).strip() or 20)
)
logger = get_logger(__name__)


def _normalize_email_input(value: str) -> str:
    token = str(value).strip().lower()
    if not token or len(token) > 320 or "@" not in token:
        raise ValueError("A valid email is required.")
    local_part, _, domain = token.partition("@")
    if not local_part or not domain:
        raise ValueError("A valid email is required.")
    return token


class AuthPayload(BaseModel):
    pass


class LoginRequest(AuthPayload):
    email: str
    password: str = Field(min_length=8, max_length=4096)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class SignupRequest(AuthPayload):
    email: str
    password: str = Field(min_length=8, max_length=4096)
    name: str = Field(default="", max_length=200)
    username: str = Field(default="", max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class VerifySignupEmailCodeRequest(AuthPayload):
    challenge_id: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=4, max_length=16)
    email: str
    password: str = Field(min_length=8, max_length=4096)
    name: str = Field(default="", max_length=200)
    username: str = Field(default="", max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class VerifyLoginEmailCodeRequest(AuthPayload):
    challenge_id: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=4, max_length=16)


class ResendEmailCodeRequest(AuthPayload):
    challenge_id: str = Field(min_length=1, max_length=256)


class ForgotPasswordRequest(AuthPayload):
    email: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class ResetPasswordRequest(AuthPayload):
    token: str = Field(min_length=1, max_length=512)
    password: str = Field(min_length=8, max_length=4096)


class OAuthSessionExchangeRequest(AuthPayload):
    access_token: str = Field(min_length=1, max_length=8192)
    refresh_token: str = Field(min_length=1, max_length=8192)


def _obfuscated_identifier(value: str) -> str:
    token = str(value).strip().lower()
    if not token:
        return "anonymous"
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]


def _cookie_options() -> Dict[str, Any]:
    return {
        "path": "/",
        "httponly": True,
        "secure": _use_secure_auth_cookie(),
        "samesite": "strict",
    }


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(key=AUTH_COOKIE_NAME, **_cookie_options())
    response.delete_cookie(key=REFRESH_COOKIE_NAME, **_cookie_options())


def _trusted_client_ip(request: Request) -> str:
    client_host = request.client.host if request.client else "unknown"
    trust_forwarded = str(os.getenv("JULIA_TRUST_PROXY_HEADERS", "")).strip().lower()
    if trust_forwarded not in {"1", "true", "yes", "on"}:
        return client_host

    forwarded = str(request.headers.get("x-forwarded-for", "")).split(",")[0].strip()
    return forwarded or client_host


def _use_secure_auth_cookie() -> bool:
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


def _cookie_ttl_seconds(env_key: str, fallback: int) -> int:
    ttl_raw = str(os.getenv(env_key, str(fallback))).strip()
    try:
        return max(0, int(ttl_raw))
    except ValueError:
        return fallback


def _set_auth_cookie(response: Response, token: str) -> None:
    ttl_seconds = _cookie_ttl_seconds("JULIA_TOKEN_TTL_SECONDS", 86400)
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=ttl_seconds,
        path="/",
        httponly=True,
        secure=_use_secure_auth_cookie(),
        samesite="strict",
    )


def _set_refresh_cookie(response: Response, token: str) -> None:
    ttl_seconds = _cookie_ttl_seconds("JULIA_REFRESH_TOKEN_TTL_SECONDS", 2592000)
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=ttl_seconds,
        path="/",
        httponly=True,
        secure=_use_secure_auth_cookie(),
        samesite="strict",
    )


def _set_session_cookies(response: Response, payload: Dict[str, Any]) -> None:
    access_token = str(payload.get("access_token", "")).strip()
    if access_token:
        _set_auth_cookie(response, access_token)
    refresh_token = str(payload.get("refresh_token", "")).strip()
    if refresh_token:
        _set_refresh_cookie(response, refresh_token)


def _clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(key=AUTH_COOKIE_NAME, **_cookie_options())


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, **_cookie_options())


def _resolve_authorization(
    authorization: str | None,
    access_cookie: str | None,
) -> str | None:
    token = str(access_cookie or "").strip()
    if authorization and authorization.strip():
        return authorization
    if token:
        return f"Bearer {token}"
    return None


def _client_rate_key(
    request: Request,
    action: str,
    *,
    identifier: str | None = None,
) -> str:
    client_ip = _trusted_client_ip(request)
    identifier_token = str(identifier or "").strip().lower()
    if not identifier_token:
        return f"{action}:{client_ip}"
    digest = hashlib.sha256(identifier_token.encode("utf-8")).hexdigest()
    return f"{action}:{client_ip}:{digest}"


def _enforce_rate_limit(
    request: Request,
    action: str,
    *,
    identifier: str | None = None,
) -> None:
    key = _client_rate_key(request, action, identifier=identifier)
    try:
        result = consume_auth_rate_limit(
            key,
            window_seconds=AUTH_RATE_WINDOW_SECONDS,
            max_attempts=AUTH_RATE_MAX_ATTEMPTS,
        )
    except RuntimeError as exc:
        log_event(
            logger,
            "auth_rate_limit_infra_error",
            action=action,
            error=str(exc),
        )
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc
    if bool(result.get("allowed")):
        return
    retry_after_seconds = max(0, int(result.get("retry_after_seconds", 0) or 0))
    headers = (
        {"Retry-After": str(retry_after_seconds)} if retry_after_seconds > 0 else None
    )
    raise HTTPException(
        status_code=429,
        detail="Too many authentication attempts. Please retry later.",
        headers=headers,
    )


@router.post("/login")
def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "login", identifier=payload.email)
        log_event(
            logger,
            "auth_login_attempt",
            email_hash=_obfuscated_identifier(payload.email),
        )
        result = service.login(payload.email, payload.password)
        _set_session_cookies(response, result)
        log_event(
            logger,
            "auth_login_success",
            email_hash=_obfuscated_identifier(payload.email),
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except RuntimeError as exc:
        log_event(logger, "auth_login_infra_error", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc


@router.post("/signup")
def signup(
    payload: SignupRequest,
    response: Response,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "signup", identifier=payload.email)
        log_event(
            logger,
            "auth_signup_attempt",
            email_hash=_obfuscated_identifier(payload.email),
        )
        result = service.signup(
            payload.email,
            payload.password,
            payload.name,
            payload.username,
        )
        _set_session_cookies(response, result)
        log_event(
            logger,
            "auth_signup_success",
            email_hash=_obfuscated_identifier(payload.email),
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        log_event(logger, "auth_signup_infra_error", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc


@router.post("/signup/verify-email-code")
def verify_signup_email_code(
    payload: VerifySignupEmailCodeRequest,
    response: Response,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(
            request, "signup_verify_email_code", identifier=payload.email
        )
        log_event(
            logger,
            "auth_signup_verify_email_code_attempt",
            email_hash=_obfuscated_identifier(payload.email),
        )
        result = service.verify_signup_email_code(
            payload.challenge_id,
            payload.code,
            payload.email,
            payload.password,
            payload.name,
            payload.username,
        )
        _set_session_cookies(response, result)
        log_event(
            logger,
            "auth_signup_verify_email_code_success",
            email_hash=_obfuscated_identifier(payload.email),
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        log_event(logger, "auth_signup_verify_email_code_infra_error", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc


@router.post("/oauth/{provider}")
def oauth(
    provider: str,
    response: Response,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "oauth", identifier=provider)
        log_event(logger, "auth_oauth_attempt", provider=provider)
        result = service.oauth(provider)
        _set_session_cookies(response, result)
        log_event(logger, "auth_oauth_success", provider=provider)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/oauth/session")
def exchange_oauth_session(
    payload: OAuthSessionExchangeRequest,
    response: Response,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "oauth_session")
        log_event(logger, "auth_oauth_session_exchange_attempt")
        result = service.exchange_oauth_session(
            payload.access_token,
            payload.refresh_token,
        )
        _set_session_cookies(response, result)
        log_event(logger, "auth_oauth_session_exchange_success")
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/login/verify-email-code")
def verify_login_email_code(
    payload: VerifyLoginEmailCodeRequest,
    response: Response,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(
            request, "login_verify_email_code", identifier=payload.challenge_id
        )
        log_event(logger, "auth_login_verify_email_code_attempt")
        result = service.verify_login_email_code(
            payload.challenge_id,
            payload.code,
        )
        _set_session_cookies(response, result)
        log_event(logger, "auth_login_verify_email_code_success")
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        log_event(logger, "auth_login_verify_email_code_infra_error", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc


@router.post("/email-code/resend")
def resend_email_code(
    payload: ResendEmailCodeRequest,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(
            request, "email_code_resend", identifier=payload.challenge_id
        )
        log_event(logger, "auth_email_code_resend_attempt")
        result = service.resend_email_code(payload.challenge_id)
        log_event(logger, "auth_email_code_resend_success")
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        log_event(logger, "auth_email_code_resend_infra_error", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc


@router.get("/me")
def me(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    access_cookie: str | None = Cookie(
        default=None,
        alias=AUTH_COOKIE_NAME,
        title="Forge Access Token",
    ),
) -> Dict[str, Any]:
    try:
        log_event(logger, "auth_me_attempt")
        dev_user = resolve_request_dev_bypass_user(request)
        if dev_user is not None:
            return {"user": dev_user}
        resolved = _resolve_authorization(authorization, access_cookie)
        if not resolved or not resolved.strip():
            raise PermissionError("Missing Authorization header.")
        return get_auth_service().me(resolved)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/refresh")
def refresh(
    request: Request,
    response: Response,
    refresh_cookie: str | None = Cookie(
        default=None,
        alias=REFRESH_COOKIE_NAME,
        title="Forge Refresh Token",
    ),
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "refresh")
        log_event(logger, "auth_refresh_attempt")
        result = service.refresh(refresh_cookie)
        _set_session_cookies(response, result)
        log_event(logger, "auth_refresh_success")
        return result
    except PermissionError as exc:
        _clear_session_cookies(response)
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/logout")
def logout(
    response: Response,
    authorization: str | None = Header(default=None, alias="Authorization"),
    access_cookie: str | None = Cookie(
        default=None,
        alias=AUTH_COOKIE_NAME,
        title="Forge Access Token",
    ),
    refresh_cookie: str | None = Cookie(
        default=None,
        alias=REFRESH_COOKIE_NAME,
        title="Forge Refresh Token",
    ),
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        log_event(logger, "auth_logout_attempt")
        result = service.logout(
            _resolve_authorization(authorization, access_cookie),
            refresh_cookie,
        )
        _clear_auth_cookie(response)
        _clear_refresh_cookie(response)
        log_event(logger, "auth_logout_success")
        return result
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "forgot_password", identifier=payload.email)
        log_event(
            logger,
            "auth_forgot_password_attempt",
            email_hash=_obfuscated_identifier(payload.email),
        )
        result = service.request_password_reset(payload.email)
        log_event(
            logger,
            "auth_forgot_password_success",
            email_hash=_obfuscated_identifier(payload.email),
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    service: AuthServicePort = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        _enforce_rate_limit(request, "reset_password")
        log_event(logger, "auth_reset_password_attempt")
        result = service.reset_password(payload.token, payload.password)
        log_event(logger, "auth_reset_password_success")
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
