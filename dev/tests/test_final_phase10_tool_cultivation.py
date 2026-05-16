from __future__ import annotations

from system.kernel.action_truth_service import ActionTruthService
from tools.runtime.tool_manager import ToolManager


BUILDER_TOOLS = {"register_tool", "update_tool", "delete_tool", "test_tool"}
STORE_TOOLS = {"search_store", "install_store_package"}


def _names(rows: list[dict]) -> set[str]:
    return {str(row.get("name") or row.get("id")) for row in rows}


def test_phase10_capability_selection_gates_builder_and_store_tools(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    default_names = _names(manager.get_tool_schemas())
    existing_names = _names(
        manager.get_tool_schemas(capability_selection=["use_existing_tools"])
    )
    create_names = _names(
        manager.get_tool_schemas(capability_selection=["create_tools"])
    )
    store_names = _names(
        manager.get_tool_schemas(capability_selection=["use_store"])
    )
    existing_store_names = _names(
        manager.get_tool_schemas(
            capability_selection=["use_existing_tools", "use_store"]
        )
    )

    assert BUILDER_TOOLS.issubset(default_names)
    assert STORE_TOOLS.isdisjoint(default_names)

    assert "read_file" in existing_names
    assert BUILDER_TOOLS.isdisjoint(existing_names)
    assert STORE_TOOLS.isdisjoint(existing_names)

    assert BUILDER_TOOLS.issubset(create_names)
    assert "read_file" not in create_names
    assert STORE_TOOLS.isdisjoint(create_names)

    assert STORE_TOOLS.issubset(store_names)
    assert "read_file" not in store_names
    assert BUILDER_TOOLS.isdisjoint(store_names)

    assert "read_file" in existing_store_names
    assert STORE_TOOLS.issubset(existing_store_names)
    assert BUILDER_TOOLS.isdisjoint(existing_store_names)


def test_phase10_capability_matrix_reflects_store_selection(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    default_matrix = manager.get_capability_matrix(surface="react_runtime")
    store_matrix = manager.get_capability_matrix(
        surface="react_runtime",
        capability_selection=["use_store"],
    )

    default_names = _names(default_matrix["tool_exposure"]["available_tools"])
    store_names = _names(store_matrix["tool_exposure"]["available_tools"])

    assert STORE_TOOLS.isdisjoint(default_names)
    assert STORE_TOOLS.issubset(store_names)
    assert "read_file" not in store_names
    assert BUILDER_TOOLS.isdisjoint(store_names)


def test_phase10_route_candidates_include_store_capability_only_when_selected(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)

    default_route_ids = {
        row["route_id"]
        for row in manager.get_route_candidates(
            turn_class="operational",
            query="find a formatter package",
        )
    }
    store_route_ids = {
        row["route_id"]
        for row in manager.get_route_candidates(
            turn_class="operational",
            query="find a formatter package",
            capability_selection=["use_store"],
        )
    }

    assert "store_capability" not in default_route_ids
    assert store_route_ids == {"store_capability"}


def test_phase10_action_truth_resources_surface_generated_tool_test_status() -> None:
    service = ActionTruthService()

    resources = service.build_resources_from_steps([
        {
            "tool_calls": [
                {
                    "name": "register_tool",
                    "arguments": {"name": "phase10_demo"},
                },
                {
                    "name": "test_tool",
                    "arguments": {"tool_name": "phase10_demo"},
                },
            ],
            "observations": [
                {
                    "tool_name": "register_tool",
                    "result": {
                        "tool": {
                            "id": "phase10_demo",
                            "name": "phase10_demo",
                            "description": "Phase 10 generated helper.",
                            "category": "project",
                            "is_dynamic": True,
                            "source": "dynamic",
                            "metadata": {
                                "install_status": "draft",
                                "test_status": "untested",
                            },
                        }
                    },
                },
                {
                    "tool_name": "test_tool",
                    "result": {
                        "tool_id": "phase10_demo",
                        "status": "passed",
                        "tool": {
                            "id": "phase10_demo",
                            "name": "phase10_demo",
                            "description": "Phase 10 generated helper.",
                            "category": "project",
                            "is_dynamic": True,
                            "source": "dynamic",
                            "metadata": {
                                "install_status": "tested",
                                "test_status": "passed",
                            },
                        },
                    },
                },
            ],
        }
    ])

    by_id = {resource["resource_id"]: resource for resource in resources}
    generated = by_id["tool.phase10_demo"]
    assert generated["status"] == "passed"
    assert generated["metadata"]["test_status"] == "passed"
    assert generated["metadata"]["install_status"] == "tested"
    assert "generated" in generated["tags"]


def test_phase10_action_truth_resources_surface_store_suggestions() -> None:
    service = ActionTruthService()

    resources = service.build_resources_from_steps([
        {
            "tool_calls": [
                {
                    "name": "search_store",
                    "arguments": {"query": "formatter"},
                }
            ],
            "observations": [
                {
                    "tool_name": "search_store",
                    "result": {
                        "query": "formatter",
                        "count": 1,
                        "results": [
                            {
                                "package_id": "formatter-pack",
                                "name": "Formatter Pack",
                                "description": "Format project files.",
                                "category": "tools",
                                "cost": "free",
                            }
                        ],
                    },
                }
            ],
        }
    ])

    by_id = {resource["resource_id"]: resource for resource in resources}
    suggestion = by_id["tool.store.formatter-pack"]
    assert suggestion["label"] == "Formatter Pack"
    assert suggestion["status"] == "available"
    assert suggestion["metadata"]["source"] == "store_search"
    assert "store" in suggestion["tags"]
