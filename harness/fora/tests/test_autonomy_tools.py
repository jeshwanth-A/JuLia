"""Fora tools for a coding agent that works alone for hours (2026-11-11).

1. Parallel tool calls of one project run in parallel; scope stays per call;
   a timed-out script dies with its whole process group; run_script never
   outlives the host's tool timeout.
2. read_file pages by lines, says how to read on, numbers lines for the agent.
3. Don't Stop: run_script / web_search / read_url skip the confirmation gate.
4. run_script: cwd, env, no rlimit that crashes numpy / node.
5. Don't Stop sends a coding kit, not the whole registry.
6-10. Audit keys stripped for the agent; search_code context + rg exit 2;
   find_files; search_replace edits all-or-nothing; drawings note only when a
   drawing is named; dev API reload off by default.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
from contextlib import contextmanager

import pytest

from tools.runtime.tool_manager import ToolManager


@pytest.fixture
def trusted_exec(monkeypatch):
    monkeypatch.setenv("JULIA_TRUSTED_DEV_EXECUTION", "1")
    monkeypatch.delenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", raising=False)


def _manager(tmp_path: Path) -> ToolManager:
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    return ToolManager(working_dir=work)


def _pid_alive(pid: int) -> bool:
    status = Path(f"/proc/{pid}/status")
    try:
        text = status.read_text()
    except OSError:
        return False
    for line in text.splitlines():
        if line.startswith("State:"):
            return "Z" not in line.split()[1]
    return True


# --- 1. parallel tools, per-call scope, process-group kill, timeout cap ------


class _OwnerLock:
    """RLock that records whether the calling thread holds it."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._owner: int | None = None
        self._depth = 0

    def __enter__(self):
        self._lock.acquire()
        self._owner = threading.get_ident()
        self._depth += 1
        return self

    def __exit__(self, *exc):
        self._depth -= 1
        if self._depth == 0:
            self._owner = None
        self._lock.release()
        return False

    def held_by_me(self) -> bool:
        return self._owner == threading.get_ident()


def _service_with_fake_runtime(barrier_parties: int, body_wait: float = 0.0):
    """AgentService.run_tool over a runtime whose tool body can rendezvous."""
    from harness.fora.backend.services.agent_service import AgentService

    lock = _OwnerLock()
    barrier = threading.Barrier(barrier_parties, timeout=5)
    bindings: list[bool] = []
    inside = {"now": 0, "max": 0}
    inside_lock = threading.Lock()

    class _Binding:
        @contextmanager
        def access_scope_binding(self, *, access_scope=None, project_id=None):
            bindings.append(lock.held_by_me())
            yield self
            bindings.append(lock.held_by_me())

    class _AgentManager:
        def run_tool(self, name, payload):
            assert not lock.held_by_me(), "tool body ran under agent_lock"
            with inside_lock:
                inside["now"] += 1
                inside["max"] = max(inside["max"], inside["now"])
            try:
                if body_wait:
                    time.sleep(body_wait)
                else:
                    barrier.wait()  # every call must be in the body at once
            finally:
                with inside_lock:
                    inside["now"] -= 1
            return {"ok": True, "name": name}

    class _Runtime:
        agent_lock = lock
        serial_tool_lock = threading.RLock()
        tool_manager = _Binding()
        agent_manager = _AgentManager()

        def mark_model_dirty(self):
            pass

    class _Turn:
        turn_id = "t1"

    class _Kernel:
        def start_turn(self, **_kwargs):
            return _Turn()

        def finish_turn(self, *_args, **_kwargs):
            return None

        def record_step_observations(self, **_kwargs):
            return []

    class Dummy:
        run_tool = AgentService.run_tool

        def _runtime(self, **_kwargs):
            return _Runtime()

        def _bind_runtime_spine(self, _runtime):
            return None

        def _turn_kernel_for_runtime(self, _runtime):
            return _Kernel()

    return Dummy(), bindings, inside


