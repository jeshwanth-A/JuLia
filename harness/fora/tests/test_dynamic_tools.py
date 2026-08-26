from __future__ import annotations

import json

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
    with pytest.raises(ValueError, match="reserved|Cannot overwrite builtin tool"):
        manager.execute(
            "register_tool",
            {
                "name": "read_file",
                "description": "Illegal overwrite",
                "parameters": {},
            },
        )


def test_dynamic_tool_metadata_secrets_are_redacted_and_env_isolated(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    monkeypatch.setenv("OUTSIDE_SECRET", "must_not_leak")
    manager = _manager_with_tool_permissions(tmp_path)

    registered = manager.execute(
        "register_tool",
        {
            "name": "secret_demo",
            "description": "Secret-aware dynamic tool.",
            "parameters": {},
            "blueprint": {"summary": "Read only its scoped API token."},
            "secret_requirements": ["API_TOKEN"],
            "secret_values": {"API_TOKEN": "inside-secret"},
            "handler_code": (
                "import json, os\n"
                "print(json.dumps({\n"
                "  'token': os.environ.get('API_TOKEN'),\n"
                "  'outside': os.environ.get('OUTSIDE_SECRET'),\n"
                "}))"
            ),
        },
    )

    assert "inside-secret" not in json.dumps(registered)
    tool_payload = registered["tool"]
    assert tool_payload["metadata"]["secret_refs"]["API_TOKEN"].startswith("secret://")
    assert tool_payload["metadata"]["secret_requirements"][0]["set"] is True

    result = manager.execute("secret_demo", {})
    assert result["token"] == "inside-secret"
    assert result["outside"] is None

    reloaded = _manager_with_tool_permissions(tmp_path)
    reloaded_result = reloaded.execute("secret_demo", {})
    assert reloaded_result["token"] == "inside-secret"
    assert reloaded_result["outside"] is None


def test_dynamic_tool_test_updates_status(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = _manager_with_tool_permissions(tmp_path)
    _register_demo_tool(manager, multiplier=5)

    tested = manager.execute(
        "test_tool",
        {
            "tool_name": "dynamic_demo",
            "arguments": {"value": 3},
        },
    )

    assert tested["passed"] is True
    assert tested["status"] == "passed"
    assert tested["result"]["result"] == 15
    updated = next(tool for tool in manager.list_tools() if tool["id"] == "dynamic_demo")
    assert updated["test_status"] == "passed"
    assert updated["install_status"] == "tested"
