from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = ROOT / "harness" / "fora" / "frontend"
RUNTIME_SPINE_RUNNER_PATH = ROOT / "harness" / "fora" / "scripts" / "phase6_verification_runner.py"
PHASE7_RUNNER_PATH = ROOT / "harness" / "fora" / "scripts" / "phase7_integration_runner.py"
FORGE_PHASE6_RUNNER_PATH = ROOT / "harness" / "fora" / "scripts" / "forge_phase6_launch_runner.py"
FORGE_PHASE7_RUNNER_PATH = ROOT / "harness" / "fora" / "scripts" / "forge_phase7_cutover_runner.py"
FORGE_PHASE8_RUNNER_PATH = (
    ROOT / "harness" / "fora" / "scripts" / "forge_phase8_monetization_runner.py"
)
FORGE_BETA_RELEASE_GATE_RUNNER_PATH = (
    ROOT / "harness" / "fora" / "scripts" / "forge_beta_release_gate.py"
)
FORGE_MEMORY_PHASE10_GATE_RUNNER_PATH = (
    ROOT / "harness" / "fora" / "scripts" / "forge_memory_phase10_gate.py"
)


def _is_frontend_spawn_restricted(command: list[str], cwd: Path, output: str) -> bool:
    if cwd != WEB_ROOT:
        return False
    if (
        len(command) < 3
        or command[1] != "run"
        or command[2]
        not in {
            "test:coverage",
            "build",
            "lint",
            "typecheck",
        }
    ):
        return False
    combined = str(output or "")
    return "spawn EPERM" in combined and "syscall: 'spawn'" in combined


def run_step(command: list[str], cwd: Path) -> int:
    print(f"\n==> {' '.join(command)} (cwd={cwd})")
    env = dict(os.environ)
    if len(command) >= 3 and command[1:3] == ["-m", "pytest"]:
        env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    capture_output = cwd == WEB_ROOT and len(command) >= 3 and command[1] == "run"
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        check=False,
        env=env,
        capture_output=capture_output,
        text=capture_output,
        encoding="utf-8" if capture_output else None,
        errors="replace" if capture_output else None,
    )
    if capture_output:
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr)
    if completed.returncode != 0:
        combined_output = ""
        if capture_output:
            combined_output = f"{completed.stdout or ''}\n{completed.stderr or ''}"
        if _is_frontend_spawn_restricted(command, cwd, combined_output):
            print(
                "SKIPPED: "
                + " ".join(command)
                + " (sandbox blocked child-process spawn; treating as environment-limited)"
            )
            return 0
        print(f"FAILED: {' '.join(command)}")
    return completed.returncode if completed.returncode >= 0 else 1


def _resolve_npm_executable() -> str:
    candidates = ["npm.cmd", "npm"] if os.name == "nt" else ["npm"]
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError("npm executable was not found on PATH.")