def _call_all(service, names):
    results: list = []
    errors: list = []

    def call(tag):
        try:
            results.append(service.run_tool(tag, {}, user_id="u", project_id="p"))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=call, args=(name,)) for name in names]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    return results, errors


def test_run_tool_runs_parallel_calls_concurrently_and_binds_under_lock():
    service, bindings, inside = _service_with_fake_runtime(3)
    started = time.monotonic()
    results, errors = _call_all(service, ["run_script", "read_file", "search_code"])
    assert not errors, errors
    assert len(results) == 3
    assert inside["max"] == 3
    assert time.monotonic() - started < 5
    # Every enter and exit of the scope binding happened under agent_lock.
    assert bindings == [True] * 6


def test_run_tool_keeps_shared_store_tools_one_at_a_time():
    service, _bindings, inside = _service_with_fake_runtime(1, body_wait=0.2)
    results, errors = _call_all(service, ["create_item", "update_item", "update_setting"])
    assert not errors, errors
    assert len(results) == 3
    assert inside["max"] == 1


def test_scope_binding_is_per_thread_on_one_tool_manager(tmp_path):
    manager = _manager(tmp_path)
    ready = threading.Barrier(2, timeout=5)
    seen: dict[str, tuple[str, Path]] = {}
    errors: list = []

    def bound(project_id: str):
        try:
            with manager.access_scope_binding(access_scope="project", project_id=project_id):
                ready.wait()  # the sibling is bound now too
                seen[project_id] = (
                    manager._active_scope_project_id(),
                    manager._access_scope_root(),
                )
                ready.wait()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=bound, args=(pid,)) for pid in ("pa", "pb")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not errors, errors
    assert seen["pa"][0] == "pa" and seen["pb"][0] == "pb"
    assert seen["pa"][1].name == "pa" and seen["pb"][1].name == "pb"
    # Nothing leaked into the shared default.
    assert manager._bound_project_id is None
    assert manager._bound_access_scope is None


def test_two_run_scripts_run_concurrently_on_one_manager(tmp_path, trusted_exec):
    manager = _manager(tmp_path)
    out: list = []

    def call():
        out.append(
            manager.execute(
                "run_script",
                {"code": "sleep 1.5; echo done", "language": "shell", "_dont_stop_approved": True},
            )
        )

    threads = [threading.Thread(target=call) for _ in range(2)]
    started = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    elapsed = time.monotonic() - started
    assert [item["exit_code"] for item in out] == [0, 0]
    assert elapsed < 2.9, f"two 1.5 s scripts took {elapsed:.2f} s: they ran one at a time"


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_timed_out_script_kills_its_whole_process_group(tmp_path, trusted_exec):
    manager = _manager(tmp_path)
    pid_file = manager.working_dir / "child.pid"
    started = time.monotonic()
    result = manager.execute(
        "run_script",
        {
            "language": "shell",
            "code": f"sleep 300 &\necho $! > {pid_file}\nsleep 300\n",
            "timeout_seconds": 1,
            "_dont_stop_approved": True,
        },
    )
    assert result["timed_out"] is True
    assert time.monotonic() - started < 15
    child = int(pid_file.read_text().strip())
    deadline = time.monotonic() + 3
    while _pid_alive(child) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _pid_alive(child), "background child of a timed-out script survived"


def test_run_script_timeout_is_capped_below_the_host_tool_timeout(tmp_path, trusted_exec):
    manager = _manager(tmp_path)
    capped = manager.execute(
        "run_script",
        {
            "code": "print('hi')",
            "timeout_seconds": 600,
            "_harness_tool_timeout_seconds": 20,
            "_dont_stop_approved": True,
        },
    )
    assert capped["metadata"]["timeout_seconds"] == 15
    assert capped["metadata"]["timeout_capped"]["requested_seconds"] == 600
    default_cap = manager.execute(
        "run_script",
        {"code": "print('hi')", "timeout_seconds": 600, "_dont_stop_approved": True},
    )
    assert default_cap["metadata"]["timeout_seconds"] == 115
    plain = manager.execute(
        "run_script", {"code": "print('hi')", "_dont_stop_approved": True}
    )
    assert plain["metadata"]["timeout_seconds"] == 30
    assert "timeout_capped" not in plain["metadata"]


