from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services import compute_service as compute_module
from system.kernel.custom_code_execution_policy import require_custom_code_execution
from system.kernel.compute_bridge import ComputeBridge


client = TestClient(app)
CUSTOM_EXECUTION_PATHS = (
    "/api/tests/custom",
    "/api/compute/tests/custom",
    "/api/compute/tests/custom/jobs",
)


@pytest.fixture(autouse=True)
def _reset_custom_execution_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_AUTOSTART_OPENCODE", "0")
    monkeypatch.delenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", raising=False)
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    auth_module._SECURITY_SESSIONS.clear()
    auth_module._EMAIL_OTP_CHALLENGES.clear()
    compute_module._JOBS.clear()
    compute_module._JOB_ORDER.clear()
    compute_module._JOB_HISTORY.clear()
    compute_module._JOB_STATE_LOADED = True
    runtime = get_runtime()
    with runtime.lock:
        runtime.test_results = []


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Security User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _grant_admin(headers: dict[str, str]) -> None:
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    auth_module.grant_user_role(me.json()["user"]["id"], "admin")


def _revoke_admin(headers: dict[str, str]) -> None:
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    user_id = me.json()["user"]["id"]
    user = auth_module._find_user_by_id(user_id)
    assert user is not None
    user["roles"] = [role for role in user.get("roles", []) if role != "admin"]
    user["is_admin"] = False
    auth_module._persistence().update_account_identity(user_id, {"roles": ["buyer"]})


def _custom_payload() -> dict[str, str]:
    return {
        "code": "def run_test(context):\n    return {'status': 'passed', 'metrics': {'score': 1.0}}"
    }


@pytest.mark.parametrize("path", CUSTOM_EXECUTION_PATHS)
def test_custom_execution_endpoints_are_disabled_by_default(
    path: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("custom-disabled")
    runtime = get_runtime()
    called = {"value": False}

    def _unexpected_remote(**_kwargs):
        called["value"] = True
        return {"status": "passed", "message": "unexpected"}

    monkeypatch.setattr(
        runtime.tool_manager.compute_bridge,
        "_execute_remote",
        _unexpected_remote,
    )

    response = client.post(path, headers=headers, json=_custom_payload())

    assert response.status_code == 403
    assert "disabled" in str(response.json().get("detail", "")).lower()
    assert called["value"] is False


@pytest.mark.parametrize("path", CUSTOM_EXECUTION_PATHS)
def test_custom_execution_endpoints_require_admin_when_enabled(
    path: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")
    headers = _auth_headers("custom-non-admin")

    response = client.post(path, headers=headers, json=_custom_payload())

    assert response.status_code == 403
    assert "admin-only" in str(response.json().get("detail", "")).lower()


def test_admin_can_run_custom_test_when_explicitly_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")
    headers = _auth_headers("custom-admin")
    _grant_admin(headers)

    monkeypatch.setattr(
        ComputeBridge,
        "_execute_remote",
        lambda self, **_kwargs: {
            "status": "passed",
            "message": "ok",
            "metrics": {"score": 1.0},
            "recommendations": [],
        },
    )

    response = client.post("/api/tests/custom", headers=headers, json=_custom_payload())

    assert response.status_code == 200
    assert response.json()["status"] == "passed"
    assert response.json()["message"] == "ok"


def test_admin_can_queue_custom_test_job_when_explicitly_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")
    headers = _auth_headers("custom-admin-job")
    _grant_admin(headers)
    monkeypatch.setattr(
        compute_module._JOB_EXECUTOR,
        "submit",
        lambda *_args, **_kwargs: None,
    )

    response = client.post(
        "/api/compute/tests/custom/jobs",
        headers=headers,
        json=_custom_payload(),
    )

    assert response.status_code == 200
    assert response.json()["type"] == "custom_test"
    assert response.json()["status"] == "queued"


def test_retrying_custom_test_job_requires_current_admin_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")
    headers = _auth_headers("custom-retry-revoked")
    _grant_admin(headers)
    monkeypatch.setattr(
        compute_module._JOB_EXECUTOR,
        "submit",
        lambda *_args, **_kwargs: None,
    )

    queued = client.post(
        "/api/compute/tests/custom/jobs",
        headers=headers,
        json=_custom_payload(),
    )

    assert queued.status_code == 200
    job_id = str(queued.json()["id"])
    compute_module._JOBS[job_id]["status"] = "failed"

    _revoke_admin(headers)

    retried = client.post(f"/api/compute/jobs/{job_id}/retry", headers=headers)

    assert retried.status_code == 403
    assert "admin-only" in str(retried.json().get("detail", "")).lower()
    assert len(compute_module._JOBS) == 1


def test_compute_bridge_rejects_untrusted_custom_execution_even_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")
    bridge = ComputeBridge()

    with pytest.raises(PermissionError, match="trusted internal call path"):
        bridge.run_custom_test(
            name="Untrusted",
            code="def run_test(context):\n    return {'status': 'passed'}",
        )


def test_openapi_hides_custom_execution_endpoints() -> None:
    paths = app.openapi()["paths"]

    assert "/api/tests/custom" not in paths
    assert "/api/compute/tests/custom" not in paths
    assert "/api/compute/tests/custom/jobs" not in paths


def test_policy_helper_denies_disabled_custom_execution_even_for_trusted_admin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", raising=False)

    with pytest.raises(PermissionError, match="disabled"):
        require_custom_code_execution(
            source="tests.custom.policy",
            current_user={"id": "admin-user", "is_admin": True},
            trusted_execution=True,
        )


def test_policy_helper_requires_admin_when_custom_execution_is_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")

    with pytest.raises(PermissionError, match="admin-only"):
        require_custom_code_execution(
            source="tests.custom.policy",
            current_user={"id": "buyer-user", "is_admin": False},
            trusted_execution=True,
        )


def test_policy_helper_requires_trusted_execution_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")

    with pytest.raises(PermissionError, match="trusted internal call path"):
        require_custom_code_execution(
            source="tests.custom.policy",
            current_user={"id": "admin-user", "is_admin": True},
            trusted_execution=False,
        )


def test_policy_helper_allows_explicitly_enabled_admin_trusted_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_CUSTOM_CODE_EXECUTION", "1")

    require_custom_code_execution(
        source="tests.custom.policy",
        current_user={"id": "admin-user", "is_admin": True},
        trusted_execution=True,
    )
