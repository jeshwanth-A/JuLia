from __future__ import annotations

from collections import UserDict
import os
import uuid

from fastapi.testclient import TestClient

from agents import AgentContext, AgentDefinition, AgentManager, ReferenceExternalAdapter
from harness.fora.backend.main import app
from harness.fora.backend.services.personalization_service import PersonalizationService
from system import CapabilityEnvelope


client = TestClient(app)


def _auth_headers(prefix: str) -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 2 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


class _CaptureAdapter:
    def __init__(self) -> None:
        self.last_context = None

    def bind_runtime(self, **_kwargs) -> None:
        return None

    def update_config(self, **_kwargs) -> None:
        return None

    def respond(self, query: str, context):
        self.last_context = context
        return {"query": query, "personalization": getattr(context, "personalization", {})}

    def run_tool(self, name: str, arguments):
        return {"name": name, "arguments": dict(arguments)}

    def reset(self) -> None:
        return None

    def get_budget_snapshot(self):
        return {}

    def get_settings_schema(self):
        return {}

    def get_manifest(self):
        return {"adapter": "capture", "label": "Capture", "mode": "embedded"}

    def describe_adapter(self):
        return self.get_manifest()

    def is_native(self) -> bool:
        return True

    def get_health(self):
        return {"ok": True, "status": "ready", "details": {}}

    def healthcheck(self):
        return self.get_health()


def _definition(agent_id: str, adapter: str) -> AgentDefinition:
    return AgentDefinition(
        agent_id=agent_id,
        name=agent_id,
        adapter=adapter,
        capabilities=CapabilityEnvelope(),
    )


def test_phase2_personalization_service_merges_profiles_and_overrides() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    service.update_user_profile(
        user_id,
        {
            "communication": {"tone": "casual", "response_length": "verbose"},
            "validation": {"mode": "auto"},
            "brain_defaults": {"context_defaults": {"coding": "react"}},
        },
    )
    service.update_project_profile(
        user_id,
        project_id,
        {
            "planning_style": {"propose_plan_threshold": 5},
            "verification_flow": {"primary_method": "manual"},
            "model_defaults": {"coding": "reference_external"},
        },
    )

    payload = service.get_turn_injection_payload(
        user_id,
        project_id,
        context_type="coding",
        session_id="session-phase2",
        turn_id="turn-phase2",
        session_overrides={
            "response_length": "concise",
            "show_tool_usage": True,
        },
    )

    assert payload["turn_id"] == "turn-phase2"
    assert payload["session_id"] == "session-phase2"
    assert payload["collaboration_policy"]["tone"] == "casual"
    assert payload["collaboration_policy"]["response_length"] == "concise"
    assert payload["collaboration_policy"]["show_tool_usage"] is True
    assert payload["collaboration_policy"]["auto_run_validation"] is True
    assert payload["collaboration_policy"]["propose_plan_threshold"] == 5
    assert payload["collaboration_policy"]["active_brain_id"] == "reference_external"
    assert payload["merge_provenance"]["tone"] == "user_profile"
    assert payload["merge_provenance"]["response_length"] == "session_override"
    assert payload["merge_provenance"]["propose_plan_threshold"] == "project_profile"
    assert payload["merge_provenance"]["active_brain_id"] == "project_profile"


def test_phase2_personalization_labels_drive_effective_policy() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    service.update_user_profile(
        user_id,
        {
            "autonomy": {
                "level": "high",
                "propose_plan_for_multi_step": False,
            },
            "clarification": {
                "frequency": "high",
            },
        },
    )

    payload = service.get_turn_injection_payload(
        user_id,
        project_id,
        context_type="coding",
        session_id="session-policy-labels",
        turn_id="turn-policy-labels",
    )

    assert payload["collaboration_policy"]["propose_plan_threshold"] == 10
    assert payload["collaboration_policy"]["max_unsolicited_questions_per_turn"] == 3
    assert payload["collaboration_policy"]["prefer_infer_over_ask"] is False
    assert payload["merge_provenance"]["propose_plan_threshold"] == "user_profile"
    assert (
        payload["merge_provenance"]["max_unsolicited_questions_per_turn"]
        == "user_profile"
    )


def test_phase2_manager_injects_personalization_into_embedded_adapter_context() -> None:
    captured_calls: list[dict[str, object]] = []

    def resolve_payload(**kwargs):
        captured_calls.append(dict(kwargs))
        return {
            "schema_version": "turn_injection_payload_v1",
            "project_id": kwargs["project_id"],
            "user_id": kwargs["user_id"],
            "collaboration_policy": {"tone": "professional"},
        }

    manager = AgentManager(default_agent_id="agent.capture", fallback_agent_id="agent.capture")
    adapter = _CaptureAdapter()
    manager.register_agent(_definition("agent.capture", "capture"), adapter=adapter)
    manager.bind_runtime(personalization_resolver=resolve_payload)

    context = AgentContext.from_legacy(
        user_id="user-embedded",
        project_id="project-embedded",
        session_overrides={"response_length": "concise"},
    )
    result = manager.respond("phase2 embedded", context)

    assert result["personalization"]["project_id"] == "project-embedded"
    assert adapter.last_context is context
    assert context.personalization["collaboration_policy"]["tone"] == "professional"
    assert context.session_overrides["active_brain_id"] == "agent.capture"
    assert captured_calls[0]["session_overrides"]["response_length"] == "concise"


