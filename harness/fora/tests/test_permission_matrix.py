from __future__ import annotations

from copy import deepcopy
from threading import RLock
from types import SimpleNamespace

import pytest

from agents import AgentDefinition, AgentManager
from harness.fora.backend.services.runtime_backbone_service import RuntimeBackboneService
from system import CapabilityEnvelope
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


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


class _ViewType:
    name = "PERSPECTIVE"


class _ActiveView:
    def __init__(self, state: dict[str, object]) -> None:
        self.state = deepcopy(state)
        self.name = str(state.get("name", "Workspace View"))
        self.view_type = _ViewType()

    def to_persistent_dict(self) -> dict[str, object]:
        return deepcopy(self.state)

    def persistence_scope(self) -> dict[str, object]:
        return {"persistent": True}


class _ViewManagerStub:
    def __init__(self) -> None:
        self._state: dict[str, object] = {
            "name": "Workspace View",
            "layout": {"split_ratio": 0.5},
            "panels": {"context": {"visible": True}},
        }

    def get_active_view(self):
        return _ActiveView(self._state)

    def normalize_persistent_state(self, state: dict[str, object]) -> dict[str, object]:
        return deepcopy(state)

    def get_persistence_scope(self) -> dict[str, object]:
        return {"persistent": True}

    def get_settings_snapshot(self) -> dict[str, object]:
        return {}

    def apply_view_state(
        self,
        state: dict[str, object],
        *,
        actor: str,
        activate: bool,
        commit_template: bool,
    ) -> None:
        assert actor in {"agent", "system"}
        assert isinstance(activate, bool)
        assert isinstance(commit_template, bool)
        self._state = deepcopy(state)

    def capture_active_view_state(self, include_transient: bool = True) -> dict[str, object]:
        return {
            "active_view": str(self._state.get("name", "Workspace View")),
            "view": deepcopy(self._state),
            "persistent_state": deepcopy(self._state),
            "settings_snapshot": {},
            "include_transient": include_transient,
        }

    def get_view_names(self) -> list[str]:
        return [str(self._state.get("name", "Workspace View"))]

    def set_capability_envelope(self, _capability_envelope) -> None:
        return None


def _definition(agent_id: str, adapter: str) -> AgentDefinition:
    return AgentDefinition(
        agent_id=agent_id,
        name=agent_id,
        adapter=adapter,
        capabilities=CapabilityEnvelope(),
    )


def _build_manager(tmp_path) -> tuple[ToolManager, AgentManager]:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    controller = AgentManager(
        default_agent_id="agent.parent",
        fallback_agent_id="agent.parent",
    )
    controller.register_agent(
        _definition("agent.parent", "react"),
        adapter=_AdapterStub("react"),
    )
    controller.register_agent(
        _definition("agent.helper", "react"),
        adapter=_AdapterStub("react"),
    )
    manager.bind_management_context(agent_controller=controller)
    manager.bind_view_manager(view_manager=_ViewManagerStub())
    return manager, controller


def _spawn_agent_args(manager: ToolManager, _tmp_path):
    return {
        "agent_id": "agent.spawned",
        "adapter": "react",
        "name": "Spawned Agent",
    }


def _disable_agent_args(manager: ToolManager, _tmp_path):
    return {"agent_id": "agent.helper"}


def _delete_agent_args(manager: ToolManager, _tmp_path):
    return {"agent_id": "agent.helper"}


def _register_tool_args(manager: ToolManager, _tmp_path):
    return {
        "name": "phase10_dynamic_tool",
        "description": "Phase 10 dynamic tool",
        "interaction_type": "configure",
        "parameters": {"value": {"type": "integer", "required": True}},
        "defaults": {"value": 1},
    }


def _update_tool_args(manager: ToolManager, _tmp_path):
    manager.execute(
        "register_tool",
        {
            "name": "phase10_dynamic_tool",
            "description": "Phase 10 dynamic tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 1},
        },
    )
    return {
        "tool_name": "phase10_dynamic_tool",
        "enabled": False,
        "parameters": {"value": 9},
    }


def _delete_tool_args(manager: ToolManager, _tmp_path):
    manager.execute(
        "register_tool",
        {
            "name": "phase10_dynamic_tool",
            "description": "Phase 10 dynamic tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 1},
        },
    )
    return {"tool_name": "phase10_dynamic_tool"}


