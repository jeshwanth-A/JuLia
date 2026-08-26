from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

from harness.fora.backend import forge_config


ROOT = Path(__file__).resolve().parents[3]
RUNNER_PATH = ROOT / "harness" / "fora" / "scripts" / "forge_phase8_monetization_runner.py"
PLAN_PATH = ROOT / "extra" / "jplan" / "forge-beta-0.2-monetization-plan.md"
PRICING_DOC_PATH = ROOT / "extra" / "docs" / "forge-beta-0.2-pricing-and-billing.md"
DOCTRINE_PATH = (
    ROOT / "extra" / "docs" / "adr" / "forge-beta-0.2-monetization-doctrine-v1.md"
)
REPORT_PATH = ROOT / "extra" / "reports" / "forge-phase8-monetization-freeze-latest.md"
CONFIG_PATH = ROOT / "harness" / "fora" / "backend" / "forge_config.py"
GLANCE_PATH = ROOT / "glance.md"
VERIFY_PATH = ROOT / "harness" / "fora" / "scripts" / "verify.py"
DEV_WRAPPER_PATH = ROOT / "harness" / "fora" / "scripts" / "dev.py"
DEPLOY_README_PATH = ROOT / "harness" / "fora" / "deploy" / "README.md"
TOP_README_PATH = ROOT / "README.md"


def _load_runner_module():
    spec = importlib.util.spec_from_file_location(
        "forge_phase8_monetization_runner",
        RUNNER_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_phase8_constants_are_importable() -> None:
    assert forge_config.FORGE_BETA_02_PAYMENT_PROVIDER == "stripe"
    assert forge_config.FORGE_BETA_02_BILLING_CURRENCY == "usd"
    assert forge_config.FORGE_BETA_02_SUBSCRIPTION_MODEL == "monthly_self_serve"
    assert forge_config.FORGE_BETA_02_ANNUAL_BILLING_ENABLED is False
    assert forge_config.FORGE_BETA_02_GOOGLE_OAUTH_REQUIRED_IF_DEFERRED is False
    assert forge_config.FORGE_BETA_02_SUBSCRIPTIONS_INCLUDE_PLATFORM_AI is False
    assert forge_config.FORGE_BETA_02_BASE_CARD_FREE is True
    assert forge_config.FORGE_BETA_02_PREMIUM_CARD_COSMETICS_IN_INITIAL_RELEASE is False
    assert forge_config.FORGE_PHASE8_MONETIZATION_REPORT_PATH == (
        "extra/reports/forge-phase8-monetization-freeze-latest.md"
    )
    assert forge_config.FORGE_BETA_02_OPTIONAL_MONETIZATION_EXPERIMENTS == (
        "premium_card_cosmetics",
        "vanity_username_changes",
        "founder_bundle",
        "gifting",
    )

    plans = {plan.plan_id: plan for plan in forge_config.FORGE_BETA_02_PLAN_CONTRACTS}
    assert set(plans) == {"free", "pro", "max"}
    assert plans["free"].monthly_price_cents == 0
    assert plans["free"].storage_cap_bytes == 500 * 1024 * 1024
    assert plans["pro"].monthly_price_cents == 2_000
    assert plans["pro"].storage_cap_bytes == 50 * 1024 * 1024 * 1024
    assert plans["max"].monthly_price_cents == 6_000
    assert plans["max"].internal_plan_key == "enterprise"


def test_phase8_artifacts_exist() -> None:
    assert RUNNER_PATH.exists()
    assert CONFIG_PATH.exists()
    assert DEPLOY_README_PATH.exists()
    assert GLANCE_PATH.exists()


def test_phase8_runner_defaults_freeze_report_and_doc_targets() -> None:
    runner = _load_runner_module()

    assert runner.DEFAULT_PHASE7_REPORT_PATH == (
        ROOT / "extra" / "reports" / "forge-phase7-live-ops-latest.md"
    )
    assert runner.DEFAULT_PLAN_PATH == CONFIG_PATH
    assert runner.DEFAULT_PRICING_DOC_PATH == DEPLOY_README_PATH
    assert runner.DEFAULT_DOCTRINE_PATH == GLANCE_PATH
    assert runner.DEFAULT_REPORT_PATH == REPORT_PATH


def test_phase8_docs_and_report_cover_plan_pricing_and_identity_rules() -> None:
    runner = _load_runner_module()
    config_text = CONFIG_PATH.read_text(encoding="utf-8")
    pricing_text = DEPLOY_README_PATH.read_text(encoding="utf-8")
    doctrine_text = GLANCE_PATH.read_text(encoding="utf-8")
    report_text = runner._build_report(
        phase7_report_path=runner.DEFAULT_PHASE7_REPORT_PATH,
        plan_path=runner.DEFAULT_PLAN_PATH,
        pricing_doc_path=runner.DEFAULT_PRICING_DOC_PATH,
        doctrine_path=runner.DEFAULT_DOCTRINE_PATH,
        command_results=[],
    )

    assert "FORGE_BETA_02_PAYMENT_PROVIDER" in config_text
    assert "stripe" in config_text
    assert "free" in config_text
    assert "pro" in config_text
    assert "max" in config_text
    assert "FORGE_BETA_02_GOOGLE_OAUTH_REQUIRED_IF_DEFERRED" in config_text
    assert "premium_card_cosmetics" in config_text

    assert "Stripe" in pricing_text
    assert "monthly subscription" in pricing_text
    assert "base identity card stays free" in pricing_text.lower()

    assert "Stripe" in pricing_text
    assert "subscription" in pricing_text.lower()

    assert "## Paid Plan Contract" in report_text
    assert "## Access and Identity Rules" in report_text
    assert "stripe" in report_text.lower()
    assert "max" in report_text


def test_phase8_entrypoints_reference_monetization_freeze_workflow() -> None:
    verify_text = VERIFY_PATH.read_text(encoding="utf-8")
    dev_wrapper = DEV_WRAPPER_PATH.read_text(encoding="utf-8")
    deploy_readme = DEPLOY_README_PATH.read_text(encoding="utf-8")
    top_readme = TOP_README_PATH.read_text(encoding="utf-8")

    assert "--only-forge-monetization-freeze" in verify_text
    assert "forge_phase8_monetization_runner.py" in verify_text
    assert "forge-monetization-freeze" in dev_wrapper
    assert "--only-forge-monetization-freeze" in dev_wrapper

    assert "forge_phase8_monetization_runner.py" in deploy_readme
    assert "dev/backend/forge_config.py" in deploy_readme
    assert "forge-phase8-monetization-freeze-latest.md" in deploy_readme

    assert "forge_phase8_monetization_runner.py" in verify_text
    assert "forge-monetization-freeze" in dev_wrapper
