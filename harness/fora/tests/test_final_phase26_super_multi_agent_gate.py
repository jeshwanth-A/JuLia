from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.backend.services.super_multi_agent_service import SuperMultiAgentRunService


USER_ID = "phase26-user"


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
        "project_id": "project.phase26",
        "session_id": "session.phase26",
        "context_type": "build",
        "selected_model_token": "openai/gpt-5.5-owner",
        "selected_tool_ids": ["read_file", "write_file", "register_tool"],
        "resource_read_refs": [{"ref": "files/phase26-input.md", "kind": "file"}],
        "resource_write_refs": [
            {"ref": "files/phase26-shared-plan.md", "kind": "file"}
        ],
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
            "max_owner_nodes_total": 5,
            "max_worker_nodes_total": 8,
            "max_commands_total": 16,
            "max_active_leases": 4,
            "max_model_calls": 10,
        },
        "captured_turn_context": {
            "schema": "forge_captured_turn_context_v1",
            "project_id": "project.phase26",
            "session_id": "session.phase26",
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


class _Phase26Runner:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        self.calls.append({"text": text, "context": dict(context)})
        assert context["taskation_mode"] == "single_agent"
        assert context["captured_turn_context"]["taskation_mode"] == "single_agent"
        assert context["super_multi_agent_parent_run_id"]
        assert context["super_multi_agent_command_id"]
        assert context["super_multi_agent_owner_id"]
        assert context["super_multi_agent_spawn_depth"] in {1, 2}
        assert context["persist_session_exchange"] is False
        assert context["capability_selection"] == ["use_existing_tools"]
        assert context["selected_tool_ids"] == ["read_file"]

        if context["super_multi_agent_child_role"] == "reviewer":
            return {
                "status": "complete",
                "public_text": "Reviewer verified the nested owner evidence.",
                "action_truth": _truth(
                    context,
                    [
                        (
                            "verified",
                            "Checked nested owner output against the command objective.",
                        )
                    ],
                    "Phase 26 reviewer passed.",
                ),
                "verification_results": [
                    {
                        "resource_id": "verification.phase26.nested",
                        "kind": "verification",
                        "label": "Phase 26 nested verification",
                        "status": "passed",
                        "verification_id": "phase26-nested-review",
                        "target_ref": context["super_multi_agent_parent_run_id"],
                        "method": "acceptance_check",
                        "result": "passed",
                        "evidence": [],
                    }
                ],
            }
        return {
            "status": "complete",
            "public_text": "Worker produced nested Super Multi Agent evidence.",
            "action_truth": _truth(
                context,
                [
                    ("attempted", "Read the inherited Super authority scope."),
                    ("changed", "Produced nested owner evidence."),
                ],
                "Phase 26 worker evidence produced.",
            ),
            "response_resources": [
                {
                    "resource_id": "report.phase26.worker",
                    "kind": "report",
                    "label": "Phase 26 worker report",
                    "status": "available",
                }
            ],
        }


def _recursive_gate_commands() -> list[dict[str, Any]]:
    return [
        {
            "kind": "spawn_owner",
            "heading": "Phase 26 Delivery Owner",
            "objective": "Own the recursive delivery lane.",
            "rationale": "The gate needs a command-governed sub-owner.",
            "required_capabilities": ["use_existing_tools"],
            "budget_reservation": {"max_model_calls": 3},
            "child_capability_selection": ["use_existing_tools"],
            "child_allowed_tool_ids": ["read_file"],
            "child_resource_read_refs": [
                {"ref": "files/phase26-input.md", "kind": "file"}
            ],
            "child_resource_write_refs": [],
            "child_budget_slice": {"max_model_calls": 3},
            "child_commands": [
                {
                    "kind": "spawn_owner",
                    "heading": "Phase 26 Review Owner",
                    "objective": "Own nested verification inside inherited authority.",
                    "rationale": "Super mode must support multiple owner agents.",
                    "required_capabilities": ["use_existing_tools"],
                    "budget_reservation": {"max_model_calls": 2},
                    "child_capability_selection": ["use_existing_tools"],
                    "child_allowed_tool_ids": ["read_file"],
                    "child_resource_read_refs": [
                        {"ref": "files/phase26-input.md", "kind": "file"}
                    ],
                    "child_resource_write_refs": [],
                    "child_budget_slice": {"max_model_calls": 2},
                    "child_commands": [
                        {
                            "kind": "spawn_worker",
                            "heading": "Nested Evidence Worker",
                            "objective": "Return inspectable nested owner evidence.",
                            "required_capabilities": ["use_existing_tools"],
                            "required_tool_ids": ["read_file"],
                            "budget_reservation": {"max_model_calls": 1},
                        },
                        {
                            "kind": "spawn_reviewer",
                            "heading": "Nested Verification Reviewer",
                            "objective": "Verify nested owner evidence.",
                            "required_capabilities": ["use_existing_tools"],
                            "required_tool_ids": ["read_file"],
                            "budget_reservation": {"max_model_calls": 1},
                        },
                    ],
                },
                {
                    "kind": "spawn_worker",
                    "heading": "Capability Boundary Probe",
                    "objective": "Try to create a tool without inherited create authority.",
                    "required_capabilities": ["create_tools"],
                    "required_tool_ids": ["register_tool"],
                    "budget_reservation": {"max_model_calls": 1},
                },
            ],
        }
    ]


def test_phase26_recursive_gate_proves_nested_owners_scope_and_nonstop(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase26Runner()

    payload = service.run(
        user_id=USER_ID,
        objective="Prove Super Multi Agent recursive governance for Phase 26.",
        parent_context=_context(
            continuation_mode="nonstop",
            nonstop_run_id="nonstop.phase26",
            super_multi_agent_commands=_recursive_gate_commands(),
        ),
        turn_id="turn.phase26.recursive",
        child_query_runner=runner,
    )

    graph = payload["super_multi_agent_run_graph"]
    assert payload["status"] == "blocked"
    assert graph["schema"] == "super_multi_agent_run_graph_v1"
    assert graph["taskation_mode"] == "super_multi_agent"
    assert graph["nonstop_run_id"] == "nonstop.phase26"
    assert graph["continuation_mode"] == "nonstop"
    assert len(graph["owner_nodes"]) == 3
    assert [owner["spawn_depth"] for owner in graph["owner_nodes"]] == [0, 1, 2]
    assert graph["owner_nodes"][2]["parent_agent_id"] == graph["owner_nodes"][1]["agent_id"]
    assert graph["owner_nodes"][2]["owner_path"] == [
        graph["root_owner_id"],
        graph["owner_nodes"][1]["agent_id"],
        graph["owner_nodes"][2]["agent_id"],
    ]
    assert len(graph["worker_nodes"]) == 1
    assert len(graph["reviewer_nodes"]) == 1
    assert len(runner.calls) == 2
    assert graph["authority_scopes"][1]["capability_selection"] == [
        "use_existing_tools"
    ]
    assert graph["authority_scopes"][2]["allowed_tool_ids"] == ["read_file"]

    rejected = [
        command
        for command in graph["command_ledger"]
        if command["status"] == "rejected"
    ]
    assert len(rejected) == 1
    assert rejected[0]["rejection"]["code"] == "capability_not_selected"
    assert graph["verification"]["passed_count"] >= 1
    assert graph["synthesis"]["accepted_outputs"]
    assert graph["synthesis"]["blocked_paths"]
    assert {
        row["state"] for row in graph["action_truth"]["states"]
    } >= {"planned", "attempted", "changed", "verified", "blocked", "next"}
    assert {
        row["kind"] for row in graph["response_resources"]
    } >= {"super_multi_agent_graph", "command_ledger"}

    paused = service.pause_graph(
        USER_ID,
        graph["run_id"],
        actor_id="user.phase26",
        reason="Pause Nonstop Super graph for the Phase 26 gate.",
    )["run"]
    assert paused["status"] == "blocked"
    assert paused["command_ledger"][-1]["kind"] == "pause_lane"
    assert paused["command_ledger"][-1]["priority"] == 100
    assert paused["command_ledger"][-1]["override"]["actor_type"] == "user"


def test_phase26_conflict_expiry_retry_and_recover_gate(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    graph = service.create_graph(
        user_id=USER_ID,
        objective="Exercise command expiry and retry/recover.",
        parent_context=_context(
            continuation_mode="nonstop",
            nonstop_run_id="nonstop.phase26.expiry",
            super_multi_agent_runtime_limits={
                "max_owner_depth": 1,
                "max_commands_total": 10,
                "max_active_leases": 2,
                "max_model_calls": 6,
            },
        ),
        turn_id="turn.phase26.expiry",
    )
    root = graph.owner_nodes[0]
    scope = graph.authority_scopes[0]
    expiring = service._command_from_spec(
        graph,
        issuer=root,
        spec={
            "kind": "mutate_resource",
            "objective": "Hold an expiring lease on the shared plan.",
            "resource_write_refs": [
                {"ref": "files/phase26-shared-plan.md", "kind": "file"}
            ],
            "budget_reservation": {"max_model_calls": 1},
            "expires_at": "2000-01-01T00:00:00+00:00",
            "priority": 70,
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph, expiring, created = service.propose_command(
        graph,
        expiring,
        issuer_scope=scope,
    )
    assert created is True
    graph, expiring = service.acquire_lease(graph, expiring, scope=scope)
    assert expiring is not None
    graph = service._save(graph)

    expired = service.expire_leases(USER_ID, graph.run_id)["run"]
    assert expired["status"] == "blocked"
    assert expired["leases"][0]["status"] == "expired"
    assert expired["command_ledger"][0]["status"] == "expired"

    retry = service.retry_command(
        USER_ID,
        graph.run_id,
        expired["command_ledger"][0]["command_id"],
    )
    assert retry["safe_to_replay"] is True
    recovered = service.recover_graph(USER_ID, graph.run_id)["run"]
    assert recovered["status"] == "blocked"
    assert recovered["synthesis"]["expired_paths"]

    graph = service.create_graph(
        user_id=USER_ID,
        objective="Exercise active command conflict governance.",
        parent_context=_context(),
        turn_id="turn.phase26.conflict",
    )
    root = graph.owner_nodes[0]
    scope = graph.authority_scopes[0]
    active = service._command_from_spec(
        graph,
        issuer=root,
        spec={
            "kind": "mutate_resource",
            "objective": "Write the shared plan first.",
            "resource_write_refs": [
                {"ref": "files/phase26-shared-plan.md", "kind": "file"}
            ],
            "budget_reservation": {"max_model_calls": 1},
            "priority": 80,
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph, active, _ = service.propose_command(graph, active, issuer_scope=scope)
    graph, active = service.acquire_lease(graph, active, scope=scope)
    assert active is not None

    blocked = service._command_from_spec(
        graph,
        issuer=root,
        spec={
            "kind": "mutate_resource",
            "objective": "Write the shared plan differently.",
            "resource_write_refs": [
                {"ref": "files/phase26-shared-plan.md", "kind": "file"}
            ],
            "budget_reservation": {"max_model_calls": 1},
            "priority": 20,
        },
        root_command_id=None,
        parent_command_id=None,
    )
    graph, blocked, created = service.propose_command(graph, blocked, issuer_scope=scope)
    assert created is True
    assert blocked.status == "rejected"
    assert blocked.rejection and blocked.rejection.code == "conflict_blocked"
    assert graph.conflicts
    assert graph.conflicts[0].kind == "same_resource_write"

    stopped = service.stop_graph(
        USER_ID,
        service._save(graph).run_id,
        actor_id="user.phase26",
        reason="Stop the conflicted Super graph.",
    )["run"]
    assert stopped["status"] == "policy_stopped"
    assert all(lease["status"] == "revoked" for lease in stopped["leases"])
    assert stopped["command_ledger"][-1]["kind"] == "stop_lane"
    assert stopped["command_ledger"][-1]["override"]["kind"] == "stop"
