from __future__ import annotations

import subprocess

import pytest

from system.packages.plugin_manager import PluginManager
from tools.runtime.tool_manager import ParamSchema, ToolDefinition, ToolManager


def test_register_unregister_and_lookup(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="echo",
            description="echo payload",
            parameters={"value": ParamSchema(type="string", required=False)},
            handler=lambda args: {"echo": str(args.get("value", ""))},
        )
    )

    assert "echo" in manager.registry
    result = manager.execute("echo", {"value": "hello", "_cost_approved": True})
    assert result["echo"] == "hello"

    manager.unregister("echo")
    assert "echo" not in manager.registry


def test_schema_generation_only_includes_enabled_tools(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="enabled_tool",
            description="enabled",
            parameters={"name": ParamSchema(type="string", required=True)},
            handler=lambda _args: {"ok": True},
            enabled=True,
        )
    )
    manager.register(
        ToolDefinition(
            name="disabled_tool",
            description="disabled",
            parameters={},
            handler=lambda _args: {"ok": False},
            enabled=False,
        )
    )

    schemas = manager.get_tool_schemas()

    assert [schema["name"] for schema in schemas] == ["enabled_tool"]
    assert schemas[0]["input_schema"]["required"] == ["name"]
    assert schemas[0]["tool_type"] == "system"
    assert schemas[0]["interaction_type"] == "configure"
    assert schemas[0]["enabled"] is True


def test_array_parameters_always_include_provider_valid_item_schemas(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    for tool in manager.get_tool_schemas(include_hidden=True):
        properties = tool["input_schema"].get("properties", {})
        for name, schema in properties.items():
            if schema.get("type") != "array":
                continue
            assert isinstance(schema.get("items"), dict), (tool["name"], name)

    drawing = next(
        item
        for item in manager.get_tool_schemas(include_hidden=True)
        if item["name"] == "draw_on_drawing"
    )
    shape_items = drawing["input_schema"]["properties"]["shapes"]["items"]
    assert shape_items["type"] == "object"
    assert shape_items["properties"]["type"]["enum"] == [
        "rectangle",
        "circle",
        "line",
        "arrow",
        "pen",
        "eraser",
    ]
    assert shape_items["properties"]["points"]["items"]["items"] == {
        "type": "number"
    }


def test_dynamic_array_item_schemas_are_preserved(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)

    parsed = manager._parse_param_schema(
        {
            "type": "array",
            "items": {"type": "object", "properties": {"x": {"type": "number"}}},
        }
    )

    assert parsed.to_json_schema()["items"] == {
        "type": "object",
        "properties": {"x": {"type": "number"}},
    }


def test_install_package_validation_rejects_invalid_package_name(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    with pytest.raises(ValueError, match="Invalid package name"):
        manager._handle_install_package({"name": "bad/pkg"})


def test_install_package_uses_pip_for_plain_package_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    captured: dict[str, list[str]] = {}

    def fake_run(command, **_kwargs):
        captured["command"] = list(command)
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="installed",
            stderr="",
        )

    monkeypatch.setattr("tools.runtime.tool_manager.subprocess.run", fake_run)
    result = manager._handle_install_package(
        {
            "name": "example_pkg",
            "manager": "auto",
            "timeout_seconds": 15,
        }
    )

    assert result["success"] is True
    assert result["manager"] == "pip"
    assert result["package"] == "example_pkg"
    assert "pip" in captured["command"]


def test_list_tools_includes_metadata_and_defaults(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="picker",
            description="choose option",
            parameters={
                "mode": ParamSchema(
                    type="string",
                    enum=["a", "b"],
                    default="a",
                    required=True,
                )
            },
            handler=lambda _args: {"ok": True},
        )
    )

    payload = manager.list_tools()
    assert len(payload) == 1
    tool = payload[0]
    assert tool["id"] == "picker"
    assert tool["tool_type"] == "system"
    assert tool["interaction_type"] == "choose"
    assert tool["parameters"]["mode"] == "a"


def test_register_vision_tool_registers_dynamic_tool(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    result = manager.execute(
        "register_vision_tool",
        {
            "name": "vision_probe",
            "description": "Probe vision context",
            "interaction_type": "choose",
            "parameters": {
                "target": {
                    "type": "string",
                    "enum": ["left", "right"],
                    "required": True,
                }
            },
            "defaults": {"target": "left"},
            "_cost_approved": True,
        },
    )

    assert result["registered"] is True
    tool = manager.registry["vision_probe"]
    assert tool.tool_type == "vision"
    assert tool.interaction_type == "choose"
    assert tool.parameter_values["target"] == "left"


def test_register_unregister_routes_through_system_tool_registry(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    plugin_manager = PluginManager(
        plugin_root=tmp_path / "plugins",
        settings_path=tmp_path / "settings.json",
        tool_manager=manager,
    )
    manager.bind_management_context(
        plugin_manager=plugin_manager,
        settings_registry=plugin_manager.settings_registry,
    )

    register_calls: list[str] = []
    unregister_calls: list[str] = []
    original_register = plugin_manager.tool_registry.register
    original_unregister = plugin_manager.tool_registry.unregister

    def _register_spy(tool: ToolDefinition) -> None:
        register_calls.append(tool.name)
        original_register(tool)

    def _unregister_spy(name: str) -> None:
        unregister_calls.append(name)
        original_unregister(name)

    monkeypatch.setattr(plugin_manager.tool_registry, "register", _register_spy)
    monkeypatch.setattr(plugin_manager.tool_registry, "unregister", _unregister_spy)

    manager.register(
        ToolDefinition(
            name="routed_tool",
            description="routed through system registry",
            parameters={},
            handler=lambda _args: {"ok": True},
        )
    )
    manager.unregister("routed_tool")

    assert register_calls == ["routed_tool"]
    assert unregister_calls == ["routed_tool"]


def test_builtin_tool_registry_includes_view_state_tools(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    assert "list_tools" in manager.registry
    assert "get_view_state" in manager.registry
    assert "update_view_state" in manager.registry
    assert "list_saved_views" in manager.registry
    assert "save_view" in manager.registry
    assert "apply_saved_view" in manager.registry
    assert "delete_saved_view" in manager.registry


def test_builtin_tool_registry_includes_phase8_item_and_file_tools(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    for tool_name in (
        "register_file",
        "update_file",
        "delete_file",
        "list_items",
        "create_item",
        "update_item",
        "delete_item",
    ):
        assert tool_name in manager.registry


def test_builtin_list_tools_route_returns_count_and_items(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    payload = manager.execute("list_tools", {"include_disabled": True, "limit": 100})

    assert payload["count"] >= 5
    assert len(payload["tools"]) == min(100, payload["count"])
    assert any(tool["name"] == "list_tools" for tool in payload["tools"])
