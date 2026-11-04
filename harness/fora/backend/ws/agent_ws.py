"""WebSocket endpoint for streaming agent interactions."""

from __future__ import annotations

import asyncio
import os
import threading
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
        ).strip(),
        client_host=getattr(websocket.client, "host", None),
        check_client=True,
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
    lock: asyncio.Lock,
    *,
    protocol: str,
    event_type: str,
    **payload,
) -> None:
    async with lock:
        try:
            await websocket.send_json({"protocol": protocol, "type": event_type, **payload})
        except Exception:
            pass


class _ActiveWsQuery:
    def __init__(
        self,
        *,
        request_id: str,
        scope_key: str,
        context: Dict[str, Any],
        hierarchy_mode: str = "",
    ):
        self.request_id = request_id
        self.scope_key = scope_key
        self.context = context
        self.hierarchy_run_id = ""
        self.hierarchy_mode = hierarchy_mode
        # Stop must reach the worker thread: cancelling the asyncio task
        # alone leaves `exchange` running tools and posting to the agent.
        self.cancel_event = threading.Event()
        # Set once the agent was told to abort this query's tree.
        self.aborted = False
        # Set when the letter exchange returns; after that a follow-up can
        # no longer ride n0's train (nobody would pulse it).
        self.exchange_done = threading.Event()
        context["cancel_event"] = self.cancel_event
        context["letter_exchange_done"] = self.exchange_done
        self.progress_queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None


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

        send_lock = asyncio.Lock()
        active_queries_by_id: dict[str, _ActiveWsQuery] = {}
        active_queries_by_scope: dict[str, _ActiveWsQuery] = {}

        # Dedicated reader so cancel/ping can arrive while queries are running.
        incoming: asyncio.Queue[Any] = asyncio.Queue()
        reader_stop = asyncio.Event()

        async def _reader() -> None:
            while not reader_stop.is_set():
                try:
                    data = await asyncio.wait_for(
                        websocket.receive_json(), timeout=WS_IDLE_TIMEOUT_SECONDS
                    )
                except asyncio.TimeoutError:
                    if active_queries_by_id:
                        continue
                    await incoming.put({"__control__": "idle_timeout"})
                    return
                except WebSocketDisconnect:
                    await incoming.put({"__control__": "disconnect"})
                    return
                except RuntimeError:
                    # Starlette raises this once the socket is gone (a failed
                    # send marks it disconnected). It fails before awaiting, so
                    # treating it as a bad payload spun this loop forever and
                    # the disconnect (and the abort) never happened.
                    await incoming.put({"__control__": "disconnect"})
                    return
                except Exception:
                    await incoming.put({"__control__": "invalid_payload"})
                    continue
                await incoming.put(data)

        reader_task = asyncio.create_task(_reader())

        async def _abort_letter_run(query: _ActiveWsQuery) -> None:
            """Stop the letter tree for real: worker thread + agent tree."""
            nonlocal agent_service
            query.cancel_event.set()
            if query.aborted:
                return
            query.aborted = True
            run_id = str(query.hierarchy_run_id or "").strip()
            if not run_id:
                # Named by Fora before the first pulse, so a tree whose first
                # ask has not come back yet can still be stopped.
                run_id = str(query.context.get("letter_runtime_id") or "").strip()
            if not run_id:
                try:
                    from harness.fora.session_runtime import load_session_runtime

                    run_id = str(
                        (
                            load_session_runtime(
                                str(query.context.get("project_id") or ""),
                                str(query.context.get("session_id") or ""),
                            )
                            or {}
                        ).get("runtime_id")
                        or ""
                    ).strip()
                except Exception:
                    run_id = ""
            if not run_id:
                return
            if agent_service is None:
                agent_service = get_agent_service()
            abort = getattr(agent_service, "abort_letter_run", None)
            if not callable(abort):
                return
            try:
                await run_in_threadpool(abort, run_id, query.context)
            except Exception:
                log_event(logger, "ws_letter_abort_failed", runtime_id=run_id)

        async def _execute_after(
            previous: asyncio.Task[Any],
            active_query: _ActiveWsQuery,
            text: str,
            user_id: str,
            project_id: str,
        ) -> None:
            """Run a follow-up as the next turn once the current one ends."""
            try:
                await asyncio.wait({previous})
            except asyncio.CancelledError:
                # Stopped before it started: answer it and clear its slot,
                # or the UI waits on this request forever.
                active_queries_by_id.pop(active_query.request_id, None)
                if active_queries_by_scope.get(active_query.scope_key) is active_query:
                    active_queries_by_scope.pop(active_query.scope_key, None)
                req_event = (
                    {"request_id": active_query.request_id} if active_query.request_id else {}
                )
                try:
                    await _send_event(
                        websocket,
                        send_lock,
                        protocol=protocol,
                        event_type="response",
                        output={
                            "response": "Generation stopped.",
                            "public_text": "Generation stopped.",
                            "status": "cancelled",
                            "cancelled": True,
                        },
                        **req_event,
                    )
                except Exception:
                    pass
                raise
            await _execute_query(active_query, text, user_id, project_id)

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

        async def _execute_query(
            active_query: _ActiveWsQuery,
            text: str,
            user_id: str,
            project_id: str,
        ) -> None:
            nonlocal last_mesh_revision, agent_service, model_service
            req_event = (
                {"request_id": active_query.request_id} if active_query.request_id else {}
            )
            await _send_event(
                websocket,
                send_lock,
                protocol=protocol,
                event_type="status",
                text="Analyzing request...",
                **req_event,
            )
            query_context = active_query.context
            loop = asyncio.get_running_loop()

            def _on_hierarchy_progress(snapshot: Dict[str, Any]) -> None:
                try:
                    loop.call_soon_threadsafe(
                        active_query.progress_queue.put_nowait, snapshot
                    )
                except Exception:
                    pass

            query_context["hierarchy_progress_callback"] = _on_hierarchy_progress
            if agent_service is None:
                agent_service = get_agent_service()

            log_event(logger, "ws_query_start", text_length=len(text))
            query_task = asyncio.create_task(
                run_in_threadpool(agent_service.query, text, query_context)
            )
            last_status_beat = loop.time()

            async def _emit_progress(snapshot: Dict[str, Any]) -> None:
                run_id = str(
                    snapshot.get("run_id")
                    or snapshot.get("hierarchy_run_id")
                    or ""
                ).strip()
                if run_id:
                    active_query.hierarchy_run_id = run_id
                mode = str(
                    snapshot.get("mode")
                    or snapshot.get("hierarchy_mode")
                    or active_query.hierarchy_mode
                    or ""
                ).strip()
                if mode:
                    active_query.hierarchy_mode = mode
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="hierarchy_progress",
                    hierarchy_run=snapshot,
                    **req_event,
                )
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="status",
                    text=(
                        f"Hierarchy · {snapshot.get('status') or 'running'} · "
                        f"{len(snapshot.get('nodes') or [])} nodes"
                    ),
                    **req_event,
                )

            try:
                while not query_task.done():
                    now = loop.time()
                    if now - last_status_beat >= 5:
                        last_status_beat = now
                        await _send_event(
                            websocket,
                            send_lock,
                            protocol=protocol,
                            event_type="status",
                            text="Working — the tree is still running...",
                            **req_event,
                        )
                    try:
                        snapshot = await asyncio.wait_for(
                            active_query.progress_queue.get(), timeout=0.2
                        )
                    except asyncio.TimeoutError:
                        snapshot = None
                    if isinstance(snapshot, dict) and snapshot:
                        await _emit_progress(snapshot)

                while True:
                    try:
                        snapshot = active_query.progress_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                    if isinstance(snapshot, dict) and snapshot:
                        await _emit_progress(snapshot)

                output = await query_task
            except asyncio.CancelledError:
                if not query_task.done():
                    query_task.cancel()
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="status",
                    text="Generation stopped.",
                    **req_event,
                )
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="response",
                    output={
                        "response": "Generation stopped.",
                        "public_text": "Generation stopped.",
                        "status": "cancelled",
                        "cancelled": True,
                    },
                    **req_event,
                )
                log_event(logger, "ws_query_cancelled", request_id=active_query.request_id or None)
                return
            except Exception as exc:
                logger.exception("WebSocket query failed")
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="error",
                    message=str(exc),
                    **req_event,
                )
                return
            finally:
                active_queries_by_id.pop(active_query.request_id, None)
                if active_queries_by_scope.get(active_query.scope_key) is active_query:
                    active_queries_by_scope.pop(active_query.scope_key, None)

            streamed_steps = _canonical_public_steps(output)
            for step in streamed_steps:
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="step",
                    step=step,
                    **req_event,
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
                    send_lock,
                    protocol=protocol,
                    event_type="mesh_update",
                    mesh=mesh_payload,
                )
                last_mesh_revision = runtime.model_revision

            await _send_event(
                websocket,
                send_lock,
                protocol=protocol,
                event_type="response",
                output=output,
                **req_event,
            )
            log_event(logger, "ws_query_complete", steps=len(streamed_steps))

        try:
            while True:
                payload = await incoming.get()
                if not isinstance(payload, dict):
                    await _send_event(
                        websocket,
                        send_lock,
                        protocol=protocol,
                        event_type="error",
                        message="Invalid payload. Expected JSON object.",
                    )
                    continue

                control = str(payload.get("__control__") or "").strip()
                if control == "idle_timeout":
                    if len(active_queries_by_id) > 0:
                        continue
                    log_event(
                        logger, "ws_idle_timeout", timeout_seconds=WS_IDLE_TIMEOUT_SECONDS
                    )
                    await websocket.close(code=1001)
                    break
                if control == "disconnect":
                    log_event(logger, "ws_disconnected")
                    for q in list(active_queries_by_id.values()):
                        if q.task and not q.task.done():
                            await _abort_letter_run(q)
                            await _stop_hierarchy_run(
                                user_id=user_id if "user_id" in locals() else "",
                                hierarchy_run_id=q.hierarchy_run_id,
                                hierarchy_mode=q.hierarchy_mode,
                            )
                            q.task.cancel()
                    break
                if control == "invalid_payload":
                    log_event(logger, "ws_payload_invalid")
                    await _send_event(
                        websocket,
                        send_lock,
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
                        send_lock,
                        protocol=protocol,
                        event_type="pong",
                        timestamp=payload.get("timestamp"),
                    )
                    continue

                if message_type in {"cancel", "abort", "stop"}:
                    target = active_queries_by_id.get(request_id) if request_id else None
                    if target and target.task and not target.task.done():
                        log_event(
                            logger,
                            "ws_query_cancel",
                            request_id=request_id or None,
                        )
                        await _abort_letter_run(target)
                        await _stop_hierarchy_run(
                            user_id=user_id if "user_id" in locals() else "",
                            hierarchy_run_id=target.hierarchy_run_id,
                            hierarchy_mode=target.hierarchy_mode,
                        )
                        target.task.cancel()
                    elif not request_id and len(active_queries_by_id) > 0:
                        log_event(logger, "ws_query_cancel_all")
                        for q in list(active_queries_by_id.values()):
                            if q.task and not q.task.done():
                                await _abort_letter_run(q)
                                await _stop_hierarchy_run(
                                    user_id=user_id if "user_id" in locals() else "",
                                    hierarchy_run_id=q.hierarchy_run_id,
                                    hierarchy_mode=q.hierarchy_mode,
                                )
                                q.task.cancel()
                    else:
                        await _send_event(
                            websocket,
                            send_lock,
                            protocol=protocol,
                            event_type="status",
                            text="Nothing to cancel.",
                            **request_event,
                        )
                        await _send_event(
                            websocket,
                            send_lock,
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
                        send_lock,
                        protocol=protocol,
                        event_type="status",
                        text="Agent reset.",
                    )
                    await _send_event(
                        websocket,
                        send_lock,
                        protocol=protocol,
                        event_type="response",
                        output=reset,
                    )
                    continue

                if message_type != "query":
                    await _send_event(
                        websocket,
                        send_lock,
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
                            send_lock,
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
                session_id = str(context.get("session_id") or "").strip()
                scope_key = f"{project_id}::{session_id}"

                if project_id:
                    if project_service is None:
                        project_service = get_project_service()
                    try:
                        project_service.get_project(user_id, project_id)
                    except KeyError as exc:
                        await _send_event(
                            websocket,
                            send_lock,
                            protocol=protocol,
                            event_type="error",
                            message=f"Project scope is unavailable: {exc}",
                            **request_event,
                        )
                        continue
                    except ValueError as exc:
                        await _send_event(
                            websocket,
                            send_lock,
                            protocol=protocol,
                            event_type="error",
                            message=f"Project scope is invalid: {exc}",
                            **request_event,
                        )
                        continue
                    except RuntimeError as exc:
                        await _send_event(
                            websocket,
                            send_lock,
                            protocol=protocol,
                            event_type="error",
                            message=f"Project scope could not be verified: {exc}",
                            **request_event,
                        )
                        continue

                existing = active_queries_by_scope.get(scope_key)
                previous_task: asyncio.Task[Any] | None = None
                if existing and existing.task and not existing.task.done():
                    # Follow-up query in the SAME session: park on n0 train
                    if agent_service is None:
                        agent_service = get_agent_service()
                    run_id = str(existing.hierarchy_run_id or "").strip()
                    if not run_id:
                        try:
                            from harness.fora.session_runtime import load_session_runtime

                            run_id = str(
                                (load_session_runtime(project_id, session_id) or {}).get("runtime_id")
                                or ""
                            ).strip()
                        except Exception:
                            run_id = ""
                    parked: Dict[str, Any] = {}
                    # A stopped turn (Redo sends cancel + the question
                    # back-to-back) has no live tree to ride: run next.
                    if (
                        text
                        and run_id
                        and not existing.exchange_done.is_set()
                        and not existing.cancel_event.is_set()
                    ):
                        try:
                            parked = await run_in_threadpool(
                                agent_service.park_user_letter,
                                run_id,
                                text,
                                existing.context,
                            ) or {}
                        except Exception:
                            parked = {}
                    if not (parked.get("nodes") or parked.get("runtime")):
                        # Could not ride the train (no runtime yet, the
                        # exchange already closed, or the agent is down):
                        # run it as the next turn instead of dropping it.
                        previous_task = existing.task
                    else:
                        existing.progress_queue.put_nowait(parked)
                if existing and previous_task is None and existing.task and not existing.task.done():
                    await _send_event(
                        websocket,
                        send_lock,
                        protocol=protocol,
                        event_type="status",
                        text="Queued behind current think.",
                        **request_event,
                    )
                    await _send_event(
                        websocket,
                        send_lock,
                        protocol=protocol,
                        event_type="response",
                        output={
                            "response": "Queued behind current think.",
                            "public_text": "Queued behind current think.",
                            "status": "queued",
                            "queued": True,
                        },
                        **request_event,
                    )
                    continue

                hierarchy_mode = str(
                    context.get("taskation_mode")
                    or context.get("hierarchy_mode")
                    or ""
                ).strip()

                active_query = _ActiveWsQuery(
                    request_id=request_id,
                    scope_key=scope_key,
                    context=context,
                    hierarchy_mode=hierarchy_mode,
                )
                active_queries_by_id[request_id] = active_query
                active_queries_by_scope[scope_key] = active_query

                if previous_task is not None:
                    active_query.task = asyncio.create_task(
                        _execute_after(previous_task, active_query, text, user_id, project_id)
                    )
                else:
                    active_query.task = asyncio.create_task(
                        _execute_query(active_query, text, user_id, project_id)
                    )
        finally:
            reader_stop.set()
            still_running = [
                q
                for q in list(active_queries_by_id.values())
                if q.task and not q.task.done()
            ]
            for q in still_running:
                q.cancel_event.set()
                q.task.cancel()
            # Any other way out (error, idle close, server shutdown): the
            # agent tree must not keep calling the model for nobody.
            for q in still_running:
                if q.aborted:
                    continue
                try:
                    await _abort_letter_run(q)
                except (asyncio.CancelledError, Exception):
                    pass
            if not reader_task.done():
                reader_task.cancel()
                try:
                    await reader_task
                except (asyncio.CancelledError, Exception):
                    pass
    finally:
        active_forgefora_self_dev.reset(self_dev_token)
        active_runtime_mode.reset(mode_token)
