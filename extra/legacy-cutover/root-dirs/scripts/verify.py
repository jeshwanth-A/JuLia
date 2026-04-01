from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "dev" / "frontend"
NPM_BIN = "npm.cmd" if os.name == "nt" else "npm"


def run_step(command: list[str], cwd: Path) -> int:
    print(f"\n==> {' '.join(command)} (cwd={cwd})")
    env = dict(os.environ)
    if len(command) >= 3 and command[1:3] == ["-m", "pytest"]:
        env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    completed = subprocess.run(command, cwd=str(cwd), check=False, env=env)
    if completed.returncode != 0:
        print(f"FAILED: {' '.join(command)}")
    return completed.returncode


def main() -> int:
    steps: list[tuple[list[str], Path]] = [
        ([sys.executable, "scripts/export_openapi.py"], ROOT),
        ([sys.executable, "-m", "pytest", "-q"], ROOT),
        ([NPM_BIN, "run", "lint", "--", "--no-cache"], WEB_ROOT),
        ([NPM_BIN, "run", "build"], WEB_ROOT),
    ]
    for command, cwd in steps:
        code = run_step(command, cwd)
        if code != 0:
            return code
    print("\nVerification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
