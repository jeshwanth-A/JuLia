from __future__ import annotations

# ruff: noqa: E402 - script inserts repo root before importing app modules.

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness.fora.backend.forge_config import (
    FORGE_ALLOWED_BACKUP_MODES,
    FORGE_DEFAULT_BACKUP_MODE,
    FORGE_DOMAIN,
    FORGE_FIRST_WINDOW_HOURS,
    FORGE_PHASE6_REPORT_PATH,
    FORGE_PHASE7_CUTOVER_REPORT_PATH,
    FORGE_PRODUCTION_HOST,
    FORGE_PUBLIC_URL,
    FORGE_RELEASE_BRANCH,
    FORGE_RUNTIME_DOCKER_VOLUMES,
    FORGE_SERVER_CONFIG_DIR,
    FORGE_SERVER_CURRENT_DIR,
    FORGE_UPTIME_FALLBACK_URL,
    FORGE_UPTIME_TARGET_URL,
)

DEFAULT_PHASE6_REPORT_PATH = ROOT / FORGE_PHASE6_REPORT_PATH
DEFAULT_CHECKLIST_PATH = (
    ROOT / "harness" / "fora" / "deploy" / "phase7" / "README.md"
)
DEFAULT_ROLLBACK_NOTE_PATH = (
    ROOT / "docs" / "forge-production-runbook.md"
)
DEFAULT_REPORT_PATH = ROOT / FORGE_PHASE7_CUTOVER_REPORT_PATH
DEFAULT_LIVE_URL = FORGE_PUBLIC_URL
DEFAULT_MONITOR_URL = FORGE_UPTIME_TARGET_URL
DEFAULT_BACKUP_MODE = FORGE_DEFAULT_BACKUP_MODE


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


