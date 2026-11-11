from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = ROOT / "harness" / "fora" / "frontend"
ENGINE_ROOT = ROOT / "engine" / "opencode"


def _int_env(*names: str, default: int) -> int:
    """First valid positive int from env names, else default."""
    for name in names:
        raw = os.environ.get(name, "").strip()
        if not raw:
            continue
        try:
            value = int(raw)
        except ValueError:
            continue
        if value > 0:
            return value
    return default


# Overridable so server-hub (and multi-instance) can run stacks side by side.
FRONTEND_PORT = _int_env("FORGE_FRONTEND_PORT", "JULIA_FRONTEND_PORT", default=3000)
BACKEND_PORT = _int_env("FORGE_BACKEND_PORT", "JULIA_BACKEND_PORT", default=8000)
ENGINE_PORT = _int_env("FORGE_ENGINE_PORT", "JULIA_OPENCODE_PORT", default=4096)
# Loopback by default: the API (JULIA_AUTH_MODE=none / dev bypass), the Next dev
# server and the engine have no real auth in dev, so they must not listen on the
# LAN. Set JULIA_DEV_BIND_HOST=0.0.0.0 on purpose to reach the stack from a phone.
BIND_HOST = os.environ.get("JULIA_DEV_BIND_HOST", "").strip() or "127.0.0.1"
DEFAULT_FRONTEND_ENV = {
    "NEXT_PUBLIC_API_BASE_URL": f"http://localhost:{BACKEND_PORT}",
    "NEXT_PUBLIC_API_URL": f"http://localhost:{BACKEND_PORT}",
    "NEXT_PUBLIC_WS_URL": f"ws://localhost:{BACKEND_PORT}",
    "NEXT_PUBLIC_OPENCODE_URL": (
        f"http://localhost:{BACKEND_PORT}/api/runtime/opencode"
    ),
    "NEXT_PUBLIC_SENTRY_DSN": os.environ.get(
        "NEXT_PUBLIC_SENTRY_DSN",
        "https://82eec6f0c2596109f760adfd2761f2c3@o4512094888198144.ingest.us.sentry.io/4512094963564544",
    ),
    "PORT": str(FRONTEND_PORT),
}
DEFAULT_DEV_API_ENV = {
    "JULIA_TRUSTED_DEV_EXECUTION": "1",
    "JULIA_DEV_MAX_ACTIVE_PROJECTS": "50",
    "JULIA_OPENCODE_PORT": str(ENGINE_PORT),
    "JULIA_OPENCODE_HOST": "127.0.0.1",
    "FORA_AGENT_URL": "http://127.0.0.1:7201",
    "FORA_INLINE_AGENT": "0",
    "JULIA_SENTRY_DSN": os.environ.get(
        "JULIA_SENTRY_DSN",
        "https://302da2db7da08d704f5e42f67a000e71@o4512094888198144.ingest.us.sentry.io/4512094961729536",
    ),
    "JULIA_SENTRY_TRACES_SAMPLE_RATE": "1.0",
    "PYTHONPATH": os.pathsep.join(
        [
            str(ROOT),
            str(ROOT / "agent" / "forge"),
            str(ROOT / "harness" / "fora"),
        ]
    ),
}
DEFAULT_ENGINE_ENV = {
    "JULIA_OPENCODE_PORT": str(ENGINE_PORT),
}
RUNTIME_MODE_SWITCHER_ENV = {
    "NEXT_PUBLIC_FORGE_MODE_SWITCHER": "true",
}
BACKEND_RELOAD_EXCLUDE_DIRS = (
    str(ROOT / "user"),
    str(ROOT / "dynamic_tools"),
    str(ROOT / "temp_scripts"),
    str(ROOT / "harness" / "fora" / "system" / "packages" / "available"),
)

