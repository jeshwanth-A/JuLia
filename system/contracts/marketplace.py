"""Marketplace and package-economy contract freezes."""

from __future__ import annotations

from typing import Any, Dict, List


# ---------------------------------------------------------------------------
# Marketplace contract freezes
# ---------------------------------------------------------------------------

MARKETPLACE_SCHEMA_NAMES_V1: Dict[str, str] = {
    "product_boundary": "marketplace_product_boundary_v1",
    "account_shell": "marketplace_account_shell_v1",
    "data_ownership": "marketplace_data_ownership_v1",
    "visibility_model": "marketplace_visibility_model_v1",
    "truth_split": "marketplace_truth_split_v1",
}

MARKETPLACE_PRODUCT_NOUNS_V1: Dict[str, str] = {
    "project": "User-owned design workspace that packages can be installed into.",
    "file": "Durable user file referenced by projects, chat, or exports.",
    "vision": "Visual artifact stored and reused across the workspace.",
    "work_item": "User-visible result or assistant-authored task artifact.",
    "saved_view": "Reusable workspace presentation state for a project.",
    "package": "Installable marketplace package surfaced to buyers.",
    "seller": "Creator account that publishes and maintains packages.",
    "order": "Commerce record for a completed buyer checkout.",
    "entitlement": "Buyer access grant to a purchased or granted package.",
    "review": "Buyer-authored feedback attached to a package listing.",
}

BUYER_ACCOUNT_SHELL_NOUNS_V1: Dict[str, str] = {
    "profile": "Buyer identity, name, and public account metadata.",
    "avatar_menu": "Primary signed-in menu entry for account actions.",
    "billing": "Plan state, receipts, and marketplace purchase history.",
    "usage": "Platform spend and BYOK estimate visibility surface.",
    "limits": "Quota and allowance summary for the current account.",
    "project_settings": "Per-project package activation and budget defaults.",
    "security_sessions": "Session visibility and sign-out controls.",
    "notifications": "Marketplace and account lifecycle messages.",
}

MARKETPLACE_DATA_OWNERSHIP_TIERS_V1: Dict[str, str] = {
    "project_owned_user_content": "User-created projects, files, visions, and views remain user-owned content.",
    "runtime_store_package_metadata": "Package catalog metadata is platform-managed but user-visible.",
    "seller_admin_operational_data": "Seller, support, moderation, and payout records are platform-operated business data.",
    "platform_only_internal_controls": "Fraud, abuse, quota, and internal audit controls remain platform-only.",
}

MARKETPLACE_VISIBILITY_MODEL_V1: Dict[str, Dict[str, List[str]]] = {
    "buyer": {
        "can_see": [
            "owned entitlements",
            "receipts",
            "public package listings",
            "their own reviews",
        ],
        "cannot_see": [
            "raw server structure",
            "other buyers",
            "internal moderation notes",
            "seller payout ledgers",
        ],
    },
    "seller": {
        "can_see": [
            "their own listings",
            "their own payouts",
            "their own moderation outcomes",
            "listing analytics",
        ],
        "cannot_see": [
            "other sellers",
            "buyer payment methods",
            "platform abuse controls",
            "internal admin-only queues",
        ],
    },
    "admin": {
        "can_see": [
            "seller workflows",
            "refunds and disputes",
            "review reports",
            "account enforcement state",
        ],
        "cannot_see": [
            "raw third-party secrets",
            "unscoped production credentials",
        ],
    },
    "platform_internal": {
        "can_see": [
            "audit records",
            "quota enforcement data",
            "operational reconciliation state",
            "all marketplace entities by policy",
        ],
        "cannot_see": [],
    },
}

MARKETPLACE_TRUTH_SPLIT_V1: Dict[str, Dict[str, str]] = {
    "julia_billed_charges": {
        "authority": "JuLia is the authoritative source of billed platform charges.",
        "label": "JuLia billed",
        "accuracy": "Authoritative account and invoice data.",
    },
    "seller_earnings": {
        "authority": "JuLia payout ledger is the authoritative seller earnings source.",
        "label": "Seller earnings",
        "accuracy": "Authoritative after refunds, fees, and payout adjustments.",
    },
    "byok_provider_usage_estimates": {
        "authority": "Provider-side estimates are not authoritative for JuLia billing.",
        "label": "BYOK estimate",
        "accuracy": "Estimate only with disclaimer when provider-side usage is shown.",
    },
}

MARKETPLACE_PHASE2_SCHEMA_NAMES_V1: Dict[str, str] = {
    "user_profile": "marketplace_user_profile_v1",
    "account_plan": "account_plan_v1",
    "plan_billing_state": "plan_billing_state_v1",
    "quota_policy": "quota_policy_v1",
    "quota_snapshot": "quota_snapshot_v1",
    "usage_metering_event": "usage_metering_event_v1",
    "upload_policy": "upload_policy_v1",
    "abuse_enforcement_state": "abuse_enforcement_state_v1",
    "project_settings": "marketplace_project_settings_v1",
    "project_budget_policy": "project_budget_policy_v1",
    "security_session": "security_session_v1",
    "provider_usage_estimate": "provider_usage_estimate_v1",
    "seller_profile": "seller_profile_v1",
    "seller_stripe_account": "seller_stripe_account_v1",
    "package_listing": "package_listing_v1",
    "package_listing_version": "package_listing_version_v1",
    "package_submission": "package_submission_v1",
    "listing_review_decision": "listing_review_decision_v1",
    "order": "marketplace_order_v1",
    "order_line": "order_line_v1",
    "payment_event": "payment_event_v1",
    "entitlement": "entitlement_v1",
    "review": "marketplace_review_v1",
    "review_report": "review_report_v1",
    "refund_case": "refund_case_v1",
    "dispute_case": "dispute_case_v1",
    "payout_ledger_entry": "payout_ledger_entry_v1",
    "tax_snapshot": "tax_snapshot_v1",
    "finance_reconciliation_run": "finance_reconciliation_run_v1",
}

