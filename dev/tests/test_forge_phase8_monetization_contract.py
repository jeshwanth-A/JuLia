from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

from dev.backend import forge_config


ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = ROOT / "dev" / "scripts" / "forge_phase8_monetization_runner.py"
PLAN_PATH = ROOT / "extra" / "jplan" / "forge-beta-0.2-monetization-plan.md"
PRICING_DOC_PATH = ROOT / "extra" / "docs" / "forge-beta-0.2-pricing-and-billing.md"
DOCTRINE_PATH = (
    ROOT / "extra" / "docs" / "adr" / "forge-beta-0.2-monetization-doctrine-v1.md"
)
REPORT_PATH = ROOT / "extra" / "reports" / "forge-phase8-monetization-freeze-latest.md"
VERIFY_PATH = ROOT / "dev" / "scripts" / "verify.py"
DEV_WRAPPER_PATH = ROOT / "dev" / "scripts" / "dev.py"
DEPLOY_README_PATH = ROOT / "dev" / "deploy" / "README.md"
TOP_README_PATH = ROOT / "README.md"
ADR_INDEX_PATH = ROOT / "extra" / "docs" / "adr" / "README.md"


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
    assert PLAN_PATH.exists()
    assert PRICING_DOC_PATH.exists()
    assert DOCTRINE_PATH.exists()
    assert REPORT_PATH.exists()


def test_phase8_runner_defaults_freeze_report_and_doc_targets() -> None:
    runner = _load_runner_module()

    assert runner.DEFAULT_PHASE7_REPORT_PATH == (
        ROOT / "extra" / "reports" / "forge-phase7-live-ops-latest.md"
    )
    assert runner.DEFAULT_PLAN_PATH == PLAN_PATH
    assert runner.DEFAULT_PRICING_DOC_PATH == PRICING_DOC_PATH
    assert runner.DEFAULT_DOCTRINE_PATH == DOCTRINE_PATH
    assert runner.DEFAULT_REPORT_PATH == REPORT_PATH


def test_phase8_docs_and_report_cover_plan_pricing_and_identity_rules() -> None:
    plan_text = PLAN_PATH.read_text(encoding="utf-8")
    pricing_text = PRICING_DOC_PATH.read_text(encoding="utf-8")
    doctrine_text = DOCTRINE_PATH.read_text(encoding="utf-8")
    report_text = REPORT_PATH.read_text(encoding="utf-8")

    assert "Stripe" in plan_text
    assert "`free`, `pro`, and `max`" in plan_text
    assert "Google OAuth" in plan_text
    assert "premium card cosmetics" in plan_text.lower()

    assert "$20/month" in pricing_text
    assert "$60/month" in pricing_text
    assert "BYOK" in pricing_text
    assert "monthly only" in pricing_text.lower()
    assert "base identity card stays free" in pricing_text.lower()

    assert "Frozen Decisions" in doctrine_text
    assert "Stripe" in doctrine_text
    assert "Google OAuth" in doctrine_text
    assert "subscriptions do not include platform AI credits" in doctrine_text
    assert "premium card cosmetics" in doctrine_text.lower()

    assert "## Paid Plan Contract" in report_text
    assert "## Access and Identity Rules" in report_text
    assert "stripe" in report_text.lower()
    assert "max" in report_text


def test_phase8_entrypoints_reference_monetization_freeze_workflow() -> None:
    verify_text = VERIFY_PATH.read_text(encoding="utf-8")
    dev_wrapper = DEV_WRAPPER_PATH.read_text(encoding="utf-8")
    deploy_readme = DEPLOY_README_PATH.read_text(encoding="utf-8")
    top_readme = TOP_README_PATH.read_text(encoding="utf-8")
    adr_index = ADR_INDEX_PATH.read_text(encoding="utf-8")

    assert "--only-forge-monetization-freeze" in verify_text
    assert "forge_phase8_monetization_runner.py" in verify_text
    assert "forge-monetization-freeze" in dev_wrapper
    assert "--only-forge-monetization-freeze" in dev_wrapper

    assert "forge_phase8_monetization_runner.py" in deploy_readme
    assert "forge-beta-0.2-monetization-plan.md" in deploy_readme
    assert "forge-beta-0.2-pricing-and-billing.md" in deploy_readme

    assert "forge_phase8_monetization_runner.py" in top_readme
    assert "forge-phase8-monetization-freeze-latest.md" in top_readme
    assert "forge-beta-0.2-monetization-doctrine-v1.md" in adr_index