def test_phase2_turn_injection_accepts_mapping_like_session_overrides() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    payload = service.get_turn_injection_payload(
        user_id,
        project_id,
        session_overrides=UserDict(
            {
                "response_length": "concise",
                "show_tool_usage": True,
            }
        ),
    )

    assert payload["collaboration_policy"]["response_length"] == "concise"
    assert payload["collaboration_policy"]["show_tool_usage"] is True


def test_phase2_manager_injects_personalization_into_external_adapter_payload() -> None:
    requests: list[dict[str, object]] = []

    def transport(method: str, url: str, payload: dict, headers: dict, timeout: float):
        requests.append(
            {
                "method": method,
                "url": url,
                "payload": dict(payload),
                "headers": dict(headers),
                "timeout": timeout,
            }
        )
        return {"response": "external-ok", "tool_calls": []}

    def resolve_payload(**kwargs):
        return {
            "schema_version": "turn_injection_payload_v1",
            "project_id": kwargs["project_id"],
            "user_id": kwargs["user_id"],
            "collaboration_policy": {"active_brain_id": kwargs["session_overrides"]["active_brain_id"]},
        }

    manager = AgentManager(
        default_agent_id="agent.external",
        fallback_agent_id="agent.external",
    )
    adapter = ReferenceExternalAdapter(
        settings={"engine_url": "http://example.test"},
        transport=transport,
    )
    manager.register_agent(
        _definition("agent.external", "reference_external"),
        adapter=adapter,
    )
    manager.bind_runtime(personalization_resolver=resolve_payload)

    output = manager.respond(
        "phase2 external",
        AgentContext.from_legacy(
            user_id="user-external",
            project_id="project-external",
        ),
    )

    assert output.response == "external-ok"
    assert requests
    respond_request = next(
        request for request in requests if str(request["url"]).endswith("/agent/respond")
    )
    turn_context = respond_request["payload"]["context"]
    assert turn_context["personalization"]["project_id"] == "project-external"
    assert (
        turn_context["personalization"]["collaboration_policy"]["active_brain_id"]
        == "agent.external"
    )


def test_phase2_manager_ignores_restored_bound_respond_override() -> None:
    manager = AgentManager(default_agent_id="agent.capture", fallback_agent_id="agent.capture")
    adapter = _CaptureAdapter()
    manager.register_agent(_definition("agent.capture", "capture"), adapter=adapter)
    manager.bind_runtime(
        personalization_resolver=lambda **kwargs: {
            "schema_version": "turn_injection_payload_v1",
            "project_id": kwargs["project_id"],
            "user_id": kwargs["user_id"],
            "collaboration_policy": {},
        }
    )

    # Simulate pytest monkeypatch restoring a bound method onto the instance.
    manager.respond = manager.respond  # type: ignore[method-assign]

    output = manager.respond(
        "phase2 restored override",
        AgentContext.from_legacy(
            user_id="user-restored",
            project_id="project-restored",
        ),
    )

    assert output["query"] == "phase2 restored override"
    assert adapter.last_context.personalization["project_id"] == "project-restored"


def test_phase2_preferences_routes_mask_backend_only_fields_and_preview_effective_payload() -> None:
    headers = _auth_headers("phase2-preferences")
    project_id = f"phase2-project-{uuid.uuid4().hex[:8]}"

    user_update = client.patch(
        "/api/preferences/user",
        headers=headers,
        json={
            "changes": {
                "communication": {"tone": "casual"},
                "brain_defaults": {
                    "context_defaults": {"coding": "react"},
                    "adapter_overrides": {"react": {"api_key": "secret-token"}},
                },
            }
        },
    )
    assert user_update.status_code == 200, user_update.text
    user_payload = user_update.json()
    assert user_payload["backend_only_fields"] == ["brain_defaults.adapter_overrides"]
    assert "adapter_overrides" not in user_payload["profile"]["brain_defaults"]
    assert user_payload["profile"]["communication"]["tone"] == "casual"

    project_update = client.patch(
        f"/api/preferences/projects/{project_id}",
        headers=headers,
        json={
            "changes": {
                "planning_style": {"propose_plan_threshold": 6},
                "model_defaults": {"coding": "reference_external"},
            }
        },
    )
    assert project_update.status_code == 200, project_update.text
    assert (
        project_update.json()["profile"]["planning_style"]["propose_plan_threshold"]
        == 6
    )

    preview = client.post(
        "/api/preferences/turn-payload",
        headers=headers,
        json={
            "project_id": project_id,
            "context_type": "coding",
            "session_overrides": {"response_length": "concise"},
        },
    )
    assert preview.status_code == 200, preview.text
    preview_payload = preview.json()
    assert preview_payload["collaboration_policy"]["response_length"] == "concise"
    assert preview_payload["collaboration_policy"]["active_brain_id"] == "reference_external"
    assert preview_payload["merge_provenance"]["active_brain_id"] == "project_profile"

    context_response = client.get(
        "/api/agent/context",
        headers=headers,
        params={"project_id": project_id, "context_type": "coding"},
    )
    assert context_response.status_code == 200, context_response.text
    context_payload = context_response.json()
    assert "personalization" in context_payload
    assert (
        context_payload["personalization"]["collaboration_policy"]["active_brain_id"]
        == context_payload["active_agent_id"]
    )