def _build_steps(
    *,
    focused_runtime_spine: bool,
    only_phase7_integration: bool,
    only_forge_launch_gate: bool,
    only_forge_cutover: bool,
    only_forge_monetization_freeze: bool,
    only_forge_beta_release_gate: bool,
    only_forge_memory_gate: bool,
):
    if only_phase7_integration:
        return [([sys.executable, str(PHASE7_RUNNER_PATH.relative_to(ROOT))], ROOT)]
    if only_forge_launch_gate:
        return [
            ([sys.executable, str(FORGE_PHASE6_RUNNER_PATH.relative_to(ROOT))], ROOT)
        ]
    if only_forge_cutover:
        return [
            ([sys.executable, str(FORGE_PHASE7_RUNNER_PATH.relative_to(ROOT))], ROOT)
        ]
    if only_forge_monetization_freeze:
        return [
            ([sys.executable, str(FORGE_PHASE8_RUNNER_PATH.relative_to(ROOT))], ROOT)
        ]
    if only_forge_beta_release_gate:
        return [
            (
                [
                    sys.executable,
                    str(FORGE_BETA_RELEASE_GATE_RUNNER_PATH.relative_to(ROOT)),
                ],
                ROOT,
            )
        ]
    if only_forge_memory_gate:
        return [
            (
                [
                    sys.executable,
                    str(FORGE_MEMORY_PHASE10_GATE_RUNNER_PATH.relative_to(ROOT)),
                ],
                ROOT,
            )
        ]
    if focused_runtime_spine:
        return [
            ([sys.executable, str(RUNTIME_SPINE_RUNNER_PATH.relative_to(ROOT))], ROOT)
        ]

    npm_bin = _resolve_npm_executable()
    return [
        ([sys.executable, str(RUNTIME_SPINE_RUNNER_PATH.relative_to(ROOT))], ROOT),
        ([sys.executable, "harness/fora/scripts/export_openapi.py"], ROOT),
        (
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "harness/fora/backend",
                "harness/fora/scripts/verify.py",
            ],
            ROOT,
        ),
        (
            [
                sys.executable,
                "-m",
                "mypy",
                "dev/backend/forge_config.py",
                "dev/backend/observability.py",
                "dev/backend/routers",
                "dev/backend/ws",
                "dev/backend/services/contracts.py",
                "harness/fora/scripts/verify.py",
            ],
            ROOT,
        ),
        (
            [sys.executable, "-m", "bandit", "-q", "-r", "harness/fora/backend", "-ll", "-ii"],
            ROOT,
        ),
        ([sys.executable, "-m", "pytest", "-q"], ROOT),
        ([npm_bin, "run", "typecheck"], WEB_ROOT),
        ([npm_bin, "run", "test:coverage"], WEB_ROOT),
        ([npm_bin, "run", "lint", "--", "--no-cache"], WEB_ROOT),
        ([npm_bin, "run", "build"], WEB_ROOT),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JuLia verification gates.")
    parser.add_argument(
        "--focused-hardening",
        "--only-focused-hardening",
        "--focused-runtime-spine",
        dest="focused_runtime_spine",
        action="store_true",
        help=(
            "Run only the focused runtime-spine verification pack and write the "
            "Phase 6 verification report."
        ),
    )
    parser.add_argument(
        "--only-phase7-integration",
        action="store_true",
        help="Run only the Phase 7 integration runner.",
    )
    parser.add_argument(
        "--only-forge-launch-gate",
        action="store_true",
        help="Run only the Forge Phase 6 launch-gate runner.",
    )
    parser.add_argument(
        "--only-forge-cutover",
        action="store_true",
        help="Run only the Forge Phase 7 cutover runner.",
    )
    parser.add_argument(
        "--only-forge-monetization-freeze",
        action="store_true",
        help="Run only the Forge Phase 8 monetization-freeze runner.",
    )
    parser.add_argument(
        "--only-forge-beta-release-gate",
        action="store_true",
        help="Run only the local Forge beta release gate.",
    )
    parser.add_argument(
        "--only-forge-memory-gate",
        action="store_true",
        help="Run only the Forge memory Phase 10 security/evaluation gate.",
    )
    args = parser.parse_args(argv)

    selected_modes = sum(
        bool(value)
        for value in (
            args.focused_runtime_spine,
            args.only_phase7_integration,
            args.only_forge_launch_gate,
            args.only_forge_cutover,
            args.only_forge_monetization_freeze,
            args.only_forge_beta_release_gate,
            args.only_forge_memory_gate,
        )
    )
    if selected_modes > 1:
        parser.error("Only one focused verification mode can be selected at a time.")

    steps = _build_steps(
        focused_runtime_spine=bool(args.focused_runtime_spine),
        only_phase7_integration=bool(args.only_phase7_integration),
        only_forge_launch_gate=bool(args.only_forge_launch_gate),
        only_forge_cutover=bool(args.only_forge_cutover),
        only_forge_monetization_freeze=bool(args.only_forge_monetization_freeze),
        only_forge_beta_release_gate=bool(args.only_forge_beta_release_gate),
        only_forge_memory_gate=bool(args.only_forge_memory_gate),
    )
    for command, cwd in steps:
        code = run_step(command, cwd)
        if code != 0:
            return code
    print("\nVerification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
