from __future__ import annotations

import uuid
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.connector_service import (
    CONNECTOR_PROTOCOL_ID,
    CONNECTOR_WS_PATH,
)
from harness.fora.backend.services.container import get_connector_service
from harness.fora.backend.services.runtime_backbone_service import RuntimeBackboneService
from harness.fora.backend.services.tools_service import ToolsService
from harness.fora.backend.services.visions_service import VisionsService
from system.storage.context_store import ContextStore


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 6 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 6 User"},
    )
    assert signup.status_code == 200
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _invoke(
    headers: dict[str, str],
    operation: str,
    payload: dict[str, object] | None = None,
) -> dict:
    response = client.post(
        "/api/connectors/external/invoke",
        headers=headers,
        json={"operation": operation, "payload": payload or {}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["protocol"] == CONNECTOR_PROTOCOL_ID
    assert body["operation"] == operation
    return body["result"]


def test_phase6_external_connector_query_respond_scope_defaults_and_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("phase6-connector-scope")
    connector_service = cast(Any, get_connector_service())
    captured_contexts: list[dict[str, Any]] = []

    def _fake_query(_text: str, context: dict[str, Any]) -> dict[str, Any]:
        captured_contexts.append(dict(context))
        return {"response": "scope-ok", "steps": []}

    monkeypatch.setattr(connector_service._agent_service, "query", _fake_query)

    default_result = _invoke(
        headers,
        "query.respond",
        {
            "text": "scope defaults",
            "persist": False,
        },
    )
    assert default_result["response"] == "scope-ok"
    default_context = captured_contexts[-1]
    assert default_context["memory_scope"] == "conversation"
    assert default_context["access_scope"] == "project"
    default_session_overrides = cast(
        dict[str, Any], default_context["session_overrides"]
    )
    assert default_session_overrides["memory_scope"] == "conversation"
    assert default_session_overrides["access_scope"] == "project"

    override_result = _invoke(
        headers,
        "query.respond",
        {
            "text": "scope override",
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
    assert override_result["response"] == "scope-ok"
    override_context = captured_contexts[-1]
    assert override_context["memory_scope"] == "workspace"
    assert override_context["access_scope"] == "workspace"
    override_session_overrides = cast(
        dict[str, Any], override_context["session_overrides"]
    )
    assert override_session_overrides["memory_scope"] == "workspace"
    assert override_session_overrides["access_scope"] == "workspace"


def test_phase6_external_connector_tool_execute_uses_authenticated_runtime_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, user_id = _auth_context("phase6-connector-tool-scope")
    connector_service = cast(Any, get_connector_service())
    captured: dict[str, Any] = {}

    def _fake_get_project(owner_user_id: str, project_id: str) -> dict[str, str]:
        captured["project_lookup"] = {
            "user_id": owner_user_id,
            "project_id": project_id,
        }
        return {"id": project_id}

    def _fake_run_tool(
        name: str,
        args: dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        access_scope: str | None = None,
    ) -> dict[str, Any]:
        captured["tool_call"] = {
            "name": name,
            "args": dict(args),
            "user_id": user_id,
            "project_id": project_id,
            "access_scope": access_scope,
        }
        return {"ok": True}

    monkeypatch.setattr(
        connector_service._project_service,
        "get_project",
        _fake_get_project,
    )
    monkeypatch.setattr(connector_service._agent_service, "run_tool", _fake_run_tool)

    result = _invoke(
        headers,
        "tool.execute",
        {
            "name": "write_file",
            "project_id": "project-secure-1",
            "access_scope": "current_project",
            "args": {
                "path": "proof.txt",
                "content": "connector scoped proof",
                "_permission_approved": True,
            },
        },
    )

    assert result["output"] == {"ok": True}
    assert captured["project_lookup"] == {
        "user_id": user_id,
        "project_id": "project-secure-1",
    }
    assert captured["tool_call"]["name"] == "write_file"
    assert captured["tool_call"]["user_id"] == user_id
    assert captured["tool_call"]["project_id"] == "project-secure-1"
    assert captured["tool_call"]["access_scope"] == "current_project"
    assert "_permission_approved" not in captured["tool_call"]["args"]


def test_phase6_external_connector_manifest_is_machine_readable() -> None:
    headers = _auth_headers("phase6-connector-manifest")
    response = client.get("/api/connectors/external/manifest", headers=headers)
    assert response.status_code == 200

    payload = response.json()
    assert payload["protocol"]["name"] == CONNECTOR_PROTOCOL_ID
    assert payload["protocol"]["websocket_endpoint"] == CONNECTOR_WS_PATH
    assert payload["authority"]["platform"] == "JuLia"
    assert payload["adapter_manifests"]["count"] >= 1

    operation_names = {item["name"] for item in payload["operations"]}
    assert {
        "connector.get_manifest",
        "query.respond",
        "tool.execute",
        "agent.create",
        "agent.update",
        "agent.delete",
        "tools.create",
        "tools.delete",
        "views.create",
        "views.delete",
        "visions.create",
        "visions.delete",
    }.issubset(operation_names)


def test_phase6_external_connector_ws_requires_auth() -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            f"{CONNECTOR_WS_PATH}?protocol={CONNECTOR_PROTOCOL_ID}"
        ):
            pass
    assert exc.value.code == 4401


def test_phase6_external_connector_ws_dispatches_query_and_tool_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, user_id = _auth_context("phase6-connector-ws")
    token = headers["Authorization"].split(" ", 1)[1]
    runtime = get_runtime(user_id=user_id)
    connector_service = cast(Any, get_connector_service())
    output_path = (
        runtime.workspace_root / f"phase6-connector-{uuid.uuid4().hex[:8]}.txt"
    )

    monkeypatch.setattr(
        connector_service._agent_service,
        "query",
        lambda text, context: {
            "response": f"echo:{text}",
            "steps": [],
            "context": context,
        },
    )

    try:
        with client.websocket_connect(
            f"{CONNECTOR_WS_PATH}?protocol={CONNECTOR_PROTOCOL_ID}",
            headers={"Authorization": f"Bearer {token}"},
        ) as websocket:
            ready = websocket.receive_json()
            assert ready["type"] == "ready"
            assert ready["connector_id"] == "julia.external.websocket"

            websocket.send_json({"type": "manifest", "request_id": "manifest-1"})
            manifest = websocket.receive_json()
            assert manifest["type"] == "manifest"
            assert manifest["request_id"] == "manifest-1"
            assert manifest["manifest"]["protocol"]["name"] == CONNECTOR_PROTOCOL_ID

            websocket.send_json(
                {
                    "type": "invoke",
                    "request_id": "switch-1",
                    "operation": "agent.switch",
                    "payload": {"agent_id": "agent.react"},
                }
            )
            switched = websocket.receive_json()
            assert switched["type"] == "result"
            assert switched["result"]["adapter"] == "react"

            websocket.send_json(
                {
                    "type": "invoke",
                    "request_id": "query-1",
                    "operation": "query.respond",
                    "payload": {
                        "text": "phase6 connector ping",
                        "context": {"source": "connector-test"},
                        "persist": False,
                    },
                }
            )
            query = websocket.receive_json()
            assert query["type"] == "result"
            assert query["operation"] == "query.respond"
            assert query["result"]["response"] == "echo:phase6 connector ping"

            websocket.send_json(
                {
                    "type": "invoke",
                    "request_id": "tool-1",
                    "operation": "tool.execute",
                    "payload": {
                        "name": "write_file",
                        "args": {
                            "path": str(output_path),
                            "content": "phase6 connector proof",
                        },
                    },
                }
            )
            tool = websocket.receive_json()
            assert tool["type"] == "result"
            assert tool["operation"] == "tool.execute"
            assert tool["result"]["tool_name"] == "write_file"
            assert tool["result"]["output"]["_truth"]["durable_write"] is True
            assert output_path.exists()
    finally:
        output_path.unlink(missing_ok=True)


def test_phase6_external_connector_ws_rejects_query_token_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("phase6-connector-ws-prod")
    token = headers["Authorization"].split(" ", 1)[1]
    client.cookies.clear()
    monkeypatch.setenv("JULIA_ENV", "production")

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            f"{CONNECTOR_WS_PATH}?protocol={CONNECTOR_PROTOCOL_ID}&token={token}"
        ):
            pass
    assert exc.value.code == 4401


def test_phase6_external_connector_ws_ignores_dev_bypass_inputs_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            f"{CONNECTOR_WS_PATH}?protocol={CONNECTOR_PROTOCOL_ID}&dev_bypass=1",
            headers={"X-Julia-Dev-Bypass": "1"},
        ):
            pass
    assert exc.value.code == 4401


def test_phase6_external_connector_http_invoke_drives_crud_surfaces() -> None:
    headers, user_id = _auth_context("phase6-connector-http")
    runtime = get_runtime(user_id=user_id)
    token = uuid.uuid4().hex[:8]
    connector_service = cast(Any, get_connector_service())
    project = connector_service._project_service.create_project(
        user_id,
        f"Phase 6 Connector Project {token}",
        skip_quota_check=True,
        usage_event_source=None,
    )
    project_id = str(project["id"])
    agent_id = f"agent.phase6.{token}"
    tool_id = f"phase6_tool_{token}"
    view_id = ""
    vision_id = ""
    project_store = ContextStore(
        root=runtime.tool_manager.context_store.root,
        project_id=project_id,
    )
    source_file = project_store.files_dir / f"phase6-connector-vision-{token}.txt"
    source_file.parent.mkdir(parents=True, exist_ok=True)
    source_file.write_text("phase 6 vision payload", encoding="utf-8")

    try:
        created_agent = _invoke(
            headers,
            "agent.create",
            {
                "agent_id": agent_id,
                "adapter": "react",
                "name": "Phase 6 Connector Agent",
                "profile": "connector",
            },
        )
        assert created_agent["agent"]["agent_id"] == agent_id

        updated_agent = _invoke(
            headers,
            "agent.update",
            {
                "agent_id": agent_id,
                "metadata": {"owner": "phase6-connector"},
            },
        )
        assert updated_agent["agent"]["metadata"]["owner"] == "phase6-connector"

        listing = _invoke(headers, "agent.list")
        assert any(item["agent_id"] == agent_id for item in listing["agents"])

        created_tool = _invoke(
            headers,
            "tools.create",
            {
                "project_id": project_id,
                "name": tool_id,
                "description": "Phase 6 connector tool",
                "interaction_type": "configure",
                "parameters": {"value": {"type": "integer", "required": True}},
                "defaults": {"value": 7},
            },
        )
        assert created_tool["registered"] is True
        assert created_tool["tool"]["name"] == tool_id

        listed_tools = _invoke(
            headers,
            "tools.list",
            {"project_id": project_id},
        )
        assert any(item["id"] == tool_id for item in listed_tools["tools"])

        created_view = _invoke(
            headers,
            "views.create",
            {
                "name": f"Phase 6 Connector View {token}",
                "description": "saved through connector invoke",
                "state": {
                    "name": f"Phase 6 Connector View {token}",
                    "layout": {"split_ratio": 0.44},
                    "panels": {"context": {"visible": False}},
                },
            },
        )
        view_id = created_view["view_id"]
        fetched_view = _invoke(headers, "views.get", {"view_id": view_id})
        assert fetched_view["view_id"] == view_id

        created_vision = _invoke(
            headers,
            "visions.create",
            {
                "project_id": project_id,
                "location": str(source_file),
                "title": "Phase 6 Connector Vision",
                "kind": "text",
                "description": "created through connector invoke",
            },
        )
        vision_id = created_vision["vision_id"]
        fetched_vision = _invoke(
            headers,
            "visions.get",
            {"project_id": project_id, "vision_id": vision_id},
        )
        assert fetched_vision["vision_id"] == vision_id

        updated_vision = _invoke(
            headers,
            "visions.update",
            {
                "project_id": project_id,
                "vision_id": vision_id,
                "description": "updated by phase 6 connector",
                "favorite": True,
            },
        )
        assert updated_vision["favorite"] is True
    finally:
        if vision_id:
            try:
                VisionsService().delete_vision(
                    vision_id,
                    delete_file=False,
                    user_id=user_id,
                    project_id=project_id,
                )
            except Exception:
                pass
        if view_id:
            try:
                RuntimeBackboneService().delete_saved_view(view_id, user_id=user_id)
            except Exception:
                pass
        try:
            ToolsService().delete_tool(
                tool_id,
                user_id=user_id,
                project_id=project_id,
            )
        except Exception:
            pass
        try:
            AgentService().delete_agent(agent_id)
        except Exception:
            pass
        source_file.unlink(missing_ok=True)


def test_phase6_external_connector_default_space_views_are_isolated_per_user() -> None:
    owner_headers, owner_user_id = _auth_context("phase6-connector-views-owner")
    intruder_headers, intruder_user_id = _auth_context("phase6-connector-views-intruder")
    token = uuid.uuid4().hex[:8]

    created_view = _invoke(
        owner_headers,
        "views.create",
        {
            "name": f"Phase 6 Connector View {token}",
            "description": "owner scoped connector view",
            "state": {
                "name": f"Phase 6 Connector View {token}",
                "layout": {"split_ratio": 0.41},
                "panels": {"context": {"visible": True}},
            },
        },
    )
    view_id = created_view["view_id"]

    try:
        owner_listing = _invoke(owner_headers, "views.list")
        assert any(item["view_id"] == view_id for item in owner_listing["views"])

        intruder_listing = _invoke(intruder_headers, "views.list")
        assert all(item["view_id"] != view_id for item in intruder_listing["views"])

        response = client.post(
            "/api/connectors/external/invoke",
            headers=intruder_headers,
            json={"operation": "views.get", "payload": {"view_id": view_id}},
        )
        assert response.status_code == 404
    finally:
        RuntimeBackboneService().delete_saved_view(view_id, user_id=owner_user_id)
        with pytest.raises(KeyError):
            RuntimeBackboneService().get_saved_view(view_id, user_id=intruder_user_id)
