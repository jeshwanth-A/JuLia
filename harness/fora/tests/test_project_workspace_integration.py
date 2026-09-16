"""End-to-end checks for real-directory project binding."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import threading
import time
from types import SimpleNamespace

import pytest

import harness.fora.backend.runtime as runtime_module
import harness.fora.backend.services.persistence_service as persistence_module
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.project_service import ProjectService
from harness.fora.backend.services.runtime_backbone_service import RuntimeBackboneService
from harness.fora.backend.services.run_process_manager import RunProcessManager
from system.kernel.turn_kernel import TurnKernel
from system.kernel.project_workspace import (
    WORKSPACE_FILE_ID_PREFIX,
    list_workspace_files,
    resolve_under_workspace,
)
from system.storage.context_store import ContextStore
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore
from tools.runtime.tool_manager import ToolManager


class _ProjectPersistence:
    def __init__(self, project: dict) -> None:
        self.project = deepcopy(project)
        self.last_changes: dict | None = None

    def get_project(self, user_id: str, project_id: str) -> dict:
        assert user_id
        assert project_id == self.project["id"]
        return deepcopy(self.project)

    def find_project_owner(self, project_id: str) -> str | None:
        return self.project.get("owner_user_id") if project_id == self.project["id"] else None

    def update_project(self, user_id: str, project_id: str, changes: dict) -> dict:
        assert user_id == self.project["owner_user_id"]
        assert project_id == self.project["id"]
        self.last_changes = deepcopy(changes)
        self.project.update(deepcopy(changes))
        return deepcopy(self.project)


def _tool_manager(tmp_path: Path, workspace: Path) -> ToolManager:
    internal = tmp_path / "forge-internal"
    return ToolManager(
        project_id="project-1",
        context_store=ContextStore(
            root=internal / "context",
            project_id="project-1",
        ),
        working_dir=internal,
        project_workspace=workspace,
    )


def test_tools_use_project_root_but_keep_internal_state_outside(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "AGENTS.md").write_text("workspace contract", encoding="utf-8")
    (workspace / "src").mkdir()
    (workspace / "src" / "react_loop.py").write_text("# loop", encoding="utf-8")
    (workspace / "node_modules").mkdir()
    (workspace / "node_modules" / "ignored.py").write_text("ignored", encoding="utf-8")
    manager = _tool_manager(tmp_path, workspace)

    read = manager._handle_read_file({"path": "AGENTS.md"})
    assert read["content"] == "workspace contract"

    inventory = manager._handle_inventory_v2(
        "files",
        {"query": "react_loop.py", "page_size": 20, "limit": 100},
    )
    locations = {row["location"] for row in inventory["page_items"]}
    assert locations == {"src/react_loop.py"}
    assert inventory["workspace_path"] == str(workspace.resolve())
    assert not any("node_modules" in location for location in locations)

    created = manager._handle_write_file(
        {"path": "created.txt", "content": "created in project"}
    )
    assert created["file_id"] == f"{WORKSPACE_FILE_ID_PREFIX}created.txt"
    assert (workspace / "created.txt").read_text(encoding="utf-8") == "created in project"

    renamed = manager._handle_update_file(
        {"file_id": created["file_id"], "path": "renamed.txt"}
    )
    assert renamed["file_id"] == f"{WORKSPACE_FILE_ID_PREFIX}renamed.txt"
    assert not (workspace / "created.txt").exists()
    assert (workspace / "renamed.txt").is_file()

    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    executed = manager._handle_run_script(
        {
            "language": "python",
            "code": (
                "from pathlib import Path\n"
                "import os\n"
                "print(os.getcwd())\n"
                "print(Path('AGENTS.md').read_text(encoding='utf-8'))\n"
            ),
        }
    )
    assert executed["exit_code"] == 0, executed["stderr"]
    assert Path(executed["metadata"]["cwd"]).resolve() == workspace.resolve()
    assert "workspace contract" in executed["stdout"]
    assert manager.sandbox.root_dir == (tmp_path / "forge-internal" / "temp_scripts")

    deleted = manager._handle_delete_file(
        {"file_id": renamed["file_id"], "delete_file": True}
    )
    assert deleted["deleted"] is True
    assert not (workspace / "renamed.txt").exists()
    assert not (workspace / "temp_scripts").exists()
    assert not (workspace / "store").exists()
    assert not (workspace / "settings.json").exists()


def test_runtime_backbone_workspace_file_crud_matches_files_inventory(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    project = {
        "id": "project-1",
        "owner_user_id": "owner-1",
        "title": "Bound Project",
        "state": {"workspace_path": str(workspace)},
    }
    manager = _tool_manager(tmp_path, workspace)
    runtime = SimpleNamespace(
        lock=threading.RLock(),
        tool_manager=manager,
        current_builder=lambda: None,
    )
    service = RuntimeBackboneService()
    service._persistence = _ProjectPersistence(project)
    service._runtime = lambda **_kwargs: runtime  # type: ignore[method-assign]

    created = service.create_file(
        {
            "project_id": "project-1",
            "filename": "notes.md",
            "content": "# first\n",
        },
        user_id="owner-1",
        project_id="project-1",
    )
    assert created["file_id"] == f"{WORKSPACE_FILE_ID_PREFIX}notes.md"

    listed = service.list_files(
        user_id="owner-1",
        project_id="project-1",
        role="all",
        limit=50,
    )
    assert any(row["file_id"] == created["file_id"] for row in listed["files"])
    tool_listed = manager._handle_inventory_v2(
        "files", {"query": "notes.md", "page_size": 10}
    )
    assert [row["file_id"] for row in tool_listed["page_items"]] == [created["file_id"]]

    preview = service.get_file_preview(
        created["file_id"], user_id="owner-1", project_id="project-1"
    )
    assert preview["preview_kind"] == "text"
    assert preview["text_excerpt"].replace("\r\n", "\n") == "# first\n"

    download_path, download_name, download_type = service.resolve_file_download(
        created["file_id"], user_id="owner-1", project_id="project-1"
    )
    assert download_path.read_text(encoding="utf-8") == "# first\n"
    assert download_name == "notes.md"
    assert "text" in download_type or download_type == "application/octet-stream"

    updated_content = service.update_file_content(
        created["file_id"],
        {"content": "# second\n"},
        user_id="owner-1",
        project_id="project-1",
    )
    assert updated_content["schema"] == "runtime_file_content_v1"
    assert updated_content["content"].replace("\r\n", "\n") == "# second\n"

    title_renamed = service.update_file(
        created["file_id"],
        {"title": "notes-renamed.md"},
        user_id="owner-1",
        project_id="project-1",
    )
    assert title_renamed["file_id"] == (
        f"{WORKSPACE_FILE_ID_PREFIX}notes-renamed.md"
    )
    assert (workspace / "notes-renamed.md").is_file()

    renamed = service.update_file(
        title_renamed["file_id"],
        {"path": "docs/renamed.md"},
        user_id="owner-1",
        project_id="project-1",
    )
    assert renamed["file_id"] == f"{WORKSPACE_FILE_ID_PREFIX}docs/renamed.md"
    assert (workspace / "docs" / "renamed.md").is_file()

    deleted = service.delete_file(
        renamed["file_id"],
        user_id="owner-1",
        project_id="project-1",
    )
    assert deleted["deleted"] is True
    assert not (workspace / "docs" / "renamed.md").exists()


def test_agent_run_tools_share_project_scoped_run_hub(tmp_path: Path) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    project = {
        "id": "project-1",
        "owner_user_id": "owner-1",
        "title": "Bound Project",
        "state": {"workspace_path": str(workspace)},
    }
    manager = _tool_manager(tmp_path, workspace)
    class _AgentManager:
        def bind_runtime(self, **_kwargs: object) -> None:
            return None

        def run_tool(self, name: str, args: dict) -> dict:
            return manager.execute(name, args)

    runtime = SimpleNamespace(
        lock=threading.RLock(),
        agent_lock=threading.RLock(),
        agent_manager=_AgentManager(),
        tool_manager=manager,
        current_builder=lambda: None,
    )
    service = RuntimeBackboneService()
    service._persistence = _ProjectPersistence(project)
    service._runtime = lambda **_kwargs: runtime  # type: ignore[method-assign]

    agent_service = AgentService(
        runtime_provider=lambda **_kwargs: runtime,
        turn_kernel=TurnKernel(
            turn_state_store=TurnStateStore(tmp_path / "turns"),
            observation_store=ObservationStore(tmp_path / "observations"),
        ),
    )
    agent_created = agent_service.run_tool(
        "create_run",
        {"name": "Start server", "command": "npm run dev", "launch_type": "terminal"},
        user_id="owner-1",
        project_id="project-1",
        access_scope="project",
    )
    service_created = service.create_run(
        {
            "project_id": "project-1",
            "name": "Run checks",
            "command": "npm test",
            "launch_type": "terminal",
        },
        user_id="owner-1",
        project_id="project-1",
    )

    listed = service.list_runs(user_id="owner-1", project_id="project-1")
    assert {row["run_id"] for row in listed["runs"]} == {
        agent_created["run_id"],
        service_created["run_id"],
    }
    agent_listed = manager._handle_list_runs({})
    assert {row["run_id"] for row in agent_listed["runs"]} == {
        agent_created["run_id"],
        service_created["run_id"],
    }

    other_project_store = ContextStore(
        root=tmp_path / "forge-internal" / "context",
        project_id="project-2",
    )
    assert other_project_store.list_runs() == []


def test_runtime_backbone_executes_named_run_as_shell_from_project_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "marker.txt").write_text("project file\n", encoding="utf-8")
    project = {
        "id": "project-1",
        "owner_user_id": "owner-1",
        "title": "Bound Project",
        "state": {"workspace_path": str(workspace)},
    }
    manager = _tool_manager(tmp_path, workspace)
    runtime = SimpleNamespace(
        lock=threading.RLock(),
        tool_manager=manager,
        current_builder=lambda: None,
    )
    service = RuntimeBackboneService()
    service._persistence = _ProjectPersistence(project)
    service._runtime = lambda **_kwargs: runtime  # type: ignore[method-assign]
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)

    created = service.create_run(
        {
            "project_id": "project-1",
            "name": "Check project",
            "command": "pwd; cat marker.txt",
            "launch_type": "web",
        },
        user_id="owner-1",
        project_id="project-1",
    )

    result = service.execute_run(
        created["run_id"],
        {"project_id": "project-1", "timeout_seconds": 30},
        user_id="owner-1",
        project_id="project-1",
    )

    assert result["status"] == "completed", result["stderr"]
    assert result["exit_code"] == 0
    assert str(workspace.resolve()) in result["stdout"]
    assert "project file" in result["stdout"]
    assert "Missing required parameter: code" not in result["stderr"]
    assert created["launch_type"] == "terminal"


def test_runtime_backbone_executes_run_in_unattached_project_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = {
        "id": "project-1",
        "owner_user_id": "owner-1",
        "title": "Unbound Project",
        "state": {},
    }
    manager = _tool_manager(tmp_path, tmp_path / "not-attached")
    runtime = SimpleNamespace(
        lock=threading.RLock(),
        tool_manager=manager,
        current_builder=lambda: None,
    )
    service = RuntimeBackboneService()
    service._persistence = _ProjectPersistence(project)
    service._runtime = lambda **_kwargs: runtime  # type: ignore[method-assign]
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    created = service.create_run(
        {
            "project_id": "project-1",
            "name": "Check internal project scope",
            "command": "pwd; printf 'internal project\\n'",
        },
        user_id="owner-1",
        project_id="project-1",
    )

    result = service.execute_run(
        created["run_id"],
        {"project_id": "project-1"},
        user_id="owner-1",
        project_id="project-1",
    )

    assert result["status"] == "completed", result["stderr"]
    assert result["exit_code"] == 0
    assert "internal project" in result["stdout"]
    assert str(manager._access_scope_root()) in result["stdout"]


def test_runtime_backbone_keeps_long_running_run_alive_and_stops_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    project = {
        "id": "project-1",
        "owner_user_id": "owner-1",
        "title": "Bound Project",
        "state": {"workspace_path": str(workspace)},
    }
    manager = _tool_manager(tmp_path, workspace)
    runtime = SimpleNamespace(
        lock=threading.RLock(),
        tool_manager=manager,
        current_builder=lambda: None,
    )
    service = RuntimeBackboneService()
    service._persistence = _ProjectPersistence(project)
    service._runtime = lambda **_kwargs: runtime  # type: ignore[method-assign]
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)

    created = service.create_run(
        {
            "project_id": "project-1",
            "name": "Keep server alive",
            "command": "sleep 30",
        },
        user_id="owner-1",
        project_id="project-1",
    )

    result = service.execute_run(
        created["run_id"],
        {"project_id": "project-1"},
        user_id="owner-1",
        project_id="project-1",
    )
    assert result["status"] == "running", result["stderr"]
    assert isinstance(result["process_id"], int)
    assert result["cwd"] == str(workspace.resolve())

    stopped = service.stop_run(
        created["run_id"],
        user_id="owner-1",
        project_id="project-1",
    )
    assert stopped["status"] == "stopped"
    assert stopped["process_id"] is None


def test_run_process_manager_detects_local_url_and_requests_browser_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    manager = RunProcessManager()
    opened: list[str] = []
    monkeypatch.setattr(manager, "_open_browser", opened.append)
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)

    result = manager.start_or_get(
        run_id="run-1",
        user_id="owner-1",
        project_id="project-1",
        command=(
            "python3 -u -c 'import time; "
            "print(\"server at http://localhost:9876\"); time.sleep(30)'"
        ),
        cwd=workspace,
        log_root=tmp_path / "logs",
    )
    try:
        assert result["status"] == "running", result["stderr"]
        assert result["url"] in {"http://localhost:9876", "http://127.0.0.1:9876/", "http://127.0.0.1:9876"}
        assert opened == [result["url"]]
    finally:
        manager.stop(run_id="run-1", user_id="owner-1", project_id="project-1")


def test_run_process_manager_translates_legacy_start_command_on_posix(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "index.html").write_text("<h1>hello</h1>\n", encoding="utf-8")
    manager = RunProcessManager()

    command, url = manager._normalize_command("start index.html", workspace)

    assert Path(command.split(maxsplit=1)[0]).name == "xdg-open"
    assert url == (workspace / "index.html").resolve().as_uri()


def test_cached_runtime_workspace_binding_is_reapplied_and_cleared(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    fake_persistence = _ProjectPersistence(
        {
            "id": "project-1",
            "owner_user_id": "owner-1",
            "title": "Bound Project",
            "state": {"workspace_path": str(workspace)},
        }
    )
    monkeypatch.setattr(
        persistence_module,
        "PersistenceService",
        lambda: fake_persistence,
    )
    tool_manager = SimpleNamespace(project_workspace=None)

    def bind(root: Path | str | None) -> None:
        tool_manager.project_workspace = Path(root).resolve() if root else None

    tool_manager.bind_project_workspace = bind
    runtime = SimpleNamespace(tool_manager=tool_manager)

    runtime_module._apply_project_workspace(
        runtime,
        user_id="owner-1",
        project_id="project-1",
    )
    assert tool_manager.project_workspace == workspace.resolve()

    fake_persistence.project["state"] = {}
    runtime_module._apply_project_workspace(
        runtime,
        user_id="owner-1",
        project_id="project-1",
    )
    assert tool_manager.project_workspace is None


def test_run_process_manager_resolves_project_venv_python(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    venv_bin = workspace / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    custom_py = venv_bin / "python"
    custom_py.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    custom_py.chmod(0o755)

    manager = RunProcessManager()
    norm_cmd, _ = manager._normalize_command("python test.py --flag", workspace)
    assert str(custom_py.resolve()) in norm_cmd


def test_runtime_backbone_list_runs_attaches_live_execution_status(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    project = {
        "id": "project-1",
        "owner_user_id": "owner-1",
        "title": "Bound Project",
        "state": {"workspace_path": str(workspace)},
    }
    manager = _tool_manager(tmp_path, workspace)
    runtime = SimpleNamespace(
        lock=threading.RLock(),
        tool_manager=manager,
        current_builder=lambda: None,
    )
    service = RuntimeBackboneService()
    service._persistence = _ProjectPersistence(project)
    service._runtime = lambda **_kwargs: runtime  # type: ignore[method-assign]
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)

    created = service.create_run(
        {
            "project_id": "project-1",
            "name": "Live Run Check",
            "command": "sleep 10",
        },
        user_id="owner-1",
        project_id="project-1",
    )

    exec_result = service.execute_run(
        created["run_id"],
        {"project_id": "project-1"},
        user_id="owner-1",
        project_id="project-1",
    )
    assert exec_result["status"] == "running"

    listed = service.list_runs(user_id="owner-1", project_id="project-1")
    run_entry = next((r for r in listed["runs"] if r["run_id"] == created["run_id"]), None)
    assert run_entry is not None
    assert run_entry.get("last_execution") is not None
    assert run_entry["last_execution"]["status"] == "running"

    status = service.get_run_status(created["run_id"], user_id="owner-1", project_id="project-1")
    assert status["status"] == "running"

    service.stop_run(created["run_id"], user_id="owner-1", project_id="project-1")


def test_agent_context_gets_project_identity_from_bound_project(tmp_path: Path) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    persistence = _ProjectPersistence(
        {
            "id": "project-1",
            "owner_user_id": "owner-1",
            "title": "JuLia",
            "state": {
                "workspace_path": str(workspace),
                "creator_name": "Jashu",
            },
        }
    )
    runtime = SimpleNamespace(
        memory_service=SimpleNamespace(persistence=persistence),
        tool_manager=SimpleNamespace(project_workspace=workspace),
        turn_kernel=None,
    )
    service = AgentService(runtime_provider=lambda **_kwargs: runtime)

    enriched = service._enrich_identity_and_recovery_context(
        runtime=runtime,
        context={
            "user_id": "owner-1",
            "project_id": "project-1",
            "session_id": "session-1",
            "response_surface_mode": "simple",
        },
    )

    identity = enriched["project_identity"]
    assert identity["agent_name"] == "Forge"
    assert identity["project_title"] == "JuLia"
    assert identity["workspace_path"] == str(workspace.resolve())
    assert identity["creator_name"] == "Jashu"
    assert identity["permissions"]["delete"].startswith("Ask before destructive")
    assert enriched["captured_turn_context"]["project_identity"] == identity


def test_project_service_preserves_workspace_state_and_rejects_bad_rebind(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    persistence = _ProjectPersistence(
        {
            "id": "project-1",
            "owner_user_id": "owner-1",
            "title": "Bound Project",
            "state": {
                "workspace_path": str(workspace),
                "locked": True,
                "creator_name": "Jashu",
                "custom": "keep-me",
            },
            "workspace_path": str(workspace),
        }
    )
    service = ProjectService.__new__(ProjectService)
    service.persistence = persistence
    service.account_service = SimpleNamespace()
    runtime = SimpleNamespace(
        lock=threading.RLock(),
        active_model_id="chair",
        current_builder=lambda: SimpleNamespace(get_params=lambda: {}),
        agent=SimpleNamespace(project_state=None),
        view_manager=None,
    )
    service._runtime = lambda _user_id: runtime  # type: ignore[method-assign]

    saved = service.save_runtime_state("owner-1", "project-1")
    assert saved["state"]["workspace_path"] == str(workspace.resolve())
    assert saved["state"]["locked"] is True
    assert saved["state"]["creator_name"] == "Jashu"
    assert saved["state"]["custom"] == "keep-me"

    partial = service.update_project(
        "owner-1",
        "project-1",
        {"state": {"custom": "updated"}},
    )
    assert partial["state"]["workspace_path"] == str(workspace.resolve())
    assert partial["state"]["custom"] == "updated"

    detached = service.update_project(
        "owner-1",
        "project-1",
        {"workspace_path": ""},
    )
    assert "workspace_path" not in detached["state"]
    assert "workspace_root" not in detached["state"]
    assert "directory" not in detached["state"]
    assert detached.get("workspace_path") == ""

    with pytest.raises(ValueError, match="state must be an object"):
        service.update_project("owner-1", "project-1", {"state": None})

    with pytest.raises(ValueError, match="existing directory"):
        service.update_project(
            "owner-1",
            "project-1",
            {"workspace_path": str(tmp_path / "missing")},
        )


def test_workspace_search_is_bounded_and_fast_on_julia_repo() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    started = time.perf_counter()
    rows = list_workspace_files(
        repo_root,
        query="react_loop.py",
        limit=20,
        max_depth=12,
    )
    elapsed = time.perf_counter() - started
    assert any(
        str(row.get("location") or "").endswith(
            "agents/implementations/react/react_loop.py"
        )
        for row in rows
    )
    assert elapsed < 10.0


def test_workspace_resolver_rejects_escape(tmp_path: Path) -> None:
    workspace = tmp_path / "project"
    workspace.mkdir()
    with pytest.raises(PermissionError, match="escapes project workspace"):
        resolve_under_workspace(workspace, "../outside.txt")
