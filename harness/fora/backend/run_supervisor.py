"""Server-owned letter runs: a run outlives the browser socket that started it.

Before this module a run lived inside the agent WebSocket handler: closing the
tab cancelled the task and aborted the Forge tree. Now:

* ``RunSupervisor.start`` runs ``agent_service.query`` (which owns the letter
  exchange and saves the reply into the conversation) on a daemon thread the
  supervisor owns, keyed by user / project / session.
* A WebSocket only *subscribes*. Disconnect = detach: the run goes on, its
  events are kept (latest progress snapshot, then the final step / response
  events) so a client that attaches later sees the current state.
* Only an explicit Stop (``RunSupervisor.stop``) aborts: cancel event for the
  exchange thread + ``you_may_continue {op: abort}`` to Forge.
* The run_tool calls an exchange has not delivered yet are written to
  ``letter_inflight.json`` beside the session's ``letter_runtime.json``. After a
  Fora restart, ``recover_interrupted_runs`` posts them to Forge as
  ``tool_finished`` with ``ok: false`` ("harness restarted; re-run if still
  needed") so the tree can go on instead of waiting forever.

Events are plain dicts ``{"type": ..., **payload}``; the WebSocket adds
``protocol`` and ``request_id``. Sinks are called from any thread and must not
block (the WS sink hops onto its event loop with ``call_soon_threadsafe``).
"""

from __future__ import annotations

import contextvars
import itertools
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from harness.fora.host_adapter import INFLIGHT_LISTENER, post_letter
from harness.fora.host_letter import make_brief, parse_letter

logger = logging.getLogger(__name__)

Event = Dict[str, Any]
Sink = Callable[[Event], None]

STOPPED_TEXT = "Generation stopped."
RESTARTED_TOOL_TEXT = "harness restarted; re-run if still needed"
INFLIGHT_FILE_NAME = "letter_inflight.json"
# A finished run stays attachable this long so a tab that comes back hours
# later still gets the final reply as an event (it is in the conversation
# history either way).
FINISHED_RUN_RETENTION_SECONDS = 12 * 3600.0
QUEUE_POLL_SECONDS = 0.1
# How long a turn queued behind a stopped run waits for that run's thread.
STOPPED_RUN_GRACE_SECONDS = 15.0


def run_key(user_id: str, project_id: str, session_id: str) -> str:
    return f"{user_id or ''}::{project_id or ''}::{session_id or ''}"


def _cancelled_output() -> Dict[str, Any]:
    return {
        "response": STOPPED_TEXT,
        "public_text": STOPPED_TEXT,
        "status": "cancelled",
        "cancelled": True,
    }


def _public_steps(output: Dict[str, Any]) -> List[Any]:
    steps = output.get("public_steps")
    if isinstance(steps, list):
        return list(steps)
    compat = output.get("steps")
    if isinstance(compat, list):
        return list(compat)
    return []


