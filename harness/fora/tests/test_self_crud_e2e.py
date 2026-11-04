from __future__ import annotations

import json
from pathlib import Path
import uuid

import pytest
from fastapi.testclient import TestClient

from agents import AgentDefinition, AgentManager
from agents.implementations.external.codex_adapter import CodexExternalAdapter
from harness.fora.backend.main import app
from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.tools_service import ToolsService
from system import CapabilityEnvelope
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


client = TestClient(app)


class _AdapterStub:
    def __init__(self, name: str) -> None:
        self.name = name
        self.adapter = name
        self.plugin_manager = object()
        self.project_state = object()
        self.config = object()
        self.last_error = ""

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
        return {}

    def get_manifest(self):
        return {
            "adapter": self.name,
            "display_name": self.name.title(),
            "label": self.name.title(),
            "mode": "embedded",
        }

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


class _Phase10CrudProtocolService:
    def __init__(self, *, token: str, file_path: Path, session_id: str) -> None:
        self.token = token
        self.file_path = file_path
        self.session_id = session_id
        self.child_agent_id = f"agent.phase10.child.{token}"
        self.tool_name = f"phase10_tool_{token}"
        self.view_name = f"Phase 10 View {token}"
        self.item_title = f"Phase 10 Item {token}"
        self.vision_title = f"Phase 10 Vision {token}"
        self.file_id = ""
        self.view_id = ""
        self.item_id = ""
        self.vision_id = ""
        self.round_trip = 0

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
        if url.endswith("/agent/health"):
            return {
                "ok": True,
                "status": "connected",
                "details": {"adapter": "codex", "transport": "phase10-test"},
            }

        assert settings is not None
        assert settings["api_key"] == "phase10-test-key"
        assert request_headers["Authorization"] == "Bearer phase10-test-key"

        if url.endswith("/agent/respond"):
            self.round_trip = 1
            tool_names = {item["name"] for item in payload.get("tools", [])}
            assert {
                "list_agents_v2",
                "list_tools_v2",
                "list_saved_views",
                "list_files_v2",
                "list_items_v2",
                "list_visions_v2",
                "spawn_agent",
                "register_tool",
                "save_view",
                "register_file",
                "create_item",
                "create_vision",
                "update_vision",
                "delete_vision",
            }.issubset(tool_names)
            return {
                "thought": "I'll inspect each CRUD surface before I start mutating state.",
                "tool_calls": [
                    {"name": "list_agents_v2", "arguments": {}},
                    {
                        "name": "list_tools_v2",
                        "arguments": {"include_disabled": True},
                    },
                    {"name": "list_saved_views", "arguments": {"limit": 100}},
                    {"name": "list_files_v2", "arguments": {"role": "all"}},
                    {
                        "name": "list_items_v2",
                        "arguments": {
                            "session_id": self.session_id,
                        },
                    },
                    {
                        "name": "list_visions_v2",
                        "arguments": {"kind": "all"},
                    },
                ],
                "model_used": "gpt-5.3-codex",
            }

        observations = payload.get("observations", [])
        assert isinstance(observations, list)

        if self.round_trip == 1:
            self.round_trip = 2
            return {
                "thought": "The inventories are clear, so I'll create scratch records for every resource.",
                "tool_calls": [
                    {
                        "name": "spawn_agent",
                        "arguments": {
                            "agent_id": self.child_agent_id,
                            "adapter": "react",
                            "name": "Phase 10 Child Agent",
                        },
                    },
                    {
                        "name": "register_tool",
                        "arguments": {
                            "name": self.tool_name,
                            "description": "Phase 10 dynamic tool",
                            "interaction_type": "configure",
                            "parameters": {
                                "value": {"type": "integer", "required": True}
                            },
                            "defaults": {"value": 5},
                        },
                    },
                    {
                        "name": "save_view",
                        "arguments": {
                            "name": self.view_name,
                            "description": "Created during phase 10 self-crud testing",
                            "state": {
                                "name": self.view_name,
                                "layout": {"split_ratio": 0.41},
                                "panels": {"context": {"visible": False}},
                            },
                        },
                    },
                    {
                        "name": "register_file",
                        "arguments": {
                            "path": str(self.file_path),
                            "metadata": {
                                "title": f"Phase 10 File {self.token}",
                                "description": "Registered during phase 10 self-crud testing",
                                "tags": ["phase10", self.token],
                            },
                        },
                    },
                    {
                        "name": "create_item",
                        "arguments": {
                            "title": self.item_title,
                            "content": "phase 10 initial item content",
                            "metadata": {
                                "kind": "plan_draft",
                                "session_id": self.session_id,
                                "tags": ["phase10", self.token],
                            },
                        },
                    },
                ],
                "model_used": "gpt-5.3-codex",
            }

        if self.round_trip == 2:
            self.round_trip = 3
            rows = {row["tool_name"]: row for row in observations}
            self.view_id = str(rows["save_view"]["result"]["view_id"])
            self.file_id = str(rows["register_file"]["result"]["file_id"])
            self.item_id = str(rows["create_item"]["result"]["item_id"])
            return {
                "thought": "The scratch records exist, so I'll add the vision and update the rest.",
                "tool_calls": [
                    {
                        "name": "create_vision",
                        "arguments": {
                            "source_file_id": self.file_id,
                            "title": self.vision_title,
                            "description": "Created from the phase 10 file record",
                        },
                    },
                    {
                        "name": "disable_agent",
                        "arguments": {"agent_id": self.child_agent_id},
                    },
                    {
                        "name": "update_tool",
                        "arguments": {
                            "tool_name": self.tool_name,
                            "enabled": False,
                            "parameters": {"value": 11},
                        },
                    },
                    {
                        "name": "save_view",
                        "arguments": {
                            "view_id": self.view_id,
                            "name": self.view_name,
                            "description": "Updated during phase 10 self-crud testing",
                            "state": {
                                "name": self.view_name,
                                "layout": {"split_ratio": 0.62},
                                "panels": {"context": {"visible": True}},
                            },
                        },
                    },
                    {
                        "name": "update_file",
                        "arguments": {
                            "file_id": self.file_id,
                            "metadata": {
                                "notes": "updated through phase 10",
                                "favorite": True,
                            },
                        },
                    },
                    {
                        "name": "update_item",
                        "arguments": {
                            "item_id": self.item_id,
                            "content": "phase 10 updated item content",
                            "metadata": {
                                "session_id": self.session_id,
                                "tags": ["phase10", "updated", self.token],
                            },
                        },
                    },
                ],
                "model_used": "gpt-5.3-codex",
            }

        if self.round_trip == 3:
            self.round_trip = 4
            rows = {row["tool_name"]: row for row in observations}
            self.vision_id = str(rows["create_vision"]["result"]["vision_id"])
            return {
                "thought": "Everything should now exist in its updated form, so I'll verify the reads.",
                "tool_calls": [
                    {"name": "list_agents_v2", "arguments": {}},
                    # The catalog holds 150+ tools and pages at <=100, so page
                    # through it like a real agent would (cursor = offset).
                    *[
                        {
                            "name": "list_tools_v2",
                            "arguments": {
                                "include_disabled": True,
                                "page_size": 100,
                                **({"cursor": str(offset)} if offset else {}),
                            },
                        }
                        for offset in (0, 100, 200)
                    ],
                    {"name": "list_saved_views", "arguments": {"limit": 100}},
                    {"name": "list_files_v2", "arguments": {"role": "all"}},
                    {
                        "name": "list_items_v2",
                        "arguments": {
                            "session_id": self.session_id,
                        },
                    },
                    {
                        "name": "get_vision",
                        "arguments": {"vision_id": self.vision_id},
                    },
                ],
                "model_used": "gpt-5.3-codex",
            }

        if self.round_trip == 4:
            self.round_trip = 5
            rows = {row["tool_name"]: row["result"] for row in observations}
            tool_pages = [
                row["result"] for row in observations if row["tool_name"] == "list_tools_v2"
            ]
            listed_tools = [tool for page in tool_pages for tool in page["page_items"]]
            assert len(listed_tools) == tool_pages[0]["total_count"], (
                "tool catalog outgrew the pages this scripted brain reads"
            )
            assert any(
                agent["agent_id"] == self.child_agent_id and agent["enabled"] is False
                for agent in rows["list_agents_v2"]["page_items"]
            )
            assert any(
                tool["id"] == self.tool_name
                and tool["enabled"] is False
                and tool["parameters"]["value"] == 11
                for tool in listed_tools
            )
            assert any(
                view["view_id"] == self.view_id
                and view["state"]["layout"]["split_ratio"] == 0.62
                for view in rows["list_saved_views"]["views"]
            )
            assert any(
                file["file_id"] == self.file_id
                and file["favorite"] is True
                and file["notes"] == "updated through phase 10"
                for file in rows["list_files_v2"]["page_items"]
            )
            assert any(
                item["item_id"] == self.item_id
                and item["content"] == "phase 10 updated item content"
                and "updated" in item["tags"]
                for item in rows["list_items_v2"]["page_items"]
            )
            assert rows["get_vision"]["vision_id"] == self.vision_id
            return {
                "thought": "The reads look correct, so I'll update the vision metadata too.",
                "tool_calls": [
                    {
                        "name": "update_vision",
                        "arguments": {
                            "vision_id": self.vision_id,
                            "metadata": {
                                "description": "updated through phase 10",
                                "favorite": True,
                            },
                        },
                    }
                ],
                "model_used": "gpt-5.3-codex",
            }

        if self.round_trip == 5:
            self.round_trip = 6
            rows = {row["tool_name"]: row["result"] for row in observations}
            assert rows["update_vision"]["vision_id"] == self.vision_id
            assert rows["update_vision"]["favorite"] is True
            return {
                "thought": "Every scratch record is updated, so I'll clean them all up.",
                "tool_calls": [
                    {
                        "name": "delete_agent",
                        "arguments": {"agent_id": self.child_agent_id},
                    },
                    {
                        "name": "delete_tool",
                        "arguments": {"tool_name": self.tool_name},
                    },
                    {
                        "name": "delete_saved_view",
                        "arguments": {"view_id": self.view_id},
                    },
                    {
                        "name": "delete_file",
                        "arguments": {"file_id": self.file_id, "delete_file": False},
                    },
                    {
                        "name": "delete_item",
                        "arguments": {"item_id": self.item_id},
                    },
                    {
                        "name": "delete_vision",
                        "arguments": {
                            "vision_id": self.vision_id,
                            "delete_file": False,
                        },
                    },
                ],
                "model_used": "gpt-5.3-codex",
            }

        if self.round_trip == 6:
            self.round_trip = 7
            assert all(bool(row.get("success")) for row in observations)
            return {
                "response": (
                    "I created, read, updated, and deleted scratch agent, tool, "
                    "file, item, view, and vision records successfully."
                ),
                "tags": ["codex", "external", "phase10"],
                "model_used": "gpt-5.3-codex",
            }

        raise AssertionError(f"Unexpected phase 10 round trip: {self.round_trip}")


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


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 10 User"},
    )
    assert signup.status_code == 200
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def test_phase10_agent_tools_route_matches_runtime_contracts() -> None:
    headers = _auth_headers("phase10-tools")
    response = client.get("/api/agent/tools", headers=headers)
    assert response.status_code == 200

    payload = response.json()
    assert payload["protocol"] == "julia.external.rest.v1"
    assert payload["tool_execution"] == "julia_managed"

    runtime_tools = {
        tool["name"]: tool for tool in get_runtime().tool_manager.get_tool_schemas()
    }
    api_tools = {tool["name"]: tool for tool in payload["tools"]}
    assert set(api_tools) == set(runtime_tools)

    for tool_name in (
        "spawn_agent",
        "register_tool",
        "list_items_v2",
        "create_item",
        "register_file",
        "save_view",
        "create_vision",
    ):
        assert api_tools[tool_name]["input_schema"] == runtime_tools[tool_name]["input_schema"]