# --- 2. read_file paging --------------------------------------------------------


def test_read_file_pages_by_lines_with_paging_facts_before_content(tmp_path):
    manager = _manager(tmp_path)
    target = manager.working_dir / "big.txt"
    target.write_text("".join(f"line {n}\n" for n in range(1, 51)), encoding="utf-8")

    page = manager.execute(
        "read_file", {"path": "big.txt", "offset": 10, "limit": 5, "_line_numbers": True}
    )
    keys = list(page)
    assert keys.index("truncated") < keys.index("content")
    assert keys.index("total_lines") < keys.index("content")
    assert page["total_lines"] == 50
    assert page["truncated"] is True
    assert page["next_offset"] == 15
    assert "offset=15" in page["note"]
    lines = page["content"].split("\n")
    assert lines[0] == "  10\tline 10"
    assert lines[-1] == "  14\tline 14"

    last = manager.execute(
        "read_file", {"path": "big.txt", "offset": 46, "_line_numbers": True}
    )
    assert last["truncated"] is False
    assert "next_offset" not in last
    assert last["content"].split("\n")[-1] == "  50\tline 50"


def test_read_file_char_cap_cuts_on_a_line_and_points_to_next_page(tmp_path):
    manager = _manager(tmp_path)
    target = manager.working_dir / "wide.txt"
    target.write_text("".join(f"{n:03d} " + "x" * 95 + "\n" for n in range(1, 101)), encoding="utf-8")
    page = manager.execute("read_file", {"path": "wide.txt", "max_chars": 1000})
    assert page["truncated"] is True
    shown = page["content"].split("\n")
    assert all(len(line) == 99 for line in shown)  # whole lines only
    assert page["next_offset"] == len(shown) + 1


def test_read_file_whole_raw_read_returns_exact_text(tmp_path):
    manager = _manager(tmp_path)
    target = manager.working_dir / "exact.txt"
    target.write_text("alpha\nbeta\n", encoding="utf-8")
    result = manager.execute("read_file", {"path": "exact.txt"})
    assert result["content"] == "alpha\nbeta\n"
    assert result["truncated"] is False
    assert result["total_lines"] == 2


# --- 3. Don't Stop approval -----------------------------------------------------


def test_dont_stop_lets_run_script_through_the_ask_gate(tmp_path, trusted_exec):
    manager = _manager(tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "ask"})
    with pytest.raises(RuntimeError, match="Permission confirmation required"):
        manager.execute("run_script", {"code": "print(1)"})
    ok = manager.execute("run_script", {"code": "print(1)", "_dont_stop_approved": True})
    assert ok["exit_code"] == 0
    # Only the listed tools: install_package stays gated.
    with pytest.raises(RuntimeError, match="Permission confirmation required"):
        manager.execute("install_package", {"name": "left-pad", "_dont_stop_approved": True})
    # "deny" still wins.
    manager.settings_registry.set("plugin.tools.permissions", {"*": "ask", "run_script": "deny"})
    with pytest.raises(PermissionError):
        manager.execute("run_script", {"code": "print(1)", "_dont_stop_approved": True})


def test_letter_args_mark_dont_stop_and_drop_model_approval_keys():
    from harness.fora.host_context import prepare_letter_tool_args

    sneaky = {"code": "x", "_permission_approved": True, "_dont_stop_approved": True}
    off = prepare_letter_tool_args("run_script", sneaky, dont_stop=False, tool_timeout_seconds=120)
    assert "_permission_approved" not in off
    assert "_dont_stop_approved" not in off
    assert off["_harness_tool_timeout_seconds"] == 120
    on = prepare_letter_tool_args("run_script", {"code": "x"}, dont_stop=True)
    assert on["_dont_stop_approved"] is True
    read = prepare_letter_tool_args("read_file", {"path": "a"}, dont_stop=False)
    assert read["_line_numbers"] is True
    assert "_harness_tool_timeout_seconds" not in read


