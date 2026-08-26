"""Marketplace Phase 2 contract-freeze regression tests."""

from __future__ import annotations

import re
from pathlib import Path

from system.contracts import (
    MARKETPLACE_API_BOUNDARIES_V1,
    MARKETPLACE_APP_SHELL_V1,
    MARKETPLACE_ENTITY_STATES_V1,
    MARKETPLACE_MIGRATION_PATH_V1,
    MARKETPLACE_PHASE2_SCHEMA_NAMES_V1,
    MARKETPLACE_QUOTA_MODEL_V1,
    MARKETPLACE_REVIEW_RULES_V1,
    MARKETPLACE_SELLER_WORKFLOW_STATES_V1,
    MARKETPLACE_SPEND_VISIBILITY_V1,
    MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1,
    MARKETPLACE_TAX_POSTURE_V1,
)


ROOT = Path(__file__).resolve().parents[3]
ADR_ROOT = ROOT / "extra" / "docs" / "adr"
GLANCE_PATH = ROOT / "glance.md"
SQL_PATH = ROOT / "harness" / "fora" / "backend" / "sql" / "supabase_marketplace_phase2.sql"


def test_marketplace_phase2_schema_names_cover_required_entities() -> None:
    required = {
        "user_profile",
        "account_plan",
        "plan_billing_state",
        "quota_policy",
        "quota_snapshot",
        "usage_metering_event",
        "upload_policy",
        "abuse_enforcement_state",
        "project_settings",
        "project_budget_policy",
        "security_session",
        "provider_usage_estimate",
        "seller_profile",
        "seller_stripe_account",
        "package_listing",
        "package_listing_version",
        "package_submission",
        "listing_review_decision",
        "order",
        "order_line",
        "payment_event",
        "entitlement",
        "review",
        "review_report",
        "refund_case",
        "dispute_case",
        "payout_ledger_entry",
        "tax_snapshot",
        "finance_reconciliation_run",
    }
    assert set(MARKETPLACE_PHASE2_SCHEMA_NAMES_V1.keys()) == required


def test_marketplace_phase2_state_machines_cover_core_commerce_flows() -> None:
    assert set(MARKETPLACE_SELLER_WORKFLOW_STATES_V1.keys()) == {
        "draft",
        "submitted",
        "under_review",
        "approved",
        "rejected",
        "published",
        "suspended",
    }
    assert "past_due" in MARKETPLACE_ENTITY_STATES_V1["plan_billing_status"]
    assert "public" in MARKETPLACE_ENTITY_STATES_V1["package_visibility"]
    assert "processed" in MARKETPLACE_ENTITY_STATES_V1["refund_status"]
    assert "lost" in MARKETPLACE_ENTITY_STATES_V1["dispute_status"]
    assert "unsupported" in MARKETPLACE_ENTITY_STATES_V1["tax_coverage"]


def test_marketplace_phase2_connect_contract_freezes_webhooks_and_fee_model() -> None:
    contract = MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1
    assert contract["platform_fee_percent"] == 5
    assert contract["connect_account_type"] == "express"
    assert contract["idempotency_key"] == "stripe_event_id"
    required_events = {
        "checkout.session.completed",
        "payment_intent.succeeded",
        "payment_intent.payment_failed",
        "charge.refunded",
        "charge.dispute.created",
        "charge.dispute.closed",
        "account.updated",
        "transfer.paid",
        "transfer.failed",
    }
    assert set(contract["required_webhook_events"]) == required_events


def test_marketplace_phase2_quota_tax_and_review_rules_are_frozen() -> None:
    assert MARKETPLACE_QUOTA_MODEL_V1["plan_tiers"] == ["free", "pro", "enterprise"]
    assert MARKETPLACE_QUOTA_MODEL_V1["exhaustion_behavior"]["storage_full"] == "block_new_uploads"
    assert MARKETPLACE_TAX_POSTURE_V1["provider"] == "stripe_tax"
    assert MARKETPLACE_TAX_POSTURE_V1["snapshot_policy"] == "immutable_per_order"
    assert MARKETPLACE_REVIEW_RULES_V1["eligibility"] == "verified_purchase_with_active_entitlement"
    assert MARKETPLACE_REVIEW_RULES_V1["suspension_preserves_existing_entitlements"] is True


