from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime


client = TestClient(app)


@pytest.fixture(autouse=True)
def _runtime_scope_env(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Runtime Scope User"},
    )
    assert response.status_code == 200
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user_id = str((body.get("user") or {}).get("id", "")).strip()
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


def test_runtime_cache_scopes_live_state_by_user_and_project() -> None:
    token = uuid.uuid4().hex[:8]
    user_id = f"runtime-scope-user-{token}"
    other_user_id = f"runtime-scope-other-{token}"
    project_a_id = f"runtime-project-a-{token}"
    project_b_id = f"runtime-project-b-{token}"

    user_default = get_runtime(user_id=user_id)
    assert user_default is get_runtime(user_id=user_id)

    user_project_a = get_runtime(
        user_id=user_id,
        project_id=project_a_id,
    )
    user_project_b = get_runtime(
        user_id=user_id,
        project_id=project_b_id,
    )
    other_user = get_runtime(user_id=other_user_id)

    with user_default.lock:
        user_default.activate_model("table")
        user_default.view_manager.apply_view_state(
            {
                "name": "User Default View",
                "layout": {"split_ratio": 0.23},
            },
            actor="system",
            activate=True,
            commit_template=False,
        )

    with user_project_a.lock:
        user_project_a.activate_model("shelf")
        user_project_a.view_manager.apply_view_state(
            {
                "name": "Project A View",
                "layout": {"split_ratio": 0.61},
            },
            actor="system",
            activate=True,
            commit_template=False,
        )

    with user_project_b.lock:
        assert user_project_b.active_model_id == "chair"
        assert user_project_b.view_manager.get_active_view() is not None

    with other_user.lock:
        assert other_user.active_model_id == "chair"
        assert other_user.view_manager.get_active_view() is not None

    assert user_default.active_model_id == "table"
    assert user_project_a.active_model_id == "shelf"
    assert user_project_b.active_model_id == "chair"
    assert other_user.active_model_id == "chair"

    assert user_default.view_manager.get_active_view().name == "User Default View"
    assert (
        user_default.view_manager.get_active_view().layout.split_ratio == 0.23
    )
    assert user_project_a.view_manager.get_active_view().name == "Project A View"
    assert (
        user_project_a.view_manager.get_active_view().layout.split_ratio == 0.61
    )
    assert user_project_b.view_manager.get_active_view().name != "Project A View"
    assert other_user.view_manager.get_active_view().name != "User Default View"


