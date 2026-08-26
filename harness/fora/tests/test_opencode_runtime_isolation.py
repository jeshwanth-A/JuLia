from __future__ import annotations

import os
from pathlib import Path
import uuid

from fastapi.testclient import TestClient

from harness.fora.backend.main import app
import harness.fora.backend.routers.opencode_runtime as opencode_runtime_router


client = TestClient(app)
REPO_ROOT = Path(__file__).resolve().parents[1]


def _auth_headers(prefix: str = "opencode-isolation") -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "OpenCode Isolation",
        },
    )
    assert signup.status_code == 200, signup.text
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_opencode_provider_proxy_uses_current_user_runtime_scope(monkeypatch) -> None:
    headers = _auth_headers()
    scope_response = client.get("/api/runtime/opencode/scope", headers=headers)
    assert scope_response.status_code == 200, scope_response.text
    directory = str(scope_response.json().get("directory", "")).strip()
    assert directory

    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        text = '{"all":[],"default":{},"connected":[]}'
        content = text.encode("utf-8")

        def json(self):
            return {"all": [], "default": {}, "connected": []}

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["params"] = dict(kwargs.get("params") or {})
        captured["headers"] = dict(kwargs.get("headers") or {})
        return _Response()

    monkeypatch.setattr(opencode_runtime_router, "_ensure_engine", lambda: None)
    monkeypatch.setattr(opencode_runtime_router.requests, "request", fake_request)

    response = client.get("/api/runtime/opencode/provider", headers=headers)

    assert response.status_code == 200, response.text
    assert captured["method"] == "GET"
    assert captured["params"] == {"directory": directory}
    assert captured["headers"] == {
        "x-opencode-profile-root": str(Path(directory).parent)
    }


def test_opencode_provider_proxy_requires_authentication(monkeypatch) -> None:
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")

    response = TestClient(app).get("/api/runtime/opencode/provider")

    assert response.status_code == 401


def test_opencode_proxy_ignores_client_supplied_runtime_scope(monkeypatch) -> None:
    headers = _auth_headers()
    scope_response = client.get("/api/runtime/opencode/scope", headers=headers)
    assert scope_response.status_code == 200, scope_response.text
    directory = str(scope_response.json().get("directory", "")).strip()
    assert directory

    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        text = '{"ok":true}'
        content = text.encode("utf-8")
        headers = {"content-type": "application/json"}

        def iter_content(self, chunk_size=8192):
            yield self.content

        def close(self):
            return None

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["params"] = list(kwargs.get("params") or [])
        captured["headers"] = dict(kwargs.get("headers") or {})
        captured["data"] = kwargs.get("data")
        captured["stream"] = kwargs.get("stream")
        return _Response()

    monkeypatch.setattr(opencode_runtime_router, "_ensure_engine", lambda: None)
    monkeypatch.setattr(opencode_runtime_router.requests, "request", fake_request)

    response = client.post(
        "/api/runtime/opencode/session?directory=C:/attacker&profile_root=C:/attacker-profile&limit=2",
        headers={
            **headers,
            "x-opencode-profile-root": "C:/attacker-profile",
            "content-type": "application/json",
        },
        content=b'{"title":"Scoped"}',
    )

    assert response.status_code == 200, response.text
    assert captured["method"] == "POST"
    assert str(captured["url"]).endswith("/session")
    assert captured["params"] == [("limit", "2"), ("directory", directory)]
    assert captured["headers"]["x-opencode-profile-root"] == str(Path(directory).parent)
    assert captured["data"] == b'{"title":"Scoped"}'
    assert captured["stream"] is False


def test_opencode_proxy_blocks_engine_session_summarize_as_memory_authority(monkeypatch) -> None:
    headers = _auth_headers("opencode-memory-cutover")
    monkeypatch.setattr(
        opencode_runtime_router,
        "_ensure_engine",
        lambda: (_ for _ in ()).throw(AssertionError("engine should not be reached")),
    )

    response = client.post(
        "/api/runtime/opencode/session/session-123/summarize",
        headers={**headers, "content-type": "application/json"},
        json={"providerID": "openai", "modelID": "gpt-5.5"},
    )

    assert response.status_code == 409, response.text
    assert "/api/memory/compact" in response.text


def test_opencode_proxy_streams_sse_through_scoped_backend(monkeypatch) -> None:
    headers = _auth_headers()
    scope_response = client.get("/api/runtime/opencode/scope", headers=headers)
    assert scope_response.status_code == 200, scope_response.text
    directory = str(scope_response.json().get("directory", "")).strip()
    assert directory

    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        headers = {"content-type": "text/event-stream"}
        content = b""

        def iter_content(self, chunk_size=8192):
            yield b"event: message\n"
            yield b'data: {"ok":true}\n\n'

        def close(self):
            captured["closed"] = True

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["params"] = list(kwargs.get("params") or [])
        captured["headers"] = dict(kwargs.get("headers") or {})
        captured["stream"] = kwargs.get("stream")
        captured["timeout"] = kwargs.get("timeout")
        return _Response()

    monkeypatch.setattr(opencode_runtime_router, "_ensure_engine", lambda: None)
    monkeypatch.setattr(opencode_runtime_router.requests, "request", fake_request)

    response = client.get(
        "/api/runtime/opencode/event?directory=C:/attacker",
        headers={**headers, "accept": "text/event-stream"},
    )

    assert response.status_code == 200, response.text
    assert response.content == b'event: message\ndata: {"ok":true}\n\n'
    assert captured["method"] == "GET"
    assert str(captured["url"]).endswith("/event")
    assert captured["params"] == [("directory", directory)]
    assert captured["headers"]["x-opencode-profile-root"] == str(Path(directory).parent)
    assert captured["headers"]["accept"] == "text/event-stream"
    assert captured["stream"] is True
    assert captured["timeout"] == (5.0, None)
    assert captured["closed"] is True


def test_production_stack_locks_engine_behind_backend_proxy() -> None:
    caddyfile = (REPO_ROOT / "Caddyfile").read_text(encoding="utf-8")
    compose = (REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")

    assert "handle_path /opencode" not in caddyfile
    assert "reverse_proxy engine:4096" not in caddyfile
    assert (
        "NEXT_PUBLIC_OPENCODE_URL: "
        "https://${FORGE_DOMAIN:-forgefora.com}/api/runtime/opencode"
    ) in compose
    assert (
        "NEXT_PUBLIC_OPENCODE_URL: https://${FORGE_DOMAIN:-forgefora.com}/opencode"
        not in compose
    )