def test_marketplace_phase2_api_boundaries_cover_store_seller_admin_and_account_surfaces() -> None:
    required_groups = {
        "buyer_store",
        "seller_console",
        "admin_backoffice",
        "account_profile",
        "account_session",
        "account_billing",
        "account_usage",
        "account_project_settings",
        "upload_policy",
    }
    assert set(MARKETPLACE_API_BOUNDARIES_V1.keys()) == required_groups
    assert "submit_review" in MARKETPLACE_API_BOUNDARIES_V1["buyer_store"]
    assert "report_review" in MARKETPLACE_API_BOUNDARIES_V1["buyer_store"]
    assert "export_audit" in MARKETPLACE_API_BOUNDARIES_V1["admin_backoffice"]
    assert "check_upload" in MARKETPLACE_API_BOUNDARIES_V1["upload_policy"]


def test_marketplace_phase2_app_shell_and_spend_visibility_rules_are_present() -> None:
    assert "user_avatar_or_login_icon" in MARKETPLACE_APP_SHELL_V1
    assert "plan_badge" in MARKETPLACE_APP_SHELL_V1
    assert "byok_usage_estimates" in MARKETPLACE_SPEND_VISIBILITY_V1
    assert (
        MARKETPLACE_SPEND_VISIBILITY_V1["byok_usage_estimates"]["requirement"]
        == "never presented as authoritative charges"
    )


def test_marketplace_phase2_migration_path_stays_frozen() -> None:
    assert MARKETPLACE_MIGRATION_PATH_V1["source_table"] == "plugin_marketplace"
    assert "package_listing" in MARKETPLACE_MIGRATION_PATH_V1["target_tables"]
    assert MARKETPLACE_MIGRATION_PATH_V1["strategy"] == "migrate_then_retain_readonly_then_drop"


def test_marketplace_phase2_service_ports_are_importable() -> None:
    from harness.fora.backend.services.contracts import (
        AdminBackofficeServicePort,
        BillingServicePort,
        MarketplaceAccountServicePort,
        MarketplaceStoreServicePort,
        PersonalizationServicePort,
        SellerConsoleServicePort,
    )

    assert hasattr(BillingServicePort, "create_plugin_checkout")
    assert hasattr(MarketplaceStoreServicePort, "submit_review")
    assert hasattr(MarketplaceStoreServicePort, "report_review")
    assert hasattr(SellerConsoleServicePort, "get_seller_finance_summary")
    assert hasattr(AdminBackofficeServicePort, "export_audit")
    assert hasattr(MarketplaceAccountServicePort, "get_receipts")
    assert hasattr(MarketplaceAccountServicePort, "check_upload")
    assert hasattr(PersonalizationServicePort, "get_personalization_transparency")


def test_marketplace_phase2_sql_contains_all_frozen_tables() -> None:
    sql = SQL_PATH.read_text(encoding="utf-8")
    tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS ([a-z_]+)", sql))
    required_tables = {
        "marketplace_user_profile",
        "account_plan",
        "plan_billing_state",
        "security_session",
        "quota_policy",
        "quota_snapshot",
        "usage_metering_event",
        "upload_policy",
        "abuse_enforcement_state",
        "marketplace_project_settings",
        "project_budget_policy",
        "provider_usage_estimate",
        "seller_profile",
        "seller_stripe_account",
        "package_listing",
        "package_listing_version",
        "package_submission",
        "listing_review_decision",
        "marketplace_order",
        "order_line",
        "payment_event",
        "entitlement",
        "marketplace_review",
        "review_report",
        "refund_case",
        "dispute_case",
        "payout_ledger_entry",
        "tax_snapshot",
        "finance_reconciliation_run",
    }
    assert required_tables.issubset(tables)


def test_marketplace_phase2_historical_adr_truth_is_consolidated() -> None:
    historical_docs = {
        "marketplace-domain-contract-freeze.md",
        "marketplace-api-surface-freeze.md",
        "account-plan-quota-model.md",
        "stripe-connect-flow-contract.md",
        "seller-submission-workflow.md",
        "review-trust-rules.md",
        "tax-posture-freeze.md",
    }
    existing = {path.name for path in ADR_ROOT.glob("*.md")}
    assert historical_docs.isdisjoint(existing)

    glance = GLANCE_PATH.read_text(encoding="utf-8")
    assert "## Part 12: Marketplace & Economy" in glance
    assert "Stripe Connect" in glance
    assert "Platform fee" in glance
    assert "Stripe Tax" in glance
    assert "Full package marketplace" in glance
