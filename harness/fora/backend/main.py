"""FastAPI entrypoint for Forge production backend scaffolding."""

from __future__ import annotations

import harness.fora.backend.config.dynamic_env
import os
import time
from typing import List

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from harness.fora.backend.observability import (
    build_health_payload,
    build_liveness_payload,
    build_monitor_payload,
    capture_exception,
    initialize_observability,
    metrics_response,
    record_request_finish,
    record_request_start,
    route_template,
)
from harness.fora.backend.routers.agent import router as agent_router
from harness.fora.backend.routers.dev_stack import router as dev_stack_router
from harness.fora.backend.routers.dev_directory import router as dev_directory_router
from harness.fora.backend.routers.session_reports import router as session_reports_router
from harness.fora.backend.routers.account import router as account_router
from harness.fora.backend.routers.auth import router as auth_router
from harness.fora.backend.routers.compute import router as compute_router
from harness.fora.backend.routers.connectors import router as connectors_router
from harness.fora.backend.routers.items import router as items_router
from harness.fora.backend.routers.memory import router as memory_router
from harness.fora.backend.routers.models import router as models_router
from harness.fora.backend.routers.nonstop import router as nonstop_router
from harness.fora.backend.routers.opencode_runtime import router as opencode_runtime_router
from harness.fora.backend.routers.preferences import router as preferences_router
from harness.fora.backend.routers.plugins import (
    legacy_router as plugins_legacy_router,
    router as packages_router,
)
from harness.fora.backend.routers.projects import router as projects_router
from harness.fora.backend.routers.drawings import router as drawings_router
from harness.fora.backend.routers.focuses import router as focuses_router
from harness.fora.backend.routers.runtime_backbone import router as runtime_backbone_router
from harness.fora.backend.routers.settings import router as settings_router
from harness.fora.backend.routers.skills import router as skills_router
from harness.fora.backend.routers.super_multi_agent import router as super_multi_agent_router
from harness.fora.backend.routers.tests import router as tests_router
from harness.fora.backend.routers.tools import router as tools_router
from harness.fora.backend.routers.visions import router as visions_router
from harness.fora.backend.routers.voice import router as voice_router
from harness.fora.backend.routers.figma_bridge import router as figma_bridge_router
from harness.fora.backend.services.connector_service import CONNECTOR_WS_PATH
from harness.fora.backend.config.desktop_defaults import apply_desktop_defaults
from harness.fora.backend.config.dynamic_env import (
    IS_PRODUCTION_DEPLOYMENT,
    active_forgefora_self_dev,
    active_runtime_mode,
    resolve_runtime_controls,
)
from harness.fora.backend.services.auth_service import (
    DEV_BYPASS_HEADER_NAME,
    is_desktop_mode,
    validate_auth_guardrails,
)
from harness.fora.backend.services.opencode_engine_service import (
    ensure_opencode_running,
    should_autostart_opencode,
    stop_managed_opencode,
)
from harness.fora.backend.ws.agent_ws import agent_ws_endpoint
from harness.fora.backend.ws.connector_ws import connector_ws_endpoint
from system.kernel.logging import (
    REQUEST_ID_HEADER,
    bind_log_context,
    configure_logging,
    ensure_request_id,
    get_logger,
    log_event,
    reset_log_context,
)


apply_desktop_defaults()
validate_auth_guardrails()
configure_logging()
initialize_observability()
logger = get_logger(__name__)
_LOCAL_DEV_CORS_ALLOW_ORIGINS: List[str] = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]
_LOCAL_DEV_CORS_ALLOW_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
)
RUNTIME_MODE_HEADER_NAME = "X-Forge-Runtime-Mode"
FORGEFORA_SELF_DEV_HEADER_NAME = "X-Forgefora-Self-Dev"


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


def _allowed_origin_regex() -> str | None:
    raw = str(os.getenv("CORS_ALLOW_ORIGINS", "")).strip()
    if _is_production_mode():
        return None
    if raw == "*" or not raw:
        return _LOCAL_DEV_CORS_ALLOW_ORIGIN_REGEX
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    if "*" in origins:
        return _LOCAL_DEV_CORS_ALLOW_ORIGIN_REGEX
    return None


