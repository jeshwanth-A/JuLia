from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
RUNNER_PATH = ROOT / "harness" / "fora" / "scripts" / "forge_phase6_launch_runner.py"
SMOKE_CHECKLIST_PATH = (
    ROOT / "harness" / "fora" / "deploy" / "smoke-check.sh"
)
ROLLBACK_STEPS_PATH = ROOT / "docs" / "forge-production-runbook.md"
VERIFY_PATH = ROOT / "harness" / "fora" / "scripts" / "verify.py"
DEPLOY_README_PATH = ROOT / "harness" / "fora" / "deploy" / "README.md"
PHASE7_README_PATH = ROOT / "harness" / "fora" / "deploy" / "phase7" / "README.md"


def _load_runner_module():
    spec = importlib.util.spec_from_file_location(
        "forge_phase6_launch_runner",
        RUNNER_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_phase6_runner_targets_cover_backend_and_frontend_beta_contracts() -> None:
    runner = _load_runner_module()

    assert (
        "harness/fora/tests/test_forge_phase6_launch_smoke.py" in runner.DEFAULT_BACKEND_TARGETS
    )
    assert (
        "harness/fora/tests/test_forge_phase2_backend_authority.py"
        in runner.DEFAULT_BACKEND_TARGETS
    )
    assert "src/app/account/page.test.tsx" in runner.DEFAULT_FRONTEND_TARGETS
    assert "src/app/plugins/page.test.tsx" in runner.DEFAULT_FRONTEND_TARGETS
    assert "src/app/auth-guardrails.test.tsx" in runner.DEFAULT_FRONTEND_TARGETS


def test_phase6_artifacts_exist_with_required_sections() -> None:
    smoke = SMOKE_CHECKLIST_PATH.read_text(encoding="utf-8")
    rollback = ROLLBACK_STEPS_PATH.read_text(encoding="utf-8")
    deploy_readme = DEPLOY_README_PATH.read_text(encoding="utf-8")
    phase7 = PHASE7_README_PATH.read_text(encoding="utf-8")

    assert "## Phase 6 Launch Gate" in deploy_readme
    assert "forge_phase6_launch_runner.py" in deploy_readme
    assert "assert_service_health engine" in smoke
    assert 'assert_json_status "${origin}/ready" status ok' in smoke
    assert "/opencode/global/health" not in smoke

    assert "## Health Checks" in rollback
    assert "/srv/forge/bin/rollback-release.sh" in rollback
    assert "last known good release" in rollback.lower()
    assert "aiearngrok@gmail.com" in rollback
    assert "signup" in rollback.lower()
    assert "500 MB" in phase7


def test_phase6_verify_entrypoints_reference_launch_gate_runner() -> None:
    verify_text = VERIFY_PATH.read_text(encoding="utf-8")
    deploy_readme = DEPLOY_README_PATH.read_text(encoding="utf-8")

    assert "--only-forge-launch-gate" in verify_text
    assert "forge_phase6_launch_runner.py" in verify_text
    assert "forge_phase6_launch_runner.py" in deploy_readme
    assert "forge_phase7_cutover_runner.py" in deploy_readme