def test_workspace_state_endpoint_isolated_by_user_and_project() -> None:
    owner_headers, _owner_user_id = _auth_context("runtime-scope-owner")
    intruder_headers, _intruder_user_id = _auth_context("runtime-scope-intruder")
    project_a = _create_project(owner_headers, "Runtime Scope Project A")
    project_b = _create_project(owner_headers, "Runtime Scope Project B")

    owner_default = client.patch(
        "/api/runtime/workspace-state",
        headers=owner_headers,
        json={
            "state": {
                "name": "Owner Default Runtime View",
                "layout": {"split_ratio": 0.27},
                "sidebar": {"active_tab": "settings"},
            },
        },
    )
    assert owner_default.status_code == 200

    intruder_state = client.get(
        "/api/runtime/workspace-state",
        headers=intruder_headers,
    )
    assert intruder_state.status_code == 200
    intruder_payload = intruder_state.json()
    assert intruder_payload["view"]["name"] != "Owner Default Runtime View"
    assert intruder_payload["view"]["layout"]["split_ratio"] != 0.27

    project_a_state = client.patch(
        "/api/runtime/workspace-state",
        headers=owner_headers,
        json={
            "project_id": project_a,
            "state": {
                "name": "Owner Project A View",
                "layout": {"split_ratio": 0.41},
                "sidebar": {"active_tab": "visions"},
            },
        },
    )
    assert project_a_state.status_code == 200

    project_b_state = client.patch(
        "/api/runtime/workspace-state",
        headers=owner_headers,
        json={
            "project_id": project_b,
            "state": {
                "name": "Owner Project B View",
                "layout": {"split_ratio": 0.73},
                "sidebar": {"active_tab": "files"},
            },
        },
    )
    assert project_b_state.status_code == 200

    owner_default_state = client.get(
        "/api/runtime/workspace-state",
        headers=owner_headers,
    )
    scoped_project_a_state = client.get(
        "/api/runtime/workspace-state",
        headers=owner_headers,
        params={"project_id": project_a},
    )
    scoped_project_b_state = client.get(
        "/api/runtime/workspace-state",
        headers=owner_headers,
        params={"project_id": project_b},
    )

    assert owner_default_state.status_code == 200
    assert scoped_project_a_state.status_code == 200
    assert scoped_project_b_state.status_code == 200

    owner_default_payload = owner_default_state.json()
    project_a_payload = scoped_project_a_state.json()
    project_b_payload = scoped_project_b_state.json()

    assert owner_default_payload["view"]["name"] == "Owner Default Runtime View"
    assert owner_default_payload["view"]["layout"]["split_ratio"] == 0.27
    assert owner_default_payload["view"]["sidebar"]["active_tab"] == "settings"

    assert project_a_payload["view"]["name"] == "Owner Project A View"
    assert project_a_payload["view"]["layout"]["split_ratio"] == 0.41
    assert project_a_payload["view"]["sidebar"]["active_tab"] == "visions"

    assert project_b_payload["view"]["name"] == "Owner Project B View"
    assert project_b_payload["view"]["layout"]["split_ratio"] == 0.73
    assert project_b_payload["view"]["sidebar"]["active_tab"] == "files"


def test_model_selection_isolated_by_user() -> None:
    owner_headers, _owner_user_id = _auth_context("runtime-scope-model-owner")
    intruder_headers, _intruder_user_id = _auth_context("runtime-scope-model-intruder")

    initial_owner = client.get("/api/models", headers=owner_headers)
    initial_intruder = client.get("/api/models", headers=intruder_headers)

    assert initial_owner.status_code == 200
    assert initial_intruder.status_code == 200
    assert next(
        model["active"]
        for model in initial_owner.json()["models"]
        if model["id"] == "chair"
    )
    assert next(
        model["active"]
        for model in initial_intruder.json()["models"]
        if model["id"] == "chair"
    )

    owner_table = client.get("/api/models/table", headers=owner_headers)
    assert owner_table.status_code == 200

    owner_models = client.get("/api/models", headers=owner_headers)
    intruder_models = client.get("/api/models", headers=intruder_headers)

    assert owner_models.status_code == 200
    assert intruder_models.status_code == 200
    assert next(
        model["active"] for model in owner_models.json()["models"] if model["id"] == "table"
    )
    assert next(
        model["active"] for model in intruder_models.json()["models"] if model["id"] == "chair"
    )
    assert not next(
        model["active"] for model in intruder_models.json()["models"] if model["id"] == "table"
    )


def test_settings_endpoint_isolated_by_user() -> None:
    owner_headers, _owner_user_id = _auth_context("runtime-scope-settings-owner")
    intruder_headers, _intruder_user_id = _auth_context(
        "runtime-scope-settings-intruder"
    )

    owner_update = client.patch(
        "/api/settings",
        headers=owner_headers,
        json={
            "settings": {
                "core": {"theme": "night"},
                "plugin": {
                    "providers": {"openai": {"api_key": "owner-secret-key"}},
                    "tools": {"permissions": {"shell_command": "allow"}},
                },
            }
        },
    )
    assert owner_update.status_code == 200
    owner_payload = owner_update.json()
    assert owner_payload["core"]["theme"] == "night"
    assert owner_payload["plugin"]["providers"]["openai"]["api_key"] == "owner-secret-key"
    assert (
        owner_payload["plugin"]["tools"]["permissions"]["shell_command"] == "allow"
    )

    intruder_settings = client.get("/api/settings", headers=intruder_headers)
    assert intruder_settings.status_code == 200
    intruder_payload = intruder_settings.json()
    assert intruder_payload["core"]["theme"] == "julia"
    assert intruder_payload["plugin"]["providers"]["openai"]["api_key"] == ""
    intruder_permissions = intruder_payload["plugin"]["tools"]["permissions"]
    assert intruder_permissions.get("shell_command") is None
    assert intruder_permissions.get("*") == "ask"


