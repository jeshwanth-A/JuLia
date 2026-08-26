from __future__ import annotations

import pytest

from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ParamSchema, ToolDefinition, ToolManager


class _PluginManagerStub:
    def __init__(self):
        self.enabled: set[str] = set()
        self.loaded: set[str] = set()
        self.uninstalled: set[str] = set()

    def enable(self, plugin_id: str) -> None:
        self.enabled.add(plugin_id)

    def load(self, plugin_id: str) -> bool:
        self.loaded.add(plugin_id)
        return True

    def disable(self, plugin_id: str) -> None:
        self.enabled.discard(plugin_id)

    def unload(self, plugin_id: str) -> bool:
        self.loaded.discard(plugin_id)
        return True

    def uninstall(self, plugin_id: str) -> bool:
        self.uninstalled.add(plugin_id)
        self.enabled.discard(plugin_id)
        self.loaded.discard(plugin_id)
        return True


def test_all_capabilities_on_management_tools_work(tmp_path) -> None:
    manager = ToolManager(
        working_dir=tmp_path,
        context_store=ContextStore(root=tmp_path),
    )
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    plugin_stub = _PluginManagerStub()
    manager.bind_management_context(plugin_manager=plugin_stub)

    manager.register(
        ToolDefinition(
            name="demo_toggle",
            description="Toggle candidate",
            parameters={"value": ParamSchema(type="string")},
            handler=lambda args: args,
        )
    )
    toggled = manager.execute("toggle_tool", {"tool_name": "demo_toggle", "enabled": False})
    assert toggled["enabled"] is False

    updated = manager.execute(
        "update_setting",
        {"key": "plugin.tools.max_iterations", "value": "9", "action": "write"},
    )
    assert updated["action"] == "write"

    asset = manager.context_store.create_vision(
        kind="image",
        title="test",
        source="local",
        location="visions/test.png",
    )
    listing = manager.execute("list_visions", {"kind": "all", "limit": 20})
    assert listing["count"] >= 1
    write_result = manager.execute(
        "write_file",
        {"path": str(tmp_path / "note.txt"), "content": "note"},
    )
    assert write_result["file_id"]
    files_listing = manager.execute("list_files", {"role": "all", "limit": 20})
    assert any(
        row["file_id"] == write_result["file_id"] for row in files_listing["files"]
    )
    promoted = manager.execute(
        "promote_to_vision",
        {"file_id": write_result["file_id"], "title": "Promoted note"},
    )
    assert promoted["source_file_id"] == write_result["file_id"]
    metadata = manager.execute(
        "update_vision_metadata",
        {
            "vision_id": promoted["vision_id"],
            "metadata": {"description": "updated", "favorite": True},
        },
    )
    assert metadata["favorite"] is True
    favorite = manager.execute(
        "favorite_vision",
        {"vision_id": asset.id, "favorite": True},
    )
    assert favorite["favorite"] is True
    deleted = manager.execute("delete_vision", {"vision_id": asset.id})
    assert deleted["deleted"] is True

    enabled = manager.execute("enable_plugin", {"plugin_id": "demo"})
    assert enabled["loaded"] is True
    disabled = manager.execute("disable_plugin", {"plugin_id": "demo"})
    assert disabled["enabled"] is False
    uninstalled = manager.execute("uninstall_plugin", {"plugin_id": "demo"})
    assert uninstalled["uninstalled"] is True

    routing = manager.execute("set_routing", {"mode": "manual", "model": "demo-model"})
    assert routing["mode"] == "manual"
    assert routing["model"] == "demo-model"


def test_toggle_tool_blocked_when_capability_disabled(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    manager.settings_registry.set("agent_capabilities.can_toggle_tools", False)
    with pytest.raises(RuntimeError, match="can_toggle_tools"):
        manager.execute("toggle_tool", {"tool_name": "read_file", "enabled": False})


def test_manage_visions_blocked_when_capability_disabled(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    manager.settings_registry.set("agent_capabilities.can_manage_visions", False)
    with pytest.raises(RuntimeError, match="can_manage_visions"):
        manager.execute("delete_vision", {"vision_id": "vision_missing"})


def test_update_setting_write_blocked_but_read_allowed(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    manager.settings_registry.set("agent_capabilities.can_change_settings", False)

    read_result = manager.execute(
        "update_setting",
        {"key": "plugin.tools.max_iterations", "action": "read"},
    )
    assert read_result["action"] == "read"

    with pytest.raises(RuntimeError, match="can_change_settings"):
        manager.execute(
            "update_setting",
            {
                "key": "plugin.tools.max_iterations",
                "value": "11",
                "action": "write",
            },
        )