BACKEND_RELOAD_ARGS = (
    "--reload",
    "--reload-dir",
    "harness/fora/backend",
    "--reload-dir",
    "agent/forge/agents",
    "--reload-dir",
    "harness/fora/system",
    "--reload-dir",
    "harness/fora/tools",
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[0],
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[1],
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[2],
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[3],
)


def _backend_reload_args() -> tuple[str, ...]:
    """Uvicorn --reload flags, only when FORGE_API_RELOAD=1. Off by default.

    With reload on, an agent that edits Fora's own backend (backend/, system/,
    tools/) restarts the API under its own run and kills it. Large JuLia trees
    can also exhaust fs.inotify.max_user_watches (watchfiles then crashes the
    reloader). Set FORGE_API_RELOAD=1 while hand-editing the backend.
    """
    raw = os.environ.get("FORGE_API_RELOAD", "0").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return BACKEND_RELOAD_ARGS
    return ()


@dataclass(frozen=True)
class CommandSpec:
    label: str
    cwd: Path
    display_command: tuple[str, ...]
    command_factory: Callable[[], tuple[str, ...]]
    extra_env: dict[str, str] = field(default_factory=dict)
    preflight: Callable[[], None] | None = None


@dataclass(frozen=True)
class RuntimeModeProfile:
    label: str
    api_env: dict[str, str]
    frontend_env: dict[str, str]
    engine_env: dict[str, str] = field(default_factory=dict)


def _frontend_mode_env(
    mode: str,
    *,
    dev_mode: bool,
    desktop_mode: bool,
    forgefora_self_dev: bool = False,
) -> dict[str, str]:
    return {
        **DEFAULT_FRONTEND_ENV,
        **RUNTIME_MODE_SWITCHER_ENV,
        "NEXT_PUBLIC_FORGE_RUNTIME_MODE": mode,
        "NEXT_PUBLIC_JULIA_DEV_MODE": "true" if dev_mode else "false",
        "NEXT_PUBLIC_JULIA_DESKTOP_MODE": "true" if desktop_mode else "false",
        "NEXT_PUBLIC_FORGEFORA_SELF_DEV": "true" if forgefora_self_dev else "false",
    }


def _sqlite_db_path_for_mode(mode: str) -> str:
    """Absolute SQLite path for a runtime mode (dev vs publish isolation)."""
    if mode == "publish":
        name = "forge-publish.db"
    elif str(os.environ.get("JULIA_FORA_FOR_FORA", "")).strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:
        name = "forge-foraoffora.db"
    else:
        name = "forge-dev.db"
    return str((Path.home() / ".forge" / "data" / name).resolve())


def _runtime_mode_profiles() -> dict[str, RuntimeModeProfile]:
    dev_api_env = {
        **DEFAULT_DEV_API_ENV,
        "JULIA_ENV": "dev",
        "JULIA_PERSISTENCE_MODE": "sqlite",
        # Dev builder history — never the publish/end-user DB.
        "JULIA_SQLITE_DB_PATH": _sqlite_db_path_for_mode("dev"),
    }
    publish_api_env = {
        "JULIA_ENV": "desktop",
        "JULIA_AUTH_MODE": "none",
        "JULIA_PERSISTENCE_MODE": "sqlite",
        "JULIA_TRUSTED_DEV_EXECUTION": "1",
        "JULIA_AUTOSTART_OPENCODE": "true",
        "JULIA_CORS_ALLOW_LOCALHOST": "true",
        "JULIA_OPENCODE_PORT": str(ENGINE_PORT),
        "JULIA_OPENCODE_HOST": "127.0.0.1",
        # End-user publish DB — starts empty; not shared with Dev.
        "JULIA_SQLITE_DB_PATH": _sqlite_db_path_for_mode("publish"),
    }
    publish_frontend_env = _frontend_mode_env(
        "publish",
        dev_mode=False,
        desktop_mode=True,
    )
    profiles = {
        "dev": RuntimeModeProfile(
            label="Forgefora dev stack",
            api_env=dev_api_env,
            frontend_env=_frontend_mode_env("dev", dev_mode=True, desktop_mode=False),
            engine_env=DEFAULT_ENGINE_ENV,
        ),
        "publish": RuntimeModeProfile(
            label="Forgefora publish browser-preview stack",
            api_env=publish_api_env,
            frontend_env=publish_frontend_env,
            engine_env=DEFAULT_ENGINE_ENV,
        ),
        "forge": RuntimeModeProfile(
            label="Forgefora self-development alias",
            api_env={
                **dev_api_env,
                "JULIA_FORGE_SELF_DEV_MODE": "1",
            },
            frontend_env=_frontend_mode_env(
                "dev",
                dev_mode=True,
                desktop_mode=False,
                forgefora_self_dev=True,
            ),
            engine_env=DEFAULT_ENGINE_ENV,
        ),
        "production": RuntimeModeProfile(
            label="Forgefora publish legacy production-preview alias",
            api_env=publish_api_env,
            frontend_env=publish_frontend_env,
            engine_env=DEFAULT_ENGINE_ENV,
        ),
        "desktop": RuntimeModeProfile(
            label="Forgefora publish legacy desktop alias",
            api_env=publish_api_env,
            frontend_env=publish_frontend_env,
            engine_env=DEFAULT_ENGINE_ENV,
        ),
    }
    return profiles


