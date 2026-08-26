from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from agents import AgentContext, AgentDefinition, AgentManager, ReferenceExternalAdapter
from agents.runtime import AdapterRegistry
from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from system import CapabilityEnvelope


client = TestClient(app)


class _ToolManagerStub:
    def get_tool_schemas(self):
        return [
            {
                "name": "list_tools",
                "description": "List tools",
                "input_schema": {"type": "object", "properties": {}},
            }
        ]

    def get_capability_matrix(self, **kwargs):
        return {
            "surface": kwargs.get("surface"),
            "tool_exposure": {"tool_count": 1},
        }

    def get_budget_snapshot(self):
        return {"remaining_usd": 10.0}


class _ViewManagerStub:
    def capture_active_view_state(self, include_transient: bool = False):
        return {
            "persistent_state": {"layout": {"split_ratio": 0.5}},
            "include_transient": include_transient,
        }


class _ContextStoreStub:
    def list_saved_views(self, limit: int = 200):
        return [object(), object()]

    def list_file_records(self, limit: int = 200):
        return [object()]

    def list_vision_records(self, limit: int = 200):
        return [object(), object(), object()]


class _NonSharedExternalStub:
    created = 0

    def __init__(self, *, settings=None, **_kwargs):
        type(self).created += 1
        self.instance_id = type(self).created
        self._settings = dict(settings or {})

    def bind_runtime(self, **_kwargs):
        return None

    def update_config(self, **_kwargs):
        return None

    def respond(self, query: str, _context):
        return {"response": f"{self.instance_id}:{query}"}

    def run_tool(self, name: str, arguments):
        return {"tool": name, "arguments": dict(arguments)}

    def get_budget_snapshot(self):
        return {"instance_id": self.instance_id}

    def get_settings_schema(self):
        return {"type": "object", "properties": {"settings_ref": {"type": "string"}}}

    def get_manifest(self):
        return {
            "adapter": "external_stub",
            "label": "External Stub",
            "display_name": "External Stub",
            "mode": "external",
        }

    def is_native(self) -> bool:
        return True

    def get_health(self):
        return {
            "ok": True,
            "status": "connected",
            "details": {"instance_id": self.instance_id},
        }


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 4 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_phase4_reference_external_adapter_runs_http_tool_loop() -> None:
    calls: list[tuple[str, str, dict, dict[str, str]]] = []

    def transport(method: str, url: str, payload: dict, headers: dict, _timeout: float):
        calls.append((method, url, dict(payload), dict(headers)))
        if url.endswith("/agent/health"):
            return {
                "ok": True,
                "status": "ready",
                "details": {"runtime": "reference-brain"},
            }
        if url.endswith("/agent/respond"):
            return {
                "thought": "I need the JuLia tool inventory first.",
                "tool_calls": [{"name": "list_tools", "arguments": {}}],
            }
        if url.endswith("/agent/tool-call"):
            assert payload["observations"][0]["success"] is True
            assert payload["observations"][0]["result"]["count"] == 1
            return {
                "response": "There is 1 tool available.",
                "tags": ["external", "inventory"],
                "model_used": "reference-brain",
            }
        raise AssertionError(f"Unexpected transport call: {method} {url}")

    adapter = ReferenceExternalAdapter(
        settings={
            "engine_url": "http://external.example.test",
            "settings_ref": "settings://agents/reference_external/demo",
            "api_key": "secret-token",
        },
        transport=transport,
    )
    adapter.bind_runtime(
        tool_manager=_ToolManagerStub(),
        tool_executor=lambda name, arguments: {"tool": name, "count": 1, "arguments": arguments},
        view_manager=_ViewManagerStub(),
        context_store=_ContextStoreStub(),
    )

    manifest = adapter.get_manifest().to_dict()
    health = adapter.get_health().to_dict()
    output = adapter.respond(
        "How many tools do I have?",
        AgentContext.from_legacy(attached_visions_count=2),
    )

    assert manifest["adapter_id"] == "reference_external"
    assert manifest["mode"] == "external"
    assert manifest["feature_flags"]["requires_remote_runtime"] is True
    assert health["status"] == "connected"
    assert output.response == "There is 1 tool available."
    assert output.tags == ["external", "inventory"]
    assert output.steps[0]["tool_calls"][0]["name"] == "list_tools"
    assert output.steps[0]["observations"][0]["result"]["count"] == 1
    assert any(
        call[3].get("X-Julia-Settings-Ref")
        == "settings://agents/reference_external/demo"
        for call in calls
    )


