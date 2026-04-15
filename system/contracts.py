"""System-level contracts for capabilities, policy, storage, and runtime records."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


RUNTIME_CONTRACT_VOCABULARY_V1: Dict[str, str] = {
    "vision": "primary JuLia content/data object",
    "item": (
        "ephemeral runtime object (response, plan draft, sub-result, or "
        "clarification) that is session-scoped and promotable to a vision"
    ),
    "work_item": (
        "agent-written workspace/chat object that can contain or reference "
        "visions, files, tools, actions, clarifications, or results"
    ),
    "view": (
        "workspace presentation/state layer, including layout, camera, panels, "
        "overlays, selection, and related frontend state"
    ),
    "file": "path-backed object on disk",
    "tool": "executable capability or action surface",
    "response": (
        "transport/message envelope for delivering work; the product object is "
        "usually a work item"
    ),
    "preview": "temporary display surface inside a view",
}

RUNTIME_SCHEMA_NAMES_V1: Dict[str, str] = {
    "capability_matrix": "capability_matrix_v1",
    "confirmation_policy": "confirmation_policy_v1",
    "file_record": "file_record_v1",
    "item_record": "item_record_v1",
    "work_item_record": "work_item_record_v1",
    "vision_record": "vision_record_v1",
    "action_log": "action_log_v1",
    "saved_view": "saved_view_v1",
    "crud_matrix": "crud_matrix_v1",
    "ownership_rules": "ownership_rules_v1",
}

# ---------------------------------------------------------------------------
# Phase 1 — Personalization schema names
# ---------------------------------------------------------------------------

PERSONALIZATION_SCHEMA_NAMES_V1: Dict[str, str] = {
    "user_profile": "user_profile_v1",
    "project_profile": "project_profile_v1",
    "collaboration_policy": "collaboration_policy_v1",
    "turn_injection_payload": "turn_injection_payload_v1",
}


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


PHASE1_CRUD_MATRIX_V1: Dict[str, Dict[str, Any]] = {
    "agents": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "agents",
        "user_api": {
            "list": "/api/agent/lifecycle",
            "create": "/api/agent/register",
            "update": "/api/agent/{agent_id}",
            "delete": "/api/agent/{agent_id}",
            "enable": "/api/agent/enable",
            "disable": "/api/agent/disable",
            "switch": "/api/agent/switch",
        },
        "agent_tool_surface": [
            "spawn_agent",
            "list_agents",
            "disable_agent",
            "delete_agent",
        ],
        "authority": "JuLia runtime",
    },
    "tools": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "tools",
        "user_api": {
            "list": "/api/tools",
            "create": "/api/tools",
            "update": "/api/tools/{tool_id}",
            "delete": "/api/tools/{tool_id}",
        },
        "agent_tool_surface": [
            "register_tool",
            "update_tool",
            "delete_tool",
            "toggle_tool",
        ],
        "authority": "JuLia tool manager",
    },
    "saved_views": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "saved_views",
        "user_api": {
            "list": "/api/runtime/views",
            "create": "/api/runtime/views",
            "read": "/api/runtime/views/{view_id}",
            "update": "/api/runtime/views/{view_id}",
            "delete": "/api/runtime/views/{view_id}",
            "apply": "/api/runtime/views/{view_id}/apply",
        },
        "agent_tool_surface": [
            "list_saved_views",
            "save_view",
            "apply_saved_view",
            "delete_saved_view",
        ],
        "authority": "JuLia view/runtime backbone",
    },
    "files": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "files",
        "user_api": {
            "list": "/api/runtime/files",
            "read": "/api/runtime/files/{file_id}",
            "update": "/api/runtime/files/{file_id}",
            "delete": "/api/runtime/files/{file_id}",
            "promote": "/api/runtime/files/{file_id}/promote-to-vision",
        },
        "agent_tool_surface": [
            "list_files",
            "register_file",
            "update_file",
            "delete_file",
        ],
        "authority": "JuLia runtime backbone",
    },
    "items": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "items",
        "user_api": {
            "list": "/api/items",
            "create": "/api/items",
            "delete": "/api/items/{item_id}",
        },
        "agent_tool_surface": [
            "list_items",
            "create_item",
            "update_item",
            "delete_item",
            "promote_item",
        ],
        "authority": "JuLia context store",
    },
    "visions": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "visions",
        "user_api": {
            "list": "/api/visions",
            "create": "/api/visions",
            "read": "/api/visions/{vision_id}",
            "update": "/api/visions/{vision_id}",
            "delete": "/api/visions/{vision_id}",
            "promote": "/api/visions/promote",
        },
        "agent_tool_surface": [
            "list_visions",
            "get_vision",
            "create_vision",
            "update_vision",
            "promote_item",
        ],
        "authority": "JuLia context store",
    },
}


PHASE1_OWNERSHIP_RULES_V1: Dict[str, Any] = {
    "schema": RUNTIME_SCHEMA_NAMES_V1["ownership_rules"],
    "platform_authority": "JuLia",
    "user_driven_crud": {
        "description": "User/API clients create and mutate runtime objects only through JuLia-owned backend routes.",
        "enforcement": ["permissions", "auditability", "durable persistence"],
    },
    "agent_driven_crud": {
        "description": "Agents use JuLia-managed tools and services; they never bypass the backend authority boundary.",
        "enforcement": [
            "capability inheritance",
            "same storage layer",
            "same API semantics",
        ],
    },
    "secret_settings": {
        "description": "Secret-bearing adapter settings are stored by reference and never returned raw to browsers.",
        "browser_contract": ["settings_ref", "schema metadata", "secret field hints"],
    },
}


@dataclass(frozen=True)
class ProvenanceMetadata:
    """Provenance metadata shared across runtime contracts."""

    created_by: str = "system"
    parent_id: Optional[str] = None
    source: str = "local"
    version: str = "1.0.0"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "created_by": self.created_by,
            "parent_id": self.parent_id,
            "source": self.source,
            "version": self.version,
        }


@dataclass(frozen=True)
class CapabilityEnvelope:
    """Capability contract used for system and agent permission boundaries."""

    can_toggle_tools: bool = True
    can_change_settings: bool = True
    can_manage_plugins: bool = True
    can_manage_visions: bool = True
    can_manage_store: bool = True
    can_self_configure: bool = True
    can_register_tools: bool = True
    can_manage_agents: bool = True
    can_manage_files: bool = True
    can_manage_items: bool = True
    can_manage_views: bool = True
    custom: Dict[str, bool] = field(default_factory=dict)

    _KNOWN_KEYS = (
        "can_toggle_tools",
        "can_change_settings",
        "can_manage_plugins",
        "can_manage_visions",
        "can_manage_store",
        "can_self_configure",
        "can_register_tools",
        "can_manage_agents",
        "can_manage_files",
        "can_manage_items",
        "can_manage_views",
    )

    def to_dict(self, *, include_custom: bool = True) -> Dict[str, bool]:
        payload: Dict[str, bool] = {
            "can_toggle_tools": bool(self.can_toggle_tools),
            "can_change_settings": bool(self.can_change_settings),
            "can_manage_plugins": bool(self.can_manage_plugins),
            "can_manage_visions": bool(self.can_manage_visions),
            "can_manage_store": bool(self.can_manage_store),
            "can_self_configure": bool(self.can_self_configure),
            "can_register_tools": bool(self.can_register_tools),
            "can_manage_agents": bool(self.can_manage_agents),
            "can_manage_files": bool(self.can_manage_files),
            "can_manage_items": bool(self.can_manage_items),
            "can_manage_views": bool(self.can_manage_views),
        }
        if include_custom:
            payload.update({str(k): bool(v) for k, v in self.custom.items() if str(k)})
        return payload

    @classmethod
    def from_mapping(
        cls,
        payload: Optional[Mapping[str, Any]],
    ) -> "CapabilityEnvelope":
        source = payload or {}
        known: Dict[str, bool] = {
            key: bool(source.get(key, True)) for key in cls._KNOWN_KEYS
        }
        custom: Dict[str, bool] = {}
        for raw_key, raw_value in source.items():
            key = str(raw_key).strip()
            if not key or key in cls._KNOWN_KEYS:
                continue
            custom[key] = bool(raw_value)
        return cls(**known, custom=custom)

    def allows(self, capability: str) -> bool:
        key = str(capability).strip()
        if not key:
            return False
        if key in self._KNOWN_KEYS:
            return bool(getattr(self, key))
        return bool(self.custom.get(key, False))

    def contains(self, other: "CapabilityEnvelope") -> bool:
        for key, value in other.to_dict(include_custom=True).items():
            if value and not self.allows(key):
                return False
        return True

    def derive_child(
        self,
        requested: Optional[Mapping[str, Any]] = None,
    ) -> "CapabilityEnvelope":
        if not requested:
            return self

        merged = self.to_dict(include_custom=True)
        for raw_key, raw_value in requested.items():
            key = str(raw_key).strip()
            if not key:
                continue
            desired = bool(raw_value)
            if desired and not self.allows(key):
                raise ValueError(
                    f"Child capability '{key}' cannot exceed creator envelope"
                )
            merged[key] = desired
        return CapabilityEnvelope.from_mapping(merged)


def enforce_capability_inheritance(
    parent: CapabilityEnvelope,
    child: CapabilityEnvelope,
) -> None:
    """Validate that a child envelope does not exceed parent permissions."""
    if not parent.contains(child):
        raise ValueError("Child capability envelope cannot exceed creator permissions")


DEFAULT_SYSTEM_POLICY: Dict[str, Any] = {
    "tool_confirmation": "tiered",
    "routing_mode": "manual",
    "sandbox": {
        "allow_network_default": False,
        "timeout_seconds": 30,
        "memory_mb": 512,
    },
}


DEFAULT_STORAGE_OWNERSHIP: Dict[str, str] = {
    "settings": "user/profiles/local/settings/settings.json",
    "context": "user/profiles/local/projects/{project_id}/sessions/context.json",
    "files": "user/profiles/local/projects/{project_id}/files",
    "visions": "user/profiles/local/projects/{project_id}/visions",
    "views": "user/profiles/local/projects/{project_id}/state/views",
    "work_items": "user/profiles/local/projects/{project_id}/state/artifacts",
    "action_logs": "user/profiles/local/projects/{project_id}/logs/actions",
    "dynamic_tools": "user/profiles/local/state/projects/{project_id}/dynamic_tools",
    "plugin_store": "user/profiles/local/state/store",
}


def _normalize_project_id(project_id: Optional[str]) -> Optional[str]:
    token = str(project_id or "").strip()
    return token or None


def resolve_storage_ownership(
    project_id: Optional[str] = None,
    *,
    storage_ownership: Optional[Mapping[str, str]] = None,
) -> Dict[str, str]:
    resolved: Dict[str, str] = {}
    token = _normalize_project_id(project_id)
    for key, raw_value in dict(storage_ownership or DEFAULT_STORAGE_OWNERSHIP).items():
        path = str(raw_value or "").strip()
        if "{project_id}" not in path:
            resolved[str(key)] = path
            continue
        resolved[str(key)] = (
            path.format(project_id=token)
            if token is not None
            else path.replace("projects/{project_id}/", "")
        )
    return resolved


@dataclass(frozen=True)
class SystemDefinition:
    """Canonical system ownership contract for runtime infrastructure."""

    system_id: str = "julia.system"
    capabilities: CapabilityEnvelope = field(default_factory=CapabilityEnvelope)
    policy: Dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_SYSTEM_POLICY))
    storage_ownership: Dict[str, str] = field(default_factory=resolve_storage_ownership)
    provenance: ProvenanceMetadata = field(default_factory=ProvenanceMetadata)

    def to_dict(self) -> Dict[str, Any]:
        policy = dict(self.policy)
        sandbox = policy.get("sandbox")
        if isinstance(sandbox, dict):
            policy["sandbox"] = dict(sandbox)
        return {
            "system_id": self.system_id,
            "capabilities": self.capabilities.to_dict(include_custom=True),
            "policy": policy,
            "storage_ownership": resolve_storage_ownership(
                storage_ownership=self.storage_ownership
            ),
            "provenance": self.provenance.to_dict(),
        }


@dataclass(frozen=True)
class ConfirmationRule:
    """Single confirmation/risk policy rule."""

    surface: str
    scope: str
    confirmation_rule: str
    risk_level: str = "routine"
    blocked_reason: str = ""

    def to_dict(self) -> Dict[str, str]:
        return {
            "surface": self.surface,
            "scope": self.scope,
            "confirmation_rule": self.confirmation_rule,
            "risk_level": self.risk_level,
            "blocked_reason": self.blocked_reason,
        }


@dataclass(frozen=True)
class ConfirmationPolicyRecord:
    """Stable confirmation/risk policy contract."""

    policy_id: str = "julia.runtime.default"
    mode: str = "tiered"
    auto_approve_under_usd: float = 0.0
    ask_user_over_usd: float = 0.0
    rules: List[ConfirmationRule] = field(default_factory=list)
    destructive_boundary_requires_confirmation: bool = True
    network_default: bool = False
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.policy")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"],
            "policy_id": self.policy_id,
            "mode": self.mode,
            "auto_approve_under_usd": float(self.auto_approve_under_usd),
            "ask_user_over_usd": float(self.ask_user_over_usd),
            "rules": [rule.to_dict() for rule in self.rules],
            "destructive_boundary_requires_confirmation": bool(
                self.destructive_boundary_requires_confirmation
            ),
            "network_default": bool(self.network_default),
            "provenance": self.provenance.to_dict(),
        }


@dataclass(frozen=True)
class CapabilityMatrixRecord:
    """Stable capability matrix with explicit layer separation."""

    actor: str = "julia"
    surface: str = "react_runtime"
    tool_mode: str = "function_calling"
    permissions: Dict[str, Any] = field(default_factory=dict)
    tool_exposure: Dict[str, Any] = field(default_factory=dict)
    backend_api_exposure: Dict[str, Any] = field(default_factory=dict)
    ui_exposure: Dict[str, Any] = field(default_factory=dict)
    current_availability: Dict[str, Any] = field(default_factory=dict)
    storage_roots: Dict[str, str] = field(default_factory=resolve_storage_ownership)
    output_truth_contract: Dict[str, bool] = field(
        default_factory=lambda: {
            "requires_durable_write_or_metadata_commit": True,
            "requires_machine_readable_record": True,
            "requires_storage_reference": True,
            "requires_output_type": True,
            "requires_action_log_entry": True,
        }
    )
    contract_metadata: Dict[str, Any] = field(
        default_factory=lambda: {
            "crud_matrix": deepcopy(PHASE1_CRUD_MATRIX_V1),
            "ownership_rules": deepcopy(PHASE1_OWNERSHIP_RULES_V1),
        }
    )
    confirmation_policy_schema: str = field(
        default_factory=lambda: RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"]
    )
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.capability")
    )

    def to_dict(self) -> Dict[str, Any]:
        storage_roots = resolve_storage_ownership(storage_ownership=self.storage_roots)
        scope: Dict[str, Any] = {
            "tool_mode": self.tool_mode,
            "storage_roots": storage_roots,
        }
        enabled_tools = self.tool_exposure.get("enabled_tools")
        if isinstance(enabled_tools, list):
            scope["enabled_tools"] = list(enabled_tools)
        capability_toggles = self.permissions.get("agent_capabilities", {})
        permission_defaults = self.permissions.get("tool_permission_defaults", {})
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["capability_matrix"],
            "actor": self.actor,
            "surface": self.surface,
            "scope": scope,
            "permissions": dict(self.permissions),
            "capability_toggles": dict(capability_toggles)
            if isinstance(capability_toggles, dict)
            else {},
            "tool_exposure": dict(self.tool_exposure),
            "permission_defaults": dict(permission_defaults)
            if isinstance(permission_defaults, dict)
            else {},
            "backend_api_exposure": dict(self.backend_api_exposure),
            "ui_exposure": dict(self.ui_exposure),
            "current_availability": dict(self.current_availability),
            "storage_roots": storage_roots,
            "output_truth_contract": dict(self.output_truth_contract),
            "contract_metadata": dict(self.contract_metadata),
            "confirmation_policy_schema": self.confirmation_policy_schema,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class FileRecord:
    """Durable file metadata contract."""

    file_id: str
    title: str
    location: str
    source: str = "local"
    role: str = "file"
    description: str = ""
    notes: str = ""
    preview: str = ""
    tags: List[str] = field(default_factory=list)
    favorite: bool = False
    archived: bool = False
    media_type: str = ""
    size_bytes: int = 0
    query_id: Optional[str] = None
    related_vision_ids: List[str] = field(default_factory=list)
    source_tool_name: str = ""
    project_id: Optional[str] = None
    storage_mode: str = "managed"
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.storage")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["file_record"],
            "file_id": self.file_id,
            "title": self.title,
            "location": self.location,
            "source": self.source,
            "role": self.role,
            "description": self.description,
            "notes": self.notes,
            "preview": self.preview,
            "tags": list(self.tags),
            "favorite": bool(self.favorite),
            "archived": bool(self.archived),
            "media_type": self.media_type,
            "size_bytes": int(self.size_bytes),
            "query_id": self.query_id,
            "related_vision_ids": list(self.related_vision_ids),
            "source_tool_name": self.source_tool_name,
            "project_id": self.project_id,
            "storage_mode": self.storage_mode,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class VisionRecord:
    """Durable vision metadata contract."""

    vision_id: str
    kind: str
    title: str
    source: str
    location: str
    preview: str = ""
    description: str = ""
    notes: str = ""
    role: str = "reference"
    thumbnail_ref: str = ""
    tags: List[str] = field(default_factory=list)
    favorite: bool = False
    archived: bool = False
    query_id: Optional[str] = None
    parent_vision_id: Optional[str] = None
    source_file_id: Optional[str] = None
    source_tool_name: str = ""
    project_id: Optional[str] = None
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.storage")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["vision_record"],
            "vision_id": self.vision_id,
            "kind": self.kind,
            "title": self.title,
            "source": self.source,
            "location": self.location,
            "preview": self.preview,
            "description": self.description,
            "notes": self.notes,
            "role": self.role,
            "thumbnail_ref": self.thumbnail_ref,
            "tags": list(self.tags),
            "favorite": bool(self.favorite),
            "archived": bool(self.archived),
            "query_id": self.query_id,
            "parent_vision_id": self.parent_vision_id,
            "source_file_id": self.source_file_id,
            "source_tool_name": self.source_tool_name,
            "project_id": self.project_id,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class WorkItemRecord:
    """Durable workspace/chat product object contract."""

    work_item_id: str
    kind: str
    title: str
    status: str = "completed"
    query_text: str = ""
    content: str = ""
    tags: List[str] = field(default_factory=list)
    clarifying_questions: List[str] = field(default_factory=list)
    test_proposals: List[Dict[str, Any]] = field(default_factory=list)
    custom_tests: List[Dict[str, Any]] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    related_vision_ids: List[str] = field(default_factory=list)
    related_file_ids: List[str] = field(default_factory=list)
    related_tool_ids: List[str] = field(default_factory=list)
    related_action_ids: List[str] = field(default_factory=list)
    task: Dict[str, Any] = field(default_factory=dict)
    response_interaction: Dict[str, Any] = field(default_factory=dict)
    project_id: Optional[str] = None
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="agent.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["work_item_record"],
            "work_item_id": self.work_item_id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "query_text": self.query_text,
            "content": self.content,
            "tags": list(self.tags),
            "clarifying_questions": list(self.clarifying_questions),
            "test_proposals": list(self.test_proposals),
            "custom_tests": list(self.custom_tests),
            "steps": list(self.steps),
            "related_vision_ids": list(self.related_vision_ids),
            "related_file_ids": list(self.related_file_ids),
            "related_tool_ids": list(self.related_tool_ids),
            "related_action_ids": list(self.related_action_ids),
            "task": deepcopy(self.task),
            "response_interaction": deepcopy(self.response_interaction),
            "project_id": self.project_id,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class ActionLogRecord:
    """Durable action log contract for inspectable runtime activity."""

    action_id: str
    action_type: str = "tool_execution"
    status: str = "succeeded"
    tool_name: str = ""
    input_summary: Dict[str, Any] = field(default_factory=dict)
    input_payload: Dict[str, Any] = field(default_factory=dict)
    output: Dict[str, Any] = field(default_factory=dict)
    error: str = ""
    cost: Dict[str, Any] = field(default_factory=dict)
    confirmation: Dict[str, Any] = field(default_factory=dict)
    job_id: str = ""
    checkpoint_id: str = ""
    budget_snapshot: Dict[str, Any] = field(default_factory=dict)
    risk: Dict[str, Any] = field(default_factory=dict)
    approval_request: Dict[str, Any] = field(default_factory=dict)
    related_action_id: str = ""
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    completed_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="tools.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["action_log"],
            "action_id": self.action_id,
            "action_type": self.action_type,
            "status": self.status,
            "tool_name": self.tool_name,
            "input_summary": dict(self.input_summary),
            "input_payload": deepcopy(self.input_payload),
            "output": dict(self.output),
            "error": self.error,
            "cost": dict(self.cost),
            "confirmation": dict(self.confirmation),
            "job_id": self.job_id,
            "checkpoint_id": self.checkpoint_id,
            "budget_snapshot": deepcopy(self.budget_snapshot),
            "risk": deepcopy(self.risk),
            "approval_request": deepcopy(self.approval_request),
            "related_action_id": self.related_action_id,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class SavedViewRecord:
    """Durable saved-view contract for persistent runtime view state."""

    view_id: str
    name: str
    description: str = ""
    view_type: str = "PERSPECTIVE"
    state: Dict[str, Any] = field(default_factory=dict)
    settings_snapshot: Dict[str, Any] = field(default_factory=dict)
    persistence_scope: Dict[str, Any] = field(default_factory=dict)
    is_placeholder: bool = False
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="views.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["saved_view"],
            "view_id": self.view_id,
            "name": self.name,
            "description": self.description,
            "view_type": self.view_type,
            "state": deepcopy(self.state),
            "settings_snapshot": deepcopy(self.settings_snapshot),
            "persistence_scope": deepcopy(self.persistence_scope),
            "is_placeholder": bool(self.is_placeholder),
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class ItemRecord:
    """Ephemeral session-scoped runtime item that can be promoted to a vision."""

    item_id: str
    kind: str
    content: str
    title: str = ""
    media_type: str = ""
    data_ref: str = ""
    tags: List[str] = field(default_factory=list)
    related_vision_ids: List[str] = field(default_factory=list)
    related_tool_ids: List[str] = field(default_factory=list)
    session_id: str = ""
    promoted_to_vision_id: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="agent.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["item_record"],
            "item_id": self.item_id,
            "kind": self.kind,
            "content": self.content,
            "title": self.title,
            "media_type": self.media_type,
            "data_ref": self.data_ref,
            "tags": list(self.tags),
            "related_vision_ids": list(self.related_vision_ids),
            "related_tool_ids": list(self.related_tool_ids),
            "session_id": self.session_id,
            "promoted_to_vision_id": self.promoted_to_vision_id,
            "created_at": self.created_at,
            "provenance": self.provenance.to_dict(),
        }


# ===========================================================================
# Phase 1 — Canonical Personalization Contracts
# ===========================================================================
# All dataclasses below implement the user profile, project profile,
# collaboration policy, and turn injection payload schemas defined in
# ADR-0007 and Phase 1 of the personalization plan.
# Merge precedence (lowest → highest): system defaults → user profile →
# project profile → session overrides.
# ===========================================================================


# ---------------------------------------------------------------------------
# User profile sub-preference records
# ---------------------------------------------------------------------------


@dataclass
class AutonomyPreferences:
    """Controls how much the agent acts before pausing for user confirmation."""

    # "low" = ask before almost every action
    # "medium" = ask before irreversible or expensive actions (default)
    # "high" = mostly autonomous, only ask for destructive boundary crossings
    level: str = "medium"
    ask_before_irreversible: bool = True
    propose_plan_for_multi_step: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.level,
            "ask_before_irreversible": bool(self.ask_before_irreversible),
            "propose_plan_for_multi_step": bool(self.propose_plan_for_multi_step),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AutonomyPreferences":
        return cls(
            level=str(data.get("level", "medium")),
            ask_before_irreversible=bool(data.get("ask_before_irreversible", True)),
            propose_plan_for_multi_step=bool(
                data.get("propose_plan_for_multi_step", True)
            ),
        )


@dataclass
class ClarificationPreferences:
    """Controls how often the agent asks clarifying questions."""

    # "low" = infer and proceed; minimal questions
    # "medium" = ask when genuinely ambiguous
    # "high" = ask before most assumptions
    frequency: str = "low"
    max_unsolicited_questions_per_turn: int = 0
    prefer_infer_over_ask: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frequency": self.frequency,
            "max_unsolicited_questions_per_turn": int(
                self.max_unsolicited_questions_per_turn
            ),
            "prefer_infer_over_ask": bool(self.prefer_infer_over_ask),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ClarificationPreferences":
        return cls(
            frequency=str(data.get("frequency", "low")),
            max_unsolicited_questions_per_turn=int(
                data.get("max_unsolicited_questions_per_turn", 0)
            ),
            prefer_infer_over_ask=bool(data.get("prefer_infer_over_ask", True)),
        )


@dataclass
class ExplanationPreferences:
    """Controls how much the agent explains its reasoning and intermediate steps."""

    # "none" = no inline explanation
    # "brief" = one-sentence summary of reasoning (default)
    # "full" = detailed step-by-step explanation
    depth: str = "brief"
    show_inferred_defaults: bool = True
    show_tool_usage: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "depth": self.depth,
            "show_inferred_defaults": bool(self.show_inferred_defaults),
            "show_tool_usage": bool(self.show_tool_usage),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExplanationPreferences":
        return cls(
            depth=str(data.get("depth", "brief")),
            show_inferred_defaults=bool(data.get("show_inferred_defaults", True)),
            show_tool_usage=bool(data.get("show_tool_usage", False)),
        )


@dataclass
class CodingStylePreferences:
    """Formatting, idiom, and test coverage preferences for code generation."""

    # e.g. "pep8", "google", "black", "project-local"
    style_guide: str = "project-local"
    # e.g. "snake_case", "camelCase"
    naming_convention: str = "snake_case"
    prefer_type_hints: bool = True
    prefer_docstrings: bool = True
    max_function_length_lines: Optional[int] = None
    # Extra free-form notes the user may add (e.g. "always use f-strings")
    extra_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "style_guide": self.style_guide,
            "naming_convention": self.naming_convention,
            "prefer_type_hints": bool(self.prefer_type_hints),
            "prefer_docstrings": bool(self.prefer_docstrings),
            "max_function_length_lines": self.max_function_length_lines,
            "extra_notes": self.extra_notes,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CodingStylePreferences":
        mfl = data.get("max_function_length_lines")
        return cls(
            style_guide=str(data.get("style_guide", "project-local")),
            naming_convention=str(data.get("naming_convention", "snake_case")),
            prefer_type_hints=bool(data.get("prefer_type_hints", True)),
            prefer_docstrings=bool(data.get("prefer_docstrings", True)),
            max_function_length_lines=int(mfl) if mfl is not None else None,
            extra_notes=str(data.get("extra_notes", "")),
        )


@dataclass
class ValidationPreferences:
    """Default verification behavior for code changes."""

    # "auto" = always run tests automatically
    # "propose" = propose a test plan first (default)
    # "skip" = do not run tests unless asked
    mode: str = "propose"
    auto_run_on_save: bool = False
    require_passing_tests_before_commit: bool = False
    preferred_test_command: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "auto_run_on_save": bool(self.auto_run_on_save),
            "require_passing_tests_before_commit": bool(
                self.require_passing_tests_before_commit
            ),
            "preferred_test_command": self.preferred_test_command,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ValidationPreferences":
        return cls(
            mode=str(data.get("mode", "propose")),
            auto_run_on_save=bool(data.get("auto_run_on_save", False)),
            require_passing_tests_before_commit=bool(
                data.get("require_passing_tests_before_commit", False)
            ),
            preferred_test_command=str(data.get("preferred_test_command", "")),
        )


@dataclass
class RiskTolerancePreferences:
    """Controls how cautiously the agent treats potentially destructive operations."""

    # "low" = pause on anything potentially destructive (default)
    # "medium" = only pause on clearly destructive ops
    # "high" = proceed optimistically, undo-friendly workflow preferred
    level: str = "low"
    confirm_file_deletions: bool = True
    confirm_schema_migrations: bool = True
    confirm_external_api_calls: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.level,
            "confirm_file_deletions": bool(self.confirm_file_deletions),
            "confirm_schema_migrations": bool(self.confirm_schema_migrations),
            "confirm_external_api_calls": bool(self.confirm_external_api_calls),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RiskTolerancePreferences":
        return cls(
            level=str(data.get("level", "low")),
            confirm_file_deletions=bool(data.get("confirm_file_deletions", True)),
            confirm_schema_migrations=bool(data.get("confirm_schema_migrations", True)),
            confirm_external_api_calls=bool(
                data.get("confirm_external_api_calls", True)
            ),
        )


@dataclass
class BrainDefaultPreferences:
    """Preferred brain or model identifiers, keyed by context or task type.

    Keys are freeform context labels (e.g. "coding", "writing", "analysis").
    Values are adapter/model IDs.
    Brain-specific sub-preferences may be stored under a keyed namespace.
    """

    # context_type → adapter_or_model_id
    context_defaults: Dict[str, str] = field(default_factory=dict)
    # adapter_id → adapter-specific config dict (brain-specific overrides)
    adapter_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "context_defaults": dict(self.context_defaults),
            "adapter_overrides": {
                k: dict(v) for k, v in self.adapter_overrides.items()
            },
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BrainDefaultPreferences":
        ctx = data.get("context_defaults") or {}
        overrides = data.get("adapter_overrides") or {}
        return cls(
            context_defaults={str(k): str(v) for k, v in ctx.items()},
            adapter_overrides={
                str(k): dict(v) for k, v in overrides.items() if isinstance(v, dict)
            },
        )


@dataclass
class CommunicationPreferences:
    """Response length, formality, and pacing preferences."""

    # "concise" | "balanced" | "verbose"
    response_length: str = "balanced"
    # "formal" | "professional" | "casual"
    tone: str = "professional"
    # Summarise at the end of long multi-step responses
    summarize_long_responses: bool = True
    # Offer a TL;DR at the start of very long responses
    tldr_on_long_responses: bool = False
    # Preferred human language (BCP-47 tag)
    language: str = "en"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "response_length": self.response_length,
            "tone": self.tone,
            "summarize_long_responses": bool(self.summarize_long_responses),
            "tldr_on_long_responses": bool(self.tldr_on_long_responses),
            "language": self.language,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CommunicationPreferences":
        return cls(
            response_length=str(data.get("response_length", "balanced")),
            tone=str(data.get("tone", "professional")),
            summarize_long_responses=bool(data.get("summarize_long_responses", True)),
            tldr_on_long_responses=bool(data.get("tldr_on_long_responses", False)),
            language=str(data.get("language", "en")),
        )


# ---------------------------------------------------------------------------
# User profile
# ---------------------------------------------------------------------------


@dataclass
class UserProfile:
    """Durable, JuLia-owned cross-session, cross-project user preference record.

    Schema version: user_profile_v1
    Owned by JuLia. Agent brains receive a read-only snapshot per turn.
    Never mutated by a brain directly; brains may propose updates only.
    """

    user_id: str = ""
    schema_version: str = "user_profile_v1"
    autonomy: AutonomyPreferences = field(default_factory=AutonomyPreferences)
    clarification: ClarificationPreferences = field(
        default_factory=ClarificationPreferences
    )
    explanation: ExplanationPreferences = field(default_factory=ExplanationPreferences)
    coding_style: CodingStylePreferences = field(default_factory=CodingStylePreferences)
    validation: ValidationPreferences = field(default_factory=ValidationPreferences)
    risk_tolerance: RiskTolerancePreferences = field(
        default_factory=RiskTolerancePreferences
    )
    brain_defaults: BrainDefaultPreferences = field(
        default_factory=BrainDefaultPreferences
    )
    communication: CommunicationPreferences = field(
        default_factory=CommunicationPreferences
    )
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["user_profile"],
            "schema_version": self.schema_version,
            "user_id": self.user_id,
            "autonomy": self.autonomy.to_dict(),
            "clarification": self.clarification.to_dict(),
            "explanation": self.explanation.to_dict(),
            "coding_style": self.coding_style.to_dict(),
            "validation": self.validation.to_dict(),
            "risk_tolerance": self.risk_tolerance.to_dict(),
            "brain_defaults": self.brain_defaults.to_dict(),
            "communication": self.communication.to_dict(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        return cls(
            user_id=str(data.get("user_id", "")),
            schema_version=str(data.get("schema_version", "user_profile_v1")),
            autonomy=AutonomyPreferences.from_dict(data.get("autonomy") or {}),
            clarification=ClarificationPreferences.from_dict(
                data.get("clarification") or {}
            ),
            explanation=ExplanationPreferences.from_dict(data.get("explanation") or {}),
            coding_style=CodingStylePreferences.from_dict(
                data.get("coding_style") or {}
            ),
            validation=ValidationPreferences.from_dict(data.get("validation") or {}),
            risk_tolerance=RiskTolerancePreferences.from_dict(
                data.get("risk_tolerance") or {}
            ),
            brain_defaults=BrainDefaultPreferences.from_dict(
                data.get("brain_defaults") or {}
            ),
            communication=CommunicationPreferences.from_dict(
                data.get("communication") or {}
            ),
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
        )


# ---------------------------------------------------------------------------
# Project profile sub-preference records
# ---------------------------------------------------------------------------


@dataclass
class ProjectConventions:
    """Repository structure, naming rules, and code style overrides for a project."""

    # e.g. "src-layout", "flat"
    directory_layout: str = ""
    # e.g. "snake_case", "kebab-case"
    file_naming: str = ""
    # Short free-form description of repo conventions
    description: str = ""
    # Key-value style linter or formatter settings
    lint_rules: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "directory_layout": self.directory_layout,
            "file_naming": self.file_naming,
            "description": self.description,
            "lint_rules": dict(self.lint_rules),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectConventions":
        return cls(
            directory_layout=str(data.get("directory_layout", "")),
            file_naming=str(data.get("file_naming", "")),
            description=str(data.get("description", "")),
            lint_rules=dict(data.get("lint_rules") or {}),
        )


@dataclass
class ProjectVerificationFlow:
    """Project-local default for how code changes are verified."""

    # "ci" | "local" | "manual" | "none"
    primary_method: str = "local"
    ci_command: str = ""
    local_test_command: str = ""
    require_green_before_merge: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "primary_method": self.primary_method,
            "ci_command": self.ci_command,
            "local_test_command": self.local_test_command,
            "require_green_before_merge": bool(self.require_green_before_merge),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectVerificationFlow":
        return cls(
            primary_method=str(data.get("primary_method", "local")),
            ci_command=str(data.get("ci_command", "")),
            local_test_command=str(data.get("local_test_command", "")),
            require_green_before_merge=bool(
                data.get("require_green_before_merge", False)
            ),
        )


@dataclass
class ProjectPlanningStyle:
    """Whether the agent proposes multi-step plans for review before acting."""

    # "auto" = agent decides based on task size
    # "always" = always propose a plan before acting
    # "never" = execute immediately
    mode: str = "auto"
    # Number of steps at which a plan review is offered
    propose_plan_threshold: int = 3
    include_rollback_note: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "propose_plan_threshold": int(self.propose_plan_threshold),
            "include_rollback_note": bool(self.include_rollback_note),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectPlanningStyle":
        return cls(
            mode=str(data.get("mode", "auto")),
            propose_plan_threshold=int(data.get("propose_plan_threshold", 3)),
            include_rollback_note=bool(data.get("include_rollback_note", True)),
        )


# ---------------------------------------------------------------------------
# Project profile
# ---------------------------------------------------------------------------


@dataclass
class ProjectProfile:
    """Durable, JuLia-owned project-local preference override record.

    Schema version: project_profile_v1
    Merged over the user profile at turn time (higher priority than user profile).
    Owned by JuLia; agent brains may propose updates only.
    """

    project_id: str = ""
    schema_version: str = "project_profile_v1"
    project_conventions: ProjectConventions = field(default_factory=ProjectConventions)
    verification_flow: ProjectVerificationFlow = field(
        default_factory=ProjectVerificationFlow
    )
    planning_style: ProjectPlanningStyle = field(default_factory=ProjectPlanningStyle)
    # Project-local default configurations for specific tools or integrations
    # tool_id → config dict
    tool_defaults: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # Project-local default brain/model selection, overrides user brain_defaults
    # context_type → adapter_or_model_id
    model_defaults: Dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["project_profile"],
            "schema_version": self.schema_version,
            "project_id": self.project_id,
            "project_conventions": self.project_conventions.to_dict(),
            "verification_flow": self.verification_flow.to_dict(),
            "planning_style": self.planning_style.to_dict(),
            "tool_defaults": {k: dict(v) for k, v in self.tool_defaults.items()},
            "model_defaults": dict(self.model_defaults),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectProfile":
        td = data.get("tool_defaults") or {}
        md = data.get("model_defaults") or {}
        return cls(
            project_id=str(data.get("project_id", "")),
            schema_version=str(data.get("schema_version", "project_profile_v1")),
            project_conventions=ProjectConventions.from_dict(
                data.get("project_conventions") or {}
            ),
            verification_flow=ProjectVerificationFlow.from_dict(
                data.get("verification_flow") or {}
            ),
            planning_style=ProjectPlanningStyle.from_dict(
                data.get("planning_style") or {}
            ),
            tool_defaults={
                str(k): dict(v) for k, v in td.items() if isinstance(v, dict)
            },
            model_defaults={str(k): str(v) for k, v in md.items()},
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
        )


# ---------------------------------------------------------------------------
# Collaboration policy (computed, not stored directly)
# ---------------------------------------------------------------------------


@dataclass
class CollaborationPolicy:
    """Computed behavioral rules for a turn, derived by merging profiles.

    Schema version: collaboration_policy_v1
    This record is NOT stored directly.  It is derived at turn time by
    merge_personalization_context() and included in TurnInjectionPayload.
    """

    schema_version: str = "collaboration_policy_v1"
    # From autonomy
    ask_before_irreversible: bool = True
    # From autonomy / planning_style
    propose_plan_threshold: int = 3
    # From clarification
    max_unsolicited_questions_per_turn: int = 0
    prefer_infer_over_ask: bool = True
    # From explanation
    inline_explanation_depth: str = "brief"  # "none" | "brief" | "full"
    show_inferred_defaults: bool = True
    show_tool_usage: bool = False
    # From validation
    auto_run_validation: bool = False
    # From communication
    response_length: str = "balanced"
    tone: str = "professional"
    summarize_long_responses: bool = True
    language: str = "en"
    # Active brain/model for this turn (resolved from context_type)
    active_brain_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["collaboration_policy"],
            "schema_version": self.schema_version,
            "ask_before_irreversible": bool(self.ask_before_irreversible),
            "propose_plan_threshold": int(self.propose_plan_threshold),
            "max_unsolicited_questions_per_turn": int(
                self.max_unsolicited_questions_per_turn
            ),
            "prefer_infer_over_ask": bool(self.prefer_infer_over_ask),
            "inline_explanation_depth": self.inline_explanation_depth,
            "show_inferred_defaults": bool(self.show_inferred_defaults),
            "show_tool_usage": bool(self.show_tool_usage),
            "auto_run_validation": bool(self.auto_run_validation),
            "response_length": self.response_length,
            "tone": self.tone,
            "summarize_long_responses": bool(self.summarize_long_responses),
            "language": self.language,
            "active_brain_id": self.active_brain_id,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CollaborationPolicy":
        return cls(
            schema_version=str(data.get("schema_version", "collaboration_policy_v1")),
            ask_before_irreversible=bool(data.get("ask_before_irreversible", True)),
            propose_plan_threshold=int(data.get("propose_plan_threshold", 3)),
            max_unsolicited_questions_per_turn=int(
                data.get("max_unsolicited_questions_per_turn", 0)
            ),
            prefer_infer_over_ask=bool(data.get("prefer_infer_over_ask", True)),
            inline_explanation_depth=str(data.get("inline_explanation_depth", "brief")),
            show_inferred_defaults=bool(data.get("show_inferred_defaults", True)),
            show_tool_usage=bool(data.get("show_tool_usage", False)),
            auto_run_validation=bool(data.get("auto_run_validation", False)),
            response_length=str(data.get("response_length", "balanced")),
            tone=str(data.get("tone", "professional")),
            summarize_long_responses=bool(data.get("summarize_long_responses", True)),
            language=str(data.get("language", "en")),
            active_brain_id=data.get("active_brain_id"),
        )


# ---------------------------------------------------------------------------
# Turn injection payload (ephemeral, not persisted)
# ---------------------------------------------------------------------------


@dataclass
class TurnInjectionPayload:
    """Per-turn, read-only personalization snapshot delivered to the active brain.

    Schema version: turn_injection_payload_v1
    Created at turn time, discarded after the turn completes.
    Contains the merged collaboration policy slice plus relevant profile fields.
    Must never be stored as a durable record.
    """

    schema_version: str = "turn_injection_payload_v1"
    turn_id: str = ""
    session_id: str = ""
    user_id: str = ""
    project_id: str = ""
    # Fully merged behavioral rules for this turn
    collaboration_policy: CollaborationPolicy = field(
        default_factory=CollaborationPolicy
    )
    # Frontend-safe subset of user profile fields (no secrets, no PII beyond user_id)
    user_profile_slice: Dict[str, Any] = field(default_factory=dict)
    # Frontend-safe subset of project profile fields
    project_profile_slice: Dict[str, Any] = field(default_factory=dict)
    # Within-session ephemeral hints (not persisted)
    ephemeral_session_hints: Dict[str, Any] = field(default_factory=dict)
    # Merge provenance for transparency: which layer contributed which fields
    merge_provenance: Dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["turn_injection_payload"],
            "schema_version": self.schema_version,
            "turn_id": self.turn_id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "collaboration_policy": self.collaboration_policy.to_dict(),
            "user_profile_slice": dict(self.user_profile_slice),
            "project_profile_slice": dict(self.project_profile_slice),
            "ephemeral_session_hints": dict(self.ephemeral_session_hints),
            "merge_provenance": dict(self.merge_provenance),
            "created_at": self.created_at,
        }

    @classmethod
    def from_mapping(cls, data: Optional[Mapping[str, Any]]) -> "TurnInjectionPayload":
        payload = dict(data or {})
        collaboration_policy = payload.get("collaboration_policy")
        if isinstance(collaboration_policy, CollaborationPolicy):
            policy = collaboration_policy
        elif isinstance(collaboration_policy, Mapping):
            policy = CollaborationPolicy.from_dict(dict(collaboration_policy))
        else:
            policy = CollaborationPolicy()
        return cls(
            schema_version=str(
                payload.get("schema_version", "turn_injection_payload_v1")
            ),
            turn_id=str(payload.get("turn_id", "") or ""),
            session_id=str(payload.get("session_id", "") or ""),
            user_id=str(payload.get("user_id", "") or ""),
            project_id=str(payload.get("project_id", "") or ""),
            collaboration_policy=policy,
            user_profile_slice=(
                dict(payload.get("user_profile_slice") or {})
                if isinstance(payload.get("user_profile_slice"), Mapping)
                else {}
            ),
            project_profile_slice=(
                dict(payload.get("project_profile_slice") or {})
                if isinstance(payload.get("project_profile_slice"), Mapping)
                else {}
            ),
            ephemeral_session_hints=(
                dict(payload.get("ephemeral_session_hints") or {})
                if isinstance(payload.get("ephemeral_session_hints"), Mapping)
                else {}
            ),
            merge_provenance={
                str(key): str(value)
                for key, value in dict(payload.get("merge_provenance") or {}).items()
                if str(key).strip()
            }
            if isinstance(payload.get("merge_provenance"), Mapping)
            else {},
            created_at=str(payload.get("created_at") or _utc_now()),
        )


# ---------------------------------------------------------------------------
# Merge function (system → user profile → project profile → session overrides)
# ---------------------------------------------------------------------------

# System-level defaults for all collaboration policy fields.
# These are the lowest-priority values; any profile layer overrides them.
SYSTEM_PERSONALIZATION_DEFAULTS: Dict[str, Any] = {
    "ask_before_irreversible": True,
    "propose_plan_threshold": 3,
    "max_unsolicited_questions_per_turn": 0,
    "prefer_infer_over_ask": True,
    "inline_explanation_depth": "brief",
    "show_inferred_defaults": True,
    "show_tool_usage": False,
    "auto_run_validation": False,
    "response_length": "balanced",
    "tone": "professional",
    "summarize_long_responses": True,
    "language": "en",
    "active_brain_id": None,
    "propose_plan_threshold_project": 3,
}


def merge_personalization_context(
    *,
    user_profile: Optional[UserProfile] = None,
    project_profile: Optional[ProjectProfile] = None,
    session_overrides: Optional[Dict[str, Any]] = None,
    context_type: str = "coding",
    turn_id: str = "",
    session_id: str = "",
) -> TurnInjectionPayload:
    """Merge system defaults → user profile → project profile → session overrides.

    Returns a TurnInjectionPayload for delivery to the active brain on this turn.
    The payload is ephemeral and must not be persisted after the turn completes.

    Args:
        user_profile: The durable user preference record (may be None → use defaults).
        project_profile: The durable project preference record (may be None → skip).
        session_overrides: Within-session ephemeral hints (not persisted).
        context_type: Used to resolve the preferred brain from brain_defaults /
            project model_defaults (e.g. "coding", "writing", "analysis").
        turn_id: Opaque identifier for the current turn.
        session_id: Opaque identifier for the current session.
    """
    overrides = dict(session_overrides or {})
    up = user_profile or UserProfile()
    pp = project_profile or ProjectProfile()
    provenance: Dict[str, str] = {}

    def _pick(
        field_name: str, user_val: Any, project_val: Any, override_val: Any
    ) -> Any:
        """Return value following merge precedence, recording provenance."""
        default_val = SYSTEM_PERSONALIZATION_DEFAULTS.get(field_name)
        if override_val is not None:
            provenance[field_name] = "session_override"
            return override_val
        if project_val is not None and project_val != default_val:
            provenance[field_name] = "project_profile"
            return project_val
        if user_val is not None and user_val != default_val:
            provenance[field_name] = "user_profile"
            return user_val
        provenance[field_name] = "system_default"
        return default_val

    # Resolve active brain
    user_brain = up.brain_defaults.context_defaults.get(context_type)
    project_brain = pp.model_defaults.get(context_type)
    override_brain = overrides.get("active_brain_id")
    active_brain_id = _pick(
        "active_brain_id", user_brain, project_brain, override_brain
    )

    policy = CollaborationPolicy(
        ask_before_irreversible=_pick(
            "ask_before_irreversible",
            up.autonomy.ask_before_irreversible,
            None,
            overrides.get("ask_before_irreversible"),
        ),
        propose_plan_threshold=_pick(
            "propose_plan_threshold",
            up.autonomy.propose_plan_for_multi_step and 3,
            pp.planning_style.propose_plan_threshold,
            overrides.get("propose_plan_threshold"),
        ),
        max_unsolicited_questions_per_turn=_pick(
            "max_unsolicited_questions_per_turn",
            up.clarification.max_unsolicited_questions_per_turn,
            None,
            overrides.get("max_unsolicited_questions_per_turn"),
        ),
        prefer_infer_over_ask=_pick(
            "prefer_infer_over_ask",
            up.clarification.prefer_infer_over_ask,
            None,
            overrides.get("prefer_infer_over_ask"),
        ),
        inline_explanation_depth=_pick(
            "inline_explanation_depth",
            up.explanation.depth,
            None,
            overrides.get("inline_explanation_depth"),
        ),
        show_inferred_defaults=_pick(
            "show_inferred_defaults",
            up.explanation.show_inferred_defaults,
            None,
            overrides.get("show_inferred_defaults"),
        ),
        show_tool_usage=_pick(
            "show_tool_usage",
            up.explanation.show_tool_usage,
            None,
            overrides.get("show_tool_usage"),
        ),
        auto_run_validation=_pick(
            "auto_run_validation",
            up.validation.mode == "auto",
            pp.verification_flow.primary_method in ("ci", "local"),
            overrides.get("auto_run_validation"),
        ),
        response_length=_pick(
            "response_length",
            up.communication.response_length,
            None,
            overrides.get("response_length"),
        ),
        tone=_pick(
            "tone",
            up.communication.tone,
            None,
            overrides.get("tone"),
        ),
        summarize_long_responses=_pick(
            "summarize_long_responses",
            up.communication.summarize_long_responses,
            None,
            overrides.get("summarize_long_responses"),
        ),
        language=_pick(
            "language",
            up.communication.language,
            None,
            overrides.get("language"),
        ),
        active_brain_id=active_brain_id,
    )

    # Frontend-safe slices: expose only non-sensitive fields
    user_profile_slice: Dict[str, Any] = {
        "autonomy_level": up.autonomy.level,
        "clarification_frequency": up.clarification.frequency,
        "explanation_depth": up.explanation.depth,
        "response_length": up.communication.response_length,
        "tone": up.communication.tone,
        "language": up.communication.language,
        "validation_mode": up.validation.mode,
        "risk_tolerance_level": up.risk_tolerance.level,
        "coding_style": up.coding_style.to_dict(),
        "validation_preferences": up.validation.to_dict(),
    }
    project_profile_slice: Dict[str, Any] = {
        "planning_mode": pp.planning_style.mode,
        "propose_plan_threshold": pp.planning_style.propose_plan_threshold,
        "verification_method": pp.verification_flow.primary_method,
        "model_defaults": dict(pp.model_defaults),
        "project_conventions": pp.project_conventions.to_dict(),
        "verification_flow": pp.verification_flow.to_dict(),
        "planning_style": pp.planning_style.to_dict(),
    }

    return TurnInjectionPayload(
        turn_id=turn_id,
        session_id=session_id,
        user_id=up.user_id,
        project_id=pp.project_id,
        collaboration_policy=policy,
        user_profile_slice=user_profile_slice,
        project_profile_slice=project_profile_slice,
        ephemeral_session_hints=dict(overrides),
        merge_provenance=provenance,
    )


__all__ = [
    "ActionLogRecord",
    "AutonomyPreferences",
    "BUYER_ACCOUNT_SHELL_NOUNS_V1",
    "BrainDefaultPreferences",
    "CapabilityEnvelope",
    "CapabilityMatrixRecord",
    "ClarificationPreferences",
    "CodingStylePreferences",
    "CollaborationPolicy",
    "CommunicationPreferences",
    "ConfirmationPolicyRecord",
    "ConfirmationRule",
    "DEFAULT_STORAGE_OWNERSHIP",
    "DEFAULT_SYSTEM_POLICY",
    "ExplanationPreferences",
    "FileRecord",
    "ItemRecord",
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
    "PERSONALIZATION_SCHEMA_NAMES_V1",
    "ProjectConventions",
    "ProjectPlanningStyle",
    "ProjectProfile",
    "ProjectVerificationFlow",
    "ProvenanceMetadata",
    "RUNTIME_CONTRACT_VOCABULARY_V1",
    "RUNTIME_SCHEMA_NAMES_V1",
    "RiskTolerancePreferences",
    "SavedViewRecord",
    "SYSTEM_PERSONALIZATION_DEFAULTS",
    "SystemDefinition",
    "TurnInjectionPayload",
    "UserProfile",
    "ValidationPreferences",
    "VisionRecord",
    "WorkItemRecord",
    "enforce_capability_inheritance",
    "merge_personalization_context",
    "resolve_storage_ownership",
]
