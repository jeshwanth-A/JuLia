"""WebSocket endpoint for streaming agent interactions."""

from __future__ import annotations

import asyncio
import os
from typing import Any, Dict
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from urllib.parse import unquote

from harness.fora.backend.config.dynamic_env import (
    IS_PRODUCTION_DEPLOYMENT,
    active_forgefora_self_dev,
    active_runtime_mode,
    resolve_runtime_controls,
)
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.auth_service import (
    DEV_BYPASS_HEADER_NAME,
    DEV_BYPASS_QUERY_PARAM,
    LOCAL_OWNER_USER,
    is_auth_mode_none,
    is_production_mode,
    resolve_dev_bypass_user,
)
from harness.fora.backend.services.container import (
    get_agent_service,
    get_auth_service,
    get_model_service,
    get_project_service,
)
from system.kernel.logging import (
    REQUEST_ID_HEADER,
    bind_log_context,
    ensure_request_id,
    get_logger,
    log_event,
)
from system.kernel.query_scope import resolve_query_scopes


SUPPORTED_PROTOCOL_VERSIONS = {"1.0", "1.1"}
DEFAULT_PROTOCOL_VERSION = "1.1"
RUNTIME_MODE_HEADER_NAME = "X-Forge-Runtime-Mode"
FORGEFORA_SELF_DEV_HEADER_NAME = "X-Forgefora-Self-Dev"
WS_IDLE_TIMEOUT_SECONDS = max(
    15, int(str(os.getenv("JULIA_WS_IDLE_TIMEOUT_SECONDS", "120")).strip() or 120)
)
logger = get_logger(__name__)


def _canonical_public_steps(output: dict[str, object]) -> list[object]:
    public_steps = output.get("public_steps")
    if isinstance(public_steps, list):
        return list(public_steps)
    compat_steps = output.get("steps")
    if isinstance(compat_steps, list):
        return list(compat_steps)
    return []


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
        log_event(logger, "ws_query_token_rejected")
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
        ).strip()
    )


def _runtime_controls_from_websocket(websocket: WebSocket) -> tuple[str | None, bool]:
    if IS_PRODUCTION_DEPLOYMENT:
        return None, False
    return resolve_runtime_controls(
        websocket.headers.get(RUNTIME_MODE_HEADER_NAME)
        or websocket.query_params.get("forge_runtime_mode"),
        websocket.headers.get(FORGEFORA_SELF_DEV_HEADER_NAME)
        or websocket.query_params.get("forgefora_self_dev"),
    )


async def _send_event(
    websocket: WebSocket,
    *,
    protocol: str,
    event_type: str,
    **payload,
) -> None:
    await websocket.send_json({"protocol": protocol, "type": event_type, **payload})


