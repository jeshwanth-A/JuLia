"""Marketplace Phase 1 — Product Boundary Freeze regression tests.

Verifies that the frozen marketplace constants exist with the required shape
and that the service port protocols are importable.
"""
from __future__ import annotations

from system.contracts import (
    BUYER_ACCOUNT_SHELL_NOUNS_V1,
    MARKETPLACE_DATA_OWNERSHIP_TIERS_V1,
    MARKETPLACE_PRODUCT_NOUNS_V1,
    MARKETPLACE_SCHEMA_NAMES_V1,
    MARKETPLACE_TRUTH_SPLIT_V1,
    MARKETPLACE_VISIBILITY_MODEL_V1,
)


# ---------------------------------------------------------------------------
# Product noun freeze
# ---------------------------------------------------------------------------


def test_marketplace_product_nouns_contain_all_required_entries() -> None:
    required = {
        "project",
        "file",
        "vision",
        "work_item",
        "saved_view",
        "package",
        "seller",
        "order",
        "entitlement",
        "review",
    }
    assert set(MARKETPLACE_PRODUCT_NOUNS_V1.keys()) == required
    for key, value in MARKETPLACE_PRODUCT_NOUNS_V1.items():
        assert isinstance(value, str) and len(value) > 0, f"{key} has empty description"


# ---------------------------------------------------------------------------
# Account shell noun freeze
# ---------------------------------------------------------------------------


def test_buyer_account_shell_nouns_contain_all_required_entries() -> None:
    required = {
        "profile",
        "avatar_menu",
        "billing",
        "usage",
        "limits",
        "project_settings",
        "security_sessions",
        "notifications",
    }
    assert set(BUYER_ACCOUNT_SHELL_NOUNS_V1.keys()) == required
    for key, value in BUYER_ACCOUNT_SHELL_NOUNS_V1.items():
        assert isinstance(value, str) and len(value) > 0, f"{key} has empty description"


# ---------------------------------------------------------------------------
# Data ownership tier freeze
# ---------------------------------------------------------------------------


def test_marketplace_data_ownership_tiers_contain_all_required_entries() -> None:
    required = {
        "project_owned_user_content",
        "runtime_store_package_metadata",
        "seller_admin_operational_data",
        "platform_only_internal_controls",
    }
    assert set(MARKETPLACE_DATA_OWNERSHIP_TIERS_V1.keys()) == required
    for key, value in MARKETPLACE_DATA_OWNERSHIP_TIERS_V1.items():
        assert isinstance(value, str) and len(value) > 0, f"{key} has empty description"


# ---------------------------------------------------------------------------
# Visibility model freeze
# ---------------------------------------------------------------------------


def test_marketplace_visibility_model_contains_all_required_roles() -> None:
    required = {"buyer", "seller", "admin", "platform_internal"}
    assert set(MARKETPLACE_VISIBILITY_MODEL_V1.keys()) == required
    for role, spec in MARKETPLACE_VISIBILITY_MODEL_V1.items():
        assert isinstance(spec, dict), f"{role} is not a dict"
        assert "can_see" in spec, f"{role} missing 'can_see'"
        assert "cannot_see" in spec, f"{role} missing 'cannot_see'"


def test_buyer_visibility_excludes_raw_server_structure() -> None:
    buyer = MARKETPLACE_VISIBILITY_MODEL_V1["buyer"]
    assert "raw server structure" in buyer["cannot_see"]


def test_seller_visibility_excludes_other_sellers() -> None:
    seller = MARKETPLACE_VISIBILITY_MODEL_V1["seller"]
    assert "other sellers" in seller["cannot_see"]


# ---------------------------------------------------------------------------
# Truth split freeze
# ---------------------------------------------------------------------------


def test_marketplace_truth_split_contains_all_required_sources() -> None:
    required = {
        "julia_billed_charges",
        "seller_earnings",
        "byok_provider_usage_estimates",
    }
    assert set(MARKETPLACE_TRUTH_SPLIT_V1.keys()) == required
    for source, spec in MARKETPLACE_TRUTH_SPLIT_V1.items():
        assert isinstance(spec, dict), f"{source} is not a dict"
        assert "authority" in spec, f"{source} missing 'authority'"
        assert "label" in spec, f"{source} missing 'label'"
        assert "accuracy" in spec, f"{source} missing 'accuracy'"


def test_byok_estimates_are_labeled_non_authoritative() -> None:
    byok = MARKETPLACE_TRUTH_SPLIT_V1["byok_provider_usage_estimates"]
    assert "not authoritative" in byok["authority"]
    assert "disclaimer" in byok["accuracy"]


# ---------------------------------------------------------------------------
# Schema names freeze
# ---------------------------------------------------------------------------


def test_marketplace_schema_names_exist() -> None:
    assert "product_boundary" in MARKETPLACE_SCHEMA_NAMES_V1
    assert "visibility_model" in MARKETPLACE_SCHEMA_NAMES_V1
    assert "truth_split" in MARKETPLACE_SCHEMA_NAMES_V1


# ---------------------------------------------------------------------------
# Service port imports
# ---------------------------------------------------------------------------


def test_marketplace_service_ports_are_importable() -> None:
    from harness.fora.backend.services.contracts import (
        AdminBackofficeServicePort,
        MarketplaceStoreServicePort,
        SellerConsoleServicePort,
    )
    # Verify they are protocol classes
    assert hasattr(MarketplaceStoreServicePort, "list_packages")
    assert hasattr(MarketplaceStoreServicePort, "get_package")
    assert hasattr(MarketplaceStoreServicePort, "get_user_entitlements")
    assert hasattr(SellerConsoleServicePort, "get_seller_profile")
    assert hasattr(SellerConsoleServicePort, "list_seller_listings")
    assert hasattr(AdminBackofficeServicePort, "list_pending_submissions")
    assert hasattr(AdminBackofficeServicePort, "get_platform_health")
