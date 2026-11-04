"""WebSocket endpoint for the Forge external connector protocol."""

from __future__ import annotations

import asyncio
import os
from typing import Any, Dict
from urllib.parse import unquote

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from harness.fora.backend.services.auth_service import (
    DEV_BYPASS_HEADER_NAME,
    DEV_BYPASS_QUERY_PARAM,
    is_production_mode,
    resolve_dev_bypass_user,
)
from harness.fora.backend.services.connector_service import (
    CONNECTOR_ID,
    CONNECTOR_INVOKE_PATH,
    CONNECTOR_MANIFEST_PATH,
    CONNECTOR_PROTOCOL_ID,
)
from harness.fora.backend.services.container import get_auth_service, get_connector_service
from system.kernel.logging import (
    REQUEST_ID_HEADER,
    bind_log_context,
    ensure_request_id,
    get_logger,
    log_event,
)

WS_IDLE_TIMEOUT_SECONDS = max(
    15,
    int(
        str(os.getenv("JULIA_CONNECTOR_WS_IDLE_TIMEOUT_SECONDS", "120")).strip() or 120
    ),
)
logger = get_logger(__name__)


def _token_from_cookie_header(raw_cookie_header: str | None) -> str:
    cookie_header = str(raw_cookie_header or "").strip()
    if not cookie_header:
        return ""
    for pair in cookie_header.split(";"):
        item = pair.strip()
        if not item:
            continue
        name, *rest = item.split("=")
        if name.strip() != "julia_access_token" or not rest:
            continue
        return unquote("=".join(rest).strip())
    return ""


def _resolve_authorization(websocket: WebSocket) -> str | None:
    authorization = websocket.headers.get("authorization")
    if authorization:
        return authorization

    cookie_token = _token_from_cookie_header(websocket.headers.get("cookie"))
    if cookie_token:
        return f"Bearer {cookie_token}"

    query_token = str(
        websocket.query_params.get("token")
        or websocket.query_params.get("access_token")
        or ""
    ).strip()
    if not query_token:
        return None
    if is_production_mode():
        log_event(logger, "connector_ws_query_token_rejected")
        return None
    return f"Bearer {query_token}"


def _resolve_dev_bypass(websocket: WebSocket) -> dict[str, object] | None:
    if is_production_mode():
        return None
    return resolve_dev_bypass_user(
        str(
            websocket.query_params.get(DEV_BYPASS_QUERY_PARAM)
            or websocket.headers.get(DEV_BYPASS_HEADER_NAME)
            or ""
        ).strip(),
        client_host=getattr(websocket.client, "host", None),
        check_client=True,
    )


def _error_payload(exc: Exception) -> Dict[str, Any]:
    if isinstance(exc, KeyError):
        return {
            "code": "not_found",
            "message": str(exc),
            "retryable": False,
        }
    if isinstance(exc, PermissionError):
        return {
            "code": "forbidden",
            "message": str(exc),
            "retryable": False,
        }
    if isinstance(exc, ValueError):
        return {
            "code": "bad_request",
            "message": str(exc),
            "retryable": False,
        }
    if isinstance(exc, RuntimeError):
        return {
            "code": "runtime_error",
            "message": str(exc),
            "retryable": True,
        }
    return {
        "code": "internal_error",
        "message": "Internal connector error.",
        "retryable": True,
    }


async def _send_event(
    websocket: WebSocket,
    *,
    protocol: str,
    event_type: str,
    **payload: Any,
) -> None:
    await websocket.send_json({"protocol": protocol, "type": event_type, **payload})


