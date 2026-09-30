"""Named-run hardening: rewrite CLIs, refuse missing files, open busy ports, setup policy."""

from __future__ import annotations

from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from harness.fora.backend.services.run_command import peek_script_port
from harness.fora.backend.services.run_process_manager import (
    RunProcessManager,
    get_run_process_manager,
    infer_setup_command,
    is_address_in_use_output,
    missing_module_name,
    missing_script_report,
    normalize_on_setup,
    rewrite_python_module_clis,
)

_TINY_SERVER = """
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *_args):
        return

port = int(os.environ.get("PORT", {port}))
HTTPServer(("127.0.0.1", port), H).serve_forever()
"""


def test_normalize_on_setup_maps_fora_to_auto_and_decline_to_never() -> None:
    assert normalize_on_setup("fora") == "auto"
    assert normalize_on_setup("auto_approve") == "auto"
    assert normalize_on_setup("ask") == "ask"
    assert normalize_on_setup("decline") == "never"
    assert normalize_on_setup("") == "auto"


def test_rewrite_python_module_clis_turns_bare_uvicorn_into_module() -> None:
    rewritten = rewrite_python_module_clis(
        "uvicorn server:app --host 0.0.0.0 --port 8000"
    )
    assert rewritten.startswith("python3 -m uvicorn ")
    assert "server:app" in rewritten
    already = rewrite_python_module_clis("python3 -m uvicorn server:app")
    assert already == "python3 -m uvicorn server:app"


def test_missing_script_report_suggests_nearby_file(tmp_path: Path) -> None:
    backtest = tmp_path / "backtest"
    backtest.mkdir()
    (backtest / "engine.py").write_text("print('engine')\n", encoding="utf-8")
    report = missing_script_report("python3 backtest/run_backtest.py", tmp_path)
    assert report is not None
    assert "run_backtest.py" in report["path"]
    assert "engine.py" in report["closest"]


def test_missing_script_report_none_when_file_exists(tmp_path: Path) -> None:
    (tmp_path / "server.py").write_text("print('ok')\n", encoding="utf-8")
    assert missing_script_report("python3 server.py --port 8000", tmp_path) is None


def test_is_address_in_use_and_missing_module_parsers() -> None:
    assert is_address_in_use_output("OSError: [Errno 98] Address already in use")
    assert is_address_in_use_output("Error: That port is already in use")
    assert missing_module_name("ModuleNotFoundError: No module named 'uvicorn'") == "uvicorn"
    assert missing_module_name("/bin/sh: 1: uvicorn: not found") == "uvicorn"


