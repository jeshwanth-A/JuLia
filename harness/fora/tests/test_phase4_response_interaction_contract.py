from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

import harness.fora.backend.services.agent_service as agent_service_module
from harness.fora.backend.main import app
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.container import clear_service_container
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
                "session_overrides": dict(
                    getattr(context, "session_overrides", {}) or {}
                ),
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
    interaction = payload["irb"]
    continuity = runtime.turn_kernel.build_turn_continuity("session.phase4.response")

    assert payload["schema"] == "response_envelope_v1"
    assert payload["response_interaction"] == interaction
    assert interaction["schema"] == "forge_irb_v2"
    assert interaction["mode"] == "i_choose"
    assert interaction["status"] == "waiting"
    assert interaction["turn_id"] == payload["turn_id"]
    assert interaction["work_item_id"] == payload["work_item_id"]
    assert interaction["work_item_ref"] == payload["work_item_ref"]
    assert interaction["state"]["selected_tool_ids"] == ["alpha"]
    assert interaction["title"] == "Choose How Forge Continues"
    assert interaction["metadata"]["interaction_phase"] == "preflight"
    assert interaction["continuity"]["work_item_ref"] == payload["work_item_ref"]
    assert any(block["block_type"] == "resource" for block in interaction["blocks"])
    assert not any(block.get("label") == "Agent Type" for block in interaction["blocks"])
    assert "Change Agent Type" not in {item["label"] for item in interaction["actions"]}
    assert work_item is not None
    assert work_item.response_interaction["work_item_id"] == payload["work_item_id"]
    assert work_item.response_interaction["schema"] == "forge_irb_v2"
    assert latest_turn is not None
    assert latest_turn.status == TurnStatus.COMPLETE
    assert (
        latest_turn.intent_frame["turn_outcome"]["irb"]["work_item_id"]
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
            "action_id": "action.submit_continue",
            "action_type": "submit_and_continue",
            "state": payload["irb"]["recommended_state"],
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
    assert (
        refreshed_project_work_item.response_interaction["schema"]
        == "forge_irb_v2"
    )
    assert refreshed_project_work_item.response_interaction["project_id"] == "alpha"


def test_phase4_forge_choose_auto_continues_without_old_controls(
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
            "session_id": "session.phase4.forge-choose",
            "selected_tool_ids": ["alpha"],
            "query_mode": "forge_choose",
        },
    )

    irb = payload["irb"]

    assert irb["schema"] == "forge_irb_v2"
    assert irb["mode"] == "forge_chooses"
    assert irb["status"] == "continued"
    assert irb["state"]["selected_tool_ids"] == ["alpha"]
    assert irb["recommended_state"]["selected_tool_ids"] == ["alpha"]
    assert "Agent Type" not in {block.get("label") for block in irb["blocks"]}
    assert "Change Agent Type" not in {action["label"] for action in irb["actions"]}
    assert runtime.agent_manager.calls


def test_legacy_simple_message_mode_no_longer_suppresses_response_controls(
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
            "session_id": "session.phase4.simple-message",
            "selected_tool_ids": ["alpha"],
            "control_policy": "i_choose",
            "simple_message_mode": True,
        },
    )

    work_item = runtime.tool_manager.context_store.get_work_item(
        payload["work_item_id"]
    )
    latest_turn = runtime.turn_kernel.get_latest_turn("session.phase4.simple-message")

    assert payload["irb"] is not None
    assert payload["response_interaction"] is not None
    assert payload["irb"]["mode"] == "i_choose"
    assert payload["irb"]["metadata"]["control_policy"] == "i_choose"
    assert "simple_message_mode" not in payload["irb"]["metadata"]
    assert not runtime.agent_manager.calls
    assert work_item is not None
    assert work_item.response_interaction["schema"] == "forge_irb_v2"
    assert latest_turn is not None
    assert "simple_message_mode" not in latest_turn.intent_frame["turn_outcome"]
    assert latest_turn.intent_frame["turn_outcome"]["irb"]["schema"] == "forge_irb_v2"


