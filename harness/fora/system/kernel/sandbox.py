"""Sandboxed script execution utilities for JuLia."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import IO, Any, Dict, List, Optional

from system.kernel.paths import USER_CACHE_ROOT, ensure_canonical_roots


def _is_truthy_env(name: str) -> bool:
    token = str(os.getenv(name, "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


TRUSTED_DEV_EXECUTION_ENV = "JULIA_TRUSTED_DEV_EXECUTION"
LEGACY_UNSAFE_SANDBOX_ENV = "JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX"
TRUSTED_DEV_DISABLE_ENV = "JULIA_DISABLE_TRUSTED_DEV_EXECUTION"


def local_execution_profile_status(
    *,
    network_enabled: bool | None = None,
) -> Dict[str, Any]:
    """Return the active local execution profile without exposing secrets."""

    trusted_flag = _is_truthy_env(TRUSTED_DEV_EXECUTION_ENV)
    legacy_flag = _is_truthy_env(LEGACY_UNSAFE_SANDBOX_ENV)
    disabled_flag = _is_truthy_env(TRUSTED_DEV_DISABLE_ENV)
    enabled = bool((trusted_flag or legacy_flag) and not disabled_flag)
    source_flags: List[str] = []
    if trusted_flag:
        source_flags.append(TRUSTED_DEV_EXECUTION_ENV)
    if legacy_flag:
        source_flags.append(LEGACY_UNSAFE_SANDBOX_ENV)

    if disabled_flag:
        status = "paused"
        blocked_reason = (
            "Trusted dev local execution is paused by "
            f"{TRUSTED_DEV_DISABLE_ENV}=1."
        )
    elif enabled:
        status = "active"
        blocked_reason = ""
    else:
        status = "disabled"
        blocked_reason = (
            "Local script execution is disabled by default because it is not "
            "OS-isolated. Start the trusted dev profile with "
            f"{TRUSTED_DEV_EXECUTION_ENV}=1 in a trusted local environment."
        )

    return {
        "schema": "forge_execution_profile_v1",
        "profile_id": "trusted_dev" if enabled else "local_execution_disabled",
        "status": status,
        "enabled": enabled,
        "trusted_dev": enabled,
        "os_isolated": False,
        "source_flags": source_flags,
        "network_enabled": bool(network_enabled) if network_enabled is not None else False,
        "local_script_execution": {
            "available": enabled,
            "blocked_reason": blocked_reason,
        },
        "dynamic_handler_execution": {
            "available": enabled,
            "blocked_reason": blocked_reason,
        },
        "controls": {
            "enable_env": TRUSTED_DEV_EXECUTION_ENV,
            "legacy_enable_env": LEGACY_UNSAFE_SANDBOX_ENV,
            "pause_or_kill_env": TRUSTED_DEV_DISABLE_ENV,
        },
    }


RESULT_PREFIX = "JULIA_RESULT:"
LEGACY_RESULT_PREFIX = "VFORGE_RESULT:"
logger = logging.getLogger(__name__)

# Bytes of each output stream kept in memory (half head, half tail). A script
# that printed 60 MB used to be held whole, copied by splitlines(), deep-copied
# into the observation record and JSON-dumped again; the letter wire keeps 64 KB.
STREAM_CAPTURE_CAP = 1_000_000
_PIPE_READ_BYTES = 64 * 1024
_PIPE_DRAIN_JOIN_SECONDS = 3.0
# A result line longer than this is not tracked (it could not be kept whole).
_RESULT_LINE_MAX_BYTES = 1_000_000
_RESULT_MARKERS = (b"JULIA_RESULT:", b"VFORGE_RESULT:")


class _BoundedPipe:
    """Drain a byte pipe on a thread; keep its head and tail, count the rest."""

    def __init__(self, pipe: Optional[IO[bytes]], cap_bytes: int = STREAM_CAPTURE_CAP) -> None:
        self._pipe = pipe
        self._half = max(1, int(cap_bytes) // 2)
        self._head = bytearray()
        self._tail = bytearray()
        self._dropped = 0
        # The last complete line carrying a result marker, kept whole even when
        # truncation drops the middle of the stream (it is usually the final line).
        self._line = bytearray()
        self._line_over = False
        self._result_line: Optional[bytes] = None
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._drain, daemon=True)
        if pipe is not None:
            self._thread.start()

    def _drain(self) -> None:
        pipe = self._pipe
        if pipe is None:
            return
        reader = getattr(pipe, "read1", None) or pipe.read
        try:
            while True:
                chunk = reader(_PIPE_READ_BYTES)
                if not chunk:
                    break
                with self._lock:
                    self._scan_lines(chunk)
                    room = self._half - len(self._head)
                    if room > 0:
                        self._head.extend(chunk[:room])
                        chunk = chunk[room:]
                    if chunk:
                        self._tail.extend(chunk)
                        extra = len(self._tail) - self._half
                        if extra > 0:
                            del self._tail[:extra]
                            self._dropped += extra
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                self._end_line()
            try:
                pipe.close()
            except (OSError, ValueError):
                pass

    def _end_line(self) -> None:
        if not self._line_over:
            line = bytes(self._line).rstrip(b"\r")
            if any(marker in line for marker in _RESULT_MARKERS):
                self._result_line = line
        self._line.clear()
        self._line_over = False

    def _scan_lines(self, data: bytes) -> None:
        start = 0
        while True:
            newline = data.find(b"\n", start)
            end = len(data) if newline < 0 else newline
            if not self._line_over:
                self._line.extend(data[start:end])
                if len(self._line) > _RESULT_LINE_MAX_BYTES:
                    self._line.clear()
                    self._line_over = True
            if newline < 0:
                return
            self._end_line()
            start = newline + 1

    def join(self, timeout: float) -> None:
        if self._thread.is_alive():
            self._thread.join(timeout)

    def text(self) -> str:
        with self._lock:
            head = bytes(self._head)
            tail = bytes(self._tail)
            dropped = self._dropped
            result_line = self._result_line
        out = head.decode("utf-8", errors="replace")
        if dropped:
            out += f"\n… [{dropped} bytes of output dropped by the sandbox] …\n"
        out += tail.decode("utf-8", errors="replace")
        if dropped and result_line is not None and result_line not in tail:
            # Truncation cut through the result line: put it back, whole, last.
            out += "\n" + result_line.decode("utf-8", errors="replace") + "\n"
        # Same newline handling as the text-mode pipes this replaced.
        return out.replace("\r\n", "\n").replace("\r", "\n")


def _kill_process_tree(proc: "subprocess.Popen[bytes]", own_session: bool) -> None:
    """Kill the script and, when it leads its own session, every process in it."""
    if own_session and os.name != "nt":
        import signal

        try:
            os.killpg(proc.pid, signal.SIGKILL)
            return
        except (ProcessLookupError, PermissionError, OSError):
            pass
    try:
        proc.kill()
    except OSError:
        pass


@dataclass
class ExecutionResult:
    """Result payload returned by SandboxManager.execute."""

    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool = False
    duration_seconds: float = 0.0
    language: str = "python"
    result: Any = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return (not self.timed_out) and self.exit_code == 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "timed_out": bool(self.timed_out),
            "exit_code": int(self.exit_code),
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_seconds": float(self.duration_seconds),
            "language": self.language,
            "result": self.result,
            "metadata": dict(self.metadata),
        }


class SandboxManager:
    """Executes Python/Shell/Node scripts in an isolated temporary directory."""

    SUPPORTED_LANGUAGES = {"python", "shell", "node"}

    def __init__(
        self,
        root_dir: Optional[Path] = None,
        *,
        keep_temp: bool = False,
        allow_network_default: bool = False,
    ):
        ensure_canonical_roots()
        base = root_dir or (USER_CACHE_ROOT / "temp_scripts")
        self.root_dir = Path(base).expanduser().resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.keep_temp = bool(keep_temp)
        self.allow_network_default = bool(allow_network_default)

    def execute(
        self,
        code: str,
        language: str = "python",
        timeout_seconds: int = 30,
        max_memory_mb: int = 512,
        allowed_paths: Optional[List[Path]] = None,
        env: Optional[Dict[str, str]] = None,
        network_enabled: Optional[bool] = None,
        compute: Optional[Dict[str, Any]] = None,
        inherit_env: bool = True,
        cwd: Optional[Path] = None,
        resource_limits: bool = True,
    ) -> ExecutionResult:
        """Run code in an isolated subprocess and return structured execution output.

        The script runs in its own session (process group); on timeout the whole
        group is killed, so a shell script's children (a test runner, a server it
        started) die with it. ``resource_limits=False`` skips the POSIX
        address-space and CPU rlimits (a 512 MB RLIMIT_AS crashes node and numpy);
        the wall-clock timeout always applies.
        """
        started = time.perf_counter()

        source = str(code or "")
        if not source.strip():
            return ExecutionResult(
                stdout="",
                stderr="No code provided",
                exit_code=2,
                timed_out=False,
                duration_seconds=0.0,
                language=str(language or "python"),
                result=None,
            )

        lang = self._normalize_language(language)
        if lang not in self.SUPPORTED_LANGUAGES:
            return ExecutionResult(
                stdout="",
                stderr=f"Unsupported language: {language}",
                exit_code=2,
                timed_out=False,
                duration_seconds=0.0,
                language=str(language or "python"),
                result=None,
            )

        profile_status = local_execution_profile_status()
        if not profile_status["enabled"]:
            return ExecutionResult(
                stdout="",
                stderr=profile_status["local_script_execution"]["blocked_reason"],
                exit_code=126,
                timed_out=False,
                duration_seconds=0.0,
                language=lang,
                result=None,
                metadata={
                    "execution_disabled": True,
                    "execution_profile": profile_status,
                },
            )

        run_dir = Path(tempfile.mkdtemp(prefix="run_", dir=self.root_dir)).resolve()
        compute_overrides = compute if isinstance(compute, dict) else {}
        timeout_raw = compute_overrides.get("timeout_seconds", timeout_seconds)
        memory_raw = compute_overrides.get(
            "memory_mb",
            compute_overrides.get("max_memory_mb", max_memory_mb),
        )
        timeout = max(1, int(timeout_raw or 30))
        max_memory = max(32, int(memory_raw or 512))
        network_on = (
            self.allow_network_default
            if network_enabled is None
            else bool(network_enabled)
        )

        allowed = self._normalize_allowed_paths(run_dir, allowed_paths)
        try:
            execution_cwd = self._normalize_execution_cwd(run_dir, cwd, allowed)
        except (OSError, PermissionError, ValueError) as exc:
            if not self.keep_temp:
                shutil.rmtree(run_dir, ignore_errors=True)
            return ExecutionResult(
                stdout="",
                stderr=str(exc),
                exit_code=2,
                timed_out=False,
                duration_seconds=max(0.0, time.perf_counter() - started),
                language=lang,
                result=None,
                metadata={"run_dir": str(run_dir)},
            )
        metadata: Dict[str, Any] = {
            "run_dir": str(run_dir),
            "cwd": str(execution_cwd),
            "timeout_seconds": timeout,
            "max_memory_mb": max_memory if resource_limits else None,
            "network_enabled": bool(network_on),
            "allowed_paths": [str(path) for path in allowed],
            "execution_profile": local_execution_profile_status(
                network_enabled=network_on
            ),
        }

        if inherit_env:
            child_env = dict(os.environ)
        else:
            preserved_keys = {
                "COMSPEC",
                "HOME",
                "HOMEDRIVE",
                "HOMEPATH",
                "LANG",
                "PATH",
                "PATHEXT",
                "SYSTEMROOT",
                "TEMP",
                "TMP",
                "USERPROFILE",
                "WINDIR",
            }
            child_env = {
                key: value
                for key, value in os.environ.items()
                if key.upper() in preserved_keys
            }
        child_env.update({str(k): str(v) for k, v in dict(env or {}).items()})
        child_env["PYTHONIOENCODING"] = "utf-8"
        child_env["JULIA_NO_NETWORK"] = "0" if network_on else "1"
        child_env["VFORGE_NO_NETWORK"] = "0" if network_on else "1"

        script_path: Path
        command: List[str]
        if lang == "python":
            script_path = run_dir / "run.py"
            wrapped = self._build_python_wrapper(source, allowed, network_on)
            script_path.write_text(wrapped, encoding="utf-8")
            command = [sys.executable, str(script_path)]
        elif lang == "shell":
            if os.name == "nt":
                script_path = run_dir / "run.cmd"
                script_path.write_text(source, encoding="utf-8")
                command = ["cmd", "/c", str(script_path)]
            else:
                script_path = run_dir / "run.sh"
                script_path.write_text(source, encoding="utf-8")
                command = ["/bin/sh", str(script_path)]
        else:
            script_path = run_dir / "run.js"
            script_path.write_text(source, encoding="utf-8")
            command = ["node", str(script_path)]

        metadata["script_path"] = str(script_path)

        timed_out = False
        stdout = ""
        stderr = ""
        exit_code = 1

        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        preexec_fn = (
            self._build_posix_limits(max_memory, timeout) if resource_limits else None
        )
        new_session = os.name != "nt"

        proc: Optional[subprocess.Popen[bytes]] = None
        job_handle = None
        try:
            proc = subprocess.Popen(
                command,
                cwd=str(execution_cwd),
                env=child_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creationflags,
                preexec_fn=preexec_fn,
                start_new_session=new_session,
            )

            if os.name == "nt":
                job_handle = self._apply_windows_memory_limit(proc.pid, max_memory)

            # Bounded capture: drain both pipes so the child never blocks on a
            # full pipe, but keep only head + tail of each in memory.
            out_pipe = _BoundedPipe(proc.stdout)
            err_pipe = _BoundedPipe(proc.stderr)
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_process_tree(proc, new_session)
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
            # A grandchild can keep a pipe open after the child exits; stop
            # waiting after a short drain (the daemon reader keeps it bounded).
            out_pipe.join(_PIPE_DRAIN_JOIN_SECONDS)
            err_pipe.join(_PIPE_DRAIN_JOIN_SECONDS)
            stdout = out_pipe.text()
            stderr = err_pipe.text()

            exit_code = int(proc.returncode if proc.returncode is not None else 1)
            if timed_out and exit_code == 0:
                exit_code = 124
        except FileNotFoundError as exc:
            stderr = str(exc)
            exit_code = 127
        except Exception as exc:
            stderr = str(exc)
            exit_code = 1
        finally:
            _ = job_handle

        duration = max(0.0, time.perf_counter() - started)
        parsed = self._extract_structured_result(stdout, stderr)

        result = ExecutionResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            timed_out=timed_out,
            duration_seconds=duration,
            language=lang,
            result=parsed,
            metadata=metadata,
        )

        if not self.keep_temp:
            shutil.rmtree(run_dir, ignore_errors=True)

        return result

    def _normalize_language(self, language: str) -> str:
        token = str(language or "python").strip().lower()
        if token in {"py", "python3"}:
            return "python"
        if token in {"sh", "bash", "cmd", "powershell", "ps1"}:
            return "shell"
        if token in {"js", "javascript", "nodejs"}:
            return "node"
        return token

    def _normalize_allowed_paths(
        self,
        run_dir: Path,
        allowed_paths: Optional[List[Path]],
    ) -> List[Path]:
        roots = [run_dir.resolve()]
        for raw in list(allowed_paths or []):
            try:
                path = Path(raw).expanduser().resolve()
            except Exception:
                continue
            if path not in roots:
                roots.append(path)
        return roots

    def _normalize_execution_cwd(
        self,
        run_dir: Path,
        cwd: Optional[Path],
        allowed_paths: List[Path],
    ) -> Path:
        if cwd is None:
            return run_dir.resolve()
        target = Path(cwd).expanduser().resolve()
        if not target.exists() or not target.is_dir():
            raise ValueError("Sandbox cwd must be an existing directory")
        for root in allowed_paths:
            try:
                target.relative_to(root)
                return target
            except ValueError:
                continue
        raise PermissionError(f"Sandbox cwd is outside allowed paths: {target}")

    def _build_python_wrapper(
        self,
        code: str,
        allowed_paths: List[Path],
        network_enabled: bool,
    ) -> str:
        encoded = base64.b64encode(code.encode("utf-8")).decode("ascii")
        allowed_json = json.dumps([str(path) for path in allowed_paths])
        no_network = "0" if network_enabled else "1"

        return f"""import base64