async def connector_ws_endpoint(websocket: WebSocket) -> None:
    connection_request_id = ensure_request_id(
        websocket.headers.get(REQUEST_ID_HEADER)
        or str(websocket.query_params.get("request_id") or "").strip()
    )
    bind_log_context(
        request_id=connection_request_id,
        transport="websocket",
        path=websocket.url.path,
    )
    protocol = str(
        websocket.query_params.get("protocol")
        or websocket.headers.get("x-julia-connector-protocol")
        or CONNECTOR_PROTOCOL_ID
    ).strip()
    if protocol != CONNECTOR_PROTOCOL_ID:
        log_event(
            logger,
            "connector_ws_protocol_rejected",
            protocol=protocol,
            request_id=connection_request_id,
        )
        await websocket.close(code=4400)
        return

    authorization = _resolve_authorization(websocket)

    auth_service = get_auth_service()
    dev_bypass_user = _resolve_dev_bypass(websocket)
    current_user: Dict[str, Any]
    try:
        current_user = auth_service.current_user(authorization)
    except PermissionError:
        if dev_bypass_user is None:
            log_event(logger, "connector_ws_auth_rejected", request_id=connection_request_id)
            await websocket.close(code=4401)
            return
        current_user = dev_bypass_user

    await websocket.accept()
    await _send_event(
        websocket,
        protocol=protocol,
        event_type="ready",
        connector_id=CONNECTOR_ID,
        manifest_endpoint=CONNECTOR_MANIFEST_PATH,
        invoke_endpoint=CONNECTOR_INVOKE_PATH,
    )
    log_event(
        logger,
        "connector_ws_connected",
        protocol=protocol,
        request_id=connection_request_id,
    )
    connector_service = get_connector_service()

    while True:
        try:
            payload = await asyncio.wait_for(
                websocket.receive_json(), timeout=WS_IDLE_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            log_event(
                logger,
                "connector_ws_idle_timeout",
                timeout_seconds=WS_IDLE_TIMEOUT_SECONDS,
            )
            await websocket.close(code=1001)
            break
        except WebSocketDisconnect:
            log_event(logger, "connector_ws_disconnected")
            break
        except Exception:
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="error",
                error={
                    "code": "bad_request",
                    "message": "Invalid payload. Expected JSON object.",
                    "retryable": False,
                },
            )
            continue

        if not isinstance(payload, dict):
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="error",
                error={
                    "code": "bad_request",
                    "message": "Invalid payload. Expected JSON object.",
                    "retryable": False,
                },
            )
            continue

        request_id = str(payload.get("request_id", "") or payload.get("id", "")).strip()
        message_type = str(payload.get("type", "invoke")).strip().lower()

        if message_type == "ping":
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="pong",
                request_id=request_id or None,
                timestamp=payload.get("timestamp"),
            )
            continue

        if message_type in {"manifest", "discover"}:
            manifest = await run_in_threadpool(connector_service.get_manifest)
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="manifest",
                request_id=request_id or None,
                manifest=manifest,
            )
            continue

        if message_type != "invoke":
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="error",
                request_id=request_id or None,
                error={
                    "code": "bad_request",
                    "message": f"Unsupported message type: {message_type}",
                    "retryable": False,
                },
            )
            continue

        operation = str(payload.get("operation", "")).strip()
        if not operation:
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="error",
                request_id=request_id or None,
                error={
                    "code": "bad_request",
                    "message": "operation is required.",
                    "retryable": False,
                },
            )
            continue

        raw_operation_payload = payload.get("payload")
        if raw_operation_payload is None:
            operation_payload = {}
        elif isinstance(raw_operation_payload, dict):
            operation_payload = raw_operation_payload
        else:
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="error",
                request_id=request_id or None,
                operation=operation,
                error={
                    "code": "bad_request",
                    "message": "payload must be an object.",
                    "retryable": False,
                },
            )
            continue

        try:
            result = await run_in_threadpool(
                connector_service.invoke,
                operation,
                operation_payload,
                current_user=current_user,
            )
        except Exception as exc:
            logger.exception("Connector WebSocket invocation failed")
            await _send_event(
                websocket,
                protocol=protocol,
                event_type="error",
                request_id=request_id or None,
                operation=operation,
                error=_error_payload(exc),
            )
            continue

        await _send_event(
            websocket,
            protocol=protocol,
            event_type="result",
            request_id=request_id or None,
            operation=operation,
            result=result,
        )
