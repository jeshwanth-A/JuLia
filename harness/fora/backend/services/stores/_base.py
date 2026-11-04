"""Shared helpers and local state for persistence stores."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import httpx
import json
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
from typing import Any, Dict, List
import uuid

from harness.fora.backend.adapters.supabase_adapter import get_supabase_client
from harness.fora.backend.forge_config import FORGE_FREE_STORAGE_CAP_BYTES
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots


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
_LOCAL_NONSTOP_RUNS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_MULTI_AGENT_RUNS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_SUPER_MULTI_AGENT_RUNS: Dict[str, Dict[str, Dict[str, Any]]] = {}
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
_LOCAL_PROJECT_SKILLS: Dict[str, Dict[str, Dict[str, Any]]] = {}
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
    if token in {"workspace", "project", "focus", "conversation"}:
        return token
    return "conversation"


def _scope_rank(value: Any) -> int:
    token = _normalize_memory_scope(value)
    if token == "conversation":
        return 0
    if token == "focus":
        return 1
    if token == "project":
        return 2
    return 3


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
        "nonstop_runs": deepcopy(_LOCAL_NONSTOP_RUNS),
        "multi_agent_runs": deepcopy(_LOCAL_MULTI_AGENT_RUNS),
        "super_multi_agent_runs": deepcopy(_LOCAL_SUPER_MULTI_AGENT_RUNS),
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
        "project_skills": deepcopy(_LOCAL_PROJECT_SKILLS),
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
    _LOCAL_PLUGIN_MARKETPLACE.update(_flat_object_map(payload.get("plugin_marketplace")))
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
    _LOCAL_NONSTOP_RUNS.clear()
    _LOCAL_NONSTOP_RUNS.update(_nested_object_map(payload.get("nonstop_runs")))
    _LOCAL_MULTI_AGENT_RUNS.clear()
    _LOCAL_MULTI_AGENT_RUNS.update(_nested_object_map(payload.get("multi_agent_runs")))
    _LOCAL_SUPER_MULTI_AGENT_RUNS.clear()
    _LOCAL_SUPER_MULTI_AGENT_RUNS.update(
        _nested_object_map(payload.get("super_multi_agent_runs"))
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
    _LOCAL_MARKETPLACE_ORDERS.update(_flat_object_map(payload.get("marketplace_orders")))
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
    _LOCAL_PROJECT_SKILLS.clear()
    _LOCAL_PROJECT_SKILLS.update(_nested_object_map(payload.get("project_skills")))
    _ensure_local_account_defaults()


def _ensure_local_state_loaded() -> None:
    global _LOCAL_STATE_LOADED, _LOCAL_STATE_PATH

    state_file = _local_state_file()
    with _LOCAL_LOCK:
        if _LOCAL_STATE_LOADED and _LOCAL_STATE_PATH == state_file:
            return
        if state_file.exists():
            payload = json.loads(state_file.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError(f"Persistence state in {state_file} must be a JSON object")
        else:
            payload = {}
        _apply_local_state_payload(payload)
        _LOCAL_STATE_PATH = state_file
        _LOCAL_STATE_LOADED = True


def _persist_local_state() -> None:
    global _LOCAL_STATE_LOADED, _LOCAL_STATE_PATH

    state_file = _local_state_file()
    with _LOCAL_LOCK:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=state_file.parent, prefix=state_file.name, suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(_local_state_payload(), indent=2))
            os.replace(tmp_path, state_file)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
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
        _LOCAL_NONSTOP_RUNS.clear()
        _LOCAL_MULTI_AGENT_RUNS.clear()
        _LOCAL_SUPER_MULTI_AGENT_RUNS.clear()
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
        _LOCAL_PROJECT_SKILLS.clear()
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
    if token == "desktop":
        return False
    return token in {"prod", "production"}


def _persistence_mode() -> str:
    token = str(os.getenv("JULIA_PERSISTENCE_MODE", "")).strip().lower()
    if token in {"memory", "sqlite", "supabase", "auto"}:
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
    archived_raw = row.get("archived_at")
    archived_token = "" if archived_raw is None else str(archived_raw).strip()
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
    try:
        review_count = max(0, int(review_summary.get("count", 0) or 0))
    except (TypeError, ValueError, OverflowError):
        review_count = 0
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
            "count": review_count,
            "average_rating": review_summary.get("average_rating"),
        },
    }


def _get_supabase_client() -> Any | None:
    url = _supabase_url()
    if not url:
        return None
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


class StoreBase:
    """Base class for domain stores."""

    def __init__(self, client: Any | None) -> None:
        self._client = client
        self._service: Any | None = None

    def bind_service(self, service: Any) -> None:
        self._service = service


__all__ = [name for name in globals() if not name.startswith("__")]
