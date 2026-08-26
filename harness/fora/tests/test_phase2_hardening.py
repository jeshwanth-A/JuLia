from __future__ import annotations

import json
from pathlib import Path

import pytest

from agents import AgentDefinition, AgentManager
from system import CapabilityEnvelope
from system.settings.settings_registry import SettingsRegistry
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


class _AdapterStub:
    def __init__(
        self,
        name: str,
        *,
        health: dict | None = None,
        capabilities: CapabilityEnvelope | None = None,
    ):
        self.name = name
        self.adapter = name
        self._health = dict(health or {"ok": True, "status": "ready", "details": {}})
        self.capability_envelope = capabilities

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
        return {
            "type": "object",
            "properties": {
                "settings_ref": {"type": "string"},
                "api_key": {"type": "string", "format": "password"},
            },
        }

    def get_manifest(self):
        return {
            "adapter": self.name,
            "label": self.name.title(),
            "description": f"{self.name} adapter",
            "mode": "embedded",
            "settings_schema": self.get_settings_schema(),
            "metadata": {"secret_fields": ["api_key"]},
        }

    def describe_adapter(self):
        return self.get_manifest()

    def is_native(self) -> bool:
        return True

    def get_health(self):
        return dict(self._health)

    def healthcheck(self):
        return self.get_health()


def _definition(
    agent_id: str,
    adapter: str,
    *,
    capabilities: CapabilityEnvelope | None = None,
    adapter_reference: dict | None = None,
    settings_ref: str | None = None,
) -> AgentDefinition:
    return AgentDefinition(
        agent_id=agent_id,
        name=agent_id,
        adapter=adapter,
        capabilities=capabilities or CapabilityEnvelope(),
        adapter_reference=adapter_reference,
        settings_ref=settings_ref,
    )


def test_phase2_manager_reapplies_runtime_capabilities_before_respond(
    tmp_path: Path,
) -> None:
    store = ContextStore(root=tmp_path)
    tool_manager = ToolManager(working_dir=tmp_path, context_store=store)
    manager = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.alpha")
    manager.register_agent(
        _definition(
            "agent.alpha",
            "alpha",
            capabilities=CapabilityEnvelope(can_register_tools=False),
        ),
        adapter=_AdapterStub("alpha"),
    )
    manager.bind_runtime(
        context_store=store,
        tool_manager=tool_manager,
        tool_executor=tool_manager.execute,
    )

    tool_manager.set_capability_envelope(CapabilityEnvelope(can_register_tools=True))
    manager.respond("phase2 ping", None)

    assert tool_manager.get_capability_envelope().can_register_tools is False


def test_phase2_manager_rejects_adapter_capability_drift(tmp_path: Path) -> None:
    store = ContextStore(root=tmp_path)
    tool_manager = ToolManager(working_dir=tmp_path, context_store=store)
    manager = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.alpha")
    manager.register_agent(
        _definition(
            "agent.alpha",
            "alpha",
            capabilities=CapabilityEnvelope(can_register_tools=False),
        ),
        adapter=_AdapterStub(
            "alpha",
            capabilities=CapabilityEnvelope(can_register_tools=True),
        ),
    )
    manager.bind_runtime(
        context_store=store,
        tool_manager=tool_manager,
        tool_executor=tool_manager.execute,
    )

    with pytest.raises(RuntimeError, match="capability"):
        manager.respond("phase2 drift", None)


def test_phase2_manager_does_not_silently_fail_over_disconnected_agent() -> None:
    manager = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.beta")
    manager.register_agent(
        _definition("agent.alpha", "alpha"),
        adapter=_AdapterStub(
            "alpha",
            health={"ok": False, "status": "unavailable", "details": {}},
        ),
    )
    manager.register_agent(
        _definition("agent.beta", "beta"),
        adapter=_AdapterStub("beta"),
    )

    with pytest.raises(RuntimeError, match="disconnected"):
        manager.get_active_agent()

    assert manager.get_active_agent_id() == "agent.alpha"


def test_phase2_public_projection_masks_secret_settings(tmp_path: Path) -> None:
    settings_registry = SettingsRegistry(tmp_path / "settings.json")
    manager = AgentManager(
        default_agent_id="agent.secure",
        fallback_agent_id="agent.secure",
        settings_registry=settings_registry,
    )
    definition = _definition(
        "agent.secure",
        "secure",
        adapter_reference={
            "adapter": "secure",
            "settings_ref": "settings://agents/secure/local",
            "metadata": {
                "settings": {
                    "api_key": "super-secret-token",
                    "base_url": "http://localhost:9999/v1",
                }
            },
        },
        settings_ref="settings://agents/secure/local",
    )
    registered = manager.register_agent(definition, adapter=_AdapterStub("secure"))

    payload = manager.serialize_definition(registered)
    serialized = json.dumps(payload)

    assert payload["connection_state"] == "connected"
    assert payload["settings_projection"]["values"]["api_key"].startswith("<masked:")
    assert payload["settings_projection"]["values"]["base_url"] == "http://localhost:9999/v1"
    assert "settings" not in payload["adapter_reference"]["metadata"]
    assert "super-secret-token" not in serialized


def test_phase2_agent_crud_audit_logs_include_acting_agent_id(tmp_path: Path) -> None:
    store = ContextStore(root=tmp_path)
    tool_manager = ToolManager(working_dir=tmp_path, context_store=store)
    manager = AgentManager(
        default_agent_id="agent.parent",
        fallback_agent_id="agent.parent",
    )
    manager.register_agent(_definition("agent.parent", "react"), adapter=_AdapterStub("react"))
    manager.bind_runtime(
        context_store=store,
        tool_manager=tool_manager,
        tool_executor=tool_manager.execute,
    )
    tool_manager.bind_management_context(agent_controller=manager)
    tool_manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    tool_manager.execute(
        "register_tool",
        {
            "name": "phase2_dynamic",
            "description": "Phase 2 dynamic tool",
            "interaction_type": "configure",
        },
    )
    tool_manager.execute(
        "spawn_agent",
        {
            "agent_id": "agent.child",
            "adapter": "react",
            "name": "Child",
        },
    )

    logs = {
        row.tool_name: row.to_dict()
        for row in store.list_action_logs(limit=50)
        if row.tool_name in {"tools.create", "agents.create"}
    }

    assert logs["tools.create"]["input_summary"]["actor"] == "agent"
    assert logs["tools.create"]["input_summary"]["actor_id"] == "agent.parent"
    assert logs["agents.create"]["input_summary"]["actor"] == "agent"
    assert logs["agents.create"]["input_summary"]["actor_id"] == "agent.parent"
