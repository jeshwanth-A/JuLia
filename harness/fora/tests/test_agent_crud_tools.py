from __future__ import annotations

import pytest

from agents import AgentDefinition, AgentManager
from system import CapabilityEnvelope
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


class _AdapterStub:
    def __init__(self, name: str):
        self.name = name
        self.adapter = name
        self.plugin_manager = object()
        self.project_state = object()
        self.config = object()
        self.last_error = ""

    def bind_runtime(self, **_kwargs) -> None:
        return None

    def update_config(self, **_kwargs) -> None:
        return None

    def respond(self, query: str, _context):
        return {"adapter": self.name, "query": query}

    def run_tool(self, name: str, arguments):
        return {"adapter": self.name, "tool": name, "arguments": dict(arguments)}

    def reset(self) -> None:
        return None

    def get_budget_snapshot(self):
        return {"adapter": self.name}

    def get_settings_schema(self):
        return {}

    def get_manifest(self):
        return {
            "adapter": self.name,
            "display_name": self.name.title(),
            "label": self.name.title(),
            "mode": "embedded",
        }

    def describe_adapter(self):
        return self.get_manifest()

    def is_native(self) -> bool:
        return True

    def get_health(self):
        return {
            "ok": True,
            "status": "ready",
            "details": {"adapter": self.name},
        }

    def healthcheck(self):
        return self.get_health()


def _definition(
    agent_id: str,
    adapter: str,
    *,
    enabled: bool = True,
    capabilities: CapabilityEnvelope | None = None,
) -> AgentDefinition:
    return AgentDefinition(
        agent_id=agent_id,
        name=agent_id,
        adapter=adapter,
        enabled=enabled,
        capabilities=capabilities or CapabilityEnvelope(),
    )


