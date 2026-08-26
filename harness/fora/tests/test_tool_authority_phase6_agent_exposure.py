from __future__ import annotations

from collections import Counter
import os
import uuid

from fastapi.testclient import TestClient

from agents.implementations.react.runtime_agent import (
    AgentConfig,
    AgentContext,
    LLMResponse,
    ReactAgent,
)
from agents.providers.tool_capabilities import (
    native_tools_capability,
    text_tool_protocol_capability,
)
from harness.fora.backend.main import app
from tools.runtime.tool_authority import (
    COMPATIBILITY_HIDDEN_TOOLS,
    DEPRECATED_REMOVE_TOOLS,
    GATED_RISKY_TOOLS,
    OPENCODE_KERNEL_PRIMITIVES,
)
from tools.runtime.tool_manager import ToolManager


EXPECTED_MODEL_FACING_AUTHORITY_COUNTS = {
    "locked_base": 10,
    "forge_domain": 35,
    "gated_risky": 22,
}
EXPECTED_MODEL_FACING_WITH_STORE_COUNTS = {
    "locked_base": 10,
    "forge_domain": 36,
    "gated_risky": 23,
}
BUILDER_TOOL_NAMES = {"register_tool", "update_tool", "delete_tool", "test_tool"}
STORE_TOOL_NAMES = {"search_store", "install_store_package"}


client = TestClient(app)


def _names(rows: list[dict]) -> set[str]:
    return {str(row.get("name") or row.get("id")) for row in rows}


def _auth_headers(prefix: str = "tool-authority-phase6") -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "Tool Authority Phase 6",
        },
    )
    assert signup.status_code == 200, signup.text
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_phase6_model_tool_schemas_hide_internal_legacy_and_deprecated_tools(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)

    public_schemas = manager.get_tool_schemas()
    full_schemas = manager.get_tool_schemas(include_hidden=True)
    public_names = _names(public_schemas)

    assert len(full_schemas) == 78
    assert len(public_schemas) == 67
    assert Counter(row["authority_class"] for row in public_schemas) == (
        EXPECTED_MODEL_FACING_AUTHORITY_COUNTS
    )
    assert {"read_file", "write_file", "list_tools_v2", "run_script"}.issubset(
        public_names
    )
    assert public_names.isdisjoint(STORE_TOOL_NAMES)
    assert public_names.isdisjoint(COMPATIBILITY_HIDDEN_TOOLS)
    assert public_names.isdisjoint(DEPRECATED_REMOVE_TOOLS)
    assert public_names.isdisjoint(OPENCODE_KERNEL_PRIMITIVES)

    for row in public_schemas:
        assert row["prompt_visibility"] in {"visible", "gated", "scoped"}
        assert row["authority_class"] not in {
            "compatibility_hidden",
            "deprecated_remove",
            "kernel_primitive",
        }


