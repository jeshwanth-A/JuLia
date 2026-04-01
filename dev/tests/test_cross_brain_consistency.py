from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from agents.implementations.external.codex_adapter import CodexExternalAdapter
from agents.implementations.external.reference_adapter import ReferenceExternalAdapter
from dev.backend.main import app
from dev.backend.runtime import get_runtime


client = TestClient(app)


class _SavedViewWorkflowService:
    def __init__(self, *, adapter_name: str, model_used: str) -> None:
        self.adapter_name = adapter_name
        self.model_used = model_used
        self.latest_view_id = ""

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
        assert method in {"GET", "POST"}
        assert timeout >= 1
        if settings is not None:
            assert str(settings.get("settings_ref", "")).startswith("settings://agents/")
        assert "Accept" in request_headers

        if url.endswith("/agent/health"):
            return {
                "ok": True,
                "status": "connected",
                "details": {"adapter": self.adapter_name},
            }
        if url.endswith("/agent/respond"):
            return {
                "thought": "I'll create a scratch saved view first.",
                "tool_calls": [
                    {
                        "name": "save_view",
                        "arguments": {
                            "name": f"{self.adapter_name} scratch view",
                            "description": "Created during cross-brain consistency testing",
                            "state": {
                                "name": f"{self.adapter_name} scratch view",
                                "layout": {"split_ratio": 0.33},
                                "panels": {"context": {"visible": False}},
                            },
                        },
                    }
                ],
                "model_used": self.model_used,
            }

        observations = payload.get("observations", [])
        assert isinstance(observations, list)
        latest = observations[0]
        if latest["tool_name"] == "save_view":
            self.latest_view_id = str(latest["result"]["view_id"])
            return {
                "thought": "The saved view exists, so I'll delete it now.",
                "tool_calls": [
                    {
                        "name": "delete_saved_view",
                        "arguments": {"view_id": self.latest_view_id},
                    }
                ],
                "model_used": self.model_used,
            }

        assert latest["tool_name"] == "delete_saved_view"
        return {
            "response": "I created and deleted the scratch view successfully.",
            "tags": [self.adapter_name, "phase10"],
            "model_used": self.model_used,
        }


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 10 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _register_provider(
    *,
    adapter_id: str,
    template,
    factory,
) -> None:
    runtime = get_runtime()
    manifest = template.get_manifest().to_dict()
    runtime.adapter_registry.register(
        adapter_id,
        factory=factory,
        label=str(manifest["label"]),
        mode=str(manifest["mode"]),
        description=str(manifest["description"]),
        settings_schema=dict(manifest["settings_schema"]),
        health_schema=dict(manifest["health_schema"]),
        capability_discovery=dict(manifest["capability_discovery"]),
        feature_flags=dict(manifest["feature_flags"]),
        metadata=dict(manifest["metadata"]),
    )


def test_phase10_tool_discovery_is_brain_agnostic_across_registry_brains() -> None:
    headers = _auth_headers("phase10-discovery")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    previous_active = runtime.agent_manager.get_active_agent_id()
    project_id = f"phase10-cross-brain-{token}"

    ref_adapter_id = f"phase10.reference.{token}"
    codex_adapter_id = f"phase10.codex.{token}"
    ref_agent_id = f"agent.phase10.reference.{token}"
    codex_agent_id = f"agent.phase10.codex.{token}"

    ref_service = _SavedViewWorkflowService(
        adapter_name="reference_external",
        model_used="reference-brain",
    )
    codex_service = _SavedViewWorkflowService(
        adapter_name="codex",
        model_used="gpt-5.3-codex",
    )
    ref_template = ReferenceExternalAdapter(
        settings={
            "engine_url": "http://reference.example.test",
            "settings_ref": f"settings://agents/{ref_adapter_id}/default",
            "api_key": "phase10-reference-key",
        },
        transport=lambda method, url, payload, request_headers, timeout: ref_service.handle_request(
            method,
            url,
            payload,
            request_headers,
            timeout,
        ),
    )
    codex_template = CodexExternalAdapter(
        protocol_service=codex_service,
        settings={
            "settings_ref": f"settings://agents/{codex_adapter_id}/default",
            "api_key": "phase10-codex-key",
        },
    )
    _register_provider(
        adapter_id=ref_adapter_id,
        template=ref_template,
        factory=lambda **kwargs: ReferenceExternalAdapter(
            transport=lambda method, url, payload, request_headers, timeout: ref_service.handle_request(
                method,
                url,
                payload,
                request_headers,
                timeout,
            ),
            **kwargs,
        ),
    )
    _register_provider(
        adapter_id=codex_adapter_id,
        template=codex_template,
        factory=lambda **kwargs: CodexExternalAdapter(
            protocol_service=codex_service,
            **kwargs,
        ),
    )

    try:
        for agent_id, adapter_id, api_key in (
            (ref_agent_id, ref_adapter_id, "phase10-reference-key"),
            (codex_agent_id, codex_adapter_id, "phase10-codex-key"),
        ):
            created = client.post(
                "/api/agent/register",
                headers=headers,
                json={
                    "agent_id": agent_id,
                    "adapter": adapter_id,
                    "name": agent_id,
                    "settings_ref": f"settings://agents/{adapter_id}/{agent_id}",
                    "adapter_settings": {
                        "settings_ref": f"settings://agents/{adapter_id}/{agent_id}",
                        "api_key": api_key,
                        "engine_url": "http://reference.example.test",
                    },
                },
            )
            assert created.status_code == 200, created.text

        tool_sets: dict[str, set[str]] = {}
        for agent_id in ("agent.react", "agent.fallback", ref_agent_id, codex_agent_id):
            switched = client.post(
                "/api/agent/switch",
                headers=headers,
                json={"agent_id": agent_id},
            )
            assert switched.status_code == 200, switched.text

            response = client.get("/api/agent/tools", headers=headers)
            assert response.status_code == 200
            tool_sets[agent_id] = {
                tool["name"] for tool in response.json()["tools"]
            }

        baseline = tool_sets["agent.react"]
        assert {
            "spawn_agent",
            "register_tool",
            "register_file",
            "list_items",
            "create_item",
            "save_view",
            "create_vision",
        }.issubset(baseline)
        for agent_id, names in tool_sets.items():
            assert names == baseline, agent_id
    finally:
        if previous_active:
            try:
                client.post(
                    "/api/agent/switch",
                    headers=headers,
                    json={"agent_id": previous_active},
                )
            except Exception:
                pass
        for agent_id in (ref_agent_id, codex_agent_id):
            try:
                client.delete(f"/api/agent/{agent_id}", headers=headers)
            except Exception:
                pass
        runtime.adapter_registry.unregister(ref_adapter_id)
        runtime.adapter_registry.unregister(codex_adapter_id)


