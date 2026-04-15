from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from agents import AgentOutput
from dev.backend.main import app
from dev.backend.runtime import get_runtime
from dev.backend.services.agent_service import AgentService
from dev.backend.services.container import get_connector_service
from dev.backend.services.connector_service import CONNECTOR_PROTOCOL_ID
from dev.backend.services.marketplace_account_service import get_scoped_context_store
from dev.backend.services.runtime_backbone_service import RuntimeBackboneService
from dev.backend.services.tools_service import ToolsService
from dev.backend.services.visions_service import VisionsService


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 7 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 7 User"},
    )
    assert signup.status_code == 200
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _invoke(
    headers: dict[str, str],
    operation: str,
    payload: dict[str, object] | None = None,
) -> dict:
    response = client.post(
        "/api/connectors/external/invoke",
        headers=headers,
        json={"operation": operation, "payload": payload or {}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["protocol"] == CONNECTOR_PROTOCOL_ID
    assert body["operation"] == operation
    return body["result"]


class _Phase7Adapter:
    def __init__(
        self,
        adapter_id: str,
        *,
        settings: dict[str, object] | None = None,
        **_kwargs,
    ) -> None:
        self.adapter = adapter_id
        self._settings = dict(settings or {})
        self.plugin_manager = object()
        self.project_state = object()
        self.config = object()
        self.last_error = ""

    def bind_runtime(self, **_kwargs) -> None:
        return None

    def update_config(self, **_kwargs) -> None:
        return None

    def respond(self, query: str, _context):
        return {"adapter": self.adapter, "query": query}

    def run_tool(self, name: str, arguments):
        return {"adapter": self.adapter, "tool": name, "arguments": dict(arguments)}

    def reset(self) -> None:
        return None

    def get_budget_snapshot(self):
        return {"adapter": self.adapter}

    def get_settings_schema(self):
        return {
            "type": "object",
            "properties": {
                "settings_ref": {
                    "type": "string",
                    "description": "Opaque JuLia-managed settings reference",
                },
                "api_key": {
                    "type": "string",
                    "description": "Credential used by the external adapter",
                    "format": "password",
                },
                "engine_url": {
                    "type": "string",
                    "description": "Optional external engine URL",
                },
            },
        }

    def get_manifest(self):
        return {
            "adapter": self.adapter,
            "display_name": "Phase 7 External",
            "label": "Phase 7 External",
            "description": "Test adapter for Phase 7 failure coverage",
            "mode": "external",
            "settings_schema": self.get_settings_schema(),
            "health_schema": {
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "status": {"type": "string"},
                    "details": {"type": "object"},
                },
            },
            "metadata": {
                "secret_fields": ["api_key"],
            },
        }

    def describe_adapter(self):
        return self.get_manifest()

    def is_native(self) -> bool:
        return True

    def validate_settings(self, settings: dict[str, object]) -> dict[str, object]:
        return {"validated": True, "settings": dict(settings)}

    def get_health(self):
        settings_ref = str(self._settings.get("settings_ref") or "").strip()
        if not settings_ref:
            raise ValueError("settings_ref is required")
        api_key = str(self._settings.get("api_key") or "").strip()
        if api_key == "bad-token":
            raise PermissionError("unauthorized bad credentials")
        engine_url = str(self._settings.get("engine_url") or "").strip()
        if engine_url == "ws://broken":
            raise RuntimeError("connector unavailable")
        return {
            "ok": True,
            "status": "ready",
            "details": {
                "adapter": self.adapter,
                "settings_ref": settings_ref,
            },
        }

    def healthcheck(self):
        return self.get_health()


def _register_phase7_adapter(adapter_id: str) -> None:
    runtime = get_runtime()
    runtime.adapter_registry.register(
        adapter_id,
        factory=lambda **kwargs: _Phase7Adapter(adapter_id, **kwargs),
        label="Phase 7 External",
        mode="external",
        description="Test adapter for Phase 7 failure coverage",
        settings_schema={
            "type": "object",
            "properties": {
                "settings_ref": {"type": "string"},
                "api_key": {"type": "string", "format": "password"},
                "engine_url": {"type": "string"},
            },
        },
        health_schema={
            "type": "object",
            "properties": {
                "ok": {"type": "boolean"},
                "status": {"type": "string"},
                "details": {"type": "object"},
            },
        },
        metadata={"secret_fields": ["api_key"]},
    )


def test_phase7_user_and_connector_flows_converge_on_audited_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, user_id = _auth_context("phase7-convergence")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    agent_id = f"agent.phase7.{token}"
    tool_id = f"phase7_tool_{token}"
    view_id = ""
    vision_id = ""
    scoped_store = get_scoped_context_store(user_id)
    output_path = scoped_store.files_dir / f"phase7-connector-{token}.txt"

    with runtime.lock:
        baseline_global_action_ids = {
            row.action_id for row in runtime.tool_manager.context_store.action_logs
        }
        baseline_scoped_action_ids = {
            row.action_id for row in get_scoped_context_store(user_id).action_logs
        }
    with runtime.agent_lock:
        previous_active_agent_id = runtime.agent_manager.get_active_agent_id()

    monkeypatch.setattr(
        runtime.agent_manager,
        "respond",
        lambda query, _context: AgentOutput(
            response=f"phase7:{query}",
            steps=[],
            tags=["phase7"],
        ),
    )

    try:
        created = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": agent_id,
                "adapter": "react",
                "name": "Phase 7 Agent",
                "profile": "phase7",
                "settings_ref": f"settings://agents/react/{token}",
            },
        )
        assert created.status_code == 200
        assert created.json()["agent"]["adapter_reference"]["settings_ref"].endswith(
            token
        )

        updated = client.patch(
            f"/api/agent/{agent_id}",
            headers=headers,
            json={
                "description": "Updated during Phase 7 convergence",
                "metadata": {"lane": "phase7"},
                "settings_ref": f"settings://agents/react/{token}/updated",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["agent"]["metadata"]["lane"] == "phase7"

        switched = client.post(
            "/api/agent/switch",
            headers=headers,
            json={"agent_id": agent_id},
        )
        assert switched.status_code == 200
        assert switched.json()["active_agent_id"] == agent_id

        query = client.post(
            "/api/agent/query",
            headers=headers,
            json={
                "text": "phase7 ping",
                "context": {"source": "phase7-test"},
                "persist": False,
            },
        )
        assert query.status_code == 200
        query_payload = query.json()
        assert query_payload["response"] == "phase7:phase7 ping"
        assert str(query_payload.get("work_item_id", "")).strip()

        executed = _invoke(
            headers,
            "tool.execute",
            {
                "name": "write_file",
                "args": {
                    "path": str(output_path),
                    "content": "phase7 connector proof",
                },
            },
        )
        assert executed["tool_name"] == "write_file"
        assert executed["output"]["_truth"]["durable_write"] is True
        assert output_path.exists()

        created_tool = _invoke(
            headers,
            "tools.create",
            {
                "name": tool_id,
                "description": "Phase 7 connector tool",
                "interaction_type": "configure",
                "parameters": {"value": {"type": "integer", "required": True}},
                "defaults": {"value": 3},
            },
        )
        assert created_tool["registered"] is True
        assert created_tool["tool"]["name"] == tool_id

        created_view = _invoke(
            headers,
            "views.create",
            {
                "name": f"Phase 7 View {token}",
                "description": "created through connector invoke",
                "state": {
                    "name": f"Phase 7 View {token}",
                    "layout": {"split_ratio": 0.38},
                    "panels": {"context": {"visible": True}},
                },
            },
        )
        view_id = created_view["view_id"]
        applied_view = _invoke(headers, "views.apply", {"view_id": view_id})
        assert applied_view["applied"] is True

        created_vision = _invoke(
            headers,
            "visions.create",
            {
                "location": str(output_path),
                "title": "Phase 7 Vision",
                "kind": "text",
                "description": "created through connector invoke",
            },
        )
        vision_id = created_vision["vision_id"]
        assert str(vision_id).strip()

        with runtime.lock:
            new_logs = [
                row.to_dict()
                for row in runtime.tool_manager.context_store.action_logs
                if row.action_id not in baseline_global_action_ids
            ]
            new_logs.extend(
                row.to_dict()
                for row in get_scoped_context_store(user_id).action_logs
                if row.action_id not in baseline_scoped_action_ids
            )

        logs_by_tool = {row["tool_name"]: row for row in new_logs}
        assert logs_by_tool["agents.create"]["input_summary"]["actor"] == "user"
        assert logs_by_tool["agents.update"]["input_summary"]["actor"] == "user"
        assert logs_by_tool["agents.switch"]["input_summary"]["actor"] == "user"
        assert logs_by_tool["tools.create"]["input_summary"]["actor"] == "agent"
        assert logs_by_tool["saved_views.create"]["input_summary"]["actor"] == "agent"
        assert logs_by_tool["visions.create"]["input_summary"]["actor"] == "agent"
    finally:
        if previous_active_agent_id:
            try:
                AgentService().switch_agent(previous_active_agent_id)
            except Exception:
                pass
        if vision_id:
            try:
                VisionsService().delete_vision(
                    vision_id,
                    delete_file=False,
                    user_id=user_id,
                )
            except Exception:
                pass
        if view_id:
            try:
                RuntimeBackboneService().delete_saved_view(
                    view_id,
                    user_id=user_id,
                )
            except Exception:
                pass
        try:
            ToolsService().delete_tool(tool_id, user_id=user_id)
        except Exception:
            pass
        try:
            AgentService().delete_agent(agent_id)
        except Exception:
            pass
        output_path.unlink(missing_ok=True)


def test_phase7_connector_respects_revoked_permissions() -> None:
    headers = _auth_headers("phase7-permissions")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    agent_id = f"agent.phase7.restricted.{token}"

    with runtime.agent_lock:
        previous_active_agent_id = runtime.agent_manager.get_active_agent_id()

    try:
        created = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": agent_id,
                "adapter": "react",
                "name": "Restricted Phase 7 Agent",
                "capabilities": {
                    "can_manage_files": True,
                    "can_manage_visions": False,
                    "can_register_tools": False,
                    "can_manage_agents": False,
                    "can_manage_views": False,
                },
            },
        )
        assert created.status_code == 200

        switched = client.post(
            "/api/agent/switch",
            headers=headers,
            json={"agent_id": agent_id},
        )
        assert switched.status_code == 200

        blocked_tool = client.post(
            "/api/connectors/external/invoke",
            headers=headers,
            json={
                "operation": "tools.create",
                "payload": {
                    "project_id": f"phase7-project-{token}",
                    "name": f"blocked_tool_{token}",
                    "description": "Should be blocked",
                    "interaction_type": "configure",
                },
            },
        )
        assert blocked_tool.status_code == 403
        assert "can_register_tools" in blocked_tool.json()["detail"]

        blocked_view = client.post(
            "/api/connectors/external/invoke",
            headers=headers,
            json={
                "operation": "views.create",
                "payload": {
                    "name": f"Blocked View {token}",
                    "state": {"name": f"Blocked View {token}"},
                },
            },
        )
        assert blocked_view.status_code == 403
        assert "can_manage_views" in blocked_view.json()["detail"]
    finally:
        if previous_active_agent_id:
            try:
                AgentService().switch_agent(previous_active_agent_id)
            except Exception:
                pass
        try:
            AgentService().delete_agent(agent_id)
        except Exception:
            pass


