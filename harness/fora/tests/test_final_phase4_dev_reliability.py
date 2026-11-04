from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.auth_service import LOCAL_OWNER_USER
from harness.fora.backend.services.marketplace_account_service import MarketplaceAccountService
from system.kernel.sandbox import SandboxManager, local_execution_profile_status
from tools.runtime.tool_manager import ToolManager


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_dev_reliability_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.delenv("PYTHON_ENV", raising=False)
    monkeypatch.delenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", raising=False)
    monkeypatch.delenv("JULIA_TRUSTED_DEV_EXECUTION", raising=False)
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 4 User"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user_id = str((body.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post("/api/projects", headers=headers, json={"name": name})
    assert response.status_code == 200, response.text
    project_id = str(response.json()["project"]["id"]).strip()
    assert project_id
    return project_id


def test_trusted_dev_execution_profile_controls_local_script_execution(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    sandbox = SandboxManager(root_dir=tmp_path)

    disabled = sandbox.execute("print('blocked')", language="python")
    assert disabled.exit_code == 126
    assert disabled.metadata["execution_profile"]["status"] == "disabled"

    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    enabled = sandbox.execute("print('phase4 profile ok')", language="python")
    assert enabled.exit_code == 0
    assert "phase4 profile ok" in enabled.stdout
    assert enabled.metadata["execution_profile"]["profile_id"] == "trusted_dev"

    monkeypatch.setenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", "1")
    paused = sandbox.execute("print('paused')", language="python")
    assert paused.exit_code == 126
    assert paused.metadata["execution_profile"]["status"] == "paused"


def test_capability_matrix_exposes_trusted_dev_profile(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    manager = ToolManager(working_dir=tmp_path)

    matrix = manager.get_capability_matrix(surface="api_runtime")
    profile = matrix["current_availability"]["execution_profile"]

    assert profile["schema"] == "forge_execution_profile_v1"
    assert profile["status"] == "active"
    assert matrix["current_availability"]["local_script_execution"]["available"] is True
    assert (
        matrix["current_availability"]["dynamic_handler_execution"]["available"]
        is True
    )


def test_dev_bypass_project_limit_is_lifted_without_changing_signed_user_quota(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_DEV_MAX_ACTIVE_PROJECTS", "77")
    service = MarketplaceAccountService()

    # The developer bypass persona is local-owner (auth_service._DEV_USERS);
    # "dev-local-user" was a stale id that never resolves from the bypass.
    dev_policy = service._effective_quota_policy(LOCAL_OWNER_USER["id"])
    signed_user_policy = service._effective_quota_policy("phase4-real-user")

    assert dev_policy["max_active_projects"] == 77
    assert signed_user_policy["max_active_projects"] == 3


def test_dynamic_tool_and_runnable_program_keep_backend_healthy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    headers, _user_id = _auth_context("phase4-runtime")
    project_id = _create_project(headers, "Phase 4 Runtime Project")

    tool_name = f"phase4_echo_{uuid.uuid4().hex[:8]}"
    created = client.post(
        "/api/tools",
        headers=headers,
        params={"project_id": project_id},
        json={
            "name": tool_name,
            "description": "Phase 4 trusted-dev echo test.",
            "interaction_type": "configure",
            "parameters": {"text": {"type": "string", "required": True}},
            "handler_code": (
                "import json\n"
                "print(json.dumps({'echo': args.get('text'), 'trusted': True}))"
            ),
        },
    )
    assert created.status_code == 200, created.text

    tested = client.post(
        f"/api/tools/{tool_name}/test",
        headers=headers,
        params={"project_id": project_id},
        json={"arguments": {"text": "phase4"}},
    )
    assert tested.status_code == 200, tested.text
    assert tested.json()["passed"] is True
    assert tested.json()["result"]["echo"] == "phase4"

    health_after_tool = client.get("/health")
    assert health_after_tool.status_code == 200
    assert health_after_tool.json()["status"] == "ok"

    script = client.post(
        "/api/runtime/files",
        headers=headers,
        json={
            "project_id": project_id,
            "filename": "phase4-runnable.py",
            "content": 'print("phase4 runnable ok")\n',
            "media_type": "text/x-python",
        },
    )
    assert script.status_code == 200, script.text
    file_id = script.json()["file_id"]

    run = client.post(
        f"/api/runtime/runnable-files/{file_id}/run",
        headers=headers,
        json={"project_id": project_id, "timeout_seconds": 30},
    )
    assert run.status_code == 200, run.text
    run_payload = run.json()
    assert run_payload["status"] == "completed"
    assert run_payload["execution_profile"]["status"] == "active"
    assert "phase4 runnable ok" in run_payload["stdout"]

    health_after_run = client.get("/health")
    assert health_after_run.status_code == 200
    assert health_after_run.json()["status"] == "ok"


def test_legacy_unsafe_sandbox_env_still_maps_to_trusted_dev_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")

    profile = local_execution_profile_status()

    assert profile["enabled"] is True
    assert profile["profile_id"] == "trusted_dev"
    assert "JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX" in profile["source_flags"]