def _run_command(*, label: str, command: tuple[str, ...], cwd: Path) -> CommandResult:
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return CommandResult(
        label=label,
        command=command,
        cwd=cwd,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _extract_phase6_status(report_path: Path) -> str:
    if not report_path.exists():
        return "missing"
    for line in report_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("- Status:"):
            parts = line.split("`")
            if len(parts) >= 2:
                return parts[1].strip() or "unknown"
    return "unknown"


def _render_output_block(label: str, content: str) -> str:
    cleaned = str(content or "").strip()
    if not cleaned:
        cleaned = "(empty)"
    return f"### {label}\n\n```text\n{cleaned}\n```\n"


def _stdout_for(results: list[CommandResult], label: str) -> str:
    for result in results:
        if result.label == label:
            return str(result.stdout).strip()
    return ""


def _build_report(
    *,
    phase6_report_path: Path,
    checklist_path: Path,
    rollback_note_path: Path,
    command_results: list[CommandResult],
    launch_tag: str,
    live_url: str,
    monitor_url: str,
    backup_mode: str,
    server_host: str,
    operator: str,
    public_status: str,
    monitor_name: str,
) -> str:
    phase6_status = _extract_phase6_status(phase6_report_path)
    commands_ok = all(result.returncode == 0 for result in command_results)
    tree_clean = _stdout_for(command_results, "Working tree status") == ""
    status = (
        "ready"
        if commands_ok and tree_clean and phase6_status == "passed"
        else "attention_needed"
    )
    commit_hash = _stdout_for(command_results, "Current commit") or "<unknown>"
    branch = _stdout_for(command_results, "Current branch") or "<unknown>"
    tags = _stdout_for(command_results, "Tags at HEAD") or "(none)"

    lines: list[str] = [
        "# Forge Phase 7 Cutover and Early Operations",
        "",
        f"- Generated: `{_utc_now()}`",
        f"- Status: `{status}`",
        f"- Public status: `{public_status}`",
        f"- Operator: `{operator}`",
        f"- Launch tag: `{launch_tag}`",
        f"- Live URL: `{live_url}`",
        f"- Uptime monitor URL: `{monitor_url}`",
        f"- Backup mode: `{backup_mode}`",
        f"- Phase 6 report: `{_relative_path(phase6_report_path)}`",
        f"- Phase 6 status: `{phase6_status}`",
        "",
        "## Exact Live Config",
        "",
        f"- Domain: `{FORGE_DOMAIN}`",
        f"- Public origin: `{live_url}`",
        f"- Release branch: `{FORGE_RELEASE_BRANCH}`",
        f"- Current branch: `{branch}`",
        f"- Commit hash: `{commit_hash}`",
        f"- Launch tag: `{launch_tag}`",
        f"- Tags at `HEAD`: `{tags}`",
        f"- Server provider: `{FORGE_PRODUCTION_HOST}`",
        f"- Server host: `{server_host}`",
        f"- Backup mode: `{backup_mode}`",
        f"- Uptime monitor: `{monitor_name}`",
        f"- Uptime target: `{monitor_url}`",
        f"- Uptime fallback: `{FORGE_UPTIME_FALLBACK_URL}`",
        f"- Runtime volumes: `{', '.join(FORGE_RUNTIME_DOCKER_VOLUMES)}`",
        f"- Current release path: `{FORGE_SERVER_CURRENT_DIR}`",
        f"- App env file: `{FORGE_SERVER_CONFIG_DIR}/.env.production`",
        f"- Server env file: `{FORGE_SERVER_CONFIG_DIR}/.env.server`",
        "- Founder admin email: `aiearngrok@gmail.com`",
        "- Account identity numbering follows actual signup order with no reserved usernames or forge names.",
        f"- First supervised window: `{FORGE_FIRST_WINDOW_HOURS} hours`",
        "",
        "## Public Cutover Checklist",
        "",
        _read_text(checklist_path),
        "",
        "## First 24 Hours Rollback Note",
        "",
        _read_text(rollback_note_path),
        "",
        "## Command Output",
        "",
    ]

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
        description="Capture the Forge beta 0.1 Phase 7 cutover and early-operations record."
    )
    parser.add_argument(
        "--phase6-report",
        default=str(DEFAULT_PHASE6_REPORT_PATH),
        help="Path to the Forge Phase 6 launch-gate report.",
    )
    parser.add_argument(
        "--cutover-checklist",
        default=str(DEFAULT_CHECKLIST_PATH),
        help="Path to the Phase 7 cutover checklist markdown file.",
    )
    parser.add_argument(
        "--rollback-note",
        default=str(DEFAULT_ROLLBACK_NOTE_PATH),
        help="Path to the Phase 7 first-24-hours rollback note markdown file.",
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_REPORT_PATH),
        help="Where to write the markdown cutover report.",
    )
    parser.add_argument(
        "--launch-tag",
        default="forge-beta-0.1-launch",
        help="Tag name for the public launch commit.",
    )
    parser.add_argument(
        "--live-url",
        default=DEFAULT_LIVE_URL,
        help="Public URL for the live Forge deployment.",
    )
    parser.add_argument(
        "--monitor-url",
        default=DEFAULT_MONITOR_URL,
        help="Primary uptime-monitor target URL.",
    )
    parser.add_argument(
        "--backup-mode",
        default=DEFAULT_BACKUP_MODE,
        choices=FORGE_ALLOWED_BACKUP_MODES,
        help="Backup path recorded for the production droplet.",
    )
    parser.add_argument(
        "--server-host",
        default="<digitalocean-droplet>",
        help="Droplet IP or hostname to record in the live-config report.",
    )
    parser.add_argument(
        "--operator",
        default="<operator>",
        help="Operator name to record in the live-config report.",
    )
    parser.add_argument(
        "--public-status",
        default="pending",
        help="Human-readable public exposure status, for example pending or public.",
    )
    parser.add_argument(
        "--monitor-name",
        default="basic-http",
        help="Short uptime-monitor label to record in the report.",
    )
    parser.add_argument(
        "--no-write-report",
        action="store_true",
        help="Run the capture workflow without writing the markdown report file.",
    )
    args = parser.parse_args(argv)

    phase6_report_path = Path(args.phase6_report).resolve()
    checklist_path = Path(args.cutover_checklist).resolve()
    rollback_note_path = Path(args.rollback_note).resolve()

    if not checklist_path.exists():
        raise FileNotFoundError(f"Cutover checklist not found: {checklist_path}")
    if not rollback_note_path.exists():
        raise FileNotFoundError(f"Rollback note not found: {rollback_note_path}")

    command_results = [
        _run_command(
            label="Current commit",
            command=("git", "rev-parse", "HEAD"),
            cwd=ROOT,
        ),
        _run_command(
            label="Current branch",
            command=("git", "branch", "--show-current"),
            cwd=ROOT,
        ),
        _run_command(
            label="Tags at HEAD",
            command=("git", "tag", "--points-at", "HEAD"),
            cwd=ROOT,
        ),
        _run_command(
            label="Working tree status",
            command=("git", "status", "--short"),
            cwd=ROOT,
        ),
    ]

    report = _build_report(
        phase6_report_path=phase6_report_path,
        checklist_path=checklist_path,
        rollback_note_path=rollback_note_path,
        command_results=command_results,
        launch_tag=args.launch_tag,
        live_url=args.live_url,
        monitor_url=args.monitor_url,
        backup_mode=args.backup_mode,
        server_host=args.server_host,
        operator=args.operator,
        public_status=args.public_status,
        monitor_name=args.monitor_name,
    )
    print(report)

    if not args.no_write_report:
        report_path = Path(args.report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")

    return 0 if _extract_phase6_status(phase6_report_path) == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