def _allowed_cors_headers() -> List[str]:
    headers = [
        "Authorization",
        "Content-Type",
        "X-Julia-Connector-Protocol",
        "X-Julia-WS-Protocol",
        RUNTIME_MODE_HEADER_NAME,
        FORGEFORA_SELF_DEV_HEADER_NAME,
    ]
    if not _is_production_mode() and not is_desktop_mode():
        headers.append(DEV_BYPASS_HEADER_NAME)
    return headers


app = FastAPI(
    title="Forge API",
    version="0.1.0",
    description="Production-stack backend wrapper around existing Forge core.",
)


@app.middleware("http")
async def dynamic_mode_middleware(request: Request, call_next):
    if IS_PRODUCTION_DEPLOYMENT:
        mode, forgefora_self_dev = None, False
    else:
        mode, forgefora_self_dev = resolve_runtime_controls(
            request.headers.get(RUNTIME_MODE_HEADER_NAME)
            or request.query_params.get("forge_runtime_mode"),
            request.headers.get(FORGEFORA_SELF_DEV_HEADER_NAME)
            or request.query_params.get("forgefora_self_dev"),
        )
    mode_token = active_runtime_mode.set(mode)
    self_dev_token = active_forgefora_self_dev.set(forgefora_self_dev)

    try:
        # Route gating: if dynamic mode is Publish, block gated cloud routes.
        if mode == "publish":
            gated_prefixes = (
                "/api/auth",
                "/api/account",
                "/api/connectors",
                "/api/tests",
                "/ws/connectors/external",
            )
            path = request.url.path
            if any(path == prefix or path.startswith(prefix + "/") for prefix in gated_prefixes):
                return JSONResponse(status_code=404, content={"detail": "Not Found"})

        return await call_next(request)
    finally:
        active_forgefora_self_dev.reset(self_dev_token)
        active_runtime_mode.reset(mode_token)



@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    started = time.perf_counter()
    request_id = ensure_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = request_id
    route = request.url.path
    status_code = 500
    response = None
    context_token = bind_log_context(
        request_id=request_id,
        http_method=request.method,
        path=request.url.path,
    )
    record_request_start()
    log_event(
        logger,
        "api_request_start",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
    )
    try:
        response = await call_next(request)
        route = route_template(request)
        status_code = int(response.status_code)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
    except Exception:
        route = route_template(request)
        raise
    finally:
        elapsed_seconds = max(0.0, time.perf_counter() - started)
        elapsed_ms = round(elapsed_seconds * 1000, 2)
        record_request_finish(
            method=request.method,
            route=route,
            status_code=status_code,
            duration_seconds=elapsed_seconds,
        )
        log_event(
            logger,
            "api_request_end",
            request_id=request_id,
            method=request.method,
            path=route,
            raw_path=request.url.path,
            status_code=status_code,
            duration_ms=elapsed_ms,
        )
        reset_log_context(context_token)