def test_phase6_protocol_failure_irb_exposes_retry_controls(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["list_files_v2"])
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )
    session_id = "session.phase6.protocol"
    turn_id = runtime.turn_kernel.start_turn(session_id=session_id).turn_id
    work_item = runtime.tool_manager.context_store.create_work_item(
        title="Protocol recovery",
        kind="assistant_response",
        query_text="List files.",
        content="",
    )

    irb = service._build_forge_irb(
        runtime=runtime,
        session_id=session_id,
        turn_id=turn_id,
        work_item_id=work_item.work_item_id,
        work_item_ref=work_item.storage_ref,
        raw_output={
            "response": "Protocol failure.",
            "status": "complete",
            "control_policy": "forge_chooses",
            "captured_turn_context": {
                "response_surface_mode": "irb",
                "project_identity": {
                    "project_title": "JuLia",
                    "workspace_path": str(tmp_path),
                    "creator_name": "Jashu",
                },
            },
            "annotation": {
                "protocol_failure": {
                    "kind": "missing_tool_calls",
                    "message": "The model returned normal text.",
                    "tool_protocol": "text_tool_protocol",
                    "provider_id": "openai",
                    "model": "gpt-5.5",
                    "selected_tool_ids": ["list_files_v2"],
                }
            },
        },
        raw_steps=[],
        current_state={},
    )
    service._persist_response_interaction(
        runtime=runtime,
        session_id=session_id,
        turn_id=turn_id,
        work_item_id=work_item.work_item_id,
        work_item_ref=work_item.storage_ref,
        interaction=irb,
    )

    action_labels = {item["label"] for item in irb["actions"]}
    retry_text = next(
        item for item in irb["actions"] if item["action_id"] == "action.retry_text"
    )

    assert irb["status"] == "blocked"
    assert irb["metadata"]["interaction_phase"] == "protocol_recovery"
    assert action_labels == {"Retry as text", "Retry with tools", "Adjust options"}
    assert retry_text["action_type"] == "retry"
    assert retry_text["metadata"]["selected_tool_ids"] == []
    assert any(block["block_type"] == "resource" for block in irb["blocks"])
    assert irb["title"] == "Retry In JuLia"
    assert "Jashu" in irb["summary"]
    assert "TOOL_CALLS" not in str(irb)
    assert "TOOL_RESULTS" not in str(irb)

    continued = service.apply_irb_action(
        {
            "session_id": session_id,
            "turn_id": turn_id,
            "work_item_id": work_item.work_item_id,
            "action_id": "action.retry_text",
            "action_type": "retry",
        }
    )

    assert continued["continuation"]["status"] == "continued"
    assert runtime.agent_manager.calls[-1]["selected_tool_ids"] == []
    assert (
        runtime.agent_manager.calls[-1]["continuation"]["action_id"]
        == "action.retry_text"
    )
    assert "normal text answer" in runtime.agent_manager.calls[-1]["query"]


def test_protocol_failure_simple_surface_stays_in_voice_without_irb_and_recovers_context(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["list_files_v2"])
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )
    seen_contexts: list[object] = []

    def respond(query: str, context):
        seen_contexts.append(context)
        if len(seen_contexts) == 1:
            return {
                "response": "run_script: ok",
                "status": "blocked",
                "steps": [],
                "annotation": {
                    "classification": "provider_tool_protocol_failure",
                    "protocol_failure": {
                        "kind": "missing_tool_calls",
                        "message": "TOOL_CALLS: invalid internal payload",
                        "selected_tool_ids": ["list_files_v2"],
                    },
                },
            }
        return {
            "response": "I inspected the project pipeline and continued.",
            "status": "complete",
            "steps": [],
        }

    runtime.agent_manager.respond = respond
    session_id = "session.protocol.simple"
    first = service.query(
        "Give me a short project update.",
        {
            "session_id": session_id,
            "response_surface_mode": "simple",
        },
    )

    assert first.get("irb") is None, {
        key: first.get(key)
        for key in ("annotation", "protocol_failure", "public_text", "response")
    }
    assert not first.get("response_interaction")
    assert first["status"] == "blocked"
    assert first["public_text"].startswith("I'm still Forge")
    assert "format slipped" not in first["public_text"].lower()
    assert "try that once more" not in first["public_text"].lower()
    assert "TOOL_CALLS" not in first["public_text"]
    assert "run_script: ok" not in first["public_text"]
    latest = runtime.turn_kernel.get_latest_turn(session_id)
    assert latest is not None
    stored_failure = latest.intent_frame["turn_outcome"]["protocol_failure"]
    assert stored_failure["kind"] == "missing_tool_calls"
    assert latest.intent_frame["turn_outcome"]["irb"] == {}

    second = service.query(
        "fix it",
        {
            "session_id": session_id,
            "response_surface_mode": "simple",
        },
    )
    assert second["public_text"] == "I inspected the project pipeline and continued."
    previous_failure = getattr(seen_contexts[1], "previous_protocol_failure")
    assert getattr(
        seen_contexts[1], "recovery_requires_project_inspection"
    ) is True
    assert previous_failure["kind"] == "missing_tool_calls"
    assert previous_failure["selected_tool_ids"] == ["list_files_v2"]
    assert "agents/implementations/react/react_loop.py" in previous_failure[
        "inspection_paths"
    ]