def test_package_install_updates_only_the_requesting_users_runtime() -> None:
    owner_headers, owner_user_id = _auth_context("runtime-scope-package-owner")
    intruder_headers, intruder_user_id = _auth_context("runtime-scope-package-intruder")
    plugin_id = f"runtime-package-{uuid.uuid4().hex[:8]}"

    uploaded = client.post(
        "/api/packages/upload",
        headers=owner_headers,
        json={
            "id": plugin_id,
            "name": "Runtime Scoped Package",
            "description": "Ensures package activation follows the caller runtime.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
        },
    )
    assert uploaded.status_code == 200

    installed = client.post(
        f"/api/packages/{plugin_id}/install",
        headers=owner_headers,
    )
    assert installed.status_code == 200
    assert installed.json()["enabled"] is True

    owner_runtime = get_runtime(user_id=owner_user_id)
    intruder_runtime = get_runtime(user_id=intruder_user_id)

    with owner_runtime.lock:
        owner_enabled = owner_runtime.settings_registry.get("plugins.enabled", [])
    with intruder_runtime.lock:
        intruder_enabled = intruder_runtime.settings_registry.get("plugins.enabled", [])

    assert plugin_id in owner_enabled
    assert plugin_id not in intruder_enabled

    owner_listing = client.get("/api/packages", headers=owner_headers)
    intruder_listing = client.get("/api/packages", headers=intruder_headers)

    assert owner_listing.status_code == 200
    assert intruder_listing.status_code == 200

    owner_plugin = next(
        item
        for item in owner_listing.json()["packages"]
        if item["id"] == plugin_id
    )
    intruder_plugin = next(
        item
        for item in intruder_listing.json()["packages"]
        if item["id"] == plugin_id
    )

    assert owner_plugin["enabled"] is True
    assert intruder_plugin["enabled"] is False


def test_project_lifecycle_uses_user_scoped_runtime() -> None:
    owner_headers, _owner_user_id = _auth_context("runtime-scope-project-owner")
    intruder_headers, _intruder_user_id = _auth_context(
        "runtime-scope-project-intruder"
    )

    created = client.post(
        "/api/projects",
        headers=owner_headers,
        json={"name": "Owner Table Project", "model_type": "table"},
    )
    assert created.status_code == 200
    owner_project = created.json()["project"]
    owner_project_id = str(owner_project["id"]).strip()
    assert owner_project["model_type"] == "table"
    assert owner_project_id

    initial_intruder_models = client.get("/api/models", headers=intruder_headers)
    assert initial_intruder_models.status_code == 200
    assert next(
        model["active"]
        for model in initial_intruder_models.json()["models"]
        if model["id"] == "chair"
    )

    loaded = client.post(
        f"/api/projects/{owner_project_id}/load",
        headers=owner_headers,
    )
    assert loaded.status_code == 200
    assert loaded.json()["loaded_model"] == "table"

    owner_models = client.get("/api/models", headers=owner_headers)
    intruder_models = client.get("/api/models", headers=intruder_headers)
    assert owner_models.status_code == 200
    assert intruder_models.status_code == 200
    assert next(
        model["active"] for model in owner_models.json()["models"] if model["id"] == "table"
    )
    assert next(
        model["active"] for model in intruder_models.json()["models"] if model["id"] == "chair"
    )
    assert not next(
        model["active"] for model in intruder_models.json()["models"] if model["id"] == "table"
    )

    intruder_project = client.post(
        "/api/projects",
        headers=intruder_headers,
        json={"name": "Intruder Default Project"},
    )
    assert intruder_project.status_code == 200
    assert intruder_project.json()["project"]["model_type"] == "chair"
