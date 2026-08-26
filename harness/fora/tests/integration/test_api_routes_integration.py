from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.persistence_service import clear_local_persistence_state
from system.settings.settings_registry import SettingsRegistry


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(tmp_path / "auth_state.json"))
    monkeypatch.setenv(
        "JULIA_PERSISTENCE_STATE_FILE",
        str(tmp_path / "persistence_state.json"),
    )
    clear_service_container()
    clear_local_persistence_state()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()


def _signup(prefix: str) -> str:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Integration User"},
    )
    assert response.status_code == 200
    token = str(response.json().get("access_token", "")).strip()
    assert token
    return token


def _auth_headers(prefix: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_signup(prefix)}"}


def test_auth_flow_signup_me_refresh_logout() -> None:
    token = _signup("integration-auth")
    headers = {"Authorization": f"Bearer {token}"}
    refresh_token = str(client.cookies.get("julia_refresh_token") or "")
    client.cookies.clear()

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert isinstance(me.json().get("user"), dict)

    refresh = client.post(
        "/api/auth/refresh",
        cookies={"julia_refresh_token": refresh_token},
    )
    assert refresh.status_code == 200
    refreshed_token = str(refresh.json().get("access_token", "")).strip()
    assert refreshed_token

    logout = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {refreshed_token}"},
    )
    assert logout.status_code == 200
    assert logout.json().get("logged_out") is True

    after_logout = client.get("/api/auth/me", headers=headers)
    assert after_logout.status_code == 401


def test_auth_refresh_requires_refresh_cookie() -> None:
    headers = _auth_headers("integration-refresh-cookie")
    client.cookies.clear()

    refresh = client.post("/api/auth/refresh", headers=headers)

    assert refresh.status_code == 401


