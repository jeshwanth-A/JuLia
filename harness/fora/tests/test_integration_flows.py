from __future__ import annotations

import json

import pytest

from harness.fora.backend.services import billing_service as billing_module
from harness.fora.backend.services.billing_service import BillingService
from agents.implementations.react.react_agent import AgentConfig, AgentContext, LLMResponse, ReactAgent
from system.packages.plugin_manager import PluginManager
from tools.runtime.tool_manager import ToolManager


@pytest.fixture(autouse=True)
def _reset_billing_state() -> None:
    billing_module._SUBSCRIPTIONS.clear()
    billing_module._PURCHASES.clear()
    billing_module._CHECKOUTS.clear()


def test_agent_responds_with_mocked_llm_roundtrip(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(ReactAgent, "_load_plugins", lambda self: None)
    monkeypatch.setattr(ReactAgent, "_configure_memory_from_registry", lambda self: None)
    monkeypatch.setattr(ReactAgent, "_configure_router_from_registry", lambda self: None)

    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    agent = ReactAgent(
        config=AgentConfig(
            tool_mode="text_parse",
            include_viewport=False,
            enabled_tools=["all"],
        ),
        tool_manager=manager,
    )
    monkeypatch.setattr(
        agent,
        "_call_llm_with_fallback",
        lambda **_kwargs: LLMResponse(text="Integration response", tool_calls=[]),
    )

    output = agent.respond("hello integration", AgentContext())

    assert output.response == "Integration response"
    assert output.model_used


def test_billing_service_subscription_and_plugin_purchase_flow() -> None:
    service = BillingService()

    started = service.start_subscription("user-1", "pro")
    assert started["status"] in {"active", "pending"}

    checkout = service.create_plugin_checkout(
        user_id="user-1",
        plugin_id="tool-x",
        plugin_name="Tool X",
        amount_cents=499,
    )
    assert checkout["plugin_id"] == "tool-x"
    assert checkout["status"] in {"completed", "pending"}

    cancelled = service.cancel_subscription("user-1")
    assert cancelled["status"] == "cancelled"


def test_plugin_manager_install_enable_load_disable_cycle(tmp_path) -> None:
    available = tmp_path / "available-plugin"
    available.mkdir()
    (available / "plugin.json").write_text(
        json.dumps(
            {
                "id": "cycle-safe",
                "name": "Cycle Safe",
                "version": "0.1.0",
                "description": "Lifecycle smoke plugin",
                "type": "preset",
            }
        ),
        encoding="utf-8",
    )

    manager = PluginManager(
        plugin_root=tmp_path / "installed",
        settings_path=tmp_path / "settings.json",
    )
    assert manager.install(available) is True
    manager.discover()

    manager.enable("cycle-safe")
    assert any(item.id == "cycle-safe" for item in manager.list_enabled())
    assert manager.load("cycle-safe") is True

    manager.disable("cycle-safe")
    assert all(item.id != "cycle-safe" for item in manager.list_enabled())