origins = _allowed_origins()
origin_regex = _allowed_origin_regex()
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=_allowed_cors_headers(),
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 503:
        detail = "Service temporarily unavailable."
    elif exc.status_code >= 500:
        detail = "Internal server error."
    else:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    request_id = str(getattr(request.state, "request_id", "")).strip() or None
    if exc.status_code >= 500 and request_id:
        log_event(
            logger,
            "api_http_exception",
            level=40,
            status_code=exc.status_code,
            detail=detail,
            request_id=request_id,
        )
    else:
        log_event(
            logger,
            "api_http_exception",
            status_code=exc.status_code,
            detail=detail,
            request_id=request_id,
        )
    return JSONResponse(
        status_code=exc.status_code,
        headers={REQUEST_ID_HEADER: request_id} if request_id else None,
        content={
            "detail": detail,
            "request_id": request_id,
            "error": {
                "code": f"http_{exc.status_code}",
                "message": detail,
                "retryable": exc.status_code >= 500,
                "request_id": request_id,
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    detail = "Invalid request payload."
    request_id = str(getattr(request.state, "request_id", "")).strip() or None
    log_event(
        logger,
        "api_validation_error",
        status_code=422,
        error_count=len(exc.errors()),
        request_id=request_id,
    )
    return JSONResponse(
        status_code=422,
        headers={REQUEST_ID_HEADER: request_id} if request_id else None,
        content={
            "detail": detail,
            "request_id": request_id,
            "error": {
                "code": "http_422",
                "message": detail,
                "retryable": False,
                "request_id": request_id,
            },
            "errors": exc.errors(),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    detail = "Internal server error."
    request_id = str(getattr(request.state, "request_id", "")).strip() or None
    capture_exception(exc, request_id=request_id)
    logger.exception("Unhandled API exception")
    return JSONResponse(
        status_code=500,
        headers={REQUEST_ID_HEADER: request_id} if request_id else None,
        content={
            "detail": detail,
            "request_id": request_id,
            "error": {
                "code": "internal_error",
                "message": detail,
                "retryable": True,
                "request_id": request_id,
            },
        },
    )


app.include_router(agent_router)
app.include_router(dev_stack_router)
app.include_router(dev_directory_router)
app.include_router(session_reports_router)
app.include_router(models_router)
app.include_router(nonstop_router)
app.include_router(super_multi_agent_router)
app.include_router(compute_router)
app.include_router(preferences_router)
app.include_router(projects_router)
app.include_router(focuses_router)
app.include_router(drawings_router)
app.include_router(runtime_backbone_router)
app.include_router(opencode_runtime_router)
app.include_router(settings_router)
app.include_router(packages_router)
app.include_router(plugins_legacy_router)
app.include_router(skills_router)
app.include_router(tools_router)
app.include_router(visions_router)
app.include_router(voice_router)
app.include_router(figma_bridge_router)
app.include_router(items_router)
app.include_router(memory_router)
app.add_api_websocket_route("/ws/agent", agent_ws_endpoint)

if not is_desktop_mode():
    app.include_router(auth_router)
    app.include_router(account_router)
    app.include_router(connectors_router)
    app.include_router(tests_router)
    app.add_api_websocket_route(CONNECTOR_WS_PATH, connector_ws_endpoint)


@app.on_event("startup")
def startup_autostart_opencode() -> None:
    if not should_autostart_opencode(is_production=_is_production_mode()):
        log_event(logger, "opencode_autostart_disabled")
        return
    started = ensure_opencode_running(logger=logger)
    log_event(logger, "opencode_autostart_checked", healthy=started)


@app.on_event("startup")
def startup_recover_letter_runs() -> None:
    """Runs whose tools were in flight when Fora stopped get their results
    reported as lost, so Forge can carry on (best effort, background)."""
    try:
        from harness.fora.backend.run_supervisor import start_restart_recovery

        start_restart_recovery()
    except Exception:  # noqa: BLE001 - recovery must never block startup
        logger.warning("letter run recovery failed to start", exc_info=True)


@app.on_event("shutdown")
def shutdown_managed_opencode() -> None:
    stop_managed_opencode(logger=logger)


@app.get("/health")
def health() -> dict:
    return build_liveness_payload()


@app.get("/ready")
def ready() -> JSONResponse:
    status_code, payload = build_health_payload()
    return JSONResponse(status_code=status_code, content=payload)


@app.get("/api/health")
def api_health() -> JSONResponse:
    status_code, payload = build_health_payload()
    return JSONResponse(status_code=status_code, content=payload)


@app.get("/api/monitor")
def api_monitor() -> JSONResponse:
    """App vs system monitor snapshot for the workspace Monitor tab."""
    payload = build_monitor_payload()
    status_code = int(payload.get("http_status") or 200)
    # Always return 200 for monitor UI consumption; overall status is in the body.
    return JSONResponse(status_code=200 if status_code < 500 else status_code, content=payload)


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return metrics_response()