def _register_file_args(manager: ToolManager, tmp_path):
    path = tmp_path / "phase10-file.txt"
    path.write_text("phase 10 file", encoding="utf-8")
    return {"path": str(path)}


def _update_file_args(manager: ToolManager, tmp_path):
    path = tmp_path / "phase10-file.txt"
    path.write_text("phase 10 file", encoding="utf-8")
    registered = manager.execute("register_file", {"path": str(path)})
    return {
        "file_id": registered["file_id"],
        "metadata": {"notes": "updated through permission test"},
    }


def _delete_file_args(manager: ToolManager, tmp_path):
    path = tmp_path / "phase10-file.txt"
    path.write_text("phase 10 file", encoding="utf-8")
    registered = manager.execute("register_file", {"path": str(path)})
    return {"file_id": registered["file_id"], "delete_file": False}


def _create_item_args(manager: ToolManager, _tmp_path):
    return {"title": "Phase 10 Item", "content": "phase 10 content"}


def _update_item_args(manager: ToolManager, _tmp_path):
    created = manager.execute(
        "create_item",
        {
            "title": "Phase 10 Item",
            "content": "phase 10 content",
        },
    )
    return {"item_id": created["item_id"], "content": "updated content"}


def _delete_item_args(manager: ToolManager, _tmp_path):
    created = manager.execute(
        "create_item",
        {
            "title": "Phase 10 Item",
            "content": "phase 10 content",
        },
    )
    return {"item_id": created["item_id"]}


def _save_view_args(manager: ToolManager, _tmp_path):
    return {
        "name": "Phase 10 View",
        "description": "phase 10 view",
        "state": {
            "name": "Phase 10 View",
            "layout": {"split_ratio": 0.44},
            "panels": {"context": {"visible": False}},
        },
    }


def _apply_saved_view_args(manager: ToolManager, _tmp_path):
    created = manager.execute(
        "save_view",
        {
            "name": "Phase 10 View",
            "description": "phase 10 view",
            "state": {
                "name": "Phase 10 View",
                "layout": {"split_ratio": 0.44},
                "panels": {"context": {"visible": False}},
            },
        },
    )
    return {"view_id": created["view_id"]}


def _delete_saved_view_args(manager: ToolManager, _tmp_path):
    created = manager.execute(
        "save_view",
        {
            "name": "Phase 10 View",
            "description": "phase 10 view",
            "state": {
                "name": "Phase 10 View",
                "layout": {"split_ratio": 0.44},
                "panels": {"context": {"visible": False}},
            },
        },
    )
    return {"view_id": created["view_id"]}


def _create_vision_args(manager: ToolManager, tmp_path):
    path = tmp_path / "phase10-vision.txt"
    path.write_text("phase 10 vision", encoding="utf-8")
    return {"location": str(path), "title": "Phase 10 Vision"}


def _update_vision_args(manager: ToolManager, tmp_path):
    path = tmp_path / "phase10-vision.txt"
    path.write_text("phase 10 vision", encoding="utf-8")
    created = manager.execute(
        "create_vision",
        {"location": str(path), "title": "Phase 10 Vision"},
    )
    return {
        "vision_id": created["vision_id"],
        "metadata": {"favorite": True, "description": "updated"},
    }


def _delete_vision_args(manager: ToolManager, tmp_path):
    path = tmp_path / "phase10-vision.txt"
    path.write_text("phase 10 vision", encoding="utf-8")
    created = manager.execute(
        "create_vision",
        {"location": str(path), "title": "Phase 10 Vision"},
    )
    return {"vision_id": created["vision_id"], "delete_file": False}


