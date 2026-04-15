from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

import dev.backend.services.agent_service as agent_service_module
from dev.backend.main import app
from dev.backend.services.agent_service import AgentService
from dev.backend.services.container import clear_service_container
from system.contracts.turn_state_v1 import TurnStatus
from system.kernel.proposal_manager import ProposalManager
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_kernel import TurnKernel
from system.storage.context_store import ContextStore
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore


client = TestClient(app)


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _InteractiveAgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def respond(self, query: str, context):
        interaction_state = dict(
            getattr(context, "response_interaction_state", {}) or {}
        )
        selected_tool_ids = list(getattr(context, "selected_tool_ids", []) or [])
        self.calls.append(
            {
                "query": query,
                "response_interaction_state": interaction_state,
                "selected_tool_ids": selected_tool_ids,
                "continuation": dict(getattr(context, "continuation", {}) or {}),
            }
        )
        response_text = (
            "Follow-up response." if interaction_state else "Initial response."
        )
        return {
            "response": response_text,
            "status": "complete",
            "steps": [],
            "model_used": "gpt-5.4",
        }


class _ToolManagerStub:
    def __init__(
        self, context_store: ContextStore, *, tool_ids: list[str] | None = None
    ) -> None:
        self.context_store = context_store
        self._tool_ids = list(tool_ids or [])

    def get_tool_schemas(self):
        return [{"name": tool_id} for tool_id in self._tool_ids]


class _RuntimeStub:
    def __init__(self, root: Path, *, tool_ids: list[str] | None = None) -> None:
        self.turn_kernel = _build_turn_kernel(root)
        self.proposal_manager = ProposalManager(turn_kernel=self.turn_kernel)
        self.task_graph_service = TaskGraphService(turn_kernel=self.turn_kernel)
        self.tool_manager = _ToolManagerStub(
            ContextStore(root=root / "profile"),
            tool_ids=tool_ids,
        )
        self.agent_manager = _InteractiveAgentManager()
        self.agent_lock = _NullLock()
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


def _build_turn_kernel(root: Path) -> TurnKernel:
    kernel_root = root / "kernel"
    return TurnKernel(
        turn_state_store=TurnStateStore(root=kernel_root),
        observation_store=ObservationStore(root=kernel_root),
    )


def _auth_headers(prefix: str = "phase4-response") -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Response Contract"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_phase4_agent_service_query_persists_response_interaction(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["alpha"])
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )

    payload = service.query(
        "Draft the next step.",
        {
            "session_id": "session.phase4.response",
            "selected_tool_ids": ["alpha"],
            "query_mode": "user_choose",
        },
    )

    latest_turn = runtime.turn_kernel.get_latest_turn("session.phase4.response")
    work_item = runtime.tool_manager.context_store.get_work_item(
        payload["work_item_id"]
    )
    interaction = payload["response_interaction"]
    continuity = runtime.turn_kernel.build_turn_continuity("session.phase4.response")

    assert payload["schema"] == "response_envelope_v1"
    assert interaction["schema"] == "response_interaction_v1"
    assert interaction["turn_id"] == payload["turn_id"]
    assert interaction["work_item_id"] == payload["work_item_id"]
    assert interaction["work_item_ref"] == payload["work_item_ref"]
    assert interaction["state"]["selected_tool_ids"] == ["alpha"]
    assert interaction["title"] == "How should Forge handle this?"
    assert interaction["interaction_phase"] == "preflight"
    assert interaction["rehydrate"]["work_item_ref"] == payload["work_item_ref"]
    assert any(block["block_id"] == "steer.tools" for block in interaction["blocks"])
    assert work_item is not None
    assert work_item.response_interaction["work_item_id"] == payload["work_item_id"]
    assert latest_turn is not None
    assert latest_turn.status == TurnStatus.COMPLETE
    assert (
        latest_turn.intent_frame["turn_outcome"]["response_interaction"]["work_item_id"]
        == payload["work_item_id"]
    )
    assert (
        continuity["latest_response_interaction"]["work_item_id"]
        == payload["work_item_id"]
    )
    assert continuity["latest_response_interaction_state"]["selected_tool_ids"] == [
        "alpha"
    ]
    assert runtime.agent_manager.calls == []


