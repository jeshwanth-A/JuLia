from __future__ import annotations

from pathlib import Path

import pytest

from system import resolve_storage_ownership
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


def _allow_test_tool_permissions(manager: ToolManager) -> ToolManager:
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    return manager


def _register_demo_tool(
    manager: ToolManager,
    *,
    name: str,
    multiplier: int,
) -> None:
    manager.execute(
        "register_tool",
        {
            "name": name,
            "description": f"{name} demo",
            "interaction_type": "configure",
            "parameters": {
                "value": {"type": "integer", "required": True},
            },
            "defaults": {"value": 1},
            "handler_code": (
                "import json\n"
                f"print(json.dumps({{'result': int(args.get('value', 0)) * {multiplier}}}))"
            ),
        },
    )


def _vision_location(store: ContextStore, file_name: str) -> str:
    return (store.media_dir / file_name).relative_to(store.storage_root).as_posix()


def test_context_store_isolates_visions_per_project(tmp_path) -> None:
    alpha_store = ContextStore(root=tmp_path, project_id="alpha")
    beta_store = ContextStore(root=tmp_path, project_id="beta")

    alpha_vision = alpha_store.create_vision(
        kind="image",
        title="Alpha render",
        source="upload",
        location=_vision_location(alpha_store, "alpha.png"),
    )
    beta_vision = beta_store.create_vision(
        kind="image",
        title="Beta render",
        source="upload",
        location=_vision_location(beta_store, "beta.png"),
    )

    reloaded_alpha = ContextStore(root=tmp_path, project_id="alpha")
    reloaded_beta = ContextStore(root=tmp_path, project_id="beta")

    alpha_rows = reloaded_alpha.list_vision_records()
    beta_rows = reloaded_beta.list_vision_records()

    assert [row.vision_id for row in alpha_rows] == [alpha_vision.id]
    assert [row.vision_id for row in beta_rows] == [beta_vision.id]

    alpha_record = reloaded_alpha.get_vision_record(alpha_vision.id)
    beta_record = reloaded_beta.get_vision_record(beta_vision.id)

    assert alpha_record is not None
    assert alpha_record.project_id == "alpha"
    assert alpha_record.storage_ref.startswith("projects/alpha/visions/")
    assert reloaded_alpha.get_vision_record(beta_vision.id) is None

    assert beta_record is not None
    assert beta_record.project_id == "beta"
    assert beta_record.storage_ref.startswith("projects/beta/visions/")
    assert reloaded_beta.get_vision_record(alpha_vision.id) is None


def test_context_store_persists_work_item_project_identity(tmp_path) -> None:
    alpha_store = ContextStore(root=tmp_path, project_id="alpha")
    beta_store = ContextStore(root=tmp_path, project_id="beta")

    alpha_item = alpha_store.create_work_item(
        title="Alpha task",
        kind="assistant_response",
        content="alpha result",
    )
    beta_item = beta_store.create_work_item(
        title="Beta task",
        kind="assistant_response",
        content="beta result",
    )

    reloaded_alpha = ContextStore(root=tmp_path, project_id="alpha")
    reloaded_beta = ContextStore(root=tmp_path, project_id="beta")

    alpha_record = reloaded_alpha.get_work_item(alpha_item.work_item_id)
    beta_record = reloaded_beta.get_work_item(beta_item.work_item_id)

    assert alpha_record is not None
    assert alpha_record.project_id == "alpha"
    assert alpha_record.storage_ref.startswith("projects/alpha/state/artifacts/")
    assert reloaded_alpha.get_work_item(beta_item.work_item_id) is None

    assert beta_record is not None
    assert beta_record.project_id == "beta"
    assert beta_record.storage_ref.startswith("projects/beta/state/artifacts/")
    assert reloaded_beta.get_work_item(alpha_item.work_item_id) is None