def test_simple_protocol_surface_never_hides_mandatory_approval() -> None:
    service = AgentService()
    payload = service._apply_protocol_failure_surface(
        payload={
            "public_text": "TOOL_CALLS: invalid",
            "annotation": {
                "protocol_failure": {
                    "kind": "malformed_tool_calls",
                    "message": "TOOL_RESULTS: invalid",
                }
            },
            "irb": {
                "schema": "forge_irb_v2",
                "title": "Approval required",
                "blocks": [
                    {
                        "block_id": "approval.tools",
                        "block_type": "tool_approval",
                        "label": "Approve tools",
                    }
                ],
                "metadata": {},
            },
        },
        context={"response_surface_mode": "simple"},
    )

    assert payload["irb"]["blocks"][0]["block_type"] == "tool_approval"
    assert payload["public_text"].startswith("I'm still Forge")
    assert "format slipped" not in payload["public_text"].lower()
    assert "try that once more" not in payload["public_text"].lower()
    assert "TOOL_CALLS" not in str(payload["irb"])
    assert "TOOL_RESULTS" not in str(payload["irb"])


def test_simple_protocol_irb_builder_gives_mandatory_approval_precedence(
    tmp_path: Path,
) -> None:
    runtime = _RuntimeStub(tmp_path, tool_ids=["write_file"])
    service = AgentService()

    canvas = service._build_forge_irb(
        runtime=runtime,
        session_id="session.safety-precedence",
        turn_id="turn.safety-precedence",
        work_item_id="work.safety-precedence",
        work_item_ref=None,
        raw_output={
            "project_id": "project.safety-precedence",
            "response_surface_mode": "simple",
            "protocol_failure": {
                "kind": "malformed_tool_calls",
                "message": "TOOL_CALLS: invalid",
                "selected_tool_ids": ["write_file"],
            },
            "governance_requirement": {
                "requires_proposal": True,
                "scope_satisfied": False,
                "destructive": True,
                "reason": "destructive",
            },
            "selection_state": {
                "proposal_selection": {"proposed_tool_ids": ["write_file"]},
            },
        },
        raw_steps=[],
    )

    assert canvas["status"] == "blocked"
    assert any(
        block.get("block_type") == "tool_approval"
        for block in canvas["blocks"]
    )
    assert not any(
        block.get("block_id") == "protocol.recovery"
        for block in canvas["blocks"]
    )