def _resolve_executable(*candidates: str) -> str:
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    joined = ", ".join(candidates)
    raise RuntimeError(f"None of the expected executables were found on PATH: {joined}")


def _python() -> str:
    return sys.executable


def _npm() -> str:
    return _resolve_executable("npm.cmd", "npm") if os.name == "nt" else _resolve_executable("npm")


def _bun() -> str:
    return _resolve_executable("bun.exe", "bun") if os.name == "nt" else _resolve_executable("bun")


def _docker() -> str:
    return _resolve_executable("docker.exe", "docker") if os.name == "nt" else _resolve_executable("docker")


def _port_listener_pids(port: int) -> list[int]:
    if os.name == "nt":
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            return []
        command = (
            "Get-NetTCPConnection -LocalPort "
            f"{int(port)} -State Listen -ErrorAction SilentlyContinue "
            "| Select-Object -ExpandProperty OwningProcess"
        )
        completed = subprocess.run(
            [powershell, "-NoProfile", "-Command", command],
            check=False,
            capture_output=True,
            text=True,
        )
        pids: list[int] = []
        for line in (completed.stdout or "").splitlines():
            token = line.strip()
            if token.isdigit():
                pids.append(int(token))
        return sorted(set(pids))

    pids: set[int] = set()

    # 1. ss: strict LISTEN sockets on sport (Linux default)
    ss = shutil.which("ss")
    if ss:
        completed = subprocess.run(
            [ss, "-tlnp", f"sport = :{int(port)}"],
            check=False,
            capture_output=True,
            text=True,
        )
        for match in re.finditer(r"pid=(\d+)", completed.stdout or ""):
            pid = int(match.group(1))
            if pid > 0:
                pids.add(pid)

    # 2. fuser: fallback if ss not present or returned nothing
    if not pids:
        fuser = shutil.which("fuser")
        if fuser:
            completed = subprocess.run(
                [fuser, f"{int(port)}/tcp"],
                check=False,
                capture_output=True,
                text=True,
            )
            # fuser writes PIDs to stdout and socket label to stderr
            for token in re.findall(r"\b\d+\b", completed.stdout or ""):
                pid = int(token)
                if pid > 0 and pid != int(port):
                    pids.add(pid)

    # 3. lsof: fallback for macOS / BSD or minimal containers
    if not pids:
        lsof = shutil.which("lsof")
        if lsof:
            completed = subprocess.run(
                [lsof, "-t", f"-iTCP:{int(port)}", "-sTCP:LISTEN"],
                check=False,
                capture_output=True,
                text=True,
            )
            for line in (completed.stdout or "").splitlines():
                token = line.strip()
                if token.isdigit():
                    pid = int(token)
                    if pid > 0:
                        pids.add(pid)

    return sorted(pids)


