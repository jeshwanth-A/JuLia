from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.multi_agent_service import MultiAgentRunService
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


USER_ID = "phase22-user"


def _service(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> MultiAgentRunService:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    return MultiAgentRunService(persistence=PersistenceService())


def _context(**overrides: Any) -> Dict[str, Any]:
    context = {
        "user_id": USER_ID,
        "project_id": "project.phase22",
        "session_id": "session.phase22",
        "context_type": "build",
        "selected_model_token": "openai/gpt-5.5-owner",
        "selected_tool_ids": [
            "read_file",
            "write_file",
            "register_tool",
            "test_tool",
            "search_store",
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
        "captured_turn_context": {
            "schema": "forge_captured_turn_context_v1",
            "project_id": "project.phase22",
            "session_id": "session.phase22",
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


class _Phase22GateRunner:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        self.calls.append({"text": text, "context": dict(context)})
        assert context["taskation_mode"] == "single_agent"
        assert context["multi_agent_spawn_depth"] == 1
        assert context["captured_turn_context"]["taskation_mode"] == "single_agent"
        assert context["multi_agent_parent_run_id"]
        assert context["persist_session_exchange"] is False

        if context["multi_agent_child_role"] == "reviewer":
            return {
                "status": "complete",
                "public_text": "Reviewer checked the delegated outputs against the acceptance criteria.",
                "action_truth": _truth(
                    context,
                    [
                        (
                            "verified",
                            "Matched each child output to the parent acceptance criteria.",
                        )
                    ],
                    "Reviewer verification passed.",
                ),
                "verification_results": [
                    {
                        "resource_id": "verification.phase22.parent",
                        "kind": "verification",
                        "label": "Parent synthesis verification",
                        "status": "passed",
                        "verification_id": "phase22-parent-review",
                        "target_ref": context["multi_agent_parent_run_id"],
                        "method": "acceptance_check",
                        "result": "passed",
                        "evidence": [],
                    }
                ],
            }

        if "create and test a small project tool" in text.lower():
            return {
                "status": "complete",
                "public_text": "Tool child registered, tested, and used a scoped project helper.",
                "action_truth": _truth(
                    context,
                    [
                        ("attempted", "Registered the scoped helper."),
                        ("verified", "Ran test_tool and received a passing result."),
                    ],
                    "Tool helper is tested.",
                ),
                "steps": [
                    {
                        "observations": [
                            {
                                "tool_name": "register_tool",
                                "success": True,
                                "result": {
                                    "tool_id": "project_phase22_slugify",
                                    "status": "registered",
                                },
                            },
                            {
                                "tool_name": "test_tool",
                                "success": True,
                                "result": {
                                    "tool_id": "project_phase22_slugify",
                                    "passed": True,
                                    "visible_result": "phase-22-gate",
                                },
                            },
                        ]
                    }
                ],
            }

        if "research/data task" in text:
            return {
                "status": "complete",
                "public_text": "Research child produced a scoped data-readiness report.",
                "action_truth": _truth(
                    context,
                    [
                        ("attempted", "Inspected the supplied data assumptions."),
                        ("changed", "Produced the data-readiness report."),
                    ],
                    "Research report produced.",
                ),
                "irb": {
                    "schema": "forge_irb_v2",
                    "resources": [
                        {
                            "resource_id": "report.phase22.research",
                            "kind": "report",
                            "label": "Research data report",
                            "status": "available",
                        }
                    ],
                },
            }

        return {
            "status": "complete",
            "public_text": "Code/design child produced an inspectable implementation report.",
            "action_truth": _truth(
                context,
                [
                    ("attempted", "Inspected the code/design scope."),
                    ("changed", "Produced the implementation report."),
                ],
                "Implementation report produced.",
            ),
            "response_resources": [
                {
                    "resource_id": "report.phase22.design",
                    "kind": "report",
                    "label": "Code/design report",
                    "status": "available",
                },
                {
                    "resource_id": "file.phase22.plan",
                    "kind": "file",
                    "label": "phase22-plan.md",
                    "status": "available",
                    "metadata": {"file_id": "files/phase22-plan.md"},
                },
            ],
        }


def _truth(
    context: Dict[str, Any],
    states: list[tuple[str, str]],
    summary: str,
) -> Dict[str, Any]:
    return {
        "schema": "action_truth_v1",
        "turn_id": context["multi_agent_child_task_id"],
        "session_id": context["session_id"],
        "project_id": context["project_id"],
        "states": [
            {"state": state, "description": description}
            for state, description in states
        ],
        "summary": summary,
    }


def test_phase22_multi_agent_gate_covers_serious_code_research_tool_and_synthesis(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase22GateRunner()

    payload = service.run(
        user_id=USER_ID,
        objective=(
            "Use Multi Agent for a serious launch mission: split code/design, "
            "research/data, project-tool cultivation, and independent verification."
        ),
        parent_context=_context(
            serious_mission={"is_serious": True},
            multi_agent_runtime_limits={"max_children_total": 4},
            multi_agent_guild_presets=[
                {
                    "preset_id": "guild.design",
                    "heading": "Code Design Specialist",
                    "model_token": "google/gemini-3.1-pro",
                    "guidance": "Focus on implementation shape and workspace UX.",
                    "enabled": True,
                    "priority": 1,
                },
                {
                    "preset_id": "guild.research",
                    "heading": "Research Data Specialist",
                    "model_token": "openai/gpt-5.5-research",
                    "guidance": "Focus on evidence quality and data assumptions.",
                    "enabled": True,
                    "priority": 2,
                },
            ],
            multi_agent_child_tasks=[
                {
                    "heading": "Code Design Specialist",
                    "bounded_task": "Run the code/design task test and return inspectable implementation work.",
                    "assignment_reason": "The serious mission has separable UI/runtime design risk.",
                    "guild_preset_id": "guild.design",
                    "expected_output": {
                        "kind": "report",
                        "description": "Code/design implementation report.",
                        "must_verify": True,
                    },
                },
                {
                    "heading": "Research Data Specialist",
                    "bounded_task": "Run the research/data task test and return data-readiness evidence.",
                    "assignment_reason": "The serious mission has separable research/data uncertainty.",
                    "guild_preset_id": "guild.research",
                    "expected_output": {
                        "kind": "analysis",
                        "description": "Research/data readiness report.",
                        "must_verify": True,
                    },
                },
                {
                    "heading": "Tool Cultivation Child",
                    "bounded_task": "Create and test a small project tool where allowed.",
                    "assignment_reason": "Phase 22 must prove child/owner tool creation and use truth.",
                    "model_token": "openai/gpt-5.5-tooling",
                    "model_selection_source": "owner_choice",
                    "required_capabilities": ["create_tools"],
                    "expected_output": {
                        "kind": "tool_output",
                        "description": "Registered and tested tool output.",
                    },
                },
                {
                    "heading": "Verification Reviewer",
                    "role": "reviewer",
                    "bounded_task": "Verify delegated outputs and parent synthesis readiness.",
                    "assignment_reason": "Independent review is required for the gate.",
                    "expected_output": {
                        "kind": "verification",
                        "description": "Reviewer acceptance-check result.",
                    },
                },
            ],
        ),
        turn_id="turn.phase22.gate",
        child_query_runner=runner,
    )

    graph = payload["multi_agent_run_graph"]
    assert payload["status"] == "complete"
    assert graph["status"] == "complete"
    assert graph["owner_agent"]["role"] == "owner"
    assert len(graph["children"]) == 4
    assert [child["heading"] for child in graph["children"]] == [
        "Code Design Specialist",
        "Research Data Specialist",
        "Tool Cultivation Child",
        "Verification Reviewer",
    ]
    assert graph["children"][0]["model_token"] == "google/gemini-3.1-pro"
    assert graph["children"][0]["model_selection_source"] == "guild_preset"
    assert graph["children"][1]["model_token"] == "openai/gpt-5.5-research"
    assert graph["children"][2]["model_selection_source"] == "owner_choice"
    assert graph["children"][2]["output"]["tool_outputs"][0]["kind"] == "tool_output"
    assert graph["children"][2]["output"]["tool_outputs"][1]["label"] == "test_tool output"
    assert graph["verification"]["passed_count"] >= 1
    assert len(graph["synthesis"]["accepted_outputs"]) == 4
    assert graph["synthesis"]["blocked_paths"] == []
    assert graph["synthesis"]["failed_paths"] == []
    assert {
        row["state"] for row in graph["action_truth"]["states"]
    } >= {"planned", "attempted", "changed", "verified", "next"}
    resource_labels = {
        resource["label"] for resource in graph["response_resources"]
    }
    assert {
        "Multi Agent graph",
        "Code/design report",
        "Research data report",
        "register_tool output",
        "test_tool output",
        "Parent synthesis verification",
    } <= resource_labels
    assert all(
        call["context"]["selected_tool_ids"]
        for call in runner.calls
        if call["context"]["multi_agent_child_role"] != "reviewer"
    )


def test_phase22_i_choose_persists_proposals_without_running_children(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase22GateRunner()

    payload = service.run(
        user_id=USER_ID,
        objective="Prepare Multi Agent child proposals but wait because I Choose is active.",
        parent_context=_context(
            control_policy="i_choose",
            multi_agent_child_tasks=[
                {
                    "heading": "Design Proposal",
                    "bounded_task": "Draft the UI implementation proposal.",
                    "model_token": "google/gemini-3.1-pro",
                    "expected_output": {
                        "kind": "report",
                        "description": "UI implementation proposal.",
                    },
                },
                {
                    "heading": "Research Proposal",
                    "bounded_task": "Draft the research/data proposal.",
                    "model_token": "openai/gpt-5.5-research",
                    "expected_output": {
                        "kind": "analysis",
                        "description": "Research proposal.",
                    },
                },
            ],
        ),
        turn_id="turn.phase22.i_choose",
        child_query_runner=runner,
    )

    graph = payload["multi_agent_run_graph"]
    assert payload["status"] == "blocked"
    assert graph["status"] == "blocked"
    assert runner.calls == []
    assert graph["synthesis"]["requires_user_choice"] is True
    assert len(graph["children"]) == 2
    assert {child["status"] for child in graph["children"]} == {"pending"}
    assert graph["children"][0]["input"]["bounded_task"] == "Draft the UI implementation proposal."
    assert graph["children"][1]["model_token"] == "openai/gpt-5.5-research"
    assert {
        row["state"] for row in graph["action_truth"]["states"]
    } == {"planned", "blocked", "next"}
    assert graph["response_resources"][0]["kind"] == "multi_agent_graph"


def test_phase22_multi_agent_nonstop_smoke_persists_graph_boundary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    service = _service(monkeypatch, tmp_path)
    runner = _Phase22GateRunner()

    payload = service.run(
        user_id=USER_ID,
        objective="Run a Nonstop iteration that contains one Multi Agent graph.",
        parent_context=_context(
            continuation_mode="nonstop",
            nonstop_run_id="nonstop.phase22",
            multi_agent_child_tasks=[
                {
                    "heading": "Code Design Specialist",
                    "bounded_task": "Run the code/design task test inside the Nonstop iteration.",
                    "expected_output": {
                        "kind": "report",
                        "description": "Nonstop child report.",
                        "must_verify": True,
                    },
                },
                {
                    "heading": "Verification Reviewer",
                    "role": "reviewer",
                    "bounded_task": "Verify the Nonstop Multi Agent child report.",
                    "expected_output": {
                        "kind": "verification",
                        "description": "Nonstop reviewer result.",
                    },
                },
            ],
        ),
        turn_id="turn.phase22.nonstop",
        child_query_runner=runner,
    )

    graph = payload["multi_agent_run_graph"]
    assert payload["status"] == "complete"
    assert graph["nonstop_run_id"] == "nonstop.phase22"
    assert graph["continuation_mode"] == "nonstop"
    assert all(
        child["input"]["nonstop_run_id"] == "nonstop.phase22"
        for child in graph["children"]
    )
    assert graph["verification"]["passed_count"] == 1
    saved = service.get(USER_ID, graph["run_id"])["run"]
    assert saved["nonstop_run_id"] == "nonstop.phase22"
    assert saved["children"][0]["input"]["nonstop_run_id"] == "nonstop.phase22"
