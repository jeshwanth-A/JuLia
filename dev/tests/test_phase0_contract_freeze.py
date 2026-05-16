"""Phase 0 contract freeze tests.

Verify every new orchestration kernel contract has the correct schema
identifier, required fields, correct defaults, and immutability.
"""

from __future__ import annotations

import re

import pytest

from system.contracts import (
    ORCHESTRATION_SCHEMA_NAMES_V1,
    Completeness,
    ExecutionScope,
    InventoryAggregate,
    InventoryPage,
    ProposalSelection,
    ProposalState,
    PublicStepSummary,
    ResponseEnvelope,
    SchedulingPolicy,
    StepResultType,
    TaskGraph,
    TaskNode,
    TaskNodeType,
    TurnState,
    TurnStatus,
    VisibilityTier,
)


# -----------------------------------------------------------------------
# Schema registry
# -----------------------------------------------------------------------


class TestSchemaRegistry:
    def test_phase0_baseline_and_current_schemas_are_registered(self) -> None:
        phase0_baseline = {
            "turn_state",
            "observation_record",
            "inventory_page",
            "inventory_aggregate",
            "proposal_selection",
            "execution_scope",
            "task_graph",
            "response_envelope",
            "public_step_summary",
        }
        later_phase_additions = {
            "forge_irb",
            "action_truth",
            "nonstop_run_state",
            "multi_agent_run_graph",
            "super_multi_agent_run_graph",
        }
        registered = set(ORCHESTRATION_SCHEMA_NAMES_V1.keys())
        assert phase0_baseline.issubset(registered)
        assert later_phase_additions.issubset(registered)

    def test_schema_names_are_versioned(self) -> None:
        for key, name in ORCHESTRATION_SCHEMA_NAMES_V1.items():
            assert re.search(r"_v\d+$", name), (
                f"{key} schema name must end with a version suffix"
            )


# -----------------------------------------------------------------------
# Visibility tiers
# -----------------------------------------------------------------------


class TestVisibilityTier:
    def test_three_tiers_exist(self) -> None:
        assert len(VisibilityTier) == 3

    def test_system_only_not_visible_to_brain_or_user(self) -> None:
        assert not VisibilityTier.SYSTEM_ONLY.is_visible_to_brain()
        assert not VisibilityTier.SYSTEM_ONLY.is_visible_to_user()

    def test_brain_visible_is_visible_to_brain_not_user(self) -> None:
        assert VisibilityTier.BRAIN_VISIBLE.is_visible_to_brain()
        assert not VisibilityTier.BRAIN_VISIBLE.is_visible_to_user()

    def test_user_visible_is_visible_to_both(self) -> None:
        assert VisibilityTier.USER_VISIBLE.is_visible_to_brain()
        assert VisibilityTier.USER_VISIBLE.is_visible_to_user()


# -----------------------------------------------------------------------
# TurnState
# -----------------------------------------------------------------------


class TestTurnState:
    def test_default_shape(self) -> None:
        ts = TurnState(turn_id="t1", session_id="s1")
        payload = ts.to_dict()
        assert payload["schema"] == "turn_state_v1"
        assert payload["turn_id"] == "t1"
        assert payload["session_id"] == "s1"
        assert payload["status"] == "active"
        assert payload["visibility"] == "brain_visible"
        assert payload["observation_refs"] == []
        assert payload["proposal_ref"] is None
        assert payload["execution_scope_ref"] is None
        assert payload["finished_at"] is None

    def test_status_enum_values(self) -> None:
        assert TurnStatus.ACTIVE.value == "active"
        assert TurnStatus.COMPLETE.value == "complete"
        assert TurnStatus.FAILED.value == "failed"
        assert TurnStatus.CANCELLED.value == "cancelled"

    def test_frozen_immutability(self) -> None:
        ts = TurnState(turn_id="t1", session_id="s1")
        with pytest.raises(AttributeError):
            ts.turn_id = "t2"  # type: ignore[misc]


# -----------------------------------------------------------------------
# ObservationRecord
# -----------------------------------------------------------------------


class TestObservationRecord:
    def test_default_shape(self) -> None:
        from system.contracts import ObservationRecord

        obs = ObservationRecord(
            observation_id="obs1", turn_id="t1", tool_name="list_tools"
        )
        payload = obs.to_dict()
        assert payload["schema"] == "observation_record_v1"
        assert payload["observation_id"] == "obs1"
        assert payload["completeness"] == "complete"
        assert payload["visibility"] == "brain_visible"
        assert payload["cursor"] is None

    def test_completeness_enum(self) -> None:
        assert Completeness.COMPLETE.value == "complete"
        assert Completeness.PARTIAL.value == "partial"
        assert Completeness.PAGINATED.value == "paginated"


