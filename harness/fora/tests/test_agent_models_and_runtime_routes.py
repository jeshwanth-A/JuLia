"""Contracts of two agent routes.

1. GET /api/agent/models always answers 200 with the same shape, plus
   `agent_reachable`: False (with `error`) when Forge is down, so a caller can
   tell "agent down" from "no provider connected".
2. GET /api/agent/letter-runtime reads a snapshot stored by project id alone,
   so it must refuse a project the caller does not own.
"""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.persistence_service import clear_local_persistence_state
from harness.fora.host_adapter import fetch_models
from harness.fora.session_runtime import save_session_runtime

client = TestClient(app)


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path / "user")
    clear_service_container()
    clear_local_persistence_state()
    yield
    clear_service_container()
    clear_local_persistence_state()


def _signup(prefix: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex[:10]}@example.com",
            "password": "password123",
            "name": prefix,
        },
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


class _FakeForgeModels:
    def __init__(self, body: dict | None, status: int = 200) -> None:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):  # noqa: N802
                raw = json.dumps(outer.body).encode()
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.body = body
        self.status = status
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _dead_url() -> str:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"  # nothing listens here


def test_models_route_agent_down_is_marked_unreachable(monkeypatch) -> None:
    headers = _signup("models-down")
    monkeypatch.setenv("FORA_AGENT_URL", _dead_url())
    response = client.get("/api/agent/models", headers=headers)
    assert response.status_code == 200  # shape callers already read is unchanged
    body = response.json()
    assert body["agent_reachable"] is False
    assert body["error"] == "agent_unavailable"
    assert body["all"] == [] and body["connected"] == []


def test_models_route_agent_up_is_marked_reachable(monkeypatch) -> None:
    forge = _FakeForgeModels({"models": [{"id": "cp/gemini-3-flash", "provider": "cp"}]})
    try:
        headers = _signup("models-up")
        monkeypatch.setenv("FORA_AGENT_URL", forge.url)
        body = client.get("/api/agent/models", headers=headers).json()
    finally:
        forge.close()
    assert body["agent_reachable"] is True
    assert "error" not in body
    assert body["connected"] == ["cp"]


def test_fetch_models_bad_payload_and_http_error_are_unreachable() -> None:
    for body, status, error in (
        (["not", "a", "dict"], 200, "bad_agent_payload"),
        ({"error": "boom"}, 500, "agent_unavailable"),
    ):
        forge = _FakeForgeModels(body, status)
        try:
            result = fetch_models(forge.url)
        finally:
            forge.close()
        assert result["agent_reachable"] is False
        assert result["error"] == error
        assert result["all"] == [] and result["connected"] == []


def test_letter_runtime_refuses_another_users_project() -> None:
    owner = _signup("rt-owner")
    intruder = _signup("rt-intruder")
    project_id = client.post("/api/projects", headers=owner, json={"name": "Mine"}).json()["project"]["id"]
    save_session_runtime(project_id, "ses_1", {"runtime_id": "rt_secret", "runtime": {"nodes": [{"id": "n0"}]}})

    own = client.get("/api/agent/letter-runtime", headers=owner, params={"project_id": project_id, "session_id": "ses_1"})
    assert own.status_code == 200
    assert own.json()["runtime_id"] == "rt_secret"

    other = client.get("/api/agent/letter-runtime", headers=intruder, params={"project_id": project_id, "session_id": "ses_1"})
    assert other.status_code == 404
    assert "rt_secret" not in other.text

    unknown = client.get("/api/agent/letter-runtime", headers=owner, params={"project_id": "nope", "session_id": "ses_1"})
    assert unknown.status_code == 404
