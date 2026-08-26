from __future__ import annotations

import os
import uuid
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.container import get_agent_service
from harness.fora.backend.services.marketplace_account_service import get_scoped_context_store
from system import RUNTIME_SCHEMA_NAMES_V1


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies() -> None:
    client.cookies.clear()


def _auth_headers(prefix: str = "contract") -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Contract User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _auth_context(prefix: str = "contract") -> tuple[dict[str, str], str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Contract User"},
    )
    assert signup.status_code == 200
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post("/api/projects", headers=headers, json={"name": name})
    assert response.status_code == 200
    project_id = str((response.json().get("project") or {}).get("id", "")).strip()
    assert project_id
    return project_id


def _assert_error_schema(payload: dict, *, code: str) -> None:
    assert isinstance(payload.get("detail"), str)
    error = payload.get("error")
    assert isinstance(error, dict)
    assert error.get("code") == code
    assert isinstance(error.get("retryable"), bool)


def _receive_ws_response_event(websocket, *, max_events: int = 12) -> dict:
    for _ in range(max_events):
        event = websocket.receive_json()
        event_type = str(event.get("type", "")).strip().lower()
        if event_type in {"response", "error"}:
            return event
    raise AssertionError("WebSocket did not emit response/error event in time")


def test_agent_query_validation_error_contract() -> None:
    response = client.post(
        "/api/agent/query",
        headers=_auth_headers("agent-query"),
        json={"text": "   ", "context": {}, "persist": False},
    )
    assert response.status_code == 400
    _assert_error_schema(response.json(), code="http_400")


def test_agent_query_scope_defaults_and_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("agent-query-scope")
    service = get_agent_service()
    captured_contexts: list[dict[str, Any]] = []

    def _fake_query(_text: str, context: dict[str, Any]) -> dict[str, Any]:
        captured_contexts.append(dict(context))
        return {"response": "ok", "public_text": "ok", "steps": []}

    monkeypatch.setattr(service, "query", _fake_query)

    default_response = client.post(
        "/api/agent/query",
        headers=headers,
        json={"text": "scope defaults", "persist": False},
    )
    assert default_response.status_code == 200
    default_context = captured_contexts[-1]
    assert default_context["memory_scope"] == "conversation"
    assert default_context["access_scope"] == "project"
    default_session_overrides = cast(
        dict[str, Any], default_context["session_overrides"]
    )
    assert default_session_overrides["memory_scope"] == "conversation"
    assert default_session_overrides["access_scope"] == "project"

    override_response = client.post(
        "/api/agent/query",
        headers=headers,
        json={
            "text": "scope overrides",
            "persist": False,
            "memory_scope": "workspace",
            "access_scope": "workspace",
            "context": {
                "memory_scope": "project",
                "access_scope": "project",
                "session_overrides": {
                    "memory_scope": "conversation",
                    "access_scope": "project",
                },
            },
        },
    )
    assert override_response.status_code == 200
    override_context = captured_contexts[-1]
    assert override_context["memory_scope"] == "workspace"
    assert override_context["access_scope"] == "workspace"
    override_session_overrides = cast(
        dict[str, Any], override_context["session_overrides"]
    )
    assert override_session_overrides["memory_scope"] == "workspace"
    assert override_session_overrides["access_scope"] == "workspace"

    fallback_response = client.post(
        "/api/agent/query",
        headers=headers,
        json={
            "text": "scope fallback",
            "persist": False,
            "memory_scope": "invalid",
            "access_scope": "invalid",
        },
    )
    assert fallback_response.status_code == 200
    fallback_context = captured_contexts[-1]
    assert fallback_context["memory_scope"] == "conversation"
    assert fallback_context["access_scope"] == "project"


def test_agent_query_verifies_project_before_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("agent-query-project-preflight")
    service = get_agent_service()
    called = False

    def _fake_query(_text: str, _context: dict[str, Any]) -> dict[str, Any]:
        nonlocal called
        called = True
        return {"response": "unexpected", "public_text": "unexpected", "steps": []}

    monkeypatch.setattr(service, "query", _fake_query)

    response = client.post(
        "/api/agent/query",
        headers=headers,
        json={
            "text": "run in the wrong project",
            "project_id": "missing-project",
            "persist": False,
        },
    )

    assert response.status_code == 404
    assert not called
    assert "project" in response.text.lower()


