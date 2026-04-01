"""FastAPI entrypoint for JuLia production backend scaffolding."""

from __future__ import annotations

import os
import time
from typing import List

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from dev.backend.routers.agent import router as agent_router
from dev.backend.routers.account import router as account_router
from dev.backend.routers.auth import router as auth_router
from dev.backend.routers.billing import router as billing_router
from dev.backend.routers.compute import router as compute_router
from dev.backend.routers.connectors import router as connectors_router
from dev.backend.routers.items import router as items_router
from dev.backend.routers.models import router as models_router
from dev.backend.routers.plugins import (
    legacy_router as plugins_legacy_router,
    router as packages_router,
)
from dev.backend.routers.preferences import router as preferences_router
from dev.backend.routers.projects import router as projects_router
from dev.backend.routers.runtime_backbone import router as runtime_backbone_router
from dev.backend.routers.settings import router as settings_router
from dev.backend.routers.tests import router as tests_router
from dev.backend.routers.tools import router as tools_router
from dev.backend.routers.visions import router as visions_router
from dev.backend.services.connector_service import CONNECTOR_WS_PATH
from dev.backend.services.auth_service import validate_auth_guardrails
from dev.backend.services.opencode_engine_service import (
    ensure_opencode_running,
    should_autostart_opencode,
    stop_managed_opencode,
)
from dev.backend.ws.agent_ws import agent_ws_endpoint
from dev.backend.ws.connector_ws import connector_ws_endpoint
from JuLia.system.kernel.logging import configure_logging, get_logger, log_event


validate_auth_guardrails()
configure_logging()
logger = get_logger(__name__)
_LOCAL_DEV_CORS_ALLOW_ORIGINS: List[str] = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]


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


def _allowed_origins() -> List[str]:
    raw = str(os.getenv("CORS_ALLOW_ORIGINS", "")).strip()
    if raw == "*" or not raw:
        if _is_production_mode():
            raise RuntimeError(
                "CORS_ALLOW_ORIGINS must be explicitly configured in production."
            )
        return list(_LOCAL_DEV_CORS_ALLOW_ORIGINS)

    origins = [item.strip() for item in raw.split(",") if item.strip()]
    if "*" in origins:
        if _is_production_mode():
            raise RuntimeError(
                "CORS_ALLOW_ORIGINS must be explicitly configured in production."
            )
        return list(_LOCAL_DEV_CORS_ALLOW_ORIGINS)
    return origins


app = FastAPI(
    title="JuLia API",
    version="0.1.0",
    description="Production-stack backend wrapper around existing JuLia core.",
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    started = time.perf_counter()
    log_event(
        logger,
        "api_request_start",
        method=request.method,
        path=request.url.path,
    )
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    log_event(
        logger,
        "api_request_end",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=elapsed_ms,
    )
    return response


origins = _allowed_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Julia-Dev-Bypass",
        "X-Julia-Connector-Protocol",
        "X-Julia-WS-Protocol",
    ],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 503:
        detail = "Service temporarily unavailable."
    elif exc.status_code >= 500:
        detail = "Internal server error."
    else:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    log_event(logger, "api_http_exception", status_code=exc.status_code, detail=detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": detail,
            "error": {
                "code": f"http_{exc.status_code}",
                "message": detail,
                "retryable": exc.status_code >= 500,
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    detail = "Invalid request payload."
    log_event(
        logger, "api_validation_error", status_code=422, error_count=len(exc.errors())
    )
    return JSONResponse(
        status_code=422,
        content={
            "detail": detail,
            "error": {"code": "http_422", "message": detail, "retryable": False},
            "errors": exc.errors(),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
    detail = "Internal server error."
    logger.exception("Unhandled API exception")
    return JSONResponse(
        status_code=500,
        content={
            "detail": detail,
            "error": {"code": "internal_error", "message": detail, "retryable": True},
        },
    )


app.include_router(agent_router)
app.include_router(models_router)
app.include_router(packages_router)
app.include_router(plugins_legacy_router, deprecated=True)
app.include_router(compute_router)
app.include_router(billing_router)
app.include_router(preferences_router)
app.include_router(projects_router)
app.include_router(runtime_backbone_router)
app.include_router(settings_router)
app.include_router(tools_router)
app.include_router(visions_router)
app.include_router(items_router)
app.include_router(connectors_router)
app.include_router(tests_router)
app.include_router(auth_router)
app.include_router(account_router)
app.add_api_websocket_route("/ws/agent", agent_ws_endpoint)
app.add_api_websocket_route(CONNECTOR_WS_PATH, connector_ws_endpoint)


@app.on_event("startup")
def startup_autostart_opencode() -> None:
    if not should_autostart_opencode(is_production=_is_production_mode()):
        log_event(logger, "opencode_autostart_disabled")
        return
    started = ensure_opencode_running(logger=logger)
    log_event(logger, "opencode_autostart_checked", healthy=started)


@app.on_event("shutdown")
def shutdown_managed_opencode() -> None:
    stop_managed_opencode(logger=logger)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/health")
def api_health() -> dict:
    return {"status": "ok"}
