from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.backend.services.super_multi_agent_service import (
    SuperMultiAgentRunService,
)
from harness.fora.tests.test_phase2_turn_orchestrator import (
    _NullLock,
    _TrackingContextStore,
    _build_kernel_bundle,
)


USER_ID = "phase24-user"


def _service(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> SuperMultiAgentRunService:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    return SuperMultiAgentRunService(persistence=PersistenceService())


def _context(**overrides: Any) -> Dict[str, Any]:
    context: Dict[str, Any] = {
        "user_id": USER_ID,
        "project_id": "project.phase24",
        "session_id": "session.phase24",
        "context_type": "build",
        "selected_model_token": "openai/gpt-5.5-owner",
        "selected_tool_ids": [
            "read_file",
            "write_file",
            "register_tool",
            "test_tool",
            "search_store",
        ],
        "resource_read_refs": [{"ref": "files/phase24-input.md", "kind": "file"}],
        "resource_write_refs": [{"ref": "files/phase24-plan.md", "kind": "file"}],
        "capability_selection": [
            "use_existing_tools",
            "create_tools",
            "use_store",
        ],
        "control_policy": "forge_chooses",
        "continuation_mode": "checkpoint",
        "memory_scope": "workspace",
        "access_scope": "workspace",
        "super_multi_agent_runtime_limits": {
            "max_owner_depth": 2,
            "max_owner_nodes_total": 4,
            "max_worker_nodes_total": 6,
            "max_commands_total": 12,
            "max_active_leases": 4,
            "max_model_calls": 8,
        },
        "captured_turn_context": {
            "schema": "forge_captured_turn_context_v1",
            "project_id": "project.phase24",
            "session_id": "session.phase24",
            "selected_model_token": "openai/gpt-5.5-owner",
            "taskation_mode": "super_multi_agent",
            "capability_selection": [
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
            "continuation_mode": "checkpoint",
            "control_policy": "forge_chooses",
            "memory_scope": "workspace",
            "access_scope": "workspace",
        },
        "session_overrides": {
            "selected_model_token": "openai/gpt-5.5-owner",
            "taskation_mode": "super_multi_agent",
            "capability_selection": [
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
            "continuation_mode": "checkpoint",
            "control_policy": "forge_chooses",
            "memory_scope": "workspace",
            "access_scope": "workspace",
        },
    }
    context.update(overrides)
    return context


class _Phase24Runner:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        self.calls.append({"text": text, "context": dict(context)})
        assert context["taskation_mode"] == "single_agent"
        assert context["captured_turn_context"]["taskation_mode"] == "single_agent"
        assert context["super_multi_agent_parent_run_id"]
        assert context["super_multi_agent_command_id"]
        assert context["super_multi_agent_owner_id"]
        assert context["super_multi_agent_spawn_depth"] in {0, 1}
        assert context["persist_session_exchange"] is False

        if context["super_multi_agent_child_role"] == "reviewer":
            return {
                "status": "complete",
                "public_text": "Reviewer verified the recursive lane output.",
                "action_truth": _truth(
                    context,
                    [
                        (
                            "verified",
                            "Checked command output against the Super command objective.",
                        )
                    ],
                    "Super reviewer passed.",
                ),
                "verification_results": [
                    {
                        "resource_id": "verification.phase24.recursive",
                        "kind": "verification",
                        "label": "Recursive lane verification",
                        "status": "passed",
                        "verification_id": "phase24-recursive-review",
                        "target_ref": context["super_multi_agent_parent_run_id"],
                        "method": "acceptance_check",
                        "result": "passed",
                        "evidence": [],
                    }
                ],
            }
        return {
            "status": "complete",
            "public_text": "Worker produced a governed recursive implementation report.",
            "action_truth": _truth(
                context,
                [
                    ("attempted", "Read the inherited Super authority scope."),
                    ("changed", "Produced the implementation report."),
                ],
                "Super worker report produced.",
            ),
            "response_resources": [
                {
                    "resource_id": "report.phase24.worker",
                    "kind": "report",
                    "label": "Super worker report",
                    "status": "available",
                }
            ],
        }


def _truth(
    context: Dict[str, Any],
    states: list[tuple[str, str]],
    summary: str,
) -> Dict[str, Any]:
    return {
        "schema": "action_truth_v1",
        "turn_id": context["super_multi_agent_child_task_id"],
        "session_id": context["session_id"],
        "project_id": context["project_id"],
        "states": [
            {"state": state, "description": description}
            for state, description in states
        ],
        "summary": summary,
    }


def _recursive_commands() -> list[dict[str, Any]]:
    return [
        {
            "kind": "spawn_owner",
            "heading": "Recursive Delivery Owner",
            "objective": "Own a bounded recursive implementation lane.",
            "rationale": "The root owner needs a command-governed sub-owner.",
            "required_capabilities": ["use_existing_tools"],
            "budget_reservation": {"max_model_calls": 2},
            "child_capability_selection": ["use_existing_tools"],
            "child_allowed_tool_ids": ["read_file"],
            "child_resource_read_refs": [
                {"ref": "files/phase24-input.md", "kind": "file"}
            ],
            "child_resource_write_refs": [],
            "child_budget_slice": {"max_model_calls": 2},
            "child_commands": [
                {
                    "kind": "spawn_worker",
                    "heading": "Implementation Worker",
                    "objective": "Produce recursive implementation evidence.",
                    "required_capabilities": ["use_existing_tools"],
                    "required_tool_ids": ["read_file"],
                    "budget_reservation": {"max_model_calls": 1},
                },
                {
                    "kind": "spawn_reviewer",
                    "heading": "Verification Reviewer",
                    "objective": "Verify recursive implementation evidence.",
                    "required_capabilities": ["use_existing_tools"],
                    "required_tool_ids": ["read_file"],
                    "budget_reservation": {"max_model_calls": 1},
                },
            ],
        }
    ]


def test_phase24_recursive_owner_scope_inheritance_and_synthesis(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase24Runner()

    payload = service.run(
        user_id=USER_ID,
        objective="Use Super Multi Agent to recursively implement and verify a lane.",
        parent_context=_context(super_multi_agent_commands=_recursive_commands()),
        turn_id="turn.phase24.recursive",
        child_query_runner=runner,
    )

    graph = payload["super_multi_agent_run_graph"]
    assert payload["status"] == "complete"
    assert graph["schema"] == "super_multi_agent_run_graph_v1"
    assert graph["status"] == "complete"
    assert len(graph["owner_nodes"]) == 2
    assert graph["owner_nodes"][1]["parent_agent_id"] == graph["root_owner_id"]
    assert graph["owner_nodes"][1]["spawn_depth"] == 1
    assert graph["owner_nodes"][1]["owner_path"] == [
        graph["root_owner_id"],
        graph["owner_nodes"][1]["agent_id"],
    ]
    child_scope = graph["authority_scopes"][1]
    assert child_scope["capability_selection"] == ["use_existing_tools"]
    assert child_scope["allowed_tool_ids"] == ["read_file"]
    assert child_scope["memory_scope"] == "workspace"
    assert len(graph["command_ledger"]) == 3
    assert {command["status"] for command in graph["command_ledger"]} == {"complete"}
    assert len(graph["worker_nodes"]) == 1
    assert len(graph["reviewer_nodes"]) == 1
    assert graph["verification"]["passed_count"] >= 1
    assert {
        row["state"] for row in graph["action_truth"]["states"]
    } >= {"planned", "attempted", "changed", "verified", "next"}
    assert len(runner.calls) == 2

    saved = service.get(USER_ID, graph["run_id"])["run"]
    assert saved["run_id"] == graph["run_id"]
    assert saved["owner_nodes"][1]["authority_scope_id"] == child_scope["scope_id"]


def test_phase24_scope_expansion_and_idempotency_rejections(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    payload = service.run(
        user_id=USER_ID,
        objective="Reject a child command that asks for unselected capability.",
        parent_context=_context(
            capability_selection=["use_existing_tools"],
            selected_tool_ids=["read_file"],
            super_multi_agent_commands=[
                {
                    "kind": "spawn_worker",
                    "objective": "Create a tool without create_tools selected.",
                    "required_capabilities": ["create_tools"],
                    "required_tool_ids": ["register_tool"],
                    "budget_reservation": {"max_model_calls": 1},
                }
            ],
        ),
        turn_id="turn.phase24.scope",
        child_query_runner=_Phase24Runner(),
    )

    graph = payload["super_multi_agent_run_graph"]
    assert payload["status"] == "blocked"
    rejected = graph["command_ledger"][0]
    assert rejected["status"] == "rejected"
    assert rejected["rejection"]["code"] == "capability_not_selected"
    assert "create_tools" in rejected["rejection"]["message"]
    assert "blocked" in {row["state"] for row in graph["action_truth"]["states"]}

    graph_obj = service.create_graph(
        user_id=USER_ID,
        objective="Check idempotency.",
        parent_context=_context(),
        turn_id="turn.phase24.idempotency",
    )
    root = graph_obj.owner_nodes[0]
    scope = graph_obj.authority_scopes[0]
    command = service._command_from_spec(
        graph_obj,
        issuer=root,
        spec={
            "kind": "inspect_resource",
            "objective": "Inspect one scoped file.",
            "idempotency_key": "same-command",
            "budget_reservation": {"max_model_calls": 0},
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph_obj, first, created = service.propose_command(
        graph_obj,
        command,
        issuer_scope=scope,
    )
    assert created is True
    graph_obj, second, created = service.propose_command(
        graph_obj,
        command,
        issuer_scope=scope,
    )
    assert created is False
    assert first.command_id == second.command_id
    assert len(graph_obj.command_ledger) == 1


def test_phase24_confirmation_required_scope_blocks_command_execution(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase24Runner()

    payload = service.run(
        user_id=USER_ID,
        objective="Do not execute Super commands before confirmation.",
        parent_context=_context(
            confirmation_required=True,
            super_multi_agent_commands=[
                {
                    "kind": "spawn_worker",
                    "heading": "Implementation Worker",
                    "objective": "Should wait for confirmation before execution.",
                    "required_capabilities": ["use_existing_tools"],
                    "required_tool_ids": ["read_file"],
                    "budget_reservation": {"max_model_calls": 1},
                }
            ],
        ),
        turn_id="turn.phase24.confirmation",
        child_query_runner=runner,
    )

    graph = payload["super_multi_agent_run_graph"]
    assert payload["status"] == "blocked"
    assert runner.calls == []
    assert graph["authority_scopes"][0]["confirmation_required"] is True
    rejected = graph["command_ledger"][0]
    assert rejected["status"] == "rejected"
    assert rejected["rejection"]["code"] == "confirmation_required"
    assert rejected["rejection"]["required_user_action"]
    assert graph["synthesis"]["requires_user_choice"] is True
    assert "blocked" in {row["state"] for row in graph["action_truth"]["states"]}


def test_phase24_lease_expiry_resource_conflict_and_override_audit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    graph = service.create_graph(
        user_id=USER_ID,
        objective="Exercise lease and conflict governance.",
        parent_context=_context(
            super_multi_agent_runtime_limits={
                "max_owner_depth": 1,
                "max_commands_total": 8,
                "max_active_leases": 2,
                "max_model_calls": 4,
            }
        ),
        turn_id="turn.phase24.lease",
    )
    root = graph.owner_nodes[0]
    scope = graph.authority_scopes[0]

    first = service._command_from_spec(
        graph,
        issuer=root,
        spec={
            "kind": "mutate_resource",
            "objective": "Write the shared plan file.",
            "resource_write_refs": [{"ref": "files/phase24-plan.md", "kind": "file"}],
            "budget_reservation": {"max_model_calls": 1},
            "expires_at": "2000-01-01T00:00:00+00:00",
            "priority": 60,
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph, first, created = service.propose_command(graph, first, issuer_scope=scope)
    assert created is True
    graph, first = service.acquire_lease(graph, first, scope=scope)
    assert first is not None
    graph = service._save(graph)

    expired = service.expire_leases(USER_ID, graph.run_id)["run"]
    assert expired["leases"][0]["status"] == "expired"
    assert expired["command_ledger"][0]["status"] == "expired"

    graph = service.create_graph(
        user_id=USER_ID,
        objective="Exercise active conflict governance.",
        parent_context=_context(),
        turn_id="turn.phase24.conflict",
    )
    root = graph.owner_nodes[0]
    scope = graph.authority_scopes[0]
    active = service._command_from_spec(
        graph,
        issuer=root,
        spec={
            "kind": "mutate_resource",
            "objective": "Write the shared plan file once.",
            "resource_write_refs": [{"ref": "files/phase24-plan.md", "kind": "file"}],
            "budget_reservation": {"max_model_calls": 1},
            "priority": 70,
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph, active, _ = service.propose_command(graph, active, issuer_scope=scope)
    graph, active = service.acquire_lease(graph, active, scope=scope)
    assert active is not None
    lower = service._command_from_spec(
        graph,
        issuer=root,
        spec={
            "kind": "mutate_resource",
            "objective": "Write the shared plan file differently.",
            "resource_write_refs": [{"ref": "files/phase24-plan.md", "kind": "file"}],
            "budget_reservation": {"max_model_calls": 1},
            "priority": 30,
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph, lower, created = service.propose_command(graph, lower, issuer_scope=scope)
    assert created is True
    assert lower.status == "rejected"
    assert lower.rejection and lower.rejection.code == "conflict_blocked"
    assert graph.conflicts[0].kind == "same_resource_write"

    graph = service._save(graph)
    stopped = service.stop_graph(
        USER_ID,
        graph.run_id,
        actor_id="user.phase24",
        reason="Stop recursive work for the conflict test.",
    )["run"]
    assert stopped["status"] == "policy_stopped"
    assert all(lease["status"] == "revoked" for lease in stopped["leases"])
    stop_command = stopped["command_ledger"][-1]
    assert stop_command["kind"] == "stop_lane"
    assert stop_command["priority"] == 100
    assert stop_command["override"]["actor_type"] == "user"


def test_phase24_budget_exhaustion_nonstop_and_parent_synthesis(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase24Runner()
    payload = service.run(
        user_id=USER_ID,
        objective="Run Super inside one Nonstop iteration with too little budget.",
        parent_context=_context(
            continuation_mode="nonstop",
            nonstop_run_id="nonstop.phase24",
            super_multi_agent_runtime_limits={
                "max_owner_depth": 1,
                "max_commands_total": 6,
                "max_model_calls": 1,
            },
            super_multi_agent_commands=[
                {
                    "kind": "spawn_worker",
                    "objective": "First bounded worker command.",
                    "budget_reservation": {"max_model_calls": 1},
                },
                {
                    "kind": "spawn_worker",
                    "objective": "Second bounded worker command.",
                    "budget_reservation": {"max_model_calls": 1},
                },
            ],
        ),
        turn_id="turn.phase24.nonstop",
        child_query_runner=runner,
    )

    graph = payload["super_multi_agent_run_graph"]
    assert payload["status"] == "blocked"
    assert graph["nonstop_run_id"] == "nonstop.phase24"
    assert graph["continuation_mode"] == "nonstop"
    assert len(runner.calls) == 1
    assert graph["command_ledger"][0]["status"] == "complete"
    assert graph["command_ledger"][1]["status"] == "rejected"
    assert graph["command_ledger"][1]["rejection"]["code"] == "budget_overcommit"
    assert graph["synthesis"]["accepted_outputs"]
    assert graph["synthesis"]["blocked_paths"]
    assert "blocked" in {row["state"] for row in graph["action_truth"]["states"]}

    paused = service.pause_graph(
        USER_ID,
        graph["run_id"],
        actor_id="user.phase24",
        reason="Pause Nonstop Super graph.",
    )["run"]
    assert paused["status"] == "blocked"
    assert paused["command_ledger"][-1]["kind"] == "pause_lane"
    assert paused["command_ledger"][-1]["priority"] == 100


class _Phase24ToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()

    def get_tool_schemas(self, include_hidden: bool = False):
        return [
            {
                "name": "read_file",
                "description": "Read a scoped workspace file.",
                "scope_class": "system",
                "category": "files",
            }
        ]

    def get_route_candidates(self, **_kwargs):
        return [{"tool_names": ["read_file"], "score": 1.0}]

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


class _Phase24AgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def plan_super_multi_agent_commands(self, **_kwargs):
        return _recursive_commands()

    def respond_bounded(self, query: str, context, **metadata):
        self.calls.append(
            {"query": query, "context": context, "metadata": dict(metadata)}
        )
        assert context.taskation_mode == "single_agent"
        assert context.super_multi_agent_parent_run_id
        assert context.super_multi_agent_command_id
        assert context.super_multi_agent_spawn_depth == 1
        if context.super_multi_agent_child_role == "reviewer":
            return {
                "response": "Reviewer verified the Super graph output.",
                "status": "complete",
                "verification_results": [
                    {
                        "verification_id": "phase24-agent-route-review",
                        "target_ref": context.super_multi_agent_parent_run_id,
                        "method": "reviewer_child",
                        "result": "passed",
                        "evidence": [],
                    }
                ],
            }
        return {
            "response": "Worker produced route-level Super graph output.",
            "status": "complete",
            "steps": [],
        }


class _Phase24Runtime:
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


def test_phase24_agent_service_routes_super_mode_through_governed_runtime(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _Phase24ToolManager()
    agent_manager = _Phase24AgentManager()
    runtime = _Phase24Runtime(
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
        super_multi_agent_service=SuperMultiAgentRunService(
            persistence=PersistenceService()
        ),
    )

    payload = service.query(
        "Use Super Multi Agent to recursively implement and verify this plan.",
        _context(
            selected_tool_ids=["read_file"],
            capability_selection=[
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
            taskation_mode="super_multi_agent",
            session_overrides={
                "selected_model_token": "openai/gpt-5.5-owner",
                "taskation_mode": "super_multi_agent",
                "capability_selection": [
                    "use_existing_tools",
                    "create_tools",
                    "use_store",
                ],
                "continuation_mode": "checkpoint",
                "control_policy": "forge_chooses",
                "memory_scope": "workspace",
                "access_scope": "workspace",
            },
            captured_turn_context={
                "schema": "forge_captured_turn_context_v1",
                "project_id": "project.phase24",
                "session_id": "session.phase24",
                "selected_model_token": "openai/gpt-5.5-owner",
                "taskation_mode": "super_multi_agent",
                "capability_selection": [
                    "use_existing_tools",
                    "create_tools",
                    "use_store",
                ],
                "continuation_mode": "checkpoint",
                "control_policy": "forge_chooses",
                "memory_scope": "workspace",
                "access_scope": "workspace",
            },
        ),
    )

    assert payload["schema"] == "response_envelope_v1"
    assert payload["super_multi_agent_run_id"]
    graph = payload["super_multi_agent_run_graph"]
    assert graph["status"] == "complete"
    assert len(graph["owner_nodes"]) == 2
    assert len(graph["command_ledger"]) == 3
    assert len(agent_manager.calls) == 2
    assert payload["action_truth"]["schema"] == "action_truth_v1"
    assert "verified" in {
        row["state"] for row in payload["action_truth"]["states"]
    }
    latest_turn = turn_kernel.get_latest_turn("session.phase24")
    outcome = latest_turn.intent_frame["turn_outcome"]
    assert outcome["taskation_mode"] == "super_multi_agent"
    assert outcome["super_multi_agent_run_id"] == payload["super_multi_agent_run_id"]
    assert (
        outcome["super_multi_agent_run_graph"]["schema"]
        == "super_multi_agent_run_graph_v1"
    )
