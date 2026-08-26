from __future__ import annotations

from pathlib import Path

import pytest

from agents import AgentDefinition, AgentManager
from system import CapabilityEnvelope
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


class _AdapterStub:
    def __init__(self, name: str, *, health: dict | None = None):
        self.name = name
        self.adapter = name
        self._health = dict(health or {"ok": True, "status": "ready", "details": {}})
        self.run_calls = 0

    def bind_runtime(self, **_kwargs) -> None:
        return None

    def update_config(self, **_kwargs) -> None:
        return None

    def respond(self, query: str, _context):
        return {"adapter": self.name, "query": query}

    def run_tool(self, name: str, arguments):
        self.run_calls += 1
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
            "description": f"{self.name} adapter",
            "mode": "embedded",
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


class _CapabilityTarget:
    def __init__(self):
        self.last_envelope: CapabilityEnvelope | None = None

    def set_capability_envelope(self, capability_envelope: CapabilityEnvelope) -> None:
        self.last_envelope = capability_envelope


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


def test_phase3_agent_manager_routes_run_tool_through_bound_executor() -> None:
    manager = AgentManager(default_agent_id="agent.react", fallback_agent_id="agent.react")
    adapter = _AdapterStub("react")
    manager.register_agent(_definition("agent.react", "react"), adapter=adapter)

    manager.bind_runtime(
        tool_executor=lambda name, args: {
            "executor": "julia",
            "tool": name,
            "arguments": dict(args),
        }
    )
    result = manager.run_tool("write_file", {"path": "notes.txt"})

    assert result["executor"] == "julia"
    assert adapter.run_calls == 0


def test_phase3_agent_manager_syncs_active_capabilities_to_runtime_boundaries() -> None:
    manager = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.beta")
    alpha = _AdapterStub("alpha")
    beta = _AdapterStub("beta")
    tool_target = _CapabilityTarget()
    view_target = _CapabilityTarget()

    manager.register_agent(
        _definition(
            "agent.alpha",
            "alpha",
            capabilities=CapabilityEnvelope(can_manage_visions=False),
        ),
        adapter=alpha,
    )
    manager.register_agent(_definition("agent.beta", "beta"), adapter=beta)

    manager.bind_runtime(tool_manager=tool_target, view_manager=view_target)
    assert tool_target.last_envelope is not None
    assert tool_target.last_envelope.can_manage_visions is False
    assert view_target.last_envelope is not None
    assert view_target.last_envelope.can_manage_visions is False

    manager.switch_agent("agent.beta")
    assert tool_target.last_envelope is not None
    assert tool_target.last_envelope.can_manage_visions is True
    assert view_target.last_envelope is not None
    assert view_target.last_envelope.can_manage_visions is True


def test_phase3_tool_manager_enforces_active_capability_envelope(tmp_path: Path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    manager.set_capability_envelope(CapabilityEnvelope(can_register_tools=False))

    with pytest.raises(RuntimeError, match="can_register_tools"):
        manager.execute(
            "register_tool",
            {
                "name": "blocked_dynamic",
                "description": "Should be blocked",
                "interaction_type": "configure",
            },
        )


def test_phase3_records_agent_and_runtime_crud_audit_logs(tmp_path: Path) -> None:
    store = ContextStore(root=tmp_path)
    manager = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.beta")
    manager.bind_runtime(context_store=store)
    manager.register_agent(_definition("agent.alpha", "alpha"), adapter=_AdapterStub("alpha"))
    manager.register_agent(_definition("agent.beta", "beta"), adapter=_AdapterStub("beta"))

    manager.disable_agent("agent.alpha")
    created_vision = store.create_vision(
        kind="image",
        title="Demo",
        source="local",
        location="visions/demo.png",
    )
    store.save_view(name="Review")
    store.delete_vision(created_vision.id, delete_file=False)

    action_tools = {row.tool_name for row in store.list_action_logs(limit=20)}
    assert "agents.disable" in action_tools
    assert "visions.create" in action_tools
    assert "visions.delete" in action_tools
    assert "saved_views.create" in action_tools


def test_phase3_adapter_health_is_normalized_and_redacted() -> None:
    manager = AgentManager(default_agent_id="agent.react", fallback_agent_id="agent.react")
    adapter = _AdapterStub(
        "react",
        health={
            "ok": True,
            "status": "fallback",
            "details": {"adapter": "react", "api_key": "secret-token"},
        },
    )
    manager.register_agent(_definition("agent.react", "react"), adapter=adapter)

    health = manager.get_adapter_health("react")

    assert health["status"] == "fallback"
    assert health["connection_state"] == "degraded"
    assert health["details"]["api_key"] == "<redacted>"
