from __future__ import annotations

from pathlib import Path

import pytest

from agents.implementations.react.runtime_agent import (
    AgentConfig,
    AgentContext,
    ReactAgent,
)
from system.kernel.intent_normalizer import IntentNormalizer
from system.kernel.inventory_query_service import InventoryQueryService
from system.kernel.turn_kernel import TurnKernel
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore
from tools.runtime.tool_manager import ToolManager


def _build_turn_kernel(root: Path) -> TurnKernel:
    kernel_root = root / "kernel"
    return TurnKernel(
        turn_state_store=TurnStateStore(root=kernel_root),
        observation_store=ObservationStore(root=kernel_root),
    )


def _build_agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ReactAgent:
    monkeypatch.setattr(ReactAgent, "_load_plugins", lambda self: None)
    monkeypatch.setattr(
        ReactAgent, "_configure_memory_from_registry", lambda self: None
    )
    monkeypatch.setattr(
        ReactAgent, "_configure_router_from_registry", lambda self: None
    )
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    return ReactAgent(
        config=AgentConfig(
            tool_mode="text_parse",
            include_viewport=False,
            enabled_tools=["all"],
        ),
        tool_manager=manager,
    )


def test_intent_normalizer_distinguishes_group_fields_and_followups() -> None:
    normalizer = IntentNormalizer()

    by_category = normalizer.normalize("tools per category")
    assert by_category is not None
    assert by_category.operation == "group"
    assert by_category.resource_type == "tools"
    assert by_category.group_field == "category"

    followup = normalizer.normalize("categorise them")
    assert followup is not None
    assert followup.operation == "group"
    assert followup.resource_type is None
    assert followup.referent_required is True

    by_tool_type = normalizer.normalize("group tools by tool type")
    assert by_tool_type is not None
    assert by_tool_type.group_field == "tool_type"

    by_interaction_type = normalizer.normalize("group tools by interaction type")
    assert by_interaction_type is not None
    assert by_interaction_type.group_field == "interaction_type"


def test_intent_normalizer_detects_batch_inventory_queries_with_projects() -> None:
    normalizer = IntentNormalizer()

    batch = normalizer.normalize_inventory_batch(
        "how many tools, visions, agents, projects, items do I have and categorise cutely"
    )

    assert batch is not None
    assert batch.resource_types == ("tools", "visions", "agents", "projects", "items")
    assert batch.want_count is True
    assert batch.want_group is True


def test_tool_manager_exposes_safe_inventory_v2_and_marks_legacy_list_tools(
    tmp_path: Path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)

    legacy = manager.execute("list_tools", {"include_disabled": True, "limit": 20})
    assert legacy["count"] >= len(legacy["tools"])
    assert isinstance(legacy.get("_deprecated"), str)
    assert legacy["completeness"] in {"complete", "partial", "paginated"}

    v2 = manager.execute("list_tools_v2", {"include_disabled": True, "page_size": 20})
    assert v2["schema"] == "inventory_page_v1"
    assert v2["resource_type"] == "tools"
    assert v2["total_count"] == len(manager.list_tools(include_disabled=True))
    assert v2["completeness"] in {"complete", "paginated"}

    summary = manager.execute(
        "summarize_tools",
        {"include_disabled": True, "group_by": "category"},
    )
    assert summary["schema"] == "inventory_aggregate_v1"
    assert summary["resource_type"] == "tools"
    assert sum(summary["groups"].values()) == summary["total_count"]
    assert summary["total_count"] == len(manager.list_tools(include_disabled=True))