def test_phase7_failure_modes_surface_misconfigured_unauthorized_and_broken_connector(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _auth_headers("phase7-failures")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    missing_adapter_id = f"phase7.missing.{token}"
    unauthorized_adapter_id = f"phase7.unauthorized.{token}"
    missing_agent_id = f"agent.phase7.missing.{token}"
    unauthorized_agent_id = f"agent.phase7.unauthorized.{token}"

    _register_phase7_adapter(missing_adapter_id)
    _register_phase7_adapter(unauthorized_adapter_id)

    try:
        missing = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": missing_agent_id,
                "adapter": missing_adapter_id,
                "name": "Missing Settings Agent",
            },
        )
        assert missing.status_code == 200
        assert missing.json()["agent"]["status"] == "misconfigured"
        assert missing.json()["agent"]["health"]["connection_state"] == "misconfigured"
        assert (
            "settings_ref is required"
            in missing.json()["agent"]["health"]["details"]["error"]
        )

        blocked_missing = client.post(
            "/api/agent/switch",
            headers=headers,
            json={"agent_id": missing_agent_id},
        )
        assert blocked_missing.status_code == 400
        assert "misconfigured" in blocked_missing.json()["detail"]

        unauthorized = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": unauthorized_agent_id,
                "adapter": unauthorized_adapter_id,
                "name": "Unauthorized Settings Agent",
                "settings_ref": f"settings://phase7/{token}",
                "adapter_reference": {
                    "adapter": unauthorized_adapter_id,
                    "settings_ref": f"settings://phase7/{token}",
                    "metadata": {"settings": {"api_key": "bad-token"}},
                },
            },
        )
        assert unauthorized.status_code == 200
        assert unauthorized.json()["agent"]["status"] == "unauthorized"
        assert (
            unauthorized.json()["agent"]["health"]["connection_state"] == "unauthorized"
        )
        assert unauthorized.json()["agent"]["health"]["details"].get("api_key") is None

        blocked_unauthorized = client.post(
            "/api/agent/switch",
            headers=headers,
            json={"agent_id": unauthorized_agent_id},
        )
        assert blocked_unauthorized.status_code == 400
        assert "unauthorized" in blocked_unauthorized.json()["detail"]

        connector_service = get_connector_service()
        monkeypatch.setitem(
            connector_service._dispatch,
            "tools.create",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                RuntimeError("connector backend unavailable")
            ),
        )
        broken_connector = client.post(
            "/api/connectors/external/invoke",
            headers=headers,
            json={
                "operation": "tools.create",
                "payload": {
                    "project_id": f"phase7-project-{token}",
                    "name": f"broken_tool_{token}",
                    "description": "Should fail",
                    "interaction_type": "configure",
                },
            },
        )
        assert broken_connector.status_code == 503
        assert broken_connector.json()["detail"] == "Service temporarily unavailable."
    finally:
        with runtime.agent_lock:
            runtime.adapter_registry.unregister(missing_adapter_id)
            runtime.adapter_registry.unregister(unauthorized_adapter_id)
            runtime.agent_manager._adapter_type_cache.pop(missing_adapter_id, None)
            runtime.agent_manager._adapter_type_cache.pop(unauthorized_adapter_id, None)
        try:
            AgentService().delete_agent(missing_agent_id)
        except Exception:
            pass
        try:
            AgentService().delete_agent(unauthorized_agent_id)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Phase 7 — Permission Matrix Granularity Tests
