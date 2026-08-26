from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.multi_agent_service import MultiAgentRunService
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.tests.test_phase2_turn_orchestrator import (
    _NullLock,
    _TrackingContextStore,
    _build_kernel_bundle,
)


USER_ID = "phase20-user"


def _memory_service(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> MultiAgentRunService:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    return MultiAgentRunService(persistence=PersistenceService())


def _parent_context(**overrides: Any) -> Dict[str, Any]:
    context = {
        "user_id": USER_ID,
        "project_id": "project.phase20",
        "session_id": "session.phase20",
        "context_type": "coding",
        "selected_model_token": "openai/gpt-5.5-owner",
        "selected_tool_ids": ["read_file", "search_store", "register_tool"],
        "capability_selection": [
            "use_existing_tools",
            "create_tools",
            "use_store",
        ],
        "control_policy": "forge_chooses",
        "continuation_mode": "checkpoint",
        "memory_scope": "workspace",
        "access_scope": "workspace",
        "captured_turn_context": {
            "schema": "forge_captured_turn_context_v1",
            "project_id": "project.phase20",
            "session_id": "session.phase20",
            "selected_model_token": "openai/gpt-5.5-owner",
            "taskation_mode": "multi_agent",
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
            "taskation_mode": "multi_agent",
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


class _RecordingChildRunner:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        self.calls.append({"text": text, "context": dict(context)})
        assert context["taskation_mode"] == "single_agent"
        assert context["multi_agent_spawn_depth"] == 1
        assert context["multi_agent_parent_run_id"]
        assert context["captured_turn_context"]["taskation_mode"] == "single_agent"
        role = context["multi_agent_child_role"]
        if role == "reviewer":
            return {
                "status": "complete",
                "public_text": "Reviewer verified the child report with a concrete check.",
                "response": "Reviewer verified the child report with a concrete check.",
                "action_truth": {
                    "schema": "action_truth_v1",
                    "turn_id": context["multi_agent_child_task_id"],
                    "session_id": context["session_id"],
                    "project_id": context["project_id"],
                    "states": [
                        {
                            "state": "verified",
                            "description": "Checked the child report against the acceptance criteria.",
                        }
                    ],
                    "summary": "Reviewer passed.",
                },
                "verification_results": [
                    {
                        "verification_id": "phase20-review",
                        "target_ref": "child-report",
                        "method": "acceptance_check",
                        "result": "passed",
                        "evidence": [],
                        "notes": "Concrete review passed.",
                    }
                ],
            }
        return {
            "status": "complete",
            "public_text": "Child produced a scoped implementation report.",
            "response": "Child produced a scoped implementation report.",
            "action_truth": {
                "schema": "action_truth_v1",
                "turn_id": context["multi_agent_child_task_id"],
                "session_id": context["session_id"],
                "project_id": context["project_id"],
                "states": [
                    {
                        "state": "attempted",
                        "description": "Inspected the scoped child context.",
                    },
                    {
                        "state": "changed",
                        "description": "Produced child report.",
                    },
                ],
                "summary": "Child report produced.",
            },
            "irb": {
                "schema": "forge_irb_v2",
                "resources": [
                    {
                        "resource_id": "report.phase20-child",
                        "kind": "report",
                        "label": "Phase 20 child report",
                        "status": "available",
                    }
                ],
            },
        }


def test_phase20_dynamic_allocation_guild_model_scope_and_parent_synthesis(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    runner = _RecordingChildRunner()

    payload = service.run(
        user_id=USER_ID,
        objective="Build a serious launch architecture and verify the risky parts.",
        parent_context=_parent_context(
            multi_agent_guild_presets=[
                {
                    "preset_id": "frontend",
                    "heading": "Frontend Specialist",
                    "model_token": "google/gemini-3.1-pro",
                    "guidance": "Focus on workspace UX.",
                    "enabled": True,
                    "priority": 1,
                }
            ],
            multi_agent_child_tasks=[
                {
                    "heading": "Frontend Specialist",
                    "bounded_task": "Inspect the workspace UX implications.",
                    "assignment_reason": "Guild preset fits the visible workspace risk.",
                    "guild_preset_id": "frontend",
                    "expected_output": {
                        "kind": "analysis",
                        "description": "Workspace UX report.",
                        "must_verify": True,
                    },
                },
                {
                    "heading": "Verification Reviewer",
                    "role": "reviewer",
                    "bounded_task": "Verify the child report against acceptance criteria.",
                    "assignment_reason": "Independent review materially improves confidence.",
                    "expected_output": {
                        "kind": "verification",
                        "description": "Concrete verification result.",
                    },
                },
            ],
        ),
        turn_id="turn.phase20.parent",
        child_query_runner=runner,
    )

    graph = payload["multi_agent_run_graph"]
    assert payload["status"] == "complete"
    assert graph["schema"] == "multi_agent_run_graph_v1"
    assert graph["status"] == "complete"
    assert graph["owner_agent"]["role"] == "owner"
    assert len(graph["children"]) == 2
    assert graph["children"][0]["model_token"] == "google/gemini-3.1-pro"
    assert graph["children"][0]["model_selection_source"] == "guild_preset"
    assert graph["children"][1]["role"] == "reviewer"
    assert graph["verification"]["passed_count"] == 1
    assert graph["synthesis"]["accepted_outputs"]
    assert graph["action_truth"]["schema"] == "action_truth_v1"
    assert {row["state"] for row in graph["action_truth"]["states"]} >= {
        "planned",
        "attempted",
        "changed",
        "verified",
        "next",
    }
    assert runner.calls[0]["context"]["memory_scope"] == "workspace"
    assert runner.calls[0]["context"]["access_scope"] == "workspace"
    assert runner.calls[0]["context"]["selected_tool_ids"] == [
        "read_file",
        "search_store",
        "register_tool",
    ]

    saved = service.get(USER_ID, graph["run_id"])["run"]
    assert saved["run_id"] == graph["run_id"]
    assert saved["children"][0]["input"]["capability_selection"] == [
        "use_existing_tools",
        "create_tools",
        "use_store",
    ]


def test_phase20_capability_gating_budget_limit_and_no_recursion(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    runner = _RecordingChildRunner()

    payload = service.run(
        user_id=USER_ID,
        objective="Delegate one valid task and one store task without store permission.",
        parent_context=_parent_context(
            capability_selection=["use_existing_tools"],
            selected_tool_ids=["read_file", "search_store", "register_tool"],
            multi_agent_runtime_limits={"max_children_total": 3},
            multi_agent_child_tasks=[
                {
                    "heading": "Existing Tool Analyst",
                    "bounded_task": "Analyze using existing tools only.",
                    "required_capabilities": ["use_existing_tools"],
                },
                {
                    "heading": "Store Scout",
                    "bounded_task": "Search for a store package.",
                    "required_capabilities": ["use_store"],
                },
            ],
        ),
        turn_id="turn.phase20.gated",
        child_query_runner=runner,
    )

    graph = payload["multi_agent_run_graph"]
    assert graph["status"] == "blocked"
    assert len(graph["children"]) == 2
    assert len(runner.calls) == 1
    assert runner.calls[0]["context"]["selected_tool_ids"] == ["read_file"]
    assert runner.calls[0]["context"]["taskation_mode"] == "single_agent"
    blocked = graph["children"][1]
    assert blocked["status"] == "blocked"
    assert "use_store" in blocked["output"]["blocked_reason"]
    assert graph["runtime_limits"]["max_spawn_depth"] == 1

    budgeted = service.run(
        user_id=USER_ID,
        objective="Attempt too many child tasks.",
        parent_context=_parent_context(
            multi_agent_runtime_limits={"max_children_total": 1},
            multi_agent_child_tasks=[
                {"heading": "One", "bounded_task": "First task."},
                {"heading": "Two", "bounded_task": "Second task."},
            ],
        ),
        turn_id="turn.phase20.budget",
        child_query_runner=_RecordingChildRunner(),
    )
    assert budgeted["status"] == "blocked"
    assert budgeted["multi_agent_status"] == "budget_exhausted"
    assert len(budgeted["multi_agent_run_graph"]["children"]) == 1


class _Phase20ToolManager:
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
        return []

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


class _Phase20AgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def plan_multi_agent_children(self, **_kwargs):
        return [
            {
                "heading": "Implementation Analyst",
                "bounded_task": "Analyze the implementation path.",
                "model_token": "openai/gpt-5.5-child",
                "expected_output": {
                    "kind": "analysis",
                    "description": "Implementation report.",
                    "must_verify": True,
                },
            },
            {
                "heading": "Verification Reviewer",
                "role": "reviewer",
                "bounded_task": "Verify the implementation report.",
                "expected_output": {
                    "kind": "verification",
                    "description": "Reviewer result.",
                },
            },
        ]

    def respond_bounded(self, query: str, context, **metadata):
        self.calls.append(
            {"query": query, "context": context, "metadata": dict(metadata)}
        )
        assert context.taskation_mode == "single_agent"
        assert context.multi_agent_parent_run_id
        assert context.multi_agent_spawn_depth == 1
        if context.multi_agent_child_role == "reviewer":
            return {
                "response": "Reviewer passed the Multi Agent synthesis check.",
                "status": "complete",
                "steps": [
                    {
                        "tool_calls": [
                            {
                                "name": "verify_multi_agent_result",
                                "arguments": {
                                    "target_ref": context.multi_agent_parent_run_id
                                },
                            }
                        ],
                        "observations": [
                            {
                                "tool_name": "verify_multi_agent_result",
                                "success": True,
                                "result": {
                                    "verification_id": "phase20-agent-review",
                                    "target_ref": context.multi_agent_parent_run_id,
                                    "method": "reviewer_child",
                                    "result": "passed",
                                    "evidence": [],
                                },
                            }
                        ],
                    }
                ],
            }
        return {
            "response": "Implementation child produced an inspectable report.",
            "status": "complete",
            "steps": [],
        }


class _Phase20Runtime:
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


def test_phase20_agent_service_routes_multi_agent_mode_through_graph_runtime(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _Phase20ToolManager()
    agent_manager = _Phase20AgentManager()
    runtime = _Phase20Runtime(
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
        multi_agent_service=MultiAgentRunService(persistence=PersistenceService()),
    )

    payload = service.query(
        "Use Multi Agent to design and verify a serious implementation path.",
        _parent_context(
            selected_tool_ids=[],
            capability_selection=["use_existing_tools"],
            taskation_mode="multi_agent",
            session_overrides={
                "selected_model_token": "openai/gpt-5.5-owner",
                "taskation_mode": "multi_agent",
                "capability_selection": ["use_existing_tools"],
                "continuation_mode": "checkpoint",
                "control_policy": "forge_chooses",
                "memory_scope": "workspace",
                "access_scope": "workspace",
            },
            captured_turn_context={
                "schema": "forge_captured_turn_context_v1",
                "project_id": "project.phase20",
                "session_id": "session.phase20",
                "selected_model_token": "openai/gpt-5.5-owner",
                "taskation_mode": "multi_agent",
                "capability_selection": ["use_existing_tools"],
                "continuation_mode": "checkpoint",
                "control_policy": "forge_chooses",
                "memory_scope": "workspace",
                "access_scope": "workspace",
            },
        ),
    )

    assert payload["schema"] == "response_envelope_v1"
    assert payload["multi_agent_run_id"]
    assert payload["multi_agent_run_graph"]["status"] == "complete"
    assert len(payload["multi_agent_run_graph"]["children"]) == 2
    assert len(agent_manager.calls) == 2
    assert payload["action_truth"]["schema"] == "action_truth_v1"
    assert "verified" in {
        row["state"] for row in payload["action_truth"]["states"]
    }
    latest_turn = turn_kernel.get_latest_turn("session.phase20")
    outcome = latest_turn.intent_frame["turn_outcome"]
    assert outcome["taskation_mode"] == "multi_agent"
    assert outcome["multi_agent_run_id"] == payload["multi_agent_run_id"]
    assert outcome["multi_agent_run_graph"]["schema"] == "multi_agent_run_graph_v1"