def test_infer_setup_prefers_requirements_txt(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("fastapi\nuvicorn\n", encoding="utf-8")
    cmd = infer_setup_command(tmp_path, missing_module="uvicorn", command="python3 -m uvicorn server:app")
    assert cmd is not None
    assert "requirements.txt" in cmd


def test_run_process_manager_rewrites_uvicorn_when_normalizing(tmp_path: Path) -> None:
    manager = RunProcessManager()
    command, _url = manager._normalize_command(
        "uvicorn server:app --port 8000", tmp_path
    )
    assert "-m uvicorn" in command


def test_start_or_get_fails_clearly_when_entrypoint_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    (tmp_path / "backtest").mkdir()
    (tmp_path / "backtest" / "engine.py").write_text("x = 1\n", encoding="utf-8")
    manager = RunProcessManager()
    result = manager.start_or_get(
        run_id="run-missing",
        user_id="owner-1",
        project_id="project-1",
        command="python3 backtest/run_backtest.py",
        cwd=tmp_path,
        log_root=tmp_path / "logs",
    )
    assert result["status"] == "failed"
    assert "run_backtest.py" in result["stderr"]
    assert "engine.py" in result["stderr"]


def test_start_or_get_opens_existing_server_when_port_is_busy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *_args: object) -> None:
            return

    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    port = int(httpd.server_address[1])
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    opened: list[str] = []
    manager = RunProcessManager()
    monkeypatch.setattr(manager, "_open_browser", opened.append)
    try:
        result = manager.start_or_get(
            run_id="run-busy",
            user_id="owner-1",
            project_id="project-1",
            command=(
                f"python3 -c 'raise SystemExit(\"Address already in use\")' "
                f"--port {port}"
            ),
            cwd=tmp_path,
            log_root=tmp_path / "logs",
        )
        assert result["status"] == "running", result
        assert result.get("reused_existing") is True
        assert result["url"] == f"http://127.0.0.1:{port}/"
        assert opened == [f"http://127.0.0.1:{port}/"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_start_or_get_auto_setup_then_retries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    probe = tmp_path / "probe.py"
    probe.write_text(
        "from pathlib import Path\n"
        "if not Path('ready.txt').exists():\n"
        "    import fakerunpkg  # noqa: F401\n"
        "print('ready')\n",
        encoding="utf-8",
    )
    manager = RunProcessManager()
    result = manager.start_or_get(
        run_id="run-setup",
        user_id="owner-1",
        project_id="project-1",
        command="python3 probe.py",
        cwd=tmp_path,
        log_root=tmp_path / "logs",
        setup="python3 -c \"open('ready.txt','w').write('1')\"",
        on_setup="auto",
    )
    assert result["status"] == "completed", result
    assert result["exit_code"] == 0
    assert "ready" in result["stdout"]
    assert (tmp_path / "ready.txt").exists()


def test_start_or_get_ask_blocks_before_setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    (tmp_path / "probe.py").write_text(
        "import fakerunpkg  # noqa: F401\n",
        encoding="utf-8",
    )
    manager = RunProcessManager()
    result = manager.start_or_get(
        run_id="run-ask",
        user_id="owner-1",
        project_id="project-1",
        command="python3 probe.py",
        cwd=tmp_path,
        log_root=tmp_path / "logs",
        setup="python3 -c \"print('would install')\"",
        on_setup="ask",
    )
    assert result["status"] == "blocked"
    assert result.get("setup_needed") is True
    assert "would install" in str(result.get("setup_command") or "") or result.get("setup_command")


def test_start_or_get_ask_runs_setup_when_approved(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    (tmp_path / "probe.py").write_text(
        "from pathlib import Path\n"
        "if not Path('ready.txt').exists():\n"
        "    import fakerunpkg  # noqa: F401\n"
        "print('ready')\n",
        encoding="utf-8",
    )
    manager = RunProcessManager()
    result = manager.start_or_get(
        run_id="run-ask-yes",
        user_id="owner-1",
        project_id="project-1",
        command="python3 probe.py",
        cwd=tmp_path,
        log_root=tmp_path / "logs",
        setup="python3 -c \"open('ready.txt','w').write('1')\"",
        on_setup="ask",
        approve_setup=True,
    )
    assert result["status"] == "completed", result
    assert "ready" in result["stdout"]


def test_create_run_stores_setup_policy_and_rewrites_uvicorn(tmp_path: Path) -> None:
    from system.storage.context_store import ContextStore
    from tools.runtime.tool_manager import ToolManager

    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "server.py").write_text("app = None\n", encoding="utf-8")
    manager = ToolManager(
        project_id="project-1",
        context_store=ContextStore(
            root=tmp_path / "ctx",
            project_id="project-1",
        ),
        working_dir=tmp_path / "internal",
        project_workspace=workspace,
    )
    created = manager._handle_create_run(
        {
            "name": "Server",
            "command": "uvicorn server:app --port 8000",
            "on_setup": "fora",
            "setup": "python3 -m pip install -r requirements.txt",
        }
    )
    assert "-m uvicorn" in created["command"]
    assert created["on_setup"] == "auto"
    assert "requirements.txt" in created["setup"]


def test_create_run_without_start_marks_execution_untested(tmp_path: Path) -> None:
    from system.storage.context_store import ContextStore
    from tools.runtime.tool_manager import ToolManager

    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "server.py").write_text("app = None\n", encoding="utf-8")
    manager = ToolManager(
        project_id="project-1",
        context_store=ContextStore(
            root=tmp_path / "ctx",
            project_id="project-1",
        ),
        working_dir=tmp_path / "internal",
        project_workspace=workspace,
    )
    created = manager._handle_create_run(
        {"name": "Server", "command": "python3 server.py --port 8001"}
    )
    execution = created.get("execution") or {}
    assert execution.get("status") == "untested"
    assert execution.get("verified") is False


