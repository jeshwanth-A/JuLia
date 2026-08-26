from __future__ import annotations

from typing import Any, cast

import pytest

from agents.adapter_contract import (
    AgentAdapter,
    adapter_runtime_identity,
    describe_adapter,
    healthcheck,
    is_agent_adapter,
    supports_streaming,
    supports_tool_calling,
    validate_settings,
)
from agents.runtime import AdapterRegistry, AgentAttachmentStore
from agents.contracts import AgentAdapterReference, AgentDefinition
from agents.runtime.agent_manager import AgentManager
from system import CapabilityEnvelope


class _ContractStub:
    def __init__(
        self,
        name: str,
        *,
        runtime_binding_key: str | None = None,
        supports_streaming_flag: bool = False,
        supports_tool_calling_flag: bool = True,
        health_payload: dict[str, Any] | None = None,
    ):
        self.name = name
        self.bind_calls = 0
        self.config_calls = 0
        self.reset_calls = 0
        self._runtime_binding_key = runtime_binding_key
        self._supports_streaming_flag = supports_streaming_flag
        self._supports_tool_calling_flag = supports_tool_calling_flag
        self._health_payload = dict(health_payload or {})

    def respond(self, query: str, context: Any):
        return {"adapter": self.name, "query": query, "context": context}

    def run_tool(self, name: str, arguments):
        return {"adapter": self.name, "tool": name, "arguments": dict(arguments)}

    def bind_runtime(self, **_kwargs) -> None:
        self.bind_calls += 1

    def update_config(self, **_kwargs) -> None:
        self.config_calls += 1

    def get_budget_snapshot(self):
        return {"adapter": self.name}

    def reset(self) -> None:
        self.reset_calls += 1

    def get_settings_schema(self):
        return {}

    def get_manifest(self):
        payload = {
            "adapter": self.name,
            "display_name": self.name.title(),
            "label": self.name.title(),
            "description": f"{self.name} adapter",
            "mode": "embedded",
            "supports_streaming": self._supports_streaming_flag,
            "supports_tool_calling": self._supports_tool_calling_flag,
        }
        if self._runtime_binding_key is not None:
            payload["runtime_binding_key"] = self._runtime_binding_key
        return payload

    def describe_adapter(self):
        return self.get_manifest()

    def is_native(self) -> bool:
        return True

    def validate_settings(self, settings):
        return {"validated": True, "settings": dict(settings)}

    def get_health(self):
        if self._health_payload:
            return dict(self._health_payload)
        return {
            "ok": True,
            "status": "ready",
            "details": {"adapter": self.name},
        }

    def healthcheck(self):
        return self.get_health()

    @property
    def fallback_agent(self):
        return self


def _definition(agent_id: str, adapter: str, **kwargs) -> AgentDefinition:
    return AgentDefinition(
        agent_id=agent_id,
        name=agent_id,
        adapter=adapter,
        capabilities=kwargs.pop("capabilities", CapabilityEnvelope()),
        **kwargs,
    )


def _register_stub_provider(
    registry: AdapterRegistry,
    name: str,
    *,
    runtime_binding_key: str | None = None,
    supports_streaming_flag: bool = False,
    supports_tool_calling_flag: bool = True,
    health_payload: dict[str, Any] | None = None,
) -> None:
    prototype = _ContractStub(
        name,
        runtime_binding_key=runtime_binding_key,
        supports_streaming_flag=supports_streaming_flag,
        supports_tool_calling_flag=supports_tool_calling_flag,
        health_payload=health_payload,
    )
    description = describe_adapter(prototype)
    payload = description.to_dict() if description is not None else {}
    registry.register(
        name,
        factory=lambda **_kwargs: _ContractStub(
            name,
            runtime_binding_key=runtime_binding_key,
            supports_streaming_flag=supports_streaming_flag,
            supports_tool_calling_flag=supports_tool_calling_flag,
            health_payload=health_payload,
        ),
        label=str(payload.get("label") or payload.get("display_name") or name.title()),
        mode=str(payload.get("mode") or "embedded"),
        description=str(payload.get("description") or ""),
        settings_schema=dict(payload.get("settings_schema") or {}),
        health_schema=dict(payload.get("health_schema") or {}),
        capability_discovery=dict(payload.get("capability_discovery") or {}),
        feature_flags=dict(payload.get("feature_flags") or {}),
        metadata=dict(payload.get("metadata") or {}),
    )


