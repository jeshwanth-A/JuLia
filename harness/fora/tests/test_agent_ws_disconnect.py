"""Closing the agent WebSocket must stop the Forge tree and keep its usage.

Live test 2026-10-08: after the client disconnected, the run kept calling the
model, and those calls were missing from token usage. A new session's tree had
no runtime id on the Fora side until Forge's first ask came back, so the
disconnect handler had nothing to abort while the first pulse ran.

The fake Forge below plays a first pulse that "calls the model" every 20 ms
until it is told `you_may_continue {op: abort}`.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.container import get_project_service
from harness.fora.session_runtime import load_session_runtime

TOKENS_PER_CALL = 100


class _FakeForge:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.first_pulse_started = threading.Event()
        self.abort_seen = threading.Event()
        self.model_calls = 0
        self.user_said_runtime_id = ""
        self.abort_runtime_ids: list[str] = []
        self.letters: list[str] = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def tokens(self) -> int:
        with self.lock:
            return self.model_calls * TOKENS_PER_CALL

    def _ask(self, runtime_id: str, asks: list[Dict[str, Any]], text: str) -> Dict[str, Any]:
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": runtime_id,
            "runtime": {
                "status": "stopped" if self.abort_seen.is_set() else "running",
                "mode": "single",
                "nodes": [{"id": "n0", "status": "done", "tokens": self.tokens()}],
            },
            "asks": asks,
            "public_text": text,
        }

    def _handler(self):
        forge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):  # keep pytest output clean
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
                runtime_id = str(body.get("runtime_id") or "") or "rt_minted_by_forge"
                forge.letters.append(kind)
                if kind == "you_may_continue" and (latest.get("body") or {}).get("op") == "abort":
                    forge.abort_runtime_ids.append(runtime_id)
                    forge.abort_seen.set()
                    self._reply(forge._ask(runtime_id, [{"kind": "done"}], "Stopped."))
                    return
                if kind == "user_said":
                    forge.user_said_runtime_id = runtime_id
                    forge.first_pulse_started.set()
                    deadline = time.time() + 8.0
                    # The live pulse: keeps calling the model until stopped.
                    while not forge.abort_seen.is_set() and time.time() < deadline:
                        with forge.lock:
                            forge.model_calls += 1
                        time.sleep(0.02)
                    self._reply(forge._ask(runtime_id, [{"kind": "done"}], "Stopped."))
                    return
                self._reply(forge._ask(runtime_id, [{"kind": "done"}], "ok"))

        return Handler

    def __enter__(self) -> "_FakeForge":
        self.thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.abort_seen.set()
        self.server.shutdown()
        self.server.server_close()


def test_ws_disconnect_aborts_live_first_pulse_and_keeps_its_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("FORA_INLINE_AGENT", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    project = get_project_service().create_project(user_id="local-owner", name="Disconnect")
    project_id = project["id"]
    session_id = "session-disconnect"

    with _FakeForge() as forge:
        monkeypatch.setenv("FORA_AGENT_URL", forge.url)
        client = TestClient(app)
        with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
            ws.send_json(
                {
                    "type": "query",
                    "request_id": "req-1",
                    "text": "Read every file and summarise",
                    "project_id": project_id,
                    "session_id": session_id,
                }
            )
            assert forge.first_pulse_started.wait(15), "Fora never posted the brief"
            time.sleep(0.2)  # the pulse is now spending tokens
        # The client is gone (the `with` closed the socket).

        assert forge.abort_seen.wait(5), (
            "disconnect did not abort the tree; the model kept being called"
        )
        assert forge.user_said_runtime_id.startswith("rt_")
        assert forge.abort_runtime_ids[0] == forge.user_said_runtime_id
        calls_at_abort = forge.model_calls
        time.sleep(0.3)
        assert forge.model_calls - calls_at_abort <= 1, "model calls continued after abort"

        # Every call that did happen is in the saved snapshot (token usage).
        saved: Dict[str, Any] = {}
        deadline = time.time() + 10
        while time.time() < deadline:
            saved = load_session_runtime(project_id, session_id)
            nodes = (saved.get("runtime") or {}).get("nodes") or []
            if nodes and int(nodes[0].get("tokens") or 0) == forge.tokens():
                break
            time.sleep(0.1)
        assert saved.get("runtime_id") == forge.user_said_runtime_id
        nodes = (saved.get("runtime") or {}).get("nodes") or []
        assert nodes and nodes[0]["tokens"] == forge.tokens() > 0


def test_ws_stop_before_first_ask_aborts_with_fora_named_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stop pressed during the first pulse of a new session reaches Forge too."""
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("FORA_INLINE_AGENT", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    project = get_project_service().create_project(user_id="local-owner", name="Stop early")
    project_id = project["id"]

    with _FakeForge() as forge:
        monkeypatch.setenv("FORA_AGENT_URL", forge.url)
        client = TestClient(app)
        with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
            ws.send_json(
                {
                    "type": "query",
                    "request_id": "req-stop",
                    "text": "Long job",
                    "project_id": project_id,
                    "session_id": "session-stop-early",
                }
            )
            assert forge.first_pulse_started.wait(15)
            ws.send_json({"type": "cancel", "request_id": "req-stop"})
            while True:
                event = ws.receive_json()
                if event.get("type") == "response" and event.get("request_id") == "req-stop":
                    break
            assert event["output"].get("cancelled") is True
            assert forge.abort_seen.wait(5)
        assert forge.abort_runtime_ids[0] == forge.user_said_runtime_id


class _GoneSocket:
    """A socket Starlette already marked disconnected (a send failed first).

    The real `receive_json` raises RuntimeError before awaiting anything; the
    reader used to treat that as a bad payload and loop on it forever, so the
    disconnect path (and the abort) never ran.
    """

    def __init__(self) -> None:
        self.headers: Dict[str, str] = {}
        self.query_params: Dict[str, str] = {"protocol": "1.1"}
        self.client = None
        self.sent: list[Dict[str, Any]] = []
        self.receives = 0

        class _Url:
            path = "/ws/agent"

        self.url = _Url()

    async def accept(self) -> None:
        return None

    async def receive_json(self) -> Any:
        import asyncio

        self.receives += 1
        await asyncio.sleep(0)
        raise RuntimeError('WebSocket is not connected. Need to call "accept" first.')

    async def send_json(self, payload: Dict[str, Any]) -> None:
        self.sent.append(payload)

    async def close(self, code: int = 1000) -> None:
        return None


def test_ws_reader_treats_a_dead_socket_as_disconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from harness.fora.backend.ws.agent_ws import agent_ws_endpoint

    monkeypatch.setenv("JULIA_AUTH_MODE", "none")
    socket = _GoneSocket()

    asyncio.run(asyncio.wait_for(agent_ws_endpoint(socket), timeout=5))

    assert socket.receives == 1
    assert not any("Invalid payload" in str(item.get("message") or "") for item in socket.sent)
