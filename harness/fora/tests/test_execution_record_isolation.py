from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services import compute_service as compute_module
from system.kernel.compute_bridge import ComputeBridge


client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_execution_state() -> None:
    client.cookies.clear()
    os.environ["JULIA_AUTH_MODE"] = "mock"
    os.environ["JULIA_AUTOSTART_OPENCODE"] = "0"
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
        json={"email": email, "password": "password123", "name": "Isolation User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    headers = _auth_headers(prefix)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    user_id = str(me.json()["user"]["id"]).strip()
    assert user_id
    return headers, user_id


def test_compute_jobs_are_scoped_to_owner() -> None:
    owner_headers = _auth_headers("compute-owner")
    other_headers = _auth_headers("compute-other")

    created = client.post(
        "/api/compute/simulations/jobs",
        headers=owner_headers,
        json={
            "name": "Scoped job",
            "content": "simulate ownership",
            "view_state": {"camera": "front"},
            "environment": {"wind": "low"},
        },
    )
    assert created.status_code == 200
    job_id = str(created.json().get("id", "")).strip()
    assert job_id

    owner_list = client.get("/api/compute/jobs", headers=owner_headers)
    assert owner_list.status_code == 200
    owner_job_ids = {
        str(item.get("id", "")).strip()
        for item in owner_list.json().get("jobs", [])
        if isinstance(item, dict)
    }
    assert job_id in owner_job_ids

    other_list = client.get("/api/compute/jobs", headers=other_headers)
    assert other_list.status_code == 200
    other_job_ids = {
        str(item.get("id", "")).strip()
        for item in other_list.json().get("jobs", [])
        if isinstance(item, dict)
    }
    assert job_id not in other_job_ids

    other_get = client.get(f"/api/compute/jobs/{job_id}", headers=other_headers)
    assert other_get.status_code == 404

    other_cancel = client.post(
        f"/api/compute/jobs/{job_id}/cancel",
        headers=other_headers,
    )
    assert other_cancel.status_code == 404


def test_test_results_are_scoped_to_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner_headers = _auth_headers("results-owner")
    other_headers = _auth_headers("results-other")

    def _fake_run_store_test(self, *, test_id: str, **_kwargs):
        score = 1.0 if test_id == "scoped-owner-test" else 2.0
        return {
            "status": "passed",
            "message": "ok",
            "metrics": {"score": score},
            "recommendations": [],
        }

    monkeypatch.setattr(ComputeBridge, "run_store_test", _fake_run_store_test)

    owner_run = client.post(
        "/api/tests/run",
        headers=owner_headers,
        json={"test_id": "scoped-owner-test"},
    )
    assert owner_run.status_code == 200

    owner_results = client.get("/api/tests/results", headers=owner_headers)
    assert owner_results.status_code == 200
    owner_scores = [
        item.get("metrics", {}).get("score")
        for item in owner_results.json().get("results", [])
        if isinstance(item, dict)
    ]
    assert 1.0 in owner_scores

    other_run = client.post(
        "/api/tests/run",
        headers=other_headers,
        json={"test_id": "scoped-other-test"},
    )
    assert other_run.status_code == 200

    owner_results_after = client.get("/api/tests/results", headers=owner_headers)
    assert owner_results_after.status_code == 200
    owner_scores_after = [
        item.get("metrics", {}).get("score")
        for item in owner_results_after.json().get("results", [])
        if isinstance(item, dict)
    ]
    assert 1.0 in owner_scores_after
    assert 2.0 not in owner_scores_after

    other_results = client.get("/api/tests/results", headers=other_headers)
    assert other_results.status_code == 200
    other_scores = [
        item.get("metrics", {}).get("score")
        for item in other_results.json().get("results", [])
        if isinstance(item, dict)
    ]
    assert 2.0 in other_scores
    assert 1.0 not in other_scores


def test_test_runs_record_results_in_requesting_users_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner_headers, owner_user_id = _auth_context("results-runtime-owner")
    _other_headers, other_user_id = _auth_context("results-runtime-other")

    monkeypatch.setattr(
        ComputeBridge,
        "run_store_test",
        lambda self, **_kwargs: {
            "status": "passed",
            "message": "ok",
            "metrics": {"score": 7.0},
            "recommendations": [],
        },
    )

    owner_run = client.post(
        "/api/tests/run",
        headers=owner_headers,
        json={"test_id": "owner-runtime-test"},
    )
    assert owner_run.status_code == 200

    owner_runtime = get_runtime(user_id=owner_user_id)
    other_runtime = get_runtime(user_id=other_user_id)
    default_runtime = get_runtime()

    with owner_runtime.lock:
        owner_test_ids = [
            str(item.get("test_id", "")).strip()
            for item in owner_runtime.test_results
            if isinstance(item, dict)
        ]
    with other_runtime.lock:
        other_test_ids = [
            str(item.get("test_id", "")).strip()
            for item in other_runtime.test_results
            if isinstance(item, dict)
        ]
    with default_runtime.lock:
        default_test_ids = [
            str(item.get("test_id", "")).strip()
            for item in default_runtime.test_results
            if isinstance(item, dict)
        ]

    assert "owner-runtime-test" in owner_test_ids
    assert "owner-runtime-test" not in other_test_ids
    assert "owner-runtime-test" not in default_test_ids


def test_test_execution_uses_the_requesting_users_active_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner_headers, owner_user_id = _auth_context("results-model-owner")
    other_headers, other_user_id = _auth_context("results-model-other")

    owner_model = client.get("/api/models/table", headers=owner_headers)
    other_model = client.get("/api/models/shelf", headers=other_headers)
    assert owner_model.status_code == 200
    assert other_model.status_code == 200

    owner_runtime = get_runtime(user_id=owner_user_id)
    other_runtime = get_runtime(user_id=other_user_id)
    owner_sentinel = "owner-runtime-model"
    other_sentinel = "other-runtime-model"
    with owner_runtime.lock:
        owner_runtime.current_builder().model = owner_sentinel
    with other_runtime.lock:
        other_runtime.current_builder().model = other_sentinel

    captured: dict[str, object] = {}

    def _fake_run_store_test(self, *, model_source, **_kwargs):
        captured["model_source"] = model_source
        return {
            "status": "passed",
            "message": "ok",
            "metrics": {"score": 5.0},
            "recommendations": [],
        }

    monkeypatch.setattr(ComputeBridge, "run_store_test", _fake_run_store_test)

    owner_run = client.post(
        "/api/tests/run",
        headers=owner_headers,
        json={"test_id": "owner-model-test"},
    )
    assert owner_run.status_code == 200
    assert captured["model_source"] == owner_sentinel
    assert captured["model_source"] != other_sentinel
    assert get_runtime().active_model_id == "chair"
    assert owner_runtime.active_model_id == "table"
    assert other_runtime.active_model_id == "shelf"
