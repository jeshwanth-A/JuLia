from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = ROOT / "harness" / "fora" / "frontend"
DEFAULT_SMOKE_CHECKLIST_PATH = (
    ROOT / "harness" / "fora" / "deploy" / "README.md"
)
DEFAULT_ROLLBACK_STEPS_PATH = (
    ROOT / "docs" / "forge-production-runbook.md"
)
DEFAULT_REPORT_PATH = ROOT / "extra" / "reports" / "forge-phase6-launch-gate-latest.md"
DEFAULT_FRONTEND_ENV = {
    "NEXT_PUBLIC_API_BASE_URL": "http://localhost:8000",
    "NEXT_PUBLIC_OPENCODE_URL": "http://localhost:8000/api/runtime/opencode",
}
DEFAULT_BACKEND_TARGETS = [
    "harness/fora/tests/test_forge_phase2_backend_authority.py",
    "harness/fora/tests/test_forge_phase6_launch_contract.py",
    "harness/fora/tests/test_forge_phase6_launch_smoke.py",
    "harness/fora/tests/integration/test_api_routes_integration.py",
]
DEFAULT_FRONTEND_TARGETS = [
    "src/app/account/page.test.tsx",
    "src/app/plugins/page.test.tsx",
    "src/app/auth-guardrails.test.tsx",
]


@dataclass(frozen=True)
class CommandResult:
    label: str
    command: tuple[str, ...]
    cwd: Path
    returncode: int
    stdout: str
    stderr: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _relative_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _resolve_npm_executable() -> str:
    candidates = ["npm.cmd", "npm"] if os.name == "nt" else ["npm"]
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError("npm executable was not found on PATH.")


def _run_command(
    *,
    label: str,
    command: tuple[str, ...],
    cwd: Path,
    extra_env: dict[str, str] | None = None,
) -> CommandResult:
    env = dict(os.environ)
    env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    for key, value in dict(extra_env or {}).items():
        env[key] = value
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    return CommandResult(
        label=label,
        command=command,
        cwd=cwd,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def _render_output_block(label: str, content: str) -> str:
    cleaned = str(content or "").strip()
    if not cleaned:
        cleaned = "(empty)"
    return f"### {label}\n\n```text\n{cleaned}\n```\n"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _build_report(
    *,
    smoke_checklist_path: Path,
    rollback_steps_path: Path,
    command_results: list[CommandResult],
) -> str:
    overall_passed = all(result.returncode == 0 for result in command_results)
    lines: list[str] = [
        "# Forge Phase 6 Launch Gate",
        "",
        f"- Generated: `{_utc_now()}`",
        f"- Status: `{'passed' if overall_passed else 'failed'}`",
        f"- Smoke checklist: `{_relative_path(smoke_checklist_path)}`",
        f"- Rollback steps: `{_relative_path(rollback_steps_path)}`",
        "",
        "## Commands",
        "",
        "| Step | Status | Command |",
        "| --- | --- | --- |",
    ]

    for result in command_results:
        lines.append(
            "| "
            + result.label.replace("|", "\\|")
            + " | "
            + ("passed" if result.returncode == 0 else "failed")
            + " | `"
            + " ".join(result.command).replace("`", "\\`")
            + "` |"
        )

    lines.extend(
        [
            "",
            "## Launch Smoke Checklist",
            "",
            _read_text(smoke_checklist_path),
            "",
            "## Rollback Steps",
            "",
            _read_text(rollback_steps_path),
            "",
            "## Command Output",
            "",
        ]
    )

    for result in command_results:
        lines.extend(
            [
                f"### {result.label}",
                "",
                f"- Cwd: `{_relative_path(result.cwd)}`",
                f"- Exit code: `{result.returncode}`",
                f"- Command: `{' '.join(result.command)}`",
                "",
                _render_output_block("stdout", result.stdout),
                _render_output_block("stderr", result.stderr),
            ]
        )

    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Forge beta 0.1 Phase 6 launch integration and verification gate."
    )
    parser.add_argument(
        "--smoke-checklist",
        default=str(DEFAULT_SMOKE_CHECKLIST_PATH),
        help="Path to the Forge launch/deploy contract markdown file.",
    )
    parser.add_argument(
        "--rollback-steps",
        default=str(DEFAULT_ROLLBACK_STEPS_PATH),
        help="Path to the Forge rollback/runbook markdown file.",
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_REPORT_PATH),
        help="Where to write the markdown launch-gate report.",
    )
    parser.add_argument(
        "--no-write-report",
        action="store_true",
        help="Run the launch gate without writing the markdown report file.",
    )
    args = parser.parse_args(argv)

    smoke_checklist_path = Path(args.smoke_checklist).resolve()
    rollback_steps_path = Path(args.rollback_steps).resolve()

    if not smoke_checklist_path.exists():
        raise FileNotFoundError(f"Smoke checklist not found: {smoke_checklist_path}")
    if not rollback_steps_path.exists():
        raise FileNotFoundError(f"Rollback steps not found: {rollback_steps_path}")

    npm_bin = _resolve_npm_executable()
    command_results = [
        _run_command(
            label="Forge phase 6 backend smoke pack",
            command=(sys.executable, "-m", "pytest", "-q", *DEFAULT_BACKEND_TARGETS),
            cwd=ROOT,
        ),
        _run_command(
            label="Forge phase 6 frontend smoke pack",
            command=(npm_bin, "run", "test", "--", *DEFAULT_FRONTEND_TARGETS),
            cwd=WEB_ROOT,
            extra_env=DEFAULT_FRONTEND_ENV,
        ),
    ]

    report = _build_report(
        smoke_checklist_path=smoke_checklist_path,
        rollback_steps_path=rollback_steps_path,
        command_results=command_results,
    )
    stdout_encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    printable_report = report.encode(stdout_encoding, errors="replace").decode(
        stdout_encoding,
        errors="replace",
    )
    print(printable_report)

    if not args.no_write_report:
        report_path = Path(args.report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")

    return 0 if all(result.returncode == 0 for result in command_results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