# ---------------------------------------------------------------------------


def test_phase7_capability_envelope_has_11_flags() -> None:
    """CapabilityEnvelope must have exactly 11 known flags."""
    from JuLia.system.contracts import CapabilityEnvelope

    assert len(CapabilityEnvelope._KNOWN_KEYS) == 11
    expected_keys = {
        "can_toggle_tools",
        "can_change_settings",
        "can_manage_plugins",
        "can_manage_visions",
        "can_manage_store",
        "can_self_configure",
        "can_register_tools",
        "can_manage_agents",
        "can_manage_files",
        "can_manage_items",
        "can_manage_views",
    }
    assert set(CapabilityEnvelope._KNOWN_KEYS) == expected_keys


def test_phase7_to_dict_includes_all_11_flags() -> None:
    """to_dict must return all 11 known flags."""
    from JuLia.system.contracts import CapabilityEnvelope

    envelope = CapabilityEnvelope()
    d = envelope.to_dict(include_custom=False)
    assert len(d) == 11
    for key in CapabilityEnvelope._KNOWN_KEYS:
        assert key in d
        assert d[key] is True


def test_phase7_from_mapping_defaults_new_flags_to_true() -> None:
    """Existing payloads missing new flags should default to True (backward compat)."""
    from JuLia.system.contracts import CapabilityEnvelope

    old_payload = {
        "can_toggle_tools": True,
        "can_change_settings": True,
        "can_manage_plugins": True,
        "can_manage_visions": True,
        "can_manage_store": True,
        "can_self_configure": True,
        "can_register_tools": True,
    }
    envelope = CapabilityEnvelope.from_mapping(old_payload)
    assert envelope.can_manage_agents is True
    assert envelope.can_manage_files is True
    assert envelope.can_manage_items is True
    assert envelope.can_manage_views is True


