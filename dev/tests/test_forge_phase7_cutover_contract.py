from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

from dev.backend import forge_config


ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = ROOT / "dev" / "scripts" / "forge_phase7_cutover_runner.py"
DEPLOY_README_PATH = ROOT / "dev" / "deploy" / "README.md"
PHASE7_README_PATH = ROOT / "dev" / "deploy" / "phase7" / "README.md"
VERIFY_PATH = ROOT / "dev" / "scripts" / "verify.py"
DEV_WRAPPER_PATH = ROOT / "dev" / "scripts" / "dev.py"
TOP_README_PATH = ROOT / "README.md"
CHECKLIST_PATH = ROOT / "extra" / "reports" / "forge-phase7-cutover-checklist.md"
ROLLBACK_NOTE_PATH = (
    ROOT / "extra" / "reports" / "forge-phase7-first-24h-rollback-note.md"
)
LATEST_REPORT_PATH = ROOT / "extra" / "reports" / "forge-phase7-live-ops-latest.md"
ADR_PATH = (
    ROOT / "extra" / "docs" / "adr" / "forge-beta-0.1-cutover-operations-doctrine-v1.md"
)


def _load_runner_module():
    spec = importlib.util.spec_from_file_location(
        "forge_phase7_cutover_runner",
        RUNNER_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_phase7_constants_are_importable() -> None:
    assert forge_config.FORGE_LAUNCH_TAG_PREFIX == "forge-beta-0.1"
    assert forge_config.FORGE_LAUNCH_TAG_ANNOTATION == "Forge beta 0.1 public launch"
    assert forge_config.FORGE_ALLOWED_BACKUP_MODES == (
        "digitalocean_backups",
        "digitalocean_snapshot",
    )
    assert forge_config.FORGE_DEFAULT_BACKUP_MODE == "digitalocean_backups"
    assert forge_config.FORGE_UPTIME_HEALTH_PATH == "/health"
    assert forge_config.FORGE_UPTIME_TARGET_URL == "https://forgefora.com/health"
    assert forge_config.FORGE_UPTIME_FALLBACK_URL == "https://forgefora.com"
    assert forge_config.FORGE_FIRST_WINDOW_HOURS == 24
    assert forge_config.FORGE_FIRST_WINDOW_WATCH_AREAS == (
        "auth_failures",
        "smtp_delivery",
        "quota_enforcement",
        "storage_growth",
    )
    assert (
        forge_config.FORGE_PHASE7_CUTOVER_REPORT_PATH
        == "extra/reports/forge-phase7-live-ops-latest.md"
    )


def test_phase7_artifacts_exist() -> None:
    assert RUNNER_PATH.exists()
    assert PHASE7_README_PATH.exists()
    assert CHECKLIST_PATH.exists()
    assert ROLLBACK_NOTE_PATH.exists()
    assert ADR_PATH.exists()
    assert LATEST_REPORT_PATH.exists()


def test_phase7_runner_defaults_freeze_phase6_dependency_and_report_targets() -> None:
    runner = _load_runner_module()

    assert runner.DEFAULT_PHASE6_REPORT_PATH == (
        ROOT / "extra" / "reports" / "forge-phase6-launch-gate-latest.md"
    )
    assert runner.DEFAULT_CHECKLIST_PATH == CHECKLIST_PATH
    assert runner.DEFAULT_ROLLBACK_NOTE_PATH == ROLLBACK_NOTE_PATH
    assert runner.DEFAULT_REPORT_PATH == LATEST_REPORT_PATH
    assert runner.DEFAULT_MONITOR_URL == forge_config.FORGE_UPTIME_TARGET_URL
    assert runner.DEFAULT_BACKUP_MODE == forge_config.FORGE_DEFAULT_BACKUP_MODE


def test_phase7_checklist_and_rollback_note_cover_launch_window_risks() -> None:
    checklist = CHECKLIST_PATH.read_text(encoding="utf-8")
    rollback = ROLLBACK_NOTE_PATH.read_text(encoding="utf-8")
    report = LATEST_REPORT_PATH.read_text(encoding="utf-8")

    assert "## Cutover actions" in checklist
    assert "DigitalOcean" in checklist
    assert "uptime monitor" in checklist.lower()
    assert "aiearngrok@gmail.com" in checklist
    assert "signup order" in checklist.lower()
    assert "500 MB" in checklist

    assert "## First 24 hours rollback triggers" in rollback
    assert "docker compose -f docker-compose.prod.yml" in rollback
    assert "auth" in rollback.lower()
    assert "SMTP" in rollback
    assert "storage" in rollback.lower()

    assert "## Exact Live Config" in report
    assert "## Public Cutover Checklist" in report
    assert "## First 24 Hours Rollback Note" in report
    assert "https://forgefora.com/health" in report


def test_phase7_docs_and_entrypoints_reference_cutover_workflow() -> None:
    deploy_readme = DEPLOY_README_PATH.read_text(encoding="utf-8")
    phase7_readme = PHASE7_README_PATH.read_text(encoding="utf-8")
    verify_text = VERIFY_PATH.read_text(encoding="utf-8")
    dev_wrapper = DEV_WRAPPER_PATH.read_text(encoding="utf-8")
    top_readme = TOP_README_PATH.read_text(encoding="utf-8")
    adr_text = ADR_PATH.read_text(encoding="utf-8")

    assert "forge_phase7_cutover_runner.py" in deploy_readme
    assert "dev/deploy/phase7/README.md" in deploy_readme
    assert "forge-phase7-live-ops-latest.md" in deploy_readme

    assert "git tag -a forge-beta-0.1-launch" in phase7_readme
    assert "DigitalOcean" in phase7_readme
    assert "https://forgefora.com/health" in phase7_readme
    assert "signup order" in phase7_readme.lower()

    assert "--only-forge-cutover" in verify_text
    assert "forge_phase7_cutover_runner.py" in verify_text
    assert "forge-cutover" in dev_wrapper
    assert "--only-forge-cutover" in dev_wrapper

    assert "forge_phase7_cutover_runner.py" in top_readme
    assert "forge-phase7-live-ops-latest.md" in top_readme
    assert "Phase `7`" in adr_text
    assert "https://forgefora.com/health" in adr_text
