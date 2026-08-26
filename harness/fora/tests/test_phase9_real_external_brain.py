from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from agents import AgentDefinition
from agents.implementations.external.codex_adapter import CodexExternalAdapter
from agents.implementations.external.codex_protocol_service import (
    CodexExternalBrainService,
    CodexModelResponse,
)
from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime


client = TestClient(app)


class _ToolManagerStub:
    def __init__(self, tool_schemas: list[dict[str, object]]) -> None:
        self._tool_schemas = list(tool_schemas)

    def get_tool_schemas(self):
        return list(self._tool_schemas)

    def get_budget_snapshot(self):
        return {"remaining_usd": 5.0}

    def get_capability_matrix(self, **kwargs):
        return {
            "surface": kwargs.get("surface"),
            "tool_exposure": {"tool_count": len(self._tool_schemas)},
        }


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 9 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 9 User"},
    )
    assert signup.status_code == 200
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def test_phase9_codex_adapter_runs_multi_step_tool_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = CodexExternalBrainService()
    calls = {"count": 0}

    def fake_call_model(
        self,
        *,
        messages,
        tools,
        settings,
        headers,
        timeout_seconds,
    ):
        calls["count"] += 1
        prompt = messages[-1]["content"]
        assert settings["api_key"] == "phase9-test-key"
        if calls["count"] == 1:
            assert any(tool["name"] == "list_visions" for tool in tools)
            return CodexModelResponse(
                text="I should inspect JuLia's vision inventory first.",
                tool_calls=[{"name": "list_visions", "arguments": {"limit": 20}}],
                model_used="gpt-5.3-codex",
            )
        assert '"count": 2' in prompt
        return CodexModelResponse(
            text="There are 2 visions available.",
            model_used="gpt-5.3-codex",
        )

    monkeypatch.setattr(CodexExternalBrainService, "_call_model", fake_call_model)

    adapter = CodexExternalAdapter(
        protocol_service=service,
        settings={"api_key": "phase9-test-key"},
    )
    adapter.bind_runtime(
        tool_manager=_ToolManagerStub(
            [
                {
                    "name": "list_visions",
                    "description": "List visions",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "limit": {"type": "integer"},
                        },
                    },
                }
            ]
        ),
        tool_executor=lambda name, arguments: {
            "tool_name": name,
            "count": 2,
            "arguments": dict(arguments),
        },
    )

    output = adapter.respond(
        "How many visions are available right now?",
        {"project_id": "phase9"},
    )

    assert output.response == "There are 2 visions available."
    assert output.tags == ["codex", "external"]
    assert output.model_used == "gpt-5.3-codex"
    assert output.steps[0]["tool_calls"][0]["name"] == "list_visions"
    assert output.steps[0]["observations"][0]["result"]["count"] == 2


def test_phase9_codex_adapter_surfaces_capability_denials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = CodexExternalBrainService()
    calls = {"count": 0}

    def fake_call_model(
        self,
        *,
        messages,
        tools,
        settings,
        headers,
        timeout_seconds,
    ):
        calls["count"] += 1
        prompt = messages[-1]["content"]
        if calls["count"] == 1:
            assert any(tool["name"] == "spawn_agent" for tool in tools)
            return CodexModelResponse(
                text="I need a child agent for this task.",
                tool_calls=[
                    {
                        "name": "spawn_agent",
                        "arguments": {
                            "agent_id": "agent.child.phase9",
                            "adapter": "react",
                            "name": "Child Phase 9 Agent",
                        },
                    }
                ],
                model_used="gpt-5.3-codex",
            )
        assert "can_manage_agents" in prompt
        return CodexModelResponse(
            text=(
                "JuLia denied that request because this Codex agent does not have "
                "can_manage_agents."
            ),
            model_used="gpt-5.3-codex",
        )

    monkeypatch.setattr(CodexExternalBrainService, "_call_model", fake_call_model)

    adapter = CodexExternalAdapter(
        protocol_service=service,
        settings={"api_key": "phase9-test-key"},
    )
    adapter.bind_runtime(
        tool_manager=_ToolManagerStub(
            [
                {
                    "name": "spawn_agent",
                    "description": "Spawn a child agent",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "agent_id": {"type": "string"},
                            "adapter": {"type": "string"},
                            "name": {"type": "string"},
                        },
                    },
                }
            ]
        ),
        tool_executor=lambda _name, _arguments: (_ for _ in ()).throw(
            RuntimeError("Missing required capability: can_manage_agents")
        ),
    )

    output = adapter.respond(
        "Spawn a helper agent for this task.",
        {"project_id": "phase9"},
    )

    assert "can_manage_agents" in output.response
    assert output.steps[0]["tool_calls"][0]["name"] == "spawn_agent"
    assert output.steps[0]["observations"][0]["success"] is False
    assert "can_manage_agents" in output.steps[0]["observations"][0]["error"]