import builtins
import json
import os
import pathlib
import socket
import subprocess
import traceback

RESULT_PREFIX = {RESULT_PREFIX!r}
ALLOWED_PATHS = [pathlib.Path(item).resolve() for item in json.loads({allowed_json!r})]
NO_NETWORK = {no_network!r} == "1"


def _resolve_path(value):
    return pathlib.Path(value).expanduser().resolve()


def _is_allowed(path_obj):
    for root in ALLOWED_PATHS:
        try:
            path_obj.relative_to(root)
            return True
        except Exception:
            continue
    return False


_real_open = builtins.open
_real_os_open = os.open
_real_os_remove = os.remove
_real_os_unlink = os.unlink
_real_os_rename = os.rename
_real_os_replace = os.replace
_real_os_mkdir = os.mkdir
_real_os_makedirs = os.makedirs
_real_os_rmdir = os.rmdir
_real_os_removedirs = os.removedirs
_real_os_chdir = os.chdir


def _guarded_open(file, *args, **kwargs):
    mode = kwargs.get("mode")
    if mode is None and args:
        mode = args[0]
    mode = str(mode or "r")

    target = _resolve_path(file)
    if not _is_allowed(target):
        raise PermissionError(f"Sandbox filesystem restriction: {{target}}")
    if any(flag in mode for flag in ("w", "a", "x", "+")):
        target.parent.mkdir(parents=True, exist_ok=True)
    return _real_open(target, *args, **kwargs)


