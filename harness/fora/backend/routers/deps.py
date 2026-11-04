"""Shared router dependencies."""

from __future__ import annotations

from functools import wraps
from inspect import iscoroutinefunction
from typing import Any, Callable, Dict, TypeVar

from fastapi import Cookie, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from harness.fora.backend.services.container import get_auth_service
from harness.fora.backend.services.auth_service import (
    DEV_BYPASS_HEADER_NAME,
    LOCAL_OWNER_USER,
    is_auth_mode_none,
    is_production_mode,
    resolve_dev_bypass_user,
)
from system.kernel.logging import get_logger, log_event


logger = get_logger(__name__)
F = TypeVar("F", bound=Callable[..., Any])


def _map_exception(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(status_code=503, detail="Service temporarily unavailable.")
    return HTTPException(status_code=500, detail="Internal server error.")


def handle_error(handler: F) -> F:
    if getattr(handler, "__julia_error_wrapped__", False):
        return handler

    if iscoroutinefunction(handler):

        @wraps(handler)
        async def async_wrapper(*args: Any, **kwargs: Any):
            try:
                return await handler(*args, **kwargs)
            except Exception as exc:
                if isinstance(exc, RequestValidationError):
                    raise
                mapped = _map_exception(exc)
                if mapped.status_code >= 500:
                    logger.exception("Unhandled API handler error")
                else:
                    log_event(
                        logger,
                        "api_handler_error",
                        status_code=mapped.status_code,
                        detail=mapped.detail,
                    )
                raise mapped from exc

        setattr(async_wrapper, "__julia_error_wrapped__", True)
        return async_wrapper  # type: ignore[return-value]

    @wraps(handler)
    def sync_wrapper(*args: Any, **kwargs: Any):
        try:
            return handler(*args, **kwargs)
        except Exception as exc:
            if isinstance(exc, RequestValidationError):
                raise
            mapped = _map_exception(exc)
            if mapped.status_code >= 500:
                logger.exception("Unhandled API handler error")
            else:
                log_event(
                    logger,
                    "api_handler_error",
                    status_code=mapped.status_code,
                    detail=mapped.detail,
                )
            raise mapped from exc

    setattr(sync_wrapper, "__julia_error_wrapped__", True)
    return sync_wrapper  # type: ignore[return-value]


class ErrorHandlingRoute(APIRoute):
    """Route wrapper that maps uncaught exceptions to API-friendly HTTP errors."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def wrapped(request: Request):
            try:
                return await original(request)
            except Exception as exc:
                if isinstance(exc, RequestValidationError):
                    raise
                mapped = _map_exception(exc)
                if mapped.status_code >= 500:
                    logger.exception("Unhandled API route error")
                else:
                    log_event(
                        logger,
                        "api_route_error",
                        status_code=mapped.status_code,
                        detail=mapped.detail,
                    )
                raise mapped from exc

        return wrapped


def resolve_request_dev_bypass_user(request: Request) -> Dict[str, Any] | None:
    if is_production_mode():
        return None
    client = getattr(request, "client", None)
    return resolve_dev_bypass_user(
        request.headers.get(DEV_BYPASS_HEADER_NAME),
        client_host=getattr(client, "host", None),
        check_client=True,
    )


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    access_cookie: str | None = Cookie(
        default=None,
        alias="julia_access_token",
        title="Forge Access Token",
    ),
) -> Dict[str, Any]:
    if is_auth_mode_none():
        return dict(LOCAL_OWNER_USER)
    resolved = authorization
    token = str(access_cookie or "").strip()
    if (not resolved or not resolved.strip()) and token:
        resolved = f"Bearer {token}"
    dev_user = resolve_request_dev_bypass_user(request)
    if dev_user is not None:
        return dev_user
    if not resolved or not resolved.strip():
        raise HTTPException(status_code=401, detail="Missing Authorization header.")
    try:
        return get_auth_service().current_user(resolved)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def get_current_user_or_dev(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    access_cookie: str | None = Cookie(
        default=None,
        alias="julia_access_token",
        title="Forge Access Token",
    ),
) -> Dict[str, Any]:
    return get_current_user(request, authorization, access_cookie)
