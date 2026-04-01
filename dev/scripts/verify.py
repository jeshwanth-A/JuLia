from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = ROOT / "dev" / "frontend"
RUNTIME_SPINE_RUNNER_PATH = ROOT / "dev" / "scripts" / "phase6_verification_runner.py"
PHASE7_RUNNER_PATH = ROOT / "dev" / "scripts" / "phase7_integration_runner.py"


def run_step(command: list[str], cwd: Path) -> int:
    print(f"\n==> {' '.join(command)} (cwd={cwd})")
    env = dict(os.environ)
    if len(command) >= 3 and command[1:3] == ["-m", "pytest"]:
        env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    completed = subprocess.run(command, cwd=str(cwd), check=False, env=env)
    if completed.returncode != 0:
        print(f"FAILED: {' '.join(command)}")
    return completed.returncode


def _resolve_npm_executable() -> str:
    candidates = ["npm.cmd", "npm"] if os.name == "nt" else ["npm"]
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError("npm executable was not found on PATH.")


def _build_steps(*, focused_runtime_spine: bool, only_phase7_integration: bool):
    if only_phase7_integration:
        return [([sys.executable, str(PHASE7_RUNNER_PATH.relative_to(ROOT))], ROOT)]
    if focused_runtime_spine:
        return [([sys.executable, str(RUNTIME_SPINE_RUNNER_PATH.relative_to(ROOT))], ROOT)]

    npm_bin = _resolve_npm_executable()
    return [
        ([sys.executable, str(RUNTIME_SPINE_RUNNER_PATH.relative_to(ROOT))], ROOT),
        ([sys.executable, "dev/scripts/export_openapi.py"], ROOT),
        ([sys.executable, "-m", "pytest", "-q"], ROOT),
        ([npm_bin, "run", "test"], WEB_ROOT),
        ([npm_bin, "run", "lint", "--", "--no-cache"], WEB_ROOT),
        ([npm_bin, "run", "build"], WEB_ROOT),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run JuLia verification gates."
    )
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
    args = parser.parse_args(argv)

    if args.focused_runtime_spine and args.only_phase7_integration:
        parser.error(
            "--focused-hardening/--focused-runtime-spine cannot be combined with "
            "--only-phase7-integration."
        )

    steps = _build_steps(
        focused_runtime_spine=bool(args.focused_runtime_spine),
        only_phase7_integration=bool(args.only_phase7_integration),
    )
    for command, cwd in steps:
        code = run_step(command, cwd)
        if code != 0:
            return code
    print("\nVerification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