def test_dynamic_tools_are_isolated_per_project_and_keep_builtins(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")

    alpha_manager = _allow_test_tool_permissions(
        ToolManager(working_dir=tmp_path, project_id="alpha")
    )
    beta_manager = _allow_test_tool_permissions(
        ToolManager(working_dir=tmp_path, project_id="beta")
    )

    _register_demo_tool(alpha_manager, name="dynamic_demo", multiplier=2)
    _register_demo_tool(beta_manager, name="dynamic_demo", multiplier=5)

    reloaded_alpha = _allow_test_tool_permissions(
        ToolManager(working_dir=tmp_path, project_id="alpha")
    )
    reloaded_beta = _allow_test_tool_permissions(
        ToolManager(working_dir=tmp_path, project_id="beta")
    )

    assert reloaded_alpha.execute("dynamic_demo", {"value": 4})["result"] == 8
    assert reloaded_beta.execute("dynamic_demo", {"value": 4})["result"] == 20

    alpha_tools = {tool["name"]: tool for tool in reloaded_alpha.list_tools()}
    beta_tools = {tool["name"]: tool for tool in reloaded_beta.list_tools()}

    assert "read_file" in alpha_tools
    assert "read_file" in beta_tools
    assert alpha_tools["dynamic_demo"]["project_id"] == "alpha"
    assert beta_tools["dynamic_demo"]["project_id"] == "beta"
    assert reloaded_alpha.tool_persistence.root == tmp_path / "projects" / "alpha" / "dynamic_tools"
    assert reloaded_beta.tool_persistence.root == tmp_path / "projects" / "beta" / "dynamic_tools"


def test_global_scope_remains_backward_compatible(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")

    global_store = ContextStore(root=tmp_path)
    global_vision = global_store.create_vision(
        kind="image",
        title="Global render",
        source="upload",
        location=_vision_location(global_store, "global.png"),
    )
    reloaded_global_store = ContextStore(root=tmp_path)

    global_manager = _allow_test_tool_permissions(ToolManager(working_dir=tmp_path))
    _register_demo_tool(global_manager, name="global_demo", multiplier=3)

    reloaded_global_manager = _allow_test_tool_permissions(
        ToolManager(working_dir=tmp_path)
    )
    alpha_manager = _allow_test_tool_permissions(
        ToolManager(working_dir=tmp_path, project_id="alpha")
    )

    global_record = reloaded_global_store.get_vision_record(global_vision.id)

    assert global_record is not None
    assert global_record.project_id is None
    assert reloaded_global_store.media_dir == tmp_path / "visions"
    assert reloaded_global_store.index_file == tmp_path / "context.json"
    assert reloaded_global_manager.execute("global_demo", {"value": 5})["result"] == 15
    with pytest.raises(KeyError, match="Unknown tool"):
        alpha_manager.execute("global_demo", {"value": 5})
    assert reloaded_global_manager.tool_persistence.root == tmp_path / "dynamic_tools"

    storage_roots = resolve_storage_ownership()
    assert storage_roots["visions"].endswith("user/profiles/local/visions")
    assert storage_roots["dynamic_tools"].endswith(
        "user/profiles/local/state/dynamic_tools"
    )


def test_tool_manager_access_scope_enforces_project_boundary(tmp_path) -> None:
    scoped_store = ContextStore(root=tmp_path, project_id="alpha")
    manager = ToolManager(
        working_dir=tmp_path,
        project_id="alpha",
        context_store=scoped_store,
    )

    with manager.access_scope_binding(access_scope="project", project_id="alpha"):
        written = manager.execute(
            "write_file",
            {"path": "notes/spec.txt", "content": "alpha scoped"},
        )
        scoped_path = tmp_path / "projects" / "alpha" / "notes" / "spec.txt"
        assert Path(written["path"]) == scoped_path.resolve()
        assert scoped_path.read_text(encoding="utf-8") == "alpha scoped"
        with pytest.raises(PermissionError, match="outside the active project scope"):
            manager.execute(
                "write_file",
                {"path": "../outside.txt", "content": "blocked"},
            )

    with manager.access_scope_binding(access_scope="workspace", project_id="alpha"):
        workspace_written = manager.execute(
            "write_file",
            {"path": "workspace.txt", "content": "workspace scoped"},
        )
    workspace_path = tmp_path / "workspace.txt"
    assert Path(workspace_written["path"]) == workspace_path.resolve()
    assert workspace_path.read_text(encoding="utf-8") == "workspace scoped"


def test_project_scope_register_file_imports_workspace_file(tmp_path) -> None:
    scoped_store = ContextStore(root=tmp_path, project_id="alpha")
    manager = ToolManager(
        working_dir=tmp_path,
        project_id="alpha",
        context_store=scoped_store,
    )
    workspace_file = tmp_path / "workspace-shared.txt"
    workspace_file.write_text("shared payload", encoding="utf-8")

    with manager.access_scope_binding(access_scope="project", project_id="alpha"):
        registered = manager.execute("register_file", {"path": str(workspace_file)})

    record = scoped_store.get_file_record(registered["file_id"])
    assert record is not None
    imported_path = scoped_store.resolve_file_location(record)

    assert imported_path is not None
    assert imported_path != workspace_file.resolve()
    assert imported_path.parent == scoped_store.files_dir
    assert imported_path.read_text(encoding="utf-8") == "shared payload"
    assert record.project_id == "alpha"
    assert record.location.startswith("files/")
