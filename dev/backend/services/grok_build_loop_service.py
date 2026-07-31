"""Grok Build CLI agent-loop bridge.

Runs the open-source Grok Build harness headlessly (`grok -p`) so Forge can
offer Grok Build as a selectable agent loop without rewriting Forge ReAct.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Optional


DEFAULT_TIMEOUT_SECONDS = 180
DEFAULT_MAX_TURNS = 12
GROK_BINARY_ENV = "JULIA_GROK_BUILD_BIN"
GROK_TIMEOUT_ENV = "JULIA_GROK_BUILD_TIMEOUT_SECONDS"
GROK_MAX_TURNS_ENV = "JULIA_GROK_BUILD_MAX_TURNS"


class GrokBuildLoopError(RuntimeError):
    """Raised when the Grok Build loop cannot start or complete."""


def _positive_int(value: Any, default: int, *, minimum: int = 1, maximum: int = 600) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def resolve_grok_binary() -> str:
    override = str(os.getenv(GROK_BINARY_ENV) or "").strip()
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return str(path)
        which = shutil.which(override)
        if which:
            return which
        raise GrokBuildLoopError(
            f"Grok Build binary not found at JULIA_GROK_BUILD_BIN={override!r}."
        )

    for candidate in ("grok", "grok.exe"):
        which = shutil.which(candidate)
        if which:
            return which

    home_candidates = [
        Path.home() / ".grok" / "bin" / "grok.exe",
        Path.home() / ".grok" / "bin" / "grok",
    ]
    for path in home_candidates:
        if path.is_file():
            return str(path)

    raise GrokBuildLoopError(
        "Grok Build CLI was not found. Install it (`irm https://x.ai/cli/install.ps1 | iex` "
        "or `curl -fsSL https://x.ai/cli/install.sh | bash`) and ensure `grok` is on PATH."
    )


def grok_build_status() -> Dict[str, Any]:
    try:
        binary = resolve_grok_binary()
        available = True
        detail = "Grok Build CLI is available."
        error = ""
    except GrokBuildLoopError as exc:
        binary = ""
        available = False
        detail = str(exc)
        error = str(exc)

    version = ""
    if available and binary:
        try:
            completed = subprocess.run(
                [binary, "--version"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            version = (completed.stdout or completed.stderr or "").strip().splitlines()
            version = version[0].strip() if version else ""
        except Exception:
            version = ""

    return {
        "loop": "grok_build",
        "available": available,
        "binary": binary,
        "version": version,
        "detail": detail,
        "error": error,
        "default_timeout_seconds": _positive_int(
            os.getenv(GROK_TIMEOUT_ENV), DEFAULT_TIMEOUT_SECONDS, minimum=15, maximum=900
        ),
        "default_max_turns": _positive_int(
            os.getenv(GROK_MAX_TURNS_ENV), DEFAULT_MAX_TURNS, minimum=1, maximum=40
        ),
    }


def _normalize_cwd(cwd: Optional[str]) -> str:
    token = str(cwd or "").strip()
    if not token:
        return str(Path.cwd())
    path = Path(token).expanduser()
    if not path.exists():
        raise GrokBuildLoopError(f"Working directory does not exist: {path}")
    if not path.is_dir():
        raise GrokBuildLoopError(f"Working directory is not a directory: {path}")
    return str(path.resolve())


def run_grok_build_loop(
    *,
    prompt: str,
    cwd: Optional[str] = None,
    model: Optional[str] = None,
    timeout_seconds: Optional[int] = None,
    max_turns: Optional[int] = None,
    yolo: bool = True,
) -> Dict[str, Any]:
    cleaned = " ".join(str(prompt or "").split())
    if not cleaned:
        raise GrokBuildLoopError("Prompt is required for the Grok Build loop.")

    binary = resolve_grok_binary()
    workdir = _normalize_cwd(cwd)
    timeout = _positive_int(
        timeout_seconds
        if timeout_seconds is not None
        else os.getenv(GROK_TIMEOUT_ENV),
        DEFAULT_TIMEOUT_SECONDS,
        minimum=15,
        maximum=900,
    )
    turns = _positive_int(
        max_turns if max_turns is not None else os.getenv(GROK_MAX_TURNS_ENV),
        DEFAULT_MAX_TURNS,
        minimum=1,
        maximum=40,
    )

    command = [
        binary,
        "-p",
        cleaned,
        "--cwd",
        workdir,
        "--output-format",
        "plain",
        "--max-turns",
        str(turns),
        "--no-auto-update",
    ]
    if yolo:
        # Prefer long flag; CLI also accepts --always-approve.
        command.append("--always-approve")
    model_token = str(model or "").strip()
    if model_token:
        # Strip provider scope if a Forge token like gb/grok-4.5 is selected.
        if "/" in model_token:
            model_token = model_token.split("/", 1)[-1].strip()
        if model_token:
            command.extend(["-m", model_token])

    started = time.time()
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            cwd=workdir,
        )
    except subprocess.TimeoutExpired as exc:
        raise GrokBuildLoopError(
            f"Grok Build loop timed out after {timeout}s."
        ) from exc
    except FileNotFoundError as exc:
        raise GrokBuildLoopError(
            "Grok Build CLI could not be executed. Reinstall or set JULIA_GROK_BUILD_BIN."
        ) from exc
    except OSError as exc:
        raise GrokBuildLoopError(f"Failed to start Grok Build CLI: {exc}") from exc

    elapsed_ms = int((time.time() - started) * 1000)
    stdout = str(completed.stdout or "").strip()
    stderr = str(completed.stderr or "").strip()
    response = stdout or stderr
    ok = completed.returncode == 0 and bool(stdout.strip())

    if not ok and not response:
        response = (
            f"Grok Build exited with code {completed.returncode} and produced no output."
        )
    elif not ok and stderr and stdout:
        response = f"{stdout}\n\n[stderr]\n{stderr}".strip()

    return {
        "loop": "grok_build",
        "ok": bool(ok),
        "response": response,
        "exit_code": int(completed.returncode),
        "elapsed_ms": elapsed_ms,
        "binary": binary,
        "cwd": workdir,
        "model": model_token,
        "max_turns": turns,
        "timeout_seconds": timeout,
        "command": command[:2] + ["…"] + command[3:],
        "stderr": stderr[-4000:] if stderr else "",
    }