# -----------------------------------------------------------------------
# InventoryPage
# -----------------------------------------------------------------------


class TestInventoryPage:
    def test_complete_page_matches_total(self) -> None:
        items = [{"name": f"tool_{i}"} for i in range(5)]
        page = InventoryPage(
            resource_type="tools",
            page_items=items,
            total_count=5,
        )
        payload = page.to_dict()
        assert payload["schema"] == "inventory_page_v1"
        assert payload["total_count"] == 5
        assert len(payload["page_items"]) == 5
        assert payload["completeness"] == "complete"

    def test_complete_page_rejects_count_mismatch(self) -> None:
        with pytest.raises(ValueError, match="COMPLETE but len"):
            InventoryPage(
                resource_type="tools",
                page_items=[{"name": "a"}],
                total_count=73,
                completeness=Completeness.COMPLETE,
            )

    def test_partial_page_allows_count_mismatch(self) -> None:
        page = InventoryPage(
            resource_type="tools",
            page_items=[{"name": "a"}],
            total_count=73,
            has_more=True,
            completeness=Completeness.PARTIAL,
        )
        assert page.to_dict()["has_more"] is True

    def test_paginated_page_has_observation_ref(self) -> None:
        page = InventoryPage(
            resource_type="tools",
            page_items=[{"name": "a"}],
            total_count=73,
            page_number=1,
            page_size=20,
            has_more=True,
            completeness=Completeness.PAGINATED,
            observation_id="obs1",
        )
        assert page.to_dict()["observation_id"] == "obs1"


# -----------------------------------------------------------------------
# InventoryAggregate
# -----------------------------------------------------------------------


class TestInventoryAggregate:
    def test_valid_aggregate(self) -> None:
        agg = InventoryAggregate(
            resource_type="tools",
            group_field="category",
            groups={"agent": 40, "vision": 14, "test": 4, "other": 15},
            total_count=73,
        )
        payload = agg.to_dict()
        assert payload["schema"] == "inventory_aggregate_v1"
        assert payload["completeness"] == "complete"
        assert sum(payload["groups"].values()) == payload["total_count"]

    def test_rejects_partial_completeness(self) -> None:
        with pytest.raises(ValueError, match="must always have completeness=COMPLETE"):
            InventoryAggregate(
                resource_type="tools",
                group_field="category",
                groups={"agent": 14},
                total_count=14,
                completeness=Completeness.PARTIAL,
            )

    def test_rejects_mismatched_group_sum(self) -> None:
        with pytest.raises(ValueError, match="group sum"):
            InventoryAggregate(
                resource_type="tools",
                group_field="category",
                groups={"agent": 14, "vision": 4},
                total_count=73,
            )


# -----------------------------------------------------------------------
# ProposalSelection
# -----------------------------------------------------------------------


class TestProposalSelection:
    def test_default_shape(self) -> None:
        ps = ProposalSelection(proposal_id="p1", turn_id="t1")
        payload = ps.to_dict()
        assert payload["schema"] == "proposal_selection_v1"
        assert payload["state"] == "discover"
        assert payload["proposed_tool_ids"] == []
        assert payload["approved_tool_ids"] == []

    def test_state_machine_values(self) -> None:
        assert ProposalState.DISCOVER.value == "discover"
        assert ProposalState.PROPOSE.value == "propose"
        assert ProposalState.USER_LOCKED.value == "user_locked"
        assert ProposalState.EXECUTING.value == "executing"
        assert ProposalState.COMPLETE.value == "complete"

    def test_locked_proposal(self) -> None:
        ps = ProposalSelection(
            proposal_id="p1",
            turn_id="t1",
            state=ProposalState.USER_LOCKED,
            proposed_tool_ids=["write_file", "read_file"],
            approved_tool_ids=["write_file"],
            locked_at="2026-03-20T00:00:00+00:00",
            approved_by="user",
        )
        payload = ps.to_dict()
        assert payload["state"] == "user_locked"
        assert payload["approved_tool_ids"] == ["write_file"]


# -----------------------------------------------------------------------
# ExecutionScope
# -----------------------------------------------------------------------