def _stop_process(pid: int, *, force: bool = False) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    if os.name == "nt":
        completed = subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            check=False,
            capture_output=True,
            text=True,
        )
        return completed.returncode == 0
    try:
        os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        return True
    except OSError:
        return False


def _stop_port_listeners(port: int, label: str) -> None:
    pids = _port_listener_pids(port)
    if not pids:
        print(f"{label} port {port}: no existing listener")
        return
    print(
        f"{label} port {port}: stopping existing listener pid(s) "
        + ", ".join(str(pid) for pid in pids)
    )
    for pid in pids:
        _stop_process(pid)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if not _port_listener_pids(port):
            return
        time.sleep(0.2)
    remaining = _port_listener_pids(port)
    if remaining:
        for pid in remaining:
            _stop_process(pid, force=True)
        time.sleep(0.5)
        remaining = _port_listener_pids(port)
    if remaining:
        print(
            f"{label} port {port}: listener still present after stop request: "
            + ", ".join(str(pid) for pid in remaining)
        )


def _stop_frontend_listeners() -> None:
    _stop_port_listeners(FRONTEND_PORT, "frontend")


def _stop_backend_listeners() -> None:
    _stop_port_listeners(BACKEND_PORT, "backend")


def _clear_next_cache() -> None:
    target = (WEB_ROOT / ".next").resolve()
    if not target.exists():
        print("frontend .next: already clean")
        return
    if WEB_ROOT.resolve() not in target.parents:
        raise RuntimeError(f"Refusing to remove unexpected path: {target}")
    print(f"frontend .next: removing {target}")
    shutil.rmtree(target, ignore_errors=True)


def _prepare_api_dev() -> None:
    _stop_backend_listeners()


