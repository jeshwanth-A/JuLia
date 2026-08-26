from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from typing import cast

from agents import AgentDefinition
from agents.adapter_contract import AgentAdapter
from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 4 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_items_crud_and_promotion_flow() -> None:
    headers = _auth_headers("phase4-items")
    project_id = f"project-{uuid.uuid4().hex[:8]}"
    session_id = f"session-{uuid.uuid4().hex[:8]}"

    created = client.post(
        "/api/items",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "kind": "plan_draft",
            "title": "Draft output",
            "content": "phase 4 draft content",
            "tags": ["draft", "api"],
            "related_tool_ids": ["read_file"],
        },
    )
    assert created.status_code == 200
    item_payload = created.json()
    item_id = item_payload["item_id"]
    assert item_payload["session_id"] == session_id
    assert item_payload["schema"] == "item_record_v1"

    listing = client.get(
        "/api/items",
        headers=headers,
        params={"project_id": project_id, "session_id": session_id},
    )
    assert listing.status_code == 200
    assert any(item["item_id"] == item_id for item in listing.json()["items"])

    promoted = client.post(
        "/api/visions/promote",
        headers=headers,
        json={
            "project_id": project_id,
            "item_id": item_id,
            "title": "Promoted draft",
            "description": "promoted from item",
            "tags": ["promoted"],
        },
    )
    assert promoted.status_code == 200
    vision_payload = promoted.json()
    vision_id = vision_payload["vision_id"]
    assert vision_payload["item_id"] == item_id
    assert vision_payload["title"] == "Promoted draft"
    assert vision_payload["project_id"] == project_id
    assert sorted(vision_payload["tags"]) == ["api", "draft", "promoted"]

    fetched = client.get(
        f"/api/visions/{vision_id}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert fetched.status_code == 200
    assert fetched.json()["vision_id"] == vision_id

    updated = client.patch(
        f"/api/visions/{vision_id}",
        headers=headers,
        params={"project_id": project_id},
        json={"description": "updated through phase 4 api", "favorite": True},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "updated through phase 4 api"
    assert updated.json()["favorite"] is True

    deleted_item = client.delete(
        f"/api/items/{item_id}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert deleted_item.status_code == 200
    assert deleted_item.json() == {"item_id": item_id, "deleted": True}


def test_vision_delete_uses_standard_error_contract() -> None:
    headers = _auth_headers("phase4-vision-delete")
    project_id = f"project-{uuid.uuid4().hex[:8]}"
    session_id = f"session-{uuid.uuid4().hex[:8]}"

    created = client.post(
        "/api/items",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "kind": "response",
            "title": "Delete me",
            "content": "temporary vision source",
        },
    )
    assert created.status_code == 200
    item_id = created.json()["item_id"]

    promoted = client.post(
        "/api/visions/promote",
        headers=headers,
        json={
            "project_id": project_id,
            "item_id": item_id,
            "title": "Delete me vision",
        },
    )
    assert promoted.status_code == 200
    vision_id = promoted.json()["vision_id"]

    deleted = client.delete(
        f"/api/visions/{vision_id}",
        headers=headers,
        params={"project_id": project_id, "delete_file": "false"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["vision_id"] == vision_id

    missing = client.get(
        f"/api/visions/{vision_id}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert missing.status_code == 404
    error = missing.json()["error"]
    assert error["code"] == "http_404"
    assert error["retryable"] is False


def test_tools_and_agent_phase4_routes_work() -> None:
    headers = _auth_headers("phase4-tools-agent")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    runtime = get_runtime()
    project_response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "Phase 4 tools project"},
    )
    assert project_response.status_code == 200
    project_id = str(project_response.json()["project"]["id"])
    tool_name = f"dynamic_tool_{uuid.uuid4().hex[:8]}"
    agent_id = f"agent.phase4.{uuid.uuid4().hex[:8]}"

    created_tool = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "Phase 4 scoped tool",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 1},
        },
    )
    assert created_tool.status_code == 200
    assert created_tool.json()["registered"] is True

    with runtime.agent_lock:
        runtime.agent_manager.register_agent(
            AgentDefinition(
                agent_id=agent_id,
                name=agent_id,
                adapter="react",
                description="Phase 4 deletable agent",
                adapter_reference={"adapter": "react"},
            ),
            adapter=cast(AgentAdapter, runtime.react_agent),
        )

    tools_response = client.get(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
    )
    assert tools_response.status_code == 200
    assert any(tool["id"] == tool_name for tool in tools_response.json()["tools"])

    deleted_tool = client.delete(
        f"/api/tools/{tool_name}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert deleted_tool.status_code == 200
    assert deleted_tool.json()["deleted"] is True
    assert deleted_tool.json()["tool_id"] == tool_name

    deleted_agent = client.delete(f"/api/agent/{agent_id}", headers=headers)
    assert deleted_agent.status_code == 200
    assert deleted_agent.json()["deleted"] is True
    assert deleted_agent.json()["agent"]["agent_id"] == agent_id


def test_phase1_tool_create_view_update_and_vision_create_routes_work() -> None:
    headers = _auth_headers("phase1-routes")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    user_id = me.json()["user"]["id"]
    project_response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "Phase 1 routes project"},
    )
    assert project_response.status_code == 200
    project_id = str(project_response.json()["project"]["id"])
    tool_name = f"phase1_tool_{uuid.uuid4().hex[:8]}"
    token = uuid.uuid4().hex[:8]

    created_tool = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "Phase 1 API-created tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 3},
        },
    )
    assert created_tool.status_code == 200
    assert created_tool.json()["registered"] is True
    assert created_tool.json()["tool"]["name"] == tool_name

    saved_view = client.post(
        "/api/runtime/views",
        headers=headers,
        json={
            "name": f"Phase1 view {token}",
            "description": "created for update test",
            "state": {
                "name": f"Phase1 view {token}",
                "layout": {"split_ratio": 0.31},
                "panels": {"context": {"visible": True}},
            },
        },
    )
    assert saved_view.status_code == 200
    view_id = saved_view.json()["view_id"]

    updated_view = client.patch(
        f"/api/runtime/views/{view_id}",
        headers=headers,
        json={
            "name": f"Phase1 view updated {token}",
            "description": "updated through patch",
            "state": {
                "name": f"Phase1 view updated {token}",
                "layout": {"split_ratio": 0.52},
                "panels": {"context": {"visible": False}},
            },
        },
    )
    assert updated_view.status_code == 200
    assert updated_view.json()["name"] == f"Phase1 view updated {token}"
    assert updated_view.json()["state"]["layout"]["split_ratio"] == 0.52

    scoped_runtime = get_runtime(user_id=user_id, project_id=project_id)
    with scoped_runtime.lock:
        project_store = scoped_runtime.tool_manager.context_store
        file_path = project_store.files_dir / f"phase1-vision-{token}.txt"
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text("phase1 vision payload", encoding="utf-8")

    created_vision = client.post(
        "/api/visions",
        headers=headers,
        json={
            "project_id": project_id,
            "location": str(file_path),
            "title": "Phase 1 created vision",
            "kind": "text",
            "description": "created through visions api",
        },
    )
    assert created_vision.status_code == 200
    created_vision_payload = created_vision.json()
    assert created_vision_payload["title"] == "Phase 1 created vision"
    assert created_vision_payload["project_id"] == project_id

    deleted_tool = client.delete(
        f"/api/tools/{tool_name}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert deleted_tool.status_code == 200
    assert deleted_tool.json()["deleted"] is True

    deleted_view = client.delete(f"/api/runtime/views/{view_id}", headers=headers)
    assert deleted_view.status_code == 200
    assert deleted_view.json()["deleted"] is True

    deleted_vision = client.delete(
        f"/api/visions/{created_vision_payload['vision_id']}",
        headers=headers,
        params={"project_id": project_id, "delete_file": "false"},
    )
    assert deleted_vision.status_code == 200
    assert deleted_vision.json()["deleted"] is True

    with scoped_runtime.lock:
        file_path.unlink(missing_ok=True)


def test_runtime_vision_create_rejects_paths_outside_managed_storage(
    tmp_path,
) -> None:
    headers = _auth_headers("phase1-runtime-vision-guard")
    project_response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "Runtime vision guard project"},
    )
    assert project_response.status_code == 200
    project_id = str(project_response.json()["project"]["id"])
    outside_file = tmp_path / "outside-runtime-vision.txt"
    outside_file.write_text("outside managed storage", encoding="utf-8")

    response = client.post(
        "/api/runtime/visions",
        headers=headers,
        json={
            "project_id": project_id,
            "location": str(outside_file),
            "title": "Blocked vision",
            "kind": "text",
        },
    )

    assert response.status_code == 403
    assert "outside the active storage boundary" in response.json()["detail"]