def test_phase4_project_scoped_work_items_survive_interaction_continuation(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["alpha"])
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )

    payload = service.query(
        "Draft the next step.",
        {
            "session_id": "session.phase4.project-scope",
            "project_id": "alpha",
            "selected_tool_ids": ["alpha"],
            "query_mode": "user_choose",
        },
    )

    global_work_item = runtime.tool_manager.context_store.get_work_item(
        payload["work_item_id"]
    )
    project_store = ContextStore(
        root=runtime.tool_manager.context_store.root,
        project_id="alpha",
    )
    project_work_item = project_store.get_work_item(payload["work_item_id"])

    assert global_work_item is None
    assert project_work_item is not None
    assert project_work_item.storage_ref.startswith(
        "projects/alpha/state/artifacts/"
    )

    continue_payload = service.continue_response_interaction(
        {
            "session_id": "session.phase4.project-scope",
            "turn_id": payload["turn_id"],
            "action_id": "action.proceed_with_recommendations",
            "state": payload["response_interaction"]["recommended_state"],
        }
    )

    refreshed_project_store = ContextStore(
        root=runtime.tool_manager.context_store.root,
        project_id="alpha",
    )
    refreshed_project_work_item = refreshed_project_store.get_work_item(
        payload["work_item_id"]
    )

    assert continue_payload["work_item_id"] == payload["work_item_id"]
    assert continue_payload["work_item_ref"].startswith(
        "projects/alpha/state/artifacts/"
    )
    assert refreshed_project_work_item is not None
    assert refreshed_project_work_item.response_interaction == {}


def test_phase4_api_routes_apply_and_continue_response_interaction(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["alpha"])
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    clear_service_container()
    client.cookies.clear()
    headers = _auth_headers("phase4-response-routes")
    session_id = f"session.phase4.response.{uuid.uuid4().hex[:8]}"

    query_response = client.post(
        "/api/agent/query",
        headers=headers,
        json={
            "text": "Draft the next step.",
            "session_id": session_id,
            "context": {
                "selected_tool_ids": ["alpha"],
                "query_mode": "user_choose",
            },
            "persist": False,
        },
    )
    assert query_response.status_code == 200, query_response.text
    query_payload = query_response.json()
    turn_id = query_payload["turn_id"]

    current_response = client.get(
        "/api/agent/interactions/current",
        headers=headers,
        params={"session_id": session_id, "turn_id": turn_id},
    )
    assert current_response.status_code == 200, current_response.text
    current_payload = current_response.json()
    assert (
        current_payload["response_interaction"]["schema"] == "response_interaction_v1"
    )

    apply_response = client.post(
        "/api/agent/interactions/apply",
        headers=headers,
        json={
            "session_id": session_id,
            "turn_id": turn_id,
            "action_id": "action.submit_changes",
            "state": {
                "response_detail": "deep",
                "refinement_focus": "shorter",
                "selected_tool_ids": ["alpha"],
            },
        },
    )
    assert apply_response.status_code == 200, apply_response.text
    apply_payload = apply_response.json()
    assert apply_payload["response_interaction"]["state"]["response_detail"] == "deep"
    assert (
        apply_payload["response_interaction"]["state"]["refinement_focus"] == "shorter"
    )

    continue_response = client.post(
        "/api/agent/interactions/continue",
        headers=headers,
        json={
            "session_id": session_id,
            "turn_id": turn_id,
            "action_id": "action.submit_changes",
            "state": {
                "response_detail": "deep",
                "refinement_focus": "shorter",
                "selected_tool_ids": ["alpha"],
            },
        },
    )
    assert continue_response.status_code == 200, continue_response.text
    continue_payload = continue_response.json()
    assert continue_payload["response_interaction"] is None
    assert runtime.agent_manager.calls[-1]["response_interaction_state"] == {
        "next_move": "continue",
        "preserve_inferred_defaults": True,
        "refinement_focus": "shorter",
        "response_detail": "deep",
        "selected_tool_ids": ["alpha"],
    }
    assert runtime.agent_manager.calls[-1]["selected_tool_ids"] == ["alpha"]
    assert runtime.agent_manager.calls[-1]["query"] == "Draft the next step."
    assert runtime.agent_manager.calls[-1]["continuation"] == {
        "source": "response_interaction",
        "action_id": "action.submit_changes",
        "source_turn_id": turn_id,
        "source_work_item_id": query_payload["work_item_id"],
        "source_work_item_ref": query_payload["work_item_ref"],
        "source_canvas_id": query_payload["response_interaction"]["canvas_id"],
        "state_patch": {
            "next_move": "continue",
            "preserve_inferred_defaults": True,
            "refinement_focus": "shorter",
            "response_detail": "deep",
            "selected_tool_ids": ["alpha"],
        },
        "manual_preflight_applied": True,
        "prompt_supplied": False,
    }


def test_phase4_continue_with_recommendations_resumes_execution(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["alpha"])
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )

    payload = service.query(
        "Draft the next step.",
        {
            "session_id": "session.phase4.recommend",
            "selected_tool_ids": ["alpha"],
            "query_mode": "user_choose",
        },
    )

    continue_payload = service.continue_response_interaction(
        {
            "session_id": "session.phase4.recommend",
            "turn_id": payload["turn_id"],
            "action_id": "action.proceed_with_recommendations",
            "state": payload["response_interaction"]["recommended_state"],
        }
    )

    assert continue_payload["response_interaction"] is None
    assert runtime.agent_manager.calls[-1]["query"] == "Draft the next step."

    clear_service_container()
