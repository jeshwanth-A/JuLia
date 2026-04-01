from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = ROOT / "dev" / "scripts" / "phase7_integration_runner.py"
MANUAL_TRANSCRIPTS_PATH = ROOT / "extra" / "reports" / "phase7-manual-transcripts.json"
ROLLOUT_NOTES_PATH = ROOT / "extra" / "reports" / "phase7-rollout-notes.md"


def _load_runner_module():
    spec = importlib.util.spec_from_file_location(
        "phase7_integration_runner", RUNNER_PATH
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_phase7_runner_targets_cover_behavior_runtime_and_frontend_lanes() -> None:
    runner = _load_runner_module()

    assert (
        "dev/tests/test_phase7_integration_freeze.py"
        in runner.DEFAULT_INTEGRATION_TARGETS
    )
    assert (
        "src/components/workspace/AgentChatPanel.test.tsx"
        in runner.DEFAULT_FRONTEND_TARGETS
    )


def test_phase7_manual_transcripts_cover_success_and_boundary_cases() -> None:
    payload = json.loads(MANUAL_TRANSCRIPTS_PATH.read_text(encoding="utf-8"))
    transcripts = [
        item for item in payload.get("transcripts", []) if isinstance(item, dict)
    ]

    categories = {str(item.get("category", "")).strip() for item in transcripts}
    transcript_ids = {
        str(item.get("transcript_id", "")).strip() for item in transcripts
    }

    assert {"success", "boundary"}.issubset(categories)
    assert {
        "success_reversible_first_move",
        "success_recovery_continue",
        "boundary_destructive_confirmation",
        "boundary_external_confirmation",
    }.issubset(transcript_ids)


def test_phase7_rollout_notes_name_required_sections() -> None:
    notes = ROLLOUT_NOTES_PATH.read_text(encoding="utf-8")

    assert "## What was deleted" in notes
    assert "## What replaced it" in notes
    assert "## What remains platform controlled" in notes
    assert "## Regressions to watch" in notes