def test_project_scoped_storage_surfaces_are_isolated_per_user() -> None:
    owner_headers = _auth_headers("phase4-storage-owner")
    intruder_headers = _auth_headers("phase4-storage-intruder")
    project_response = client.post(
        "/api/projects",
        headers=owner_headers,
        json={"name": "Owner storage project"},
    )
    assert project_response.status_code == 200
    project_id = str(project_response.json()["project"]["id"])
    session_id = f"session-{uuid.uuid4().hex[:8]}"
    tool_name = f"isolated_tool_{uuid.uuid4().hex[:8]}"

    created_item = client.post(
        "/api/items",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "kind": "draft",
            "title": "Owner draft",
            "content": "owner-only content",
        },
    )
    assert created_item.status_code == 200
    item_id = created_item.json()["item_id"]

    promoted = client.post(
        "/api/visions/promote",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "item_id": item_id,
            "title": "Owner private vision",
        },
    )
    assert promoted.status_code == 200
    vision_id = promoted.json()["vision_id"]

    created_tool = client.post(
        "/api/tools",
        headers=owner_headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "Owner-only tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 1},
        },
    )
    assert created_tool.status_code == 200

    intruder_items = client.get(
        "/api/items",
        headers=intruder_headers,
        params={"project_id": project_id, "session_id": session_id},
    )
    assert intruder_items.status_code == 404

    intruder_vision = client.get(
        f"/api/visions/{vision_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert intruder_vision.status_code == 404

    intruder_tools = client.get(
        "/api/tools",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert intruder_tools.status_code == 404