class TestExecutionScope:
    def test_default_shape(self) -> None:
        scope = ExecutionScope(scope_id="scope1", turn_id="t1")
        payload = scope.to_dict()
        assert payload["schema"] == "execution_scope_v1"
        assert payload["enforced"] is True
        assert payload["allowed_tool_ids"] == []

    def test_enforced_scope_allows_listed_tool(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_tool_ids=["write_file"],
        )
        assert scope.is_tool_allowed("write_file") is True
        assert scope.is_tool_allowed("delete_file") is False

    def test_enforced_scope_denies_denied_tool(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            denied_tool_ids=["delete_file"],
        )
        assert scope.is_tool_allowed("delete_file") is False
        assert scope.is_tool_allowed("write_file") is True

    def test_unenforced_scope_allows_everything(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_tool_ids=["write_file"],
            enforced=False,
        )
        assert scope.is_tool_allowed("delete_file") is True


# -----------------------------------------------------------------------
# TaskGraph
# -----------------------------------------------------------------------


class TestTaskGraph:
    def test_default_shape(self) -> None:
        graph = TaskGraph(graph_id="g1", turn_id="t1")
        payload = graph.to_dict()
        assert payload["schema"] == "task_graph_v1"
        assert payload["nodes"] == []
        assert payload["scheduling_policy"] == "serial"

    def test_graph_with_nodes(self) -> None:
        nodes = [
            TaskNode(node_id="n1", node_type=TaskNodeType.INVENTORY),
            TaskNode(
                node_id="n2",
                node_type=TaskNodeType.TOOL_CALL,
                depends_on=["n1"],
            ),
            TaskNode(
                node_id="n3",
                node_type=TaskNodeType.MERGE,
                depends_on=["n2"],
            ),
        ]
        graph = TaskGraph(
            graph_id="g1",
            turn_id="t1",
            nodes=nodes,
            root_node_id="n1",
        )
        payload = graph.to_dict()
        assert len(payload["nodes"]) == 3
        assert payload["nodes"][1]["depends_on"] == ["n1"]

    def test_node_types(self) -> None:
        for nt in TaskNodeType:
            assert nt.value in (
                "inventory", "tool_call", "agent_task",
                "approval_wait", "merge", "work_item_update",
            )

    def test_scheduling_policies(self) -> None:
        assert SchedulingPolicy.SERIAL.value == "serial"
        assert SchedulingPolicy.PARALLEL_READ_ONLY.value == "parallel_read_only"
        assert SchedulingPolicy.PARALLEL_GOVERNED.value == "parallel_governed"


# -----------------------------------------------------------------------
# ResponseEnvelope
# -----------------------------------------------------------------------


class TestResponseEnvelope:
    def test_default_shape(self) -> None:
        env = ResponseEnvelope(turn_id="t1", public_text="Done.")
        payload = env.to_dict()
        assert payload["schema"] == "response_envelope_v1"
        assert payload["public_text"] == "Done."
        assert payload["public_steps"] == []
        assert "thought" not in payload
        assert "planner_trace" not in payload

    def test_rejects_system_reminder_in_text(self) -> None:
        with pytest.raises(ValueError, match="forbidden pattern"):
            ResponseEnvelope(
                turn_id="t1",
                public_text="Answer first.\n<system-reminder>Plan Mode</system-reminder>",
            )

    def test_with_steps(self) -> None:
        step = PublicStepSummary(
            step_id="s1",
            tool_name="write_file",
            description="Wrote output.txt",
            result_type=StepResultType.FILE,
        )
        env = ResponseEnvelope(
            turn_id="t1",
            public_text="File created.",
            public_steps=[step],
        )
        payload = env.to_dict()
        assert len(payload["public_steps"]) == 1
        assert payload["public_steps"][0]["result_type"] == "file"


# -----------------------------------------------------------------------
# PublicStepSummary
# -----------------------------------------------------------------------


class TestPublicStepSummary:
    def test_default_shape(self) -> None:
        step = PublicStepSummary(step_id="s1", tool_name="read_file")
        payload = step.to_dict()
        assert payload["schema"] == "public_step_summary_v1"
        assert payload["status"] == "completed"
        assert payload["result_type"] == "data"
        assert payload["cost_usd"] == 0.0

    def test_result_types(self) -> None:
        for rt in StepResultType:
            assert rt.value in ("file", "vision", "data", "status", "error")