class SupervisedRun:
    """One query turn owned by the server, not by a socket."""

    def __init__(
        self,
        *,
        supervisor: "RunSupervisor",
        key: str,
        request_id: str,
        user_id: str,
        project_id: str,
        session_id: str,
        text: str,
        context: Dict[str, Any],
        hierarchy_mode: str = "",
        after: Optional["SupervisedRun"] = None,
    ) -> None:
        self.supervisor = supervisor
        self.key = key
        self.request_id = request_id
        self.user_id = user_id
        self.project_id = project_id
        self.session_id = session_id
        self.text = text
        self.context = context
        self.hierarchy_run_id = ""
        self.hierarchy_mode = hierarchy_mode
        self.after = after
        # Stop must reach the worker thread: the exchange polls this.
        self.cancel_event = threading.Event()
        # Set when the letter exchange returns; after that a follow-up can no
        # longer ride n0's train (nobody would pulse it).
        self.exchange_done = threading.Event()
        self.done = threading.Event()
        self.aborted = False
        self.state = "queued"  # queued | running | done | cancelled | error
        self.started_at = time.time()
        self.finished_at = 0.0
        self.final_at = 0.0
        self.output: Dict[str, Any] | None = None
        self.first_token: int | None = None
        self._lock = threading.RLock()
        self._sinks: Dict[int, Sink] = {}
        self._sink_ids = itertools.count(1)
        self._last_progress: List[Event] = []
        self._final: List[Event] = []
        context["cancel_event"] = self.cancel_event
        context["letter_exchange_done"] = self.exchange_done
        context["hierarchy_progress_callback"] = self._on_progress

    # -- state ---------------------------------------------------------------
    @property
    def live(self) -> bool:
        return not self.done.is_set()

    @property
    def finished(self) -> bool:
        """The client-facing turn is over (reply, error or stop published)."""
        return self.state in {"done", "cancelled", "error"}

    def letter_runtime_id(self) -> str:
        run_id = str(self.hierarchy_run_id or "").strip()
        if run_id:
            return run_id
        # Named by Fora before the first pulse, so a tree whose first ask has
        # not come back yet can still be stopped.
        run_id = str(self.context.get("letter_runtime_id") or "").strip()
        if run_id:
            return run_id
        try:
            from harness.fora.session_runtime import load_session_runtime

            return str(
                (load_session_runtime(self.project_id, self.session_id) or {}).get("runtime_id")
                or ""
            ).strip()
        except Exception:  # noqa: BLE001
            return ""

    # -- subscribers -----------------------------------------------------------
    def subscribe(self, sink: Sink) -> int:
        """Attach a sink; it first gets the current state, then live events."""
        with self._lock:
            token = next(self._sink_ids)
            replay = list(self._final) if self._final else list(self._last_progress)
            for event in replay:
                self._call(token, sink, event)
            if not self._final:
                self._sinks[token] = sink
            return token

    def unsubscribe(self, token: int) -> None:
        with self._lock:
            self._sinks.pop(token, None)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._sinks)

    def _call(self, token: int, sink: Sink, event: Event) -> None:
        try:
            sink(dict(event))
        except Exception:  # noqa: BLE001 — a dead socket's sink drops itself
            self._sinks.pop(token, None)

    def publish(self, event: Event) -> None:
        with self._lock:
            for token, sink in list(self._sinks.items()):
                self._call(token, sink, event)

    def _publish_final(self, events: List[Event], state: str) -> bool:
        """Publish the turn's last events once; later sinks get them on attach.

        The first caller wins (the run's own end or Stop); ``state`` is set
        only by the winner.
        """
        with self._lock:
            if self._final:
                return False
            self.state = state
            self.final_at = time.time()
            self._final = list(events)
            for event in events:
                self.publish(event)
            self._sinks.clear()
            return True

    # -- progress from the exchange thread -------------------------------------
    def _on_progress(self, snapshot: Dict[str, Any]) -> None:
        if not isinstance(snapshot, dict) or not snapshot:
            return
        run_id = str(snapshot.get("run_id") or snapshot.get("hierarchy_run_id") or "").strip()
        if run_id:
            self.hierarchy_run_id = run_id
        mode = str(
            snapshot.get("mode") or snapshot.get("hierarchy_mode") or self.hierarchy_mode or ""
        ).strip()
        if mode:
            self.hierarchy_mode = mode
        events: List[Event] = [
            {"type": "hierarchy_progress", "hierarchy_run": snapshot},
            {
                "type": "status",
                "text": (
                    f"Hierarchy · {snapshot.get('status') or 'running'} · "
                    f"{len(snapshot.get('nodes') or [])} nodes"
                ),
            },
        ]
        with self._lock:
            if self._final:
                return
            self._last_progress = events
            for event in events:
                self.publish(event)

    def push_progress(self, snapshot: Dict[str, Any]) -> None:
        """Progress from outside the run (a parked follow-up's reply)."""
        self._on_progress(snapshot)

    # -- inflight calls (restart recovery) -------------------------------------
    def _on_inflight(self, runtime_id: str, calls: List[Dict[str, Any]], template: Dict[str, Any]) -> None:
        self.supervisor.record_inflight(self, runtime_id, calls, template)

    # -- the worker thread -----------------------------------------------------
    def _main(self, query: Callable[[str, Dict[str, Any]], Dict[str, Any]]) -> None:
        try:
            previous = self.after
            if previous is not None:
                while not previous.done.wait(QUEUE_POLL_SECONDS):
                    if self.cancel_event.is_set():
                        break
                    if (
                        previous.state == "cancelled"
                        and previous.final_at
                        and time.time() - previous.final_at > STOPPED_RUN_GRACE_SECONDS
                    ):
                        # A stopped run whose thread is still stuck on the
                        # agent must not hold the next turn forever.
                        logger.warning("run %s still settling after stop; starting the next turn", previous.key)
                        break
                self.after = None  # let the old run be collected
            if self.cancel_event.is_set():
                self.exchange_done.set()
                self._finish_cancelled()
                return
            with self._lock:
                if self._final:  # Stop landed while it was queued
                    return
                self.state = "running"
            self.publish({"type": "status", "text": "Analyzing request..."})
            INFLIGHT_LISTENER.set(self._on_inflight)
            try:
                output = query(self.text, self.context)
            except Exception as exc:  # noqa: BLE001 — the client gets the error
                self.exchange_done.set()
                if self.cancel_event.is_set():
                    self._finish_cancelled()
                    return
                logger.exception("supervised run failed (%s)", self.request_id or self.key)
                self._publish_final([{"type": "error", "message": str(exc)}], "error")
                return
            self.exchange_done.set()
            self.output = output if isinstance(output, dict) else {"response": str(output)}
            if self.cancel_event.is_set() and self.finished:
                return  # Stop already answered the client.
            events: List[Event] = [{"type": "step", "step": step} for step in _public_steps(self.output)]
            events.append({"type": "response", "output": self.output, "final": True})
            self._publish_final(events, "done")
        finally:
            self.exchange_done.set()
            self.finished_at = time.time()
            self.done.set()
            self.supervisor._run_ended(self)

    def _finish_cancelled(self) -> bool:
        return self._publish_final(
            [
                {"type": "status", "text": STOPPED_TEXT},
                {"type": "response", "output": _cancelled_output()},
            ],
            "cancelled",
        )


