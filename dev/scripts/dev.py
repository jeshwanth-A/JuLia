from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = ROOT / "dev" / "frontend"
ENGINE_ROOT = ROOT / "dev" / "engine"
DEFAULT_FRONTEND_ENV = {
    "NEXT_PUBLIC_API_BASE_URL": "http://localhost:8000",
    "NEXT_PUBLIC_API_URL": "http://localhost:8000",
    "NEXT_PUBLIC_WS_URL": "ws://localhost:8000",
    "NEXT_PUBLIC_OPENCODE_URL": "http://localhost:4096",
}


@dataclass(frozen=True)
class CommandSpec:
    label: str
    cwd: Path
    display_command: tuple[str, ...]
    command_factory: Callable[[], tuple[str, ...]]
    extra_env: dict[str, str] = field(default_factory=dict)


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
                    "--reload",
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
                    "--reload",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "8000",
                ),
            )
        ],
        "web": [
            CommandSpec(
                label="Start JuLia web app",
                cwd=WEB_ROOT,
                display_command=("npm", "run", "dev"),
                command_factory=lambda: (_npm(), "run", "dev"),
                extra_env=DEFAULT_FRONTEND_ENV,
            )
        ],
        "engine": [
            CommandSpec(
                label="Start OpenCode engine",
                cwd=ENGINE_ROOT,
                display_command=("bun", "run", "serve.ts"),
                command_factory=lambda: (_bun(), "run", "serve.ts"),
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
    command = spec.command_factory()
    env = dict(os.environ)
    for key, value in spec.extra_env.items():
        env.setdefault(key, value)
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
            "forge-monetization-freeze, "
            "compose-up, compose-down."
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
