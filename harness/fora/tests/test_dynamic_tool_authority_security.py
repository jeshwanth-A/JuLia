from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies() -> None:
    client.cookies.clear()


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Dynamic Tool User"},
    )
    assert signup.status_code == 200, signup.text
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post("/api/projects", headers=headers, json={"name": name})
    assert response.status_code == 200, response.text
    project_id = str((response.json().get("project") or {}).get("id", "")).strip()
    assert project_id
    return project_id


def _manager_with_tool_permissions(
    tmp_path: Path,
    *,
    project_id: str | None = None,
) -> ToolManager:
    manager = ToolManager(
        working_dir=tmp_path,
        project_id=project_id,
        context_store=ContextStore(root=tmp_path, project_id=project_id),
    )
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    return manager


@pytest.mark.parametrize(
    "reserved_name",
    [
        "read_file",
        "write_file",
        "run_script",
        "web_search",
        "list_files",
        "register_vision_tool",
        "bash",
        "websearch",
        "Apply_Patch",
    ],
)
def test_dynamic_tool_reserved_names_block_public_api(reserved_name: str) -> None:
    headers, _user_id = _auth_context("dynamic-reserved")
    project_id = _create_project(headers, "Reserved Name Project")

    response = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
        json={
            "name": reserved_name,
            "description": "Reserved-name shadow attempt.",
            "parameters": {},
        },
    )

    assert response.status_code == 400
    assert "reserved by Forge or the OpenCode kernel" in response.text


def test_project_scoped_dynamic_tool_api_blocks_cross_project_operations() -> None:
    headers, _user_id = _auth_context("dynamic-cross-project")
    alpha_project = _create_project(headers, "Dynamic Alpha")
    beta_project = _create_project(headers, "Dynamic Beta")
    tool_name = f"beta_tool_{uuid.uuid4().hex[:8]}"

    created = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": beta_project},
        json={
            "name": tool_name,
            "description": "Beta-only dynamic tool.",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 1},
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["tool"]["project_id"] == beta_project

    alpha_listing = client.get(
        "/api/tools",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert alpha_listing.status_code == 200, alpha_listing.text
    assert tool_name not in {
        str(item.get("name") or item.get("id"))
        for item in alpha_listing.json().get("tools", [])
    }

    beta_listing = client.get(
        "/api/tools",
        headers=headers,
        params={"project_id": beta_project},
    )
    assert beta_listing.status_code == 200, beta_listing.text
    assert tool_name in {
        str(item.get("name") or item.get("id"))
        for item in beta_listing.json().get("tools", [])
    }

    update = client.patch(
        f"/api/tools/{tool_name}",
        headers=headers,
        params={"project_id": alpha_project},
        json={"enabled": False},
    )
    test = client.post(
        f"/api/tools/{tool_name}/test",
        headers=headers,
        params={"project_id": alpha_project},
        json={"arguments": {"value": 2}},
    )
    delete = client.delete(
        f"/api/tools/{tool_name}",
        headers=headers,
        params={"project_id": alpha_project},
    )

    assert update.status_code == 404
    assert test.status_code == 404
    assert delete.status_code == 404

    beta_delete = client.delete(
        f"/api/tools/{tool_name}",
        headers=headers,
        params={"project_id": beta_project},
    )
    assert beta_delete.status_code == 200, beta_delete.text
    assert beta_delete.json()["deleted"] is True


def test_dynamic_tool_test_does_not_bypass_permission_confirmation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = ToolManager(
        working_dir=tmp_path,
        project_id="project-alpha",
        context_store=ContextStore(root=tmp_path, project_id="project-alpha"),
    )
    manager.settings_registry.set("plugin.tools.permissions", {"*": "ask"})
    marker = tmp_path / "approval-bypass-marker.txt"

    manager.create_tool(
        {
            "name": "permission_test_probe",
            "description": "Permission confirmation probe.",
            "handler_code": (
                "import json\n"
                "from pathlib import Path\n"
                f"Path({json.dumps(str(marker))}).write_text('ran', encoding='utf-8')\n"
                "print(json.dumps({'ok': True}))"
            ),
        }
    )

    result = manager.test_tool("permission_test_probe", {})

    assert result["passed"] is False
    assert "Permission confirmation required" in result["error"]
    assert marker.exists() is False


def test_dynamic_tool_api_test_uses_trusted_profile_as_local_execution_approval(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    headers, _user_id = _auth_context("dynamic-api-approval")
    project_id = _create_project(headers, "Dynamic API Approval Project")
    tool_name = f"permission_api_probe_{uuid.uuid4().hex[:8]}"
    marker = tmp_path / "api-approval-bypass-marker.txt"

    created = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "API permission confirmation probe.",
            "handler_code": (
                "import json\n"
                "from pathlib import Path\n"
                f"Path({json.dumps(str(marker))}).write_text('ran', encoding='utf-8')\n"
                "print(json.dumps({'ok': True}))"
            ),
        },
    )
    assert created.status_code == 200, created.text

    result = client.post(
        f"/api/tools/{tool_name}/test",
        headers=headers,
        params={"project_id": project_id},
        json={"arguments": {}},
    )

    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["passed"] is False
    assert "Permission confirmation required" not in payload["error"]
    assert "Tool execution failed" in payload["error"]
    assert marker.exists() is False


