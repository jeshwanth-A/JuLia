from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.persistence_service import clear_local_persistence_state
from harness.fora.tests.test_phase2_turn_orchestrator import (
    _NullLock,
    _TrackingContextStore,
    _build_kernel_bundle,
)
from system.kernel.action_truth_service import ActionTruthService
from tools.runtime.tool_manager import ToolManager


client = TestClient(app)


@pytest.fixture(autouse=True)
def phase28_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    clear_local_persistence_state()


def _manager_with_trusted_builder_permissions(tmp_path: Path) -> ToolManager:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    return manager


def _test_status(manager: ToolManager, tool_id: str) -> str:
    row = next(tool for tool in manager.list_tools() if tool["id"] == tool_id)
    return str(row.get("test_status") or row.get("metadata", {}).get("test_status"))


def test_phase28_dynamic_tool_failed_test_is_repaired_before_success_claim(
    tmp_path: Path,
) -> None:
    manager = _manager_with_trusted_builder_permissions(tmp_path)
    tool_name = "phase28_repaired_tool"

    first_registration = manager.execute(
        "register_tool",
        {
            "name": tool_name,
            "description": "Phase 28 generated repair target.",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "handler_code": "raise RuntimeError('phase28 failed test marker')",
        },
    )
    failed_test = manager.execute(
        "test_tool",
        {
            "tool_name": tool_name,
            "arguments": {"value": 3},
        },
    )

    assert first_registration["registered"] is True
    assert failed_test["passed"] is False
    assert "phase28 failed test marker" in failed_test["error"]
    assert _test_status(manager, tool_name) == "failed"

    repaired_registration = manager.execute(
        "register_tool",
        {
            "name": tool_name,
            "description": "Phase 28 generated repair target.",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "handler_code": (
                "import json\n"
                "value = int(args.get('value', 0))\n"
                "print(json.dumps({'result': value + 5, 'verified': True}))"
            ),
        },
    )
    repaired_test = manager.execute(
        "test_tool",
        {
            "tool_name": tool_name,
            "arguments": {"value": 3},
        },
    )
    direct_result = manager.execute(tool_name, {"value": 7})

    assert repaired_registration["registered"] is True
    assert repaired_test["passed"] is True
    assert repaired_test["result"]["result"] == 8
    assert repaired_test["result"]["verified"] is True
    assert direct_result["result"] == 12
    assert direct_result["verified"] is True
    assert _test_status(manager, tool_name) == "passed"

    truth = ActionTruthService().build_from_steps(
        [
            {
                "tool_calls": [
                    {"name": "register_tool", "arguments": {"name": tool_name}},
                    {"name": "test_tool", "arguments": {"tool_name": tool_name}},
                ],
                "observations": [
                    {
                        "tool_name": "register_tool",
                        "success": True,
                        "result": first_registration,
                    },
                    {
                        "tool_name": "test_tool",
                        "success": bool(failed_test["passed"]),
                        "error": failed_test["error"],
                        "result": failed_test,
                    },
                ],
            },
            {
                "tool_calls": [
                    {"name": "register_tool", "arguments": {"name": tool_name}},
                    {"name": "test_tool", "arguments": {"tool_name": tool_name}},
                ],
                "observations": [
                    {
                        "tool_name": "register_tool",
                        "success": True,
                        "result": repaired_registration,
                    },
                    {
                        "tool_name": "test_tool",
                        "success": bool(repaired_test["passed"]),
                        "result": repaired_test,
                    },
                ],
            },
        ],
        turn_id="turn.phase28.tool_repair",
        session_id="session.phase28.tool_repair",
        project_id="project.phase28",
        status="complete",
    ).to_dict()

    states = {entry["state"] for entry in truth["states"]}
    assert {"changed", "failed", "verified"}.issubset(states)
    assert "failed" in truth["summary"]
    assert "register_tool" in str(truth["detail"])
    assert "test_tool" in str(truth["detail"])


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 28 User"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user_id = str((body.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str]) -> str:
    response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": f"Phase 28 Verification {uuid.uuid4().hex[:8]}"},
    )
    assert response.status_code == 200, response.text
    project_id = str(response.json()["project"]["id"]).strip()
    assert project_id
    return project_id


