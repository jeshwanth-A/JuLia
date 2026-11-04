"""IRB end to end (8 Oct live fault 8: "IRB surface produced no canvas").

Real Forge HTTP server + real Fora app over its WebSocket; only the engine is
faked. Turn 1: the top asks with options -> the WS `response` carries a
forge_irb_v2 canvas with those options. Turn 2: the form's own answer POST
(button label as text, pick in state) -> the top reads the pick in words.
"""

from __future__ import annotations

from http.server import ThreadingHTTPServer
from threading import Thread
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

import agent.forge.forge_server as forge_server
import agent.forge.runtime.decide as forge_decide
from agent.forge.forge_server import ForgeHandler
from agent.forge.runtime.run_store import RunStore
from harness.fora.backend.main import app
from harness.fora.backend.services.auth_service import DEV_BYPASS_HEADER_NAME
from harness.fora.backend.services.container import get_project_service

ASK = '```activation\n[{"op":"ask","text":"Which stack?","options":["Python 3.13","Rust"]}]\n```'
DONE = '```activation\n[{"op":"up","text":"Going with Python 3.13."},{"op":"done"}]\n```'


def test_irb_ask_reaches_the_ui_as_a_canvas_and_the_pick_reaches_the_top(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: List[List[Dict[str, Any]]] = []

    def fake_engine(**kwargs):
        messages = list(kwargs.get("messages") or [])
        calls.append(messages)
        return {"text": ASK if len(calls) == 1 else DONE}

    monkeypatch.setattr(forge_decide, "engine_complete", fake_engine)
    monkeypatch.setattr(forge_server, "STORE", RunStore())
    monkeypatch.setattr(forge_server, "ENGINE_URL", "http://engine.fake")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ForgeHandler)
    Thread(target=httpd.serve_forever, daemon=True).start()

    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("FORA_INLINE_AGENT", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    monkeypatch.setenv("FORA_AGENT_URL", f"http://127.0.0.1:{httpd.server_address[1]}")
    project_id = get_project_service().create_project(user_id="local-owner", name="IRB wire")["id"]
    session_id = "session-irb-wire"
    client = TestClient(app)
    try:
        with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
            ws.send_json({
                "type": "query",
                "request_id": "req-irb",
                "text": "pick a stack for me",
                "context": {
                    "project_id": project_id,
                    "session_id": session_id,
                    "selected_model_token": "cp/claude-haiku-5-5",
                    "response_surface_mode": "irb",
                    "taskation_mode": "single",
                },
            })
            while True:
                event = ws.receive_json()
                if event.get("type") == "error":
                    raise AssertionError(event)
                if event.get("type") == "response" and event.get("request_id") == "req-irb":
                    break
        output = event["output"]
        canvas = output.get("irb")
        assert canvas and canvas["schema"] == "forge_irb_v2", output
        assert output["status"] == "waiting"
        choose = [b for b in canvas["blocks"] if b["block_type"] == "choose"][0]
        assert [o["label"] for o in choose["options"]] == ["Python 3.13", "Rust"]
        assert '"op":"ask"' in str(calls[0][0].get("content") or "")

        picked = next(o for o in choose["options"] if o["label"] == "Python 3.13")
        res = client.post(
            "/api/agent/query",
            headers={DEV_BYPASS_HEADER_NAME: "1"},
            json={
                "text": "Continue",
                "context": {
                    "project_id": project_id,
                    "session_id": session_id,
                    "latest_kind": "human_answered",
                    "runtime_id": output["runtime_id"],
                    "irb_id": canvas["irb_id"],
                    "action_type": "continue",
                    "state": {"choices": {"choice": picked["value"]}},
                    "text": "Continue",
                },
            },
        )
        assert res.status_code == 200, res.text
        assert "Going with Python 3.13" in res.json()["public_text"]
        answer_turn = " ".join(str(m.get("content") or "") for m in calls[1][1:])
        assert "Python 3.13" in answer_turn
    finally:
        httpd.shutdown()
        httpd.server_close()