async def agent_ws_endpoint(websocket: WebSocket) -> None:
    request_id = ensure_request_id(
        websocket.headers.get(REQUEST_ID_HEADER)
        or str(websocket.query_params.get("request_id") or "").strip()
    )
    bind_log_context(
        request_id=request_id,
        transport="websocket",
        path=websocket.url.path,
    )
    protocol = str(
        websocket.query_params.get("protocol")
        or websocket.headers.get("x-julia-ws-protocol")
        or DEFAULT_PROTOCOL_VERSION
    ).strip()
    if protocol not in SUPPORTED_PROTOCOL_VERSIONS:
        log_event(
            logger, "ws_protocol_rejected", protocol=protocol, request_id=request_id
        )
        await websocket.close(code=4400)
        return

    runtime_mode, forgefora_self_dev = _runtime_controls_from_websocket(websocket)
    mode_token = active_runtime_mode.set(runtime_mode)
    self_dev_token = active_forgefora_self_dev.set(forgefora_self_dev)
    try:
        authorization = _resolve_authorization(websocket)
        auth_service = get_auth_service()
        dev_bypass_user = _resolve_dev_bypass(websocket)
        current_user = dev_bypass_user
        try:
            if current_user is None:
                current_user = (
                    dict(LOCAL_OWNER_USER)
                    if is_auth_mode_none()
                    else auth_service.current_user(authorization)
                )
        except PermissionError:
            if dev_bypass_user is None:
                log_event(logger, "ws_auth_rejected", request_id=request_id)
                await websocket.close(code=4401)
                return
            current_user = dev_bypass_user

        await websocket.accept()
        log_event(logger, "ws_connected", protocol=protocol, request_id=request_id)
        agent_service: Any | None = None
        model_service: Any | None = None
        project_service: Any | None = None
        last_mesh_revision = -1

        # Dedicated reader so cancel/ping can arrive while a query is running.
        incoming: asyncio.Queue[Any] = asyncio.Queue()
        reader_stop = asyncio.Event()

        async def _reader() -> None:
            while not reader_stop.is_set():
                try:
                    data = await asyncio.wait_for(
                        websocket.receive_json(), timeout=WS_IDLE_TIMEOUT_SECONDS
                    )
                except asyncio.TimeoutError:
                    await incoming.put({"__control__": "idle_timeout"})
                    return
                except WebSocketDisconnect:
                    await incoming.put({"__control__": "disconnect"})
                    return
                except Exception:
                    await incoming.put({"__control__": "invalid_payload"})
                    continue
                await incoming.put(data)

        reader_task = asyncio.create_task(_reader())

        async def _stop_hierarchy_run(
            *,
            user_id: str,
            hierarchy_run_id: str,
            hierarchy_mode: str,
        ) -> None:
            run_id = str(hierarchy_run_id or "").strip()
            if not run_id or not user_id or agent_service is None:
                return
            mode = str(hierarchy_mode or "").strip().lower()
            candidates: list[Any] = []
            if mode in {"god", "super_multi_agent", "super_agent"}:
                candidates.append(getattr(agent_service, "_super_multi_agent_service", None))
                candidates.append(getattr(agent_service, "_multi_agent_service", None))
            else:
                candidates.append(getattr(agent_service, "_multi_agent_service", None))
                candidates.append(getattr(agent_service, "_super_multi_agent_service", None))
            for stopper in candidates:
                if stopper is None:
                    continue
                try:
                    if hasattr(stopper, "stop_graph"):
                        await run_in_threadpool(stopper.stop_graph, user_id, run_id)
                        return
                    if hasattr(stopper, "stop"):
                        await run_in_threadpool(stopper.stop, user_id, run_id)
                        return
                    hierarchy = getattr(stopper, "_hierarchy", None)
                    if hierarchy is not None and hasattr(hierarchy, "stop"):
                        await run_in_threadpool(hierarchy.stop, user_id, run_id)
                        return
                except Exception:
                    continue
            log_event(
                logger,
                "ws_hierarchy_stop_failed",
                hierarchy_run_id=run_id,
            )

        try:
            while True:
                payload = await incoming.get()
                if not isinstance(payload, dict):
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="error",
                        message="Invalid payload. Expected JSON object.",
                    )
                    continue

                control = str(payload.get("__control__") or "").strip()
                if control == "idle_timeout":
                    log_event(
                        logger, "ws_idle_timeout", timeout_seconds=WS_IDLE_TIMEOUT_SECONDS
                    )
                    await websocket.close(code=1001)
                    break
                if control == "disconnect":
                    log_event(logger, "ws_disconnected")
                    break
                if control == "invalid_payload":
                    log_event(logger, "ws_payload_invalid")
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="error",
                        message="Invalid payload. Expected JSON object.",
                    )
                    continue

                message_type = str(payload.get("type", "query")).strip().lower()
                request_id = str(payload.get("request_id") or "").strip()
                request_event: dict[str, str] = (
                    {"request_id": request_id} if request_id else {}
                )

                if message_type == "ping":
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="pong",
                        timestamp=payload.get("timestamp"),
                    )
                    continue

                if message_type in {"cancel", "abort", "stop"}:
                    # No in-flight query in this sequential path — client-side
                    # cancel is still honored; late responses are ignored by id.
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="status",
                        text="Nothing to cancel.",
                        **request_event,
                    )
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="response",
                        output={
                            "response": "Generation stopped.",
                            "public_text": "Generation stopped.",
                            "status": "cancelled",
                            "cancelled": True,
                        },
                        **request_event,
                    )
                    continue

                if message_type == "reset":
                    if agent_service is None:
                        agent_service = get_agent_service()
                    reset = agent_service.reset()
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="status",
                        text="Agent reset.",
                    )
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="response",
                        output=reset,
                    )
                    continue

                if message_type != "query":
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="error",
                        message=f"Unsupported message type: {message_type}",
                        **request_event,
                    )
                    continue

                text = str(payload.get("text", "")).strip()
                context_raw = payload.get("context")
                parts_candidate = payload.get("parts") or (context_raw if isinstance(context_raw, dict) else {}).get("parts")
                if not text:
                    if isinstance(parts_candidate, list) and len(parts_candidate) > 0:
                        text = "Voice audio query"
                    else:
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="error",
                            message="Query text is required.",
                            **request_event,
                        )
                        continue

                context = payload.get("context")
                if not isinstance(context, dict):
                    context = {}
                session_overrides = context.get("session_overrides")
                if not isinstance(session_overrides, dict):
                    session_overrides = {}
                context = {
                    **context,
                    "user_id": str((current_user or {}).get("id", "") or ""),
                    "project_id": str(
                        payload.get("project_id", "")
                        or context.get("project_id", "")
                        or ""
                    ),
                    "session_id": str(
                        payload.get("session_id")
                        or payload.get("conversation_id")
                        or payload.get("project_id")
                        or context.get("session_id", "")
                        or ""
                    ),
                    "context_type": str(
                        payload.get("context_type")
                        or context.get("context_type", "coding")
                        or "coding"
                    ),
                    "session_overrides": session_overrides,
                }
                memory_scope, access_scope = resolve_query_scopes(
                    memory_scope=payload.get("memory_scope"),
                    access_scope=payload.get("access_scope"),
                    context=context,
                    session_overrides=session_overrides,
                )
                context["memory_scope"] = memory_scope
                context["access_scope"] = access_scope
                context["persist_session_exchange"] = True
                session_overrides["memory_scope"] = memory_scope
                session_overrides["access_scope"] = access_scope
                raw_parts = payload.get("parts") or (context if isinstance(context, dict) else {}).get("parts")
                if isinstance(raw_parts, list) and raw_parts:
                    context["attachment_parts"] = [
                        dict(part) for part in raw_parts if isinstance(part, dict)
                    ]
                project_id = str(context.get("project_id") or "").strip()
                user_id = str((current_user or {}).get("id", "") or "").strip()
                if project_id:
                    if project_service is None:
                        project_service = get_project_service()
                    try:
                        project_service.get_project(user_id, project_id)
                    except KeyError as exc:
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="error",
                            message=f"Project scope is unavailable: {exc}",
                            **request_event,
                        )
                        continue
                    except ValueError as exc:
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="error",
                            message=f"Project scope is invalid: {exc}",
                            **request_event,
                        )
                        continue
                    except RuntimeError as exc:
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="error",
                            message=f"Project scope could not be verified: {exc}",
                            **request_event,
                        )
                        continue

                await _send_event(
                    websocket,
                    protocol=protocol,
                    event_type="status",
                    text="Analyzing request...",
                    **request_event,
                )
                cancelled = False
                hierarchy_run_id = ""
                hierarchy_mode = str(
                    context.get("taskation_mode")
                    or context.get("hierarchy_mode")
                    or ""
                ).strip()
                try:
                    log_event(logger, "ws_query_start", text_length=len(text))
                    if agent_service is None:
                        agent_service = get_agent_service()

                    # Live hierarchy event-loop: stream run snapshots while the
                    # blocking query runs on a worker thread. Incoming WS messages
                    # (cancel/ping) are drained concurrently via the reader queue.
                    loop = asyncio.get_running_loop()
                    progress_queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()

                    def _on_hierarchy_progress(snapshot: Dict[str, Any]) -> None:
                        try:
                            loop.call_soon_threadsafe(progress_queue.put_nowait, snapshot)
                        except Exception:
                            pass

                    context["hierarchy_progress_callback"] = _on_hierarchy_progress
                    query_task = asyncio.create_task(
                        run_in_threadpool(agent_service.query, text, context)
                    )
                    last_status_beat = asyncio.get_running_loop().time()

                    async def _emit_progress(snapshot: Dict[str, Any]) -> None:
                        nonlocal hierarchy_run_id, hierarchy_mode
                        run_id = str(
                            snapshot.get("run_id")
                            or snapshot.get("hierarchy_run_id")
                            or ""
                        ).strip()
                        if run_id:
                            hierarchy_run_id = run_id
                        mode = str(
                            snapshot.get("mode")
                            or snapshot.get("hierarchy_mode")
                            or hierarchy_mode
                            or ""
                        ).strip()
                        if mode:
                            hierarchy_mode = mode
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="hierarchy_progress",
                            hierarchy_run=snapshot,
                            **request_event,
                        )
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="status",
                            text=(
                                f"Hierarchy · {snapshot.get('status') or 'running'} · "
                                f"{len(snapshot.get('nodes') or [])} nodes"
                            ),
                            **request_event,
                        )

                    while not query_task.done():
                        now = asyncio.get_running_loop().time()
                        if now - last_status_beat >= 5:
                            last_status_beat = now
                            await _send_event(
                                websocket,
                                protocol=protocol,
                                event_type="status",
                                text="Working — the tree is still running...",
                                **request_event,
                            )
                        # Prefer progress; also wake for cancel/ping from reader.
                        # CRITICAL: never cancel query_task from the waiter cleanup —
                        # only cancel the short-lived progress/incoming pollers.
                        progress_waiter = asyncio.create_task(
                            asyncio.wait_for(progress_queue.get(), timeout=0.2)
                        )
                        incoming_waiter = asyncio.create_task(
                            asyncio.wait_for(incoming.get(), timeout=0.2)
                        )
                        done, pending = await asyncio.wait(
                            {query_task, progress_waiter, incoming_waiter},
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        for waiter in pending:
                            if waiter is query_task:
                                continue
                            waiter.cancel()
                            try:
                                await waiter
                            except (asyncio.CancelledError, Exception):
                                pass

                        if progress_waiter in done:
                            try:
                                snapshot = progress_waiter.result()
                            except (asyncio.TimeoutError, asyncio.CancelledError):
                                snapshot = None
                            except Exception:
                                snapshot = None
                            if isinstance(snapshot, dict) and snapshot:
                                last_status_beat = asyncio.get_running_loop().time()
                                await _emit_progress(snapshot)

                        if incoming_waiter in done:
                            try:
                                inbound = incoming_waiter.result()
                            except (asyncio.TimeoutError, asyncio.CancelledError):
                                inbound = None
                            except Exception:
                                inbound = None
                            if isinstance(inbound, dict):
                                control = str(inbound.get("__control__") or "").strip()
                                if control == "idle_timeout":
                                    if not query_task.done():
                                        # A long letter pulse is not idle. Do not
                                        # cancel god/parent trees mid-complete.
                                        continue
                                    cancelled = True
                                    query_task.cancel()
                                    log_event(
                                        logger,
                                        "ws_idle_timeout",
                                        timeout_seconds=WS_IDLE_TIMEOUT_SECONDS,
                                    )
                                    await websocket.close(code=1001)
                                    reader_stop.set()
                                    return
                                if control == "disconnect":
                                    cancelled = True
                                    query_task.cancel()
                                    log_event(logger, "ws_disconnected")
                                    reader_stop.set()
                                    return
                                if control == "invalid_payload":
                                    continue
                                inbound_type = str(
                                    inbound.get("type", "")
                                ).strip().lower()
                                if inbound_type == "ping":
                                    await _send_event(
                                        websocket,
                                        protocol=protocol,
                                        event_type="pong",
                                        timestamp=inbound.get("timestamp"),
                                    )
                                elif inbound_type in {"cancel", "abort", "stop"}:
                                    cancel_request_id = str(
                                        inbound.get("request_id") or ""
                                    ).strip()
                                    if (
                                        cancel_request_id
                                        and request_id
                                        and cancel_request_id != request_id
                                    ):
                                        # Cancel targeted a different request — requeue.
                                        await incoming.put(inbound)
                                    else:
                                        cancelled = True
                                        log_event(
                                            logger,
                                            "ws_query_cancel",
                                            request_id=request_id or None,
                                        )
                                        await _stop_hierarchy_run(
                                            user_id=user_id,
                                            hierarchy_run_id=hierarchy_run_id,
                                            hierarchy_mode=hierarchy_mode,
                                        )
                                        query_task.cancel()
                                        break
                                else:
                                    # Queue next query/command until current ends/cancels.
                                    await incoming.put(inbound)

                    # Drain any final snapshots emitted just before completion.
                    while True:
                        try:
                            snapshot = progress_queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                        if isinstance(snapshot, dict) and snapshot and not cancelled:
                            await _emit_progress(snapshot)

                    if cancelled:
                        # Best-effort: detach from the worker result. The thread may
                        # still finish, but we free the socket for a new task now.
                        if not query_task.done():
                            query_task.cancel()
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="status",
                            text="Generation stopped.",
                            **request_event,
                        )
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="response",
                            output={
                                "response": "Generation stopped.",
                                "public_text": "Generation stopped.",
                                "status": "cancelled",
                                "cancelled": True,
                            },
                            **request_event,
                        )
                        log_event(logger, "ws_query_cancelled", request_id=request_id or None)
                        continue

                    try:
                        output = await query_task
                    except asyncio.CancelledError:
                        await _send_event(
                            websocket,
                            protocol=protocol,
                            event_type="response",
                            output={
                                "response": "Generation stopped.",
                                "public_text": "Generation stopped.",
                                "status": "cancelled",
                                "cancelled": True,
                            },
                            **request_event,
                        )
                        continue
                except Exception as exc:
                    logger.exception("WebSocket query failed")
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="error",
                        message=str(exc),
                        **request_event,
                    )
                    continue

                streamed_steps = _canonical_public_steps(output)
                for step in streamed_steps:
                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="step",
                        step=step,
                        **request_event,
                    )

                runtime = get_runtime(
                    user_id=user_id or None,
                    project_id=project_id or None,
                )
                if runtime.model_revision != last_mesh_revision:
                    mesh_payload: Dict[str, Any] = {
                        "vertices": [],
                        "normals": [],
                        "faces": [],
                    }
                    try:
                        if model_service is None:
                            model_service = get_model_service()
                        mesh_payload = await run_in_threadpool(
                            model_service.get_mesh, runtime.active_model_id
                        )
                    except Exception:
                        mesh_payload = {"vertices": [], "normals": [], "faces": []}

                    await _send_event(
                        websocket,
                        protocol=protocol,
                        event_type="mesh_update",
                        mesh=mesh_payload,
                    )
                    last_mesh_revision = runtime.model_revision
                await _send_event(
                    websocket,
                    protocol=protocol,
                    event_type="response",
                    output=output,
                    **request_event,
                )
                log_event(logger, "ws_query_complete", steps=len(streamed_steps))
        finally:
            reader_stop.set()
            if not reader_task.done():
                reader_task.cancel()
                try:
                    await reader_task
                except (asyncio.CancelledError, Exception):
                    pass
    finally:
        active_forgefora_self_dev.reset(self_dev_token)
        active_runtime_mode.reset(mode_token)
