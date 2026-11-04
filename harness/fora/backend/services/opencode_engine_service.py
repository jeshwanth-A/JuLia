"""Lifecycle helpers for the local OpenCode engine."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from threading import RLock
from typing import Optional

from system.kernel.http_client import fetch_url_bytes
from system.kernel.paths import (
    USER_CACHE_ROOT,
    USER_SETTINGS_ROOT,
    USER_STATE_ROOT,
    ensure_canonical_roots,
)


_PROCESS_LOCK = RLock()
_MANAGED_PROCESS: Optional[subprocess.Popen] = None


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    token = str(raw).strip().lower()
    if token in {"1", "true", "yes", "y", "on"}:
        return True
    if token in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _opencode_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "engine" / "opencode"
        if (candidate / "serve.ts").is_file():
            return candidate
    return here.parents[4] / "engine" / "opencode"


def _host() -> str:
    return str(os.getenv("JULIA_OPENCODE_HOST", "127.0.0.1")).strip() or "127.0.0.1"


def _port() -> int:
    raw = str(os.getenv("JULIA_OPENCODE_PORT", "4096")).strip()
    try:
        value = int(raw)
    except Exception:
        return 4096
    return value if value > 0 else 4096


def _health_url() -> str:
    return f"http://{_host()}:{_port()}/global/health"


def opencode_base_url() -> str:
    return f"http://{_host()}:{_port()}"


def _opencode_env() -> dict[str, str]:
    ensure_canonical_roots()
    env = os.environ.copy()
    env["XDG_CONFIG_HOME"] = str(USER_SETTINGS_ROOT)
    env["XDG_DATA_HOME"] = str(USER_STATE_ROOT)
    env["XDG_STATE_HOME"] = str(USER_STATE_ROOT)
    env["XDG_CACHE_HOME"] = str(USER_CACHE_ROOT)
    # Shared OpenCode provider catalog. Prefer real Grok Build SuperGrok session
    # (cli-chat-proxy + ~/.grok/auth.json) when available; keep CLIProxyAPI for
    # other OAuth-backed models.
    opencode_config = USER_SETTINGS_ROOT / "opencode" / "opencode.json"
    try:
        from agents.providers.cliproxy_catalog import write_opencode_config

        write_opencode_config(opencode_config, merge_existing=True)
    except Exception:
        # Config refresh is best-effort; engine can still start with an existing file.
        pass
    if opencode_config.is_file() and not str(env.get("OPENCODE_CONFIG") or "").strip():
        env["OPENCODE_CONFIG"] = str(opencode_config)
    openrouter_key = str(env.get("OPENROUTER_API_KEY") or "").strip()
    tokenharbor_key = str(env.get("TOKENHARBOR_API_KEY") or "").strip()
    if not openrouter_key or not tokenharbor_key:
        settings_path = USER_SETTINGS_ROOT / "settings.json"
        try:
            loaded = json.loads(settings_path.read_text(encoding="utf-8"))
            plugin = loaded.get("plugin") if isinstance(loaded, dict) else {}
            providers = plugin.get("providers") if isinstance(plugin, dict) else {}
            if not openrouter_key:
                openrouter = providers.get("openrouter") if isinstance(providers, dict) else {}
                if isinstance(openrouter, dict):
                    openrouter_key = str(openrouter.get("api_key") or "").strip()
            if not tokenharbor_key:
                tokenharbor = providers.get("tokenharbor") if isinstance(providers, dict) else {}
                if isinstance(tokenharbor, dict):
                    tokenharbor_key = str(tokenharbor.get("api_key") or "").strip()
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    if not tokenharbor_key:
        th_env_file = Path("/mnt/data/.cli-proxy-api/tokenharbor.env")
        if th_env_file.is_file():
            try:
                for line in th_env_file.read_text(encoding="utf-8").splitlines():
                    text = line.strip()
                    if text.startswith("export "):
                        text = text[len("export ") :].strip()
                    if text.startswith("TOKENHARBOR_API_KEY="):
                        val = text.split("=", 1)[1].strip().strip("'\"")
                        if val:
                            tokenharbor_key = val
                            break
            except OSError:
                pass
    if openrouter_key:
        env["OPENROUTER_API_KEY"] = openrouter_key
    if tokenharbor_key:
        env["TOKENHARBOR_API_KEY"] = tokenharbor_key
    return env


def is_opencode_healthy(timeout_seconds: float = 1.5) -> bool:
    try:
        response = fetch_url_bytes(
            _health_url(),
            timeout=timeout_seconds,
            raise_for_status=False,
        )
        return response.status < 500
    except (OSError, ValueError):
        return False


def should_autostart_opencode(*, is_production: bool) -> bool:
    return _env_bool("JULIA_AUTOSTART_OPENCODE", not is_production)


def ensure_opencode_running(*, logger) -> bool:
    """Start the local OpenCode engine when needed.

    Returns True when the engine is healthy after this call.
    """

    if is_opencode_healthy():
        return True

    with _PROCESS_LOCK:
        global _MANAGED_PROCESS

        if is_opencode_healthy():
            return True

        if _MANAGED_PROCESS is not None and _MANAGED_PROCESS.poll() is None:
            return False

        bun_path = shutil.which("bun")
        if not bun_path:
            logger.warning("OpenCode auto-start skipped: bun is not installed")
            _MANAGED_PROCESS = None
            return False

        opencode_root = _opencode_root()
        if not opencode_root.is_dir():
            logger.warning("OpenCode auto-start skipped: %s not found", opencode_root)
            _MANAGED_PROCESS = None
            return False

        command = [bun_path, "run", "serve"]
        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

        # Capture stderr so startup crashes (e.g. Windows EEXIST mkdir) are visible.
        log_dir = Path.home() / ".forge" / "logs"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            log_dir = Path.cwd()
        engine_log = log_dir / "opencode-engine.log"
        try:
            log_handle = open(engine_log, "ab", buffering=0)
        except Exception:
            log_handle = subprocess.DEVNULL

        try:
            _MANAGED_PROCESS = subprocess.Popen(
                command,
                cwd=str(opencode_root),
                env=_opencode_env(),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
        except Exception:
            logger.exception("Failed to start OpenCode engine")
            if log_handle is not subprocess.DEVNULL:
                try:
                    log_handle.close()
                except Exception:
                    pass
            _MANAGED_PROCESS = None
            return False
        if log_handle is not subprocess.DEVNULL:
            log_handle.close()

    started_at = time.perf_counter()
    while time.perf_counter() - started_at < 20:
        if is_opencode_healthy(timeout_seconds=1.0):
            logger.info("OpenCode engine is healthy at %s", _health_url())
            return True
        with _PROCESS_LOCK:
            if _MANAGED_PROCESS is not None and _MANAGED_PROCESS.poll() is not None:
                tail = ""
                try:
                    if engine_log.is_file():
                        with engine_log.open("rb") as log_file:
                            log_file.seek(max(0, engine_log.stat().st_size - 2000))
                            raw = log_file.read(2000)
                        tail = raw.decode("utf-8", errors="replace").strip()
                except Exception:
                    tail = ""
                if tail:
                    logger.warning(
                        "OpenCode engine exited during startup (code=%s). Last log:\n%s",
                        _MANAGED_PROCESS.returncode,
                        tail,
                    )
                else:
                    logger.warning(
                        "OpenCode engine exited during startup (code=%s)",
                        _MANAGED_PROCESS.returncode,
                    )
                _MANAGED_PROCESS = None
                return False
        time.sleep(0.25)

    logger.warning("OpenCode engine did not become healthy at %s", _health_url())
    return False


def stop_managed_opencode(*, logger) -> None:
    with _PROCESS_LOCK:
        global _MANAGED_PROCESS
        process = _MANAGED_PROCESS
        _MANAGED_PROCESS = None

    if process is None:
        return
    if process.poll() is not None:
        return

    try:
        process.terminate()
        process.wait(timeout=5)
    except Exception:
        try:
            process.kill()
            process.wait(timeout=2)
        except Exception:
            logger.warning("Unable to stop managed OpenCode engine cleanly")
