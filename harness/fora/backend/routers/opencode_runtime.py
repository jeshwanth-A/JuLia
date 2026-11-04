"""Authenticated, user-scoped proxy routes for the embedded OpenCode engine."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
import json
from typing import Any, Dict
from urllib.parse import quote

import requests
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from harness.fora.backend.routers.deps import (
    ErrorHandlingRoute,
    get_current_user,
    is_production_mode,
)
from harness.fora.backend.services.marketplace_account_service import get_user_runtime_scope
from harness.fora.backend.services.opencode_engine_service import (
    ensure_opencode_running,
    is_opencode_healthy,
    opencode_base_url,
    should_autostart_opencode,
)
from system.kernel.logging import get_logger, log_event
from tools.runtime.tool_authority import is_opencode_kernel_primitive_name


router = APIRouter(
    prefix="/api/runtime/opencode",
    tags=["runtime-opencode"],
    route_class=ErrorHandlingRoute,
)
logger = get_logger(__name__)

_REQUEST_HEADER_ALLOWLIST = {
    "accept",
    "content-type",
    "last-event-id",
}
_RESERVED_QUERY_KEYS = {
    "directory",
    "profile_root",
    "profile-root",
    "profileroot",
    "x-opencode-profile-root",
}
_STRIPPED_RESPONSE_HEADERS = {
    "connection",
    "content-encoding",
    "content-length",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


def _current_user_id(current_user: Dict[str, Any]) -> str:
    user_id = str(current_user.get("id", "") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Authenticated user is required.")
    return user_id


def _ensure_engine() -> None:
    if is_opencode_healthy():
        return
    if should_autostart_opencode(is_production=is_production_mode()):
        if ensure_opencode_running(logger=logger):
            return
    raise HTTPException(status_code=503, detail="Forge runtime is unavailable.")


def _engine_error_message(payload: Any, fallback: str) -> str:
    if isinstance(payload, dict):
        for key in ("message", "detail", "data"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        error = payload.get("error")
        if isinstance(error, dict):
            nested = _engine_error_message(error, "")
            if nested:
                return nested
        if isinstance(error, str) and error.strip():
            return error.strip()
    if isinstance(payload, str) and payload.strip():
        return payload.strip()
    return fallback


def _proxy_engine_json(
    method: str,
    path: str,
    *,
    current_user: Dict[str, Any],
    body: Dict[str, Any] | None = None,
    timeout_seconds: float = 30.0,
) -> Any:
    _ensure_engine()
    scope = get_user_runtime_scope(_current_user_id(current_user))
    url = f"{opencode_base_url().rstrip('/')}{path}"
    headers = {
        "x-opencode-profile-root": str(scope.account_root),
    }
    params = {
        "directory": str(scope.working_dir),
    }
    try:
        response = requests.request(
            method,
            url,
            params=params,
            headers=headers,
            json=body,
            timeout=timeout_seconds,
        )
    except requests.Timeout as exc:
        raise HTTPException(status_code=503, detail="Forge runtime timed out.") from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=503, detail="Forge runtime is unavailable.") from exc

    raw = response.text.strip()
    try:
        payload: Any = response.json() if raw else None
    except ValueError:
        payload = raw

    if response.status_code >= 400:
        detail = _engine_error_message(payload, f"Forge runtime request failed ({response.status_code}).")
        log_event(
            logger,
            "opencode_proxy_failed",
            status_code=response.status_code,
            path=path,
        )
        raise HTTPException(
            status_code=400 if response.status_code < 500 else 503,
            detail=detail,
        )
    return payload


def _scoped_proxy_request_parts(
    request: Request,
    current_user: Dict[str, Any],
) -> tuple[list[tuple[str, str]], dict[str, str]]:
    scope = get_user_runtime_scope(_current_user_id(current_user))
    params = [
        (key, value)
        for key, value in request.query_params.multi_items()
        if key.strip().lower() not in _RESERVED_QUERY_KEYS
    ]
    params.append(("directory", str(scope.working_dir)))

    headers = {
        "x-opencode-profile-root": str(scope.account_root),
    }
    for header in _REQUEST_HEADER_ALLOWLIST:
        value = request.headers.get(header)
        if value:
            headers[header] = value
    return params, headers


def _filtered_response_headers(items: Iterable[tuple[str, str]]) -> dict[str, str]:
    return {
        key: value
        for key, value in items
        if key.strip().lower() not in _STRIPPED_RESPONSE_HEADERS
    }


def _media_type(response: requests.Response) -> str | None:
    content_type = str(response.headers.get("content-type", "") or "").strip()
    return content_type or None


def _wants_stream(request: Request, engine_path: str) -> bool:
    accept = str(request.headers.get("accept", "") or "").lower()
    return "text/event-stream" in accept or engine_path.strip("/").startswith("event")


def _is_streaming_response(response: requests.Response) -> bool:
    content_type = str(response.headers.get("content-type", "") or "").lower()
    return "text/event-stream" in content_type


def _is_engine_memory_authority_path(method: str, engine_path: str) -> bool:
    if str(method or "").upper() != "POST":
        return False
    parts = [
        part
        for part in str(engine_path or "").strip("/").lower().split("/")
        if part
    ]
    return len(parts) == 3 and parts[0] == "session" and parts[2] == "summarize"


def _engine_path_parts(engine_path: str) -> list[str]:
    return [
        part
        for part in str(engine_path or "").strip("/").lower().split("/")
        if part
    ]


def _is_engine_tool_catalog_path(method: str, engine_path: str) -> bool:
    if str(method or "").upper() != "GET":
        return False
    parts = _engine_path_parts(engine_path)
    return parts in (["experimental", "tool"], ["experimental", "tool", "ids"])


def _filter_engine_tool_catalog_payload(payload: Any, engine_path: str) -> Any:
    parts = _engine_path_parts(engine_path)
    if parts == ["experimental", "tool", "ids"] and isinstance(payload, list):
        return [
            item
            for item in payload
            if not is_opencode_kernel_primitive_name(str(item))
        ]
    if parts == ["experimental", "tool"] and isinstance(payload, list):
        filtered = []
        for item in payload:
            if not isinstance(item, dict):
                filtered.append(item)
                continue
            tool_id = str(item.get("id") or item.get("name") or "").strip()
            if not is_opencode_kernel_primitive_name(tool_id):
                filtered.append(item)
        return filtered
    return payload


def _filtered_engine_tool_catalog_content(
    method: str,
    engine_path: str,
    content: bytes,
) -> bytes | None:
    if not _is_engine_tool_catalog_path(method, engine_path):
        return None
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    filtered = _filter_engine_tool_catalog_payload(payload, engine_path)
    if filtered == payload:
        return None
    return json.dumps(filtered, separators=(",", ":")).encode("utf-8")


def _stream_response_chunks(response: requests.Response) -> Iterator[bytes]:
    try:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                yield chunk
    finally:
        response.close()


@router.get("/scope")
def get_runtime_scope(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    scope = get_user_runtime_scope(_current_user_id(current_user))
    return {
        "directory": str(scope.working_dir),
    }


@router.get("/health")
def get_runtime_health(_: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, bool]:
    _ensure_engine()
    return {"ok": True}


@router.get("/provider")
def list_providers(current_user: Dict[str, Any] = Depends(get_current_user)) -> Any:
    return _proxy_engine_json("GET", "/provider", current_user=current_user)


@router.get("/provider/auth")
def list_provider_auth_methods(current_user: Dict[str, Any] = Depends(get_current_user)) -> Any:
    return _proxy_engine_json("GET", "/provider/auth", current_user=current_user)


@router.post("/provider/{provider_id}/connect")
def connect_provider(
    provider_id: str,
    body: Dict[str, Any] | None = Body(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Any:
    return _proxy_engine_json(
        "POST",
        f"/provider/{quote(provider_id, safe='')}/connect",
        current_user=current_user,
        body=body or {},
        timeout_seconds=60.0,
    )


@router.post("/provider/{provider_id}/reconnect")
def reconnect_provider(
    provider_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Any:
    return _proxy_engine_json(
        "POST",
        f"/provider/{quote(provider_id, safe='')}/reconnect",
        current_user=current_user,
        timeout_seconds=60.0,
    )


@router.post("/provider/{provider_id}/oauth/authorize")
def authorize_provider_oauth(
    provider_id: str,
    body: Dict[str, Any] | None = Body(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Any:
    return _proxy_engine_json(
        "POST",
        f"/provider/{quote(provider_id, safe='')}/oauth/authorize",
        current_user=current_user,
        body=body or {},
    )


@router.post("/provider/{provider_id}/oauth/callback")
def complete_provider_oauth(
    provider_id: str,
    body: Dict[str, Any] | None = Body(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Any:
    return _proxy_engine_json(
        "POST",
        f"/provider/{quote(provider_id, safe='')}/oauth/callback",
        current_user=current_user,
        body=body or {},
        timeout_seconds=60.0,
    )


@router.post("/auth/{provider_id}/disconnect")
def disconnect_provider(
    provider_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Any:
    return _proxy_engine_json(
        "POST",
        f"/auth/{quote(provider_id, safe='')}/disconnect",
        current_user=current_user,
    )


@router.delete("/auth/{provider_id}")
def remove_provider_credentials(
    provider_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Any:
    return _proxy_engine_json(
        "DELETE",
        f"/auth/{quote(provider_id, safe='')}",
        current_user=current_user,
    )


@router.post("/instance/dispose")
def dispose_instance(current_user: Dict[str, Any] = Depends(get_current_user)) -> Any:
    return _proxy_engine_json("POST", "/instance/dispose", current_user=current_user)


@router.api_route(
    "/{engine_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy_engine_route(
    engine_path: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Response:
    if _is_engine_memory_authority_path(request.method, engine_path):
        raise HTTPException(
            status_code=409,
            detail=(
                "Forge memory compaction is authoritative. Use "
                "/api/memory/compact for prompt-critical memory."
            ),
        )
    await run_in_threadpool(_ensure_engine)
    path = f"/{quote(engine_path.lstrip('/'), safe='/')}"
    url = f"{opencode_base_url().rstrip('/')}{path}"
    body = await request.body()
    params, headers = _scoped_proxy_request_parts(request, current_user)
    should_stream = _wants_stream(request, engine_path)

    try:
        upstream = await run_in_threadpool(
            lambda: requests.request(
                request.method,
                url,
                params=params,
                headers=headers,
                data=body or None,
                stream=should_stream,
                timeout=(5.0, None) if should_stream else 30.0,
            )
        )
    except requests.Timeout as exc:
        raise HTTPException(status_code=503, detail="Forge runtime timed out.") from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=503, detail="Forge runtime is unavailable.") from exc

    headers_out = _filtered_response_headers(upstream.headers.items())
    if should_stream or _is_streaming_response(upstream):
        return StreamingResponse(
            _stream_response_chunks(upstream),
            status_code=upstream.status_code,
            media_type=_media_type(upstream) or "text/event-stream",
            headers=headers_out,
        )

    content = upstream.content
    if upstream.status_code < 400:
        content = (
            _filtered_engine_tool_catalog_content(
                request.method,
                engine_path,
                upstream.content,
            )
            or upstream.content
        )

    return Response(
        content=content,
        status_code=upstream.status_code,
        media_type=_media_type(upstream),
        headers=headers_out,
    )