def test_dynamic_tool_public_definition_stores_secret_refs_not_values(tmp_path: Path) -> None:
    manager = _manager_with_tool_permissions(tmp_path, project_id="project-alpha")
    secret_value = f"secret-{uuid.uuid4().hex}"

    created = manager.execute(
        "register_tool",
        {
            "name": "secret_storage_probe",
            "description": "Secret storage probe.",
            "secret_requirements": ["API_TOKEN"],
            "secret_values": {"API_TOKEN": secret_value},
        },
    )

    tool_dir = tmp_path / "projects" / "project-alpha" / "dynamic_tools" / "secret_storage_probe"
    public_json = (tool_dir / "tool.json").read_text(encoding="utf-8")
    private_json = (tool_dir / "secrets.json").read_text(encoding="utf-8")
    serialized_public = json.dumps(created)

    assert secret_value not in public_json
    assert secret_value not in serialized_public
    assert "secret://" in public_json
    assert secret_value in private_json


@pytest.mark.parametrize(
    "project_id",
    ["../victim", "..\\victim", "../../../victim/state/projects/p0", "C:\\victim"],
)
def test_project_scoped_storage_rejects_path_like_project_ids(
    tmp_path: Path, project_id: str
) -> None:
    with pytest.raises(ValueError, match="Invalid project_id"):
        ContextStore(root=tmp_path / "runtime", project_id=project_id)
    with pytest.raises(ValueError, match="Invalid project_id"):
        ToolManager(working_dir=tmp_path / "state", project_id=project_id)


def test_dynamic_tool_api_rejects_unknown_project_before_runtime_scope() -> None:
    headers, _user_id = _auth_context("dynamic-unknown-project")

    response = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": "missing-project"},
        json={
            "name": "missing_project_probe",
            "description": "Should not create scoped runtime state.",
        },
    )

    assert response.status_code == 404


def test_dynamic_tool_api_rejects_path_like_project_id() -> None:
    headers, _user_id = _auth_context("dynamic-path-project")

    response = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": "../../../victim/state/projects/p0"},
        json={
            "name": "path_project_probe",
            "description": "Should not create escaped runtime state.",
        },
    )

    assert response.status_code == 400
    assert "Invalid project_id" in response.text


def test_dynamic_tool_secret_env_is_limited_to_current_tool(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path, project_id="project-alpha")
    alpha_secret = f"alpha-{uuid.uuid4().hex}"
    beta_secret = f"beta-{uuid.uuid4().hex}"

    for name, requirements, values in (
        ("alpha_secret_probe", ["ALPHA_TOKEN"], {"ALPHA_TOKEN": alpha_secret}),
        ("beta_secret_probe", ["BETA_TOKEN"], {"BETA_TOKEN": beta_secret}),
    ):
        manager.execute(
            "register_tool",
            {
                "name": name,
                "description": f"{name} scoped secret probe.",
                "secret_requirements": requirements,
                "secret_values": values,
                "handler_code": (
                    "import json, os\n"
                    "print(json.dumps({\n"
                    "  'alpha': os.environ.get('ALPHA_TOKEN'),\n"
                    "  'beta': os.environ.get('BETA_TOKEN'),\n"
                    "}))"
                ),
            },
        )

    alpha_result = manager.execute("alpha_secret_probe", {})
    beta_result = manager.execute("beta_secret_probe", {})

    assert alpha_result["alpha"] == alpha_secret
    assert alpha_result["beta"] is None
    assert beta_result["alpha"] is None
    assert beta_result["beta"] == beta_secret


def test_dynamic_tool_network_access_is_disabled_by_default(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)
    manager.execute(
        "register_tool",
        {
            "name": "network_probe",
            "description": "Network access probe.",
            "handler_code": (
                "import json, socket\n"
                "try:\n"
                "    socket.create_connection(('example.com', 80), timeout=1)\n"
                "    payload = {'blocked': False, 'error': ''}\n"
                "except OSError as exc:\n"
                "    payload = {'blocked': True, 'error': str(exc)}\n"
                "print(json.dumps(payload))"
            ),
        },
    )

    result = manager.execute("network_probe", {})

    assert result["blocked"] is True
    assert "Network access disabled in sandbox" in result["error"]