def test_get_run_status_reports_untested_without_starting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from system.storage.context_store import ContextStore
    from tools.runtime.tool_manager import ToolManager

    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "server.py").write_text(
        "import time\nwhile True:\n    time.sleep(1)\n",
        encoding="utf-8",
    )
    manager = ToolManager(
        project_id="project-1",
        context_store=ContextStore(
            root=tmp_path / "ctx",
            project_id="project-1",
        ),
        working_dir=tmp_path / "internal",
        project_workspace=workspace,
    )
    created = manager._handle_create_run(
        {"name": "Forever", "command": "python3 server.py --port 8099"}
    )
    status = manager._handle_get_run_status({"run_id": created["run_id"]})
    assert status["schema"] == "forge_run_status_v1"
    assert status["status"] == "untested"
    assert status.get("process_id") is None
    # Read-only: a status probe must not launch the run.
    probe = get_run_process_manager().get_status(
        run_id=created["run_id"],
        user_id="local",
        project_id="project-1",
    )
    assert probe is None


def test_create_run_refuses_missing_entrypoint(tmp_path: Path) -> None:
    from system.storage.context_store import ContextStore
    from tools.runtime.tool_manager import ToolManager

    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "backtest").mkdir()
    (workspace / "backtest" / "engine.py").write_text("x = 1\n", encoding="utf-8")
    manager = ToolManager(
        project_id="project-1",
        context_store=ContextStore(
            root=tmp_path / "ctx",
            project_id="project-1",
        ),
        working_dir=tmp_path / "internal",
        project_workspace=workspace,
    )
    with pytest.raises(ValueError, match="run_backtest.py"):
        manager._handle_create_run(
            {
                "name": "Backtest",
                "command": "python3 backtest/run_backtest.py",
            }
        )


def test_peek_script_port_reads_environ_default(tmp_path: Path) -> None:
    (tmp_path / "server.py").write_text(
        'import os\nport = int(os.environ.get("PORT", 8000))\n',
        encoding="utf-8",
    )
    assert peek_script_port("python3 server.py", tmp_path) == 8000


def test_start_relocates_when_script_port_belongs_to_someone_else(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"foreign")

        def log_message(self, *_args: object) -> None:
            return

    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    busy = int(httpd.server_address[1])
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    (tmp_path / "server.py").write_text(
        _TINY_SERVER.format(port=busy), encoding="utf-8"
    )
    opened: list[str] = []
    manager = RunProcessManager()
    monkeypatch.setattr(manager, "_open_browser", opened.append)
    try:
        result = manager.start_or_get(
            run_id="run-relocate",
            user_id="owner-1",
            project_id="project-1",
            command="python3 server.py",
            cwd=tmp_path,
            log_root=tmp_path / "logs",
        )
        assert result["status"] == "running", result
        assert result.get("reused_existing") is not True
        assert result["url"]
        assert f":{busy}/" not in str(result["url"])
        assert opened
    finally:
        manager.stop(
            run_id="run-relocate", user_id="owner-1", project_id="project-1"
        )
        httpd.shutdown()
        httpd.server_close()


def test_second_start_opens_existing_script_server(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)
    (tmp_path / "server.py").write_text(
        _TINY_SERVER.format(port=18765), encoding="utf-8"
    )
    opened: list[str] = []
    manager = RunProcessManager()
    monkeypatch.setattr(manager, "_open_browser", opened.append)
    first = manager.start_or_get(
        run_id="run-a",
        user_id="owner-1",
        project_id="project-1",
        command="python3 server.py",
        cwd=tmp_path,
        log_root=tmp_path / "logs",
    )
    try:
        assert first["status"] == "running", first
        second = manager.start_or_get(
            run_id="run-b",
            user_id="owner-1",
            project_id="project-1",
            command="python3 server.py",
            cwd=tmp_path,
            log_root=tmp_path / "logs-b",
        )
        assert second.get("reused_existing") is True, second
        assert second["status"] == "running"
        assert second["url"] == first["url"] or second["url"] == "http://127.0.0.1:18765/"
    finally:
        manager.stop(run_id="run-a", user_id="owner-1", project_id="project-1")
        manager.stop(run_id="run-b", user_id="owner-1", project_id="project-1")
