from __future__ import annotations

import pytest

from tools.runtime.tool_manager import ToolManager


def _manager_with_tool_permissions(tmp_path) -> ToolManager:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    return manager


def _register_demo_tool(manager: ToolManager, *, multiplier: int) -> None:
    manager.execute(
        "register_tool",
        {
            "name": "dynamic_demo",
            "description": "Dynamic tool demo",
            "interaction_type": "configure",
            "parameters": {
                "value": {"type": "integer", "required": True},
            },
            "defaults": {"value": 1},
            "handler_code": (
                "import json\n"
                f"print(json.dumps({{'result': int(args.get('value', 0)) * {multiplier}}}))"
            ),
        },
    )


def test_register_execute_dynamic_tool(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)

    _register_demo_tool(manager, multiplier=2)
    result = manager.execute("dynamic_demo", {"value": 7})
    assert result["result"] == 14


def test_dynamic_tool_persists_and_reloads(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)
    _register_demo_tool(manager, multiplier=3)

    reloaded = ToolManager(working_dir=tmp_path)
    result = reloaded.execute("dynamic_demo", {"value": 5})
    assert result["result"] == 15


def test_dynamic_tool_overwrite_replaces_handler(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)
    _register_demo_tool(manager, multiplier=2)
    first = manager.execute("dynamic_demo", {"value": 4})
    assert first["result"] == 8

    _register_demo_tool(manager, multiplier=4)
    second = manager.execute("dynamic_demo", {"value": 4})
    assert second["result"] == 16


def test_dynamic_tool_cannot_overwrite_builtin(tmp_path) -> None:
    manager = _manager_with_tool_permissions(tmp_path)
    with pytest.raises(ValueError, match="Cannot overwrite builtin tool"):
        manager.execute(
            "register_tool",
            {
                "name": "read_file",
                "description": "Illegal overwrite",
                "parameters": {},
            },
        )
