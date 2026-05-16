from __future__ import annotations

import argparse
import os
import shlex
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = ROOT / "dev" / "frontend"
ENGINE_ROOT = ROOT / "dev" / "engine"
FRONTEND_PORT = 3000
BACKEND_PORT = 8000
ENGINE_PORT = 4096
DEFAULT_FRONTEND_ENV = {
    "NEXT_PUBLIC_API_BASE_URL": f"http://localhost:{BACKEND_PORT}",
    "NEXT_PUBLIC_API_URL": f"http://localhost:{BACKEND_PORT}",
    "NEXT_PUBLIC_WS_URL": f"ws://localhost:{BACKEND_PORT}",
    "NEXT_PUBLIC_OPENCODE_URL": (
        f"http://localhost:{BACKEND_PORT}/api/runtime/opencode"
    ),
    "PORT": str(FRONTEND_PORT),
}
DEFAULT_DEV_API_ENV = {
    "JULIA_TRUSTED_DEV_EXECUTION": "1",
    "JULIA_DEV_MAX_ACTIVE_PROJECTS": "50",
}
DEFAULT_ENGINE_ENV = {
    "JULIA_OPENCODE_PORT": str(ENGINE_PORT),
}
BACKEND_RELOAD_EXCLUDE_DIRS = (
    str(ROOT / "user"),
    str(ROOT / "dynamic_tools"),
    str(ROOT / "temp_scripts"),
    str(ROOT / "system" / "packages" / "available"),
)

BACKEND_RELOAD_ARGS = (
    "--reload",
    "--reload-dir",
    "dev/backend",
    "--reload-dir",
    "agents",
    "--reload-dir",
    "system",
    "--reload-dir",
    "tools",
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[0],
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[1],
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[2],
    "--reload-exclude",
    BACKEND_RELOAD_EXCLUDE_DIRS[3],
)


@dataclass(frozen=True)
class CommandSpec:
    label: str
    cwd: Path
    display_command: tuple[str, ...]
    command_factory: Callable[[], tuple[str, ...]]
    extra_env: dict[str, str] = field(default_factory=dict)
    preflight: Callable[[], None] | None = None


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

    lsof = shutil.which("lsof")
    if lsof:
        completed = subprocess.run(
            [lsof, "-ti", f"tcp:{int(port)}"],
            check=False,
            capture_output=True,
            text=True,
        )
        return sorted(
            {
                int(line.strip())
                for line in (completed.stdout or "").splitlines()
                if line.strip().isdigit()
            }
        )
    return []


def _stop_process(pid: int) -> bool:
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
        os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False


def _stop_frontend_listeners() -> None:
    pids = _port_listener_pids(FRONTEND_PORT)
    if not pids:
        print(f"frontend port {FRONTEND_PORT}: no existing listener")
        return
    print(
        f"frontend port {FRONTEND_PORT}: stopping existing listener pid(s) "
        + ", ".join(str(pid) for pid in pids)
    )
    for pid in pids:
        _stop_process(pid)


def _clear_next_cache() -> None:
    target = (WEB_ROOT / ".next").resolve()
    if not target.exists():
        print("frontend .next: already clean")
        return
    if WEB_ROOT.resolve() not in target.parents:
        raise RuntimeError(f"Refusing to remove unexpected path: {target}")
    print(f"frontend .next: removing {target}")
    shutil.rmtree(target, ignore_errors=True)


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