def _prepare_web_dev() -> None:
    _stop_frontend_listeners()
    if os.getenv("JULIA_CLEAN_NEXT_ON_START", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:
        _clear_next_cache()


def _run_doctor() -> int:
    print("Forge dev doctor")
    print(f"  frontend: http://localhost:{FRONTEND_PORT}")
    print(f"  backend:  http://localhost:{BACKEND_PORT}")
    print(f"  engine:   http://localhost:{ENGINE_PORT}")
    for label, port in (
        ("frontend", FRONTEND_PORT),
        ("backend", BACKEND_PORT),
        ("engine", ENGINE_PORT),
    ):
        pids = _port_listener_pids(port)
        status = ", ".join(str(pid) for pid in pids) if pids else "none"
        duplicate = " duplicate-listeners" if len(pids) > 1 else ""
        print(f"  {label} port {port}: {status}{duplicate}")
    next_path = WEB_ROOT / ".next"
    print(f"  frontend .next exists: {next_path.exists()}")
    trusted = os.getenv("JULIA_TRUSTED_DEV_EXECUTION", "").strip() in {
        "1",
        "true",
        "yes",
        "on",
    }
    paused = os.getenv("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", "").strip() in {
        "1",
        "true",
        "yes",
        "on",
    }
    print(
        "  trusted dev execution profile: "
        + ("paused" if paused else "active" if trusted else "disabled")
    )
    return 0


def _run_clean_web() -> int:
    _stop_frontend_listeners()
    _clear_next_cache()
    return 0


def _run_clean_api() -> int:
    _stop_backend_listeners()
    return 0


def _api_command_spec(*, label: str = "Start JuLia API", extra_env: dict[str, str] | None = None) -> CommandSpec:
    reload_args = _backend_reload_args()
    return CommandSpec(
        label=label,
        cwd=ROOT,
        display_command=(
            "python",
            "-m",
            "uvicorn",
            "harness.fora.backend.main:app",
            *reload_args,
            "--host",
            BIND_HOST,
            "--port",
            str(BACKEND_PORT),
        ),
        command_factory=lambda: (
            _python(),
            "-m",
            "uvicorn",
            "harness.fora.backend.main:app",
            *_backend_reload_args(),
            "--host",
            BIND_HOST,
            "--port",
            str(BACKEND_PORT),
        ),
        extra_env=extra_env or DEFAULT_DEV_API_ENV,
        preflight=_prepare_api_dev,
    )


def _web_command_spec(*, label: str = "Start JuLia web app", extra_env: dict[str, str] | None = None) -> CommandSpec:
    return CommandSpec(
        label=label,
        cwd=WEB_ROOT,
        display_command=(
            "npm",
            "run",
            "dev",
            "--",
            "--hostname",
            BIND_HOST,
            "--port",
            str(FRONTEND_PORT),
        ),
        command_factory=lambda: (
            _npm(),
            "run",
            "dev",
            "--",
            "--hostname",
            BIND_HOST,
            "--port",
            str(FRONTEND_PORT),
        ),
        extra_env=extra_env or DEFAULT_FRONTEND_ENV,
        preflight=_prepare_web_dev,
    )


def _engine_command_spec(*, label: str = "Start OpenCode engine", extra_env: dict[str, str] | None = None) -> CommandSpec:
    return CommandSpec(
        label=label,
        cwd=ENGINE_ROOT,
        display_command=("bun", "run", "serve.ts"),
        command_factory=lambda: (_bun(), "run", "serve.ts"),
        extra_env=extra_env or DEFAULT_ENGINE_ENV,
    )


def _stack_command_specs(profile: RuntimeModeProfile) -> list[CommandSpec]:
    # Backend autostarts OpenCode in these local profiles; keep `engine` as a
    # focused standalone task for debugging instead of launching a duplicate.
    return [
        _api_command_spec(
            label=f"{profile.label}: API",
            extra_env=profile.api_env,
        ),
        _web_command_spec(
            label=f"{profile.label}: web",
            extra_env=profile.frontend_env,
        ),
    ]


def _command_specs() -> dict[str, list[CommandSpec]]:
    specs = {
        "install-backend": [
            CommandSpec(
                label="Install backend and test dependencies",
                cwd=ROOT,
                display_command=(
                    "python",
                    "-m",
                    "pip",
                    "install",
                    "-r",
                    "harness/fora/backend/requirements.txt",
                    "-r",
                    "harness/fora/backend/requirements-dev.txt",
                ),
                command_factory=lambda: (
                    _python(),
                    "-m",
                    "pip",
                    "install",
                    "-r",
                    "harness/fora/backend/requirements.txt",
                    "-r",
                    "harness/fora/backend/requirements-dev.txt",
                ),
            )
        ],
        "install-frontend": [
            CommandSpec(
                label="Install frontend dependencies",
                cwd=WEB_ROOT,
                display_command=("npm", "ci"),
                command_factory=lambda: (_npm(), "ci"),
                extra_env=DEFAULT_FRONTEND_ENV,
            )
        ],
        "install-engine": [
            CommandSpec(
                label="Install OpenCode engine dependencies",
                cwd=ENGINE_ROOT,
                display_command=("bun", "install"),
                command_factory=lambda: (_bun(), "install"),
            )
        ],
        "install": [],
        "api": [_api_command_spec()],
        "web": [_web_command_spec()],
        "engine": [_engine_command_spec()],
        "contracts": [
            CommandSpec(
                label="Export OpenAPI contracts",
                cwd=ROOT,
                display_command=("python", "harness/fora/scripts/export_openapi.py"),
                command_factory=lambda: (_python(), "harness/fora/scripts/export_openapi.py"),
            )
        ],
        "verify": [
            CommandSpec(
                label="Run canonical verification gate",
                cwd=ROOT,
                display_command=("python", "harness/fora/scripts/verify.py"),
                command_factory=lambda: (_python(), "harness/fora/scripts/verify.py"),
            )
        ],
        "focused-hardening": [
            CommandSpec(
                label="Run focused hardening verification gate",
                cwd=ROOT,
                display_command=("python", "harness/fora/scripts/verify.py", "--focused-hardening"),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--focused-hardening",
                ),
            )
        ],
        "phase7-integration": [
            CommandSpec(
                label="Run Phase 7 sovereign-autonomy integration freeze gate",
                cwd=ROOT,
                display_command=("python", "harness/fora/scripts/verify.py", "--only-phase7-integration"),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--only-phase7-integration",
                ),
            )
        ],
        "forge-launch-gate": [
            CommandSpec(
                label="Run Forge Phase 6 launch gate",
                cwd=ROOT,
                display_command=("python", "harness/fora/scripts/verify.py", "--only-forge-launch-gate"),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--only-forge-launch-gate",
                ),
            )
        ],
        "forge-cutover": [
            CommandSpec(
                label="Run Forge Phase 7 cutover capture",
                cwd=ROOT,
                display_command=("python", "harness/fora/scripts/verify.py", "--only-forge-cutover"),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--only-forge-cutover",
                ),
            )
        ],
        "forge-monetization-freeze": [
            CommandSpec(
                label="Run Forge Phase 8 monetization-freeze capture",
                cwd=ROOT,
                display_command=(
                    "python",
                    "harness/fora/scripts/verify.py",
                    "--only-forge-monetization-freeze",
                ),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--only-forge-monetization-freeze",
                ),
            )
        ],
        "forge-beta-release-gate": [
            CommandSpec(
                label="Run local Forge beta release gate",
                cwd=ROOT,
                display_command=(
                    "python",
                    "harness/fora/scripts/verify.py",
                    "--only-forge-beta-release-gate",
                ),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--only-forge-beta-release-gate",
                ),
            )
        ],
        "forge-memory-gate": [
            CommandSpec(
                label="Run Forge memory Phase 10 gate",
                cwd=ROOT,
                display_command=(
                    "python",
                    "harness/fora/scripts/verify.py",
                    "--only-forge-memory-gate",
                ),
                command_factory=lambda: (
                    _python(),
                    "harness/fora/scripts/verify.py",
                    "--only-forge-memory-gate",
                ),
            )
        ],
        "compose-up": [
            CommandSpec(
                label="Start the supported docker compose stack",
                cwd=ROOT,
                display_command=("docker", "compose", "up", "--build"),
                command_factory=lambda: (_docker(), "compose", "up", "--build"),
            )
        ],
        "compose-down": [
            CommandSpec(
                label="Stop the supported docker compose stack",
                cwd=ROOT,
                display_command=("docker", "compose", "down"),
                command_factory=lambda: (_docker(), "compose", "down"),
            )
        ],
    }
    for mode, profile in _runtime_mode_profiles().items():
        specs[mode] = _stack_command_specs(profile)
    return specs


