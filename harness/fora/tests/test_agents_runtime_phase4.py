from __future__ import annotations

import pytest

from agents import (
    AgentDefinition,
    FallbackAdapter,
    AgentManager,
)
from system import CapabilityEnvelope


class _AdapterStub:
    def __init__(self, name: str, *, runtime_binding_key: str | None = None):
        self.name = name
        self.bind_calls = 0
        self.config_calls = 0
        self.plugin_manager = object()
        self.project_state = object()
        self.config = object()
        self.last_error = ""
        self.runtime_binding_key = runtime_binding_key

    def bind_runtime(self, **_kwargs) -> None:
        self.bind_calls += 1

    def update_config(self, **_kwargs) -> None:
        self.config_calls += 1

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
        payload = {
            "adapter": self.name,
            "display_name": self.name.title(),
            "label": self.name.title(),
            "mode": "embedded",
        }
        if self.runtime_binding_key is not None:
            payload["runtime_binding_key"] = self.runtime_binding_key
        return payload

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


class _StrictRuntimeStub(_AdapterStub):
    def __init__(self, name: str, *, runtime_binding_key: str | None = None):
        super().__init__(name, runtime_binding_key=runtime_binding_key)
        self.last_bound_context_store = None
        self.last_bound_builder = None

    def bind_runtime(self, *, context_store=None, builder=None) -> None:
        self.bind_calls += 1
        self.last_bound_context_store = context_store
        self.last_bound_builder = builder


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


def test_phase4_manager_defaults_to_react_with_honest_fallback() -> None:
    manager = AgentManager()
    react = _AdapterStub("react")
    fallback = _AdapterStub("fallback")
    manager.register_agent(_definition("agent.react", "react"), adapter=react)
    manager.register_agent(_definition("agent.fallback", "fallback"), adapter=fallback)

    assert manager.get_active_agent_id() == "agent.react"
    disabled = manager.disable_agent("agent.react")
    assert disabled.enabled is False
    assert manager.get_active_agent_id() == "agent.fallback"


def test_phase4_register_agent_enforces_capability_inheritance() -> None:
    manager = AgentManager()
    react = _AdapterStub("react")
    manager.register_agent(
        _definition(
            "agent.parent",
            "react",
            capabilities=CapabilityEnvelope(can_register_tools=False),
        ),
        adapter=react,
    )

    with pytest.raises(ValueError, match="cannot exceed creator permissions"):
        manager.register_agent(
            _definition(
                "agent.child",
                "react",
                capabilities=CapabilityEnvelope(can_register_tools=True),
            ),
            adapter=react,
            creator_agent_id="agent.parent",
        )


def test_phase4_manager_exposes_register_enable_disable_switch_lifecycle() -> None:
    manager = AgentManager(default_agent_id="agent.alpha", fallback_agent_id="agent.beta")
    alpha = _AdapterStub("alpha")
    beta = _AdapterStub("beta")
    manager.register_agent(_definition("agent.alpha", "alpha"), adapter=alpha)
    manager.register_agent(_definition("agent.beta", "beta"), adapter=beta)

    manager.disable_agent("agent.alpha")
    assert manager.get_active_agent_id() == "agent.beta"
    manager.enable_agent("agent.alpha")
    switched = manager.switch_agent("agent.alpha")
    assert switched.agent_id == "agent.alpha"
    assert manager.list_agents()["active_agent_id"] == "agent.alpha"


def test_phase4_fallback_adapter_routes_to_react() -> None:
    fallback = _AdapterStub("react", runtime_binding_key="shared.react")
    adapter = FallbackAdapter(fallback_agent=fallback)
    descriptor = adapter.describe_adapter()
    health = adapter.healthcheck()

    assert adapter.adapter == "fallback"
    assert descriptor["label"] == "Fallback"
    assert descriptor["mode"] == "fallback"
    assert descriptor["feature_flags"]["fallback_wrapper"] is True
    assert descriptor["metadata"]["backing_adapter"] == "react"
    assert adapter.respond("hello", {})["adapter"] == "react"
    assert adapter.run_tool("echo", {"x": 1})["tool"] == "echo"
    assert health["status"] == "fallback"
    assert health["details"]["fallback"] is True


def test_phase4_manager_deduplicates_fallback_runtime_updates() -> None:
    manager = AgentManager()
    fallback = _AdapterStub("react", runtime_binding_key="shared.react")
    manager.register_agent(_definition("agent.react", "react"), adapter=fallback)
    manager.register_agent(
        _definition("agent.fallback", "fallback"),
        adapter=FallbackAdapter(fallback_agent=fallback),
    )

    manager.bind_runtime(sample=True)
    manager.update_config(sample=True)
    assert fallback.bind_calls == 1
    assert fallback.config_calls == 1


def test_phase5_manager_surfaces_honest_builtin_fallback_metadata_and_switching() -> None:
    manager = AgentManager()
    react = _AdapterStub("react", runtime_binding_key="shared.react")
    manager.register_agent(_definition("agent.react", "react"), adapter=react)
    manager.register_agent(
        _definition("agent.fallback", "fallback"),
        adapter=FallbackAdapter(fallback_agent=react),
    )

    manifests = {
        item["adapter_id"]: item for item in manager.list_adapter_manifests()["adapters"]
    }

    assert manifests["fallback"]["label"] == "Fallback"
    assert manifests["fallback"]["mode"] == "fallback"
    assert manifests["fallback"]["feature_flags"]["fallback_wrapper"] is True
    assert manifests["fallback"]["metadata"]["backing_adapter"] == "react"
    assert manifests["fallback"]["metadata"]["native_implementation"] is False
    assert manifests["fallback"]["connection_state"] == "degraded"

    manager.switch_agent("agent.react")
    assert manager.get_active_agent_id() == "agent.react"
    manager.switch_agent("agent.fallback")
    assert manager.get_active_agent_id() == "agent.fallback"


def test_phase5_fallback_adapter_filters_runtime_bindings_for_wrapped_agent() -> None:
    fallback = _StrictRuntimeStub("react", runtime_binding_key="shared.react")
    adapter = FallbackAdapter(fallback_agent=fallback)

    adapter.bind_runtime(
        context_store="ctx",
        builder="builder",
        tool_manager="tool-manager",
        tool_executor="executor",
    )

    assert fallback.bind_calls == 1
    assert fallback.last_bound_context_store == "ctx"
    assert fallback.last_bound_builder == "builder"