def test_letter_path_sends_dont_stop_flag_and_strips_audit_keys():
    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    captured: dict = {}

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            captured["args"] = dict(args)
            return {"exit_code": 0, "_cost": {"usd": 0}, "_action_log": {}, "_truth": {}}

    def fake_exchange(*, agent_url, brief, run_tool, on_tools=None, **_kwargs):
        captured["output"] = run_tool("run_script", {"code": "print(1)", "_permission_approved": True})
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_test",
            "runtime": {},
            "asks": [{"kind": "done"}],
            "public_text": "ok",
            "error": None,
        }

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        Dummy()._query_via_agent(
            "go",
            {"user_id": "u1", "project_id": "proj-ds", "access_scope": "project", "dont_stop": True},
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    assert captured["args"]["_dont_stop_approved"] is True
    assert "_permission_approved" not in captured["args"]
    assert captured["args"]["_harness_tool_timeout_seconds"] == 120
    assert captured["output"] == {"exit_code": 0}


# --- 4. run_script cwd / env / no rlimit ---------------------------------------


def test_run_script_cwd_and_env(tmp_path, trusted_exec):
    manager = _manager(tmp_path)
    sub = manager.working_dir / "pkg" / "sub"
    sub.mkdir(parents=True)
    result = manager.execute(
        "run_script",
        {
            "language": "shell",
            "code": 'pwd; echo "flag=$MY_FLAG"',
            "cwd": "pkg/sub",
            "env": {"MY_FLAG": "on"},
            "_dont_stop_approved": True,
        },
    )
    assert result["exit_code"] == 0, result
    out = result["stdout"].strip().splitlines()
    assert Path(out[0]).resolve() == sub.resolve()
    assert out[1] == "flag=on"
    with pytest.raises(PermissionError):
        manager.execute(
            "run_script",
            {"language": "shell", "code": "pwd", "cwd": "/", "_dont_stop_approved": True},
        )


def test_run_script_imports_numpy_without_an_address_space_cap(tmp_path, trusted_exec):
    pytest.importorskip("numpy")
    manager = _manager(tmp_path)
    result = manager.execute(
        "run_script",
        {
            "code": "import numpy\nprint(int(numpy.ones(10_000_000).sum()))",
            "_dont_stop_approved": True,
        },
    )
    assert result["exit_code"] == 0, result["stderr"][-2000:]
    assert result["stdout"].strip().endswith("10000000")
    assert result["metadata"]["max_memory_mb"] is None


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_run_script_runs_node(tmp_path, trusted_exec):
    manager = _manager(tmp_path)
    result = manager.execute(
        "run_script",
        {
            "language": "node",
            "code": "const a = new Array(5e6).fill(1); console.log(a.length)",
            "_dont_stop_approved": True,
        },
    )
    assert result["exit_code"] == 0, result["stderr"][-2000:]
    assert result["stdout"].strip() == "5000000"


# --- 5. Don't Stop kit ----------------------------------------------------------


def test_coding_kit_keeps_core_and_hash_named_tools_only():
    from harness.fora.host_context import letter_tool_kit

    rows = [
        {"name": name}
        for name in (
            "read_file", "list_dir", "find_files", "search_code", "search_replace",
            "write_file", "run_script", "create_run", "start_run", "get_run_status",
            "list_runs", "update_run", "delete_run", "web_search", "read_url",
            "update_focus_instructions", "install_package", "list_items_v2", "get_item",
            "create_drawing", "draw_on_drawing", "generate_model", "register_tool",
        )
    ] + [{"name": "github_get_repo", "category": "github"}, {"name": "figma_get_file", "category": "figma"}]
    names = [
        row["name"]
        for row in letter_tool_kit(rows, unlimited=True, coding_kit=True, plugin_ids=["github", "figma"])
    ]
    assert "run_script" in names and "find_files" in names and "read_url" in names
    for dropped in ("install_package", "list_items_v2", "get_item", "create_drawing",
                    "draw_on_drawing", "generate_model", "register_tool",
                    "github_get_repo", "figma_get_file"):
        assert dropped not in names
    named = [
        row["name"]
        for row in letter_tool_kit(rows, selected_ids=["github"], coding_kit=True)
    ]
    assert "github_get_repo" in named and "figma_get_file" not in named
    with_create = [row["name"] for row in letter_tool_kit(rows, coding_kit=True, create_tools=True)]
    assert "register_tool" in with_create


def test_dont_stop_kit_is_a_fraction_of_the_full_registry():
    from harness.fora.backend.services.agent_service import AgentService
    from harness.fora.host_context import letter_tool_kit

    service = AgentService()
    ctx = {"user_id": "u-kit", "dont_stop": True}
    after = service._live_letter_tool_schemas(dict(ctx))
    runtime = service._runtime(user_id="u-kit", project_id=None)
    raw = runtime.tool_manager.get_tool_schemas()
    before = letter_tool_kit(raw, unlimited=True)  # what Don't Stop used to send
    before_chars = len(json.dumps(before))
    after_chars = len(json.dumps(after))
    print(
        f"\nDon't Stop kit: before {len(before)} schemas / {before_chars} chars; "
        f"after {len(after)} schemas / {after_chars} chars"
    )
    names = {row["name"] for row in after}
    assert {"read_file", "search_replace", "run_script", "get_run_status", "find_files"} <= names
    assert not any(name.startswith(("github_", "figma_", "sentry_")) for name in names)
    assert len(after) <= 20
    assert after_chars * 3 < before_chars


# --- 6-10 -----------------------------------------------------------------------


def test_agent_view_drops_audit_keys_only():
    from tools.runtime.tool_audit import agent_view_of_tool_result

    full = {"ok": 1, "_cost": {}, "_action_log": {}, "_truth": {}, "_other": 2}
    assert agent_view_of_tool_result(full) == {"ok": 1, "_other": 2}
    assert "_cost" in full  # the audit copy is untouched
    assert agent_view_of_tool_result("text") == "text"


def test_search_code_context_lines(tmp_path):
    manager = _manager(tmp_path)
    (manager.working_dir / "a.py").write_text("one\ntwo\nNEEDLE\nfour\nfive\n", encoding="utf-8")
    result = manager.execute("search_code", {"pattern": "NEEDLE", "context": 1})
    assert result["count"] == 1
    hit = result["hits"][0]
    assert hit["line"] == 3
    assert hit["before"] == ["two"]
    assert hit["after"] == ["four"]


@pytest.mark.skipif(shutil.which("rg") is None or os.geteuid() == 0, reason="needs rg, non-root")
def test_search_code_keeps_ripgrep_matches_when_one_file_is_unreadable(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    (manager.working_dir / "ok.txt").write_text("NEEDLE here\n", encoding="utf-8")
    locked = manager.working_dir / "locked.txt"
    locked.write_text("NEEDLE hidden\n", encoding="utf-8")
    locked.chmod(0)
    calls: list[str] = []
    original = manager._grep_with_python

    def no_fallback(*args, **kwargs):
        calls.append("python")
        return original(*args, **kwargs)

    monkeypatch.setattr(manager, "_grep_with_python", no_fallback)
    try:
        result = manager.execute("search_code", {"pattern": "NEEDLE"})
    finally:
        locked.chmod(0o644)
    assert calls == [], "rg exit 2 with matches fell back to the slow python scan"
    assert [Path(hit["path"]).name for hit in result["hits"]] == ["ok.txt"]


def test_find_files_matches_glob_inside_scope(tmp_path):
    manager = _manager(tmp_path)
    root = manager.working_dir
    (root / "src" / "deep").mkdir(parents=True)
    (root / "src" / "a.py").write_text("", encoding="utf-8")
    (root / "src" / "deep" / "b.py").write_text("", encoding="utf-8")
    (root / "src" / "c.ts").write_text("", encoding="utf-8")
    (root / "node_modules" / "x").mkdir(parents=True)
    (root / "node_modules" / "x" / "skip.py").write_text("", encoding="utf-8")
    result = manager.execute("find_files", {"pattern": "**/*.py"})
    names = sorted(Path(item).name for item in result["paths"])
    assert names == ["a.py", "b.py"]
    with pytest.raises(ValueError):
        manager.execute("find_files", {"pattern": "../*"})


def test_search_replace_edits_apply_all_or_nothing_and_atomically(tmp_path):
    manager = _manager(tmp_path)
    target = manager.working_dir / "m.py"
    target.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
    ok = manager.execute(
        "search_replace",
        {
            "path": "m.py",
            "edits": [
                {"old_string": "a = 1", "new_string": "a = 10"},
                {"old_string": "c = 3", "new_string": "c = 30"},
            ],
        },
    )
    assert ok["edits_applied"] == 2
    assert target.read_text(encoding="utf-8") == "a = 10\nb = 2\nc = 30\n"
    with pytest.raises(ValueError, match=r"edits\[2\].*No edit was applied"):
        manager.execute(
            "search_replace",
            {
                "path": "m.py",
                "edits": [
                    {"old_string": "b = 2", "new_string": "b = 20"},
                    {"old_string": "missing", "new_string": "x"},
                ],
            },
        )
    assert target.read_text(encoding="utf-8") == "a = 10\nb = 2\nc = 30\n"
    single = manager.execute(
        "search_replace", {"path": "m.py", "old_string": "b = 2", "new_string": "b = 2.5"}
    )
    assert single["replaced"] == 1
    leftovers = [p.name for p in manager.working_dir.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_drawings_note_only_when_a_drawing_is_named(tmp_path, monkeypatch):
    from harness.fora.backend.services import agent_service, drawings_service

    monkeypatch.setattr(
        drawings_service.DrawingsService,
        "list_drawings",
        lambda self, **_kw: [],
    )
    kwargs = dict(user_id="u", project_id="p", session_id="s", access_scope="project")
    assert agent_service._drawings_world_note(text="fix the failing test", **kwargs) == ""
    assert drawings_service.text_mentions_drawing("look at @draw:drw_abc")
    assert agent_service._drawings_world_note(
        text="", context={"attached_drawings": ["drw_abc"]}, **kwargs
    ).startswith("Fora drawings")


def test_dev_api_reload_is_off_unless_asked(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts" / "dev.py"
    spec = importlib.util.spec_from_file_location("dev_wrapper_autonomy", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    monkeypatch.delenv("FORGE_API_RELOAD", raising=False)
    assert module._backend_reload_args() == ()
    monkeypatch.setenv("FORGE_API_RELOAD", "1")
    assert module._backend_reload_args() == module.BACKEND_RELOAD_ARGS


def test_executor_default_tool_timeout_matches_the_host():
    from harness.fora import host_context
    from tools.runtime import tool_executor

    assert tool_executor.DEFAULT_HARNESS_TOOL_TIMEOUT_SECONDS == host_context.DEFAULT_TOOL_TIMEOUT_SECONDS
    assert tool_executor.DONT_STOP_AUTO_APPROVED_TOOLS >= {"run_script", "web_search", "read_url"}
    assert set(tool_executor.DONT_STOP_AUTO_APPROVED_TOOLS) <= set(host_context.DONT_STOP_CORE_TOOL_NAMES)
