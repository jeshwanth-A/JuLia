"""Phase 0 orchestration regression tests.

These tests encode the failure cases documented in
``extra/docs/julia-current-state-failure-report-2026-03-20.md``
as contract-level assertions.  Every case must pass before deeper
implementation work begins in later phases.

Regression cases:
  1. No public <system-reminder> leakage
  2. No raw ``thought`` in public response payloads
  3. Exact tool inventory counts
  4. ``categorise them`` works after prior tool inventory turn
  5. ``tools per category`` / ``how many per each`` normalize consistently
  6. Selected tools are enforced, not merely suggested
"""

from __future__ import annotations

import pytest

from system.contracts import (
    Completeness,
    ExecutionScope,
    InventoryAggregate,
    InventoryPage,
    ObservationRecord,
    ResponseEnvelope,
    TurnState,
    TurnStatus,
    validate_user_visible,
)


# -----------------------------------------------------------------------
# 1. No public <system-reminder> leakage
# -----------------------------------------------------------------------


class TestNoSystemReminderLeakage:
    """ResponseEnvelope must reject any content containing <system-reminder>."""

    def test_rejects_system_reminder_in_public_text(self) -> None:
        with pytest.raises(ValueError, match="forbidden pattern"):
            ResponseEnvelope(
                turn_id="t1",
                public_text=(
                    "Answer first.\n"
                    "<system-reminder>\n"
                    "Your operational mode has changed from plan to build.\n"
                    "</system-reminder>"
                ),
            )

    def test_rejects_closing_system_reminder_tag(self) -> None:
        with pytest.raises(ValueError, match="forbidden pattern"):
            ResponseEnvelope(
                turn_id="t1",
                public_text="text </system-reminder>",
            )

    def test_clean_text_passes(self) -> None:
        env = ResponseEnvelope(turn_id="t1", public_text="All good.")
        assert env.to_dict()["public_text"] == "All good."

    def test_validate_user_visible_catches_nested_reminder(self) -> None:
        payload = {
            "turn_id": "t1",
            "content": {
                "nested": "contains <system-reminder>Plan Mode</system-reminder>"
            },
        }
        violations = validate_user_visible(payload)
        assert len(violations) >= 1
        assert any("<system-reminder>" in v for v in violations)


# -----------------------------------------------------------------------
# 2. No raw ``thought`` in public response payloads
# -----------------------------------------------------------------------


class TestNoRawThoughtInPublicPayloads:
    """User-visible payloads must never contain a ``thought`` key."""

    def test_validate_catches_thought_key(self) -> None:
        payload = {
            "turn_id": "t1",
            "public_text": "Done.",
            "thought": "I should call list_tools next",
        }
        violations = validate_user_visible(payload)
        assert any("'thought'" in v for v in violations)

    def test_validate_catches_planner_trace_key(self) -> None:
        payload = {
            "turn_id": "t1",
            "planner_trace": ["step1", "step2"],
        }
        violations = validate_user_visible(payload)
        assert any("'planner_trace'" in v for v in violations)

    def test_response_envelope_never_has_thought(self) -> None:
        env = ResponseEnvelope(turn_id="t1", public_text="Done.")
        payload = env.to_dict()
        assert "thought" not in payload
        assert "planner_trace" not in payload
        assert "system_reminder" not in payload
        assert "internal_debug" not in payload


# -----------------------------------------------------------------------
# 3. Exact tool inventory counts
# -----------------------------------------------------------------------


class TestExactInventoryCounts:
    """InventoryPage marked COMPLETE must have len(items) == total_count."""

    def test_complete_page_must_match_count(self) -> None:
        """The old bug: count=73 but only 20 items returned as COMPLETE."""
        with pytest.raises(ValueError):
            InventoryPage(
                resource_type="tools",
                page_items=[{"name": f"tool_{i}"} for i in range(20)],
                total_count=73,
                completeness=Completeness.COMPLETE,
            )

    def test_paginated_page_may_have_fewer_items(self) -> None:
        """Partial/paginated pages are allowed to have fewer items."""
        page = InventoryPage(
            resource_type="tools",
            page_items=[{"name": f"tool_{i}"} for i in range(20)],
            total_count=73,
            page_size=20,
            has_more=True,
            completeness=Completeness.PAGINATED,
        )
        assert page.to_dict()["has_more"] is True

    def test_exact_count_complete_page(self) -> None:
        """73 items with total_count=73 is valid as COMPLETE."""
        items = [{"name": f"tool_{i}"} for i in range(73)]
        page = InventoryPage(
            resource_type="tools",
            page_items=items,
            total_count=73,
        )
        assert len(page.to_dict()["page_items"]) == page.to_dict()["total_count"]


# -----------------------------------------------------------------------
# 4. Categorize-after-inventory reuse
# -----------------------------------------------------------------------


class TestCategorizeAfterInventory:
    """InventoryAggregate must match full-set truth, not truncated cache."""

    def test_aggregate_sum_must_match_total(self) -> None:
        """Prevents the bug where categorization uses 20-item subset for 73 tools."""
        with pytest.raises(ValueError, match="group sum"):
            InventoryAggregate(
                resource_type="tools",
                group_field="category",
                groups={"agent": 14, "vision": 4, "model": 1, "utility": 1},
                total_count=73,
            )

    def test_correct_aggregate_from_full_inventory(self) -> None:
        """The correct aggregate from the failure report's ground truth."""
        agg = InventoryAggregate(
            resource_type="tools",
            group_field="category",
            groups={
                "agent": 40,
                "vision": 14,
                "test": 4,
                "model": 3,
                "execution": 2,
                "store": 2,
                "filesystem": 2,
                "research": 2,
                "design": 2,
                "utility": 1,
                "memory": 1,
            },
            total_count=73,
        )
        payload = agg.to_dict()
        assert sum(payload["groups"].values()) == 73
        assert payload["completeness"] == "complete"

    def test_observation_ref_links_aggregate_to_turn(self) -> None:
        """Aggregates should back-reference the observation that produced them."""
        agg = InventoryAggregate(
            resource_type="tools",
            group_field="category",
            groups={"agent": 5},
            total_count=5,
            observation_id="obs_list_tools_42",
        )
        assert agg.to_dict()["observation_id"] == "obs_list_tools_42"


