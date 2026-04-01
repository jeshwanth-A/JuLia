from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dev.backend.main import app
from dev.backend.runtime import get_runtime
from dev.backend.services.agent_service import AgentService
from dev.backend.services.connector_service import (
    CONNECTOR_PROTOCOL_ID,
    CONNECTOR_WS_PATH,
)
from dev.backend.services.container import get_connector_service
from dev.backend.services.runtime_backbone_service import RuntimeBackboneService
from dev.backend.services.tools_service import ToolsService
from dev.backend.services.visions_service import VisionsService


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
    headers = _auth_headers("phase6-connector-ws")
    token = headers["Authorization"].split(" ", 1)[1]
    runtime = get_runtime()
    connector_service = get_connector_service()
    output_path = runtime.workspace_root / f"phase6-connector-{uuid.uuid4().hex[:8]}.txt"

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
            f"{CONNECTOR_WS_PATH}?protocol={CONNECTOR_PROTOCOL_ID}&token={token}"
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


def test_phase6_external_connector_http_invoke_drives_crud_surfaces() -> None:
    headers = _auth_headers("phase6-connector-http")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    project_id = f"phase6-project-{token}"
    agent_id = f"agent.phase6.{token}"
    tool_id = f"phase6_tool_{token}"
    view_id = ""
    vision_id = ""
    source_file = runtime.workspace_root / f"phase6-connector-vision-{token}.txt"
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
                    project_id=project_id,
                )
            except Exception:
                pass
        if view_id:
            try:
                RuntimeBackboneService().delete_saved_view(view_id)
            except Exception:
                pass
        try:
            ToolsService().delete_tool(tool_id, project_id=project_id)
        except Exception:
            pass
        try:
            AgentService().delete_agent(agent_id)
        except Exception:
            pass
        source_file.unlink(missing_ok=True)
