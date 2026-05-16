from __future__ import annotations

# ruff: noqa: E402 - script inserts repo root before importing app modules.

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dev.backend.forge_config import (
    FORGE_BETA_02_ANNUAL_BILLING_ENABLED,
    FORGE_BETA_02_BASE_CARD_FREE,
    FORGE_BETA_02_BILLING_CURRENCY,
    FORGE_BETA_02_GOOGLE_OAUTH_REQUIRED_IF_DEFERRED,
    FORGE_BETA_02_OPTIONAL_MONETIZATION_EXPERIMENTS,
    FORGE_BETA_02_PAYMENT_PROVIDER,
    FORGE_BETA_02_PLAN_CONTRACTS,
    FORGE_BETA_02_PREMIUM_CARD_COSMETICS_IN_INITIAL_RELEASE,
    FORGE_BETA_02_SUBSCRIPTIONS_INCLUDE_PLATFORM_AI,
    FORGE_BETA_02_SUBSCRIPTION_MODEL,
    FORGE_PHASE7_CUTOVER_REPORT_PATH,
    FORGE_PHASE8_MONETIZATION_REPORT_PATH,
)


DEFAULT_PHASE7_REPORT_PATH = ROOT / FORGE_PHASE7_CUTOVER_REPORT_PATH
DEFAULT_PLAN_PATH = ROOT / "extra" / "jplan" / "forge-beta-0.2-monetization-plan.md"
DEFAULT_PRICING_DOC_PATH = ROOT / "extra" / "docs" / "forge-beta-0.2-pricing-and-billing.md"
DEFAULT_DOCTRINE_PATH = (
    ROOT / "extra" / "docs" / "adr" / "forge-beta-0.2-monetization-doctrine-v1.md"
)
DEFAULT_REPORT_PATH = ROOT / FORGE_PHASE8_MONETIZATION_REPORT_PATH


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


def _extract_report_field(report_path: Path, field_name: str) -> str:
    if not report_path.exists():
        return "missing"
    marker = f"- {field_name}:"
    for line in report_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(marker):
            parts = line.split("`")
            if len(parts) >= 2:
                return parts[1].strip() or "unknown"
            return line[len(marker):].strip() or "unknown"
    return "unknown"


def _format_money(cents: int) -> str:
    if cents <= 0:
        return "$0/mo"
    if cents % 100 == 0:
        return f"${cents // 100}/mo"
    return f"${cents / 100:.2f}/mo"


def _format_bytes(value: int) -> str:
    gib = 1024 * 1024 * 1024
    mib = 1024 * 1024
    if value >= gib and value % gib == 0:
        return f"{value // gib} GB"
    if value >= mib and value % mib == 0:
        return f"{value // mib} MB"
    return f"{value} bytes"


