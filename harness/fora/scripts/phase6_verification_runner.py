from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REPORT_PATH = (
    ROOT / "extra" / "reports" / "phase6-runtime-spine-verification-latest.md"
)
DEFAULT_TARGETS = [
    "harness/fora/tests/test_phase0_orchestration_regression.py",
    "harness/fora/tests/test_phase1_visibility_firewall.py",
    "harness/fora/tests/test_phase4_response_interaction_contract.py",
    "harness/fora/tests/test_phase4_selection_scope.py",
    "harness/fora/tests/test_phase5_behavior_regressions.py",
    "harness/fora/tests/test_phase6_task_graph_kernel.py",
]
SCENARIO_COVERAGE = [
    {
        "area": "interaction round-trip and continuation",
        "expectation": "Canonical response_interaction applies state patches, rehydrates the active canvas, and continues the same work item by default.",
        "covered_by": [
            "harness/fora/tests/test_phase4_response_interaction_contract.py::test_phase4_api_routes_apply_and_continue_response_interaction",
            "harness/fora/tests/test_phase5_behavior_regressions.py::test_phase5_response_interaction_rehydrates_media_and_continues_after_user_steering",
        ],
    },
    {
        "area": "proposal and execution-scope inheritance",
        "expectation": "Approved scope is reused across follow-up turns and still hard-blocks out-of-scope execution.",
        "covered_by": [
            "harness/fora/tests/test_phase4_selection_scope.py::test_phase4_proposal_manager_reuses_locked_scope_across_follow_up_turns",
            "harness/fora/tests/test_phase4_selection_scope.py::test_phase4_tool_manager_enforces_current_execution_scope",
        ],
    },
    {
        "area": "task-graph planning and scheduler governance",
        "expectation": "Graphs are planned before execution, parallel reads batch safely, and conflicting writes serialize.",
        "covered_by": [
            "harness/fora/tests/test_phase6_task_graph_kernel.py::test_phase4_task_graph_service_plans_graph_before_governed_execution",
            "harness/fora/tests/test_phase6_task_graph_kernel.py::test_phase6_scheduler_batches_parallel_reads_and_serializes_conflicting_writes",
        ],
    },
    {
        "area": "child-agent envelope and governed golden path",
        "expectation": "Child scope narrows to the parent envelope and a governed continuation turn reconciles child work into the final task graph and response envelope.",
        "covered_by": [
            "harness/fora/tests/test_phase6_task_graph_kernel.py::test_phase6_child_agent_envelope_narrows_scope_and_output_contract",
            "harness/fora/tests/test_phase6_task_graph_kernel.py::test_phase6_governed_turn_golden_path_locks_scope_reuses_canvas_and_reconciles_child_work",
        ],
    },
    {
        "area": "public/private payload firewall and compatibility window",
        "expectation": "Canonical envelope fields remain user-safe while legacy response/steps compatibility fields stay in sync during migration.",
        "covered_by": [
            "harness/fora/tests/test_phase1_visibility_firewall.py::test_agent_service_query_returns_safe_public_payload_and_safe_compat_steps",
            "harness/fora/tests/test_phase1_visibility_firewall.py::test_agent_service_dual_shape_payload_keeps_legacy_fields_in_sync_with_canonical_envelope",
        ],
    },
    {
        "area": "output normalization and route-candidate hygiene",
        "expectation": "Agent outputs normalize cleanly from mappings or dataclasses, and RouteCandidateRecord survives export/import into turn-intent payloads.",
        "covered_by": [
            "harness/fora/tests/test_phase6_task_graph_kernel.py::test_phase6_agent_service_accepts_dataclass_agent_output",
            "harness/fora/tests/test_phase6_task_graph_kernel.py::test_phase6_route_candidate_records_round_trip_through_turn_intent_contract",
        ],
    },
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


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
    targets: list[str],
    completed: subprocess.CompletedProcess[str],
) -> str:
    command = [sys.executable, "-m", "pytest", "-q", *targets]
    lines: list[str] = [
        "# Phase 6 Runtime Spine Verification",
        "",
        f"- Generated: `{_utc_now()}`",
        f"- Status: `{'passed' if completed.returncode == 0 else 'failed'}`",
        f"- Command: `{' '.join(command)}`",
        "",
        "## Focused Coverage",
        "",
        "| Area | Expectation | Covered by |",
        "| --- | --- | --- |",
    ]

    for scenario in SCENARIO_COVERAGE:
        covered_by = "<br>".join(item for item in scenario["covered_by"]) or "n/a"
        lines.append(
            "| "
            + scenario["area"].replace("|", "\\|")
            + " | "
            + scenario["expectation"].replace("|", "\\|")
            + " | "
            + covered_by.replace("|", "\\|")
            + " |"
        )

    lines.extend(
        [
            "",
            "## Focused Targets",
            "",
        ]
    )
    for target in targets:
        lines.append(f"- `{target}`")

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
        description="Run the focused Phase 6 runtime-spine verification pack."
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_REPORT_PATH),
        help="Where to write the markdown Phase 6 verification report.",
    )
    parser.add_argument(
        "--no-write-report",
        action="store_true",
        help="Run the pack without writing the markdown report file.",
    )
    parser.add_argument(
        "--pytest-target",
        action="append",
        default=[],
        help="Append an explicit pytest target. Can be provided multiple times.",
    )
    args = parser.parse_args(argv)

    targets = list(DEFAULT_TARGETS)
    targets.extend(
        str(item).strip() for item in list(args.pytest_target or []) if str(item).strip()
    )
    deduped_targets: list[str] = []
    seen: set[str] = set()
    for target in targets:
        if target in seen:
            continue
        seen.add(target)
        deduped_targets.append(target)

    completed = _run_pytest(deduped_targets)
    report = _build_report(targets=deduped_targets, completed=completed)
    print(report)

    if not args.no_write_report:
        report_path = Path(args.report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")

    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