def test_agent_tool_validation_error_contract() -> None:
    response = client.post(
        "/api/agent/tool",
        headers=_auth_headers("agent-tool"),
        json={"name": "", "args": {}},
    )
    assert response.status_code == 422
    _assert_error_schema(response.json(), code="http_422")


def test_projects_list_contract() -> None:
    response = client.get("/api/projects", headers=_auth_headers("projects-list"))
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload.get("projects"), list)


def test_packages_contracts() -> None:
    headers = _auth_headers("packages")

    listing = client.get("/api/packages", headers=headers)
    assert listing.status_code == 200
    assert isinstance(listing.json().get("packages"), list)

    marketplace = client.get("/api/packages/marketplace", headers=headers)
    assert marketplace.status_code == 200
    body = marketplace.json()
    assert isinstance(body.get("items"), list)
    assert isinstance(body.get("total"), int)

    legacy_listing = client.get("/api/plugins", headers=headers)
    assert legacy_listing.status_code == 200
    assert isinstance(legacy_listing.json().get("plugins"), list)


def test_ws_agent_requires_auth_token() -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws/agent"):
            pass
    assert exc.value.code == 4401


def test_ws_agent_accepts_dev_bypass_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1") as websocket:
        websocket.send_json({"type": "ping", "timestamp": "dev-bypass-ok"})
        event = websocket.receive_json()
        assert event["type"] == "pong"
        assert event["protocol"] == "1.1"
        assert event["timestamp"] == "dev-bypass-ok"


def test_ws_agent_rejects_unknown_protocol_version() -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws/agent?protocol=9.9"):
            pass
    assert exc.value.code == 4400