def test_agent_definition_exposes_adapter_reference_separately() -> None:
    definition = _definition(
        "agent.react.local",
        "react",
        description="Local React adapter",
        metadata={"owner": "tests"},
        adapter_profile="local",
        adapter_settings_ref="settings://agents/react/local",
    )

    assert definition.metadata == {"owner": "tests"}
    adapter_reference = definition.adapter_reference
    assert isinstance(adapter_reference, AgentAdapterReference)
    assert adapter_reference.to_dict() == {
        "adapter": "react",
        "profile": "local",
        "settings_ref": "settings://agents/react/local",
    }
    assert definition.to_dict()["adapter_reference"] == {
        "adapter": "react",
        "profile": "local",
        "settings_ref": "settings://agents/react/local",
    }
    assert definition.to_dict()["adapter_id"] == "react"
    assert (
        definition.to_dict()["capability_envelope"]
        == definition.to_dict()["capabilities"]
    )


def test_adapter_manifest_carries_phase1_metadata() -> None:
    adapter = _ContractStub(
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
        supports_tool_calling_flag=True,
    )
    manager = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
    )
    manager.register_agent(_definition("agent.react", "react"), adapter=adapter)

    manifest_payload = manager.list_adapter_manifests()["adapters"][0]
    assert manifest_payload["adapter_id"] == "react"
    assert manifest_payload["label"] == "React"
    assert manifest_payload["mode"] == "embedded"
    assert manifest_payload["metadata"]["runtime_binding_key"] == "shared.react"

    settings_schema = manager.get_adapter_settings_schema("react")
    assert settings_schema["adapter_id"] == "react"
    assert settings_schema["settings_schema"] == {}


def test_adapter_contract_helpers_normalize_optional_adapter_features() -> None:
    adapter = _ContractStub(
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
        supports_tool_calling_flag=True,
    )

    assert is_agent_adapter(adapter) is True
    assert isinstance(adapter, AgentAdapter)
    description = describe_adapter(adapter)
    assert description is not None
    assert description.to_dict() == {
        "adapter": "react",
        "display_name": "React",
        "label": "React",
        "description": "react adapter",
        "mode": "embedded",
        "supports_streaming": True,
        "supports_tool_calling": True,
        "runtime_binding_key": "shared.react",
        "metadata": {
            "display_name": "React",
            "runtime_binding_key": "shared.react",
            "supports_streaming": True,
            "supports_tool_calling": True,
        },
    }
    assert validate_settings(adapter, {"model": "gpt"}) == {
        "validated": True,
        "settings": {"model": "gpt"},
    }
    status = healthcheck(adapter)
    assert status is not None
    assert status.to_dict() == {
        "ok": True,
        "status": "ready",
        "details": {"adapter": "react"},
    }
    assert supports_streaming(adapter) is True
    assert supports_tool_calling(adapter) is True
    assert adapter_runtime_identity(adapter) == "runtime:shared.react"


def test_agent_manager_rejects_objects_outside_adapter_contract() -> None:
    manager = AgentManager(
        default_agent_id="agent.react", fallback_agent_id="agent.react"
    )

    with pytest.raises(TypeError, match="adapter contract"):
        manager.register_agent(
            _definition("agent.react", "react"), adapter=cast(Any, object())
        )


def test_agent_manager_deduplicates_runtime_binding_keys() -> None:
    manager = AgentManager(
        default_agent_id="agent.alpha", fallback_agent_id="agent.alpha"
    )
    alpha = _ContractStub("alpha", runtime_binding_key="shared.alpha")
    beta = _ContractStub("beta", runtime_binding_key="shared.alpha")
    manager.register_agent(_definition("agent.alpha", "alpha"), adapter=alpha)
    manager.register_agent(_definition("agent.beta", "beta"), adapter=beta)

    manager.bind_runtime(builder="demo")
    manager.update_config(enabled_tools=["read_file"])

    assert alpha.bind_calls == 1
    assert alpha.config_calls == 1
    assert beta.bind_calls == 0
    assert beta.config_calls == 0


def test_agent_manager_registers_agents_through_registry_without_direct_adapter() -> (
    None
):
    registry = AdapterRegistry()
    _register_stub_provider(
        registry,
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
    )
    manager = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
        adapter_registry=registry,
    )

    manager.register_agent(_definition("agent.react", "react"))

    active = manager.get_active_agent()
    assert active.respond("hello", {})["adapter"] == "react"
    assert manager.list_adapter_manifests()["adapters"][0]["adapter_id"] == "react"