@pytest.mark.parametrize(
    ("capability", "tool_name", "args_factory"),
    [
        ("can_manage_agents", "spawn_agent", _spawn_agent_args),
        ("can_manage_agents", "disable_agent", _disable_agent_args),
        ("can_manage_agents", "delete_agent", _delete_agent_args),
        ("can_register_tools", "register_tool", _register_tool_args),
        ("can_register_tools", "update_tool", _update_tool_args),
        ("can_register_tools", "delete_tool", _delete_tool_args),
        ("can_manage_files", "register_file", _register_file_args),
        ("can_manage_files", "update_file", _update_file_args),
        ("can_manage_files", "delete_file", _delete_file_args),
        ("can_manage_items", "create_item", _create_item_args),
        ("can_manage_items", "update_item", _update_item_args),
        ("can_manage_items", "delete_item", _delete_item_args),
        ("can_manage_views", "save_view", _save_view_args),
        ("can_manage_views", "apply_saved_view", _apply_saved_view_args),
        ("can_manage_views", "delete_saved_view", _delete_saved_view_args),
        ("can_manage_visions", "create_vision", _create_vision_args),
        ("can_manage_visions", "update_vision", _update_vision_args),
        ("can_manage_visions", "delete_vision", _delete_vision_args),
    ],
)
def test_phase10_mutating_tools_are_gated_by_resource_permissions(
    tmp_path,
    capability: str,
    tool_name: str,
    args_factory,
) -> None:
    manager, _controller = _build_manager(tmp_path)
    args = args_factory(manager, tmp_path)
    manager.settings_registry.set(f"agent_capabilities.{capability}", False)

    with pytest.raises(RuntimeError, match=capability):
        manager.execute(tool_name, args)


def test_phase10_read_only_tools_remain_available_without_mutation_permissions(
    tmp_path,
) -> None:
    manager, controller = _build_manager(tmp_path)

    file_path = tmp_path / "phase10-file.txt"
    file_path.write_text("phase 10 file", encoding="utf-8")
    registered_file = manager.execute("register_file", {"path": str(file_path)})
    created_item = manager.execute(
        "create_item",
        {
            "title": "Phase 10 Item",
            "content": "phase 10 content",
            "metadata": {"session_id": "phase10-read"},
        },
    )
    saved_view = manager.execute(
        "save_view",
        {
            "name": "Phase 10 View",
            "description": "phase 10 view",
            "state": {
                "name": "Phase 10 View",
                "layout": {"split_ratio": 0.44},
                "panels": {"context": {"visible": False}},
            },
        },
    )
    created_vision = manager.execute(
        "create_vision",
        {"location": str(file_path), "title": "Phase 10 Vision"},
    )
    manager.execute(
        "register_tool",
        {
            "name": "phase10_dynamic_tool",
            "description": "Phase 10 dynamic tool",
            "interaction_type": "configure",
            "parameters": {"value": {"type": "integer", "required": True}},
            "defaults": {"value": 1},
        },
    )
    controller.register_agent(
        _definition("agent.readonly", "react"),
        adapter=_AdapterStub("react"),
    )

    for capability in (
        "can_manage_agents",
        "can_register_tools",
        "can_manage_files",
        "can_manage_items",
        "can_manage_views",
        "can_manage_visions",
    ):
        manager.settings_registry.set(f"agent_capabilities.{capability}", False)

    listed_agents = manager.execute("list_agents", {})
    assert any(agent["agent_id"] == "agent.readonly" for agent in listed_agents["agents"])

    listed_tools = manager.execute("list_tools", {"include_disabled": True, "limit": 100})
    assert any(tool["name"] == "phase10_dynamic_tool" for tool in listed_tools["tools"])

    listed_files = manager.execute("list_files", {"role": "all", "limit": 50})
    assert any(
        file["file_id"] == registered_file["file_id"] for file in listed_files["files"]
    )

    listed_items = manager.execute(
        "list_items",
        {"session_id": "phase10-read", "limit": 50},
    )
    assert any(item["item_id"] == created_item["item_id"] for item in listed_items["items"])

    listed_views = manager.execute("list_saved_views", {"limit": 50})
    assert any(view["view_id"] == saved_view["view_id"] for view in listed_views["views"])

    listed_visions = manager.execute("list_visions", {"kind": "all", "limit": 50})
    assert any(
        vision["vision_id"] == created_vision["vision_id"]
        for vision in listed_visions["visions"]
    )

    loaded_vision = manager.execute("get_vision", {"vision_id": created_vision["vision_id"]})
    assert loaded_vision["vision_id"] == created_vision["vision_id"]