builtins.open = _guarded_open


def _guarded_path(value):
    target = _resolve_path(value)
    if not _is_allowed(target):
        raise PermissionError(f"Sandbox filesystem restriction: {{target}}")
    return target


def _patch_os_filesystem():
    def _open(path, flags, mode=0o777, *, dir_fd=None):
        if dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_open(_guarded_path(path), flags, mode)

    def _remove(path, *, dir_fd=None):
        if dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_remove(_guarded_path(path))

    def _unlink(path, *, dir_fd=None):
        if dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_unlink(_guarded_path(path))

    def _rename(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
        if src_dir_fd is not None or dst_dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_rename(_guarded_path(src), _guarded_path(dst))

    def _replace(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
        if src_dir_fd is not None or dst_dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_replace(_guarded_path(src), _guarded_path(dst))

    def _mkdir(path, mode=0o777, *, dir_fd=None):
        if dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_mkdir(_guarded_path(path), mode)

    def _makedirs(name, mode=0o777, exist_ok=False):
        return _real_os_makedirs(_guarded_path(name), mode=mode, exist_ok=exist_ok)

    def _rmdir(path, *, dir_fd=None):
        if dir_fd is not None:
            raise PermissionError("Sandbox filesystem restriction: dir_fd is not allowed")
        return _real_os_rmdir(_guarded_path(path))

    def _removedirs(name):
        return _real_os_removedirs(_guarded_path(name))

    def _chdir(path):
        return _real_os_chdir(_guarded_path(path))

    os.open = _open
    os.remove = _remove
    os.unlink = _unlink
    os.rename = _rename
    os.replace = _replace
    os.mkdir = _mkdir
    os.makedirs = _makedirs
    os.rmdir = _rmdir
    os.removedirs = _removedirs
    os.chdir = _chdir


def _patch_process_execution():
    def _blocked(*_args, **_kwargs):
        raise PermissionError("Sandbox process execution disabled")

    os.system = _blocked
    os.popen = _blocked
    if hasattr(os, "startfile"):
        os.startfile = _blocked
    for name in (
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnlpe",
        "spawnv",
        "spawnve",
        "spawnvp",
        "spawnvpe",
    ):
        if hasattr(os, name):
            setattr(os, name, _blocked)

    subprocess.Popen = _blocked
    subprocess.call = _blocked
    subprocess.check_call = _blocked
    subprocess.check_output = _blocked
    subprocess.run = _blocked


def _patch_pathlib():
    def _path_open(self, *a, **k):
        return _guarded_open(self, *a, **k)

    def _path_read_text(self, encoding="utf-8", errors="strict"):
        with _guarded_open(self, mode="r", encoding=encoding, errors=errors) as handle:
            return handle.read()

    def _path_write_text(self, data, encoding="utf-8", errors="strict"):
        with _guarded_open(self, mode="w", encoding=encoding, errors=errors) as handle:
            return handle.write(data)

    def _path_read_bytes(self):
        with _guarded_open(self, mode="rb") as handle:
            return handle.read()

    def _path_write_bytes(self, data):
        with _guarded_open(self, mode="wb") as handle:
            return handle.write(data)

    pathlib.Path.open = _path_open
    pathlib.Path.read_text = _path_read_text
    pathlib.Path.write_text = _path_write_text
    pathlib.Path.read_bytes = _path_read_bytes
    pathlib.Path.write_bytes = _path_write_bytes


def _patch_network():
    if not NO_NETWORK:
        return

    def _blocked(*_args, **_kwargs):
        raise OSError("Network access disabled in sandbox")

    class _BlockedSocket(socket.socket):
        def connect(self, *_args, **_kwargs):
            raise OSError("Network access disabled in sandbox")

        def connect_ex(self, *_args, **_kwargs):
            raise OSError("Network access disabled in sandbox")

    socket.socket = _BlockedSocket
    socket.create_connection = _blocked


_patch_pathlib()
_patch_os_filesystem()
_patch_process_execution()
_patch_network()

payload = base64.b64decode({encoded!r}).decode("utf-8")
scope = {{"__name__": "__main__"}}
try:
    exec(compile(payload, "<sandbox>", "exec"), scope, scope)
except SystemExit:
    raise
except Exception:
    traceback.print_exc()
    raise
"""

    def _build_posix_limits(self, max_memory_mb: int, timeout_seconds: int):
        if os.name == "nt":
            return None
        try:
            import resource
        except ImportError:
            return None

        memory_bytes = max(32, int(max_memory_mb)) * 1024 * 1024
        cpu_seconds = max(1, int(timeout_seconds) + 1)

        def _apply_limits() -> None:
            try:
                resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
            except (OSError, ValueError) as exc:
                logger.debug("Unable to apply address-space limit: %s", exc)
            try:
                resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
            except (OSError, ValueError) as exc:
                logger.debug("Unable to apply CPU limit: %s", exc)

        return _apply_limits

    def _apply_windows_memory_limit(self, pid: int, max_memory_mb: int):
        if os.name != "nt":
            return None
        try:
            import win32api
            import win32con
            import win32job
        except Exception:
            return None

        try:
            job = win32job.CreateJobObject(None, "")
            if not job:
                return None
            job_handle = int(job)
            info = win32job.QueryInformationJobObject(
                job_handle,
                win32job.JobObjectExtendedLimitInformation,
            )
            flags = info["BasicLimitInformation"].get("LimitFlags", 0)
            flags |= win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
            info["BasicLimitInformation"]["LimitFlags"] = flags
            info["ProcessMemoryLimit"] = int(max_memory_mb) * 1024 * 1024
            win32job.SetInformationJobObject(
                job_handle,
                win32job.JobObjectExtendedLimitInformation,
                info,
            )
            handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
            if not handle:
                return None
            process_handle = int(handle)
            win32job.AssignProcessToJobObject(job_handle, process_handle)
            return job_handle
        except Exception:
            return None

    def _extract_structured_result(self, stdout: str, stderr: str) -> Any:
        prefixes = (RESULT_PREFIX, LEGACY_RESULT_PREFIX)
        for line in reversed((stdout or "").splitlines() + (stderr or "").splitlines()):
            payload = ""
            for prefix in prefixes:
                marker = line.find(prefix)
                if marker < 0:
                    continue
                payload = line[marker + len(prefix) :].strip()
                break
            if not payload:
                continue
            try:
                return json.loads(payload)
            except Exception:
                return payload
        return None