def _build_plan_table() -> str:
    lines = [
        "| Plan | Monthly price | Storage | Active projects | Upload/day | Max file | Upload rate | Internal key |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for plan in FORGE_BETA_02_PLAN_CONTRACTS:
        lines.append(
            "| "
            + plan.plan_id
            + " | "
            + _format_money(plan.monthly_price_cents)
            + " | "
            + _format_bytes(plan.storage_cap_bytes)
            + " | "
            + str(plan.max_active_projects)
            + " | "
            + _format_bytes(plan.max_upload_bandwidth_day_bytes)
            + " | "
            + _format_bytes(plan.max_file_size_bytes)
            + " | "
            + str(plan.upload_rate_limit_count)
            + " uploads / 5 min"
            + " | "
            + plan.internal_plan_key
            + " |"
        )
    return "\n".join(lines)


def _build_plan_notes() -> str:
    lines: list[str] = []
    for plan in FORGE_BETA_02_PLAN_CONTRACTS:
        lines.append(f"- `{plan.plan_id}`: {plan.notes}")
    return "\n".join(lines)


def _build_report(
    *,
    phase7_report_path: Path,
    plan_path: Path,
    pricing_doc_path: Path,
    doctrine_path: Path,
    command_results: list[CommandResult],
) -> str:
    phase7_status = _extract_report_field(phase7_report_path, "Status")
    phase7_public_status = _extract_report_field(phase7_report_path, "Public status")
    commit_hash = _stdout_for(command_results, "Current commit") or "<unknown>"
    branch = _stdout_for(command_results, "Current branch") or "<unknown>"
    tags = _stdout_for(command_results, "Tags at HEAD") or "(none)"

    annual_billing = "disabled" if not FORGE_BETA_02_ANNUAL_BILLING_ENABLED else "enabled"
    google_oauth_rule = (
        "not required for beta 0.2 if it was deferred from beta 0.1"
        if not FORGE_BETA_02_GOOGLE_OAUTH_REQUIRED_IF_DEFERRED
        else "required before beta 0.2 payment launch"
    )
    ai_rule = (
        "subscriptions do not include platform AI credits"
        if not FORGE_BETA_02_SUBSCRIPTIONS_INCLUDE_PLATFORM_AI
        else "subscriptions include platform AI access"
    )
    card_rule = (
        "base identity card stays free"
        if FORGE_BETA_02_BASE_CARD_FREE
        else "identity card becomes a paid surface"
    )
    premium_cosmetics_rule = (
        "not in the initial beta 0.2 payment release"
        if not FORGE_BETA_02_PREMIUM_CARD_COSMETICS_IN_INITIAL_RELEASE
        else "in the initial beta 0.2 payment release"
    )

    lines: list[str] = [
        "# Forge Phase 8 Beta 0.2 Monetization Contract Freeze",
        "",
        f"- Generated: `{_utc_now()}`",
        "- Status: `frozen`",
        f"- Phase 7 report: `{_relative_path(phase7_report_path)}`",
        f"- Phase 7 status: `{phase7_status}`",
        f"- Phase 7 public status: `{phase7_public_status}`",
        f"- Payment provider: `{FORGE_BETA_02_PAYMENT_PROVIDER}`",
        f"- Billing currency: `{FORGE_BETA_02_BILLING_CURRENCY}`",
        f"- Subscription model: `{FORGE_BETA_02_SUBSCRIPTION_MODEL}`",
        "",
        "## Paid Plan Contract",
        "",
        _build_plan_table(),
        "",
        "## Contract Notes",
        "",
        _build_plan_notes(),
        "",
        "## Access and Identity Rules",
        "",
        f"- Google OAuth rule: {google_oauth_rule}.",
        f"- AI entitlement rule: {ai_rule}.",
        f"- Card rule: {card_rule}.",
        f"- Premium card cosmetics rule: {premium_cosmetics_rule}.",
        f"- Optional monetization experiments: `{', '.join(FORGE_BETA_02_OPTIONAL_MONETIZATION_EXPERIMENTS)}`.",
        f"- Annual billing: `{annual_billing}`.",
        "",
        "## Supporting Documents",
        "",
        f"- Monetization plan: `{_relative_path(plan_path)}`",
        f"- Pricing and billing doc: `{_relative_path(pricing_doc_path)}`",
        f"- Doctrine ADR: `{_relative_path(doctrine_path)}`",
        "",
        "## Repo Provenance",
        "",
        f"- Current branch: `{branch}`",
        f"- Commit hash: `{commit_hash}`",
        f"- Tags at `HEAD`: `{tags}`",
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
        description="Capture the frozen Forge beta 0.2 monetization contract after beta 0.1 launch observation."
    )
    parser.add_argument(
        "--phase7-report",
        default=str(DEFAULT_PHASE7_REPORT_PATH),
        help="Path to the Forge Phase 7 live-ops report.",
    )
    parser.add_argument(
        "--plan-path",
        default=str(DEFAULT_PLAN_PATH),
        help="Path to the beta 0.2 monetization implementation plan.",
    )
    parser.add_argument(
        "--pricing-doc",
        default=str(DEFAULT_PRICING_DOC_PATH),
        help="Path to the beta 0.2 pricing and billing doc.",
    )
    parser.add_argument(
        "--doctrine-path",
        default=str(DEFAULT_DOCTRINE_PATH),
        help="Path to the beta 0.2 monetization doctrine ADR.",
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_REPORT_PATH),
        help="Where to write the markdown monetization-freeze report.",
    )
    parser.add_argument(
        "--no-write-report",
        action="store_true",
        help="Run the capture workflow without writing the markdown report file.",
    )
    args = parser.parse_args(argv)

    phase7_report_path = Path(args.phase7_report).resolve()
    plan_path = Path(args.plan_path).resolve()
    pricing_doc_path = Path(args.pricing_doc).resolve()
    doctrine_path = Path(args.doctrine_path).resolve()

    for path, label in (
        (plan_path, "Monetization plan"),
        (pricing_doc_path, "Pricing doc"),
        (doctrine_path, "Doctrine ADR"),
    ):
        if not path.exists():
            raise FileNotFoundError(f"{label} not found: {path}")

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
        phase7_report_path=phase7_report_path,
        plan_path=plan_path,
        pricing_doc_path=pricing_doc_path,
        doctrine_path=doctrine_path,
        command_results=command_results,
    )
    print(report)

    if not args.no_write_report:
        report_path = Path(args.report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