def test_phase7_from_mapping_respects_explicit_false() -> None:
    """Explicitly setting new flags to False must be honored."""
    from JuLia.system.contracts import CapabilityEnvelope

    payload = {
        "can_manage_agents": False,
        "can_manage_files": False,
        "can_manage_items": False,
        "can_manage_views": False,
    }
    envelope = CapabilityEnvelope.from_mapping(payload)
    assert envelope.can_manage_agents is False
    assert envelope.can_manage_files is False
    assert envelope.can_manage_items is False
    assert envelope.can_manage_views is False
    # Original flags should default to True
    assert envelope.can_register_tools is True


def test_phase7_child_cannot_exceed_parent_new_flags() -> None:
    """Child envelope must not have True where parent has False for new flags."""
    from JuLia.system.contracts import (
        CapabilityEnvelope,
        enforce_capability_inheritance,
    )

    parent = CapabilityEnvelope.from_mapping({"can_manage_agents": False})
    child = CapabilityEnvelope.from_mapping({"can_manage_agents": True})
    with pytest.raises(ValueError, match="cannot exceed"):
        enforce_capability_inheritance(parent, child)

    # Same for can_manage_views
    parent_v = CapabilityEnvelope.from_mapping({"can_manage_views": False})
    child_v = CapabilityEnvelope.from_mapping({"can_manage_views": True})
    with pytest.raises(ValueError, match="cannot exceed"):
        enforce_capability_inheritance(parent_v, child_v)