def test_agent_attachment_store_persists_definitions_and_active_agent(tmp_path) -> None:
    store = AgentAttachmentStore(tmp_path)
    registry = AdapterRegistry()
    _register_stub_provider(
        registry,
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
    )
    manager = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
        adapter_registry=registry,
        attachment_store=store,
    )
    manager.register_agent(
        _definition(
            "agent.react",
            "react",
            adapter_profile="local",
            adapter_settings_ref="settings://agents/react/local",
        )
    )
    manager.switch_agent("agent.react")

    reloaded = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
        adapter_registry=registry,
        attachment_store=store,
    )
    loaded = reloaded.load_persisted_agents(restore_active=True)

    assert [item.agent_id for item in loaded] == ["agent.react"]
    assert reloaded.get_active_agent_id() == "agent.react"
    payload = reloaded.list_agents()["agents"][0]
    assert payload["adapter_reference"]["profile"] == "local"
    assert (
        payload["adapter_reference"]["settings_ref"] == "settings://agents/react/local"
    )


def test_load_persisted_agents_refreshes_seeded_builtin_metadata(tmp_path) -> None:
    store = AgentAttachmentStore(tmp_path)
    registry = AdapterRegistry()
    _register_stub_provider(
        registry,
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
    )
    _register_stub_provider(
        registry,
        "fallback",
        runtime_binding_key="shared.react",
    )
    manager = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.fallback",
        adapter_registry=registry,
        attachment_store=store,
    )
    manager.register_agent(
        AgentDefinition(
            agent_id="agent.react",
            name="React",
            adapter="react",
            description="Legacy React runtime agent",
        )
    )
    manager.register_agent(
        AgentDefinition(
            agent_id="agent.fallback",
            name="Fallback",
            adapter="fallback",
            description="Legacy fallback adapter",
        )
    )
    manager.switch_agent("agent.fallback")

    reloaded = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.fallback",
        adapter_registry=registry,
        attachment_store=store,
    )
    reloaded.load_persisted_agents(
        seed_definitions=[
            AgentDefinition(
                agent_id="agent.react",
                name="ReAct",
                adapter="react",
                description="Embedded ReAct runtime adapter",
            ),
            AgentDefinition(
                agent_id="agent.fallback",
                name="Fallback",
                adapter="fallback",
                description="Transparent fallback adapter backed by ReAct",
            ),
        ],
        restore_active=True,
    )

    payload = {item["agent_id"]: item for item in reloaded.list_agents()["agents"]}
    assert payload["agent.react"]["name"] == "ReAct"
    assert payload["agent.react"]["description"] == "Embedded ReAct runtime adapter"
    assert payload["agent.fallback"]["name"] == "Fallback"
    assert (
        payload["agent.fallback"]["description"]
        == "Transparent fallback adapter backed by ReAct"
    )
    assert reloaded.get_active_agent_id() == "agent.fallback"


def test_load_persisted_agents_skips_unusable_active_agent(tmp_path) -> None:
    store = AgentAttachmentStore(tmp_path)
    registry = AdapterRegistry()
    _register_stub_provider(
        registry,
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
    )
    _register_stub_provider(
        registry,
        "codex",
        health_payload={
            "ok": False,
            "status": "misconfigured",
            "connection_state": "misconfigured",
            "details": {"reason": "api_key is required"},
        },
    )
    store.save(
        definitions=[
            _definition("agent.react", "react"),
            _definition("agent.codex", "codex"),
        ],
        active_agent_id="agent.codex",
    )

    reloaded = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
        adapter_registry=registry,
        attachment_store=store,
    )
    reloaded.load_persisted_agents(restore_active=True)

    assert reloaded.get_active_agent_id() == "agent.react"
    persisted = store.load()
    assert persisted["active_agent_id"] == "agent.react"


def test_load_persisted_agents_skips_unknown_adapter_types_and_prunes_store(
    tmp_path,
) -> None:
    store = AgentAttachmentStore(tmp_path)
    registry = AdapterRegistry()
    _register_stub_provider(
        registry,
        "react",
        runtime_binding_key="shared.react",
        supports_streaming_flag=True,
    )
    manager = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
        adapter_registry=registry,
        attachment_store=store,
    )
    manager.register_agent(_definition("agent.react", "react"))
    store.save(
        definitions=[
            _definition("agent.react", "react"),
            _definition("agent.custom", "custom_external"),
        ],
        active_agent_id="agent.custom",
    )

    reloaded = AgentManager(
        default_agent_id="agent.react",
        fallback_agent_id="agent.react",
        adapter_registry=registry,
        attachment_store=store,
    )
    loaded = reloaded.load_persisted_agents(restore_active=True)

    assert [item.agent_id for item in loaded] == ["agent.react"]
    assert reloaded.get_active_agent_id() == "agent.react"
    persisted = store.load()
    assert persisted["active_agent_id"] == "agent.react"
    assert [row["agent_id"] for row in persisted["agents"]] == ["agent.react"]
