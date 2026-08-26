from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.marketplace_account_service import get_scoped_context_store
from harness.fora.backend.services.persistence_service import PersistenceService
from system.storage.context_store import ContextStore


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 3 User"},
    )
    assert response.status_code == 200
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user = body.get("user") or {}
    user_id = str(user.get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": name},
    )
    assert response.status_code == 200
    project = response.json()["project"]
    project_id = str(project["id"]).strip()
    assert project_id
    return project_id


def test_account_routes_cover_profile_sessions_limits_and_project_settings() -> None:
    headers, _user_id = _auth_context("phase3-account")
    project_id = _create_project(headers, "Phase 3 Account Project")

    profile = client.get("/api/account/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["user_id"]
    assert "buyer" in profile.json()["roles"]

    updated_profile = client.patch(
        "/api/account/profile",
        headers=headers,
        json={"display_name": "Phase 3 Display", "bio": "Account bio"},
    )
    assert updated_profile.status_code == 200
    assert updated_profile.json()["display_name"] == "Phase 3 Display"
    assert updated_profile.json()["bio"] == "Account bio"

    avatar = client.post(
        "/api/account/profile/avatar",
        headers=headers,
        json={
            "file_name": "avatar.png",
            "content_type": "image/png",
            "size_bytes": 128,
        },
    )
    assert avatar.status_code == 200
    assert avatar.json()["uploaded"] is True
    assert avatar.json()["avatar_url"]

    sessions = client.get("/api/account/sessions", headers=headers)
    assert sessions.status_code == 200
    assert sessions.json()["count"] >= 1
    assert sessions.json()["sessions"]

    billing = client.get("/api/account/billing", headers=headers)
    assert billing.status_code == 200
    assert billing.json()["plan"]["plan_tier"] == "free"

    usage = client.get("/api/account/usage", headers=headers)
    assert usage.status_code == 200
    assert "quota_snapshot" in usage.json()

    limits = client.get("/api/account/limits", headers=headers)
    assert limits.status_code == 200
    assert limits.json()["quota_policy"]["max_active_projects"] >= 1

    spend = client.get("/api/account/spend-summary", headers=headers)
    assert spend.status_code == 200
    assert spend.json()["marketplace_billed_cents"] == 0

    entitlements = client.get("/api/account/entitlements", headers=headers)
    assert entitlements.status_code == 200
    assert entitlements.json()["count"] == 0

    upload_check = client.post(
        "/api/account/uploads/check",
        headers=headers,
        json={
            "file_name": "notes.txt",
            "content_type": "text/plain",
            "size_bytes": 256,
            "project_id": project_id,
        },
    )
    assert upload_check.status_code == 200
    assert upload_check.json()["allowed"] is True
    assert upload_check.json()["project_id"] == project_id

    project_settings = client.get(
        f"/api/account/projects/{project_id}/settings",
        headers=headers,
    )
    assert project_settings.status_code == 200
    assert project_settings.json()["archive_state"] == "active"

    updated_settings = client.patch(
        f"/api/account/projects/{project_id}/settings",
        headers=headers,
        json={
            "default_model": "workspace",
            "default_agent": "agent.react",
            "theme": "sunrise",
            "package_activation": ["demo-package"],
        },
    )
    assert updated_settings.status_code == 200
    assert updated_settings.json()["default_agent"] == "agent.react"
    assert updated_settings.json()["theme"] == "sunrise"
    assert updated_settings.json()["package_activation"] == ["demo-package"]

    budget_policy = client.patch(
        f"/api/account/projects/{project_id}/budget-policy",
        headers=headers,
        json={
            "spend_warning_cents": 2500,
            "hard_cap_cents": 5000,
            "notification_email": True,
        },
    )
    assert budget_policy.status_code == 200
    assert budget_policy.json()["spend_warning_cents"] == 2500
    assert budget_policy.json()["hard_cap_cents"] == 5000
    assert budget_policy.json()["notification_email"] is True


def test_project_duplicate_respects_quota_and_records_usage() -> None:
    headers, user_id = _auth_context("phase3-duplicate")
    persistence = PersistenceService()
    persistence.upsert_account_plan(
        user_id,
        {"quota_overrides": {"max_active_projects": 2}},
    )

    source_project_id = _create_project(headers, "Phase 3 Duplicate Project")

    duplicated = client.post(
        f"/api/projects/{source_project_id}/duplicate",
        headers=headers,
    )
    assert duplicated.status_code == 200
    duplicated_project = duplicated.json()["project"]
    assert duplicated_project["name"] == "Phase 3 Duplicate Project (copy)"

    quota_snapshot = persistence.get_quota_snapshot(user_id)
    assert quota_snapshot["active_project_count"] == 2

    project_events = persistence.list_usage_metering_events(
        user_id,
        limit=20,
        resource_type="project",
    )
    duplicate_event = next(
        event
        for event in project_events
        if event["event_source"] == "project_duplicate"
    )
    assert duplicate_event["project_id"] == duplicated_project["id"]
    assert duplicate_event["delta_count"] == 1

    blocked = client.post(
        f"/api/projects/{source_project_id}/duplicate",
        headers=headers,
    )
    assert blocked.status_code == 403
    assert "Active project limit reached" in blocked.json()["detail"]


def test_project_owned_runtime_scope_blocks_other_users() -> None:
    owner_headers, _owner_id = _auth_context("phase3-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-intruder")
    project_id = _create_project(owner_headers, "Phase 3 Ownership Project")

    created = client.post(
        "/api/items",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "title": "Owner item",
            "content": "visible only to owner",
        },
    )
    assert created.status_code == 200
    item_id = created.json()["item_id"]

    forbidden_listing = client.get(
        "/api/items",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_listing.status_code == 404

    forbidden_item = client.get(
        f"/api/items/{item_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_item.status_code == 404

    forbidden_tool_scope = client.get(
        "/api/tools",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_tool_scope.status_code == 404


def test_project_owned_runtime_files_and_work_items_block_other_users() -> None:
    owner_headers, _owner_id = _auth_context("phase3-runtime-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-runtime-intruder")
    project_id = _create_project(owner_headers, "Phase 3 Runtime Ownership Project")

    created_file = client.post(
        "/api/runtime/files",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "filename": "owner-only.txt",
            "content": "owner runtime file",
        },
    )
    assert created_file.status_code == 200
    file_id = created_file.json()["file_id"]

    runtime = get_runtime()
    with runtime.lock:
        project_store = ContextStore(
            root=runtime.tool_manager.context_store.root,
            project_id=project_id,
        )
        work_item = project_store.create_work_item(
            title="Owner runtime work item",
            content="visible only to owner",
        )

    forbidden_file_create = client.post(
        "/api/runtime/files",
        headers=intruder_headers,
        json={
            "project_id": project_id,
            "filename": "intruder-write.txt",
            "content": "attempted cross-user write",
        },
    )
    assert forbidden_file_create.status_code == 404

    forbidden_file_listing = client.get(
        "/api/runtime/files",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_file_listing.status_code == 404

    forbidden_file = client.get(
        f"/api/runtime/files/{file_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_file.status_code == 404

    forbidden_work_items = client.get(
        "/api/runtime/work-items",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_work_items.status_code == 404

    forbidden_work_item = client.get(
        f"/api/runtime/work-items/{work_item.work_item_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_work_item.status_code == 404

    forbidden_work_item_update = client.patch(
        f"/api/runtime/work-items/{work_item.work_item_id}",
        headers=intruder_headers,
        json={"project_id": project_id, "status": "completed"},
    )
    assert forbidden_work_item_update.status_code == 404


def test_project_owned_runtime_visions_require_project_scope_and_block_other_users() -> None:
    owner_headers, _owner_id = _auth_context("phase3-runtime-vision-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-runtime-vision-intruder")
    project_id = _create_project(owner_headers, "Phase 3 Runtime Vision Ownership Project")

    created_file = client.post(
        "/api/runtime/files",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "filename": "owner-runtime-vision.txt",
            "content": "project-owned runtime vision source",
        },
    )
    assert created_file.status_code == 200
    file_id = created_file.json()["file_id"]

    promoted = client.post(
        f"/api/runtime/files/{file_id}/promote-to-vision",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "title": "Project runtime vision",
            "role": "reference",
        },
    )
    assert promoted.status_code == 200
    vision_id = promoted.json()["vision_id"]

    owner_listing = client.get(
        "/api/runtime/visions",
        headers=owner_headers,
        params={"project_id": project_id},
    )
    assert owner_listing.status_code == 200
    assert any(
        item["vision_id"] == vision_id for item in owner_listing.json()["visions"]
    )

    unscoped_owner_get = client.get(
        f"/api/runtime/visions/{vision_id}",
        headers=owner_headers,
    )
    assert unscoped_owner_get.status_code == 404

    owner_get = client.get(
        f"/api/runtime/visions/{vision_id}",
        headers=owner_headers,
        params={"project_id": project_id},
    )
    assert owner_get.status_code == 200
    assert owner_get.json()["vision_id"] == vision_id
    assert owner_get.json()["project_id"] == project_id

    owner_update = client.patch(
        f"/api/runtime/visions/{vision_id}",
        headers=owner_headers,
        json={"project_id": project_id, "description": "owner scoped update"},
    )
    assert owner_update.status_code == 200
    assert owner_update.json()["description"] == "owner scoped update"

    forbidden_listing = client.get(
        "/api/runtime/visions",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_listing.status_code == 404

    forbidden_get = client.get(
        f"/api/runtime/visions/{vision_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_get.status_code == 404

    forbidden_update = client.patch(
        f"/api/runtime/visions/{vision_id}",
        headers=intruder_headers,
        json={"project_id": project_id, "description": "intruder update"},
    )
    assert forbidden_update.status_code == 404

    forbidden_delete = client.delete(
        f"/api/runtime/visions/{vision_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_delete.status_code == 404

    deleted = client.delete(
        f"/api/runtime/visions/{vision_id}",
        headers=owner_headers,
        params={"project_id": project_id},
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    missing = client.get(
        f"/api/runtime/visions/{vision_id}",
        headers=owner_headers,
        params={"project_id": project_id},
    )
    assert missing.status_code == 404


def test_default_space_items_and_visions_are_isolated_per_user() -> None:
    owner_headers, _owner_id = _auth_context("phase3-default-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-default-intruder")

    created_item = client.post(
        "/api/items",
        headers=owner_headers,
        json={
            "title": "Owner default item",
            "content": "owner-only default content",
        },
    )
    assert created_item.status_code == 200
    item_id = created_item.json()["item_id"]

    owner_items = client.get("/api/items", headers=owner_headers)
    assert owner_items.status_code == 200
    assert any(item["item_id"] == item_id for item in owner_items.json()["items"])

    intruder_items = client.get("/api/items", headers=intruder_headers)
    assert intruder_items.status_code == 200
    assert all(item["item_id"] != item_id for item in intruder_items.json()["items"])

    intruder_item = client.get(f"/api/items/{item_id}", headers=intruder_headers)
    assert intruder_item.status_code == 404

    promoted = client.post(
        "/api/visions/promote",
        headers=owner_headers,
        json={
            "item_id": item_id,
            "title": "Owner default vision",
        },
    )
    assert promoted.status_code == 200
    vision_id = promoted.json()["vision_id"]

    intruder_promote = client.post(
        "/api/visions/promote",
        headers=intruder_headers,
        json={
            "item_id": item_id,
            "title": "Intruder vision",
        },
    )
    assert intruder_promote.status_code == 404

    owner_visions = client.get("/api/visions", headers=owner_headers)
    assert owner_visions.status_code == 200
    assert any(
        item["vision_id"] == vision_id for item in owner_visions.json()["visions"]
    )

    intruder_visions = client.get("/api/visions", headers=intruder_headers)
    assert intruder_visions.status_code == 200
    assert all(
        item["vision_id"] != vision_id for item in intruder_visions.json()["visions"]
    )

    intruder_vision = client.get(
        f"/api/visions/{vision_id}",
        headers=intruder_headers,
    )
    assert intruder_vision.status_code == 404


def test_default_space_runtime_resources_are_isolated_per_user() -> None:
    owner_headers, owner_id = _auth_context("phase3-default-runtime-owner")
    intruder_headers, intruder_id = _auth_context("phase3-default-runtime-intruder")

    created_file = client.post(
        "/api/runtime/files",
        headers=owner_headers,
        json={
            "filename": "owner-default.txt",
            "content": "owner-only runtime file",
        },
    )
    assert created_file.status_code == 200
    file_id = created_file.json()["file_id"]

    tool_name = f"phase3_default_tool_{uuid.uuid4().hex[:8]}"
    created_tool = client.post(
        "/api/tools",
        headers=owner_headers,
        json={
            "name": tool_name,
            "description": "Owner-only default tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 5},
        },
    )
    assert created_tool.status_code == 200

    saved_view = client.post(
        "/api/runtime/views",
        headers=owner_headers,
        json={
            "name": "Owner default view",
            "state": {
                "name": "Owner default view",
                "layout": {"split_ratio": 0.42},
                "panels": {"context": {"visible": True}},
            },
        },
    )
    assert saved_view.status_code == 200
    view_id = saved_view.json()["view_id"]

    owner_store = get_scoped_context_store(owner_id)
    intruder_store = get_scoped_context_store(intruder_id)
    owner_action = owner_store.create_action_log(
        tool_name="read_file",
        output={"ok": True},
    )
    intruder_action = intruder_store.create_action_log(
        tool_name="read_file",
        output={"ok": True},
    )
    owner_checkpoint = owner_store.create_job_checkpoint(
        job_id="phase3-default-job",
        state={"owner": True},
    )
    intruder_checkpoint = intruder_store.create_job_checkpoint(
        job_id="phase3-default-job",
        state={"owner": False},
    )

    owner_files = client.get("/api/runtime/files", headers=owner_headers)
    assert owner_files.status_code == 200
    assert any(item["file_id"] == file_id for item in owner_files.json()["files"])

    intruder_files = client.get("/api/runtime/files", headers=intruder_headers)
    assert intruder_files.status_code == 200
    assert all(item["file_id"] != file_id for item in intruder_files.json()["files"])

    intruder_file = client.get(
        f"/api/runtime/files/{file_id}",
        headers=intruder_headers,
    )
    assert intruder_file.status_code == 404

    owner_tools = client.get("/api/tools", headers=owner_headers)
    assert owner_tools.status_code == 200
    assert any(item["name"] == tool_name for item in owner_tools.json()["tools"])

    intruder_tools = client.get("/api/tools", headers=intruder_headers)
    assert intruder_tools.status_code == 200
    assert all(item["name"] != tool_name for item in intruder_tools.json()["tools"])

    intruder_tool_update = client.patch(
        f"/api/tools/{tool_name}",
        headers=intruder_headers,
        json={"enabled": False},
    )
    assert intruder_tool_update.status_code == 404

    owner_views = client.get("/api/runtime/views", headers=owner_headers)
    assert owner_views.status_code == 200
    assert any(item["view_id"] == view_id for item in owner_views.json()["views"])

    intruder_views = client.get("/api/runtime/views", headers=intruder_headers)
    assert intruder_views.status_code == 200
    assert all(item["view_id"] != view_id for item in intruder_views.json()["views"])

    intruder_view = client.get(
        f"/api/runtime/views/{view_id}",
        headers=intruder_headers,
    )
    assert intruder_view.status_code == 404

    owner_actions = client.get("/api/runtime/action-logs", headers=owner_headers)
    assert owner_actions.status_code == 200
    assert any(
        item["action_id"] == owner_action.action_id
        for item in owner_actions.json()["action_logs"]
    )
    assert all(
        item["action_id"] != intruder_action.action_id
        for item in owner_actions.json()["action_logs"]
    )

    intruder_actions = client.get("/api/runtime/action-logs", headers=intruder_headers)
    assert intruder_actions.status_code == 200
    assert any(
        item["action_id"] == intruder_action.action_id
        for item in intruder_actions.json()["action_logs"]
    )
    assert all(
        item["action_id"] != owner_action.action_id
        for item in intruder_actions.json()["action_logs"]
    )

    intruder_owner_action = client.get(
        f"/api/runtime/action-logs/{owner_action.action_id}",
        headers=intruder_headers,
    )
    assert intruder_owner_action.status_code == 404

    owner_checkpoints = client.get(
        "/api/runtime/job-checkpoints/phase3-default-job",
        headers=owner_headers,
    )
    assert owner_checkpoints.status_code == 200
    assert any(
        item["checkpoint_id"] == owner_checkpoint["checkpoint_id"]
        for item in owner_checkpoints.json()["checkpoints"]
    )
    assert all(
        item["checkpoint_id"] != intruder_checkpoint["checkpoint_id"]
        for item in owner_checkpoints.json()["checkpoints"]
    )

    intruder_checkpoints = client.get(
        "/api/runtime/job-checkpoints/phase3-default-job",
        headers=intruder_headers,
    )
    assert intruder_checkpoints.status_code == 200
    assert any(
        item["checkpoint_id"] == intruder_checkpoint["checkpoint_id"]
        for item in intruder_checkpoints.json()["checkpoints"]
    )
    assert all(
        item["checkpoint_id"] != owner_checkpoint["checkpoint_id"]
        for item in intruder_checkpoints.json()["checkpoints"]
    )

    intruder_owner_checkpoint = client.get(
        f"/api/runtime/job-checkpoints/record/{owner_checkpoint['checkpoint_id']}",
        headers=intruder_headers,
    )
    assert intruder_owner_checkpoint.status_code == 404


def test_project_owned_tool_management_surfaces_block_other_users() -> None:
    owner_headers, _owner_id = _auth_context("phase3-tool-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-tool-intruder")
    project_id = _create_project(owner_headers, "Phase 3 Tool Ownership Project")
    tool_name = f"phase3_tool_{uuid.uuid4().hex[:8]}"

    created = client.post(
        "/api/tools",
        headers=owner_headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "Owner-only project tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 3},
        },
    )
    assert created.status_code == 200
    assert created.json()["tool"]["name"] == tool_name

    owner_agent_listing = client.get(
        "/api/agent/tools",
        headers=owner_headers,
        params={"project_id": project_id},
    )
    assert owner_agent_listing.status_code == 200
    assert any(
        item["name"] == tool_name
        for item in owner_agent_listing.json().get("tools", [])
    )

    forbidden_agent_listing = client.get(
        "/api/agent/tools",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_agent_listing.status_code == 404

    forbidden_connector_list = client.post(
        "/api/connectors/external/invoke",
        headers=intruder_headers,
        json={
            "operation": "tools.list",
            "payload": {"project_id": project_id},
        },
    )
    assert forbidden_connector_list.status_code == 404

    forbidden_connector_create = client.post(
        "/api/connectors/external/invoke",
        headers=intruder_headers,
        json={
            "operation": "tools.create",
            "payload": {
                "project_id": project_id,
                "name": f"{tool_name}_intruder",
                "description": "Cross-user write attempt",
                "interaction_type": "configure",
                "parameters": {"value": {"type": "integer", "required": True}},
            },
        },
    )
    assert forbidden_connector_create.status_code == 404

    forbidden_connector_update = client.post(
        "/api/connectors/external/invoke",
        headers=intruder_headers,
        json={
            "operation": "tools.update",
            "payload": {
                "project_id": project_id,
                "tool_id": tool_name,
                "enabled": False,
            },
        },
    )
    assert forbidden_connector_update.status_code == 404

    forbidden_connector_delete = client.post(
        "/api/connectors/external/invoke",
        headers=intruder_headers,
        json={
            "operation": "tools.delete",
            "payload": {
                "project_id": project_id,
                "tool_id": tool_name,
            },
        },
    )
    assert forbidden_connector_delete.status_code == 404


def test_project_owned_visions_block_other_users() -> None:
    owner_headers, _owner_id = _auth_context("phase3-vision-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-vision-intruder")
    project_id = _create_project(owner_headers, "Phase 3 Vision Ownership Project")

    created_item = client.post(
        "/api/items",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "title": "Owner vision source",
            "content": "owner-only vision source",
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
            "title": "Owner-only vision",
        },
    )
    assert promoted.status_code == 200
    vision_id = promoted.json()["vision_id"]

    forbidden_listing = client.get(
        "/api/visions",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_listing.status_code == 404

    forbidden_get = client.get(
        f"/api/visions/{vision_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_get.status_code == 404

    forbidden_update = client.patch(
        f"/api/visions/{vision_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
        json={"description": "intruder edit"},
    )
    assert forbidden_update.status_code == 404

    forbidden_delete = client.delete(
        f"/api/visions/{vision_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_delete.status_code == 404

    forbidden_promote = client.post(
        "/api/visions/promote",
        headers=intruder_headers,
        json={
            "project_id": project_id,
            "item_id": item_id,
            "title": "intruder vision",
        },
    )
    assert forbidden_promote.status_code == 404


def test_private_listing_visibility_and_paid_entitlement_gate() -> None:
    seller_headers, seller_id = _auth_context("phase3-seller")
    buyer_headers, buyer_id = _auth_context("phase3-buyer")
    plugin_id = f"phase3-package-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()

    uploaded = client.post(
        "/api/packages/upload",
        headers=seller_headers,
        json={
            "id": plugin_id,
            "name": "Phase 3 Package",
            "description": "Private draft listing",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": 1500,
        },
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["plugin"]["id"] == plugin_id

    me_after_upload = client.get("/api/auth/me", headers=seller_headers)
    assert me_after_upload.status_code == 200
    assert me_after_upload.json()["user"]["is_seller"] is True

    seller_marketplace = client.get(
        "/api/packages/marketplace",
        headers=seller_headers,
        params={"per_page": 100},
    )
    assert seller_marketplace.status_code == 200
    seller_items = seller_marketplace.json()["items"]
    seller_listing = next(item for item in seller_items if item["id"] == plugin_id)
    assert seller_listing["visibility"] == "private"
    assert seller_listing["approval_state"] == "draft"

    buyer_marketplace = client.get(
        "/api/packages/marketplace",
        headers=buyer_headers,
        params={"per_page": 100},
    )
    assert buyer_marketplace.status_code == 200
    assert all(item["id"] != plugin_id for item in buyer_marketplace.json()["items"])

    persistence.upsert_plugin_marketplace_item(
        plugin_id,
        {
            "plugin_id": plugin_id,
            "price_cents": 1500,
            "currency": "usd",
            "download_url": "",
            "uploaded_by": seller_listing["uploaded_by"],
            "uploaded_at": seller_listing["uploaded_at"],
            "signature_sha256": seller_listing["signature_sha256"],
            "compatibility": seller_listing["compatibility"],
            "visibility": "public",
            "approval_state": "published",
            "seller_user_id": seller_id,
            "seller_display_name": seller_listing["seller_display_name"],
            "finance_state": seller_listing["finance_state"],
            "moderation_state": {"state": "approved"},
        },
    )

    public_marketplace = client.get(
        "/api/packages/marketplace",
        headers=buyer_headers,
        params={"per_page": 100},
    )
    assert public_marketplace.status_code == 200
    public_listing = next(
        item for item in public_marketplace.json()["items"] if item["id"] == plugin_id
    )
    assert public_listing["requires_purchase"] is True
    assert public_listing["has_access"] is False

    blocked_install = client.post(
        f"/api/packages/{plugin_id}/install",
        headers=buyer_headers,
    )
    assert blocked_install.status_code == 403

    persistence.upsert_entitlement(
        buyer_id,
        plugin_id,
        {
            "status": "active",
        },
    )

    buyer_entitlements = client.get("/api/account/entitlements", headers=buyer_headers)
    assert buyer_entitlements.status_code == 200
    assert any(
        row["listing_id"] == plugin_id
        for row in buyer_entitlements.json()["entitlements"]
    )

    installed = client.post(
        f"/api/packages/{plugin_id}/install",
        headers=buyer_headers,
    )
    assert installed.status_code == 200
    assert installed.json()["id"] == plugin_id
    assert installed.json()["installed"] is True


def test_runtime_package_mutations_require_admin() -> None:
    buyer_headers, _buyer_id = _auth_context("phase3-package-admin-boundary")
    blocked_paths = [
        "/api/packages/base-tools/disable",
        "/api/packages/base-tools/enable",
        "/api/packages/base-tools/uninstall",
        "/api/packages/base-tools/rollback",
        "/api/packages/preset/preset-default/apply",
    ]

    for path in blocked_paths:
        response = client.post(path, headers=buyer_headers)
        assert response.status_code == 403
        assert "Admin access is required for runtime package management." in (
            response.json()["detail"]
        )
