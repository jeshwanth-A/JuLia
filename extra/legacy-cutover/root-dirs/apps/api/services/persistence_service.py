"""Phase 5 persistence service (Supabase-backed with local fallback)."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.request
from threading import RLock
from typing import Any, Dict, List
import uuid

from dev.backend.adapters.supabase_adapter import get_supabase_client
from dev.backend.forge_config import (
    FORGE_ADMIN_EMAIL,
    FORGE_FREE_STORAGE_CAP_BYTES,
    FORGE_FOUNDING_MEMBERS,
    FORGE_PRODUCT_NAME,
    FORGE_RESERVED_USERNAMES,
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
_LOCAL_PROVIDER_USAGE_ESTIMATES: Dict[str, Dict[str, Dict[str, Any]]] = {}
_LOCAL_ENTITLEMENTS: Dict[str, Dict[str, Dict[str, Any]]] = {}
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


def _reserved_member_numbers() -> set[int]:
    return {int(member.member_number) for member in FORGE_FOUNDING_MEMBERS}


def _reserved_email_for_username(username: str) -> str:
    token = str(username or "").strip().lower()
    if token == "j":
        return FORGE_ADMIN_EMAIL
    if token == "a":
        return (
            str(
                os.getenv("FORGE_RESERVED_A_EMAIL")
                or os.getenv("FORGE_AISHWARYA_EMAIL")
                or ""
            )
            .strip()
            .lower()
        )
    return ""


def _founding_reservation_for_email(email: str):
    token = str(email or "").strip().lower()
    if not token:
        return None
    for member in FORGE_FOUNDING_MEMBERS:
        configured_email = str(
            member.email or ""
        ).strip().lower() or _reserved_email_for_username(member.username)
        if configured_email and configured_email == token:
            return member
    return None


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
        "provider_usage_estimates": deepcopy(_LOCAL_PROVIDER_USAGE_ESTIMATES),
        "entitlements": deepcopy(_LOCAL_ENTITLEMENTS),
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
    _LOCAL_PROVIDER_USAGE_ESTIMATES.clear()
    _LOCAL_PROVIDER_USAGE_ESTIMATES.update(
        _nested_object_map(payload.get("provider_usage_estimates"))
    )
    _LOCAL_ENTITLEMENTS.clear()
    _LOCAL_ENTITLEMENTS.update(_nested_object_map(payload.get("entitlements")))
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
        _LOCAL_PROVIDER_USAGE_ESTIMATES.clear()
        _LOCAL_ENTITLEMENTS.clear()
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
    return {
        "plugin_id": str(row.get("plugin_id", "")).strip(),
        "price_cents": price,
        "currency": str(row.get("currency", "usd")).strip().lower() or "usd",
        "download_url": str(row.get("download_url", "")).strip(),
        "uploaded_by": str(row.get("uploaded_by", "")).strip(),
        "uploaded_at": str(row.get("uploaded_at", "")).strip(),
        "signature_sha256": str(row.get("signature_sha256", "")).strip().lower(),
        "compatibility": _json_object(row.get("compatibility")),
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
    request = urllib.request.Request(
        f"{_supabase_url().rstrip('/')}/rest/v1/forge_account_identity?on_conflict=user_id",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8") if response is not None else ""
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8") if exc.fp is not None else ""
        raise RuntimeError(
            f"Failed to persist account identity via service-role REST: {raw or exc}"
        ) from exc
    except Exception as exc:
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
        reserved = _reserved_member_numbers()
        taken = {
            int(row.get("member_number", -1))
            for row in self._all_identity_records()
            if str(row.get("member_number", "")).strip()
        }
        candidate = 0
        while candidate in taken or candidate in reserved:
            candidate += 1
        return candidate

    def _is_reserved_username_owner(
        self,
        user_id: str,
        username: str,
        email: str,
    ) -> bool:
        token = _normalize_username(username)
        if token not in FORGE_RESERVED_USERNAMES:
            return False
        existing = self._identity_by_username(token)
        if (
            existing is not None
            and str(existing.get("user_id", "")).strip() == str(user_id).strip()
        ):
            return True
        reserved_email = _reserved_email_for_username(token)
        return bool(reserved_email) and str(email).strip().lower() == reserved_email

    def _can_claim_founding_reservation(self, user_id: str, reservation: Any) -> bool:
        username = str(getattr(reservation, "username", "")).strip().lower()
        member_number = int(getattr(reservation, "member_number", -1) or -1)
        username_owner = self._identity_by_username(username)
        if (
            username_owner is not None
            and str(username_owner.get("user_id", "")).strip() != str(user_id).strip()
        ):
            return False
        member_owner = self._identity_by_member_number(member_number)
        if (
            member_owner is not None
            and str(member_owner.get("user_id", "")).strip() != str(user_id).strip()
        ):
            return False
        return True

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
                if (
                    candidate in FORGE_RESERVED_USERNAMES
                    and not self._is_reserved_username_owner(user_id, candidate, email)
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
        if desired in FORGE_RESERVED_USERNAMES and not self._is_reserved_username_owner(
            "", desired, email
        ):
            raise PermissionError(f"Username '{desired}' is reserved.")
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
        reservation = _founding_reservation_for_email(email_token)
        founder = (
            reservation is not None
            and str(getattr(reservation, "username", "")).strip().lower() == "j"
        )
        now = _utc_now()

        if existing is None:
            if reservation is not None and self._can_claim_founding_reservation(
                token, reservation
            ):
                username = str(getattr(reservation, "username", "")).strip().lower()
                member_number = int(getattr(reservation, "member_number", 0) or 0)
            else:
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
        if founder:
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
                if (
                    desired in FORGE_RESERVED_USERNAMES
                    and not self._is_reserved_username_owner(
                        user_id,
                        desired,
                        str(current.get("email", "")).strip().lower(),
                    )
                ):
                    raise PermissionError(f"Username '{desired}' is reserved.")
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
            return []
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
