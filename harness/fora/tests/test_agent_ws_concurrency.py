from __future__ import annotations

import time
from typing import Any, Dict
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.container import get_agent_service, get_project_service


def test_agent_ws_different_sessions_run_independently(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    agent_service = get_agent_service()
    project_service = get_project_service()

    proj_a = project_service.create_project(user_id="local-owner", name="Project A")
    proj_b = project_service.create_project(user_id="local-owner", name="Project B")
    proj_a_id = proj_a["id"]
    proj_b_id = proj_b["id"]

    queries_started: list[str] = []

    def mock_query(text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        session_id = (context or {}).get("session_id", "")
        queries_started.append(session_id)
        # Slow down slightly to simulate thinking
        time.sleep(0.05)
        return {
            "response": f"Reply for {session_id}",
            "public_text": f"Reply for {session_id}",
            "status": "completed",
        }

    monkeypatch.setattr(agent_service, "query", mock_query)

    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        # Send query for Session A
        ws.send_json({
            "type": "query",
            "request_id": "req-session-a",
            "text": "Hello from session A",
            "project_id": proj_a_id,
            "session_id": "session-a",
        })

        # Immediately send query for Session B
        ws.send_json({
            "type": "query",
            "request_id": "req-session-b",
            "text": "Hello from session B",
            "project_id": proj_b_id,
            "session_id": "session-b",
        })

        responses: dict[str, Any] = {}
        while len(responses) < 2:
            event = ws.receive_json()
            if event.get("type") == "response":
                req_id = event.get("request_id")
                responses[req_id] = event.get("output")

        # Verify BOTH sessions received their own distinct response
        assert "req-session-a" in responses
        assert "req-session-b" in responses
        assert responses["req-session-a"]["public_text"] == "Reply for session-a"
        assert responses["req-session-b"]["public_text"] == "Reply for session-b"
        # Session B was NOT parked or queued behind session A!
        assert responses["req-session-b"].get("queued") is not True
        assert "Queued behind current think" not in responses["req-session-b"]["public_text"]


def test_agent_ws_same_session_parks_on_train(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    agent_service = get_agent_service()
    project_service = get_project_service()

    proj_c = project_service.create_project(user_id="local-owner", name="Project C")
    proj_c_id = proj_c["id"]

    def mock_query(text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        # Emit a hierarchy progress snapshot so hierarchy_run_id is set
        cb = (context or {}).get("hierarchy_progress_callback")
        if callable(cb):
            cb({"run_id": "run-train-123", "status": "running", "nodes": [{"id": "n0"}]})
        time.sleep(0.1)
        return {
            "response": "Done with main query",
            "public_text": "Done with main query",
            "status": "completed",
        }

    monkeypatch.setattr(agent_service, "query", mock_query)
    park_mock = MagicMock(return_value={"nodes": [{"id": "n0"}]})
    monkeypatch.setattr(agent_service, "park_user_letter", park_mock)

    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        # First query in Session C
        ws.send_json({
            "type": "query",
            "request_id": "req-1",
            "text": "First query",
            "project_id": proj_c_id,
            "session_id": "session-c",
        })

        # Wait for hierarchy_progress event so hierarchy_run_id is captured
        while True:
            ev = ws.receive_json()
            if ev.get("type") == "hierarchy_progress":
                break

        # Follow-up query in the SAME session
        ws.send_json({
            "type": "query",
            "request_id": "req-2",
            "text": "Second query in same session",
            "project_id": proj_c_id,
            "session_id": "session-c",
        })

        responses: dict[str, Any] = {}
        while len(responses) < 2:
            event = ws.receive_json()
            if event.get("type") == "response":
                responses[event.get("request_id")] = event.get("output")

        assert responses["req-2"].get("queued") is True
        assert "Queued behind current think" in responses["req-2"]["public_text"]
        assert park_mock.called


def test_agent_ws_targeted_cancel_only_cancels_matching_query(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    agent_service = get_agent_service()
    project_service = get_project_service()

    proj_d = project_service.create_project(user_id="local-owner", name="Project D")
    proj_e = project_service.create_project(user_id="local-owner", name="Project E")
    proj_d_id = proj_d["id"]
    proj_e_id = proj_e["id"]

    def mock_query(text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        session_id = (context or {}).get("session_id", "")
        if session_id == "session-d":
            # Sleeps until cancelled
            for _ in range(50):
                time.sleep(0.05)
        else:
            time.sleep(0.15)
        return {
            "response": f"Reply for {session_id}",
            "public_text": f"Reply for {session_id}",
            "status": "completed",
        }

    monkeypatch.setattr(agent_service, "query", mock_query)

    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        # Start query D
        ws.send_json({
            "type": "query",
            "request_id": "req-d",
            "text": "Query D",
            "project_id": proj_d_id,
            "session_id": "session-d",
        })

        # Start query E
        ws.send_json({
            "type": "query",
            "request_id": "req-e",
            "text": "Query E",
            "project_id": proj_e_id,
            "session_id": "session-e",
        })

        # Wait until both have at least started (e.g. received status analyzing)
        status_events = []
        while len(status_events) < 2:
            ev = ws.receive_json()
            if ev.get("type") == "status":
                status_events.append(ev)

        # Now cancel ONLY req-d
        ws.send_json({
            "type": "cancel",
            "request_id": "req-d",
        })

        responses: dict[str, Any] = {}
        while len(responses) < 2:
            event = ws.receive_json()
            if event.get("type") == "response":
                responses[event.get("request_id")] = event.get("output")

        # Verify req-d was cancelled
        assert responses["req-d"].get("cancelled") is True
        assert responses["req-d"]["status"] == "cancelled"

        # Verify req-e completed successfully!
        assert responses["req-e"].get("status") == "completed"
        assert responses["req-e"]["public_text"] == "Reply for session-e"



def test_agent_ws_redo_after_cancel_runs_next_instead_of_parking(monkeypatch: pytest.MonkeyPatch) -> None:
    """Redo = cancel + the question again, back-to-back. The re-ask must not
    park on the tree that was just stopped (nobody would pulse it)."""
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    agent_service = get_agent_service()
    project_service = get_project_service()
    proj = project_service.create_project(user_id="local-owner", name="Project Redo")
    proj_id = proj["id"]

    def mock_query(text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        ctx = context or {}
        cb = ctx.get("hierarchy_progress_callback")
        if callable(cb):
            cb({"run_id": "run-redo-1", "status": "running", "nodes": [{"id": "n0"}]})
        if text == "First":
            stop = ctx.get("cancel_event")
            for _ in range(200):  # the real exchange polls cancel_event
                if stop is not None and stop.is_set():
                    break
                time.sleep(0.01)
            return {"response": "stopped", "public_text": "stopped", "status": "complete"}
        return {"response": f"answer to {text}", "public_text": f"answer to {text}", "status": "complete"}

    monkeypatch.setattr(agent_service, "query", mock_query)
    park_mock = MagicMock(return_value={"nodes": [{"id": "n0"}]})
    monkeypatch.setattr(agent_service, "park_user_letter", park_mock)
    abort_mock = MagicMock(return_value=True)
    monkeypatch.setattr(agent_service, "abort_letter_run", abort_mock)

    client = TestClient(app)
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as ws:
        ws.send_json({"type": "query", "request_id": "req-1", "text": "First",
                      "project_id": proj_id, "session_id": "session-redo"})
        while ws.receive_json().get("type") != "hierarchy_progress":
            pass
        ws.send_json({"type": "cancel", "request_id": "req-1"})
        ws.send_json({"type": "query", "request_id": "req-2", "text": "First again",
                      "project_id": proj_id, "session_id": "session-redo"})
        responses: dict[str, Any] = {}
        while len(responses) < 2:
            event = ws.receive_json()
            if event.get("type") == "response":
                responses[event.get("request_id")] = event.get("output")

    assert responses["req-1"].get("cancelled") is True
    assert responses["req-2"]["public_text"] == "answer to First again"
    assert not park_mock.called
    assert abort_mock.called
