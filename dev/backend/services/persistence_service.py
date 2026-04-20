"""Phase 5 persistence service (Supabase-backed with local fallback)."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import httpx
import json
import os
from pathlib import Path
import re
from threading import RLock
from typing import Any, Dict, List
import uuid

from dev.backend.adapters.supabase_adapter import get_supabase_client
from dev.backend.forge_config import (
    FORGE_ADMIN_EMAIL,
    FORGE_FREE_STORAGE_CAP_BYTES,
    FORGE_PRODUCT_NAME,
    FORGE_USERNAME_CHANGE_COOLDOWN_DAYS,
    format_card_title,
)
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.utils import safe_json_load_file


_LOCAL_LOCK = RLock()
_LOCAL_PROJECTS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_CONVERSATIONS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_SETTINGS: Dict[str, Dict[str, Any]] = {}
_LOCAL_USER_PROFILES: Dict[str, Dict[str, Any]] = {}
_LOCAL_PROJECT_PROFILES: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_PERSONALIZATION_CORRECTIONS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_PERSONALIZATION_PROPOSALS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_PERSONALIZATION_EVENTS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_PLUGIN_MARKETPLACE: Dict[str, Dict[str, Any]] = {}
_LOCAL_FORGE_IDENTITIES: Dict[str, Dict[str, Any]] = {}
_LOCAL_MARKETPLACE_USER_PROFILES: Dict[str, Dict[str, Any]] = {}
_LOCAL_ACCOUNT_PLANS: Dict[str, Dict[str, Any]] = {}
_LOCAL_PLAN_BILLING_STATES: Dict[str, Dict[str, Any]] = {}
_LOCAL_QUOTA_POLICIES: Dict[str, Dict[str, Any]] = {}
_LOCAL_UPLOAD_POLICIES: Dict[str, Dict[str, Any]] = {}
_LOCAL_QUOTA_SNAPSHOTS: Dict[str, Dict[str, Any]] = {}
_LOCAL_USAGE_METERING_EVENTS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_ABUSE_ENFORCEMENT_STATES: Dict[str, Dict[str, Any]] = {}
_LOCAL_PROJECT_SETTINGS: Dict[str, Dict[str, Any]] = {}
_LOCAL_PROJECT_BUDGET_POLICIES: Dict[str, Dict[str, Any]] = {}
_LOCAL_SCOPED_MEMORY_RECORDS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_PROVIDER_USAGE_ESTIMATES: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_ENTITLEMENTS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_SELLER_PROFILES: Dict[str, Dict[str, Any]] = {}
_LOCAL_SELLER_STRIPE_ACCOUNTS: Dict[str, Dict[str, Any]] = {}
_LOCAL_PACKAGE_SUBMISSIONS: Dict[str, Dict[str, Any]] = {}
_LOCAL_MARKETPLACE_ORDERS: Dict[str, Dict[str, Any]] = {}
_LOCAL_MARKETPLACE_REVIEWS: Dict[str, Dict[str, Any]] = {}
_LOCAL_PAYOUT_LEDGER_ENTRIES: Dict[str, Dict[str, Any]] = {}
_LOCAL_PAYMENT_EVENTS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_REFUND_CASES: Dict[str, Dict[str, Any]] = {}
_LOCAL_DISPUTE_CASES: Dict[str, Dict[str, Any]] = {}
_LOCAL_REVIEW_REPORTS: Dict[str, Dict[str, Any]] = {}
_LOCAL_FINANCE_RECONCILIATION_RUNS: Dict[str, Dict[str, Any]] = {}
_LOCAL_MARKETPLACE_AUDIT_EVENTS: Dict[str, Dict[str, Any]] = {}
_LOCAL_MARKETPLACE_NOTIFICATION_EVENTS: Dict[str, Dict[str, Any]] = {}
_LOCAL_STATE_PATH: Path | None = None
_LOCAL_STATE_LOADED = False


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _local_state_file() -> Path:
    override = str(os.getenv("JULIA_PERSISTENCE_STATE_FILE", "")).strip()
    if override:
        return Path(override).expanduser().resolve()
    ensure_canonical_roots()
    return USER_STATE_ROOT / "persistence_state.json"


def _parse_datetime(value: Any) -> datetime | None:
    token = str(value or "").strip()
    if not token:
        return None
    try:
        parsed = datetime.fromisoformat(token.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _flat_object_map(value: Any) -> Dict[str, Dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key): deepcopy(payload)
        for key, payload in value.items()
        if isinstance(key, str) and isinstance(payload, dict)
    }


def _nested_object_map(value: Any) -> Dict[str, Dict[str, Dict[str, Any]]]:
    if not isinstance(value, dict):
        return {}
    return {
        str(outer_key): _flat_object_map(payload)
        for outer_key, payload in value.items()
        if isinstance(outer_key, str) and isinstance(payload, dict)
    }


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _normalize_memory_scope(value: Any) -> str:
    token = str(value or "").strip().lower()
    if token in {"workspace", "project", "conversation"}:
        return token
    return "conversation"


def _scope_rank(value: Any) -> int:
    token = _normalize_memory_scope(value)
    if token == "conversation":
        return 0
    if token == "project":
        return 1
    return 2


def _normalize_scoped_memory_record(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    return {
        "id": str(payload.get("id") or uuid.uuid4().hex).strip() or uuid.uuid4().hex,
        "user_id": str(payload.get("user_id") or "").strip(),
        "scope": _normalize_memory_scope(payload.get("scope")),
        "project_id": str(payload.get("project_id") or "").strip() or None,
        "session_id": str(payload.get("session_id") or "").strip() or None,
        "text": str(payload.get("text") or "").strip(),
        "source": str(payload.get("source") or "pinned").strip() or "pinned",
        "anchor_message_id": str(payload.get("anchor_message_id") or "").strip()
        or None,
        "metadata": _json_object(payload.get("metadata")),
        "created_at": str(payload.get("created_at") or _utc_now()).strip()
        or _utc_now(),
        "updated_at": str(payload.get("updated_at") or _utc_now()).strip()
        or _utc_now(),
    }


def _is_missing_supabase_table_error(exc: Exception, table_name: str) -> bool:
    message = str(exc)
    return (
        "PGRST205" in message
        and f"public.{table_name}" in message
        and "schema cache" in message
    )


def _default_quota_policies() -> Dict[str, Dict[str, Any]]:
    return {
        "free": {
            "plan_tier": "free",
            "max_active_projects": 3,
            "max_storage_bytes": FORGE_FREE_STORAGE_CAP_BYTES,
            "max_upload_bandwidth_day_bytes": 100 * 1024 * 1024,
            "max_file_size_bytes": 25 * 1024 * 1024,
            "allowed_media_types": [
                "image/*",
                "text/*",
                "application/pdf",
                "application/json",
            ],
            "upload_rate_limit_count": 30,
            "upload_rate_limit_window_seconds": 300,
        },
        "pro": {
            "plan_tier": "pro",
            "max_active_projects": 25,
            "max_storage_bytes": 50 * 1024 * 1024 * 1024,
            "max_upload_bandwidth_day_bytes": 5 * 1024 * 1024 * 1024,
            "max_file_size_bytes": 500 * 1024 * 1024,
            "allowed_media_types": [
                "image/*",
                "text/*",
                "application/pdf",
                "application/json",
            ],
            "upload_rate_limit_count": 120,
            "upload_rate_limit_window_seconds": 300,
        },
        "enterprise": {
            "plan_tier": "enterprise",
            "max_active_projects": 100,
            "max_storage_bytes": 500 * 1024 * 1024 * 1024,
            "max_upload_bandwidth_day_bytes": 50 * 1024 * 1024 * 1024,
            "max_file_size_bytes": 5 * 1024 * 1024 * 1024,
            "allowed_media_types": [
                "image/*",
                "text/*",
                "application/pdf",
                "application/json",
            ],
            "upload_rate_limit_count": 600,
            "upload_rate_limit_window_seconds": 300,
        },
    }


def _default_upload_policies() -> Dict[str, Dict[str, Any]]:
    return {
        "free": {
            "plan_tier": "free",
            "max_file_size_bytes": 25 * 1024 * 1024,
            "allowed_mime_types": ["image/*", "text/*", "application/pdf"],
            "rate_limit_count": 30,
            "rate_limit_window_seconds": 300,
            "abuse_escalation_threshold": 5,
        },
        "pro": {
            "plan_tier": "pro",
            "max_file_size_bytes": 500 * 1024 * 1024,
            "allowed_mime_types": ["image/*", "text/*", "application/pdf"],
            "rate_limit_count": 120,
            "rate_limit_window_seconds": 300,
            "abuse_escalation_threshold": 10,
        },
        "enterprise": {
            "plan_tier": "enterprise",
            "max_file_size_bytes": 5 * 1024 * 1024 * 1024,
            "allowed_mime_types": ["image/*", "text/*", "application/pdf"],
            "rate_limit_count": 600,
            "rate_limit_window_seconds": 300,
            "abuse_escalation_threshold": 20,
        },
    }


def _ensure_local_account_defaults() -> None:
    if not _LOCAL_QUOTA_POLICIES:
        _LOCAL_QUOTA_POLICIES.update(
            {key: deepcopy(value) for key, value in _default_quota_policies().items()}
        )
    if not _LOCAL_UPLOAD_POLICIES:
        _LOCAL_UPLOAD_POLICIES.update(
            {key: deepcopy(value) for key, value in _default_upload_policies().items()}
        )


def _normalize_roles(value: Any) -> List[str]:
    roles = sorted(
        {
            str(item).strip().lower()
            for item in (value if isinstance(value, list) else [])
            if str(item).strip()
        }
    )
    if "buyer" not in roles:
        roles.insert(0, "buyer")
    return roles


def _normalize_username(value: Any) -> str:
    token = str(value or "").strip().lower()
    token = re.sub(r"[^a-z0-9-]+", "-", token)
    token = re.sub(r"-{2,}", "-", token).strip("-")
    if not token:
        raise ValueError("Username must contain letters or numbers.")
    if len(token) > 32:
        token = token[:32].rstrip("-")
    if not token:
        raise ValueError("Username must contain letters or numbers.")
    return token


def _normalize_forge_name_display(value: Any) -> str:
    token = re.sub(r"\s+", " ", str(value or "").strip())
    token = re.sub(r"[^A-Za-z0-9 _-]+", "", token)
    token = re.sub(r"\s+", " ", token).strip(" -_")
    if len(token) > 48:
        token = token[:48].rstrip(" -_")
    if len(token) < 1:
        raise ValueError("Forge name must be at least 1 character.")
    if not any(char.isalnum() for char in token):
        raise ValueError("Forge name must contain letters or numbers.")
    return token


def _normalize_forge_name_key(value: Any) -> str:
    token = _normalize_forge_name_display(value).lower()
    token = re.sub(r"[^a-z0-9]+", "-", token)
    token = re.sub(r"-{2,}", "-", token).strip("-")
    if len(token) > 48:
        token = token[:48].rstrip("-")
    if not token:
        raise ValueError("Forge name must contain letters or numbers.")
    return token


def _suggest_username_candidates(email: str, display_name: str) -> List[str]:
    email_local = str(email or "").partition("@")[0]
    sources = [display_name, email_local, "forge-user"]
    candidates: List[str] = []
    for source in sources:
        try:
            candidate = _normalize_username(source)
        except ValueError:
            continue
        if candidate not in candidates:
            candidates.append(candidate)
    if not candidates:
        candidates.append("forge-user")
    return candidates


def _identity_payload(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    if payload:
        payload["roles"] = _normalize_roles(payload.get("roles"))
        payload["auth_provider_hints"] = _string_list(
            payload.get("auth_provider_hints")
        )
        forge_name = str(payload.get("forge_name", "")).strip()
        if forge_name:
            try:
                payload["forge_name"] = _normalize_forge_name_display(forge_name)
                payload["forge_name_normalized"] = _normalize_forge_name_key(forge_name)
            except ValueError:
                payload["forge_name"] = ""
                payload["forge_name_normalized"] = ""
        else:
            payload["forge_name"] = ""
            payload["forge_name_normalized"] = ""
    return payload


def _identity_storage_payload(value: Any) -> Dict[str, Any]:
    payload = _identity_payload(value)
    allowed_keys = {
        "user_id",
        "email",
        "username",
        "username_normalized",
        "display_name",
        "member_number",
        "roles",
        "auth_provider_hints",
        "username_last_changed_at",
        "created_at",
        "updated_at",
        "forge_name",
        "forge_name_normalized",
        "forge_name_set_at",
    }
    return {key: payload[key] for key in allowed_keys if key in payload}


def _account_plan_storage_payload(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    allowed_keys = {
        "user_id",
        "plan_tier",
        "billing_cycle",
        "started_at",
        "trial_ends_at",
        "stripe_customer_id",
        "created_at",
        "updated_at",
    }
    return {key: payload[key] for key in allowed_keys if key in payload}


def _quota_snapshot_storage_payload(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    allowed_keys = {
        "user_id",
        "storage_used_bytes",
        "active_project_count",
        "daily_upload_bytes",
        "daily_upload_reset_at",
        "computed_at",
    }
    return {key: payload[key] for key in allowed_keys if key in payload}


def _abuse_enforcement_state_storage_payload(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    allowed_keys = {
        "user_id",
        "state",
        "reason",
        "enforced_at",
        "review_by",
        "escalation_history",
        "updated_at",
    }
    return {key: payload[key] for key in allowed_keys if key in payload}


def _local_state_payload() -> Dict[str, Any]:
    return {
        "version": 1,
        "projects": deepcopy(_LOCAL_PROJECTS),
        "conversations": deepcopy(_LOCAL_CONVERSATIONS),
        "settings": deepcopy(_LOCAL_SETTINGS),
        "user_profiles": deepcopy(_LOCAL_USER_PROFILES),
        "project_profiles": deepcopy(_LOCAL_PROJECT_PROFILES),
        "personalization_corrections": deepcopy(_LOCAL_PERSONALIZATION_CORRECTIONS),
        "personalization_proposals": deepcopy(_LOCAL_PERSONALIZATION_PROPOSALS),
        "personalization_events": deepcopy(_LOCAL_PERSONALIZATION_EVENTS),
        "plugin_marketplace": deepcopy(_LOCAL_PLUGIN_MARKETPLACE),
        "forge_identities": deepcopy(_LOCAL_FORGE_IDENTITIES),
        "marketplace_user_profiles": deepcopy(_LOCAL_MARKETPLACE_USER_PROFILES),
        "account_plans": deepcopy(_LOCAL_ACCOUNT_PLANS),
        "plan_billing_states": deepcopy(_LOCAL_PLAN_BILLING_STATES),
        "quota_policies": deepcopy(_LOCAL_QUOTA_POLICIES),
        "upload_policies": deepcopy(_LOCAL_UPLOAD_POLICIES),
        "quota_snapshots": deepcopy(_LOCAL_QUOTA_SNAPSHOTS),
        "usage_metering_events": deepcopy(_LOCAL_USAGE_METERING_EVENTS),
        "abuse_enforcement_states": deepcopy(_LOCAL_ABUSE_ENFORCEMENT_STATES),
        "project_settings": deepcopy(_LOCAL_PROJECT_SETTINGS),
        "project_budget_policies": deepcopy(_LOCAL_PROJECT_BUDGET_POLICIES),
        "scoped_memory_records": deepcopy(_LOCAL_SCOPED_MEMORY_RECORDS),
        "provider_usage_estimates": deepcopy(_LOCAL_PROVIDER_USAGE_ESTIMATES),
        "entitlements": deepcopy(_LOCAL_ENTITLEMENTS),
        "seller_profiles": deepcopy(_LOCAL_SELLER_PROFILES),
        "seller_stripe_accounts": deepcopy(_LOCAL_SELLER_STRIPE_ACCOUNTS),
        "package_submissions": deepcopy(_LOCAL_PACKAGE_SUBMISSIONS),
        "marketplace_orders": deepcopy(_LOCAL_MARKETPLACE_ORDERS),
        "marketplace_reviews": deepcopy(_LOCAL_MARKETPLACE_REVIEWS),
        "payout_ledger_entries": deepcopy(_LOCAL_PAYOUT_LEDGER_ENTRIES),
        "payment_events": deepcopy(_LOCAL_PAYMENT_EVENTS),
        "refund_cases": deepcopy(_LOCAL_REFUND_CASES),
        "dispute_cases": deepcopy(_LOCAL_DISPUTE_CASES),
        "review_reports": deepcopy(_LOCAL_REVIEW_REPORTS),
        "finance_reconciliation_runs": deepcopy(_LOCAL_FINANCE_RECONCILIATION_RUNS),
        "marketplace_audit_events": deepcopy(_LOCAL_MARKETPLACE_AUDIT_EVENTS),
        "marketplace_notification_events": deepcopy(
            _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS
        ),
    }


def _apply_local_state_payload(payload: Dict[str, Any]) -> None:
    _LOCAL_PROJECTS.clear()
    _LOCAL_PROJECTS.update(_nested_object_map(payload.get("projects")))

    _LOCAL_CONVERSATIONS.clear()
    _LOCAL_CONVERSATIONS.update(_nested_object_map(payload.get("conversations")))

    _LOCAL_SETTINGS.clear()
    _LOCAL_SETTINGS.update(_flat_object_map(payload.get("settings")))

    _LOCAL_USER_PROFILES.clear()
    _LOCAL_USER_PROFILES.update(_flat_object_map(payload.get("user_profiles")))

    _LOCAL_PROJECT_PROFILES.clear()
    _LOCAL_PROJECT_PROFILES.update(_nested_object_map(payload.get("project_profiles")))

    _LOCAL_PERSONALIZATION_CORRECTIONS.clear()
    _LOCAL_PERSONALIZATION_CORRECTIONS.update(
        _nested_object_map(payload.get("personalization_corrections"))
    )

    _LOCAL_PERSONALIZATION_PROPOSALS.clear()
    _LOCAL_PERSONALIZATION_PROPOSALS.update(
        _nested_object_map(payload.get("personalization_proposals"))
    )

    _LOCAL_PERSONALIZATION_EVENTS.clear()
    _LOCAL_PERSONALIZATION_EVENTS.update(
        _nested_object_map(payload.get("personalization_events"))
    )

    _LOCAL_PLUGIN_MARKETPLACE.clear()
    _LOCAL_PLUGIN_MARKETPLACE.update(
        _flat_object_map(payload.get("plugin_marketplace"))
    )
    _LOCAL_FORGE_IDENTITIES.clear()
    _LOCAL_FORGE_IDENTITIES.update(_flat_object_map(payload.get("forge_identities")))
    _LOCAL_MARKETPLACE_USER_PROFILES.clear()
    _LOCAL_MARKETPLACE_USER_PROFILES.update(
        _flat_object_map(payload.get("marketplace_user_profiles"))
    )
    _LOCAL_ACCOUNT_PLANS.clear()
    _LOCAL_ACCOUNT_PLANS.update(_flat_object_map(payload.get("account_plans")))
    _LOCAL_PLAN_BILLING_STATES.clear()
    _LOCAL_PLAN_BILLING_STATES.update(
        _flat_object_map(payload.get("plan_billing_states"))
    )
    _LOCAL_QUOTA_POLICIES.clear()
    _LOCAL_QUOTA_POLICIES.update(_flat_object_map(payload.get("quota_policies")))
    _LOCAL_UPLOAD_POLICIES.clear()
    _LOCAL_UPLOAD_POLICIES.update(_flat_object_map(payload.get("upload_policies")))
    _LOCAL_QUOTA_SNAPSHOTS.clear()
    _LOCAL_QUOTA_SNAPSHOTS.update(_flat_object_map(payload.get("quota_snapshots")))
    _LOCAL_USAGE_METERING_EVENTS.clear()
    _LOCAL_USAGE_METERING_EVENTS.update(
        _nested_object_map(payload.get("usage_metering_events"))
    )
    _LOCAL_ABUSE_ENFORCEMENT_STATES.clear()
    _LOCAL_ABUSE_ENFORCEMENT_STATES.update(
        _flat_object_map(payload.get("abuse_enforcement_states"))
    )
    _LOCAL_PROJECT_SETTINGS.clear()
    _LOCAL_PROJECT_SETTINGS.update(_flat_object_map(payload.get("project_settings")))
    _LOCAL_PROJECT_BUDGET_POLICIES.clear()
    _LOCAL_PROJECT_BUDGET_POLICIES.update(
        _flat_object_map(payload.get("project_budget_policies"))
    )
    _LOCAL_SCOPED_MEMORY_RECORDS.clear()
    _LOCAL_SCOPED_MEMORY_RECORDS.update(
        _nested_object_map(payload.get("scoped_memory_records"))
    )
    _LOCAL_PROVIDER_USAGE_ESTIMATES.clear()
    _LOCAL_PROVIDER_USAGE_ESTIMATES.update(
        _nested_object_map(payload.get("provider_usage_estimates"))
    )
    _LOCAL_ENTITLEMENTS.clear()
    _LOCAL_ENTITLEMENTS.update(_nested_object_map(payload.get("entitlements")))
    _LOCAL_SELLER_PROFILES.clear()
    _LOCAL_SELLER_PROFILES.update(_flat_object_map(payload.get("seller_profiles")))
    _LOCAL_SELLER_STRIPE_ACCOUNTS.clear()
    _LOCAL_SELLER_STRIPE_ACCOUNTS.update(
        _flat_object_map(payload.get("seller_stripe_accounts"))
    )
    _LOCAL_PACKAGE_SUBMISSIONS.clear()
    _LOCAL_PACKAGE_SUBMISSIONS.update(
        _flat_object_map(payload.get("package_submissions"))
    )
    _LOCAL_MARKETPLACE_ORDERS.clear()
    _LOCAL_MARKETPLACE_ORDERS.update(
        _flat_object_map(payload.get("marketplace_orders"))
    )
    _LOCAL_MARKETPLACE_REVIEWS.clear()
    _LOCAL_MARKETPLACE_REVIEWS.update(
        _flat_object_map(payload.get("marketplace_reviews"))
    )
    _LOCAL_PAYOUT_LEDGER_ENTRIES.clear()
    _LOCAL_PAYOUT_LEDGER_ENTRIES.update(
        _flat_object_map(payload.get("payout_ledger_entries"))
    )
    _LOCAL_PAYMENT_EVENTS.clear()
    _LOCAL_PAYMENT_EVENTS.update(_nested_object_map(payload.get("payment_events")))
    _LOCAL_REFUND_CASES.clear()
    _LOCAL_REFUND_CASES.update(_flat_object_map(payload.get("refund_cases")))
    _LOCAL_DISPUTE_CASES.clear()
    _LOCAL_DISPUTE_CASES.update(_flat_object_map(payload.get("dispute_cases")))
    _LOCAL_REVIEW_REPORTS.clear()
    _LOCAL_REVIEW_REPORTS.update(_flat_object_map(payload.get("review_reports")))
    _LOCAL_FINANCE_RECONCILIATION_RUNS.clear()
    _LOCAL_FINANCE_RECONCILIATION_RUNS.update(
        _flat_object_map(payload.get("finance_reconciliation_runs"))
    )
    _LOCAL_MARKETPLACE_AUDIT_EVENTS.clear()
    _LOCAL_MARKETPLACE_AUDIT_EVENTS.update(
        _flat_object_map(payload.get("marketplace_audit_events"))
    )
    _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS.clear()
    _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS.update(
        _flat_object_map(payload.get("marketplace_notification_events"))
    )
    _ensure_local_account_defaults()


def _ensure_local_state_loaded() -> None:
    global _LOCAL_STATE_LOADED, _LOCAL_STATE_PATH

    state_file = _local_state_file()
    with _LOCAL_LOCK:
        if _LOCAL_STATE_LOADED and _LOCAL_STATE_PATH == state_file:
            return
        payload = safe_json_load_file(state_file, {}, expected_type=dict)
        _apply_local_state_payload(payload)
        _LOCAL_STATE_PATH = state_file
        _LOCAL_STATE_LOADED = True


def _persist_local_state() -> None:
    global _LOCAL_STATE_LOADED, _LOCAL_STATE_PATH

    state_file = _local_state_file()
    with _LOCAL_LOCK:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(
            json.dumps(_local_state_payload(), indent=2), encoding="utf-8"
        )
        _LOCAL_STATE_PATH = state_file
        _LOCAL_STATE_LOADED = True


def clear_local_persistence_state() -> None:
    global _LOCAL_STATE_LOADED, _LOCAL_STATE_PATH

    with _LOCAL_LOCK:
        _LOCAL_PROJECTS.clear()
        _LOCAL_CONVERSATIONS.clear()
        _LOCAL_SETTINGS.clear()
        _LOCAL_USER_PROFILES.clear()
        _LOCAL_PROJECT_PROFILES.clear()
        _LOCAL_PERSONALIZATION_CORRECTIONS.clear()
        _LOCAL_PERSONALIZATION_PROPOSALS.clear()
        _LOCAL_PERSONALIZATION_EVENTS.clear()
        _LOCAL_PLUGIN_MARKETPLACE.clear()
        _LOCAL_FORGE_IDENTITIES.clear()
        _LOCAL_MARKETPLACE_USER_PROFILES.clear()
        _LOCAL_ACCOUNT_PLANS.clear()
        _LOCAL_PLAN_BILLING_STATES.clear()
        _LOCAL_QUOTA_POLICIES.clear()
        _LOCAL_UPLOAD_POLICIES.clear()
        _LOCAL_QUOTA_SNAPSHOTS.clear()
        _LOCAL_USAGE_METERING_EVENTS.clear()
        _LOCAL_ABUSE_ENFORCEMENT_STATES.clear()
        _LOCAL_PROJECT_SETTINGS.clear()
        _LOCAL_PROJECT_BUDGET_POLICIES.clear()
        _LOCAL_SCOPED_MEMORY_RECORDS.clear()
        _LOCAL_PROVIDER_USAGE_ESTIMATES.clear()
        _LOCAL_ENTITLEMENTS.clear()
        _LOCAL_SELLER_PROFILES.clear()
        _LOCAL_SELLER_STRIPE_ACCOUNTS.clear()
        _LOCAL_PACKAGE_SUBMISSIONS.clear()
        _LOCAL_MARKETPLACE_ORDERS.clear()
        _LOCAL_MARKETPLACE_REVIEWS.clear()
        _LOCAL_PAYOUT_LEDGER_ENTRIES.clear()
        _LOCAL_PAYMENT_EVENTS.clear()
        _LOCAL_REFUND_CASES.clear()
        _LOCAL_DISPUTE_CASES.clear()
        _LOCAL_REVIEW_REPORTS.clear()
        _LOCAL_FINANCE_RECONCILIATION_RUNS.clear()
        _LOCAL_MARKETPLACE_AUDIT_EVENTS.clear()
        _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS.clear()
        _LOCAL_STATE_LOADED = False
        _LOCAL_STATE_PATH = None


def _supabase_url() -> str:
    return str(
        os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or ""
    ).strip()


def _supabase_service_key() -> str:
    return str(
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SERVICE_KEY")
        or ""
    ).strip()


def _supabase_public_key() -> str:
    return str(
        os.getenv("SUPABASE_ANON_KEY")
        or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        or ""
    ).strip()


def _looks_like_jwt(value: str) -> bool:
    token = str(value).strip()
    if not token:
        return False
    parts = token.split(".")
    return len(parts) >= 2 and all(part.strip() for part in parts[:2])


def _supabase_key() -> str:
    return _supabase_service_key() or _supabase_public_key()


def _is_production_mode() -> bool:
    token = (
        str(
            os.getenv("JULIA_ENV")
            or os.getenv("APP_ENV")
            or os.getenv("ENV")
            or os.getenv("PYTHON_ENV")
            or ""
        )
        .strip()
        .lower()
    )
    return token in {"prod", "production"}


def _persistence_mode() -> str:
    token = str(os.getenv("JULIA_PERSISTENCE_MODE", "")).strip().lower()
    if token in {"memory", "supabase", "auto"}:
        return token
    return "auto"


def _json_object(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return deepcopy(value)
    return {}


def _messages(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [dict(item) for item in value if isinstance(item, dict)]


def _normalize_project(row: Dict[str, Any]) -> Dict[str, Any]:
    state_payload = _json_object(row.get("state"))
    archived_token = str(row.get("archived_at", "")).strip()
    if not archived_token:
        state_archived = state_payload.get("archived_at")
        if isinstance(state_archived, str):
            archived_token = state_archived.strip()
    return {
        "id": str(row.get("id", "")),
        "user_id": str(row.get("user_id", "")),
        "name": str(row.get("name", "")).strip() or "Untitled Project",
        "model_type": str(row.get("model_type", "")).strip() or "chair",
        "parameters": _json_object(row.get("parameters")),
        "state": state_payload,
        "archived_at": archived_token or None,
        "created_at": str(row.get("created_at", "")),
        "updated_at": str(row.get("updated_at", "")),
    }


def _shadow_listing_id(listing_id: str) -> str:
    token = str(listing_id or "").strip()
    return f"shadow-{token}" if token else "shadow-unknown"


def _normalize_conversation(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(row.get("id", "")),
        "user_id": str(row.get("user_id", "")),
        "project_id": str(row.get("project_id", "")),
        "messages": _messages(row.get("messages")),
        "summary": str(row.get("summary", "")),
        "created_at": str(row.get("created_at", "")),
    }


def _normalize_marketplace_item(row: Dict[str, Any]) -> Dict[str, Any]:
    price_raw = row.get("price_cents", 0)
    try:
        price = max(0, int(price_raw or 0))
    except (TypeError, ValueError):
        price = 0
    version_history = row.get("version_history")
    submission = _json_object(row.get("submission"))
    review_summary = _json_object(row.get("review_summary"))
    return {
        "plugin_id": str(row.get("plugin_id", "")).strip(),
        "name": str(row.get("name", "")).strip(),
        "description": str(row.get("description", "")).strip(),
        "version": str(row.get("version", "")).strip(),
        "type": str(row.get("type", "")).strip(),
        "entry": str(row.get("entry", "")).strip(),
        "author": str(row.get("author", "")).strip(),
        "price_cents": price,
        "currency": str(row.get("currency", "usd")).strip().lower() or "usd",
        "download_url": str(row.get("download_url", "")).strip(),
        "uploaded_by": str(row.get("uploaded_by", "")).strip(),
        "uploaded_at": str(row.get("uploaded_at", "")).strip(),
        "signature_sha256": str(row.get("signature_sha256", "")).strip().lower(),
        "compatibility": _json_object(row.get("compatibility")),
        "visibility": str(row.get("visibility", "private")).strip().lower()
        or "private",
        "approval_state": str(row.get("approval_state", "draft")).strip().lower()
        or "draft",
        "seller_user_id": str(row.get("seller_user_id", "")).strip(),
        "seller_display_name": str(row.get("seller_display_name", "")).strip(),
        "finance_state": _json_object(row.get("finance_state"))
        or {"platform_fee_bps": 500},
        "moderation_state": _json_object(row.get("moderation_state"))
        or {"state": "draft"},
        "submission": {
            "id": str(submission.get("id", "")).strip(),
            "status": str(submission.get("status", "draft")).strip().lower() or "draft",
            "appeal_state": str(submission.get("appeal_state", "")).strip().lower(),
            "submitted_at": str(submission.get("submitted_at", "")).strip(),
            "reviewed_at": str(submission.get("reviewed_at", "")).strip(),
            "reason": str(submission.get("reason", "")).strip(),
            "decisions": [
                _json_object(item)
                for item in (
                    submission.get("decisions")
                    if isinstance(submission.get("decisions"), list)
                    else []
                )
            ],
        },
        "version_history": [
            _json_object(item)
            for item in (version_history if isinstance(version_history, list) else [])
        ],
        "review_summary": {
            "count": int(review_summary.get("count", 0) or 0),
            "average_rating": review_summary.get("average_rating"),
        },
    }


def _get_supabase_client() -> Any | None:
    url = _supabase_url()
    if not url:
        return None
    # Prefer service-role key (bypasses RLS), fall back to anon key.
    for key in (_supabase_service_key(), _supabase_public_key()):
        if _looks_like_jwt(key):
            client = get_supabase_client(url, key)
            if client is not None:
                return client
    return None


def _service_role_rest_headers() -> Dict[str, str] | None:
    key = _supabase_service_key()
    url = _supabase_url()
    if not _looks_like_jwt(key) or not url:
        return None
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=representation",
    }


def _service_role_upsert_identity_record(
    payload: Dict[str, Any],
) -> Dict[str, Any] | None:
    headers = _service_role_rest_headers()
    if headers is None:
        return None
    try:
        response = httpx.post(
            f"{_supabase_url().rstrip('/')}/rest/v1/forge_account_identity?on_conflict=user_id",
            json=payload,
            headers=headers,
            timeout=15.0,
        )
        response.raise_for_status()
        raw = response.text
    except httpx.HTTPStatusError as exc:
        raw = exc.response.text if exc.response is not None else ""
        raise RuntimeError(
            f"Failed to persist account identity via service-role REST: {raw or exc}"
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(
            f"Failed to persist account identity via service-role REST: {exc}"
        ) from exc
    if not raw:
        return deepcopy(payload)
    try:
        rows = json.loads(raw)
    except Exception:
        return deepcopy(payload)
    if isinstance(rows, list) and rows:
        row = rows[0]
        if isinstance(row, dict):
            return _identity_payload(row)
    return deepcopy(payload)


class PersistenceService:
    def __init__(self) -> None:
        mode = _persistence_mode()
        client = _get_supabase_client()

        if mode == "memory":
            client = None
        elif mode == "supabase" and client is None:
            raise RuntimeError(
                "JULIA_PERSISTENCE_MODE=supabase requires SUPABASE_URL and key configuration."
            )

        if _is_production_mode() and client is None:
            raise RuntimeError(
                "Supabase persistence is required in production. Configure SUPABASE_URL and keys."
            )

        self.mode = mode
        self._client = client
        if self._client is None:
            _ensure_local_state_loaded()
            _ensure_local_account_defaults()

    @property
    def using_supabase(self) -> bool:
        return self._client is not None

    def list_projects(
        self, user_id: str, include_archived: bool = False
    ) -> List[Dict[str, Any]]:
        def filter_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            normalized = [_normalize_project(row) for row in rows]
            if include_archived:
                return normalized
            return [row for row in normalized if not row.get("archived_at")]

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PROJECTS.get(user_id, {}).values())
                rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
                return [deepcopy(row) for row in filter_rows(rows)]

        try:
            response = (
                self._client.table("projects")
                .select("*")
                .eq("user_id", user_id)
                .order("updated_at", desc=True)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to list projects: {exc}") from exc

        rows = response.data or []
        return filter_rows(rows)

    def create_project(
        self,
        user_id: str,
        name: str,
        model_type: str,
        parameters: Dict[str, Any],
        state: Dict[str, Any],
    ) -> Dict[str, Any]:
        title = str(name).strip() or "Untitled Project"
        model = str(model_type).strip().lower() or "chair"
        payload = {
            "user_id": user_id,
            "name": title,
            "model_type": model,
            "parameters": _json_object(parameters),
            "state": _json_object(state),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                now = _utc_now()
                row = {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "name": title,
                    "model_type": model,
                    "parameters": payload["parameters"],
                    "state": payload["state"],
                    "created_at": now,
                    "updated_at": now,
                }
                _LOCAL_PROJECTS.setdefault(user_id, {})[row["id"]] = row
                _persist_local_state()
                return deepcopy(_normalize_project(row))

        try:
            response = self._client.table("projects").insert(payload).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to create project: {exc}") from exc

        rows = response.data or []
        if not rows:
            raise RuntimeError("Supabase did not return created project.")
        return _normalize_project(rows[0])

    def get_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECTS.get(user_id, {}).get(token)
                if row is None:
                    raise KeyError(f"Unknown project '{token}'")
                return deepcopy(_normalize_project(row))

        try:
            response = (
                self._client.table("projects")
                .select("*")
                .eq("id", token)
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch project: {exc}") from exc

        rows = response.data or []
        if not rows:
            raise KeyError(f"Unknown project '{token}'")
        return _normalize_project(rows[0])

    def find_project_owner(self, project_id: str) -> str | None:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                for user_id, projects in _LOCAL_PROJECTS.items():
                    if token in projects:
                        owner_id = str(user_id).strip()
                        return owner_id or None
                return None

        try:
            response = (
                self._client.table("projects")
                .select("user_id")
                .eq("id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to resolve project owner: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        owner_id = str(rows[0].get("user_id", "")).strip()
        return owner_id or None

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")
        if not isinstance(changes, dict) or not changes:
            return self.get_project(user_id, token)

        existing = self.get_project(user_id, token)

        payload: Dict[str, Any] = {}
        if "name" in changes:
            payload["name"] = str(changes.get("name", "")).strip() or "Untitled Project"
        if "model_type" in changes:
            payload["model_type"] = str(changes.get("model_type", "")).strip().lower()
        if "parameters" in changes:
            payload["parameters"] = _json_object(changes.get("parameters"))
        state_payload = _json_object(existing.get("state"))
        if "state" in changes:
            state_payload = _json_object(changes.get("state"))
        if "archived_at" in changes:
            archived_value = changes.get("archived_at")
            archived_token = (
                str(archived_value).strip() if isinstance(archived_value, str) else ""
            )
            if archived_token:
                state_payload["archived_at"] = archived_token
            else:
                state_payload.pop("archived_at", None)
        if "state" in changes or "archived_at" in changes:
            payload["state"] = state_payload
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECTS.get(user_id, {}).get(token)
                if row is None:
                    raise KeyError(f"Unknown project '{token}'")
                row.update(payload)
                _persist_local_state()
                return deepcopy(_normalize_project(row))

        try:
            response = (
                self._client.table("projects")
                .update(payload)
                .eq("id", token)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to update project: {exc}") from exc

        rows = response.data or []
        if rows:
            return _normalize_project(rows[0])
        return self.get_project(user_id, token)

    def delete_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        existing = self.get_project(user_id, project_id)
        token = existing["id"]

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECTS.get(user_id, {}).pop(token, None)
                conversations = _LOCAL_CONVERSATIONS.get(user_id, {})
                stale = [
                    convo_id
                    for convo_id, row in conversations.items()
                    if str(row.get("project_id")) == token
                ]
                for convo_id in stale:
                    conversations.pop(convo_id, None)
                _persist_local_state()
            return {"project_id": token, "deleted": True}

        try:
            (
                self._client.table("projects")
                .delete()
                .eq("id", token)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to delete project: {exc}") from exc
        return {"project_id": token, "deleted": True}

    def list_conversations(
        self,
        user_id: str,
        project_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        token = str(project_id).strip() if isinstance(project_id, str) else ""

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_CONVERSATIONS.get(user_id, {}).values())
                if token:
                    rows = [row for row in rows if str(row.get("project_id")) == token]
                rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
                return [deepcopy(_normalize_conversation(row)) for row in rows]

        query = self._client.table("conversations").select("*").eq("user_id", user_id)
        if token:
            query = query.eq("project_id", token)
        try:
            response = query.order("created_at", desc=True).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to list conversations: {exc}") from exc
        rows = response.data or []
        return [_normalize_conversation(row) for row in rows]

    def create_conversation(
        self,
        user_id: str,
        project_id: str,
        messages: List[Dict[str, Any]] | None = None,
        summary: str = "",
    ) -> Dict[str, Any]:
        project = self.get_project(user_id, project_id)
        payload = {
            "user_id": user_id,
            "project_id": project["id"],
            "messages": _messages(messages),
            "summary": str(summary),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "project_id": project["id"],
                    "messages": payload["messages"],
                    "summary": payload["summary"],
                    "created_at": _utc_now(),
                }
                _LOCAL_CONVERSATIONS.setdefault(user_id, {})[row["id"]] = row
                _persist_local_state()
                return deepcopy(_normalize_conversation(row))

        try:
            response = self._client.table("conversations").insert(payload).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to create conversation: {exc}") from exc
        rows = response.data or []
        if not rows:
            raise RuntimeError("Supabase did not return created conversation.")
        return _normalize_conversation(rows[0])

    def get_conversation(self, user_id: str, conversation_id: str) -> Dict[str, Any]:
        token = str(conversation_id).strip()
        if not token:
            raise ValueError("conversation_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_CONVERSATIONS.get(user_id, {}).get(token)
                if row is None:
                    raise KeyError(f"Unknown conversation '{token}'")
                return deepcopy(_normalize_conversation(row))

        try:
            response = (
                self._client.table("conversations")
                .select("*")
                .eq("id", token)
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch conversation: {exc}") from exc
        rows = response.data or []
        if not rows:
            raise KeyError(f"Unknown conversation '{token}'")
        return _normalize_conversation(rows[0])

    def append_conversation_messages(
        self,
        user_id: str,
        conversation_id: str,
        messages: List[Dict[str, Any]],
        summary: str | None = None,
    ) -> Dict[str, Any]:
        current = self.get_conversation(user_id, conversation_id)
        merged_messages = current["messages"] + _messages(messages)
        payload: Dict[str, Any] = {"messages": merged_messages}
        if summary is not None:
            payload["summary"] = str(summary)

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_CONVERSATIONS.get(user_id, {}).get(current["id"])
                if row is None:
                    raise KeyError(f"Unknown conversation '{conversation_id}'")
                row.update(payload)
                _persist_local_state()
                return deepcopy(_normalize_conversation(row))

        try:
            response = (
                self._client.table("conversations")
                .update(payload)
                .eq("id", current["id"])
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to update conversation: {exc}") from exc
        rows = response.data or []
        if rows:
            return _normalize_conversation(rows[0])
        return self.get_conversation(user_id, current["id"])

    def get_user_settings(self, user_id: str) -> Dict[str, Any] | None:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                payload = _LOCAL_SETTINGS.get(token)
                return deepcopy(payload) if isinstance(payload, dict) else None

        try:
            response = (
                self._client.table("user_settings")
                .select("settings")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch user settings: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        return _json_object(rows[0].get("settings"))

    def set_user_settings(
        self, user_id: str, settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        payload = _json_object(settings)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_SETTINGS[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("user_settings")
                .upsert({"user_id": token, "settings": payload}, on_conflict="user_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save user settings: {exc}") from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0].get("settings"))
        return payload

    def get_user_profile(self, user_id: str) -> Dict[str, Any] | None:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                payload = _LOCAL_USER_PROFILES.get(token)
                return deepcopy(payload) if isinstance(payload, dict) else None

        try:
            response = (
                self._client.table("user_personalization_profiles")
                .select("profile")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "user_personalization_profiles"):
                with _LOCAL_LOCK:
                    payload = _LOCAL_USER_PROFILES.get(token)
                    return deepcopy(payload) if isinstance(payload, dict) else None
            raise RuntimeError(f"Failed to fetch user profile: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        return _json_object(rows[0].get("profile"))

    def set_user_profile(self, user_id: str, profile: Dict[str, Any]) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        payload = _json_object(profile)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_USER_PROFILES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("user_personalization_profiles")
                .upsert(
                    {"user_id": token, "profile": payload},
                    on_conflict="user_id",
                )
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "user_personalization_profiles"):
                with _LOCAL_LOCK:
                    _LOCAL_USER_PROFILES[token] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(f"Failed to save user profile: {exc}") from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0].get("profile"))
        return payload

    def delete_user_profile(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_USER_PROFILES.pop(token, None)
                _persist_local_state()
            return {"user_id": token, "deleted": True}

        try:
            (
                self._client.table("user_personalization_profiles")
                .delete()
                .eq("user_id", token)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "user_personalization_profiles"):
                with _LOCAL_LOCK:
                    _LOCAL_USER_PROFILES.pop(token, None)
                    _persist_local_state()
                return {"user_id": token, "deleted": True}
            raise RuntimeError(f"Failed to delete user profile: {exc}") from exc
        return {"user_id": token, "deleted": True}

    def get_project_profile(
        self, user_id: str, project_id: str
    ) -> Dict[str, Any] | None:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not project_token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                payload = _LOCAL_PROJECT_PROFILES.get(user_token, {}).get(project_token)
                return deepcopy(payload) if isinstance(payload, dict) else None

        try:
            response = (
                self._client.table("project_personalization_profiles")
                .select("profile")
                .eq("user_id", user_token)
                .eq("project_id", project_token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(
                exc, "project_personalization_profiles"
            ):
                with _LOCAL_LOCK:
                    payload = _LOCAL_PROJECT_PROFILES.get(user_token, {}).get(
                        project_token
                    )
                    return deepcopy(payload) if isinstance(payload, dict) else None
            raise RuntimeError(f"Failed to fetch project profile: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        return _json_object(rows[0].get("profile"))

    def set_project_profile(
        self,
        user_id: str,
        project_id: str,
        profile: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not project_token:
            raise ValueError("project_id is required.")
        payload = _json_object(profile)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECT_PROFILES.setdefault(user_token, {})[project_token] = (
                    payload
                )
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("project_personalization_profiles")
                .upsert(
                    {
                        "user_id": user_token,
                        "project_id": project_token,
                        "profile": payload,
                    },
                    on_conflict="user_id,project_id",
                )
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(
                exc, "project_personalization_profiles"
            ):
                with _LOCAL_LOCK:
                    _LOCAL_PROJECT_PROFILES.setdefault(user_token, {})[
                        project_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(f"Failed to save project profile: {exc}") from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0].get("profile"))
        return payload

    def delete_project_profile(self, user_id: str, project_id: str) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not project_token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_PROJECT_PROFILES.get(user_token, {})
                bucket.pop(project_token, None)
                _persist_local_state()
            return {
                "user_id": user_token,
                "project_id": project_token,
                "deleted": True,
            }

        try:
            (
                self._client.table("project_personalization_profiles")
                .delete()
                .eq("user_id", user_token)
                .eq("project_id", project_token)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(
                exc, "project_personalization_profiles"
            ):
                with _LOCAL_LOCK:
                    bucket = _LOCAL_PROJECT_PROFILES.get(user_token, {})
                    bucket.pop(project_token, None)
                    _persist_local_state()
                return {
                    "user_id": user_token,
                    "project_id": project_token,
                    "deleted": True,
                }
            raise RuntimeError(f"Failed to delete project profile: {exc}") from exc
        return {
            "user_id": user_token,
            "project_id": project_token,
            "deleted": True,
        }

    def list_personalization_proposals(self, user_id: str) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PERSONALIZATION_PROPOSALS.get(token, {}).values())
                return [deepcopy(_json_object(row)) for row in rows]

        try:
            response = (
                self._client.table("personalization_proposals")
                .select("*")
                .eq("user_id", token)
                .order("created_at", desc=True)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_proposals"):
                with _LOCAL_LOCK:
                    rows = list(
                        _LOCAL_PERSONALIZATION_PROPOSALS.get(token, {}).values()
                    )
                    return [deepcopy(_json_object(row)) for row in rows]
            raise RuntimeError(
                f"Failed to list personalization proposals: {exc}"
            ) from exc

        rows = response.data or []
        return [_json_object(row) for row in rows]

    def save_personalization_proposal(
        self,
        user_id: str,
        proposal: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        payload = _json_object(proposal)
        proposal_token = str(payload.get("proposal_id", "")).strip()
        if not proposal_token:
            raise ValueError("proposal_id is required.")

        payload["user_id"] = user_token

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PERSONALIZATION_PROPOSALS.setdefault(user_token, {})[
                    proposal_token
                ] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("personalization_proposals")
                .upsert(payload, on_conflict="proposal_id")
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_proposals"):
                with _LOCAL_LOCK:
                    _LOCAL_PERSONALIZATION_PROPOSALS.setdefault(user_token, {})[
                        proposal_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(
                f"Failed to save personalization proposal: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload

    def delete_personalization_proposal(
        self,
        user_id: str,
        proposal_id: str,
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        proposal_token = str(proposal_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not proposal_token:
            raise ValueError("proposal_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_PERSONALIZATION_PROPOSALS.get(user_token, {})
                bucket.pop(proposal_token, None)
                _persist_local_state()
            return {"proposal_id": proposal_token, "deleted": True}

        try:
            (
                self._client.table("personalization_proposals")
                .delete()
                .eq("user_id", user_token)
                .eq("proposal_id", proposal_token)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_proposals"):
                with _LOCAL_LOCK:
                    bucket = _LOCAL_PERSONALIZATION_PROPOSALS.get(user_token, {})
                    bucket.pop(proposal_token, None)
                    _persist_local_state()
                return {"proposal_id": proposal_token, "deleted": True}
            raise RuntimeError(
                f"Failed to delete personalization proposal: {exc}"
            ) from exc
        return {"proposal_id": proposal_token, "deleted": True}

    def list_personalization_corrections(self, user_id: str) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PERSONALIZATION_CORRECTIONS.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("timestamp", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows]

        try:
            response = (
                self._client.table("personalization_corrections")
                .select("*")
                .eq("user_id", token)
                .order("timestamp", desc=True)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_corrections"):
                with _LOCAL_LOCK:
                    rows = list(
                        _LOCAL_PERSONALIZATION_CORRECTIONS.get(token, {}).values()
                    )
                rows.sort(key=lambda row: str(row.get("timestamp", "")), reverse=True)
                return [deepcopy(_json_object(row)) for row in rows]
            raise RuntimeError(
                f"Failed to list personalization corrections: {exc}"
            ) from exc

        rows = response.data or []
        return [_json_object(row) for row in rows]

    def save_personalization_correction(
        self,
        user_id: str,
        correction: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        payload = _json_object(correction)
        correction_token = str(payload.get("correction_id", "")).strip()
        if not correction_token:
            raise ValueError("correction_id is required.")

        payload["user_id"] = user_token

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PERSONALIZATION_CORRECTIONS.setdefault(user_token, {})[
                    correction_token
                ] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("personalization_corrections")
                .upsert(payload, on_conflict="correction_id")
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_corrections"):
                with _LOCAL_LOCK:
                    _LOCAL_PERSONALIZATION_CORRECTIONS.setdefault(user_token, {})[
                        correction_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(
                f"Failed to save personalization correction: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload

    def list_personalization_events(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        count = max(1, int(limit or 50))

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PERSONALIZATION_EVENTS.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows[:count]]

        try:
            response = (
                self._client.table("personalization_learning_events")
                .select("*")
                .eq("user_id", token)
                .order("created_at", desc=True)
                .limit(count)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_learning_events"):
                with _LOCAL_LOCK:
                    rows = list(_LOCAL_PERSONALIZATION_EVENTS.get(token, {}).values())
                rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
                return [deepcopy(_json_object(row)) for row in rows[:count]]
            raise RuntimeError(
                f"Failed to list personalization learning events: {exc}"
            ) from exc

        rows = response.data or []
        return [_json_object(row) for row in rows]

    def save_personalization_event(
        self,
        user_id: str,
        event: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        payload = _json_object(event)
        event_token = str(payload.get("event_id", "")).strip()
        if not event_token:
            raise ValueError("event_id is required.")

        payload["user_id"] = user_token

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PERSONALIZATION_EVENTS.setdefault(user_token, {})[
                    event_token
                ] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("personalization_learning_events")
                .upsert(payload, on_conflict="event_id")
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_learning_events"):
                with _LOCAL_LOCK:
                    _LOCAL_PERSONALIZATION_EVENTS.setdefault(user_token, {})[
                        event_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(
                f"Failed to save personalization learning event: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload

    def list_plugin_marketplace(self) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PLUGIN_MARKETPLACE.values())
                return [deepcopy(_normalize_marketplace_item(row)) for row in rows]

        try:
            response = self._client.table("plugin_marketplace").select("*").execute()
        except Exception as exc:
            raise RuntimeError(
                f"Failed to list plugin marketplace metadata: {exc}"
            ) from exc

        rows = response.data or []
        return [_normalize_marketplace_item(row) for row in rows]

    def get_plugin_marketplace_item(self, plugin_id: str) -> Dict[str, Any]:
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PLUGIN_MARKETPLACE.get(token)
                if isinstance(row, dict):
                    return deepcopy(_normalize_marketplace_item(row))
                return _normalize_marketplace_item({"plugin_id": token})

        try:
            response = (
                self._client.table("plugin_marketplace")
                .select("*")
                .eq("plugin_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to fetch plugin marketplace metadata: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _normalize_marketplace_item(rows[0])
        return _normalize_marketplace_item({"plugin_id": token})

    def upsert_plugin_marketplace_item(
        self, plugin_id: str, metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        payload = _normalize_marketplace_item(
            {"plugin_id": token, **(metadata if isinstance(metadata, dict) else {})}
        )

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PLUGIN_MARKETPLACE[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("plugin_marketplace")
                .upsert(payload, on_conflict="plugin_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to upsert plugin marketplace metadata: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _normalize_marketplace_item(rows[0])
        return payload

    def _identity_record(self, user_id: str) -> Dict[str, Any] | None:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_FORGE_IDENTITIES.get(token)
                return (
                    deepcopy(_identity_payload(row)) if isinstance(row, dict) else None
                )

        try:
            response = (
                self._client.table("forge_account_identity")
                .select("*")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch account identity: {exc}") from exc
        rows = response.data or []
        return _identity_payload(rows[0]) if rows else None

    def _identity_by_username(self, username: str) -> Dict[str, Any] | None:
        token = _normalize_username(username)
        if self._client is None:
            with _LOCAL_LOCK:
                for row in _LOCAL_FORGE_IDENTITIES.values():
                    if str(row.get("username_normalized", "")).strip() == token:
                        return deepcopy(_identity_payload(row))
            return None

        try:
            response = (
                self._client.table("forge_account_identity")
                .select("*")
                .eq("username_normalized", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to look up username '{token}': {exc}") from exc
        rows = response.data or []
        return _identity_payload(rows[0]) if rows else None

    def _identity_by_forge_name(self, forge_name: str) -> Dict[str, Any] | None:
        token = _normalize_forge_name_key(forge_name)
        if self._client is None:
            with _LOCAL_LOCK:
                for row in _LOCAL_FORGE_IDENTITIES.values():
                    if str(row.get("forge_name_normalized", "")).strip() == token:
                        return deepcopy(_identity_payload(row))
            return None

        try:
            response = (
                self._client.table("forge_account_identity")
                .select("*")
                .eq("forge_name_normalized", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to look up forge name '{token}': {exc}"
            ) from exc
        rows = response.data or []
        return _identity_payload(rows[0]) if rows else None

    def _identity_by_member_number(self, member_number: int) -> Dict[str, Any] | None:
        target = int(member_number)
        for row in self._all_identity_records():
            if int(row.get("member_number", -1) or -1) == target:
                return deepcopy(_identity_payload(row))
        return None

    def _all_identity_records(self) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                return [
                    deepcopy(_identity_payload(row))
                    for row in _LOCAL_FORGE_IDENTITIES.values()
                ]

        try:
            response = (
                self._client.table("forge_account_identity").select("*").execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to list account identities: {exc}") from exc
        rows = response.data or []
        return [_identity_payload(row) for row in rows]

    def _persist_identity_record(self, row: Dict[str, Any]) -> Dict[str, Any]:
        token = str(row.get("user_id", "")).strip()
        if not token:
            raise ValueError("user_id is required.")
        payload = _identity_storage_payload(row)
        payload["user_id"] = token
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                if (
                    "created_at" not in payload
                    or not str(payload.get("created_at", "")).strip()
                ):
                    payload["created_at"] = _utc_now()
                _LOCAL_FORGE_IDENTITIES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("forge_account_identity")
                .upsert(payload, on_conflict="user_id")
                .execute()
            )
        except Exception as exc:
            if "row-level security policy" not in str(exc).lower():
                raise RuntimeError(
                    f"Failed to persist account identity: {exc}"
                ) from exc
            fallback = _service_role_upsert_identity_record(payload)
            if fallback is None:
                raise RuntimeError(
                    f"Failed to persist account identity: {exc}"
                ) from exc
            return fallback
        rows = response.data or []
        return _identity_payload(rows[0]) if rows else payload

    def _serialize_identity(self, row: Dict[str, Any]) -> Dict[str, Any]:
        payload = _identity_payload(row)
        username = str(payload.get("username", "")).strip()
        forge_name = str(payload.get("forge_name", "")).strip()
        member_number = int(payload.get("member_number", 0) or 0)
        last_changed = _parse_datetime(payload.get("username_last_changed_at"))
        can_change_at = (
            last_changed + timedelta(days=FORGE_USERNAME_CHANGE_COOLDOWN_DAYS)
            if last_changed is not None
            else None
        )
        payload["product_name"] = FORGE_PRODUCT_NAME
        payload["card_title"] = (
            format_card_title(forge_name or username)
            if forge_name or username
            else FORGE_PRODUCT_NAME
        )
        payload["member_number"] = member_number
        payload["member_label"] = str(member_number)
        payload["username_change_cooldown_days"] = FORGE_USERNAME_CHANGE_COOLDOWN_DAYS
        payload["username_can_change_at"] = (
            can_change_at.replace(microsecond=0).isoformat()
            if can_change_at is not None
            else None
        )
        payload["forge_name"] = forge_name
        raw_forge_name_set_at = payload.get("forge_name_set_at")
        payload["forge_name_set_at"] = (
            str(raw_forge_name_set_at).strip()
            if raw_forge_name_set_at not in (None, "")
            else None
        )
        payload["needs_forge_name"] = not bool(forge_name)
        return payload

    def _next_available_member_number(self) -> int:
        taken = {
            int(row.get("member_number", -1))
            for row in self._all_identity_records()
            if str(row.get("member_number", "")).strip()
        }
        candidate = 0
        while candidate in taken:
            candidate += 1
        return candidate

    def _allocate_username(
        self,
        user_id: str,
        email: str,
        display_name: str,
        requested: str | None = None,
    ) -> str:
        candidates = (
            [_normalize_username(requested)]
            if isinstance(requested, str) and requested.strip()
            else _suggest_username_candidates(email, display_name)
        )
        for base in candidates:
            for suffix in range(0, 1000):
                candidate = base if suffix == 0 else f"{base}-{suffix + 1}"
                candidate = candidate[:32].rstrip("-")
                if not candidate:
                    continue
                existing = self._identity_by_username(candidate)
                if (
                    existing is not None
                    and str(existing.get("user_id", "")).strip() != str(user_id).strip()
                ):
                    continue
                return candidate
        raise RuntimeError("Unable to allocate a unique username.")

    def assert_signup_username_available(
        self,
        username: str,
        *,
        email: str = "",
    ) -> str:
        desired = _normalize_username(username)
        existing = self._identity_by_username(desired)
        if existing is not None:
            raise ValueError("Username is already taken.")
        return desired

    def ensure_account_identity(
        self,
        user_id: str,
        *,
        email: str = "",
        display_name: str = "",
        requested_username: str | None = None,
        auth_provider: str | None = None,
        roles: List[str] | None = None,
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        email_token = str(email).strip().lower()
        display_token = str(display_name).strip()
        role_list = _normalize_roles(list(roles or []))
        existing = self._identity_record(token)
        now = _utc_now()

        if existing is None:
            username = self._allocate_username(
                token,
                email_token,
                display_token,
                requested=requested_username,
            )
            member_number = self._next_available_member_number()
            payload = {
                "user_id": token,
                "email": email_token,
                "username": username,
                "username_normalized": username,
                "display_name": display_token,
                "member_number": member_number,
                "forge_name": "",
                "forge_name_normalized": "",
                "forge_name_set_at": None,
                "roles": role_list,
                "auth_provider_hints": _string_list(
                    [auth_provider] if auth_provider else []
                ),
                "username_last_changed_at": None,
                "created_at": now,
                "updated_at": now,
            }
        else:
            payload = dict(existing)
            if email_token:
                payload["email"] = email_token
            if display_token and not str(payload.get("display_name", "")).strip():
                payload["display_name"] = display_token
            provider_hints = _string_list(payload.get("auth_provider_hints"))
            if auth_provider and auth_provider not in provider_hints:
                provider_hints.append(auth_provider)
            payload["auth_provider_hints"] = provider_hints

        merged_roles = set(_normalize_roles(payload.get("roles")))
        merged_roles.update(role_list)
        if email_token == FORGE_ADMIN_EMAIL:
            merged_roles.add("admin")
        payload["roles"] = _normalize_roles(list(merged_roles))
        persisted = self._persist_identity_record(payload)
        return self._serialize_identity(persisted)

    def get_account_identity(
        self,
        user_id: str,
        *,
        email: str = "",
        display_name: str = "",
    ) -> Dict[str, Any]:
        return self.ensure_account_identity(
            user_id,
            email=email,
            display_name=display_name,
        )

    def update_account_identity(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        current = self.ensure_account_identity(user_id)
        payload = dict(current)
        now = datetime.now(timezone.utc)

        if "display_name" in changes:
            payload["display_name"] = str(changes.get("display_name", "")).strip()

        if "roles" in changes:
            payload["roles"] = _normalize_roles(changes.get("roles"))

        if "auth_provider_hints" in changes:
            payload["auth_provider_hints"] = _string_list(
                changes.get("auth_provider_hints")
            )

        if "username" in changes:
            desired = _normalize_username(changes.get("username"))
            if desired != str(current.get("username", "")).strip():
                existing = self._identity_by_username(desired)
                if (
                    existing is not None
                    and str(existing.get("user_id", "")).strip() != str(user_id).strip()
                ):
                    raise ValueError("Username is already taken.")
                last_changed = _parse_datetime(current.get("username_last_changed_at"))
                if last_changed is not None:
                    can_change_at = last_changed + timedelta(
                        days=FORGE_USERNAME_CHANGE_COOLDOWN_DAYS
                    )
                    if now < can_change_at:
                        raise PermissionError(
                            "Username can only be changed once every 30 days."
                        )
                payload["username"] = desired
                payload["username_normalized"] = desired
                payload["username_last_changed_at"] = _utc_now()

        persisted = self._persist_identity_record(payload)
        return self._serialize_identity(persisted)

    def set_forge_name(
        self,
        user_id: str,
        forge_name: str,
    ) -> Dict[str, Any]:
        current = self.ensure_account_identity(user_id)
        existing_name = str(current.get("forge_name", "")).strip()
        display = _normalize_forge_name_display(forge_name)
        normalized = _normalize_forge_name_key(display)

        if existing_name:
            if existing_name.lower() == display.lower():
                return current
            raise PermissionError("Forge name cannot be changed once it is set.")

        existing = self._identity_by_forge_name(normalized)
        if (
            existing is not None
            and str(existing.get("user_id", "")).strip() != str(user_id).strip()
        ):
            raise ValueError("Forge name is already taken.")

        payload = dict(current)
        payload["forge_name"] = display
        payload["forge_name_normalized"] = normalized
        payload["forge_name_set_at"] = _utc_now()
        persisted = self._persist_identity_record(payload)
        return self._serialize_identity(persisted)

    def get_account_plan(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        default_payload = {
            "user_id": token,
            "plan_tier": "free",
            "billing_cycle": "monthly",
            "quota_overrides": {},
            "upload_policy_overrides": {},
            "started_at": _utc_now(),
            "trial_ends_at": None,
            "stripe_customer_id": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_ACCOUNT_PLANS.get(token)
                if not isinstance(row, dict):
                    _LOCAL_ACCOUNT_PLANS[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_ACCOUNT_PLANS[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("account_plan")
                .select("*")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch account plan: {exc}") from exc
        rows = response.data or []
        if not rows:
            try:
                response = (
                    self._client.table("account_plan")
                    .upsert(
                        _account_plan_storage_payload(default_payload),
                        on_conflict="user_id",
                    )
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to initialize account plan: {exc}") from exc
            rows = response.data or []
            payload = _json_object(rows[0]) if rows else deepcopy(default_payload)
            payload.setdefault("quota_overrides", {})
            payload.setdefault("upload_policy_overrides", {})
            return payload
        payload = _json_object(rows[0])
        payload.setdefault("quota_overrides", {})
        payload.setdefault("upload_policy_overrides", {})
        return payload

    def upsert_account_plan(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = {**self.get_account_plan(token), **_json_object(changes)}
        storage_payload = _account_plan_storage_payload(payload)
        payload["user_id"] = token
        payload["plan_tier"] = (
            str(payload.get("plan_tier", "free")).strip().lower() or "free"
        )
        payload["quota_overrides"] = _json_object(payload.get("quota_overrides"))
        payload["upload_policy_overrides"] = _json_object(
            payload.get("upload_policy_overrides")
        )
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_ACCOUNT_PLANS[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("account_plan")
                .upsert(
                    {
                        **storage_payload,
                        "user_id": token,
                        "plan_tier": payload["plan_tier"],
                        "billing_cycle": str(payload.get("billing_cycle", "monthly"))
                        .strip()
                        .lower()
                        or "monthly",
                        "updated_at": payload["updated_at"],
                    },
                    on_conflict="user_id",
                )
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save account plan: {exc}") from exc
        rows = response.data or []
        persisted = _json_object(rows[0]) if rows else {}
        persisted.setdefault("user_id", token)
        persisted.setdefault("plan_tier", payload["plan_tier"])
        persisted.setdefault(
            "billing_cycle",
            str(payload.get("billing_cycle", "monthly")).strip().lower() or "monthly",
        )
        persisted.setdefault("started_at", payload.get("started_at"))
        persisted.setdefault("trial_ends_at", payload.get("trial_ends_at"))
        persisted.setdefault(
            "stripe_customer_id", payload.get("stripe_customer_id", "")
        )
        persisted.setdefault("created_at", payload.get("created_at"))
        persisted.setdefault("updated_at", payload["updated_at"])
        persisted["quota_overrides"] = payload["quota_overrides"]
        persisted["upload_policy_overrides"] = payload["upload_policy_overrides"]
        return persisted

    def get_plan_billing_state(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        default_payload = {
            "user_id": token,
            "stripe_customer_id": "",
            "stripe_subscription_id": "",
            "payment_method_last4": "",
            "payment_method_brand": "",
            "last_charge_at": None,
            "next_renewal_at": None,
            "status": "inactive",
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PLAN_BILLING_STATES.get(token)
                if not isinstance(row, dict):
                    _LOCAL_PLAN_BILLING_STATES[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_PLAN_BILLING_STATES[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("plan_billing_state")
                .select("*")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch billing state: {exc}") from exc
        rows = response.data or []
        if not rows:
            return self.upsert_plan_billing_state(token, {})
        return _json_object(rows[0])

    def upsert_plan_billing_state(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = {**self.get_plan_billing_state(token), **_json_object(changes)}
        payload["user_id"] = token
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PLAN_BILLING_STATES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("plan_billing_state")
                .upsert(payload, on_conflict="user_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save billing state: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def get_quota_policy(self, plan_tier: str) -> Dict[str, Any]:
        token = str(plan_tier).strip().lower() or "free"
        _ensure_local_account_defaults()
        defaults = _default_quota_policies()
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_QUOTA_POLICIES.get(token)
                if isinstance(row, dict):
                    return deepcopy(row)
            return deepcopy(defaults.get(token, defaults["free"]))

        try:
            response = (
                self._client.table("quota_policy")
                .select("*")
                .eq("plan_tier", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch quota policy: {exc}") from exc
        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return deepcopy(defaults.get(token, defaults["free"]))

    def get_upload_policy(self, plan_tier: str) -> Dict[str, Any]:
        token = str(plan_tier).strip().lower() or "free"
        _ensure_local_account_defaults()
        defaults = _default_upload_policies()
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_UPLOAD_POLICIES.get(token)
                if isinstance(row, dict):
                    return deepcopy(row)
            return deepcopy(defaults.get(token, defaults["free"]))

        try:
            response = (
                self._client.table("upload_policy")
                .select("*")
                .eq("plan_tier", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch upload policy: {exc}") from exc
        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return deepcopy(defaults.get(token, defaults["free"]))

    def get_quota_snapshot(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        default_payload = {
            "user_id": token,
            "storage_used_bytes": 0,
            "active_project_count": 0,
            "daily_upload_bytes": 0,
            "daily_upload_reset_at": _utc_now(),
            "computed_at": _utc_now(),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_QUOTA_SNAPSHOTS.get(token)
                if not isinstance(row, dict):
                    _LOCAL_QUOTA_SNAPSHOTS[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_QUOTA_SNAPSHOTS[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("quota_snapshot")
                .select("*")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch quota snapshot: {exc}") from exc
        rows = response.data or []
        if not rows:
            try:
                response = (
                    self._client.table("quota_snapshot")
                    .upsert(
                        _quota_snapshot_storage_payload(default_payload),
                        on_conflict="user_id",
                    )
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to initialize quota snapshot: {exc}"
                ) from exc
            rows = response.data or []
            return _json_object(rows[0]) if rows else deepcopy(default_payload)
        return _json_object(rows[0])

    def upsert_quota_snapshot(
        self, user_id: str, changes: Dict[str, Any]
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = {**self.get_quota_snapshot(token), **_json_object(changes)}
        payload["user_id"] = token
        payload["computed_at"] = _utc_now()
        storage_payload = _quota_snapshot_storage_payload(payload)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_QUOTA_SNAPSHOTS[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("quota_snapshot")
                .upsert(storage_payload, on_conflict="user_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save quota snapshot: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def list_usage_metering_events(
        self,
        user_id: str,
        *,
        limit: int = 50,
        resource_type: str | None = None,
    ) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        count = max(1, int(limit or 50))
        resource_token = str(resource_type or "").strip().lower()

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_USAGE_METERING_EVENTS.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            if resource_token:
                rows = [
                    row
                    for row in rows
                    if str(row.get("resource_type", "")).strip().lower()
                    == resource_token
                ]
            return [deepcopy(_json_object(row)) for row in rows[:count]]

        query = (
            self._client.table("usage_metering_event").select("*").eq("user_id", token)
        )
        if resource_token:
            query = query.eq("resource_type", resource_token)
        try:
            response = query.order("created_at", desc=True).limit(count).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to list usage events: {exc}") from exc
        return [_json_object(row) for row in (response.data or [])]

    def append_usage_metering_event(
        self,
        user_id: str,
        event: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = _json_object(event)
        payload["id"] = str(payload.get("id") or uuid.uuid4())
        payload["user_id"] = token
        payload["created_at"] = str(payload.get("created_at") or _utc_now())

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_USAGE_METERING_EVENTS.setdefault(token, {})[payload["id"]] = (
                    payload
                )
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("usage_metering_event").insert(payload).execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to append usage event: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def get_abuse_enforcement_state(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        default_payload = {
            "user_id": token,
            "state": "normal",
            "reason": "",
            "enforced_at": None,
            "review_by": "",
            "escalation_history": [],
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_ABUSE_ENFORCEMENT_STATES.get(token)
                if not isinstance(row, dict):
                    _LOCAL_ABUSE_ENFORCEMENT_STATES[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_ABUSE_ENFORCEMENT_STATES[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("abuse_enforcement_state")
                .select("*")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch abuse state: {exc}") from exc
        rows = response.data or []
        if not rows:
            try:
                response = (
                    self._client.table("abuse_enforcement_state")
                    .upsert(
                        _abuse_enforcement_state_storage_payload(default_payload),
                        on_conflict="user_id",
                    )
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to initialize abuse state: {exc}") from exc
            rows = response.data or []
            return _json_object(rows[0]) if rows else deepcopy(default_payload)
        return _json_object(rows[0])

    def upsert_abuse_enforcement_state(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = {**self.get_abuse_enforcement_state(token), **_json_object(changes)}
        payload["user_id"] = token
        payload["updated_at"] = _utc_now()
        storage_payload = _abuse_enforcement_state_storage_payload(payload)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_ABUSE_ENFORCEMENT_STATES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("abuse_enforcement_state")
                .upsert(storage_payload, on_conflict="user_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save abuse state: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def get_marketplace_user_profile(
        self,
        user_id: str,
        *,
        email: str = "",
        name: str = "",
    ) -> Dict[str, Any]:
        identity = self.ensure_account_identity(
            user_id,
            email=email,
            display_name=name,
        )
        token = str(user_id).strip()

        if self._client is None:
            with _LOCAL_LOCK:
                row = deepcopy(_LOCAL_MARKETPLACE_USER_PROFILES.get(token, {}))
        else:
            try:
                response = (
                    self._client.table("marketplace_user_profile")
                    .select("*")
                    .eq("user_id", token)
                    .limit(1)
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to fetch marketplace profile: {exc}"
                ) from exc
            rows = response.data or []
            row = _json_object(rows[0]) if rows else {}

        plan = self.get_account_plan(token)
        snapshot = self.get_quota_snapshot(token)
        quota_policy = self.get_quota_policy(str(plan.get("plan_tier", "free")))
        return {
            "user_id": token,
            "email": str(identity.get("email", "")).strip().lower(),
            "username": str(identity.get("username", "")).strip(),
            "forge_name": str(identity.get("forge_name", "")).strip(),
            "display_name": str(
                row.get("display_name", identity.get("display_name", ""))
            ).strip(),
            "avatar_url": str(row.get("avatar_url", "")).strip(),
            "bio": str(row.get("bio", "")).strip(),
            "member_number": int(identity.get("member_number", 0) or 0),
            "member_label": str(identity.get("member_label", "0")),
            "card_title": str(identity.get("card_title", FORGE_PRODUCT_NAME)).strip(),
            "plan_tier": str(plan.get("plan_tier", "free")).strip().lower() or "free",
            "storage_used_bytes": int(snapshot.get("storage_used_bytes", 0) or 0),
            "storage_cap_bytes": int(quota_policy.get("max_storage_bytes", 0) or 0),
            "roles": _normalize_roles(identity.get("roles")),
            "auth_provider_hints": _string_list(identity.get("auth_provider_hints")),
            "forge_name_set_at": identity.get("forge_name_set_at"),
            "needs_forge_name": bool(identity.get("needs_forge_name", False)),
            "username_last_changed_at": identity.get("username_last_changed_at"),
            "username_can_change_at": identity.get("username_can_change_at"),
            "username_change_cooldown_days": FORGE_USERNAME_CHANGE_COOLDOWN_DAYS,
            "created_at": str(
                row.get("created_at", identity.get("created_at", _utc_now()))
            ),
            "updated_at": str(
                row.get("updated_at", identity.get("updated_at", _utc_now()))
            ),
        }

    def upsert_marketplace_user_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = _json_object(changes)
        identity_changes: Dict[str, Any] = {}
        if "username" in payload:
            identity_changes["username"] = payload.get("username")
        if "display_name" in payload:
            identity_changes["display_name"] = payload.get("display_name")
        if identity_changes:
            self.update_account_identity(token, identity_changes)

        row: Dict[str, Any]
        if self._client is None:
            with _LOCAL_LOCK:
                row = deepcopy(_LOCAL_MARKETPLACE_USER_PROFILES.get(token, {}))
                row["user_id"] = token
                row["display_name"] = str(
                    payload.get("display_name", row.get("display_name", ""))
                ).strip()
                row["avatar_url"] = str(
                    payload.get("avatar_url", row.get("avatar_url", ""))
                ).strip()
                row["bio"] = str(payload.get("bio", row.get("bio", ""))).strip()
                row["created_at"] = str(row.get("created_at") or _utc_now())
                row["updated_at"] = _utc_now()
                _LOCAL_MARKETPLACE_USER_PROFILES[token] = row
                _persist_local_state()
        else:
            existing = self.get_marketplace_user_profile(token)
            row = {
                "user_id": token,
                "display_name": str(
                    payload.get("display_name", existing.get("display_name", ""))
                ).strip(),
                "avatar_url": str(
                    payload.get("avatar_url", existing.get("avatar_url", ""))
                ).strip(),
                "bio": str(payload.get("bio", existing.get("bio", ""))).strip(),
                "updated_at": _utc_now(),
            }
            try:
                self._client.table("marketplace_user_profile").upsert(
                    row,
                    on_conflict="user_id",
                ).execute()
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to save marketplace profile: {exc}"
                ) from exc

        return self.get_marketplace_user_profile(token)

    def get_seller_profile(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        default_payload = {
            "id": f"seller-{token}",
            "user_id": token,
            "display_name": token,
            "bio": "",
            "website": "",
            "approval_state": "pending",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_SELLER_PROFILES.get(token)
                if not isinstance(row, dict):
                    _LOCAL_SELLER_PROFILES[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_SELLER_PROFILES[token]
                return deepcopy(row)
        return deepcopy(default_payload)

    def upsert_seller_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(user_id).strip()
        payload = {**self.get_seller_profile(token), **_json_object(changes)}
        payload["id"] = (
            str(payload.get("id") or f"seller-{token}").strip() or f"seller-{token}"
        )
        payload["user_id"] = token
        payload["display_name"] = (
            str(payload.get("display_name", token)).strip() or token
        )
        payload["bio"] = str(payload.get("bio", "")).strip()
        payload["website"] = str(payload.get("website", "")).strip()
        payload["approval_state"] = (
            str(payload.get("approval_state", "pending")).strip().lower() or "pending"
        )
        payload["created_at"] = str(payload.get("created_at") or _utc_now())
        payload["updated_at"] = _utc_now()
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_SELLER_PROFILES[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return deepcopy(payload)

    def get_seller_stripe_account(self, seller_id: str) -> Dict[str, Any]:
        token = str(seller_id).strip()
        default_payload = {
            "seller_id": token,
            "stripe_account_id": "",
            "provider": "mock",
            "onboarding_status": "pending",
            "charges_enabled": False,
            "payouts_enabled": False,
            "details_submitted": False,
            "capabilities": {},
            "onboarding_url": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_SELLER_STRIPE_ACCOUNTS.get(token)
                if not isinstance(row, dict):
                    return deepcopy(default_payload)
                return deepcopy({**default_payload, **row})
        return deepcopy(default_payload)

    def find_seller_stripe_account_by_provider_account(
        self,
        stripe_account_id: str,
    ) -> Dict[str, Any] | None:
        token = str(stripe_account_id).strip()
        if not token:
            return None
        rows = []
        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_SELLER_STRIPE_ACCOUNTS.values())
        for row in rows:
            payload = dict(row)
            if str(payload.get("stripe_account_id", "")).strip() == token:
                return payload
        return None

    def upsert_seller_stripe_account(
        self,
        seller_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(seller_id).strip()
        payload = {**self.get_seller_stripe_account(token), **_json_object(changes)}
        payload["seller_id"] = token
        payload["stripe_account_id"] = str(payload.get("stripe_account_id", "")).strip()
        payload["provider"] = (
            str(payload.get("provider", "mock")).strip().lower() or "mock"
        )
        payload["onboarding_status"] = (
            str(payload.get("onboarding_status", "pending")).strip().lower()
            or "pending"
        )
        payload["charges_enabled"] = bool(payload.get("charges_enabled", False))
        payload["payouts_enabled"] = bool(payload.get("payouts_enabled", False))
        payload["details_submitted"] = bool(payload.get("details_submitted", False))
        payload["capabilities"] = _json_object(payload.get("capabilities"))
        payload["onboarding_url"] = str(payload.get("onboarding_url", "")).strip()
        payload["created_at"] = str(payload.get("created_at") or _utc_now())
        payload["updated_at"] = _utc_now()
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_SELLER_STRIPE_ACCOUNTS[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return deepcopy(payload)

    def append_marketplace_audit_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = {
            "id": f"audit-{uuid.uuid4().hex[:12]}",
            **_json_object(payload),
            "created_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_AUDIT_EVENTS[row["id"]] = deepcopy(row)
                _persist_local_state()
                return deepcopy(row)
        return deepcopy(row)

    def list_marketplace_audit_events(
        self,
        *,
        limit: int = 50,
        actor_user_id: str | None = None,
        action_type: str | None = None,
    ) -> List[Dict[str, Any]]:
        count = max(1, int(limit or 50))
        rows: List[Dict[str, Any]] = []
        expected_actor = str(actor_user_id or "").strip()
        expected_action = str(action_type or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(item) for item in _LOCAL_MARKETPLACE_AUDIT_EVENTS.values()
                ]
        if expected_actor:
            rows = [
                row
                for row in rows
                if str(row.get("actor_user_id", "")).strip() == expected_actor
            ]
        if expected_action:
            rows = [
                row
                for row in rows
                if str(row.get("action_type", "")).strip().lower() == expected_action
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[:count]

    def append_marketplace_notification_event(
        self,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        row = {
            "id": f"notif-{uuid.uuid4().hex[:12]}",
            **_json_object(payload),
            "created_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS[row["id"]] = deepcopy(row)
                _persist_local_state()
                return deepcopy(row)
        return deepcopy(row)

    def list_marketplace_notification_events(
        self,
        *,
        audience_type: str = "",
        audience_id: str = "",
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        count = max(1, int(limit or 50))
        rows: List[Dict[str, Any]] = []
        expected_audience_type = str(audience_type).strip().lower()
        expected_audience_id = str(audience_id).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(item)
                    for item in _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS.values()
                ]
        if expected_audience_type:
            rows = [
                row
                for row in rows
                if str(row.get("audience_type", "")).strip().lower()
                == expected_audience_type
            ]
        if expected_audience_id:
            rows = [
                row
                for row in rows
                if str(row.get("audience_id", "")).strip() == expected_audience_id
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[:count]

    def get_marketplace_project_settings(
        self,
        user_id: str,
        project_id: str,
    ) -> Dict[str, Any]:
        self.get_project(user_id, project_id)
        token = str(project_id).strip()
        default_payload = {
            "project_id": token,
            "user_id": str(user_id).strip(),
            "default_model": "",
            "default_agent": "",
            "package_activation": [],
            "archive_state": "active",
            "theme": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECT_SETTINGS.get(token)
                if not isinstance(row, dict):
                    _LOCAL_PROJECT_SETTINGS[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_PROJECT_SETTINGS[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("marketplace_project_settings")
                .select("*")
                .eq("project_id", token)
                .eq("user_id", str(user_id).strip())
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch project settings: {exc}") from exc
        rows = response.data or []
        if not rows:
            return self.upsert_marketplace_project_settings(user_id, token, {})
        payload = _json_object(rows[0])
        payload["package_activation"] = _string_list(payload.get("package_activation"))
        return payload

    def upsert_marketplace_project_settings(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(project_id).strip()
        payload = {
            **self.get_marketplace_project_settings(user_id, token),
            **_json_object(changes),
        }
        payload["project_id"] = token
        payload["user_id"] = str(user_id).strip()
        payload["package_activation"] = _string_list(payload.get("package_activation"))
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECT_SETTINGS[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("marketplace_project_settings")
                .upsert(payload, on_conflict="project_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save project settings: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def get_project_budget_policy(
        self, user_id: str, project_id: str
    ) -> Dict[str, Any]:
        self.get_project(user_id, project_id)
        token = str(project_id).strip()
        default_payload = {
            "project_id": token,
            "user_id": str(user_id).strip(),
            "spend_warning_cents": 0,
            "hard_cap_cents": 0,
            "notification_email": True,
            "notification_in_app": True,
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECT_BUDGET_POLICIES.get(token)
                if not isinstance(row, dict):
                    _LOCAL_PROJECT_BUDGET_POLICIES[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_PROJECT_BUDGET_POLICIES[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("project_budget_policy")
                .select("*")
                .eq("project_id", token)
                .eq("user_id", str(user_id).strip())
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch project budget policy: {exc}") from exc
        rows = response.data or []
        if not rows:
            return self.upsert_project_budget_policy(user_id, token, {})
        return _json_object(rows[0])

    def upsert_project_budget_policy(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(project_id).strip()
        payload = {
            **self.get_project_budget_policy(user_id, token),
            **_json_object(changes),
        }
        payload["project_id"] = token
        payload["user_id"] = str(user_id).strip()
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECT_BUDGET_POLICIES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("project_budget_policy")
                .upsert(payload, on_conflict="project_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save project budget policy: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def list_scoped_memory_records(
        self,
        user_id: str,
        *,
        scope: str = "conversation",
        project_id: str | None = None,
        session_id: str | None = None,
        include_inherited: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        scope_token = _normalize_memory_scope(scope)
        project_token = str(project_id or "").strip() or None
        session_token = str(session_id or "").strip() or None
        row_limit = max(1, min(int(limit or 50), 200))

        def _matches(row: Dict[str, Any]) -> bool:
            row_scope = _normalize_memory_scope(row.get("scope"))
            row_project_id = str(row.get("project_id") or "").strip() or None
            row_session_id = str(row.get("session_id") or "").strip() or None
            if include_inherited:
                if scope_token == "conversation":
                    if row_scope == "conversation":
                        return (
                            session_token is not None
                            and row_session_id == session_token
                        )
                    if row_scope == "project":
                        return (
                            project_token is not None
                            and row_project_id == project_token
                        )
                    return row_scope == "workspace"
                if scope_token == "project":
                    if row_scope == "project":
                        return (
                            project_token is not None
                            and row_project_id == project_token
                        )
                    return row_scope == "workspace"
                return row_scope == "workspace"
            if row_scope != scope_token:
                return False
            if row_scope == "conversation":
                return session_token is not None and row_session_id == session_token
            if row_scope == "project":
                return project_token is not None and row_project_id == project_token
            return True

        rows: List[Dict[str, Any]]
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    _normalize_scoped_memory_record(row)
                    for row in _LOCAL_SCOPED_MEMORY_RECORDS.get(user_token, {}).values()
                ]
        else:
            try:
                response = (
                    self._client.table("scoped_memory_records")
                    .select("*")
                    .eq("user_id", user_token)
                    .execute()
                )
                rows = [
                    _normalize_scoped_memory_record(row)
                    for row in list(response.data or [])
                ]
            except Exception as exc:
                if _is_missing_supabase_table_error(exc, "scoped_memory_records"):
                    _ensure_local_state_loaded()
                    with _LOCAL_LOCK:
                        rows = [
                            _normalize_scoped_memory_record(row)
                            for row in _LOCAL_SCOPED_MEMORY_RECORDS.get(
                                user_token, {}
                            ).values()
                        ]
                else:
                    raise RuntimeError(
                        f"Failed to list scoped memory records: {exc}"
                    ) from exc

        filtered = [row for row in rows if _matches(row)]
        filtered.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        filtered.sort(key=lambda row: _scope_rank(row.get("scope")))
        return filtered[:row_limit]

    def create_scoped_memory_record(
        self,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        raw_payload = _json_object(payload)
        scope_token = _normalize_memory_scope(raw_payload.get("scope"))
        project_token = str(raw_payload.get("project_id") or "").strip() or None
        session_token = str(raw_payload.get("session_id") or "").strip() or None
        text = str(raw_payload.get("text") or "").strip()
        if not text:
            raise ValueError("text is required.")
        if scope_token == "conversation" and session_token is None:
            raise ValueError("session_id is required for conversation memory.")
        if scope_token == "project" and project_token is None:
            raise ValueError("project_id is required for project memory.")

        record = _normalize_scoped_memory_record(
            {
                **raw_payload,
                "id": str(raw_payload.get("id") or uuid.uuid4().hex).strip(),
                "user_id": user_token,
                "scope": scope_token,
                "project_id": project_token,
                "session_id": session_token,
                "text": text,
                "created_at": _utc_now(),
                "updated_at": _utc_now(),
            }
        )

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                bucket[record["id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)

        try:
            response = (
                self._client.table("scoped_memory_records")
                .upsert(record, on_conflict="id")
                .execute()
            )
            rows = response.data or []
            return (
                _normalize_scoped_memory_record(rows[0]) if rows else deepcopy(record)
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "scoped_memory_records"):
                _ensure_local_state_loaded()
                with _LOCAL_LOCK:
                    bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                    bucket[record["id"]] = deepcopy(record)
                    _persist_local_state()
                    return deepcopy(record)
            raise RuntimeError(f"Failed to save scoped memory record: {exc}") from exc

    def delete_scoped_memory_record(
        self, user_id: str, memory_id: str
    ) -> Dict[str, Any]:
        user_token = str(user_id or "").strip()
        memory_token = str(memory_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not memory_token:
            raise ValueError("memory_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                if memory_token not in bucket:
                    raise KeyError(f"Unknown scoped memory record '{memory_token}'")
                bucket.pop(memory_token, None)
                _persist_local_state()
                return {"memory_id": memory_token, "deleted": True}

        try:
            response = (
                self._client.table("scoped_memory_records")
                .delete()
                .eq("id", memory_token)
                .eq("user_id", user_token)
                .execute()
            )
            rows = response.data or []
            if not rows:
                raise KeyError(f"Unknown scoped memory record '{memory_token}'")
            return {"memory_id": memory_token, "deleted": True}
        except KeyError:
            raise
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "scoped_memory_records"):
                _ensure_local_state_loaded()
                with _LOCAL_LOCK:
                    bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                    if memory_token not in bucket:
                        raise KeyError(f"Unknown scoped memory record '{memory_token}'")
                    bucket.pop(memory_token, None)
                    _persist_local_state()
                    return {"memory_id": memory_token, "deleted": True}
            raise RuntimeError(f"Failed to delete scoped memory record: {exc}") from exc

    def list_provider_usage_estimates(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        count = max(1, int(limit or 50))

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PROVIDER_USAGE_ESTIMATES.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows[:count]]

        try:
            response = (
                self._client.table("provider_usage_estimate")
                .select("*")
                .eq("user_id", token)
                .order("created_at", desc=True)
                .limit(count)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to list provider usage estimates: {exc}"
            ) from exc
        return [_json_object(row) for row in (response.data or [])]

    def list_marketplace_receipts(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row)
                    for row in _LOCAL_MARKETPLACE_ORDERS.values()
                    if str(row.get("buyer_user_id", "")).strip() == token
                ]
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            return rows[: max(1, int(limit or 50))]
        try:
            response = (
                self._client.table("marketplace_order")
                .select("*")
                .eq("buyer_user_id", token)
                .order("created_at", desc=True)
                .limit(max(1, int(limit or 50)))
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to list marketplace receipts: {exc}") from exc
        return [_json_object(row) for row in (response.data or [])]

    def list_entitlements(self, user_id: str) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_ENTITLEMENTS.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("granted_at", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows]

        try:
            response = (
                self._client.table("entitlement")
                .select("*")
                .eq("user_id", token)
                .order("granted_at", desc=True)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to list entitlements: {exc}") from exc
        return [_json_object(row) for row in (response.data or [])]

    def has_active_entitlement(self, user_id: str, listing_id: str) -> bool:
        token = str(listing_id).strip()
        return any(
            str(row.get("listing_id", "")).strip() == token
            and str(row.get("status", "")).strip().lower() == "active"
            for row in self.list_entitlements(user_id)
        )

    def upsert_entitlement(
        self,
        user_id: str,
        listing_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        listing_token = str(listing_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not listing_token:
            raise ValueError("listing_id is required.")
        existing = next(
            (
                row
                for row in self.list_entitlements(user_token)
                if str(row.get("listing_id", "")).strip() == listing_token
            ),
            None,
        )
        payload = {
            "id": str(existing.get("id", "")).strip()
            if isinstance(existing, dict)
            else str(uuid.uuid4()),
            "user_id": user_token,
            "listing_id": listing_token,
            "status": "active",
            "order_id": "",
            "granted_at": _utc_now(),
            "revoked_at": None,
            "revoke_reason": "",
            **_json_object(existing),
            **_json_object(changes),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_ENTITLEMENTS.setdefault(user_token, {})[payload["id"]] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = self._client.table("entitlement").upsert(payload).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to save entitlement: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def list_entitlements_for_listing(
        self,
        listing_id: str,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        token = str(listing_id).strip()
        expected_status = str(status or "").strip().lower()
        rows = [
            row
            for bucket in (_LOCAL_ENTITLEMENTS.values() if self._client is None else [])
            for row in bucket.values()
            if str(row.get("listing_id", "")).strip() == token
        ]
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("granted_at", "")), reverse=True)
        return [deepcopy(_json_object(row)) for row in rows[: max(1, int(limit or 50))]]

    def list_seller_profiles(self, *, limit: int = 50) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_SELLER_PROFILES.values()]
            rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
            return rows[: max(1, int(limit or 50))]
        return []

    def upsert_package_submission(
        self,
        plugin_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        plugin_token = str(plugin_id).strip()
        if not plugin_token:
            raise ValueError("plugin_id is required.")
        existing = None
        requested_id = str(payload.get("id", "")).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                if requested_id:
                    existing = _LOCAL_PACKAGE_SUBMISSIONS.get(requested_id)
                if existing is None:
                    existing = next(
                        (
                            row
                            for row in _LOCAL_PACKAGE_SUBMISSIONS.values()
                            if str(row.get("plugin_id", "")).strip() == plugin_token
                            and str(row.get("status", "")).strip().lower()
                            in {
                                "draft",
                                "submitted",
                                "under_review",
                                "needs_changes",
                                "rejected",
                                "published",
                            }
                        ),
                        None,
                    )
        record = {
            "id": requested_id
            or str((existing or {}).get("id", "")).strip()
            or f"submission-{uuid.uuid4().hex[:12]}",
            "plugin_id": plugin_token,
            "seller_user_id": str(
                payload.get(
                    "seller_user_id", (existing or {}).get("seller_user_id", "")
                )
            ).strip(),
            "status": str(
                payload.get("status", (existing or {}).get("status", "draft"))
            )
            .strip()
            .lower()
            or "draft",
            "appeal_state": str(
                payload.get("appeal_state", (existing or {}).get("appeal_state", ""))
            )
            .strip()
            .lower(),
            "submitted_at": str(
                payload.get("submitted_at", (existing or {}).get("submitted_at", ""))
            ).strip(),
            "reviewed_at": str(
                payload.get("reviewed_at", (existing or {}).get("reviewed_at", ""))
            ).strip(),
            "reason": str(
                payload.get("reason", (existing or {}).get("reason", ""))
            ).strip(),
            "decisions": [
                _json_object(item)
                for item in (
                    payload.get("decisions")
                    if isinstance(payload.get("decisions"), list)
                    else (existing or {}).get("decisions", [])
                )
            ],
            "created_at": str(
                payload.get("created_at", (existing or {}).get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PACKAGE_SUBMISSIONS[record["id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)
        return record

    def get_package_submission(self, submission_id: str) -> Dict[str, Any]:
        token = str(submission_id).strip()
        if not token:
            raise ValueError("submission_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PACKAGE_SUBMISSIONS.get(token)
                if row is None:
                    raise KeyError(f"Unknown submission '{token}'")
                return deepcopy(row)
        raise KeyError(f"Unknown submission '{token}'")

    def list_package_submissions(
        self,
        *,
        limit: int = 50,
        plugin_id: str | None = None,
        seller_user_id: str | None = None,
        status: str | None = None,
    ) -> List[Dict[str, Any]]:
        expected_plugin = str(plugin_id or "").strip()
        expected_seller = str(seller_user_id or "").strip()
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_PACKAGE_SUBMISSIONS.values()]
        else:
            rows = []
        if expected_plugin:
            rows = [
                row
                for row in rows
                if str(row.get("plugin_id", "")).strip() == expected_plugin
            ]
        if expected_seller:
            rows = [
                row
                for row in rows
                if str(row.get("seller_user_id", "")).strip() == expected_seller
            ]
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def list_marketplace_orders(
        self,
        *,
        limit: int = 50,
        buyer_user_id: str | None = None,
        seller_user_id: str | None = None,
        status: str | None = None,
    ) -> List[Dict[str, Any]]:
        expected_buyer = str(buyer_user_id or "").strip()
        expected_seller = str(seller_user_id or "").strip()
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_MARKETPLACE_ORDERS.values()]
        else:
            rows = []
        if expected_buyer:
            rows = [
                row
                for row in rows
                if str(row.get("buyer_user_id", "")).strip() == expected_buyer
            ]
        if expected_seller:
            rows = [
                row
                for row in rows
                if str(row.get("seller_user_id", "")).strip() == expected_seller
            ]
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def get_marketplace_order(self, order_id: str) -> Dict[str, Any]:
        token = str(order_id).strip()
        if not token:
            raise ValueError("order_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_MARKETPLACE_ORDERS.get(token)
                if row is None:
                    raise KeyError(f"Unknown order '{token}'")
                return deepcopy(row)
        raise KeyError(f"Unknown order '{token}'")

    def get_marketplace_receipt(self, order_id: str) -> Dict[str, Any]:
        return self.get_marketplace_order(order_id)

    def get_tax_snapshot(self, order_id: str) -> Dict[str, Any]:
        token = str(order_id).strip()
        if not token:
            raise ValueError("order_id is required.")
        try:
            order = self.get_marketplace_order(token)
        except KeyError:
            return {
                "order_id": token,
                "tax_coverage": "",
                "tax_country": "",
                "tax_region": "",
            }
        return {
            "order_id": token,
            "tax_coverage": str(order.get("tax_coverage", "supported")).strip().lower()
            or "supported",
            "tax_country": str(order.get("tax_country", "")).strip().upper(),
            "tax_region": str(order.get("tax_region", "")).strip(),
        }

    def upsert_marketplace_order(
        self,
        order_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(order_id).strip()
        if not token:
            raise ValueError("order_id is required.")
        existing = {}
        if self._client is None:
            with _LOCAL_LOCK:
                existing = deepcopy(_LOCAL_MARKETPLACE_ORDERS.get(token, {}))
        payload = {
            "id": token,
            "buyer_user_id": str(
                changes.get("buyer_user_id", existing.get("buyer_user_id", ""))
            ).strip(),
            "seller_user_id": str(
                changes.get("seller_user_id", existing.get("seller_user_id", ""))
            ).strip(),
            "primary_listing_plugin_id": str(
                changes.get(
                    "primary_listing_plugin_id",
                    existing.get("primary_listing_plugin_id", ""),
                )
            ).strip(),
            "plugin_id": str(
                changes.get("plugin_id", existing.get("plugin_id", ""))
            ).strip(),
            "seller_display_name": str(
                changes.get(
                    "seller_display_name", existing.get("seller_display_name", "")
                )
            ).strip(),
            "status": str(changes.get("status", existing.get("status", "completed")))
            .strip()
            .lower()
            or "completed",
            "currency": str(changes.get("currency", existing.get("currency", "usd")))
            .strip()
            .lower()
            or "usd",
            "total_cents": int(
                changes.get("total_cents", existing.get("total_cents", 0)) or 0
            ),
            "refunded_cents": int(
                changes.get("refunded_cents", existing.get("refunded_cents", 0)) or 0
            ),
            "receipt_grade": bool(
                changes.get("receipt_grade", existing.get("receipt_grade", True))
            ),
            "stripe_checkout_session_id": str(
                changes.get(
                    "stripe_checkout_session_id",
                    existing.get("stripe_checkout_session_id", ""),
                )
            ).strip(),
            "pending_checkout_session_id": str(
                changes.get(
                    "pending_checkout_session_id",
                    existing.get("pending_checkout_session_id", ""),
                )
            ).strip(),
            "stripe_payment_intent_id": str(
                changes.get(
                    "stripe_payment_intent_id",
                    existing.get("stripe_payment_intent_id", ""),
                )
            ).strip(),
            "order_lines": [
                _json_object(item)
                for item in (
                    changes.get("order_lines")
                    if isinstance(changes.get("order_lines"), list)
                    else existing.get("order_lines", [])
                )
            ],
            "refund_case": _json_object(
                changes.get("refund_case", existing.get("refund_case", {}))
            ),
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_ORDERS[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def update_marketplace_order(
        self,
        order_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        existing = self.get_marketplace_order(order_id)
        return self.upsert_marketplace_order(
            order_id, {**existing, **_json_object(changes)}
        )

    def append_payment_event(
        self,
        order_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        order_token = str(order_id).strip()
        row = {
            "id": str(payload.get("id", "")).strip()
            or f"payment-{uuid.uuid4().hex[:12]}",
            "order_id": order_token,
            "type": str(payload.get("type", "")).strip().lower(),
            "metadata": _json_object(payload.get("metadata")),
            "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PAYMENT_EVENTS.setdefault(order_token, {})[row["id"]] = deepcopy(
                    row
                )
                _persist_local_state()
                return deepcopy(row)
        return row

    def list_payment_events(self, order_id: str) -> List[Dict[str, Any]]:
        order_token = str(order_id).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row)
                    for row in _LOCAL_PAYMENT_EVENTS.get(order_token, {}).values()
                ]
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            return rows
        return []

    def upsert_payout_ledger_entry(
        self,
        order_id: str,
        seller_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        order_token = str(order_id).strip()
        seller_token = str(seller_id).strip()
        if not order_token:
            raise ValueError("order_id is required.")
        existing = {}
        if self._client is None:
            with _LOCAL_LOCK:
                existing = deepcopy(_LOCAL_PAYOUT_LEDGER_ENTRIES.get(order_token, {}))
        payload = {
            "id": str(existing.get("id", "")).strip()
            or f"payout-{uuid.uuid4().hex[:12]}",
            "order_id": order_token,
            "seller_id": seller_token
            or str(changes.get("seller_id", existing.get("seller_id", ""))).strip(),
            "seller_user_id": str(
                changes.get("seller_user_id", existing.get("seller_user_id", ""))
            ).strip(),
            "gross_cents": int(
                changes.get("gross_cents", existing.get("gross_cents", 0)) or 0
            ),
            "platform_fee_cents": int(
                changes.get("platform_fee_cents", existing.get("platform_fee_cents", 0))
                or 0
            ),
            "refund_amount_cents": int(
                changes.get(
                    "refund_amount_cents", existing.get("refund_amount_cents", 0)
                )
                or 0
            ),
            "net_cents": int(
                changes.get("net_cents", existing.get("net_cents", 0)) or 0
            ),
            "payout_status": str(
                changes.get("payout_status", existing.get("payout_status", "pending"))
            )
            .strip()
            .lower()
            or "pending",
            "stripe_transfer_id": str(
                changes.get(
                    "stripe_transfer_id", existing.get("stripe_transfer_id", "")
                )
            ).strip(),
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PAYOUT_LEDGER_ENTRIES[order_token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def get_payout_ledger_entry_by_order(self, order_id: str) -> Dict[str, Any]:
        token = str(order_id).strip()
        if not token:
            raise ValueError("order_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PAYOUT_LEDGER_ENTRIES.get(token)
                if row is None:
                    raise KeyError(f"Unknown payout ledger entry for order '{token}'")
                return deepcopy(row)
        raise KeyError(f"Unknown payout ledger entry for order '{token}'")

    def list_payout_ledger_entries(
        self,
        *,
        seller_id: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_seller = str(seller_id or "").strip()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_PAYOUT_LEDGER_ENTRIES.values()]
        else:
            rows = []
        if expected_seller:
            rows = [
                row
                for row in rows
                if str(row.get("seller_id", "")).strip() == expected_seller
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def upsert_refund_case(
        self,
        order_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        order_token = str(order_id).strip()
        existing = next(
            (
                row
                for row in _LOCAL_REFUND_CASES.values()
                if str(row.get("order_id", "")).strip() == order_token
            ),
            {},
        )
        payload = {
            "id": str(changes.get("id", existing.get("id", ""))).strip()
            or f"refund-{uuid.uuid4().hex[:12]}",
            "order_id": order_token,
            "status": str(changes.get("status", existing.get("status", "requested")))
            .strip()
            .lower()
            or "requested",
            "reason": str(changes.get("reason", existing.get("reason", ""))).strip(),
            "refund_amount_cents": int(
                changes.get(
                    "refund_amount_cents", existing.get("refund_amount_cents", 0)
                )
                or 0
            ),
            "resolved_at": str(
                changes.get("resolved_at", existing.get("resolved_at", ""))
            ).strip(),
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_REFUND_CASES[payload["id"]] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def list_refund_cases(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_REFUND_CASES.values()]
        else:
            rows = []
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def upsert_dispute_case(
        self,
        order_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        order_token = str(order_id).strip()
        existing = next(
            (
                row
                for row in _LOCAL_DISPUTE_CASES.values()
                if str(row.get("order_id", "")).strip() == order_token
            ),
            {},
        )
        payload = {
            "id": str(changes.get("id", existing.get("id", ""))).strip()
            or f"dispute-{uuid.uuid4().hex[:12]}",
            "order_id": order_token,
            "stripe_dispute_id": str(
                changes.get("stripe_dispute_id", existing.get("stripe_dispute_id", ""))
            ).strip(),
            "status": str(changes.get("status", existing.get("status", "open")))
            .strip()
            .lower()
            or "open",
            "reason": str(changes.get("reason", existing.get("reason", ""))).strip(),
            "evidence": _json_object(
                changes.get("evidence", existing.get("evidence", {}))
            ),
            "resolved_at": str(
                changes.get("resolved_at", existing.get("resolved_at", ""))
            ).strip(),
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_DISPUTE_CASES[payload["id"]] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def list_dispute_cases(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_DISPUTE_CASES.values()]
        else:
            rows = []
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def list_review_reports(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_REVIEW_REPORTS.values()]
        else:
            rows = []
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def list_marketplace_reviews(
        self,
        plugin_id: str,
        *,
        include_hidden: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        plugin_token = str(plugin_id).strip()
        if not plugin_token:
            raise ValueError("plugin_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row)
                    for row in _LOCAL_MARKETPLACE_REVIEWS.values()
                    if str(row.get("plugin_id", "")).strip() == plugin_token
                ]
        else:
            rows = []
        if not include_hidden:
            rows = [
                row
                for row in rows
                if str(row.get("moderation_state", "")).strip().lower() != "hidden"
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def get_marketplace_review(self, review_id: str) -> Dict[str, Any]:
        token = str(review_id).strip()
        if not token:
            raise ValueError("review_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_MARKETPLACE_REVIEWS.get(token)
                if row is None:
                    raise KeyError(f"Unknown review '{token}'")
                return deepcopy(row)
        raise KeyError(f"Unknown review '{token}'")

    def upsert_marketplace_review(
        self,
        review_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(review_id).strip()
        if not token:
            raise ValueError("review_id is required.")
        existing = {}
        if self._client is None:
            with _LOCAL_LOCK:
                existing = deepcopy(_LOCAL_MARKETPLACE_REVIEWS.get(token, {}))
        payload = {
            "id": token,
            "plugin_id": str(
                changes.get("plugin_id", existing.get("plugin_id", ""))
            ).strip(),
            "order_id": str(
                changes.get("order_id", existing.get("order_id", ""))
            ).strip(),
            "buyer_user_id": str(
                changes.get("buyer_user_id", existing.get("buyer_user_id", ""))
            ).strip(),
            "rating": max(
                1, min(5, int(changes.get("rating", existing.get("rating", 5)) or 5))
            ),
            "title": str(changes.get("title", existing.get("title", ""))).strip(),
            "body": str(changes.get("body", existing.get("body", ""))).strip(),
            "moderation_state": str(
                changes.get(
                    "moderation_state", existing.get("moderation_state", "visible")
                )
            )
            .strip()
            .lower()
            or "visible",
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_REVIEWS[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def upsert_review_report(
        self,
        report_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(report_id).strip()
        if not token:
            raise ValueError("report_id is required.")
        existing = {}
        if self._client is None:
            with _LOCAL_LOCK:
                existing = deepcopy(_LOCAL_REVIEW_REPORTS.get(token, {}))
        payload = {
            "id": token,
            "review_id": str(
                changes.get("review_id", existing.get("review_id", ""))
            ).strip(),
            "reporter_user_id": str(
                changes.get("reporter_user_id", existing.get("reporter_user_id", ""))
            ).strip(),
            "reason": str(changes.get("reason", existing.get("reason", ""))).strip(),
            "status": str(changes.get("status", existing.get("status", "open")))
            .strip()
            .lower()
            or "open",
            "resolution_reason": str(
                changes.get("resolution_reason", existing.get("resolution_reason", ""))
            ).strip(),
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_REVIEW_REPORTS[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def list_abuse_enforcement_states(
        self,
        *,
        state: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_state = str(state or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row) for row in _LOCAL_ABUSE_ENFORCEMENT_STATES.values()
                ]
        else:
            rows = []
        if expected_state:
            rows = [
                row
                for row in rows
                if str(row.get("state", "")).strip().lower() == expected_state
            ]
        rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def upsert_finance_reconciliation_run(
        self,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        record = {
            "id": str(payload.get("id", "")).strip()
            or f"recon-{uuid.uuid4().hex[:12]}",
            "status": str(payload.get("status", "passed")).strip().lower() or "passed",
            "summary": _json_object(payload.get("summary")),
            "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_FINANCE_RECONCILIATION_RUNS[record["id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)
        return record

    def list_finance_reconciliation_runs(
        self,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row) for row in _LOCAL_FINANCE_RECONCILIATION_RUNS.values()
                ]
        else:
            rows = []
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]