class RunSupervisor:
    """Registry of supervised runs for this Fora process."""

    def __init__(
        self,
        *,
        query_fn: Callable[[], Callable[[str, Dict[str, Any]], Dict[str, Any]]] | None = None,
        service_fn: Callable[[], Any] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._by_key: Dict[str, SupervisedRun] = {}
        self._by_request: Dict[str, SupervisedRun] = {}
        self._service_fn = service_fn
        self._query_fn = query_fn

    # -- services ----------------------------------------------------------------
    def agent_service(self) -> Any:
        if self._service_fn is not None:
            return self._service_fn()
        from harness.fora.backend.services.container import get_agent_service

        return get_agent_service()

    def _query(self) -> Callable[[str, Dict[str, Any]], Dict[str, Any]]:
        if self._query_fn is not None:
            return self._query_fn()
        return self.agent_service().query

    # -- lookup ------------------------------------------------------------------
    def latest_for(self, key: str) -> SupervisedRun | None:
        with self._lock:
            self._prune()
            return self._by_key.get(key)

    def live_for(self, key: str) -> SupervisedRun | None:
        run = self.latest_for(key)
        return run if run is not None and run.live else None

    def by_request(self, request_id: str) -> SupervisedRun | None:
        if not request_id:
            return None
        with self._lock:
            return self._by_request.get(request_id)

    def live_runs(self) -> List[SupervisedRun]:
        with self._lock:
            return [run for run in self._by_key.values() if run.live]

    def _prune(self) -> None:
        cutoff = time.time() - FINISHED_RUN_RETENTION_SECONDS
        for key, run in list(self._by_key.items()):
            if not run.live and run.finished_at and run.finished_at < cutoff:
                self._by_key.pop(key, None)
        for rid, run in list(self._by_request.items()):
            if run.live:
                continue
            # A finished run stays reachable by request id only while it is
            # its session's latest (that is what an attach replays).
            expired = bool(run.finished_at and run.finished_at < cutoff)
            if expired or self._by_key.get(run.key) is not run:
                self._by_request.pop(rid, None)

    # -- start / stop --------------------------------------------------------------
    def start(
        self,
        *,
        request_id: str,
        user_id: str,
        project_id: str,
        session_id: str,
        text: str,
        context: Dict[str, Any],
        hierarchy_mode: str = "",
        after: SupervisedRun | None = None,
        sink_factory: Callable[[SupervisedRun], Sink] | None = None,
    ) -> SupervisedRun:
        """Start a run (or queue it behind ``after``).

        ``sink_factory(run)`` is subscribed before the thread starts, so the
        starter sees every event. Read the token back with ``run.first_token``.

        The worker thread runs in a copy of the caller's context, so request
        context vars (runtime mode, self-dev, log context) reach the query
        like ``run_in_threadpool`` used to carry them.
        """
        key = run_key(user_id, project_id, session_id)
        run = SupervisedRun(
            supervisor=self,
            key=key,
            request_id=request_id,
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            text=text,
            context=context,
            hierarchy_mode=hierarchy_mode,
            after=after,
        )
        if sink_factory is not None:
            run.first_token = run.subscribe(sink_factory(run))
        with self._lock:
            self._prune()
            self._by_key[key] = run
            if request_id:
                self._by_request[request_id] = run
        query = self._query()
        ctx = contextvars.copy_context()
        worker = threading.Thread(
            target=ctx.run,
            args=(run._main, query),
            name=f"fora-run-{request_id or key}",
            daemon=True,
        )
        worker.start()
        return run

    def stop(self, run: SupervisedRun) -> None:
        """The human pressed Stop: answer the client now, then abort the tree.

        Blocking (posts to the agent); call it off the event loop.
        """
        run.cancel_event.set()
        run._finish_cancelled()  # no-op when the turn already ended
        if run.aborted:
            return
        run.aborted = True
        self._abort_letter_run(run)
        self._stop_hierarchy_run(run)

    def _abort_letter_run(self, run: SupervisedRun) -> None:
        run_id = run.letter_runtime_id()
        if not run_id:
            return
        try:
            service = self.agent_service()
        except Exception:  # noqa: BLE001
            return
        abort = getattr(service, "abort_letter_run", None)
        if not callable(abort):
            return
        try:
            abort(run_id, run.context)
        except Exception:  # noqa: BLE001
            logger.warning("letter abort failed for %s", run_id, exc_info=True)

    def _stop_hierarchy_run(self, run: SupervisedRun) -> None:
        """Leftover inline multi-agent services (FORA_INLINE_AGENT=1)."""
        run_id = str(run.hierarchy_run_id or "").strip()
        if not run_id or not run.user_id:
            return
        try:
            service = self.agent_service()
        except Exception:  # noqa: BLE001
            return
        mode = str(run.hierarchy_mode or "").strip().lower()
        names = ["_multi_agent_service", "_super_multi_agent_service"]
        if mode in {"god", "super_multi_agent", "super_agent"}:
            names.reverse()
        for name in names:
            stopper = getattr(service, name, None)
            if stopper is None:
                continue
            try:
                if hasattr(stopper, "stop_graph"):
                    stopper.stop_graph(run.user_id, run_id)
                    return
                if hasattr(stopper, "stop"):
                    stopper.stop(run.user_id, run_id)
                    return
                hierarchy = getattr(stopper, "_hierarchy", None)
                if hierarchy is not None and hasattr(hierarchy, "stop"):
                    hierarchy.stop(run.user_id, run_id)
                    return
            except Exception:  # noqa: BLE001
                continue

    def _run_ended(self, run: SupervisedRun) -> None:
        # Belt and braces: a run that ended in this process leaves nothing of
        # its own in flight on disk (the exchange already reports [] on exit).
        _clear_inflight_file(run.project_id, run.session_id, match={"request_id": run.request_id})
        # A finished run is kept only for its final events: drop the heavy
        # query context (attachments, audio) and the question text.
        keep = {
            key: run.context.get(key)
            for key in ("user_id", "project_id", "session_id", "letter_runtime_id")
            if run.context.get(key)
        }
        run.context = keep
        run.text = ""

    # -- inflight calls ------------------------------------------------------------
    def record_inflight(
        self,
        run: SupervisedRun,
        runtime_id: str,
        calls: List[Dict[str, Any]],
        template: Dict[str, Any],
    ) -> None:
        path = _inflight_path(run.project_id, run.session_id)
        if path is None:
            return
        if not calls:
            _clear_inflight_file(run.project_id, run.session_id)
            return
        payload = {
            "runtime_id": runtime_id,
            "user_id": run.user_id,
            "project_id": run.project_id,
            "session_id": run.session_id,
            "request_id": run.request_id,
            "calls": calls,
            "letter": template,
            "updated_at": time.time(),
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, default=str), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            logger.warning("could not record in-flight tools at %s", path, exc_info=True)


# -- files -------------------------------------------------------------------------
_INFLIGHT_LOCK = threading.Lock()


def _inflight_path(project_id: str, session_id: str) -> Path | None:
    from harness.fora.session_runtime import _runtime_path

    runtime_path = _runtime_path(project_id, session_id)
    return runtime_path.with_name(INFLIGHT_FILE_NAME) if runtime_path is not None else None


def _clear_inflight_file(
    project_id: str, session_id: str, *, match: Dict[str, str] | None = None
) -> None:
    """Delete the session's in-flight record (only if its fields equal ``match``)."""
    path = _inflight_path(project_id, session_id)
    if path is None:
        return
    with _INFLIGHT_LOCK:
        try:
            if not path.exists():
                return
            if match:
                data = json.loads(path.read_text(encoding="utf-8") or "{}")
                if any(str(data.get(k) or "") != str(v or "") for k, v in match.items()):
                    return
            path.unlink(missing_ok=True)
        except (OSError, json.JSONDecodeError):
            pass


def _projects_root() -> Path:
    from system.kernel.paths import USER_ROOT

    return (Path(USER_ROOT) / "profiles" / "local" / "projects").resolve()


def recover_interrupted_runs(
    *,
    agent_url: str | None = None,
    post: Callable[..., Dict[str, Any]] | None = None,
    supervisor: RunSupervisor | None = None,
) -> List[Dict[str, Any]]:
    """After a Fora restart: tell Forge the tools that were running are gone.

    For each session with a ``letter_inflight.json`` (left only when Fora
    died mid-exchange), post one ``tool_finished`` per ask with every call
    ``ok: false`` and ``harness restarted; re-run if still needed``. Forge
    pulses the waiting nodes on it, so the tree continues. The reply's tree is
    saved as the session snapshot. Best-effort: failures are logged and the
    file is kept for the next start. Returns one report row per session.
    """
    url = str(
        agent_url
        or os.environ.get("FORA_AGENT_URL")
        or os.environ.get("FORGE_AGENT_URL")
        or ""
    ).strip()
    send = post or post_letter
    reports: List[Dict[str, Any]] = []
    try:
        files = sorted(_projects_root().glob(f"*/sessions/*/{INFLIGHT_FILE_NAME}"))
    except OSError:
        files = []
    live_keys = {run.key for run in (supervisor.live_runs() if supervisor else [])}
    for path in files:
        row: Dict[str, Any] = {"path": str(path), "ok": False}
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except (OSError, json.JSONDecodeError) as exc:
            row["error"] = f"unreadable: {exc}"
            logger.warning("restart recovery: %s unreadable: %s", path, exc)
            reports.append(row)
            continue
        project_id = str(data.get("project_id") or "")
        session_id = str(data.get("session_id") or "")
        runtime_id = str(data.get("runtime_id") or "")
        calls = [c for c in list(data.get("calls") or []) if isinstance(c, dict)]
        row.update(runtime_id=runtime_id, project_id=project_id, session_id=session_id, calls=len(calls))
        if run_key(str(data.get("user_id") or ""), project_id, session_id) in live_keys:
            row["skipped"] = "run is live in this process"
            reports.append(row)
            continue
        if not runtime_id or not calls:
            _clear_inflight_file(project_id, session_id)
            row["ok"] = True
            reports.append(row)
            continue
        if not url:
            row["error"] = "no agent url"
            logger.warning("restart recovery: no FORA_AGENT_URL; %s kept", path)
            reports.append(row)
            continue
        template = data.get("letter") if isinstance(data.get("letter"), dict) else {}
        by_group: Dict[Any, List[Dict[str, Any]]] = {}
        for call in calls:
            by_group.setdefault(call.get("group"), []).append(call)
        reply: Dict[str, Any] = {}
        try:
            for _gid, group in sorted(by_group.items(), key=lambda item: str(item[0])):
                letter = make_brief(
                    harness_id=str((template.get("from") or {}).get("id") or "fora"),
                    agent_id=str((template.get("to") or {}).get("id") or "forge"),
                    runtime_id=runtime_id,
                    who=dict(template.get("who") or {
                        "user_id": str(data.get("user_id") or ""),
                        "project_id": project_id,
                        "session_id": session_id,
                    }),
                    underway=dict(template.get("underway") or {"process": "chat_turn"}),
                    world=dict(template.get("world") or {}),
                    latest={
                        "kind": "tool_finished",
                        "body": {
                            "results": [
                                {
                                    "call_id": str(call.get("call_id") or call.get("name") or ""),
                                    "name": str(call.get("name") or ""),
                                    "ok": False,
                                    "output": RESTARTED_TOOL_TEXT,
                                }
                                for call in group
                            ],
                            "output": RESTARTED_TOOL_TEXT,
                        },
                    },
                )
                reply = parse_letter(send(url, letter, timeout=60.0))
        except Exception as exc:  # noqa: BLE001 — keep the file for next start
            row["error"] = str(exc)
            logger.warning("restart recovery: %s for %s failed: %s", runtime_id, path, exc)
            reports.append(row)
            continue
        runtime_bag = reply.get("runtime") if isinstance(reply, dict) else None
        if isinstance(runtime_bag, dict) and runtime_bag:
            try:
                from harness.fora.session_runtime import save_session_runtime_if_newer

                save_session_runtime_if_newer(
                    project_id,
                    session_id,
                    {"runtime_id": reply.get("runtime_id") or runtime_id, "runtime": runtime_bag},
                )
            except Exception:  # noqa: BLE001
                logger.warning("restart recovery: snapshot save failed for %s", runtime_id, exc_info=True)
        _clear_inflight_file(project_id, session_id, match={"runtime_id": runtime_id})
        row["ok"] = True
        row["reply_asks"] = [str((a or {}).get("kind") or "") for a in list(reply.get("asks") or [])]
        logger.info(
            "restart recovery: told agent %s call(s) of %s died with the old Fora",
            len(calls), runtime_id,
        )
        reports.append(row)
    return reports


# -- the process-wide supervisor ------------------------------------------------------
_SUPERVISOR: RunSupervisor | None = None
_SUPERVISOR_LOCK = threading.Lock()
_RECOVERY_STARTED = False


def get_run_supervisor() -> RunSupervisor:
    global _SUPERVISOR
    with _SUPERVISOR_LOCK:
        if _SUPERVISOR is None:
            _SUPERVISOR = RunSupervisor()
        return _SUPERVISOR


def start_restart_recovery() -> bool:
    """Run ``recover_interrupted_runs`` once per process, on a daemon thread.

    Meant for app startup; the agent WebSocket also calls it on its first
    connection so it happens even without a startup hook. Returns True when
    this call started it.
    """
    global _RECOVERY_STARTED
    with _SUPERVISOR_LOCK:
        if _RECOVERY_STARTED:
            return False
        _RECOVERY_STARTED = True
    if str(os.environ.get("FORA_RESTART_RECOVERY", "1")).strip().lower() in {"0", "false", "no", "off"}:
        return False
    supervisor = get_run_supervisor()

    def _run() -> None:
        try:
            reports = recover_interrupted_runs(supervisor=supervisor)
            if reports:
                logger.info("restart recovery: %s session(s) checked", len(reports))
        except Exception:  # noqa: BLE001 — best effort
            logger.warning("restart recovery failed", exc_info=True)

    threading.Thread(target=_run, name="fora-restart-recovery", daemon=True).start()
    return True