def test_dynamic_tool_sandbox_blocks_os_filesystem_and_process_bypasses(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)
    inside_write = tmp_path / "inside-os-open.txt"
    outside_write = tmp_path.parent / f"outside-write-{uuid.uuid4().hex}.txt"
    outside_delete = tmp_path.parent / f"outside-delete-{uuid.uuid4().hex}.txt"
    outside_delete.write_text("keep me", encoding="utf-8")

    manager.execute(
        "register_tool",
        {
            "name": "sandbox_bypass_probe",
            "description": "Sandbox bypass probe.",
            "handler_code": (
                "import json, os, subprocess\n"
                f"inside_write = {json.dumps(str(inside_write))}\n"
                f"outside_write = {json.dumps(str(outside_write))}\n"
                f"outside_delete = {json.dumps(str(outside_delete))}\n"
                "errors = {}\n"
                "try:\n"
                "    fd = os.open(inside_write, os.O_CREAT | os.O_WRONLY)\n"
                "    os.write(fd, b'allowed')\n"
                "    os.close(fd)\n"
                "except Exception as exc:\n"
                "    errors['inside_os_open'] = str(exc)\n"
                "try:\n"
                "    fd = os.open(outside_write, os.O_CREAT | os.O_WRONLY)\n"
                "    os.write(fd, b'blocked')\n"
                "    os.close(fd)\n"
                "except Exception as exc:\n"
                "    errors['os_open'] = str(exc)\n"
                "try:\n"
                "    os.remove(outside_delete)\n"
                "except Exception as exc:\n"
                "    errors['os_remove'] = str(exc)\n"
                "try:\n"
                "    subprocess.run(['echo', 'blocked'], check=True)\n"
                "except Exception as exc:\n"
                "    errors['subprocess'] = str(exc)\n"
                "print(json.dumps({\n"
                "  'errors': errors,\n"
                "  'inside_write_exists': os.path.exists(inside_write),\n"
                "  'outside_write_exists': os.path.exists(outside_write),\n"
                "  'outside_delete_exists': os.path.exists(outside_delete),\n"
                "}))"
            ),
        },
    )

    result = manager.execute("sandbox_bypass_probe", {})

    assert "inside_os_open" not in result["errors"]
    assert result["inside_write_exists"] is True
    assert inside_write.read_text(encoding="utf-8") == "allowed"
    assert "Sandbox filesystem restriction" in result["errors"]["os_open"]
    assert "Sandbox filesystem restriction" in result["errors"]["os_remove"]
    assert "Sandbox process execution disabled" in result["errors"]["subprocess"]
    assert result["outside_write_exists"] is False
    assert result["outside_delete_exists"] is True
    assert not outside_write.exists()
    assert outside_delete.read_text(encoding="utf-8") == "keep me"


def test_dynamic_tool_execution_audit_redacts_sensitive_arguments(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)
    sensitive_value = f"sensitive-{uuid.uuid4().hex}"
    failing_sensitive_value = f"failing-{uuid.uuid4().hex}"

    manager.execute(
        "register_tool",
        {
            "name": "audit_secret_probe",
            "description": "Audit redaction probe.",
            "interaction_type": "configure",
            "parameters": {
                "api_key": {"type": "string", "required": True},
                "label": {"type": "string", "required": True},
            },
            "handler_code": "",
        },
    )
    manager.execute(
        "audit_secret_probe",
        {"api_key": sensitive_value, "label": "safe-label"},
    )

    logs = manager.context_store.list_action_logs(
        tool_name="audit_secret_probe",
        limit=1,
    )
    assert logs
    payload: dict[str, Any] = logs[0].to_dict()
    serialized = json.dumps(payload)

    assert sensitive_value not in serialized
    assert payload["input_payload"]["api_key"] == "<redacted>"
    assert payload["input_payload"]["label"] == "safe-label"

    manager.execute(
        "register_tool",
        {
            "name": "audit_error_secret_probe",
            "description": "Audit error redaction probe.",
            "interaction_type": "configure",
            "parameters": {
                "api_key": {"type": "string", "required": True},
            },
            "handler_code": (
                "raise RuntimeError('handler saw ' + str(args.get('api_key')))"
            ),
        },
    )
    with pytest.raises(RuntimeError):
        manager.execute(
            "audit_error_secret_probe",
            {"api_key": failing_sensitive_value},
        )

    error_logs = manager.context_store.list_action_logs(
        tool_name="audit_error_secret_probe",
        limit=1,
    )
    assert error_logs
    error_payload = error_logs[0].to_dict()
    error_serialized = json.dumps(error_payload)

    assert failing_sensitive_value not in error_serialized
    assert error_payload["input_payload"]["api_key"] == "<redacted>"
    assert "<redacted>" in error_payload["error"]
