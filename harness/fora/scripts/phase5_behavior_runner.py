from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FIXTURE_PATH = ROOT / "extra" / "reports" / "phase5-sovereign-behavior-fixtures.json"
DEFAULT_REPORT_PATH = ROOT / "extra" / "reports" / "phase5-behavior-run-latest.md"
DEFAULT_FIXTURES = {
    "scenarios": [
        {
            "scenario_id": "response_controls_present",
            "prompt": "Continue a reversible workspace task with response controls.",
            "after_expected_shape": "The response envelope includes action truth, continuation controls, and renderable response-interaction state.",
            "coverage": [
                "harness/fora/tests/test_phase5_behavior_regressions.py",
                "harness/fora/tests/test_phase4_response_interaction_contract.py",
            ],
        },
        {
            "scenario_id": "selection_scope_boundaries",
            "prompt": "Ask Forge to act with constrained workspace/project scope.",
            "after_expected_shape": "The runtime preserves scope metadata and blocks out-of-boundary actions behind confirmation.",
            "coverage": [
                "harness/fora/tests/test_phase4_selection_scope.py",
                "harness/fora/tests/test_phase3_turn_intent_kernel.py",
            ],
        },
    ]
}
DEFAULT_TARGETS = [
    "harness/fora/tests/test_phase5_behavior_regressions.py",
    "harness/fora/tests/test_phase4_response_interaction_contract.py",
    "harness/fora/tests/test_phase4_selection_scope.py",
    "harness/fora/tests/test_phase3_turn_intent_kernel.py",
]
PHASE5_ONLY_TARGETS = [
    "harness/fora/tests/test_phase5_behavior_regressions.py",
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load_fixtures(path: Path) -> dict[str, Any]:
    if not path.exists() and path == DEFAULT_FIXTURE_PATH:
        return deepcopy(DEFAULT_FIXTURES)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Fixture file {path} must contain an object.")
    return payload


def _run_pytest(targets: list[str]) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "pytest", "-q", *targets]
    env = dict(os.environ)
    env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    return subprocess.run(
        command,
        cwd=str(ROOT),
        check=False,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _render_output_block(label: str, content: str) -> str:
    cleaned = str(content or "").strip()
    if not cleaned:
        cleaned = "(empty)"
    return f"### {label}\n\n```text\n{cleaned}\n```\n"


def _build_report(
    *,
    fixtures: dict[str, Any],
    targets: list[str],
    completed: subprocess.CompletedProcess[str],
) -> str:
    lines: list[str] = [
        "# Phase 5 Behavior Run",
        "",
        f"- Generated: `{_utc_now()}`",
        f"- Status: `{'passed' if completed.returncode == 0 else 'failed'}`",
        f"- Command: `{' '.join([sys.executable, '-m', 'pytest', '-q', *targets])}`",
        "",
        "## Scenario Coverage",
        "",
        "| Scenario | Prompt | Expected shape | Covered by |",
        "| --- | --- | --- | --- |",
    ]

    for scenario in list(fixtures.get("scenarios") or []):
        if not isinstance(scenario, dict):
            continue
        coverage = "<br>".join(
            str(item).strip()
            for item in list(scenario.get("coverage") or [])
            if str(item).strip()
        ) or "n/a"
        lines.append(
            "| "
            + str(scenario.get("scenario_id", "")).strip()
            + " | "
            + str(scenario.get("prompt", "")).strip().replace("|", "\\|")
            + " | "
            + str(scenario.get("after_expected_shape", "")).strip().replace("|", "\\|")
            + " | "
            + coverage.replace("|", "\\|")
            + " |"
        )

    lines.extend(
        [
            "",
            "## Pytest Output",
            "",
            _render_output_block("stdout", completed.stdout),
            _render_output_block("stderr", completed.stderr),
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the curated Phase 5 sovereign-behavior regression lane."
    )
    parser.add_argument(
        "--fixtures",
        default=str(DEFAULT_FIXTURE_PATH),
        help="Path to the structured Phase 5 fixture inventory.",
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_REPORT_PATH),
        help="Where to write the markdown run report.",
    )
    parser.add_argument(
        "--no-write-report",
        action="store_true",
        help="Run the suite without writing the markdown report file.",
    )
    parser.add_argument(
        "--phase5-only",
        action="store_true",
        help="Run only the dedicated Phase 5 regression file.",
    )
    parser.add_argument(
        "--pytest-target",
        action="append",
        default=[],
        help="Append an explicit pytest target. Can be provided multiple times.",
    )
    args = parser.parse_args(argv)

    fixture_path = Path(args.fixtures).resolve()
    fixtures = _load_fixtures(fixture_path)

    targets = list(PHASE5_ONLY_TARGETS if args.phase5_only else DEFAULT_TARGETS)
    targets.extend(str(item).strip() for item in list(args.pytest_target or []) if str(item).strip())
    deduped_targets: list[str] = []
    seen: set[str] = set()
    for target in targets:
        if target in seen:
            continue
        seen.add(target)
        deduped_targets.append(target)

    completed = _run_pytest(deduped_targets)
    report = _build_report(
        fixtures=fixtures,
        targets=deduped_targets,
        completed=completed,
    )

    print(report)

    if not args.no_write_report:
        report_path = Path(args.report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")

    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