def _expand_aliases(specs: dict[str, list[CommandSpec]]) -> None:
    specs["install"] = (
        specs["install-backend"] + specs["install-frontend"] + specs["install-engine"]
    )


def _render_command(command: tuple[str, ...]) -> str:
    return " ".join(shlex.quote(part) for part in command)


def _run_command(spec: CommandSpec, *, dry_run: bool) -> int:
    print(f"\n==> {spec.label}")
    print(f"    {_render_command(spec.display_command)} (cwd={spec.cwd})")
    if dry_run:
        return 0
    if spec.preflight is not None:
        spec.preflight()
    command = spec.command_factory()
    env = dict(os.environ)
    for key, value in spec.extra_env.items():
        env[key] = value
    completed = subprocess.run(command, cwd=str(spec.cwd), check=False, env=env)
    if completed.returncode != 0:
        print(f"FAILED: {_render_command(command)}")
    return completed.returncode


def _start_background_command(spec: CommandSpec) -> subprocess.Popen:
    print(f"\n==> {spec.label}")
    print(f"    {_render_command(spec.display_command)} (cwd={spec.cwd})")
    if spec.preflight is not None:
        spec.preflight()
    command = spec.command_factory()
    env = dict(os.environ)
    for key, value in spec.extra_env.items():
        env[key] = value
    popen_kwargs = {}
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True
    return subprocess.Popen(command, cwd=str(spec.cwd), env=env, **popen_kwargs)