def test_phase6_full_schema_inventory_remains_available_for_compatibility(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    full_schemas = manager.get_tool_schemas(include_hidden=True)
    full_names = _names(full_schemas)

    assert COMPATIBILITY_HIDDEN_TOOLS.issubset(full_names)
    assert DEPRECATED_REMOVE_TOOLS.issubset(full_names)
    assert {
        row["name"]
        for row in full_schemas
        if row["authority_class"] == "gated_risky"
    } == set(GATED_RISKY_TOOLS)


def test_phase6_scoped_project_package_tools_remain_model_visible(tmp_path) -> None:
    manager = ToolManager(
        working_dir=tmp_path,
        project_id="project-alpha",
        register_builtin=False,
    )
    manager.create_tool(
        {
            "name": "project_macro",
            "description": "Project-scoped helper.",
            "handler_code": "",
            "project_id": "project-alpha",
        },
        audit_actor="test",
    )

    schemas = manager.get_tool_schemas()

    assert _names(schemas) == {"project_macro"}
    assert schemas[0]["authority_class"] == "project_package"
    assert schemas[0]["prompt_visibility"] == "scoped"


def test_phase6_agent_prompt_capability_matrix_is_model_facing(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    prompt_matrix = manager.get_capability_matrix(surface="react_runtime")
    api_matrix = manager.get_capability_matrix(surface="api_runtime")
    prompt_exposure = prompt_matrix["tool_exposure"]
    api_exposure = api_matrix["tool_exposure"]
    prompt_names = _names(prompt_exposure["available_tools"])

    assert prompt_exposure["tool_count"] == 67
    assert prompt_exposure["authority_class_counts"] == (
        EXPECTED_MODEL_FACING_AUTHORITY_COUNTS
    )
    assert prompt_names.isdisjoint(STORE_TOOL_NAMES)
    assert prompt_names.isdisjoint(COMPATIBILITY_HIDDEN_TOOLS)
    assert prompt_names.isdisjoint(DEPRECATED_REMOVE_TOOLS)
    assert api_exposure["tool_count"] == 78


def test_phase6_agent_tools_route_is_model_facing_by_default() -> None:
    headers = _auth_headers("tool-authority-phase6-route")

    response = client.get("/api/agent/tools", headers=headers)

    assert response.status_code == 200, response.text
    payload = response.json()
    names = _names(payload["tools"])
    assert payload["count"] == len(payload["tools"])
    assert "list_tools_v2" in names
    assert "list_tools" not in names
    assert "memory_store" not in names
    assert "register_vision_tool" not in names
    assert "run_script" in names
    assert names.isdisjoint(STORE_TOOL_NAMES)


def test_phase6_react_loop_passes_filtered_tools_to_native_and_text_protocols(
    tmp_path,
) -> None:
    capabilities = [
        native_tools_capability(
            provider_id="openai",
            model="gpt-5",
            available=True,
        ),
        text_tool_protocol_capability(
            provider_id="nvidia",
            model="google/gemma-4-31b-it",
            available=True,
        ),
    ]

    for index, capability in enumerate(capabilities):
        manager = ToolManager(working_dir=tmp_path / f"runtime-{index}")
        agent = ReactAgent(
            config=AgentConfig(max_iterations=1),
            tool_manager=manager,
        )
        captured: dict[str, list[dict]] = {}

        agent._provider_tool_capability_for_model = lambda _model: capability

        def fake_llm_with_fallback(**kwargs):
            tools = kwargs.get("tools")
            captured["tools"] = list(tools if isinstance(tools, list) else [])
            return LLMResponse(text="done", tool_calls=[], raw={}, model="test")

        agent._call_llm_with_fallback = fake_llm_with_fallback

        agent.respond(
            "say hello",
            AgentContext(session_overrides={"selected_model_token": "openai/gpt-5"}),
        )

        names = _names(captured["tools"])
        assert len(captured["tools"]) == 67
        assert {"read_file", "write_file", "list_tools_v2"}.issubset(names)
        assert names.isdisjoint(STORE_TOOL_NAMES)
        assert names.isdisjoint(COMPATIBILITY_HIDDEN_TOOLS)
        assert names.isdisjoint(DEPRECATED_REMOVE_TOOLS)
        assert names.isdisjoint(OPENCODE_KERNEL_PRIMITIVES)


def test_phase6_local_mode_hides_dynamic_builder_until_explicit_crud(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    local_names = _names(manager.get_tool_schemas(execution_mode="local_files"))
    explicit_names = _names(
        manager.get_tool_schemas(
            execution_mode="local_files",
            explicit_dynamic_tool_intent=True,
        )
    )
    both_names = _names(manager.get_tool_schemas(execution_mode="dynamic_both"))
    store_names = _names(manager.get_tool_schemas(capability_selection=["use_store"]))

    assert local_names.isdisjoint(BUILDER_TOOL_NAMES)
    assert BUILDER_TOOL_NAMES.issubset(explicit_names)
    assert BUILDER_TOOL_NAMES.issubset(both_names)
    assert STORE_TOOL_NAMES.isdisjoint(both_names)
    assert STORE_TOOL_NAMES.issubset(store_names)
    assert Counter(
        row["authority_class"]
        for row in manager.get_tool_schemas(
            capability_selection=[
                "use_existing_tools",
                "create_tools",
                "use_store",
            ]
        )
    ) == EXPECTED_MODEL_FACING_WITH_STORE_COUNTS


def test_phase9_capability_selection_filters_every_builtin_combination(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)

    combinations = {
        (): _names(manager.get_tool_schemas(capability_selection=[])),
        ("use_existing_tools",): _names(
            manager.get_tool_schemas(capability_selection=["use_existing_tools"])
        ),
        ("create_tools",): _names(
            manager.get_tool_schemas(capability_selection=["create_tools"])
        ),
        ("use_store",): _names(
            manager.get_tool_schemas(capability_selection=["use_store"])
        ),
        ("use_existing_tools", "create_tools"): _names(
            manager.get_tool_schemas(
                capability_selection=["use_existing_tools", "create_tools"]
            )
        ),
        ("use_existing_tools", "use_store"): _names(
            manager.get_tool_schemas(
                capability_selection=["use_existing_tools", "use_store"]
            )
        ),
        ("create_tools", "use_store"): _names(
            manager.get_tool_schemas(
                capability_selection=["create_tools", "use_store"]
            )
        ),
        ("use_existing_tools", "create_tools", "use_store"): _names(
            manager.get_tool_schemas(
                capability_selection=[
                    "use_existing_tools",
                    "create_tools",
                    "use_store",
                ]
            )
        ),
    }

    assert combinations[()] == set()
    assert {"read_file", "write_file", "list_tools_v2"}.issubset(
        combinations[("use_existing_tools",)]
    )
    assert combinations[("use_existing_tools",)].isdisjoint(BUILDER_TOOL_NAMES)
    assert combinations[("use_existing_tools",)].isdisjoint(STORE_TOOL_NAMES)
    assert combinations[("create_tools",)] == BUILDER_TOOL_NAMES
    assert combinations[("use_store",)] == STORE_TOOL_NAMES
    assert BUILDER_TOOL_NAMES.issubset(
        combinations[("use_existing_tools", "create_tools")]
    )
    assert STORE_TOOL_NAMES.isdisjoint(
        combinations[("use_existing_tools", "create_tools")]
    )
    assert {"read_file", "write_file", "list_tools_v2"}.issubset(
        combinations[("use_existing_tools", "use_store")]
    )
    assert STORE_TOOL_NAMES.issubset(
        combinations[("use_existing_tools", "use_store")]
    )
    assert combinations[("use_existing_tools", "use_store")].isdisjoint(
        BUILDER_TOOL_NAMES
    )
    assert BUILDER_TOOL_NAMES | STORE_TOOL_NAMES == combinations[
        ("create_tools", "use_store")
    ]
    assert BUILDER_TOOL_NAMES.issubset(
        combinations[("use_existing_tools", "create_tools", "use_store")]
    )
    assert STORE_TOOL_NAMES.issubset(
        combinations[("use_existing_tools", "create_tools", "use_store")]
    )


def test_phase6_local_mode_routes_explicit_tool_crud_to_builder_flow(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    routine_routes = manager.get_route_candidates(
        turn_class="operational",
        query="read the project files",
        execution_mode="local_files",
    )
    crud_routes = manager.get_route_candidates(
        turn_class="operational",
        query="create a new project tool that calls my API",
        execution_mode="local_files",
    )

    assert {row["route_id"] for row in routine_routes}.isdisjoint({"live_creation"})
    assert "live_creation" in {row["route_id"] for row in crud_routes}


def test_phase9_route_candidates_respect_final_capability_selection(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)

    no_capability_routes = manager.get_route_candidates(
        turn_class="operational",
        query="read files",
        capability_selection=[],
    )
    existing_only_crud_routes = manager.get_route_candidates(
        turn_class="operational",
        query="create a new project tool that calls my API",
        capability_selection=["use_existing_tools"],
    )
    create_routes = manager.get_route_candidates(
        turn_class="operational",
        query="create a new project tool that calls my API",
        capability_selection=["create_tools"],
    )
    store_routes = manager.get_route_candidates(
        turn_class="operational",
        query="find a package capability",
        capability_selection=["use_store"],
    )

    assert no_capability_routes == []
    assert "live_creation" not in {
        row["route_id"] for row in existing_only_crud_routes
    }
    assert "live_creation" in {row["route_id"] for row in create_routes}
    assert "store_capability" in {row["route_id"] for row in store_routes}