MARKETPLACE_ENTITY_STATES_V1: Dict[str, List[str]] = {
    "plan_billing_status": ["inactive", "trialing", "active", "past_due", "canceled"],
    "package_visibility": ["private", "unlisted", "public", "suspended"],
    "refund_status": ["requested", "approved", "denied", "processed"],
    "dispute_status": ["open", "won", "lost", "resolved"],
    "tax_coverage": ["supported", "unsupported", "not_required"],
}

MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1: Dict[str, Any] = {
    "platform_fee_percent": 5,
    "connect_account_type": "express",
    "idempotency_key": "stripe_event_id",
    "required_webhook_events": [
        "checkout.session.completed",
        "payment_intent.succeeded",
        "payment_intent.payment_failed",
        "charge.refunded",
        "charge.dispute.created",
        "charge.dispute.closed",
        "account.updated",
        "transfer.paid",
        "transfer.failed",
    ],
}

MARKETPLACE_QUOTA_MODEL_V1: Dict[str, Any] = {
    "plan_tiers": ["free", "pro", "enterprise"],
    "exhaustion_behavior": {
        "storage_full": "block_new_uploads",
        "project_limit_reached": "block_new_projects",
    },
}

MARKETPLACE_TAX_POSTURE_V1: Dict[str, str] = {
    "provider": "stripe_tax",
    "snapshot_policy": "immutable_per_order",
}

MARKETPLACE_SELLER_WORKFLOW_STATES_V1: Dict[str, str] = {
    "draft": "Seller can edit listing and versions freely.",
    "submitted": "Listing was submitted and is queued for review.",
    "under_review": "Admin moderation is actively reviewing the listing.",
    "approved": "Listing passed review and is eligible to publish.",
    "rejected": "Listing needs seller changes before resubmission.",
    "published": "Listing is visible in the buyer marketplace.",
    "suspended": "Listing is hidden pending operational intervention.",
}

MARKETPLACE_REVIEW_RULES_V1: Dict[str, Any] = {
    "eligibility": "verified_purchase_with_active_entitlement",
    "suspension_preserves_existing_entitlements": True,
}

MARKETPLACE_API_BOUNDARIES_V1: Dict[str, List[str]] = {
    "buyer_store": [
        "list_packages",
        "get_package",
        "install_package",
        "submit_review",
        "report_review",
    ],
    "seller_console": [
        "get_seller_profile",
        "list_seller_listings",
        "submit_listing",
        "get_seller_finance_summary",
    ],
    "admin_backoffice": [
        "list_pending_submissions",
        "manage_seller",
        "get_platform_health",
        "export_audit",
    ],
    "account_profile": ["get_profile", "update_profile", "upload_avatar"],
    "account_session": ["list_sessions", "revoke_session"],
    "account_billing": ["get_billing_state", "get_receipts", "get_billing_portal"],
    "account_usage": ["get_usage_summary", "get_limits", "get_spend_summary"],
    "account_project_settings": ["get_project_settings", "update_project_settings"],
    "upload_policy": ["check_upload"],
}

MARKETPLACE_APP_SHELL_V1: Dict[str, str] = {
    "user_avatar_or_login_icon": "Persistent account entrypoint in the app shell.",
    "plan_badge": "Always-visible plan state indicator for billing awareness.",
    "store_entry": "Primary navigation route into the package marketplace.",
    "seller_console_entry": "Role-gated navigation into seller operations.",
}

MARKETPLACE_SPEND_VISIBILITY_V1: Dict[str, Dict[str, str]] = {
    "byok_usage_estimates": {
        "requirement": "never presented as authoritative charges",
        "display": "show as estimate with clear separation from JuLia billing",
    }
}

MARKETPLACE_MIGRATION_PATH_V1: Dict[str, Any] = {
    "source_table": "plugin_marketplace",
    "target_tables": [
        "package_listing",
        "package_listing_version",
        "package_submission",
    ],
    "strategy": "migrate_then_retain_readonly_then_drop",
}

__all__ = [
    "BUYER_ACCOUNT_SHELL_NOUNS_V1",
    "MARKETPLACE_API_BOUNDARIES_V1",
    "MARKETPLACE_APP_SHELL_V1",
    "MARKETPLACE_DATA_OWNERSHIP_TIERS_V1",
    "MARKETPLACE_ENTITY_STATES_V1",
    "MARKETPLACE_MIGRATION_PATH_V1",
    "MARKETPLACE_PHASE2_SCHEMA_NAMES_V1",
    "MARKETPLACE_PRODUCT_NOUNS_V1",
    "MARKETPLACE_QUOTA_MODEL_V1",
    "MARKETPLACE_REVIEW_RULES_V1",
    "MARKETPLACE_SCHEMA_NAMES_V1",
    "MARKETPLACE_SELLER_WORKFLOW_STATES_V1",
    "MARKETPLACE_SPEND_VISIBILITY_V1",
    "MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1",
    "MARKETPLACE_TAX_POSTURE_V1",
    "MARKETPLACE_TRUTH_SPLIT_V1",
    "MARKETPLACE_VISIBILITY_MODEL_V1",
]