def test_projects_crud_flow() -> None:
    headers = _auth_headers("integration-project")

    create_response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "Integration Project"},
    )
    assert create_response.status_code == 200
    project = create_response.json()["project"]
    project_id = str(project["id"])
    assert project["name"] == "Integration Project"

    listing = client.get("/api/projects", headers=headers)
    assert listing.status_code == 200
    assert any(
        item.get("id") == project_id for item in listing.json().get("projects", [])
    )

    fetched = client.get(f"/api/projects/{project_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["project"]["id"] == project_id

    updated = client.patch(
        f"/api/projects/{project_id}",
        headers=headers,
        json={"name": "Updated Integration Project"},
    )
    assert updated.status_code == 200
    assert updated.json()["project"]["name"] == "Updated Integration Project"

    deleted = client.delete(f"/api/projects/{project_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json().get("deleted") is True

    missing = client.get(f"/api/projects/{project_id}", headers=headers)
    assert missing.status_code == 404


def test_default_space_project_is_user_manageable_and_not_recreated() -> None:
    headers = _auth_headers("integration-default-space")

    create_response = client.post(
        "/api/projects",
        headers=headers,
        json={
            "name": "My Space",
            "state": {"workspace_role": "default_space"},
        },
    )
    assert create_response.status_code == 200
    project = create_response.json()["project"]
    project_id = str(project["id"])

    renamed = client.patch(
        f"/api/projects/{project_id}",
        headers=headers,
        json={"name": "Main Workspace"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["project"]["name"] == "Main Workspace"

    archived = client.post(f"/api/projects/{project_id}/archive", headers=headers)
    assert archived.status_code == 200
    assert archived.json()["project"]["archived_at"]

    deleted = client.delete(f"/api/projects/{project_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json().get("deleted") is True

    listing = client.get("/api/projects?include_archived=true", headers=headers)
    assert listing.status_code == 200
    assert listing.json().get("projects", []) == []


def test_settings_crud_flow() -> None:
    headers = _auth_headers("integration-settings")

    initial = client.get("/api/settings", headers=headers)
    assert initial.status_code == 200
    assert isinstance(initial.json().get("plugin"), dict)

    patch_response = client.patch(
        "/api/settings",
        headers=headers,
        json={"settings": {"plugin": {"tools": {"max_iterations": 7}}}},
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["plugin"]["tools"]["max_iterations"] == 7

    fetched = client.get("/api/settings", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["plugin"]["tools"]["max_iterations"] == 7

    reset_response = client.post("/api/settings/reset", headers=headers)
    assert reset_response.status_code == 200
    assert (
        reset_response.json()["plugin"]["tools"]["max_iterations"]
        == SettingsRegistry.default_payload()["plugin"]["tools"]["max_iterations"]
    )


def test_plugin_lifecycle_flow() -> None:
    headers = _auth_headers("integration-plugin")
    plugin_id = f"integration-{uuid.uuid4().hex[:8]}"

    upload = client.post(
        "/api/packages/upload",
        headers=headers,
        json={
            "id": plugin_id,
            "name": "Integration Plugin",
            "description": "Plugin for integration lifecycle testing",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
        },
    )
    assert upload.status_code == 200
    assert upload.json()["plugin"]["id"] == plugin_id
    assert upload.json()["plugin"]["installed"] is False

    installed = client.post(f"/api/packages/{plugin_id}/install", headers=headers)
    assert installed.status_code == 200
    assert installed.json()["id"] == plugin_id
    assert installed.json()["installed"] is True

    blocked_disable = client.post(f"/api/packages/{plugin_id}/disable", headers=headers)
    assert blocked_disable.status_code == 403

    blocked_enable = client.post(f"/api/packages/{plugin_id}/enable", headers=headers)
    assert blocked_enable.status_code == 403

    blocked_uninstall = client.post(
        f"/api/packages/{plugin_id}/uninstall",
        headers=headers,
    )
    assert blocked_uninstall.status_code == 403

    admin_headers = _auth_headers("integration-plugin-admin")
    admin_me = client.get("/api/auth/me", headers=admin_headers)
    assert admin_me.status_code == 200
    auth_module.grant_user_role(admin_me.json()["user"]["id"], "admin")

    disabled = client.post(f"/api/packages/{plugin_id}/disable", headers=admin_headers)
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False

    enabled = client.post(f"/api/packages/{plugin_id}/enable", headers=admin_headers)
    assert enabled.status_code == 200
    assert enabled.json()["enabled"] is True

    uninstalled = client.post(
        f"/api/packages/{plugin_id}/uninstall",
        headers=admin_headers,
    )
    assert uninstalled.status_code == 200
    assert uninstalled.json()["plugin_id"] == plugin_id
    assert uninstalled.json()["uninstalled"] is True


def test_tools_list_and_patch_flow() -> None:
    headers = _auth_headers("integration-tools")

    listing = client.get("/api/tools", headers=headers)
    assert listing.status_code == 200
    tools = listing.json().get("tools", [])
    assert isinstance(tools, list)
    assert any(item.get("id") == "read_file" for item in tools)

    target = next(item for item in tools if item.get("id") == "read_file")
    was_enabled = bool(target.get("enabled", True))

    patched = client.patch(
        "/api/tools/read_file",
        headers=headers,
        json={"enabled": not was_enabled},
    )
    assert patched.status_code == 200
    assert patched.json()["tool"]["id"] == "read_file"
    assert patched.json()["tool"]["enabled"] is (not was_enabled)

    revert = client.patch(
        "/api/tools/read_file",
        headers=headers,
        json={"enabled": was_enabled},
    )
    assert revert.status_code == 200
    assert revert.json()["tool"]["enabled"] is was_enabled


def test_phase1_tools_create_route() -> None:
    headers = _auth_headers("integration-tools-create")
    tool_name = f"integration_tool_{uuid.uuid4().hex[:8]}"
    project_response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": "Integration Tools Project"},
    )
    assert project_response.status_code == 200
    project_id = str(project_response.json()["project"]["id"])

    created = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "Integration created tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 2},
            "blueprint": {"summary": "Integration test tool"},
            "install_status": "installed",
        },
    )
    assert created.status_code == 200
    assert created.json()["registered"] is True
    assert created.json()["tool"]["name"] == tool_name
    assert created.json()["tool"]["blueprint"]["summary"] == "Integration test tool"

    tested = client.post(
        f"/api/tools/{tool_name}/test",
        headers=headers,
        params={"project_id": project_id},
        json={"arguments": {"value": 3}},
    )
    assert tested.status_code == 200
    assert tested.json()["passed"] is False
    assert tested.json()["status"] == "failed"
    assert "Permission confirmation required" in tested.json()["error"]
    assert tested.json()["tool"]["test_status"] == "failed"

    deleted = client.delete(
        f"/api/tools/{tool_name}",
        headers=headers,
        params={"project_id": project_id},
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