def _stop_background_process(process: subprocess.Popen) -> None:
    if os.name == "nt":
        if process.poll() is None:
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    check=False,
                    capture_output=True,
                    text=True,
                )
            except OSError:
                pass
        return

    # POSIX: terminate the entire process group if we are group leader, else just process
    try:
        pgid = os.getpgid(process.pid)
        if pgid == process.pid:
            os.killpg(pgid, signal.SIGTERM)
        else:
            process.terminate()
    except OSError:
        try:
            process.terminate()
        except OSError:
            pass

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if process.poll() is not None:
            try:
                os.killpg(process.pid, 0)
            except OSError:
                return
        time.sleep(0.2)

    try:
        pgid = os.getpgid(process.pid)
        if pgid == process.pid:
            os.killpg(pgid, signal.SIGKILL)
        else:
            process.kill()
    except OSError:
        try:
            process.kill()
        except OSError:
            pass


def _run_stack(specs: list[CommandSpec], *, dry_run: bool) -> int:
    if dry_run:
        for spec in specs:
            code = _run_command(spec, dry_run=True)
            if code != 0:
                return code
        print("\nDry run complete.")
        return 0

    processes: list[tuple[CommandSpec, subprocess.Popen]] = []
    try:
        for spec in specs:
            processes.append((spec, _start_background_command(spec)))
        print("\nForge stack is starting.")
        print(f"  workspace: http://localhost:{FRONTEND_PORT}/workspace")
        print(f"  backend:   http://localhost:{BACKEND_PORT}/health")
        print("Press Ctrl+C to stop the stack.")
        while True:
            for spec, process in processes:
                code = process.poll()
                if code is not None:
                    print(f"\nFAILED: {spec.label} exited with code {code}")
                    return int(code)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping Forge stack...")
        return 130
    finally:
        for _spec, process in reversed(processes):
            _stop_background_process(process)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Thin developer task wrapper around JuLia's documented commands."
    )
    parser.add_argument(
        "task",
        help=(
            "Task to run. Available tasks: "
            "dev, publish, "
            "forge, production, desktop (legacy aliases), "
            "install, install-backend, install-frontend, install-engine, "
            "api, web, engine, contracts, verify, focused-hardening, "
            "phase7-integration, forge-launch-gate, forge-cutover, "
            "forge-monetization-freeze, forge-beta-release-gate, "
            "forge-memory-gate, "
            "doctor, clean-web, clean-api, compose-up, compose-down."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the mapped commands without executing them.",
    )
    args = parser.parse_args(argv)

    specs = _command_specs()
    _expand_aliases(specs)
    runtime_mode_tasks = set(_runtime_mode_profiles())

    if args.task == "doctor":
        return _run_doctor()
    if args.task == "clean-web":
        if args.dry_run:
            print("Would stop frontend listeners and remove harness/fora/frontend/.next.")
            return 0
        return _run_clean_web()
    if args.task == "clean-api":
        if args.dry_run:
            print(f"Would stop backend listeners on port {BACKEND_PORT}.")
            return 0
        return _run_clean_api()

    if args.task not in specs:
        parser.error(f"Unknown task '{args.task}'.")

    if args.task in runtime_mode_tasks:
        return _run_stack(specs[args.task], dry_run=args.dry_run)

    for spec in specs[args.task]:
        code = _run_command(spec, dry_run=args.dry_run)
        if code != 0:
            return code
    if args.dry_run:
        print("\nDry run complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