def test_ws_agent_emits_protocol_version() -> None:
    headers = _auth_headers("ws-protocol")
    token = headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(
        "/ws/agent?protocol=1.1",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        websocket.send_json({"type": "ping", "timestamp": "protocol-ok"})
        event = websocket.receive_json()
        assert event["type"] == "pong"
        assert event["protocol"] == "1.1"
        assert event["timestamp"] == "protocol-ok"


def test_ws_agent_rejects_query_token_in_production_but_accepts_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("ws-prod-query-token")
    token = headers["Authorization"].split(" ", 1)[1]
    client.cookies.clear()
    monkeypatch.setenv("JULIA_ENV", "production")

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/agent?protocol=1.1&token={token}"):
            pass
    assert exc.value.code == 4401

    with client.websocket_connect(
        "/ws/agent?protocol=1.1",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        websocket.send_json({"type": "ping", "timestamp": "prod-header-ok"})
        event = websocket.receive_json()
        assert event["type"] == "pong"
        assert event["timestamp"] == "prod-header-ok"


def test_ws_agent_ignores_dev_bypass_inputs_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            "/ws/agent?protocol=1.1&dev_bypass=1",
            headers={"X-Julia-Dev-Bypass": "1"},
        ):
            pass
    assert exc.value.code == 4401


def test_ws_agent_query_scope_defaults_and_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("ws-scope")
    token = headers["Authorization"].split(" ", 1)[1]
    service = get_agent_service()
    captured_contexts: list[dict[str, Any]] = []

    def _fake_query(text: str, context: dict[str, Any]) -> dict[str, Any]:
        captured_contexts.append(dict(context))
        return {
            "response": f"echo:{text}",
            "public_text": f"echo:{text}",
            "steps": [],
        }

    monkeypatch.setattr(service, "query", _fake_query)

    with client.websocket_connect(
        "/ws/agent?protocol=1.1",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        websocket.send_json({"type": "query", "text": "ws scope defaults"})
        first_event = _receive_ws_response_event(websocket)
        assert first_event["type"] == "response"

        websocket.send_json(
            {
                "type": "query",
                "text": "ws scope override",
                "memory_scope": "workspace",
                "access_scope": "workspace",
                "context": {
                    "memory_scope": "project",
                    "access_scope": "project",
                    "session_overrides": {
                        "memory_scope": "conversation",
                        "access_scope": "project",
                    },
                },
            }
        )
        second_event = _receive_ws_response_event(websocket)
        assert second_event["type"] == "response"

    default_context = captured_contexts[0]
    assert default_context["memory_scope"] == "conversation"
    assert default_context["access_scope"] == "project"
    default_session_overrides = cast(
        dict[str, Any], default_context["session_overrides"]
    )
    assert default_session_overrides["memory_scope"] == "conversation"
    assert default_session_overrides["access_scope"] == "project"

    override_context = captured_contexts[1]
    assert override_context["memory_scope"] == "workspace"
    assert override_context["access_scope"] == "workspace"
    override_session_overrides = cast(
        dict[str, Any], override_context["session_overrides"]
    )
    assert override_session_overrides["memory_scope"] == "workspace"
    assert override_session_overrides["access_scope"] == "workspace"


def test_ws_agent_echoes_request_id_on_query_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("ws-request-id")
    token = headers["Authorization"].split(" ", 1)[1]
    service = get_agent_service()

    def _fake_query(text: str, _context: dict[str, Any]) -> dict[str, Any]:
        return {
            "response": f"echo:{text}",
            "public_text": f"echo:{text}",
            "public_steps": [
                {
                    "schema": "public_step_summary_v1",
                    "step_id": "step-request-id",
                    "tool_name": "noop",
                    "status": "completed",
                    "description": "checked correlation",
                }
            ],
        }

    monkeypatch.setattr(service, "query", _fake_query)

    with client.websocket_connect(
        "/ws/agent?protocol=1.1",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        websocket.send_json(
            {
                "type": "query",
                "request_id": "request-project-b",
                "text": "correlate this turn",
            }
        )
        seen: dict[str, dict[str, Any]] = {}
        for _ in range(8):
            event = websocket.receive_json()
            event_type = str(event.get("type", "")).strip().lower()
            if event_type in {"status", "step", "response"}:
                seen[event_type] = event
            if event_type == "response":
                break

    assert seen["status"]["request_id"] == "request-project-b"
    assert seen["step"]["request_id"] == "request-project-b"
    assert seen["response"]["request_id"] == "request-project-b"


def test_ws_agent_query_verifies_project_before_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("ws-project-preflight")
    token = headers["Authorization"].split(" ", 1)[1]
    service = get_agent_service()
    called = False

    def _fake_query(_text: str, _context: dict[str, Any]) -> dict[str, Any]:
        nonlocal called
        called = True
        return {"response": "unexpected", "public_text": "unexpected", "steps": []}

    monkeypatch.setattr(service, "query", _fake_query)

    with client.websocket_connect(
        "/ws/agent?protocol=1.1",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        websocket.send_json(
            {
                "type": "query",
                "text": "ws wrong project",
                "project_id": "missing-project",
                "session_id": "session-missing",
            }
        )
        event = _receive_ws_response_event(websocket)

    assert event["type"] == "error"
    assert "project scope" in str(event.get("message", "")).lower()
    assert not called


def test_ws_agent_preserves_multiline_query_and_attachment_parts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("ws-multiline")
    token = headers["Authorization"].split(" ", 1)[1]
    project_id = _create_project(headers, "Multiline Attachments")
    service = get_agent_service()
    captured: dict[str, Any] = {}

    def _fake_query(text: str, context: dict[str, Any]) -> dict[str, Any]:
        captured["text"] = text
        captured["context"] = dict(context)
        return {
            "response": "ok",
            "public_text": "ok",
            "steps": [],
        }

    monkeypatch.setattr(service, "query", _fake_query)

    raw_text = "  Review this code:\n\n```ts\nconst answer = 42;\n```\nUse @notes.md too.  "
    parts = [
        {
            "type": "file",
            "mime": "text/markdown",
            "filename": "notes.md",
            "url": "data:text/markdown;base64,IyBOb3Rlcw==",
        }
    ]

    with client.websocket_connect(
        "/ws/agent?protocol=1.1",
        headers={"Authorization": f"Bearer {token}"},
    ) as websocket:
        websocket.send_json(
            {
                "type": "query",
                "text": raw_text,
                "project_id": project_id,
                "session_id": "session-multiline",
                "parts": parts,
            }
        )
        event = _receive_ws_response_event(websocket)
        assert event["type"] == "response"

    assert captured["text"] == raw_text.strip()
    context = cast(dict[str, Any], captured["context"])
    assert context["project_id"] == project_id
    assert context["session_id"] == "session-multiline"
    assert context["attachment_parts"] == parts


def test_ws_agent_rejects_dev_bypass_when_dev_mode_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("JULIA_DEV_MODE", raising=False)
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws/agent?protocol=1.1&dev_bypass=1"):
            pass
    assert exc.value.code == 4401


def test_runtime_backbone_contract_routes() -> None:
    headers, user_id = _auth_context("runtime-backbone")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    default_store = get_scoped_context_store(user_id)
    with runtime.lock:
        file_path = default_store.files_dir / f"api-file-{token}.txt"
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text("api file payload", encoding="utf-8")
        file_record = default_store.register_file(
            file_path,
            title="API file",
            source="write_file",
            source_tool_name="write_file",
        )
        vision = default_store.create_vision(
            kind="image",
            title="API vision",
            source="upload",
            location="visions/api.png",
        )
        work_item = default_store.create_work_item(
            title="API work item",
            kind="assistant_response",
            content="API result",
            related_vision_ids=[vision.id],
        )
        project_id = f"runtime-project-{token}"
        project_store = get_scoped_context_store(user_id, project_id=project_id)
        project_work_item = project_store.create_work_item(
            title="API project work item",
            kind="assistant_response",
            content="project result",
            related_vision_ids=[vision.id],
        )
        action = default_store.create_action_log(
            tool_name="write_file",
            output={"output_type": "file", "durable_write": True},
        )

    capability = client.get("/api/runtime/capability-matrix", headers=headers)
    assert capability.status_code == 200
    capability_payload = capability.json()
    assert capability_payload["schema"] == RUNTIME_SCHEMA_NAMES_V1["capability_matrix"]
    assert capability_payload["backend_api_exposure"]["files"] == "/api/runtime/files"
    assert (
        capability_payload["backend_api_exposure"]["view_state"]
        == "/api/runtime/view-state"
    )
    assert (
        capability_payload["backend_api_exposure"]["visions"] == "/api/runtime/visions"
    )
    assert capability_payload["backend_api_exposure"]["views"] == "/api/runtime/views"
    assert (
        capability_payload["contract_metadata"]["crud_matrix"]["agents"]["user_api"][
            "update"
        ]
        == "/api/agent/{agent_id}"
    )
    assert (
        capability_payload["contract_metadata"]["ownership_rules"]["platform_authority"]
        == "JuLia"
    )

    confirmation = client.get("/api/runtime/confirmation-policy", headers=headers)
    assert confirmation.status_code == 200
    assert (
        confirmation.json()["schema"] == RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"]
    )

    view_state = client.get("/api/runtime/view-state", headers=headers)
    assert view_state.status_code == 200
    view_state_payload = view_state.json()
    assert view_state_payload["active_view"]
    assert "layout" in view_state_payload["persistent_state"]
    assert "transient" not in view_state_payload["persistent_state"]
    assert "panels" in view_state_payload["persistent_state"]
    assert "settings_snapshot" in view_state_payload

    workspace_state = client.get("/api/runtime/workspace-state", headers=headers)
    assert workspace_state.status_code == 200
    workspace_state_payload = workspace_state.json()
    assert workspace_state_payload["active_view"] == view_state_payload["active_view"]

    workspace_state_patch = client.patch(
        "/api/runtime/workspace-state",
        headers=headers,
        json={
            "state": view_state_payload["persistent_state"],
            "activate": False,
            "commit_template": False,
        },
    )
    assert workspace_state_patch.status_code == 200
    assert workspace_state_patch.json()["active_view"]

    work_items = client.get("/api/runtime/work-items", headers=headers)
    assert work_items.status_code == 200
    assert any(
        item["work_item_id"] == work_item.work_item_id
        for item in work_items.json()["work_items"]
    )
    assert any(
        item["work_item_id"] == work_item.work_item_id
        and item.get("project_id") is None
        for item in work_items.json()["work_items"]
    )
    assert all(
        item["work_item_id"] != project_work_item.work_item_id
        for item in work_items.json()["work_items"]
    )

    project_work_items = client.get(
        "/api/runtime/work-items",
        headers=headers,
        params={"project_id": project_id},
    )
    assert project_work_items.status_code == 200
    assert any(
        item["work_item_id"] == project_work_item.work_item_id
        and item.get("project_id") == project_id
        for item in project_work_items.json()["work_items"]
    )

    default_scope_project_work_item = client.get(
        f"/api/runtime/work-items/{project_work_item.work_item_id}",
        headers=headers,
    )
    assert default_scope_project_work_item.status_code == 404

    scoped_project_work_item = client.get(
        f"/api/runtime/work-items/{project_work_item.work_item_id}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert scoped_project_work_item.status_code == 200
    assert scoped_project_work_item.json()["work_item_id"] == project_work_item.work_item_id
    assert scoped_project_work_item.json()["project_id"] == project_id

    updated_project_work_item = client.patch(
        f"/api/runtime/work-items/{project_work_item.work_item_id}",
        headers=headers,
        json={"project_id": project_id, "status": "completed"},
    )
    assert updated_project_work_item.status_code == 200
    assert updated_project_work_item.json()["status"] == "completed"
    assert updated_project_work_item.json()["project_id"] == project_id

    deleted_work_item = client.delete(
        f"/api/runtime/work-items/{work_item.work_item_id}",
        headers=headers,
    )
    assert deleted_work_item.status_code == 200
    assert deleted_work_item.json()["deleted"] is True

    missing_deleted_work_item = client.get(
        f"/api/runtime/work-items/{work_item.work_item_id}",
        headers=headers,
    )
    assert missing_deleted_work_item.status_code == 404

    unscoped_project_delete = client.delete(
        f"/api/runtime/work-items/{project_work_item.work_item_id}",
        headers=headers,
    )
    assert unscoped_project_delete.status_code == 404

    deleted_project_work_item = client.delete(
        f"/api/runtime/work-items/{project_work_item.work_item_id}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert deleted_project_work_item.status_code == 200
    assert deleted_project_work_item.json()["deleted"] is True

    missing_scoped_project_work_item = client.get(
        f"/api/runtime/work-items/{project_work_item.work_item_id}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert missing_scoped_project_work_item.status_code == 404

    action_logs = client.get("/api/runtime/action-logs", headers=headers)
    assert action_logs.status_code == 200
    assert any(
        item["action_id"] == action.action_id
        for item in action_logs.json()["action_logs"]
    )

    files_response = client.get("/api/runtime/files", headers=headers)
    assert files_response.status_code == 200
    assert any(
        item["file_id"] == file_record.file_id
        for item in files_response.json()["files"]
    )

    created_runtime_file = client.post(
        "/api/runtime/files",
        headers=headers,
        json={
            "filename": f"runtime-created-{token}.txt",
            "content": "runtime created content",
            "source": "api_contract",
        },
    )
    assert created_runtime_file.status_code == 200
    created_runtime_file_payload = created_runtime_file.json()
    assert created_runtime_file_payload["file_id"]

    created_project_file = client.post(
        "/api/runtime/files",
        headers=headers,
        json={
            "project_id": project_id,
            "filename": f"runtime-project-{token}.txt",
            "content": "project scoped file",
            "source": "api_contract",
        },
    )
    assert created_project_file.status_code == 200
    created_project_file_payload = created_project_file.json()
    assert created_project_file_payload["project_id"] == project_id

    project_files = client.get(
        "/api/runtime/files",
        headers=headers,
        params={"project_id": project_id},
    )
    assert project_files.status_code == 200
    assert any(
        item["file_id"] == created_project_file_payload["file_id"]
        for item in project_files.json()["files"]
    )

    project_file_in_default_scope = client.get(
        f"/api/runtime/files/{created_project_file_payload['file_id']}",
        headers=headers,
    )
    assert project_file_in_default_scope.status_code == 404

    project_file_in_scoped_view = client.get(
        f"/api/runtime/files/{created_project_file_payload['file_id']}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert project_file_in_scoped_view.status_code == 200
    assert project_file_in_scoped_view.json()["project_id"] == project_id

    single_file = client.get(
        f"/api/runtime/files/{file_record.file_id}",
        headers=headers,
    )
    assert single_file.status_code == 200
    assert single_file.json()["file_id"] == file_record.file_id

    promoted = client.post(
        f"/api/runtime/files/{file_record.file_id}/promote-to-vision",
        headers=headers,
        json={"title": "API promoted vision", "role": "reference"},
    )
    assert promoted.status_code == 200
    promoted_payload = promoted.json()
    assert promoted_payload["file_id"] == file_record.file_id
    assert promoted_payload["source_file_id"] == file_record.file_id

    vision_response = client.get(f"/api/runtime/visions/{vision.id}", headers=headers)
    assert vision_response.status_code == 200
    assert vision_response.json()["vision_id"] == vision.id

    updated_vision = client.patch(
        f"/api/runtime/visions/{promoted_payload['vision_id']}",
        headers=headers,
        json={"description": "updated through runtime API", "favorite": True},
    )
    assert updated_vision.status_code == 200
    assert updated_vision.json()["favorite"] is True

    saved_view = client.post(
        "/api/runtime/views",
        headers=headers,
        json={
            "name": f"API saved view {token}",
            "description": "saved from runtime API",
            "state": {
                "name": f"API saved view {token}",
                "layout": {"split_ratio": 0.37},
                "panels": {"context": {"visible": False}},
                "sidebar": {"active_tab": "settings"},
                "render": {"show_edges": True},
            },
        },
    )
    assert saved_view.status_code == 200
    saved_view_payload = saved_view.json()
    assert saved_view_payload["name"] == f"API saved view {token}"
    assert saved_view_payload["state"]["layout"]["split_ratio"] == 0.37
    assert "persistent" in saved_view_payload["persistence_scope"]

    saved_views = client.get("/api/runtime/views", headers=headers)
    assert saved_views.status_code == 200
    assert any(
        item["view_id"] == saved_view_payload["view_id"]
        for item in saved_views.json()["views"]
    )

    single_saved_view = client.get(
        f"/api/runtime/views/{saved_view_payload['view_id']}",
        headers=headers,
    )
    assert single_saved_view.status_code == 200
    assert single_saved_view.json()["view_id"] == saved_view_payload["view_id"]

    applied_saved_view = client.post(
        f"/api/runtime/views/{saved_view_payload['view_id']}/apply",
        headers=headers,
    )
    assert applied_saved_view.status_code == 200
    applied_payload = applied_saved_view.json()
    assert applied_payload["applied"] is True
    assert (
        applied_payload["view_state"]["view"]["panels"]["context"]["visible"] is False
    )
    assert applied_payload["view_state"]["view"]["sidebar"]["active_tab"] == "settings"

    deleted_saved_view = client.delete(
        f"/api/runtime/views/{saved_view_payload['view_id']}",
        headers=headers,
    )
    assert deleted_saved_view.status_code == 200
    assert deleted_saved_view.json()["deleted"] is True

    delete_created_file = client.delete(
        f"/api/runtime/files/{created_runtime_file_payload['file_id']}",
        headers=headers,
    )
    assert delete_created_file.status_code == 200

    delete_project_file = client.delete(
        f"/api/runtime/files/{created_project_file_payload['file_id']}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert delete_project_file.status_code == 200

    # Cleanup: remove test artifacts from the authenticated user's default store
    with runtime.lock:
        default_store.delete_vision(vision.id, delete_file=False)
        default_store.delete_vision(
            promoted_payload["vision_id"], delete_file=False
        )
        if file_path.exists():
            file_path.unlink(missing_ok=True)


def test_phase1_agent_manifest_and_update_routes() -> None:
    headers = _auth_headers("phase1-agent")

    adapters = client.get("/api/agent/adapters", headers=headers)
    assert adapters.status_code == 200
    payload = adapters.json()
    adapter_ids = {item["adapter_id"] for item in payload["adapters"]}
    react_manifest = next(
        item for item in payload["adapters"] if item["adapter_id"] == "react"
    )
    fallback_manifest = next(
        item for item in payload["adapters"] if item["adapter_id"] == "fallback"
    )
    reference_external_manifest = next(
        item
        for item in payload["adapters"]
        if item["adapter_id"] == "reference_external"
    )
    codex_manifest = next(
        item for item in payload["adapters"] if item["adapter_id"] == "codex"
    )
    assert react_manifest["label"] == "ReAct"
    assert fallback_manifest["label"] == "Fallback"
    assert fallback_manifest["mode"] == "fallback"
    assert fallback_manifest["feature_flags"]["fallback_wrapper"] is True
    assert fallback_manifest["metadata"]["backing_adapter"] == "react"
    assert fallback_manifest["metadata"]["native_implementation"] is False
    assert fallback_manifest["connection_state"] == "degraded"
    assert reference_external_manifest["label"] == "Reference External"
    assert reference_external_manifest["mode"] == "external"
    assert (
        reference_external_manifest["feature_flags"]["supports_connector_protocol"]
        is True
    )
    assert reference_external_manifest["metadata"]["native_implementation"] is True
    assert codex_manifest["label"] == "Codex"
    assert codex_manifest["mode"] == "external"
    assert codex_manifest["metadata"]["native_implementation"] is True
    assert codex_manifest["feature_flags"]["supports_local_protocol_service"] is True
    assert "opencode" not in adapter_ids

    react_settings = client.get(
        "/api/agent/adapters/react/settings-schema",
        headers=headers,
    )
    assert react_settings.status_code == 200
    assert react_settings.json()["adapter_id"] == "react"
    assert "settings_schema" in react_settings.json()

    fallback_settings = client.get(
        "/api/agent/adapters/fallback/settings-schema",
        headers=headers,
    )
    assert fallback_settings.status_code == 200
    assert fallback_settings.json()["adapter_id"] == "fallback"
    assert "settings_ref" in fallback_settings.json()["settings_schema"]["properties"]
    assert fallback_settings.json()["secret_fields"] == []

    reference_external_settings = client.get(
        "/api/agent/adapters/reference_external/settings-schema",
        headers=headers,
    )
    assert reference_external_settings.status_code == 200
    reference_external_schema = reference_external_settings.json()
    assert reference_external_schema["adapter_id"] == "reference_external"
    assert reference_external_schema["secret_fields"] == ["api_key"]
    assert (
        reference_external_schema["settings_schema"]["properties"]["api_key"][
            "x-secret"
        ]
        is True
    )
    assert (
        "default"
        not in reference_external_schema["settings_schema"]["properties"]["api_key"]
    )

    codex_settings = client.get(
        "/api/agent/adapters/codex/settings-schema",
        headers=headers,
    )
    assert codex_settings.status_code == 200
    codex_schema = codex_settings.json()
    assert codex_schema["adapter_id"] == "codex"
    assert codex_schema["secret_fields"] == ["api_key"]
    assert (
        codex_schema["settings_schema"]["properties"]["model"]["default"]
        == "gpt-5.3-codex"
    )

    switched_react = client.post(
        "/api/agent/switch",
        headers=headers,
        json={"agent_id": "agent.react"},
    )
    assert switched_react.status_code == 200
    assert switched_react.json()["active_agent_id"] == "agent.react"

    switched_fallback = client.post(
        "/api/agent/switch",
        headers=headers,
        json={"agent_id": "agent.fallback"},
    )
    assert switched_fallback.status_code == 200
    assert switched_fallback.json()["active_agent_id"] == "agent.fallback"
    assert switched_fallback.json()["adapter"] == "fallback"

    agent_id = f"agent.phase1.{uuid.uuid4().hex[:8]}"
    created = client.post(
        "/api/agent/register",
        headers=headers,
        json={
            "agent_id": agent_id,
            "adapter": "react",
            "name": "Phase 1 Agent",
            "profile": "local",
            "settings_ref": "settings://agents/react/local",
        },
    )
    assert created.status_code == 200
    assert (
        created.json()["agent"]["adapter_reference"]["settings_ref"]
        == "settings://agents/react/local"
    )

    updated = client.patch(
        f"/api/agent/{agent_id}",
        headers=headers,
        json={
            "name": "Phase 1 Agent Updated",
            "metadata": {"owner": "api-test"},
            "enabled": True,
        },
    )
    assert updated.status_code == 200
    updated_payload = updated.json()["agent"]
    assert updated_payload["name"] == "Phase 1 Agent Updated"
    assert updated_payload["metadata"]["owner"] == "api-test"
    assert updated_payload["adapter_id"] == "react"

    deleted = client.delete(f"/api/agent/{agent_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
