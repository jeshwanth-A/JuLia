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
import time
from typing import Any, Dict, List, Optional

from system.kernel.paths import USER_CACHE_ROOT, ensure_canonical_roots


def _is_truthy_env(name: str) -> bool:
    token = str(os.getenv(name, "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


RESULT_PREFIX = "JULIA_RESULT:"
LEGACY_RESULT_PREFIX = "VFORGE_RESULT:"
logger = logging.getLogger(__name__)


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
    ) -> ExecutionResult:
        """Run code in an isolated subprocess and return structured execution output."""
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

        if not _is_truthy_env("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX"):
            return ExecutionResult(
                stdout="",
                stderr=(
                    "Local script execution is disabled by default because it is not "
                    "OS-isolated. Set JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX=1 only in "
                    "trusted environments."
                ),
                exit_code=126,
                timed_out=False,
                duration_seconds=0.0,
                language=lang,
                result=None,
                metadata={"execution_disabled": True},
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
        metadata: Dict[str, Any] = {
            "run_dir": str(run_dir),
            "timeout_seconds": timeout,
            "max_memory_mb": max_memory,
            "network_enabled": bool(network_on),
            "allowed_paths": [str(path) for path in allowed],
        }

        child_env = dict(os.environ)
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

        preexec_fn = self._build_posix_limits(max_memory, timeout)

        proc: Optional[subprocess.Popen[str]] = None
        job_handle = None
        try:
            proc = subprocess.Popen(
                command,
                cwd=str(run_dir),
                env=child_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
                preexec_fn=preexec_fn,
            )

            if os.name == "nt":
                job_handle = self._apply_windows_memory_limit(proc.pid, max_memory)

            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                proc.kill()
                stdout, stderr = proc.communicate(timeout=3)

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
import pathlib
import socket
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


def _guarded_open(file, *args, **kwargs):
    mode = kwargs.get("mode")
    if mode is None and args:
        mode = args[0]
    mode = str(mode or "r")

    target = _resolve_path(file)
    if any(flag in mode for flag in ("w", "a", "x", "+")):
        target.parent.mkdir(parents=True, exist_ok=True)

    if not _is_allowed(target):
        raise PermissionError(f"Sandbox filesystem restriction: {{target}}")
    return _real_open(target, *args, **kwargs)


builtins.open = _guarded_open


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