def test_phase10_reference_and_codex_share_the_same_saved_view_workflow_contract() -> None:
    headers = _auth_headers("phase10-workflow")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    previous_active = runtime.agent_manager.get_active_agent_id()
    project_id = f"phase10-cross-brain-{token}"

    ref_adapter_id = f"phase10.reference.workflow.{token}"
    codex_adapter_id = f"phase10.codex.workflow.{token}"
    ref_agent_id = f"agent.phase10.reference.workflow.{token}"
    codex_agent_id = f"agent.phase10.codex.workflow.{token}"

    ref_service = _SavedViewWorkflowService(
        adapter_name="reference_external",
        model_used="reference-brain",
    )
    codex_service = _SavedViewWorkflowService(
        adapter_name="codex",
        model_used="gpt-5.3-codex",
    )
    _register_provider(
        adapter_id=ref_adapter_id,
        template=ReferenceExternalAdapter(
            settings={
                "engine_url": "http://reference.example.test",
                "settings_ref": f"settings://agents/{ref_adapter_id}/default",
                "api_key": "phase10-reference-key",
            },
            transport=lambda method, url, payload, request_headers, timeout: ref_service.handle_request(
                method,
                url,
                payload,
                request_headers,
                timeout,
            ),
        ),
        factory=lambda **kwargs: ReferenceExternalAdapter(
            transport=lambda method, url, payload, request_headers, timeout: ref_service.handle_request(
                method,
                url,
                payload,
                request_headers,
                timeout,
            ),
            **kwargs,
        ),
    )
    _register_provider(
        adapter_id=codex_adapter_id,
        template=CodexExternalAdapter(
            protocol_service=codex_service,
            settings={
                "settings_ref": f"settings://agents/{codex_adapter_id}/default",
                "api_key": "phase10-codex-key",
            },
        ),
        factory=lambda **kwargs: CodexExternalAdapter(
            protocol_service=codex_service,
            **kwargs,
        ),
    )

    try:
        for agent_id, adapter_id, api_key in (
            (ref_agent_id, ref_adapter_id, "phase10-reference-key"),
            (codex_agent_id, codex_adapter_id, "phase10-codex-key"),
        ):
            created = client.post(
                "/api/agent/register",
                headers=headers,
                json={
                    "agent_id": agent_id,
                    "adapter": adapter_id,
                    "name": agent_id,
                    "settings_ref": f"settings://agents/{adapter_id}/{agent_id}",
                    "adapter_settings": {
                        "settings_ref": f"settings://agents/{adapter_id}/{agent_id}",
                        "api_key": api_key,
                        "engine_url": "http://reference.example.test",
                    },
                },
            )
            assert created.status_code == 200, created.text

        payloads: dict[str, dict[str, object]] = {}
        for agent_id in (ref_agent_id, codex_agent_id):
            switched = client.post(
                "/api/agent/switch",
                headers=headers,
                json={"agent_id": agent_id},
            )
            assert switched.status_code == 200, switched.text

            query = client.post(
                "/api/agent/query",
                headers=headers,
                json={
                    "text": "Create and delete a scratch saved view.",
                    "context": {"source": "phase10-cross-brain"},
                    "project_id": project_id,
                    "persist": False,
                },
            )
            assert query.status_code == 200, query.text
            payloads[agent_id] = query.json()

        ref_payload = payloads[ref_agent_id]
        codex_payload = payloads[codex_agent_id]

        assert ref_payload["response"] == codex_payload["response"]
        assert (
            ref_payload["response"]
            == "I created and deleted the scratch view successfully."
        )
        assert [
            [call["name"] for call in step["tool_calls"]]
            for step in ref_payload["steps"]
        ] == [
            [call["name"] for call in step["tool_calls"]]
            for step in codex_payload["steps"]
        ] == [["save_view"], ["delete_saved_view"]]
        assert ref_payload["steps"][1]["observations"][0]["result"]["deleted"] is True
        assert codex_payload["steps"][1]["observations"][0]["result"]["deleted"] is True
    finally:
        if previous_active:
            try:
                client.post(
                    "/api/agent/switch",
                    headers=headers,
                    json={"agent_id": previous_active},
                )
            except Exception:
                pass
        for agent_id in (ref_agent_id, codex_agent_id):
            try:
                client.delete(f"/api/agent/{agent_id}", headers=headers)
            except Exception:
                pass
        runtime.adapter_registry.unregister(ref_adapter_id)
        runtime.adapter_registry.unregister(codex_adapter_id)