def test_phase4_manager_does_not_share_non_shared_external_adapter_instances() -> None:
    registry = AdapterRegistry()
    registry.register(
        "external_stub",
        factory=lambda **kwargs: _NonSharedExternalStub(**kwargs),
        label="External Stub",
        mode="external",
        description="Non-shared external adapter",
    )
    manager = AgentManager(
        default_agent_id="agent.one",
        fallback_agent_id="agent.one",
        adapter_registry=registry,
    )

    manager.register_agent(
        AgentDefinition(
            agent_id="agent.one",
            name="One",
            adapter="external_stub",
            settings_ref="settings://agents/external_stub/one",
            capabilities=CapabilityEnvelope(),
        )
    )
    manager.register_agent(
        AgentDefinition(
            agent_id="agent.two",
            name="Two",
            adapter="external_stub",
            settings_ref="settings://agents/external_stub/two",
            capabilities=CapabilityEnvelope(),
        )
    )

    assert manager._runtime_adapters["agent.one"] is not manager._runtime_adapters["agent.two"]
    assert manager._runtime_adapters["agent.one"].instance_id == 1
    assert manager._runtime_adapters["agent.two"].instance_id == 2


def test_phase4_api_exposes_external_connector_routes_and_reference_adapter_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("phase4-external")
    runtime = get_runtime()
    agent_id = f"agent.reference.{uuid.uuid4().hex[:8]}"

    original_get_adapter_health = runtime.agent_manager.get_adapter_health

    def patched_get_adapter_health(
        adapter_name: str,
        *,
        adapter=None,
    ) -> dict[str, object]:
        if str(adapter_name).strip().lower() == "reference_external":
            return {
                "ok": True,
                "status": "connected",
                "connection_state": "connected",
                "details": {"adapter": "reference_external"},
            }
        return original_get_adapter_health(adapter_name, adapter=adapter)

    monkeypatch.setattr(runtime.agent_manager, "get_adapter_health", patched_get_adapter_health)

    previous_active_agent_id = runtime.agent_manager.get_active_agent_id()

    try:
        tools_response = client.get("/api/agent/tools", headers=headers)
        assert tools_response.status_code == 200
        tools_payload = tools_response.json()
        assert tools_payload["protocol"] == "julia.external.rest.v1"
        assert tools_payload["count"] >= 1
        tool_names = {tool["name"] for tool in tools_payload["tools"]}
        assert {
            "list_items_v2",
            "create_item",
            "update_item",
            "delete_item",
            "register_file",
            "update_file",
            "delete_file",
        }.issubset(tool_names)

        context_response = client.get(
            "/api/agent/context",
            headers=headers,
            params={"project_id": f"project-{uuid.uuid4().hex[:8]}"},
        )
        assert context_response.status_code == 200
        context_payload = context_response.json()
        assert context_payload["platform"]["authority"] == "JuLia"
        assert "capability_matrix" in context_payload
        assert "view_state" in context_payload

        health_response = client.get("/api/agent/health", headers=headers)
        assert health_response.status_code == 200
        health_payload = health_response.json()
        assert any(
            adapter["adapter_id"] == "reference_external"
            and adapter["mode"] == "external"
            for adapter in health_payload["adapters"]
        )

        created = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": agent_id,
                "adapter": "reference_external",
                "name": "Reference External",
                "adapter_settings": {
                    "engine_url": "http://external.example.test",
                    "settings_ref": f"settings://agents/reference_external/{agent_id}",
                },
            },
        )
        assert created.status_code == 200, created.text
        assert created.json()["agent"]["adapter"] == "reference_external"

        switched = client.post(
            "/api/agent/lifecycle/switch",
            headers=headers,
            json={"agent_id": agent_id},
        )
        assert switched.status_code == 200, switched.text
        assert switched.json()["active_agent_id"] == agent_id
        assert switched.json()["agent"]["adapter"] == "reference_external"

        pause = client.post(
            "/api/agent/lifecycle/pause",
            headers=headers,
            json={"agent_id": agent_id},
        )
        assert pause.status_code == 501
    finally:
        with runtime.agent_lock:
            if previous_active_agent_id:
                try:
                    runtime.agent_manager.switch_agent(previous_active_agent_id)
                except Exception:
                    pass
            if runtime.agent_manager.get_definition(agent_id) is not None:
                try:
                    runtime.agent_manager.delete_agent(agent_id)
                except Exception:
                    pass
