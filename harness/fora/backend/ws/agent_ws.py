"""WebSocket endpoint for streaming agent interactions."""

from __future__ import annotations

import asyncio
import os
import threading
import time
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
from harness.fora.backend.run_supervisor import (
    SupervisedRun,
    get_run_supervisor,
    run_key,
    start_restart_recovery,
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


class _Attachment:
    """One supervised run this socket listens to."""

    def __init__(self, tag: str) -> None:
        self.tag = tag  # request_id the events carry on this socket
        self.token: int | None = None
        self.last_beat = 0.0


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
        loop = asyncio.get_running_loop()
        # Runs live in the server-owned supervisor, not in this socket: a
        # closed tab detaches, only an explicit Stop aborts.
        supervisor = get_run_supervisor()
        start_restart_recovery()
        attached: dict[SupervisedRun, _Attachment] = {}
        outbox: asyncio.Queue[tuple[SupervisedRun, str, Dict[str, Any]]] = asyncio.Queue()
        user_id = str((current_user or {}).get("id", "") or "").strip()

        def _live_attached() -> list[SupervisedRun]:
            return [run for run in list(attached) if not run.finished]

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
                    if _live_attached():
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
                    # the disconnect never happened.
                    await incoming.put({"__control__": "disconnect"})
                    return
                except Exception:
                    await incoming.put({"__control__": "invalid_payload"})
                    continue
                await incoming.put(data)

        reader_task = asyncio.create_task(_reader())

        def _sink_for(run: SupervisedRun, tag: str):
            def _sink(event: Dict[str, Any]) -> None:
                # Called from the run's thread; raises once this loop is gone,
                # which drops the sink (the run keeps going).
                loop.call_soon_threadsafe(outbox.put_nowait, (run, tag, event))

            return _sink

        def _attach(run: SupervisedRun, tag: str | None = None) -> None:
            if run in attached:
                return
            attachment = _Attachment(run.request_id if tag is None else tag)
            attachment.last_beat = time.monotonic()
            attached[run] = attachment
            attachment.token = run.subscribe(_sink_for(run, attachment.tag))

        def _start_run(
            *,
            request_id: str,
            project_id: str,
            session_id: str,
            text: str,
            context: Dict[str, Any],
            hierarchy_mode: str,
            after: SupervisedRun | None,
        ) -> SupervisedRun:
            def _factory(run: SupervisedRun):
                attachment = _Attachment(request_id)
                attachment.last_beat = time.monotonic()
                attached[run] = attachment
                return _sink_for(run, request_id)

            run = supervisor.start(
                request_id=request_id,
                user_id=user_id,
                project_id=project_id,
                session_id=session_id,
                text=text,
                context=context,
                hierarchy_mode=hierarchy_mode,
                after=after,
                sink_factory=_factory,
            )
            attached[run].token = run.first_token
            return run

        def _stop_in_background(run: SupervisedRun) -> None:
            # Set now so a Redo arriving right behind the cancel sees it.
            run.cancel_event.set()
            threading.Thread(
                target=supervisor.stop, args=(run,), name="fora-run-stop", daemon=True
            ).start()

        async def _send_final_response(run: SupervisedRun, req_event: Dict[str, str], output: Dict[str, Any]) -> None:
            nonlocal last_mesh_revision, model_service
            runtime = get_runtime(
                user_id=run.user_id or None,
                project_id=run.project_id or None,
            )
            if runtime.model_revision != last_mesh_revision:
                mesh_payload: Dict[str, Any] = {"vertices": [], "normals": [], "faces": []}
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
            log_event(logger, "ws_query_complete", steps=len(_canonical_public_steps(output)))

        async def _forward(run: SupervisedRun, tag: str, event: Dict[str, Any]) -> None:
            payload = dict(event)
            event_type = str(payload.pop("type", "") or "status")
            final = bool(payload.pop("final", False))
            req_event = {"request_id": tag} if tag else {}
            if event_type == "response" and final:
                output = payload.get("output") if isinstance(payload.get("output"), dict) else {}
                await _send_final_response(run, req_event, output)
            else:
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type=event_type,
                    **payload,
                    **req_event,
                )
            if event_type in {"response", "error"}:
                attached.pop(run, None)

        async def _beat() -> None:
            now = time.monotonic()
            for run, attachment in list(attached.items()):
                if run.finished or run.state != "running":
                    continue
                if now - attachment.last_beat < 5:
                    continue
                attachment.last_beat = now
                await _send_event(
                    websocket,
                    send_lock,
                    protocol=protocol,
                    event_type="status",
                    text="Working — the tree is still running...",
                    **({"request_id": attachment.tag} if attachment.tag else {}),
                )

        async def _pump() -> None:
            while True:
                try:
                    run, tag, event = await asyncio.wait_for(outbox.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    await _beat()
                    continue
                try:
                    await _forward(run, tag, event)
                except Exception:
                    logger.exception("WebSocket event forward failed")
                await _beat()

        pump_task = asyncio.create_task(_pump())

        async def _send_stopped(request_event: Dict[str, str], status_text: str) -> None:
            await _send_event(
                websocket,
                send_lock,
                protocol=protocol,
                event_type="status",
                text=status_text,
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
                    if _live_attached():
                        continue
                    log_event(
                        logger, "ws_idle_timeout", timeout_seconds=WS_IDLE_TIMEOUT_SECONDS
                    )
                    await websocket.close(code=1001)
                    break
                if control == "disconnect":
                    # Detach only: the runs belong to the supervisor and keep
                    # going; their reply lands in the conversation history and
                    # a client that comes back can attach again.
                    log_event(logger, "ws_disconnected", runs_left_running=len(_live_attached()))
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
                    target = supervisor.by_request(request_id) if request_id else None
                    if target is not None and target.user_id != user_id:
                        target = None
                    if target is not None and not target.finished:
                        log_event(
                            logger,
                            "ws_query_cancel",
                            request_id=request_id or None,
                        )
                        _attach(target)
                        _stop_in_background(target)
                    elif not request_id and _live_attached():
                        log_event(logger, "ws_query_cancel_all")
                        for run in _live_attached():
                            _stop_in_background(run)
                    else:
                        await _send_stopped(request_event, "Nothing to cancel.")
                    continue

                if message_type in {"attach", "resume", "subscribe"}:
                    # A tab that came back (or another tab) listens to the
                    # session's run again: it gets the latest progress now,
                    # then live events, or the final reply if it is over.
                    context_raw = payload.get("context") if isinstance(payload.get("context"), dict) else {}
                    attach_project = str(payload.get("project_id") or context_raw.get("project_id") or "").strip()
                    attach_session = str(
                        payload.get("session_id")
                        or payload.get("conversation_id")
                        or context_raw.get("session_id")
                        or attach_project
                        or ""
                    ).strip()
                    run = supervisor.latest_for(run_key(user_id, attach_project, attach_session))
                    # A page that just loaded asks with only_running: a run
                    # that already ended is in the history it loaded.
                    if run is None or (payload.get("only_running") and run.finished):
                        await _send_event(
                            websocket,
                            send_lock,
                            protocol=protocol,
                            event_type="status",
                            text="Nothing is running in this session.",
                            attached=False,
                            **request_event,
                        )
                        continue
                    log_event(logger, "ws_run_attach", running=not run.finished)
                    await _send_event(
                        websocket,
                        send_lock,
                        protocol=protocol,
                        event_type="status",
                        text="Reattached: the run is still going." if not run.finished else "Run finished.",
                        attached=True,
                        **request_event,
                    )
                    _attach(run, request_id or run.request_id)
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
                    "user_id": user_id,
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
                session_id = str(context.get("session_id") or "").strip()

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

                existing = supervisor.live_for(run_key(user_id, project_id, session_id))
                previous_run: SupervisedRun | None = None
                if existing is not None:
                    # The session already has a run (maybe started by a tab
                    # that has since closed): listen to it here too.
                    _attach(existing)
                    # Follow-up query in the SAME session: park on n0 train.
                    if agent_service is None:
                        agent_service = get_agent_service()
                    run_id = existing.letter_runtime_id()
                    parked: Dict[str, Any] = {}
                    # A stopped turn (Redo sends cancel + the question
                    # back-to-back) has no live tree to ride: run next.
                    if (
                        text
                        and run_id
                        and not existing.finished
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
                        # exchange already closed, the run was stopped, or
                        # the agent is down): run it as the next turn.
                        previous_run = existing
                    else:
                        existing.push_progress(parked)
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

                log_event(logger, "ws_query_start", text_length=len(text))
                _start_run(
                    request_id=request_id,
                    project_id=project_id,
                    session_id=session_id,
                    text=text,
                    context=context,
                    hierarchy_mode=hierarchy_mode,
                    after=previous_run,
                )
        finally:
            reader_stop.set()
            # Detach, never abort: the supervisor owns the runs. A tab that
            # closes (or a socket that dies) leaves them running.
            for run, attachment in list(attached.items()):
                if attachment.token is not None:
                    run.unsubscribe(attachment.token)
            attached.clear()
            for task in (pump_task, reader_task):
                if not task.done():
                    task.cancel()
                    try:
                        await task
                    except (asyncio.CancelledError, Exception):
                        pass
    finally:
        active_forgefora_self_dev.reset(self_dev_token)
        active_runtime_mode.reset(mode_token)
