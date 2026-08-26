"""Process lifecycle for project-scoped named terminal runs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
from threading import RLock
import time
from typing import Any

from harness.fora.backend.services.run_command import (
    apply_port_to_command,
    extract_run_port,
    format_missing_script_error,
    infer_setup_command,
    is_address_in_use_output,
    missing_module_name,
    missing_script_report,
    normalize_on_setup,
    plan_run_port,
    port_is_listening,
    rewrite_python_module_clis,
)
from system.kernel.sandbox import local_execution_profile_status

_SETUP_TIMEOUT_SECONDS = 180


_STARTUP_WAIT_SECONDS = 0.75
_OUTPUT_TAIL_BYTES = 64_000
_LOCAL_URL_RE = re.compile(
    r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d{2,5})?(?:/[^\s)'\"]*)?",
    re.IGNORECASE,
)
_PORT_RE = re.compile(
    r"(?:http\.server|--port\s+|-p\s+|port\s+|=|PORT=)(\d{2,5})",
    re.IGNORECASE,
)
_SERVER_RUNNING_PORT_RE = re.compile(
    r"(?:listening|running|serving|ready|started)\s+(?:on|at)?\s*(?:port\s*)?(\d{2,5})",
    re.IGNORECASE,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def resolve_python_exe(cwd: Path | str | None) -> str | None:
    """Prefer project venv python under cwd."""
    if not cwd:
        return None
    root = Path(cwd).resolve()
    candidates = []
    if os.name == "nt":
        candidates = [
            root / ".venv" / "Scripts" / "python.exe",
            root / "venv" / "Scripts" / "python.exe",
        ]
    else:
        candidates = [
            root / ".venv" / "bin" / "python",
            root / "venv" / "bin" / "python",
            root / ".venv" / "bin" / "python3",
            root / "venv" / "bin" / "python3",
        ]
    for c in candidates:
        try:
            if c.is_file() or c.is_symlink():
                return str(c if c.exists() else c)
        except OSError:
            continue
    return None


def build_child_env(extra_env: dict[str, Any] | None = None) -> dict[str, str]:
    """Parent env + PATH polish (~/bin, ~/.local/bin, ~/.bun/bin, /usr/local/bin) + optional overrides."""
    env = os.environ.copy()
    extras = [
        str(Path.home() / "bin"),
        str(Path.home() / ".local" / "bin"),
        str(Path.home() / ".bun" / "bin"),
        "/usr/local/bin",
    ]
    path_parts = env.get("PATH", "").split(os.pathsep) if env.get("PATH") else []
    for p in reversed(extras):
        if p and p not in path_parts:
            path_parts.insert(0, p)
    env["PATH"] = os.pathsep.join(path_parts)
    env.setdefault("PYTHONUNBUFFERED", "1")
    if isinstance(extra_env, dict) and extra_env:
        for key, value in extra_env.items():
            if value is not None:
                env[str(key)] = str(value)
    return env


@dataclass
class _ManagedProcess:
    key: tuple[str, str, str]
    process: subprocess.Popen[Any]
    cwd: Path
    command: str
    stdout_path: Path
    stderr_path: Path
    started_at: str
    url: str | None = None


class RunProcessManager:
    """Keep named project commands alive when they start a server or watcher."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._processes: dict[tuple[str, str, str], _ManagedProcess] = {}
        self._last_snapshots: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _key(
        self,
        *,
        user_id: str | None,
        project_id: str,
        run_id: str,
    ) -> tuple[str, str, str]:
        return (
            str(user_id or "local").strip() or "local",
            str(project_id).strip(),
            str(run_id).strip(),
        )

    def _read_tail(self, path: Path) -> str:
        try:
            with path.open("rb") as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - _OUTPUT_TAIL_BYTES))
                return handle.read().decode("utf-8", errors="replace")
        except OSError:
            return ""

    def _normalize_command(self, command: str, cwd: Path) -> tuple[str, str | None]:
        """Translate the old Windows `start file` command on POSIX, rewrite module CLIs, resolve venv python."""
        source = str(command or "").strip()
        if not source:
            return source, None

        # Handle legacy "start <file>" on non-Windows
        if os.name != "nt":
            try:
                tokens = shlex.split(source)
            except ValueError:
                tokens = []
            if tokens and tokens[0].lower() == "start":
                targets = [token for token in tokens[1:] if token]
                if targets and targets[0] == "":
                    targets = targets[1:]
                if targets:
                    target = targets[-1]
                    if target.startswith(("http://", "https://")):
                        url = target
                        open_target = target
                    else:
                        path = (cwd / target).resolve()
                        url = path.as_uri()
                        open_target = str(path)
                    opener = shutil.which("xdg-open") or "xdg-open"
                    return f"{shlex.quote(opener)} {shlex.quote(open_target)}", url

        source = rewrite_python_module_clis(source)

        # Python venv resolution
        venv_py = resolve_python_exe(cwd)
        if venv_py:
            # Replace leading python/python3/py with project venv
            source = re.sub(
                r"^(python3?|py)(\s+)",
                lambda m: shlex.quote(venv_py) + m.group(2),
                source,
                count=1,
                flags=re.IGNORECASE,
            )
        elif os.name != "nt":
            # On Linux/POSIX without a venv, bare "python" -> "python3"
            source = re.sub(r"^python(\s+)", r"python3\1", source, count=1)

        return source, None

    def _detect_url(self, command: str, stdout: str, stderr: str = "") -> str | None:
        combined = f"{stdout}\n{stderr}"
        match = _LOCAL_URL_RE.search(combined)
        if match:
            raw_url = match.group(0).rstrip(".,)'\"")
            # Replace 0.0.0.0 with 127.0.0.1 for browser opening
            return re.sub(r"://0\.0\.0\.0", "://127.0.0.1", raw_url)

        server_match = _SERVER_RUNNING_PORT_RE.search(combined)
        if server_match:
            port = server_match.group(1)
            return f"http://127.0.0.1:{port}/"

        port_match = _PORT_RE.search(command) or _PORT_RE.search(combined)
        if port_match:
            return f"http://127.0.0.1:{port_match.group(1)}/"
        return None

    def _open_browser(self, url: str) -> None:
        if os.name == "nt":
            try:
                os.startfile(url)  # type: ignore[attr-defined]
            except OSError:
                return
            return
        opener = shutil.which("open") if sys_platform_is_macos() else shutil.which("xdg-open")
        if not opener:
            return
        try:
            subprocess.Popen(
                [opener, url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            return

    def _snapshot(self, managed: _ManagedProcess) -> dict[str, Any]:
        stdout = self._read_tail(managed.stdout_path)
        stderr = self._read_tail(managed.stderr_path)
        returncode = managed.process.poll()
        if returncode is None:
            status = "running"
            exit_code = None
        else:
            status = "completed" if returncode == 0 else "failed"
            exit_code = int(returncode)
        url = managed.url or self._detect_url(managed.command, stdout, stderr)
        return {
            "status": status,
            "exit_code": exit_code,
            "stdout": stdout,
            "stderr": stderr,
            "process_id": managed.process.pid if returncode is None else None,
            "url": url,
            "cwd": str(managed.cwd),
            "command": managed.command,
            "started_at": managed.started_at,
            "completed_at": None if returncode is None else _utc_now(),
        }

    def get_status(
        self,
        *,
        run_id: str,
        user_id: str | None,
        project_id: str,
    ) -> dict[str, Any] | None:
        key = self._key(user_id=user_id, project_id=project_id, run_id=run_id)
        with self._lock:
            managed = self._processes.get(key)
            if managed is not None:
                snap = self._snapshot(managed)
                if snap["status"] != "running":
                    self._last_snapshots[key] = snap
                    self._processes.pop(key, None)
                return snap
            return self._last_snapshots.get(key)

    def _failed_snapshot(
        self,
        *,
        cwd: Path,
        command: str,
        stderr: str,
        exit_code: int = 1,
        status: str = "failed",
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": status,
            "exit_code": exit_code,
            "stdout": "",
            "stderr": stderr,
            "process_id": None,
            "url": None,
            "cwd": str(cwd),
            "command": command,
            "started_at": _utc_now(),
            "completed_at": _utc_now(),
        }
        if extra:
            payload.update(extra)
        return payload

    def _run_setup_command(
        self,
        command: str,
        *,
        cwd: Path,
        env: dict[str, str],
    ) -> tuple[int, str, str]:
        try:
            completed = subprocess.run(
                ["/bin/sh", "-c", command] if os.name != "nt" else ["cmd", "/c", command],
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                timeout=_SETUP_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or "Setup timed out."
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            return 124, str(stdout), str(stderr)
        except OSError as exc:
            return 1, "", str(exc)
        return int(completed.returncode), completed.stdout or "", completed.stderr or ""

    def _reused_running(
        self,
        *,
        cwd: Path,
        command: str,
        port: int,
        key: tuple[str, str, str],
    ) -> dict[str, Any]:
        url = f"http://127.0.0.1:{int(port)}/"
        self._open_browser(url)
        reused = {
            "status": "running",
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "process_id": None,
            "url": url,
            "cwd": str(cwd),
            "command": command,
            "started_at": _utc_now(),
            "completed_at": None,
            "reused_existing": True,
        }
        with self._lock:
            self._last_snapshots[key] = reused
        return reused

    def start_or_get(
        self,
        *,
        run_id: str,
        user_id: str | None,
        project_id: str,
        command: str,
        cwd: Path,
        log_root: Path | None = None,
        setup: str | None = None,
        on_setup: str | None = None,
        approve_setup: bool = False,
        _setup_attempted: bool = False,
        _port_retry: bool = False,
        extra_env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        profile = local_execution_profile_status()
        if not profile["enabled"]:
            return {
                "status": "failed",
                "exit_code": 126,
                "stdout": "",
                "stderr": profile["local_script_execution"]["blocked_reason"],
                "process_id": None,
                "url": None,
                "cwd": str(cwd),
                "command": str(command),
                "started_at": _utc_now(),
                "completed_at": _utc_now(),
            }

        root = Path(cwd).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise ValueError(f"Run working directory does not exist: {root}")
        key = self._key(user_id=user_id, project_id=project_id, run_id=run_id)
        with self._lock:
            existing = self._processes.get(key)
            if existing is not None and existing.process.poll() is None:
                snap = self._snapshot(existing)
                url = snap.get("url")
                if isinstance(url, str) and url.startswith(("http://", "https://")):
                    self._open_browser(url)
                return snap
            if existing is not None:
                self._processes.pop(key, None)

            normalized, legacy_url = self._normalize_command(command, root)
            missing = missing_script_report(normalized, root) or missing_script_report(
                command, root
            )
            if missing:
                return self._failed_snapshot(
                    cwd=root,
                    command=normalized,
                    stderr=format_missing_script_error(missing),
                    exit_code=2,
                )

            planned_port: int | None = None
            plan_env: dict[str, str] = {}
            if extra_env:
                plan_env.update(
                    {str(k): str(v) for k, v in extra_env.items() if v is not None}
                )
            forced_port = None
            if plan_env.get("PORT"):
                try:
                    forced_port = int(plan_env["PORT"])
                except ValueError:
                    forced_port = None
            if forced_port:
                normalized = apply_port_to_command(normalized, forced_port)
                planned_port = forced_port
            else:
                named_port = extract_run_port(command)
                if named_port and port_is_listening(named_port):
                    return self._reused_running(
                        cwd=root,
                        command=normalized,
                        port=named_port,
                        key=key,
                    )
                plan = plan_run_port(normalized, root)
                if plan.action == "reuse" and plan.port:
                    return self._reused_running(
                        cwd=root,
                        command=normalized,
                        port=plan.port,
                        key=key,
                    )
                planned_port = plan.port
                plan_env.update(plan.env)
                if planned_port:
                    normalized = apply_port_to_command(normalized, planned_port)

            log_dir = Path(log_root or (root / ".fora" / "runs")).expanduser().resolve()
            log_dir.mkdir(parents=True, exist_ok=True)
            safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", run_id)
            stdout_path = log_dir / f"{safe_id}.stdout.log"
            stderr_path = log_dir / f"{safe_id}.stderr.log"
            stdout_handle = stdout_path.open("w", encoding="utf-8")
            stderr_handle = stderr_path.open("w", encoding="utf-8")
            child_env = build_child_env(plan_env or None)
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
            try:
                process = subprocess.Popen(
                    ["/bin/sh", "-c", normalized] if os.name != "nt" else ["cmd", "/c", normalized],
                    cwd=str(root),
                    env=child_env,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    stdin=subprocess.DEVNULL,
                    creationflags=creationflags,
                    start_new_session=os.name != "nt",
                )
            finally:
                stdout_handle.close()
                stderr_handle.close()
            hint_url = legacy_url
            if planned_port:
                hint_url = f"http://127.0.0.1:{int(planned_port)}/"
            managed = _ManagedProcess(
                key=key,
                process=process,
                cwd=root,
                command=normalized,
                stdout_path=stdout_path,
                stderr_path=stderr_path,
                started_at=_utc_now(),
                url=hint_url,
            )
            self._processes[key] = managed

        deadline = time.monotonic() + _STARTUP_WAIT_SECONDS
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        snapshot = self._snapshot(managed)
        with self._lock:
            self._last_snapshots[key] = snapshot
            if snapshot["status"] == "running":
                url = snapshot.get("url")
                if isinstance(url, str) and url.startswith(("http://", "https://")):
                    self._open_browser(url)
                return snapshot
            self._processes.pop(key, None)

        combined = f"{snapshot.get('stdout', '')}\n{snapshot.get('stderr', '')}"
        if is_address_in_use_output(combined):
            explicit = extract_run_port(command) or extract_run_port(normalized)
            if explicit and port_is_listening(explicit):
                return self._reused_running(
                    cwd=root, command=normalized, port=explicit, key=key
                )
            plan = plan_run_port(normalized, root, output=combined)
            if plan.action == "reuse" and plan.port:
                return self._reused_running(
                    cwd=root, command=normalized, port=plan.port, key=key
                )
            if not _port_retry and plan.env.get("PORT"):
                return self.start_or_get(
                    run_id=run_id,
                    user_id=user_id,
                    project_id=project_id,
                    command=command,
                    cwd=root,
                    log_root=log_root,
                    setup=setup,
                    on_setup=on_setup,
                    approve_setup=approve_setup,
                    _setup_attempted=_setup_attempted,
                    _port_retry=True,
                    extra_env=plan.env,
                )

        module_name = missing_module_name(combined)
        needs_setup = bool(module_name) or int(
            snapshot.get("exit_code") or 0
        ) == 127 or "modulenotfounderror" in combined.lower()
        if needs_setup and not _setup_attempted:
            policy = normalize_on_setup(on_setup)
            setup_cmd = str(setup or "").strip() or (
                infer_setup_command(
                    root, missing_module=module_name, command=normalized
                )
                or ""
            )
            if setup_cmd:
                if policy == "never":
                    snapshot["stderr"] = (
                        f"{snapshot.get('stderr', '')}\n"
                        f"Dependencies missing ({module_name or 'package'}). "
                        "on_setup=never, so Fora did not install."
                    ).strip()
                    return snapshot
                if policy == "ask" and not approve_setup:
                    blocked = {
                        **snapshot,
                        "status": "blocked",
                        "setup_needed": True,
                        "setup_command": setup_cmd,
                    }
                    with self._lock:
                        self._last_snapshots[key] = blocked
                    return blocked
                setup_code, setup_out, setup_err = self._run_setup_command(
                    setup_cmd, cwd=root, env=child_env
                )
                if setup_code != 0:
                    snapshot["stderr"] = (
                        f"{snapshot.get('stderr', '')}\n"
                        f"[setup] {setup_cmd}\n{setup_out}\n{setup_err}"
                    ).strip()
                    return snapshot
                return self.start_or_get(
                    run_id=run_id,
                    user_id=user_id,
                    project_id=project_id,
                    command=command,
                    cwd=root,
                    log_root=log_root,
                    setup=setup_cmd,
                    on_setup=policy,
                    approve_setup=True,
                    _setup_attempted=True,
                )
        return snapshot

    def stop(
        self,
        *,
        run_id: str,
        user_id: str | None,
        project_id: str,
    ) -> dict[str, Any]:
        key = self._key(user_id=user_id, project_id=project_id, run_id=run_id)
        with self._lock:
            managed = self._processes.pop(key, None)
        if managed is None or managed.process.poll() is not None:
            snap = self._last_snapshots.get(key)
            if snap:
                snap["status"] = "stopped"
                return snap
            return {
                "status": "stopped",
                "exit_code": None,
                "stdout": "",
                "stderr": "No active process for this run.",
                "process_id": None,
                "url": None,
                "cwd": str(managed.cwd) if managed else "",
                "command": managed.command if managed else "",
                "started_at": managed.started_at if managed else _utc_now(),
                "completed_at": _utc_now(),
            }
        try:
            if os.name != "nt":
                os.killpg(managed.process.pid, signal.SIGTERM)
            else:
                managed.process.terminate()
            managed.process.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            try:
                if os.name != "nt":
                    os.killpg(managed.process.pid, signal.SIGKILL)
                else:
                    managed.process.kill()
                managed.process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        snapshot = self._snapshot(managed)
        snapshot["status"] = "stopped"
        with self._lock:
            self._last_snapshots[key] = snapshot
        return snapshot


def sys_platform_is_macos() -> bool:
    return os.sys.platform == "darwin"


_RUN_PROCESS_MANAGER = RunProcessManager()


def get_run_process_manager() -> RunProcessManager:
    return _RUN_PROCESS_MANAGER


__all__ = [
    "RunProcessManager",
    "get_run_process_manager",
    "resolve_python_exe",
    "build_child_env",
    "infer_setup_command",
    "is_address_in_use_output",
    "missing_module_name",
    "missing_script_report",
    "normalize_on_setup",
    "rewrite_python_module_clis",
]