def test_spawn_agent_respects_capability_inheritance(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    controller = AgentManager(default_agent_id="agent.parent", fallback_agent_id="agent.parent")
    controller.register_agent(
        _definition(
            "agent.parent",
            "react",
            capabilities=CapabilityEnvelope(can_register_tools=False),
        ),
        adapter=_AdapterStub("react"),
    )
    manager.bind_management_context(agent_controller=controller)

    with pytest.raises(ValueError, match="cannot exceed creator"):
        manager.execute(
            "spawn_agent",
            {
                "agent_id": "agent.child",
                "adapter": "react",
                "capabilities": {"can_register_tools": True},
            },
        )


def test_list_agents_is_ungated_and_disable_agent_updates_active_agent(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    controller = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.beta")
    controller.register_agent(_definition("agent.alpha", "react"), adapter=_AdapterStub("react"))
    controller.register_agent(_definition("agent.beta", "fallback"), adapter=_AdapterStub("fallback"))
    manager.bind_management_context(agent_controller=controller)

    manager.settings_registry.set("agent_capabilities.can_manage_agents", False)
    listing = manager.execute("list_agents", {})
    assert listing["active_agent_id"] == "agent.alpha"
    assert {agent["agent_id"] for agent in listing["agents"]} == {
        "agent.alpha",
        "agent.beta",
    }

    with pytest.raises(RuntimeError, match="can_manage_agents"):
        manager.execute("disable_agent", {"agent_id": "agent.alpha"})

    manager.settings_registry.set("agent_capabilities.can_manage_agents", True)
    disabled = manager.execute("disable_agent", {"agent_id": "agent.alpha"})
    assert disabled["agent"]["enabled"] is False
    assert disabled["active_agent_id"] == "agent.beta"


def test_delete_agent_cannot_delete_last_enabled_agent(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    controller = AgentManager(default_agent_id="agent.solo", fallback_agent_id="agent.solo")
    controller.register_agent(_definition("agent.solo", "react"), adapter=_AdapterStub("react"))
    manager.bind_management_context(agent_controller=controller)

    with pytest.raises(RuntimeError, match="last enabled agent"):
        manager.execute("delete_agent", {"agent_id": "agent.solo"})


def test_update_and_delete_dynamic_tools_roundtrip(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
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
        },
    )

    updated = manager.execute(
        "update_tool",
        {
            "tool_name": "dynamic_demo",
            "enabled": False,
            "parameters": {"value": 7},
        },
    )
    assert updated["enabled"] is False
    assert updated["parameters"]["value"] == 7

    reloaded = ToolManager(working_dir=tmp_path)
    reloaded_tool = next(
        tool for tool in reloaded.list_tools() if tool["name"] == "dynamic_demo"
    )
    assert reloaded_tool["enabled"] is False
    assert reloaded_tool["parameters"]["value"] == 7

    deleted = manager.execute("delete_tool", {"tool_name": "dynamic_demo"})
    assert deleted["deleted"] is True

    reloaded_after_delete = ToolManager(working_dir=tmp_path)
    assert "dynamic_demo" not in reloaded_after_delete.registry


def test_delete_tool_cannot_delete_builtins(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    with pytest.raises(ValueError, match="Cannot delete builtin tool"):
        manager.execute("delete_tool", {"tool_name": "read_file"})


def test_promote_item_and_vision_read_tools_cover_phase3_surface(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)
    item = store.create_item(
        kind="plan_draft",
        content="draft content",
        title="Draft",
        session_id="session-1",
    )

    promoted = manager.execute(
        "promote_item",
        {
            "item_id": item.item_id,
            "title": "Promoted draft",
            "metadata": {
                "description": "converted from item",
                "tags": ["draft"],
            },
        },
    )
    assert promoted["item_id"] == item.item_id
    assert promoted["title"] == "Promoted draft"
    assert store.get_item(item.item_id).promoted_to_vision_id == promoted["vision_id"]

    updated = manager.execute(
        "update_vision",
        {
            "vision_id": promoted["vision_id"],
            "metadata": {"description": "updated", "favorite": True},
        },
    )
    assert updated["description"] == "updated"
    assert updated["favorite"] is True

    manager.settings_registry.set("agent_capabilities.can_manage_visions", False)
    listing = manager.execute("list_visions", {"kind": "all", "limit": 20})
    assert any(row["vision_id"] == promoted["vision_id"] for row in listing["visions"])

    loaded = manager.execute("get_vision", {"vision_id": promoted["vision_id"]})
    assert loaded["vision_id"] == promoted["vision_id"]
    assert loaded["favorite"] is True


def test_file_crud_tools_roundtrip_and_readonly_lists_are_ungated(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    saved_view = store.save_view(name="Ops", state={"name": "Ops"})
    manager.settings_registry.set("agent_capabilities.can_manage_files", False)
    manager.settings_registry.set("agent_capabilities.can_manage_views", False)

    files_listing = manager.execute("list_files", {"role": "all", "limit": 20})
    assert files_listing["count"] == 0

    views_listing = manager.execute("list_saved_views", {"limit": 20})
    assert any(view["view_id"] == saved_view.view_id for view in views_listing["views"])

    source_path = tmp_path / "phase8-source.txt"
    source_path.write_text("phase 8 source", encoding="utf-8")
    with pytest.raises(RuntimeError, match="can_manage_files"):
        manager.execute("register_file", {"path": str(source_path)})

    manager.settings_registry.set("agent_capabilities.can_manage_files", True)
    registered = manager.execute(
        "register_file",
        {
            "path": str(source_path),
            "metadata": {
                "title": "Source doc",
                "description": "registered through tool",
                "tags": ["phase8", "source"],
            },
        },
    )
    assert registered["title"] == "Source doc"
    assert registered["description"] == "registered through tool"

    moved_path = tmp_path / "phase8-moved.txt"
    moved_path.write_text("phase 8 moved", encoding="utf-8")
    updated = manager.execute(
        "update_file",
        {
            "file_id": registered["file_id"],
            "path": str(moved_path),
            "metadata": {
                "notes": "updated through tool",
                "favorite": True,
            },
        },
    )
    assert updated["location"].endswith("phase8-moved.txt")
    assert updated["notes"] == "updated through tool"
    assert updated["favorite"] is True

    deleted = manager.execute(
        "delete_file",
        {"file_id": registered["file_id"], "delete_file": False},
    )
    assert deleted["file_id"] == registered["file_id"]
    assert deleted["deleted"] is True
    assert deleted["delete_file"] is False
    assert moved_path.exists()
    assert store.get_file_record(registered["file_id"]) is None


def test_item_crud_tools_roundtrip_and_permissions(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    manager.settings_registry.set("agent_capabilities.can_manage_items", False)
    with pytest.raises(RuntimeError, match="can_manage_items"):
        manager.execute(
            "create_item",
            {"title": "Blocked", "content": "nope"},
        )

    manager.settings_registry.set("agent_capabilities.can_manage_items", True)
    created = manager.execute(
        "create_item",
        {
            "title": "Phase 8 item",
            "content": "initial draft",
            "metadata": {
                "kind": "plan_draft",
                "tags": ["phase8"],
                "session_id": "session-8",
            },
        },
    )
    assert created["title"] == "Phase 8 item"
    assert created["kind"] == "plan_draft"
    assert created["session_id"] == "session-8"

    manager.settings_registry.set("agent_capabilities.can_manage_items", False)
    listed = manager.execute("list_items", {"session_id": "session-8", "limit": 20})
    assert listed["count"] == 1
    assert listed["items"][0]["item_id"] == created["item_id"]
    manager.settings_registry.set("agent_capabilities.can_manage_items", True)

    updated = manager.execute(
        "update_item",
        {
            "item_id": created["item_id"],
            "content": "updated draft",
            "metadata": {
                "tags": ["phase8", "updated"],
                "related_tool_ids": ["list_tools"],
            },
        },
    )
    assert updated["content"] == "updated draft"
    assert sorted(updated["tags"]) == ["phase8", "updated"]
    assert updated["related_tool_ids"] == ["list_tools"]

    deleted = manager.execute("delete_item", {"item_id": created["item_id"]})
    assert deleted["item_id"] == created["item_id"]
    assert deleted["deleted"] is True
    assert store.get_item(created["item_id"]) is None