def test_phase4_blocked_irb_approval_resumes_inside_irb(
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
    session_id = "session.phase4.approval"
    turn_id = runtime.turn_kernel.start_turn(session_id=session_id).turn_id
    work_item = runtime.tool_manager.context_store.create_work_item(
        title="Approval",
        kind="assistant_response",
        query_text="Run the tool.",
        content="",
    )
    blocked_irb = service._build_forge_irb(
        runtime=runtime,
        session_id=session_id,
        turn_id=turn_id,
        work_item_id=work_item.work_item_id,
        work_item_ref=work_item.storage_ref,
        raw_output={
            "response": "Approval required.",
            "status": "waiting",
            "query_mode": "forge_choose",
            "governance_requirement": {
                "requires_proposal": True,
                "scope_satisfied": False,
                "reason": "external_boundary",
                "external": True,
                "proposed_tool_ids": ["alpha"],
            },
            "selection_state": {
                "proposal_selection": {"proposed_tool_ids": ["alpha"]},
            },
        },
        raw_steps=[],
        current_state={},
    )
    service._persist_response_interaction(
        runtime=runtime,
        session_id=session_id,
        turn_id=turn_id,
        work_item_id=work_item.work_item_id,
        work_item_ref=work_item.storage_ref,
        interaction=blocked_irb,
    )

    approved = service.apply_irb_action(
        {
            "session_id": session_id,
            "turn_id": turn_id,
            "work_item_id": work_item.work_item_id,
            "action_id": "action.approve_tools",
            "action_type": "approve_tools",
            "approval": {"approved_tool_ids": ["alpha"]},
        }
    )

    assert blocked_irb["status"] == "blocked"
    assert any(block["block_type"] == "tool_approval" for block in blocked_irb["blocks"])
    assert approved["continuation"]["status"] == "continued"
    assert runtime.agent_manager.calls[-1]["selected_tool_ids"] == ["alpha"]
    assert (
        runtime.agent_manager.calls[-1]["continuation"]["source"]
        == "forge_irb"
    )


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
        "/api/agent/irb/current",
        headers=headers,
        params={"session_id": session_id, "turn_id": turn_id},
    )
    assert current_response.status_code == 200, current_response.text
    current_payload = current_response.json()
    assert current_payload["schema"] == "forge_irb_envelope_v1"
    assert current_payload["irb"]["schema"] == "forge_irb_v2"
    assert current_payload["irb"]["mode"] == "i_choose"

    legacy_current_response = client.get(
        "/api/agent/interactions/current",
        headers=headers,
        params={"session_id": session_id, "turn_id": turn_id},
    )
    assert legacy_current_response.status_code == 200, legacy_current_response.text
    assert (
        legacy_current_response.json()["response_interaction"]["schema"]
        == "forge_irb_v2"
    )

    fill_response = client.post(
        "/api/agent/irb/actions",
        headers=headers,
        json={
            "session_id": session_id,
            "turn_id": turn_id,
            "action_id": "action.fill_recommendations",
        },
    )
    assert fill_response.status_code == 200, fill_response.text
    fill_payload = fill_response.json()
    assert fill_payload["schema"] == "forge_irb_envelope_v1"
    assert fill_payload["irb"]["status"] == "filled"
    assert fill_payload["irb"]["state"]["selected_tool_ids"] == ["alpha"]
    assert runtime.agent_manager.calls == []

    apply_response = client.post(
        "/api/agent/irb/actions",
        headers=headers,
        json={
            "session_id": session_id,
            "turn_id": turn_id,
            "action_id": "action.apply_state",
            "state": {
                "configuration": {
                    "response_detail": "deep",
                },
                "selected_tool_ids": ["alpha"],
            },
            "state_key": "configuration.refinement_focus",
            "value": "shorter",
        },
    )
    assert apply_response.status_code == 200, apply_response.text
    apply_payload = apply_response.json()
    assert (
        apply_payload["irb"]["state"]["configuration"]["response_detail"] == "deep"
    )
    assert (
        apply_payload["irb"]["state"]["configuration"]["refinement_focus"] == "shorter"
    )

    continue_response = client.post(
        "/api/agent/irb/actions",
        headers=headers,
        json={
            "session_id": session_id,
            "turn_id": turn_id,
            "action_id": "action.submit_continue",
            "action_type": "submit_and_continue",
            "state": {
                "configuration": {
                    "response_detail": "deep",
                    "refinement_focus": "shorter",
                },
                "selected_tool_ids": ["alpha"],
            },
        },
    )
    assert continue_response.status_code == 200, continue_response.text
    continue_payload = continue_response.json()
    assert continue_payload["schema"] == "forge_irb_envelope_v1"
    assert continue_payload["irb"]["schema"] == "forge_irb_v2"
    assert continue_payload["continuation"]["status"] == "continued"
    action_labels = {
        item["label"] for item in continue_payload["irb"]["actions"]
    }
    assert "Change Agent Type" not in action_labels
    assert runtime.agent_manager.calls[-1]["response_interaction_state"] == {
        "next_move": "continue",
        "preserve_inferred_defaults": True,
        "refinement_focus": "shorter",
        "response_detail": "deep",
        "selected_tool_ids": ["alpha"],
        "selected_file_refs": [],
        "selected_program_refs": [],
        "taskation_mode": "single_agent",
        "work_mode": "build",
        "agent_mode": "build",
    }
    assert runtime.agent_manager.calls[-1]["selected_tool_ids"] == ["alpha"]
    assert runtime.agent_manager.calls[-1]["query"] == "Draft the next step."
    assert runtime.agent_manager.calls[-1]["continuation"] == {
        "source": "forge_irb",
        "action_id": "action.submit_continue",
        "source_turn_id": turn_id,
        "source_work_item_id": query_payload["work_item_id"],
        "source_work_item_ref": query_payload["work_item_ref"],
        "source_irb_id": query_payload["irb"]["irb_id"],
        "source_canvas_id": query_payload["irb"]["irb_id"],
            "state_patch": {
                "next_move": "continue",
                "preserve_inferred_defaults": True,
                "refinement_focus": "shorter",
                "response_detail": "deep",
                "selected_tool_ids": ["alpha"],
                "selected_file_refs": [],
                "selected_program_refs": [],
                "taskation_mode": "single_agent",
                "work_mode": "build",
                "agent_mode": "build",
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
            "session_overrides": {
                "selected_model_token": "google/gemma-4-31b-it",
            },
            "captured_turn_context": {
                "schema": "forge_captured_turn_context_v1",
                "selected_model_token": "google/gemma-4-31b-it",
            },
        },
    )

    continue_payload = service.apply_irb_action(
        {
            "session_id": "session.phase4.recommend",
            "turn_id": payload["turn_id"],
            "action_id": "action.submit_continue",
            "action_type": "submit_and_continue",
            "state": payload["irb"]["recommended_state"],
        }
    )

    assert continue_payload["irb"]["schema"] == "forge_irb_v2"
    assert continue_payload["continuation"]["status"] == "continued"
    assert runtime.agent_manager.calls[-1]["query"] == "Draft the next step."
    assert (
        runtime.agent_manager.calls[-1]["session_overrides"]["selected_model_token"]
        == "google/gemma-4-31b-it"
    )

    clear_service_container()