def test_phase10_runtime_permission_deny_blocks_even_enabled_tools(tmp_path) -> None:
    manager, _controller = _build_manager(tmp_path)
    file_path = tmp_path / "phase10-deny.txt"
    file_path.write_text("phase 10 deny", encoding="utf-8")
    manager.settings_registry.set(
        "plugin.tools.permissions",
        {
            "*": "allow",
            "read_file": "deny",
        },
    )

    with pytest.raises(PermissionError, match="denied by runtime permissions"):
        manager.execute("read_file", {"path": str(file_path)})

    action_log = manager.context_store.list_action_logs(
        limit=1,
        tool_name="read_file",
    )[0]
    assert action_log.status == "unauthorized"
    assert action_log.approval_request["required"] is False


def test_phase10_missing_permission_policy_defaults_to_ask(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)

    with pytest.raises(RuntimeError, match="Permission confirmation required"):
        manager.execute("install_package", {"name": "requests"})

    action_log = manager.context_store.list_action_logs(
        limit=1,
        tool_name="install_package",
    )[0]
    assert action_log.status == "pending_confirmation"
    assert action_log.approval_request["required"] is True


def test_phase10_runtime_permission_ask_requires_confirmation_for_package_tools(
    tmp_path,
) -> None:
    manager, _controller = _build_manager(tmp_path)
    manager.settings_registry.set(
        "plugin.tools.permissions",
        {
            "*": "allow",
            "install_package": "ask",
        },
    )

    with pytest.raises(RuntimeError, match="Permission confirmation required"):
        manager.execute("install_package", {"name": "requests"})

    action_log = manager.context_store.list_action_logs(
        limit=1,
        tool_name="install_package",
    )[0]
    assert action_log.status == "pending_confirmation"
    assert action_log.approval_request["required"] is True
    assert action_log.approval_request["tool_name"] == "install_package"


def test_phase10_runtime_permission_ask_auto_approves_low_risk_read_only_tools(
    tmp_path,
) -> None:
    manager, _controller = _build_manager(tmp_path)
    file_path = tmp_path / "phase10-read.txt"
    file_path.write_text("phase 10 readable", encoding="utf-8")
    manager.settings_registry.set(
        "plugin.tools.permissions",
        {
            "*": "allow",
            "read_file": "ask",
        },
    )

    result = manager.execute("read_file", {"path": str(file_path)})
    assert "phase 10 readable" in result["content"]


def test_phase10_action_log_approval_replays_permission_gated_tool(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, _controller = _build_manager(tmp_path)
    manager.settings_registry.set(
        "plugin.tools.permissions",
        {
            "*": "allow",
            "delete_item": "ask",
        },
    )
    created = manager.execute(
        "create_item",
        {
            "title": "Phase 10 Approval Item",
            "content": "approval gated content",
        },
    )

    with pytest.raises(RuntimeError, match="Permission confirmation required"):
        manager.execute("delete_item", {"item_id": created["item_id"]})

    pending = manager.context_store.list_action_logs(
        limit=1,
        tool_name="delete_item",
        status="pending_confirmation",
    )[0]
    runtime_stub = SimpleNamespace(lock=RLock(), tool_manager=manager)
    monkeypatch.setattr(
        "harness.fora.backend.services.runtime_backbone_service.get_runtime",
        lambda: runtime_stub,
    )

    approved = RuntimeBackboneService().approve_action_log(
        pending.action_id,
        approved=True,
    )

    assert approved["approval"]["status"] == "approved"
    assert approved["result"]["deleted"] is True
    assert manager.context_store.get_item(created["item_id"]) is None


def test_phase10_create_vision_respects_project_scope_path_boundary(tmp_path) -> None:
    runtime_root = tmp_path / "runtime"
    working_dir = tmp_path / "workspace"
    runtime_root.mkdir(parents=True, exist_ok=True)
    working_dir.mkdir(parents=True, exist_ok=True)

    manager = ToolManager(
        project_id="phase10-scope",
        context_store=ContextStore(root=runtime_root, project_id="phase10-scope"),
        working_dir=working_dir,
    )
    outside_file = tmp_path / "outside-scope.txt"
    outside_file.write_text("outside scope", encoding="utf-8")

    with manager.access_scope_binding(
        access_scope="project",
        project_id="phase10-scope",
    ):
        with pytest.raises(
            PermissionError,
            match="outside the active project scope boundary",
        ):
            manager.execute(
                "create_vision",
                {
                    "location": str(outside_file),
                    "title": "Blocked scope escape",
                },
            )