def test_phase10_single_external_codex_brain_completes_full_self_crud_cycle() -> None:
    headers, user_id = _auth_context("phase10-codex")
    runtime = get_runtime()
    token = uuid.uuid4().hex[:8]
    adapter_id = f"phase10_codex_{token}"
    agent_id = f"agent.phase10.codex.{token}"
    project_id = ""
    session_id = f"phase10-session-{token}"
    file_path = runtime.workspace_root / f"phase10-source-{token}.txt"
    file_path.write_text("phase 10 source file", encoding="utf-8")

    protocol_service = _Phase10CrudProtocolService(
        token=token,
        file_path=file_path,
        session_id=session_id,
    )
    template = CodexExternalAdapter(
        protocol_service=protocol_service,
        settings={"api_key": "phase10-test-key", "max_round_trips": 8},
    )
    manifest = template.get_manifest().to_dict()
    previous_active = runtime.agent_manager.get_active_agent_id()
    project_runtime = None
    previous_project_active = None

    def register_test_provider(target_runtime) -> None:
        target_runtime.adapter_registry.register(
            adapter_id,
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

    try:
        created_project = client.post(
            "/api/projects",
            headers=headers,
            json={"name": f"Phase 10 Codex Project {token}"},
        )
        assert created_project.status_code == 200, created_project.text
        project_id = str(created_project.json()["project"]["id"])
        assert project_id
        project_runtime = get_runtime(user_id=user_id, project_id=project_id)
        previous_project_active = project_runtime.agent_manager.get_active_agent_id()
        register_test_provider(project_runtime)
        file_path.unlink(missing_ok=True)
        file_path = project_runtime.workspace_root / f"phase10-source-{token}.txt"
        file_path.write_text("phase 10 source file", encoding="utf-8")
        protocol_service.file_path = file_path

        created = client.post(
            "/api/agent/register",
            headers=headers,
            json={
                "agent_id": agent_id,
                "adapter": adapter_id,
                "name": "Phase 10 Codex",
                "settings_ref": f"settings://agents/{adapter_id}/{agent_id}",
                "adapter_settings": {
                    "api_key": "phase10-test-key",
                    "max_round_trips": 8,
                },
            },
        )
        assert created.status_code == 200, created.text
        adapter_settings = {
            "settings_ref": f"settings://agents/{adapter_id}/{agent_id}",
            "api_key": "phase10-test-key",
            "max_round_trips": 8,
        }
        with project_runtime.agent_lock:
            project_runtime.agent_manager.register_agent(
                AgentDefinition(
                    agent_id=agent_id,
                    name="Phase 10 Codex",
                    adapter=adapter_id,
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
        with project_runtime.agent_lock:
            project_runtime.agent_manager.switch_agent(agent_id, audit_actor="test")

        query = client.post(
            "/api/agent/query",
            headers=headers,
            json={
                "text": "Do a full self-crud verification pass, then clean up the scratch records.",
                "context": {
                    "source": "phase10-test",
                    "continuation": {
                        "source": "forge_irb",
                        "action_id": "action.approve_tools",
                        "state_patch": {
                            "selected_tool_ids": [
                                "spawn_agent",
                                "register_tool",
                                "save_view",
                                "register_file",
                                "create_item",
                                "create_vision",
                                "disable_agent",
                                "update_tool",
                                "update_file",
                                "update_item",
                                "update_vision",
                                "delete_agent",
                                "delete_tool",
                                "delete_saved_view",
                                "delete_file",
                                "delete_item",
                                "delete_vision",
                            ],
                        },
                    },
                },
                "project_id": project_id,
                "session_id": session_id,
                "persist": False,
            },
        )
        assert query.status_code == 200, query.text
        payload = query.json()
        assert (
            payload["response"]
            == "I created, read, updated, and deleted scratch agent, tool, file, item, view, and vision records successfully."
        )
        assert payload["tags"] == ["codex", "external", "phase10"]
        assert payload["model_used"] == "gpt-5.3-codex"
        assert [step["tool_calls"][0]["name"] for step in payload["steps"]] == [
            "list_agents_v2",
            "spawn_agent",
            "create_vision",
            "list_agents_v2",
            "update_vision",
            "delete_agent",
        ]

        store = project_runtime.tool_manager.context_store
        assert (
            project_runtime.agent_manager.get_definition(protocol_service.child_agent_id)
            is None
        )
        assert protocol_service.tool_name not in project_runtime.tool_manager.registry
        assert store.get_saved_view(protocol_service.view_id) is None
        assert store.get_file_record(protocol_service.file_id) is None
        assert store.get_item(protocol_service.item_id) is None
        assert store.get_vision_record(protocol_service.vision_id) is None
        assert store.list_items(session_id=session_id) == []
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
        if project_runtime is not None and previous_project_active:
            try:
                with project_runtime.agent_lock:
                    project_runtime.agent_manager.switch_agent(
                        previous_project_active,
                        audit_actor="test",
                    )
            except Exception:
                pass
        try:
            AgentService().delete_agent(protocol_service.child_agent_id)
        except Exception:
            pass
        if project_runtime is not None:
            try:
                with project_runtime.agent_lock:
                    project_runtime.agent_manager.delete_agent(
                        protocol_service.child_agent_id,
                        audit_actor="test",
                    )
            except Exception:
                pass
            try:
                project_runtime.tool_manager.unregister(protocol_service.tool_name)
            except Exception:
                pass
        try:
            ToolsService().delete_tool(protocol_service.tool_name)
        except Exception:
            pass
        store = (
            project_runtime.tool_manager.context_store
            if project_runtime is not None
            else runtime.tool_manager.context_store
        )
        try:
            if protocol_service.view_id:
                store.delete_saved_view(protocol_service.view_id)
        except Exception:
            pass
        try:
            if protocol_service.file_id:
                store.delete_file(protocol_service.file_id, delete_file=False)
        except Exception:
            pass
        try:
            if protocol_service.item_id:
                store.delete_item(protocol_service.item_id)
        except Exception:
            pass
        try:
            if protocol_service.vision_id:
                store.delete_vision(protocol_service.vision_id, delete_file=False)
        except Exception:
            pass
        try:
            client.delete(f"/api/agent/{agent_id}", headers=headers)
        except Exception:
            pass
        runtime.adapter_registry.unregister(adapter_id)
        if project_runtime is not None:
            try:
                with project_runtime.agent_lock:
                    project_runtime.agent_manager.delete_agent(
                        agent_id,
                        audit_actor="test",
                    )
            except Exception:
                pass
            project_runtime.adapter_registry.unregister(adapter_id)
        if project_id:
            try:
                client.delete(f"/api/projects/{project_id}", headers=headers)
            except Exception:
                pass
        file_path.unlink(missing_ok=True)


def test_phase10_delete_self_is_rejected_gracefully(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)
    controller = AgentManager(
        default_agent_id="agent.parent",
        fallback_agent_id="agent.parent",
    )
    controller.register_agent(
        _definition("agent.parent", "react"),
        adapter=_AdapterStub("react"),
    )
    manager.bind_management_context(agent_controller=controller)

    with pytest.raises(RuntimeError, match="last enabled agent"):
        manager.execute(
            "delete_agent",
            {"agent_id": "agent.parent", "_permission_approved": True},
        )


def test_phase10_spawn_escalation_is_rejected(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)
    controller = AgentManager(
        default_agent_id="agent.parent",
        fallback_agent_id="agent.parent",
    )
    controller.register_agent(
        _definition(
            "agent.parent",
            "react",
            capabilities=CapabilityEnvelope(can_manage_views=False),
        ),
        adapter=_AdapterStub("react"),
    )
    manager.bind_management_context(agent_controller=controller)

    with pytest.raises(ValueError, match="cannot exceed creator"):
        manager.execute(
            "spawn_agent",
            {
                "agent_id": "agent.child",
                "adapter": "react",
                "capabilities": {"can_manage_views": True},
                "_permission_approved": True,
            },
        )


def test_phase10_create_item_validation_fails_cleanly(tmp_path) -> None:
    manager = ToolManager(
        working_dir=tmp_path,
        context_store=ContextStore(root=tmp_path),
    )

    with pytest.raises(ValueError, match="content"):
        manager.execute("create_item", {"title": "Missing content"})


def test_phase10_stale_item_writers_do_not_corrupt_storage(tmp_path) -> None:
    store_a = ContextStore(root=tmp_path)
    created = store_a.create_item(
        kind="response",
        title="Phase 10 stale write test",
        content="initial",
        session_id="phase10-stale",
    )
    store_b = ContextStore(root=tmp_path)

    updated_a = store_a.update_item(created.item_id, content="from-a")
    updated_b = store_b.update_item(created.item_id, content="from-b")

    assert updated_a is not None
    assert updated_b is not None

    reloaded = ContextStore(root=tmp_path)
    final_record = reloaded.get_item(created.item_id)
    assert final_record is not None
    assert final_record.content in {"from-a", "from-b"}

    item_path = tmp_path / "items" / f"{created.item_id}.json"
    payload = json.loads(item_path.read_text(encoding="utf-8"))
    assert payload["item_id"] == created.item_id
    assert payload["content"] in {"from-a", "from-b"}


def test_phase10_bulk_item_creation_persists_all_records(tmp_path) -> None:
    manager = ToolManager(
        working_dir=tmp_path,
        context_store=ContextStore(root=tmp_path),
    )
    session_id = f"phase10-bulk-{uuid.uuid4().hex[:8]}"

    for index in range(100):
        manager.execute(
            "create_item",
            {
                "title": f"Bulk item {index}",
                "content": f"payload-{index}",
                "metadata": {
                    "kind": "response",
                    "session_id": session_id,
                },
            },
        )

    listing = manager.execute(
        "list_items",
        {"session_id": session_id, "limit": 100},
    )
    assert listing["count"] == 100
    assert len(listing["items"]) == 100


def test_phase10_docs_track_connector_and_capability_contracts() -> None:
    readme = Path("README.md").read_text(encoding="utf-8")
    glance = Path("glance.md").read_text(encoding="utf-8")
    current_docs = f"{readme}\n{glance}"

    assert "/api/connectors/external/*" in readme
    assert "/ws/connectors/external" in readme
    assert "/api/agent/tools" in current_docs
    assert "/api/agent/tool-call" in current_docs
    assert "Connector-driven CRUD and tool execution stay capability-gated" in readme
    assert "native external Codex brain" in readme
    assert "`codex`" in readme

    for capability in CapabilityEnvelope._KNOWN_KEYS:
        assert f"`{capability}`" in glance