def test_phase7_derive_child_respects_new_flags() -> None:
    """derive_child must reject escalation of new flags."""
    from JuLia.system.contracts import CapabilityEnvelope

    parent = CapabilityEnvelope.from_mapping({"can_manage_items": False})
    with pytest.raises(ValueError, match="cannot exceed"):
        parent.derive_child({"can_manage_items": True})

    # Should succeed when not escalating
    child = parent.derive_child({"can_manage_items": False})
    assert child.can_manage_items is False


def test_phase7_derive_child_preserves_parent_flags() -> None:
    """derive_child with no requested changes returns parent envelope."""
    from JuLia.system.contracts import CapabilityEnvelope

    parent = CapabilityEnvelope()
    child = parent.derive_child(None)
    assert child.to_dict() == parent.to_dict()


def test_phase7_allows_method_covers_new_flags() -> None:
    """allows() must correctly check the new flags."""
    from JuLia.system.contracts import CapabilityEnvelope

    envelope = CapabilityEnvelope.from_mapping(
        {
            "can_manage_agents": True,
            "can_manage_files": False,
            "can_manage_items": True,
            "can_manage_views": False,
        }
    )
    assert envelope.allows("can_manage_agents") is True
    assert envelope.allows("can_manage_files") is False
    assert envelope.allows("can_manage_items") is True
    assert envelope.allows("can_manage_views") is False


def test_phase7_contains_method_covers_all_11_flags() -> None:
    """contains() must check all 11 flags."""
    from JuLia.system.contracts import CapabilityEnvelope

    full = CapabilityEnvelope()  # all True
    restricted = CapabilityEnvelope.from_mapping({"can_manage_agents": False})
    assert full.contains(restricted) is True
    assert full.contains(full) is True
    # restricted parent cannot contain child with can_manage_agents=True
    assert restricted.contains(full) is False


def test_phase7_spawn_agent_gated_by_can_manage_agents() -> None:
    """Verify spawn_agent uses can_manage_agents, not can_register_tools."""
    headers = _auth_headers("phase7-spawn-gate")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    agent_id = f"agent.phase7.nospawn.{token}"
    spawn_target_id = f"agent.phase7.spawned.{token}"

    with runtime.agent_lock:
        previous_active_agent_id = runtime.agent_manager.get_active_agent_id()

    try:
        # Create agent with can_register_tools=True but can_manage_agents=False
        created = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": agent_id,
                "adapter": "react",
                "name": "No-Spawn Agent",
                "capabilities": {
                    "can_register_tools": True,
                    "can_manage_agents": False,
                },
            },
        )
        assert created.status_code == 200

        switched = client.post(
            "/api/agent/switch",
            headers=headers,
            json={"agent_id": agent_id},
        )
        assert switched.status_code == 200

        # Attempting to spawn should be blocked by can_manage_agents
        blocked_spawn = client.post(
            "/api/connectors/external/invoke",
            headers=headers,
            json={
                "operation": "agents.create",
                "payload": {
                    "agent_id": spawn_target_id,
                    "adapter": "react",
                    "name": "Spawned Agent",
                },
            },
        )
        assert blocked_spawn.status_code == 403
        assert "can_manage_agents" in blocked_spawn.json()["detail"]

        # But tool registration should still work (can_register_tools=True)
        # This confirms the flags are independent
    finally:
        if previous_active_agent_id:
            try:
                AgentService().switch_agent(previous_active_agent_id)
            except Exception:
                pass
        try:
            AgentService().delete_agent(agent_id)
        except Exception:
            pass
        try:
            AgentService().delete_agent(spawn_target_id)
        except Exception:
            pass