def _command_specs() -> dict[str, list[CommandSpec]]:
    return {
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
                    "dev/backend/requirements.txt",
                    "-r",
                    "dev/backend/requirements-dev.txt",
                ),
                command_factory=lambda: (
                    _python(),
                    "-m",
                    "pip",
                    "install",
                    "-r",
                    "dev/backend/requirements.txt",
                    "-r",
                    "dev/backend/requirements-dev.txt",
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
        "api": [
            CommandSpec(
                label="Start JuLia API",
                cwd=ROOT,
                display_command=(
                    "python",
                    "-m",
                    "uvicorn",
                    "dev.backend.main:app",
                    *BACKEND_RELOAD_ARGS,
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "8000",
                ),
                command_factory=lambda: (
                    _python(),
                    "-m",
                    "uvicorn",
                    "dev.backend.main:app",
                    *BACKEND_RELOAD_ARGS,
                    "--host",
                    "0.0.0.0",
                    "--port",
                    str(BACKEND_PORT),
                ),
                extra_env=DEFAULT_DEV_API_ENV,
            )
        ],
        "web": [
            CommandSpec(
                label="Start JuLia web app",
                cwd=WEB_ROOT,
                display_command=(
                    "npm",
                    "run",
                    "dev",
                    "--",
                    "--hostname",
                    "0.0.0.0",
                    "--port",
                    str(FRONTEND_PORT),
                ),
                command_factory=lambda: (
                    _npm(),
                    "run",
                    "dev",
                    "--",
                    "--hostname",
                    "0.0.0.0",
                    "--port",
                    str(FRONTEND_PORT),
                ),
                extra_env=DEFAULT_FRONTEND_ENV,
                preflight=_prepare_web_dev,
            )
        ],
        "engine": [
            CommandSpec(
                label="Start OpenCode engine",
                cwd=ENGINE_ROOT,
                display_command=("bun", "run", "serve.ts"),
                command_factory=lambda: (_bun(), "run", "serve.ts"),
                extra_env=DEFAULT_ENGINE_ENV,
            )
        ],
        "contracts": [
            CommandSpec(
                label="Export OpenAPI contracts",
                cwd=ROOT,
                display_command=("python", "dev/scripts/export_openapi.py"),
                command_factory=lambda: (_python(), "dev/scripts/export_openapi.py"),
            )
        ],
        "verify": [
            CommandSpec(
                label="Run canonical verification gate",
                cwd=ROOT,
                display_command=("python", "dev/scripts/verify.py"),
                command_factory=lambda: (_python(), "dev/scripts/verify.py"),
            )
        ],
        "focused-hardening": [
            CommandSpec(
                label="Run focused hardening verification gate",
                cwd=ROOT,
                display_command=("python", "dev/scripts/verify.py", "--focused-hardening"),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
                    "--focused-hardening",
                ),
            )
        ],
        "phase7-integration": [
            CommandSpec(
                label="Run Phase 7 sovereign-autonomy integration freeze gate",
                cwd=ROOT,
                display_command=("python", "dev/scripts/verify.py", "--only-phase7-integration"),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
                    "--only-phase7-integration",
                ),
            )
        ],
        "forge-launch-gate": [
            CommandSpec(
                label="Run Forge Phase 6 launch gate",
                cwd=ROOT,
                display_command=("python", "dev/scripts/verify.py", "--only-forge-launch-gate"),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
                    "--only-forge-launch-gate",
                ),
            )
        ],
        "forge-cutover": [
            CommandSpec(
                label="Run Forge Phase 7 cutover capture",
                cwd=ROOT,
                display_command=("python", "dev/scripts/verify.py", "--only-forge-cutover"),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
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
                    "dev/scripts/verify.py",
                    "--only-forge-monetization-freeze",
                ),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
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
                    "dev/scripts/verify.py",
                    "--only-forge-beta-release-gate",
                ),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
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
                    "dev/scripts/verify.py",
                    "--only-forge-memory-gate",
                ),
                command_factory=lambda: (
                    _python(),
                    "dev/scripts/verify.py",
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Thin developer task wrapper around JuLia's documented commands."
    )
    parser.add_argument(
        "task",
        help=(
            "Task to run. Available tasks: "
            "install, install-backend, install-frontend, install-engine, "
            "api, web, engine, contracts, verify, focused-hardening, "
            "phase7-integration, forge-launch-gate, forge-cutover, "
            "forge-monetization-freeze, forge-beta-release-gate, "
            "forge-memory-gate, "
            "doctor, clean-web, compose-up, compose-down."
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

    if args.task == "doctor":
        return _run_doctor()
    if args.task == "clean-web":
        if args.dry_run:
            print("Would stop frontend listeners and remove dev/frontend/.next.")
            return 0
        return _run_clean_web()

    if args.task not in specs:
        parser.error(f"Unknown task '{args.task}'.")

    for spec in specs[args.task]:
        code = _run_command(spec, dry_run=args.dry_run)
        if code != 0:
            return code
    if args.dry_run:
        print("\nDry run complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