def test_phase9_api_switches_to_codex_for_multi_step_crud_workflow() -> None:
    headers, user_id = _auth_context("phase9-api")
    runtime = get_runtime()
    user_runtime = get_runtime(user_id=user_id)
    previous_active = runtime.agent_manager.get_active_agent_id()
    previous_user_active = user_runtime.agent_manager.get_active_agent_id()
    provider_backup = runtime.adapter_registry.get_provider("codex")
    user_provider_backup = user_runtime.adapter_registry.get_provider("codex")
    agent_id = f"agent.phase9.codex.{uuid.uuid4().hex[:8]}"
    project_id = ""
    project_runtime = None
    previous_project_active = None

    class _CrudProtocolService:
        def handle_request(
            self,
            method: str,
            url: str,
            payload: dict[str, object],
            request_headers: dict[str, str],
            timeout: float,
            *,
            settings: dict[str, object] | None = None,
        ) -> dict[str, object]:
            if url.endswith("/agent/health"):
                return {
                    "ok": True,
                    "status": "connected",
                    "details": {
                        "adapter": "codex",
                        "transport": "phase9-test",
                    },
                }
            if url.endswith("/agent/respond"):
                assert any(
                    item.get("name") == "save_view" for item in payload.get("tools", [])
                )
                assert any(
                    item.get("name") == "delete_saved_view"
                    for item in payload.get("tools", [])
                )
                return {
                    "thought": "I'll create a scratch saved view first.",
                    "tool_calls": [
                        {
                            "name": "save_view",
                            "arguments": {
                                "name": "Phase 9 Scratch View",
                                "description": "Created by the Codex phase 9 test",
                                "state": {
                                    "name": "Phase 9 Scratch View",
                                    "layout": {"split_ratio": 0.41},
                                    "panels": {"context": {"visible": False}},
                                },
                            },
                        }
                    ],
                    "model_used": "gpt-5.3-codex",
                }
            latest = payload["observations"][0]
            if latest["tool_name"] == "save_view":
                view_id = latest["result"]["view_id"]
                return {
                    "thought": "The scratch view exists, so I can clean it up now.",
                    "tool_calls": [
                        {
                            "name": "delete_saved_view",
                            "arguments": {"view_id": view_id},
                        }
                    ],
                    "model_used": "gpt-5.3-codex",
                }
            assert latest["tool_name"] == "delete_saved_view"
            return {
                "response": "I created and deleted the scratch view successfully.",
                "tags": ["codex", "external"],
                "model_used": "gpt-5.3-codex",
            }

    protocol_service = _CrudProtocolService()
    template = CodexExternalAdapter(
        protocol_service=protocol_service,
        settings={"api_key": "phase9-test-key"},
    )
    manifest = template.get_manifest().to_dict()

    def register_test_provider(target_runtime) -> None:
        target_runtime.adapter_registry.register(
            "codex",
            factory=lambda **kwargs: CodexExternalAdapter(
                protocol_service=protocol_service,
                **kwargs,
            ),
            label=str(manifest["label"]),
            mode=str(manifest["mode"]),
            description=str(manifest["description"]),
            settings_schema=dict(manifest["settings_schema"]),
            health_schema=dict(manifest["health_schema"]),
            capability_discovery=dict(manifest["capability_discovery"]),
            feature_flags=dict(manifest["feature_flags"]),
            metadata=dict(manifest["metadata"]),
        )

    register_test_provider(runtime)
    register_test_provider(user_runtime)

    try:
        adapters_response = client.get("/api/agent/adapters", headers=headers)
        assert adapters_response.status_code == 200
        adapters = {
            item["adapter_id"]: item for item in adapters_response.json()["adapters"]
        }
        assert adapters["codex"]["mode"] == "external"
        assert adapters["codex"]["metadata"]["native_implementation"] is True

        tools_response = client.get("/api/agent/tools", headers=headers)
        assert tools_response.status_code == 200
        tool_names = {item["name"] for item in tools_response.json()["tools"]}
        assert {"save_view", "delete_saved_view"}.issubset(tool_names)

        created_project = client.post(
            "/api/projects",
            headers=headers,
            json={"name": "Phase 9 Codex Project"},
        )
        assert created_project.status_code == 200, created_project.text
        project_id = str(created_project.json()["project"]["id"])
        assert project_id
        project_runtime = get_runtime(user_id=user_id, project_id=project_id)
        previous_project_active = project_runtime.agent_manager.get_active_agent_id()
        register_test_provider(project_runtime)

        created = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": agent_id,
                "adapter": "codex",
                "name": "Phase 9 Codex",
                "settings_ref": f"settings://agents/codex/{agent_id}",
                "adapter_settings": {"api_key": "phase9-test-key"},
            },
        )
        assert created.status_code == 200, created.text
        adapter_settings = {
            "settings_ref": f"settings://agents/codex/{agent_id}",
            "api_key": "phase9-test-key",
        }
        with user_runtime.agent_lock:
            user_runtime.agent_manager.register_agent(
                AgentDefinition(
                    agent_id=agent_id,
                    name="Phase 9 Codex",
                    adapter="codex",
                    settings_ref=str(adapter_settings["settings_ref"]),
                    adapter_reference={"metadata": {"settings": adapter_settings}},
                ),
                adapter=CodexExternalAdapter(
                    protocol_service=protocol_service,
                    settings=adapter_settings,
                ),
                persist=False,
            )
        with project_runtime.agent_lock:
            project_runtime.agent_manager.register_agent(
                AgentDefinition(
                    agent_id=agent_id,
                    name="Phase 9 Codex",
                    adapter="codex",
                    settings_ref=str(adapter_settings["settings_ref"]),
                    adapter_reference={"metadata": {"settings": adapter_settings}},
                ),
                adapter=CodexExternalAdapter(
                    protocol_service=protocol_service,
                    settings=adapter_settings,
                ),
                persist=False,
            )

        switched = client.post(
            "/api/agent/switch",
            headers=headers,
            json={"agent_id": agent_id},
        )
        assert switched.status_code == 200, switched.text
        assert switched.json()["active_agent_id"] == agent_id
        assert switched.json()["adapter"] == "codex"
        with user_runtime.agent_lock:
            user_runtime.agent_manager.switch_agent(agent_id, audit_actor="test")
        with project_runtime.agent_lock:
            project_runtime.agent_manager.switch_agent(agent_id, audit_actor="test")

        query = client.post(
            "/api/agent/query",
            headers=headers,
            json={
                "text": "Create then clean up a scratch saved view.",
                "context": {
                    "source": "phase9-test",
                    "continuation": {
                        "source": "forge_irb",
                        "action_id": "action.approve_tools",
                        "state_patch": {
                            "selected_tool_ids": [
                                "save_view",
                                "delete_saved_view",
                            ],
                        },
                    },
                },
                "project_id": project_id,
                "persist": False,
            },
        )
        assert query.status_code == 200, query.text
        payload = query.json()
        assert payload["response"] == "I created and deleted the scratch view successfully."
        assert payload["steps"][0]["tool_calls"][0]["name"] == "save_view"
        assert payload["steps"][1]["tool_calls"][0]["name"] == "delete_saved_view"
        saved_view_id = payload["steps"][0]["observations"][0]["result"]["view_id"]
        delete_observation = payload["steps"][1]["observations"][0]
        assert delete_observation["success"] is True, delete_observation
        assert delete_observation["result"]["view_id"] == saved_view_id
    finally:
        if previous_active:
            client.post(
                "/api/agent/switch",
                headers=headers,
                json={"agent_id": previous_active},
            )
        if previous_user_active:
            try:
                with user_runtime.agent_lock:
                    user_runtime.agent_manager.switch_agent(
                        previous_user_active,
                        audit_actor="test",
                    )
            except Exception:
                pass
        if project_runtime is not None and previous_project_active:
            try:
                with project_runtime.agent_lock:
                    project_runtime.agent_manager.switch_agent(
                        previous_project_active,
                        audit_actor="test",
                    )
            except Exception:
                pass
        client.delete(f"/api/agent/{agent_id}", headers=headers)
        try:
            with user_runtime.agent_lock:
                user_runtime.agent_manager.delete_agent(agent_id, audit_actor="test")
        except Exception:
            pass
        if project_runtime is not None:
            try:
                with project_runtime.agent_lock:
                    project_runtime.agent_manager.delete_agent(
                        agent_id,
                        audit_actor="test",
                    )
            except Exception:
                pass
        if project_id:
            client.delete(f"/api/projects/{project_id}", headers=headers)
        if provider_backup is not None:
            runtime.adapter_registry.register_provider(provider_backup)
        if user_provider_backup is not None:
            user_runtime.adapter_registry.register_provider(user_provider_backup)
