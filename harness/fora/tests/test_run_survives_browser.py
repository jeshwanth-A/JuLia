"""A letter run belongs to the server, not to the browser tab.

Closing the tab (WebSocket disconnect) detaches: the run goes on, its reply
lands in the conversation history, and a client that comes back re-attaches
and gets the events. Only an explicit Stop aborts the Forge tree. After a
Fora restart, calls that were in flight are reported to Forge as failed.

The fake Forge below holds its first pulse open until the test releases it,
like a long Don't Stop think.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend import run_supervisor
from harness.fora.backend.main import app
from harness.fora.backend.run_supervisor import (
    INFLIGHT_FILE_NAME,
    RESTARTED_TOOL_TEXT,
    RunSupervisor,
    get_run_supervisor,
    recover_interrupted_runs,
    run_key,
)
from harness.fora.backend.services.container import get_project_service
from harness.fora.host_letter import make_ask
from harness.fora.session_runtime import _runtime_path, load_session_runtime

USER = "local-owner"
FINAL_TEXT = "All twelve files summarised."


class _SlowForge:
    def __init__(self) -> None:
        self.pulse_started = threading.Event()
        self.release = threading.Event()
        self.abort_seen = threading.Event()
        self.aborts = 0  # a pulse stops when an abort lands after it started
        self.kinds: List[str] = []
        self.runtime_id = ""
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def _ask(self, runtime_id: str, text: str, status: str = "done") -> Dict[str, Any]:
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=runtime_id,
            asks=[{"kind": "public_text", "text": text}, {"kind": "done"}],
            runtime={
                "status": status,
                "mode": "single",
                "nodes": [{"id": "n0", "status": "done", "tokens": 120}],
                "mail": [{"from": "U0", "to": "n0", "text": "go"}, {"from": "n0", "to": "U0", "text": text}],
            },
            public_text=text,
        )

    def _handler(self):
        forge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def _reply(self, payload: Dict[str, Any]) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                latest = body.get("latest") or {}
                kind = str(latest.get("kind") or "")
                runtime_id = str(body.get("runtime_id") or "rt_forge")
                forge.kinds.append(kind)
                if kind == "you_may_continue" and (latest.get("body") or {}).get("op") == "abort":
                    forge.aborts += 1
                    forge.abort_seen.set()
                    self._reply(forge._ask(runtime_id, "Stopped.", "stopped"))
                    return
                if kind == "user_said":
                    forge.runtime_id = runtime_id
                    aborts_at_start = forge.aborts
                    forge.pulse_started.set()
                    # The long think: runs until released or stopped.
                    deadline = time.time() + 20
                    while not (forge.release.is_set() or forge.aborts != aborts_at_start):
                        if time.time() > deadline:
                            break
                        time.sleep(0.02)
                    if forge.aborts != aborts_at_start:
                        self._reply(forge._ask(runtime_id, "Stopped.", "stopped"))
                        return
                    self._reply(forge._ask(runtime_id, FINAL_TEXT))
                    return
                self._reply(forge._ask(runtime_id, "ok"))

        return Handler

    def __enter__(self) -> "_SlowForge":
        self.thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def ws_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("FORA_INLINE_AGENT", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    # Restart recovery scans the user root; not part of these tests.
    monkeypatch.setattr(run_supervisor, "_RECOVERY_STARTED", True)
    with _SlowForge() as forge:
        monkeypatch.setenv("FORA_AGENT_URL", forge.url)
        yield forge


def _query(ws, request_id: str, project_id: str, session_id: str, text: str = "Summarise every file") -> None:
    ws.send_json(
        {
            "type": "query",
            "request_id": request_id,
            "text": text,
            "project_id": project_id,
            "session_id": session_id,
        }
    )


def _until_response(ws, request_id: str, limit: int = 200) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    seen: List[Dict[str, Any]] = []
    for _ in range(limit):
        event = ws.receive_json()
        seen.append(event)
        if event.get("type") == "response" and event.get("request_id") == request_id:
            return event, seen
    raise AssertionError(f"no response for {request_id}: {seen}")


def _wait_conversation_reply(project_id: str, session_id: str, timeout: float = 10.0) -> List[Dict[str, Any]]:
    deadline = time.time() + timeout
    messages: List[Dict[str, Any]] = []
    while time.time() < deadline:
        try:
            conversation = get_project_service().get_conversation(USER, project_id, session_id)
            messages = list(conversation.get("messages") or [])
        except Exception:  # noqa: BLE001 — not written yet
            messages = []
        if any(m.get("role") == "assistant" and FINAL_TEXT in str(m.get("content") or "") for m in messages):
            return messages
        time.sleep(0.1)
    raise AssertionError(f"reply never reached the conversation: {messages}")


# --------------------------------------------------------------------------- (a)
def test_closing_the_tab_detaches_and_the_run_finishes(ws_env: _SlowForge) -> None:
    forge = ws_env
    project_id = get_project_service().create_project(user_id=USER, name="Survive")["id"]
    session_id = "session-survive"
    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        _query(ws, "req-a", project_id, session_id)
        assert forge.pulse_started.wait(15), "Fora never posted the brief"
    # The tab is gone. The tree must keep its think.
    time.sleep(0.5)
    assert not forge.abort_seen.is_set(), "a closed tab aborted the run"
    run = get_run_supervisor().by_request("req-a")
    assert run is not None and run.live

    forge.release.set()
    assert run.done.wait(10), "the run never finished after the tab closed"
    assert run.state == "done"
    assert run.output and run.output.get("public_text") == FINAL_TEXT
    assert "you_may_continue" not in forge.kinds

    messages = _wait_conversation_reply(project_id, session_id)
    assert messages[-2]["role"] == "user"
    saved = load_session_runtime(project_id, session_id)
    assert saved.get("runtime_id") == forge.runtime_id


# --------------------------------------------------------------------------- (b)
def test_a_returning_client_reattaches_and_gets_the_reply(ws_env: _SlowForge) -> None:
    forge = ws_env
    project_id = get_project_service().create_project(user_id=USER, name="Reattach")["id"]
    session_id = "session-reattach"
    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        _query(ws, "req-b", project_id, session_id)
        assert forge.pulse_started.wait(15)

    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws2:
        ws2.send_json({"type": "attach", "request_id": "req-b2", "project_id": project_id, "session_id": session_id})
        time.sleep(0.3)
        forge.release.set()
        event, seen = _until_response(ws2, "req-b2")
        assert event["output"]["public_text"] == FINAL_TEXT
        assert event["protocol"] == "1.1"
        # The live events of the run reached the new socket, same shapes.
        types = [item.get("type") for item in seen]
        assert "hierarchy_progress" in types
        assert not forge.abort_seen.is_set()

    # Hours later (well, now): the finished run still answers an attach.
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws3:
        ws3.send_json({"type": "attach", "request_id": "req-b3", "project_id": project_id, "session_id": session_id})
        event, _ = _until_response(ws3, "req-b3")
        assert event["output"]["public_text"] == FINAL_TEXT


def test_attach_with_nothing_running_says_so(ws_env: _SlowForge) -> None:
    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        ws.send_json({"type": "attach", "request_id": "req-none", "project_id": "p-none", "session_id": "s-none"})
        event = ws.receive_json()
        assert event["type"] == "status"
        assert event["request_id"] == "req-none"
        assert "Nothing is running" in event["text"]


# --------------------------------------------------------------------------- (c)
def test_explicit_stop_still_aborts_the_tree(ws_env: _SlowForge) -> None:
    forge = ws_env
    project_id = get_project_service().create_project(user_id=USER, name="Stop")["id"]
    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        _query(ws, "req-c", project_id, "session-stop")
        assert forge.pulse_started.wait(15)
        ws.send_json({"type": "cancel", "request_id": "req-c"})
        event, _ = _until_response(ws, "req-c")
        assert event["output"].get("cancelled") is True
        assert forge.abort_seen.wait(5), "Stop did not abort the Forge tree"
    run = get_run_supervisor().by_request("req-c")
    assert run is not None
    assert run.done.wait(10)
    assert run.state == "cancelled"


def test_redo_after_stop_runs_as_the_next_turn(ws_env: _SlowForge) -> None:
    """Redo = cancel + the same question back-to-back: never parked on the stopped tree."""
    forge = ws_env
    project_id = get_project_service().create_project(user_id=USER, name="Redo")["id"]
    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        _query(ws, "req-r1", project_id, "session-redo")
        assert forge.pulse_started.wait(15)
        ws.send_json({"type": "cancel", "request_id": "req-r1"})
        _query(ws, "req-r2", project_id, "session-redo")
        first, _ = _until_response(ws, "req-r1")
        assert first["output"].get("cancelled") is True
        assert forge.abort_seen.wait(5)
        forge.release.set()
        second, _ = _until_response(ws, "req-r2")
        assert second["output"].get("queued") is not True
        assert second["output"]["public_text"] == FINAL_TEXT


# ------------------------------------------------------------- restart recovery
def test_restart_recovery_fails_inflight_calls_and_continues(tmp_path) -> None:
    project_id, session_id = "proj-recover", "sess-recover"
    supervisor = RunSupervisor(query_fn=lambda: (lambda *_a: {}), service_fn=lambda: None)
    fake_run = SimpleNamespace(
        project_id=project_id, session_id=session_id, user_id=USER, request_id="req-old"
    )
    supervisor.record_inflight(
        fake_run,
        "rt_recover",
        [
            {"call_id": "n0::c1", "name": "run_command", "group": 3},
            {"call_id": "n0.1::c1", "name": "read_file", "group": 3},
        ],
        {"from": {"id": "fora"}, "to": {"id": "forge"}, "who": {"user_id": USER},
         "underway": {"process": "chat_turn"}, "world": {"dont_stop": True}},
    )
    path = _runtime_path(project_id, session_id).with_name(INFLIGHT_FILE_NAME)
    assert path.is_file()

    posted: List[Dict[str, Any]] = []

    def post(_url, letter, timeout=None):
        posted.append(letter)
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id="rt_recover",
            asks=[{"kind": "done"}],
            runtime={"status": "done", "nodes": [{"id": "n0", "tokens": 9}]},
            public_text="Picked it up again.",
        )

    reports = recover_interrupted_runs(agent_url="http://agent", post=post)
    mine = [row for row in reports if row.get("runtime_id") == "rt_recover"]
    assert mine and mine[0]["ok"] is True
    assert len(posted) == 1, "one tool_finished for the one ask that was in flight"
    letter = posted[0]
    assert letter["latest"]["kind"] == "tool_finished"
    assert letter["runtime_id"] == "rt_recover"
    assert letter["world"]["dont_stop"] is True
    results = letter["latest"]["body"]["results"]
    assert [row["call_id"] for row in results] == ["n0::c1", "n0.1::c1"]
    assert all(row["ok"] is False and row["output"] == RESTARTED_TOOL_TEXT for row in results)
    assert not path.exists()
    saved = load_session_runtime(project_id, session_id)
    assert saved["runtime_id"] == "rt_recover"


def test_restart_recovery_keeps_the_file_when_forge_is_down() -> None:
    project_id, session_id = "proj-recover-down", "sess-recover-down"
    supervisor = RunSupervisor(query_fn=lambda: (lambda *_a: {}), service_fn=lambda: None)
    fake_run = SimpleNamespace(project_id=project_id, session_id=session_id, user_id=USER, request_id="r")
    supervisor.record_inflight(fake_run, "rt_down", [{"call_id": "c1", "name": "x", "group": 1}], {})
    path = _runtime_path(project_id, session_id).with_name(INFLIGHT_FILE_NAME)

    def post(*_a, **_k):
        raise RuntimeError("The agent isn't reachable right now.")

    reports = recover_interrupted_runs(agent_url="http://agent", post=post)
    mine = [row for row in reports if row.get("runtime_id") == "rt_down"]
    assert mine and mine[0]["ok"] is False
    assert path.is_file(), "kept for the next start"
    path.unlink()


def test_supervised_run_writes_inflight_calls_while_tools_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """End to end inside the supervisor: the exchange's listener reaches disk."""
    from harness.fora.host_adapter import exchange
    from harness.fora.host_letter import make_brief

    project_id, session_id = "proj-live-inflight", "sess-live-inflight"
    path = _runtime_path(project_id, session_id).with_name(INFLIGHT_FILE_NAME)
    tool_running = threading.Event()
    let_go = threading.Event()
    snapshots: List[Dict[str, Any]] = []

    def post_fn(_url, letter):
        if letter["latest"]["kind"] == "user_said":
            return make_ask(
                agent_id="forge", harness_id="fora", runtime_id="rt_live",
                asks=[{"kind": "run_tool", "call_id": "n0::c1", "name": "slow", "args": {}}],
            )
        return make_ask(agent_id="forge", harness_id="fora", runtime_id="rt_live",
                        asks=[{"kind": "done"}], public_text="done")

    def run_tool(_name, _args):
        tool_running.set()
        let_go.wait(5)
        return "ok"

    def query(_text, _context):
        brief = make_brief(harness_id="fora", agent_id="forge", runtime_id="rt_live", who={},
                           underway={}, world={"user_text": "go"},
                           latest={"kind": "user_said", "body": {"text": "go"}})
        ask = exchange(agent_url="http://agent", brief=brief, run_tool=run_tool, post_fn=post_fn)
        return {"public_text": ask.get("public_text") or "", "status": "complete"}

    supervisor = RunSupervisor(query_fn=lambda: query, service_fn=lambda: None)
    run = supervisor.start(
        request_id="req-live", user_id=USER, project_id=project_id, session_id=session_id,
        text="go", context={},
    )
    assert tool_running.wait(5)
    deadline = time.time() + 5
    while time.time() < deadline and not path.is_file():
        time.sleep(0.02)
    snapshots.append(json.loads(path.read_text(encoding="utf-8")))
    let_go.set()
    assert run.done.wait(5)
    assert snapshots[0]["runtime_id"] == "rt_live"
    assert [c["call_id"] for c in snapshots[0]["calls"]] == ["n0::c1"]
    assert not path.exists(), "a run that ended cleanly leaves nothing in flight"
    assert supervisor.latest_for(run_key(USER, project_id, session_id)) is run
