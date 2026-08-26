from __future__ import annotations

from threading import RLock
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
import harness.fora.backend.services.agent_service as agent_service_module
from harness.fora.backend.services.agent_service import AgentService
from system import ExecutionScope, TurnStatus
from system.kernel.proposal_manager import ProposalManager
from system.kernel.turn_kernel import TurnKernel
from system.storage.execution_scope_store import ExecutionScopeStore
from system.storage.observation_store import ObservationStore
from system.storage.proposal_store import ProposalStore
from system.storage.turn_state_store import TurnStateStore
from tools.contracts import ToolDefinition
from tools.runtime.tool_manager import ToolManager


client = TestClient(app)


def _build_kernel_bundle(tmp_path):
    root = tmp_path / "kernel"
    turn_store = TurnStateStore(root=root)
    observation_store = ObservationStore(root=root)
    kernel = TurnKernel(
        turn_state_store=turn_store,
        observation_store=observation_store,
    )
    proposal_manager = ProposalManager(
        proposal_store=ProposalStore(root=root),
        execution_scope_store=ExecutionScopeStore(root=root),
        turn_kernel=kernel,
    )
    return kernel, proposal_manager


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 4 Scope User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def test_phase4_proposal_manager_reuses_locked_scope_across_follow_up_turns(
    tmp_path,
) -> None:
    kernel, proposal_manager = _build_kernel_bundle(tmp_path)

    first_turn = kernel.start_turn(session_id="session.phase4.reuse")
    proposal, scope = proposal_manager.lock_selection(
        session_id="session.phase4.reuse",
        turn_id=first_turn.turn_id,
        approved_tool_ids=["alpha"],
    )
    assert proposal is not None
    assert scope is not None

    second_turn = kernel.start_turn(session_id="session.phase4.reuse")
    selection_state = proposal_manager.ensure_scope_for_turn(
        session_id="session.phase4.reuse",
        turn_id=second_turn.turn_id,
    )

    assert selection_state["source"] == "inherited"
    assert selection_state["execution_scope"]["scope_id"] == scope.scope_id
    assert selection_state["execution_scope"]["allowed_tool_ids"] == ["alpha"]
    reloaded_turn = kernel.get_turn("session.phase4.reuse", second_turn.turn_id)
    assert reloaded_turn is not None
    assert reloaded_turn.execution_scope_ref == scope.scope_id
    assert reloaded_turn.proposal_ref == proposal.proposal_id


def test_phase4_tool_manager_enforces_current_execution_scope(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="alpha",
            description="Alpha",
            parameters={},
            handler=lambda _args: {"tool": "alpha"},
        )
    )
    manager.register(
        ToolDefinition(
            name="beta",
            description="Beta",
            parameters={},
            handler=lambda _args: {"tool": "beta"},
        )
    )
    scope = ExecutionScope(
        scope_id="scope.phase4.tools",
        turn_id="turn.phase4.tools",
        allowed_tool_ids=["alpha"],
    )

    with manager.execution_scope_binding(scope):
        assert manager.execute("alpha", {})["tool"] == "alpha"
        with pytest.raises(RuntimeError, match="outside the approved execution scope"):
            manager.execute("beta", {})


def test_phase4_agent_service_enforces_selected_tool_scope_during_query(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    kernel, proposal_manager = _build_kernel_bundle(tmp_path)
    tool_manager = ToolManager(working_dir=tmp_path / "workspace", register_builtin=False)
    tool_manager.register(
        ToolDefinition(
            name="alpha",
            description="Alpha",
            parameters={},
            handler=lambda _args: {"tool": "alpha"},
        )
    )
    tool_manager.register(
        ToolDefinition(
            name="beta",
            description="Beta",
            parameters={},
            handler=lambda _args: {"tool": "beta"},
        )
    )

    class _AgentManagerStub:
        def respond(self, _query: str, _context):
            tool_manager.execute("beta", {})
            return {"response": "unreachable", "steps": []}

    class _RuntimeStub:
        def __init__(self):
            self.turn_kernel = kernel
            self.proposal_manager = proposal_manager
            self.tool_manager = tool_manager
            self.agent_manager = _AgentManagerStub()
            self.agent_lock = RLock()

        def mark_model_dirty(self) -> int:
            return 0

    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: _RuntimeStub())
    service = AgentService(turn_kernel=kernel, proposal_manager=proposal_manager)

    with pytest.raises(RuntimeError, match="outside the approved execution scope"):
        service.query(
            "Use #alpha",
            {
                "session_id": "session.phase4.query",
                "selected_tool_ids": ["alpha"],
            },
        )

    latest_turn = kernel.get_latest_turn("session.phase4.query")
    assert latest_turn is not None
    assert latest_turn.status == TurnStatus.FAILED
    assert latest_turn.execution_scope_ref is not None
    scope = proposal_manager.get_current_execution_scope(
        "session.phase4.query",
        turn_id=latest_turn.turn_id,
    )
    assert scope is not None
    assert scope.allowed_tool_ids == ["alpha"]


def test_phase4_api_exposes_selection_state_and_current_scope() -> None:
    headers = _auth_headers("phase4-selection")
    session_id = f"session.phase4.{uuid.uuid4().hex[:8]}"

    locked = client.post(
        "/api/agent/selection/lock",
        headers=headers,
        json={"session_id": session_id, "approved_tool_ids": ["list_tools"]},
    )
    assert locked.status_code == 200, locked.text
    locked_payload = locked.json()
    assert locked_payload["source"] == "selection"
    assert locked_payload["execution_scope"]["allowed_tool_ids"] == ["list_tools"]

    scope_response = client.get(
        "/api/agent/scope/current",
        headers=headers,
        params={"session_id": session_id},
    )
    assert scope_response.status_code == 200, scope_response.text
    assert scope_response.json()["execution_scope"]["allowed_tool_ids"] == ["list_tools"]

    context_response = client.get(
        "/api/agent/context",
        headers=headers,
        params={"session_id": session_id},
    )
    assert context_response.status_code == 200, context_response.text
    assert (
        context_response.json()["selection_state"]["execution_scope"]["allowed_tool_ids"]
        == ["list_tools"]
    )