def test_tool_manager_marks_legacy_inventory_tools_as_compatibility_only(
    tmp_path: Path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    schemas = {
        row["name"]: row for row in manager.get_tool_schemas(include_hidden=True)
    }

    assert schemas["list_tools"]["deprecated"] is True
    assert schemas["list_tools"]["compatibility_only"] is True
    assert schemas["list_tools"]["replacement_tools"] == [
        "list_tools_v2",
        "summarize_tools",
    ]
    assert schemas["list_agents"]["deprecated"] is True
    assert schemas["list_agents"]["replacement_tools"] == [
        "list_agents_v2",
        "summarize_agents",
    ]


def test_inventory_query_service_uses_v2_payloads_for_session_backed_count_and_list() -> (
    None
):
    class _StubToolManager:
        def get_inventory_records(self, resource_type: str, **filters):
            assert resource_type == "tools"
            assert filters["include_disabled"] is True
            return (
                [
                    {"name": "alpha", "category": "agent"},
                    {"name": "beta", "category": "vision"},
                    {"name": "gamma", "category": "vision"},
                ],
                {},
            )

    service = InventoryQueryService(tool_manager=_StubToolManager())

    count_result = service.handle_query(
        "How many tools do we have?",
        session_id="session.phase8.count",
        turn_id="turn.phase8.count",
    )
    assert count_result is not None
    assert count_result.tool_name == "list_tools_v2"
    assert count_result.result_payload["schema"] == "inventory_page_v1"
    assert count_result.result_payload["total_count"] == 3
    assert count_result.response_text == "There are 3 tools."

    list_result = service.handle_query(
        "List all tools in this workspace",
        session_id="session.phase8.list",
        turn_id="turn.phase8.list",
    )
    assert list_result is not None
    assert list_result.tool_name == "list_tools_v2"
    assert list_result.result_payload["schema"] == "inventory_page_v1"
    assert list_result.result_payload["completeness"] == "complete"
    assert list_result.response_text.startswith("I found 3 tools:")


def test_react_agent_reuses_observation_ledger_for_followup_inventory_grouping(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    kernel = _build_turn_kernel(tmp_path)
    agent.bind_runtime(turn_kernel=kernel)

    tools = [
        {"name": "alpha", "category": "agent", "tool_type": "system"},
        {"name": "beta", "category": "vision", "tool_type": "vision"},
        {"name": "gamma", "category": "vision", "tool_type": "vision"},
    ]

    monkeypatch.setattr(
        agent.tool_manager,
        "get_inventory_records",
        lambda resource_type, **_filters: (list(tools), {}),
    )

    kernel.start_turn(
        session_id="session.phase3.reuse",
        turn_id="turn.phase3.alpha",
        intent_frame={"query_text": "How many tools do we have?"},
    )
    first = agent.respond(
        "How many tools do we have?",
        AgentContext(session_id="session.phase3.reuse", turn_id="turn.phase3.alpha"),
    )
    kernel.record_step_observations(
        session_id="session.phase3.reuse",
        turn_id="turn.phase3.alpha",
        raw_steps=first.steps,
    )
    kernel.finish_turn("turn.phase3.alpha", "session.phase3.reuse")

    def _fail_if_refreshed(_resource_type: str, **_filters):
        raise AssertionError("expected follow-up to reuse the observation ledger")

    monkeypatch.setattr(agent.tool_manager, "get_inventory_records", _fail_if_refreshed)

    kernel.start_turn(
        session_id="session.phase3.reuse",
        turn_id="turn.phase3.beta",
        intent_frame={"query_text": "categorise them"},
    )
    second = agent.respond(
        "categorise them",
        AgentContext(session_id="session.phase3.reuse", turn_id="turn.phase3.beta"),
    )

    assert "There are 3 tools." in second.response
    assert "vision (2)" in second.response
    assert "agent (1)" in second.response


def test_inventory_query_service_refreshes_when_latest_observation_is_partial(
    tmp_path: Path,
) -> None:
    kernel = _build_turn_kernel(tmp_path)
    kernel.start_turn(
        session_id="session.phase3.partial",
        turn_id="turn.phase3.partial",
        intent_frame={"query_text": "How many tools do we have?"},
    )
    kernel.record_step_observations(
        session_id="session.phase3.partial",
        turn_id="turn.phase3.partial",
        raw_steps=[
            {
                "tool_calls": [{"name": "list_tools", "arguments": {"limit": 20}}],
                "observations": [
                    {
                        "tool_name": "list_tools",
                        "result": {
                            "count": 73,
                            "tools": [
                                {"name": f"tool_{i}", "category": "agent"}
                                for i in range(20)
                            ],
                            "completeness": "partial",
                        },
                        "success": True,
                        "error": "",
                    }
                ],
            }
        ],
    )
    kernel.finish_turn("turn.phase3.partial", "session.phase3.partial")

    class _StubToolManager:
        def get_inventory_records(self, resource_type: str, **_filters):
            assert resource_type == "tools"
            return (
                [
                    {"name": "alpha", "category": "agent"},
                    {"name": "beta", "category": "vision"},
                    {"name": "gamma", "category": "vision"},
                ],
                {},
            )

    service = InventoryQueryService(
        tool_manager=_StubToolManager(),
        turn_kernel=kernel,
    )
    result = service.handle_query(
        "categorise them",
        session_id="session.phase3.partial",
        turn_id="turn.phase3.followup",
    )

    assert result is not None
    assert result.tool_name == "summarize_tools"
    assert (
        result.response_text == "There are 3 tools. By category: vision (2), agent (1)."
    )
    assert result.source == "fresh"


def test_inventory_query_service_handles_multi_resource_batch_queries() -> None:
    class _StubToolManager:
        def get_inventory_records(self, resource_type: str, **filters):
            if resource_type == "tools":
                return ([{"name": "alpha", "category": "agent"}], {})
            if resource_type == "visions":
                return ([], {})
            if resource_type == "agents":
                return ([{"name": "react", "adapter": "react"}], {})
            if resource_type == "projects":
                assert filters["user_id"] == "user_123"
                return (
                    [
                        {
                            "id": "project_1",
                            "name": "Demo",
                            "workspace_type": "workspace",
                        }
                    ],
                    {},
                )
            if resource_type == "items":
                return ([{"item_id": "item_1", "title": "Spec", "kind": "note"}], {})
            raise AssertionError(f"unexpected resource_type: {resource_type}")

    service = InventoryQueryService(tool_manager=_StubToolManager())

    result = service.handle_batch_query(
        "how many tools, visions, agents, projects, items do I have and categorise cutely",
        session_id="session.phase3.batch",
        turn_id="turn.phase3.batch",
        user_id="user_123",
    )

    assert result is not None
    assert [entry.resource_type for entry in result.results] == [
        "tools",
        "visions",
        "agents",
        "projects",
        "items",
    ]
    assert "Tools: 1 | by category: agent (1)" in result.response_text
    assert "Visions: 0" in result.response_text
    assert "Agents: 1 | by adapter: react (1)" in result.response_text
    assert "Projects: 1 | by workspace type: workspace (1)" in result.response_text
    assert "Items: 1 | by kind: note (1)" in result.response_text


def test_react_agent_batch_inventory_query_returns_combined_response(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def _inventory(resource_type: str, **filters):
        if resource_type == "tools":
            return ([{"name": "alpha", "category": "agent"}], {})
        if resource_type == "visions":
            return ([], {})
        if resource_type == "agents":
            return ([{"name": "react", "adapter": "react"}], {})
        if resource_type == "projects":
            assert filters["user_id"] == "user_123"
            return (
                [{"id": "project_1", "name": "Demo", "workspace_type": "workspace"}],
                {},
            )
        if resource_type == "items":
            return ([{"item_id": "item_1", "title": "Spec", "kind": "note"}], {})
        raise AssertionError(f"unexpected resource_type: {resource_type}")

    monkeypatch.setattr(agent.tool_manager, "get_inventory_records", _inventory)

    output = agent.respond(
        "how many tools, visions, agents, projects, items do I have and categorise cutely",
        AgentContext(
            user_id="user_123",
            session_id="session.phase3.batch.react",
            turn_id="turn.phase3.batch.react",
        ),
    )

    assert (
        "Current workspace inventory" in output.response
        or "cute little inventory snapshot" in output.response
    )
    assert "Tools: 1" in output.response
    assert "Projects: 1" in output.response
    assert len(output.steps) == 5
    assert output.steps[0]["tool_calls"][0]["name"] == "summarize_tools"
    assert output.steps[3]["tool_calls"][0]["name"] == "summarize_projects"