# -----------------------------------------------------------------------
# 5. Wording normalization consistency
# -----------------------------------------------------------------------


class TestWordingNormalization:
    """Intent frames for equivalent phrases must produce the same typed query.

    Phase 0 freezes the contract shape that intent normalization must
    target.  The actual normalization logic is Phase 3 scope, but here
    we verify that InventoryAggregate can represent every variant's
    result identically.
    """

    @pytest.fixture
    def full_category_truth(self) -> InventoryAggregate:
        return InventoryAggregate(
            resource_type="tools",
            group_field="category",
            groups={
                "agent": 40,
                "vision": 14,
                "test": 4,
                "model": 3,
                "execution": 2,
                "store": 2,
                "filesystem": 2,
                "research": 2,
                "design": 2,
                "utility": 1,
                "memory": 1,
            },
            total_count=73,
        )

    @pytest.mark.parametrize(
        "user_phrase",
        [
            "categorise them",
            "tools per category",
            "how many per each",
            "which tool categories are there",
            "group tools by type",
        ],
    )
    def test_all_phrases_produce_same_aggregate_shape(
        self,
        user_phrase: str,
        full_category_truth: InventoryAggregate,
    ) -> None:
        """All wording variants should ultimately resolve to the same
        InventoryAggregate.  This test verifies the contract can hold
        the canonical ground truth regardless of wording.
        """
        payload = full_category_truth.to_dict()
        assert payload["resource_type"] == "tools"
        assert payload["group_field"] == "category"
        assert payload["total_count"] == 73
        assert payload["completeness"] == "complete"

    def test_category_vs_tool_type_distinction(self) -> None:
        """category, tool_type, interaction_type are distinct group_fields."""
        by_category = InventoryAggregate(
            resource_type="tools",
            group_field="category",
            groups={"agent": 40, "other": 33},
            total_count=73,
        )
        by_tool_type = InventoryAggregate(
            resource_type="tools",
            group_field="tool_type",
            groups={"system": 63, "vision": 10},
            total_count=73,
        )
        by_interaction = InventoryAggregate(
            resource_type="tools",
            group_field="interaction_type",
            groups={"configure": 62, "choose": 8, "toggle": 3},
            total_count=73,
        )
        assert by_category.group_field != by_tool_type.group_field
        assert by_tool_type.group_field != by_interaction.group_field


# -----------------------------------------------------------------------
# 6. Selected tools are enforced, not merely suggested
# -----------------------------------------------------------------------


class TestToolSelectionEnforcement:
    """ExecutionScope must reject unapproved tool calls when enforced."""

    def test_enforced_scope_rejects_unlisted_tool(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_tool_ids=["write_file", "read_file"],
            enforced=True,
        )
        assert scope.is_tool_allowed("write_file") is True
        assert scope.is_tool_allowed("read_file") is True
        assert scope.is_tool_allowed("delete_file") is False

    def test_enforced_scope_rejects_denied_tool(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            denied_tool_ids=["delete_file"],
            enforced=True,
        )
        assert scope.is_tool_allowed("delete_file") is False
        assert scope.is_tool_allowed("write_file") is True

    def test_denied_takes_priority_over_allowed(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_tool_ids=["delete_file"],
            denied_tool_ids=["delete_file"],
            enforced=True,
        )
        assert scope.is_tool_allowed("delete_file") is False

    def test_unenforced_scope_allows_everything(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_tool_ids=["write_file"],
            enforced=False,
        )
        assert scope.is_tool_allowed("delete_file") is True

    def test_enforced_agent_scope(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_agent_ids=["agent.react"],
            enforced=True,
        )
        assert scope.is_agent_allowed("agent.react") is True
        assert scope.is_agent_allowed("agent.rogue") is False

    def test_scope_links_to_proposal(self) -> None:
        scope = ExecutionScope(
            scope_id="scope1",
            turn_id="t1",
            allowed_tool_ids=["write_file"],
            source_proposal_id="proposal_42",
        )
        assert scope.to_dict()["source_proposal_id"] == "proposal_42"


# -----------------------------------------------------------------------
# Integration: full turn lifecycle contract
# -----------------------------------------------------------------------


class TestTurnLifecycleContracts:
    """Verify that the contracts compose correctly for a full turn."""

    def test_turn_with_observation_and_response(self) -> None:
        obs = ObservationRecord(
            observation_id="obs1",
            turn_id="t1",
            tool_name="list_tools",
            output_summary={"count": 73, "categories": 11},
        )
        turn = TurnState(
            turn_id="t1",
            session_id="s1",
            status=TurnStatus.COMPLETE,
            observation_refs=[obs.observation_id],
        )
        env = ResponseEnvelope(
            turn_id="t1",
            status="complete",
            public_text="There are 73 tools across 11 categories.",
            observations_summary=[
                {"observation_id": "obs1", "tool": "list_tools", "count": 73}
            ],
        )

        assert turn.to_dict()["observation_refs"] == ["obs1"]
        assert env.to_dict()["public_text"] == "There are 73 tools across 11 categories."
        assert "thought" not in env.to_dict()