def test_phase28_file_edit_and_program_run_are_verified_by_readback_and_stdout() -> None:
    headers, _user_id = _auth_context("phase28-program")
    project_id = _create_project(headers)

    created = client.post(
        "/api/runtime/files",
        headers=headers,
        json={
            "project_id": project_id,
            "filename": "phase28-program.py",
            "content": 'print("phase28 stale program")\n',
            "media_type": "text/x-python",
        },
    )
    assert created.status_code == 200, created.text
    file_id = str(created.json()["file_id"])

    verified_source = 'print("PHASE28_PROGRAM_VERIFIED")\n'
    updated = client.put(
        f"/api/runtime/files/{file_id}/content",
        headers=headers,
        json={"project_id": project_id, "content": verified_source},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["content"].replace("\r\n", "\n") == verified_source

    readback = client.get(
        f"/api/runtime/files/{file_id}/content",
        headers=headers,
        params={"project_id": project_id},
    )
    assert readback.status_code == 200, readback.text
    assert readback.json()["content"].replace("\r\n", "\n") == verified_source

    run = client.post(
        f"/api/runtime/runnable-files/{file_id}/run",
        headers=headers,
        json={"project_id": project_id, "timeout_seconds": 30},
    )
    assert run.status_code == 200, run.text
    payload = run.json()
    assert payload["status"] == "completed"
    assert payload["exit_code"] == 0
    assert "PHASE28_PROGRAM_VERIFIED" in payload["stdout"]
    assert payload["action_log_id"]
    assert payload["execution_profile"]["status"] == "active"


class _Phase28ToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()

    def get_tool_schemas(self, *args, **kwargs):
        return [
            {
                "name": "read_file",
                "description": "Read a scoped workspace file.",
                "scope_class": "system",
                "category": "files",
            }
        ]

    def get_route_candidates(self, **_kwargs):
        return [
            {
                "route_id": "phase28.read_file",
                "label": "Read workspace file",
                "tool_names": ["read_file"],
                "allowed": True,
            }
        ]

    def get_capability_matrix(self, **_kwargs):
        return {"current_availability": {"tools": {"available": True}}}

    @contextmanager
    def access_scope_binding(
        self,
        *,
        access_scope: str | None = None,
        project_id: str | None = None,
    ):
        yield


class _Phase28AgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def respond_bounded(self, query: str, context, **metadata):
        self.calls.append(
            {"query": query, "context": context, "metadata": dict(metadata)}
        )
        return {
            "response": (
                "Forge stopped before exposing invalid tool-control output. "
                "Use recovery controls to retry."
            ),
            "steps": [],
            "model_used": "openai/gpt-5.5-test",
            "annotation": {
                "classification": "provider_tool_protocol_failure",
                "protocol_failure": {
                    "kind": "missing_tool_calls",
                    "message": "The model returned normal text for a tool-required turn.",
                    "tool_protocol": "text_tool_protocol",
                    "provider_id": "openai",
                    "model": "gpt-5.5-test",
                    "selected_tool_ids": ["read_file"],
                },
            },
        }


class _Phase28Runtime:
    def __init__(
        self,
        *,
        tool_manager,
        agent_manager,
        turn_kernel,
        proposal_manager,
        task_graph_service,
    ):
        self.tool_manager = tool_manager
        self.agent_manager = agent_manager
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.agent_lock = _NullLock()
        self.memory_service = None
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


def test_phase28_protocol_failure_is_blocked_not_false_success(
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _Phase28ToolManager()
    agent_manager = _Phase28AgentManager()
    runtime = _Phase28Runtime(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    service = AgentService(
        runtime_provider=lambda **_kwargs: runtime,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )

    payload = service.query(
        "Use the selected workspace file tool and recover if the provider omits tool calls.",
        {
            "user_id": "phase28-user",
            "project_id": "project.phase28",
            "session_id": "session.phase28.protocol",
            "selected_tool_ids": ["read_file"],
            "capability_selection": ["use_existing_tools"],
            "control_policy": "forge_chooses",
            "continuation_mode": "reply_once",
            "taskation_mode": "single_agent",
            "memory_scope": "conversation",
            "access_scope": "project",
            "response_surface_mode": "irb",
            "captured_turn_context": {
                "schema": "forge_captured_turn_context_v1",
                "project_id": "project.phase28",
                "session_id": "session.phase28.protocol",
                "selected_tool_ids": ["read_file"],
                "capability_selection": ["use_existing_tools"],
                "control_policy": "forge_chooses",
                "continuation_mode": "reply_once",
                "taskation_mode": "single_agent",
                "response_surface_mode": "irb",
            },
        },
    )

    assert agent_manager.calls
    assert payload["schema"] == "response_envelope_v1"
    assert payload["status"] == "blocked"
    assert "TOOL_CALLS" not in payload["public_text"]
    assert payload["irb"]["status"] == "blocked"
    assert payload["irb"]["metadata"]["interaction_phase"] == "protocol_recovery"

    truth_states = {row["state"] for row in payload["action_truth"]["states"]}
    assert "blocked" in truth_states
    action_labels = {
        action["label"]
        for action in payload["irb"]["actions"]
        if isinstance(action, dict)
    }
    assert {"Retry as text", "Retry with tools"}.issubset(action_labels)

    latest_turn = turn_kernel.get_latest_turn("session.phase28.protocol")
    assert latest_turn is not None
    outcome = latest_turn.intent_frame["turn_outcome"]
    assert outcome["status"] == "blocked"
    assert outcome["action_truth"]["schema"] == "action_truth_v1"
    assert "blocked" in {
        row["state"] for row in outcome["action_truth"]["states"]
    }
