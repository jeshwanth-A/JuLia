"""Marketplace account, ownership, quota, and entitlement authority."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatch
import hashlib
import os
from pathlib import Path
from typing import Any, Dict

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services import auth_service as auth_state
from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.scope_tokens import normalize_project_scope_token
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_datetime(value: Any) -> datetime | None:
    token = str(value or "").strip()
    if not token:
        return None
    try:
        parsed = datetime.fromisoformat(token)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalize_project_id(project_id: Any) -> str | None:
    return normalize_project_scope_token(project_id)


DEFAULT_SPACE_STATE_KEY = "workspace_role"
DEFAULT_SPACE_STATE_VALUE = "default_space"
DEV_BYPASS_USER_IDS = {"local-owner", "buyer-local-user"}
DEFAULT_DEV_MAX_ACTIVE_PROJECTS = 50


def _project_state(project: Dict[str, Any] | None) -> Dict[str, Any]:
    payload = dict(project or {})
    state = payload.get("state")
    return dict(state) if isinstance(state, dict) else {}


def _is_default_space_project(project: Dict[str, Any] | None) -> bool:
    state = _project_state(project)
    return (
        str(state.get(DEFAULT_SPACE_STATE_KEY, "") or "").strip().lower()
        == DEFAULT_SPACE_STATE_VALUE
    )


def _filesystem_token(value: str) -> str:
    token = str(value or "").strip()
    if not token:
        return "anonymous"
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return digest[:24]


def _dev_project_limit_override(user_id: str) -> int | None:
    if auth_state.is_production_mode():
        return None
    if str(user_id or "").strip() not in DEV_BYPASS_USER_IDS:
        return None
    raw = str(os.getenv("JULIA_DEV_MAX_ACTIVE_PROJECTS", "")).strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            return DEFAULT_DEV_MAX_ACTIVE_PROJECTS
    return DEFAULT_DEV_MAX_ACTIVE_PROJECTS


@dataclass(frozen=True)
class UserRuntimeScope:
    user_id: str
    account_root: Path
    runtime_root: Path
    working_dir: Path
    exports_root: Path
    avatar_root: Path


class UploadPolicyViolation(PermissionError):
    def __init__(
        self,
        detail: str,
        *,
        status_code: int = 403,
        payload: Dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = int(status_code)
        self.payload = dict(payload or {})


def get_user_runtime_scope(user_id: str) -> UserRuntimeScope:
    token = str(user_id).strip()
    if not token:
        raise ValueError("user_id is required.")
    ensure_canonical_roots()
    account_root = USER_STATE_ROOT / "accounts" / _filesystem_token(token)
    runtime_root = account_root / "runtime"
    working_dir = account_root / "state"
    exports_root = account_root / "exports"
    avatar_root = account_root / "profile" / "avatars"
    for path in (account_root, runtime_root, working_dir, exports_root, avatar_root):
        path.mkdir(parents=True, exist_ok=True)
    return UserRuntimeScope(
        user_id=token,
        account_root=account_root,
        runtime_root=runtime_root,
        working_dir=working_dir,
        exports_root=exports_root,
        avatar_root=avatar_root,
    )


def get_scoped_context_store(
    user_id: str,
    *,
    project_id: str | None = None,
) -> ContextStore:
    scope = get_user_runtime_scope(user_id)
    return ContextStore(root=scope.runtime_root, project_id=_normalize_project_id(project_id))


def get_scoped_tool_manager(
    user_id: str,
    *,
    project_id: str | None = None,
) -> ToolManager:
    runtime = get_runtime()
    store = get_scoped_context_store(user_id, project_id=project_id)
    return ToolManager(
        project_id=store.project_id,
        context_store=store,
        working_dir=get_user_runtime_scope(user_id).working_dir,
        builder=runtime.current_builder(),
    )


class MarketplaceAccountService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()

    def _project_record(self, user_id: str, project_id: str) -> Dict[str, Any]:
        return self.persistence.get_project(user_id, project_id)

    def ensure_project_access(self, user_id: str, project_id: str | None) -> str | None:
        token = _normalize_project_id(project_id)
        if token is None:
            return None
        self._project_record(user_id, token)
        return token

    def scoped_context_store(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
    ) -> ContextStore:
        return get_scoped_context_store(
            user_id,
            project_id=self.ensure_project_access(user_id, project_id),
        )

    def scoped_tool_manager(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
    ) -> ToolManager:
        return get_scoped_tool_manager(
            user_id,
            project_id=self.ensure_project_access(user_id, project_id),
        )

    def _roles(self, current_user: Dict[str, Any] | None = None) -> list[str]:
        payload = current_user if isinstance(current_user, dict) else {}
        roles = payload.get("roles")
        if isinstance(roles, list):
            normalized = sorted(
                {
                    str(role).strip().lower()
                    for role in roles
                    if str(role).strip()
                }
            )
            return normalized or ["buyer"]
        return ["buyer"]

    def _effective_quota_policy(
        self,
        user_id: str,
        *,
        plan: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        plan_payload = plan if isinstance(plan, dict) else self.persistence.get_account_plan(user_id)
        plan_tier = str(plan_payload.get("plan_tier", "free")).strip().lower() or "free"
        policy = dict(self.persistence.get_quota_policy(plan_tier))
        overrides = plan_payload.get("quota_overrides")
        if isinstance(overrides, dict):
            for key, value in overrides.items():
                if key not in policy:
                    continue
                if key == "allowed_media_types" and isinstance(value, list):
                    policy[key] = [str(item).strip() for item in value if str(item).strip()]
                    continue
                if value is None:
                    continue
                policy[key] = value
        dev_project_limit = _dev_project_limit_override(user_id)
        if dev_project_limit is not None:
            current_limit = int(policy.get("max_active_projects", 3) or 3)
            policy["max_active_projects"] = max(current_limit, dev_project_limit)
        return policy

    def _effective_upload_policy(
        self,
        user_id: str,
        *,
        plan: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        plan_payload = plan if isinstance(plan, dict) else self.persistence.get_account_plan(user_id)
        plan_tier = str(plan_payload.get("plan_tier", "free")).strip().lower() or "free"
        policy = dict(self.persistence.get_upload_policy(plan_tier))
        quota_overrides = plan_payload.get("quota_overrides")
        if isinstance(quota_overrides, dict):
            if "max_file_size_bytes" in quota_overrides:
                policy["max_file_size_bytes"] = quota_overrides.get("max_file_size_bytes")
            if "allowed_media_types" in quota_overrides and isinstance(
                quota_overrides.get("allowed_media_types"), list
            ):
                policy["allowed_mime_types"] = [
                    str(item).strip()
                    for item in quota_overrides.get("allowed_media_types", [])
                    if str(item).strip()
                ]
            if "upload_rate_limit_count" in quota_overrides:
                policy["rate_limit_count"] = quota_overrides.get("upload_rate_limit_count")
            if "upload_rate_limit_window_seconds" in quota_overrides:
                policy["rate_limit_window_seconds"] = quota_overrides.get(
                    "upload_rate_limit_window_seconds"
                )
        upload_overrides = plan_payload.get("upload_policy_overrides")
        if isinstance(upload_overrides, dict):
            for key, value in upload_overrides.items():
                if key not in policy or value is None:
                    continue
                if key == "allowed_mime_types" and isinstance(value, list):
                    policy[key] = [str(item).strip() for item in value if str(item).strip()]
                    continue
                policy[key] = value
        return policy

    def _active_project_count(self, user_id: str) -> int:
        rows = self.persistence.list_projects(user_id, include_archived=False)
        return sum(1 for row in rows if not _is_default_space_project(row))

    def _managed_storage_bytes(self, user_id: str) -> int:
        scope = get_user_runtime_scope(user_id)
        total = 0
        if not scope.runtime_root.exists():
            return 0
        for path in scope.runtime_root.rglob("*"):
            if not path.is_file():
                continue
            name = path.name.lower()
            if name.endswith(".json"):
                continue
            try:
                total += int(path.stat().st_size)
            except OSError:
                continue
        return max(0, total)

    def refresh_quota_snapshot(self, user_id: str) -> Dict[str, Any]:
        snapshot = self.persistence.get_quota_snapshot(user_id)
        reset_at = _parse_datetime(snapshot.get("daily_upload_reset_at"))
        now = datetime.now(timezone.utc)
        daily_upload_bytes = int(snapshot.get("daily_upload_bytes", 0) or 0)
        if reset_at is None or now - reset_at >= timedelta(days=1):
            daily_upload_bytes = 0
            reset_token = _utc_now()
        else:
            reset_token = str(snapshot.get("daily_upload_reset_at", "")).strip() or _utc_now()
        return self.persistence.upsert_quota_snapshot(
            user_id,
            {
                "storage_used_bytes": self._managed_storage_bytes(user_id),
                "active_project_count": self._active_project_count(user_id),
                "daily_upload_bytes": daily_upload_bytes,
                "daily_upload_reset_at": reset_token,
            },
        )

    def ensure_can_create_project(self, user_id: str) -> Dict[str, Any]:
        plan = self.persistence.get_account_plan(user_id)
        limits = self._effective_quota_policy(user_id, plan=plan)
        active_count = self._active_project_count(user_id)
        if active_count >= int(limits.get("max_active_projects", 3) or 3):
            raise UploadPolicyViolation(
                "Active project limit reached for this account.",
                status_code=403,
                payload={
                    "allowed": False,
                    "reason": "project_limit_reached",
                    "active_project_count": active_count,
                    "max_active_projects": int(
                        limits.get("max_active_projects", 3) or 3
                    ),
                },
            )
        return {
            "plan": plan,
            "limits": limits,
            "active_project_count": active_count,
        }

    def ensure_can_activate_project(self, user_id: str, project_id: str) -> None:
        project = self._project_record(user_id, project_id)
        if not project.get("archived_at"):
            return
        self.ensure_can_create_project(user_id)

    def _upload_attempts_within_window(
        self,
        user_id: str,
        *,
        window_seconds: int,
    ) -> tuple[int, int]:
        now = datetime.now(timezone.utc)
        attempts = 0
        oldest_within_window: datetime | None = None
        for row in self.persistence.list_usage_metering_events(
            user_id,
            limit=500,
            resource_type="upload",
        ):
            created_at = _parse_datetime(row.get("created_at"))
            if created_at is None or (now - created_at).total_seconds() > window_seconds:
                continue
            attempts += 1
            if oldest_within_window is None or created_at < oldest_within_window:
                oldest_within_window = created_at
        retry_after = 0
        if oldest_within_window is not None:
            retry_after = max(
                0,
                window_seconds - int((now - oldest_within_window).total_seconds()),
            )
        return attempts, retry_after

    def _mime_allowed(self, allowed_patterns: list[str], content_type: str) -> bool:
        token = str(content_type or "").strip().lower() or "application/octet-stream"
        if not allowed_patterns:
            return True
        for pattern in allowed_patterns:
            candidate = str(pattern or "").strip().lower()
            if not candidate:
                continue
            if candidate == "*/*":
                return True
            if fnmatch(token, candidate):
                return True
        return False

    def _record_abuse_violation(self, user_id: str, reason: str, threshold: int) -> Dict[str, Any]:
        state = self.persistence.get_abuse_enforcement_state(user_id)
        history = list(state.get("escalation_history", []) or [])
        history.append({"reason": str(reason).strip(), "at": _utc_now()})
        count = len(history)
        next_state = "normal"
        if count >= max(1, threshold) * 3:
            next_state = "suspended"
        elif count >= max(1, threshold) * 2:
            next_state = "throttled"
        elif count >= max(1, threshold):
            next_state = "warned"
        severity_rank = {
            "normal": 0,
            "warned": 1,
            "throttled": 2,
            "suspended": 3,
            "banned": 4,
        }
        current_state = str(state.get("state", "normal")).strip().lower() or "normal"
        if severity_rank.get(current_state, 0) > severity_rank.get(next_state, 0):
            next_state = current_state
        updates: Dict[str, Any] = {
            "state": next_state,
            "reason": str(reason).strip(),
            "escalation_history": history,
        }
        if next_state != "normal":
            updates["enforced_at"] = _utc_now()
        return self.persistence.upsert_abuse_enforcement_state(user_id, updates)

    def check_upload(
        self,
        user_id: str,
        *,
        file_name: str,
        content_type: str,
        size_bytes: int,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        self.ensure_project_access(user_id, project_id)
        requested_size = max(0, int(size_bytes or 0))
        plan = self.persistence.get_account_plan(user_id)
        plan_tier = str(plan.get("plan_tier", "free")).strip().lower() or "free"
        quota_policy = self._effective_quota_policy(user_id, plan=plan)
        upload_policy = self._effective_upload_policy(user_id, plan=plan)
        abuse_state = self.persistence.get_abuse_enforcement_state(user_id)
        snapshot = self.refresh_quota_snapshot(user_id)

        status_code = 200
        allowed = True
        detail = "Upload accepted."
        reason = "allowed"
        retry_after_seconds = 0

        state_token = str(abuse_state.get("state", "normal")).strip().lower() or "normal"
        if state_token in {"suspended", "banned"}:
            allowed = False
            status_code = 403
            detail = "Writes are blocked for this account."
            reason = "account_write_blocked"

        max_file_size = int(
            upload_policy.get(
                "max_file_size_bytes",
                quota_policy.get("max_file_size_bytes", 0),
            )
            or 0
        )
        if allowed and requested_size > max_file_size:
            allowed = False
            status_code = 413
            detail = "File exceeds the account upload size limit."
            reason = "file_too_large"

        allowed_mime_types = list(upload_policy.get("allowed_mime_types") or [])
        if allowed and not self._mime_allowed(allowed_mime_types, content_type):
            allowed = False
            status_code = 415
            detail = "File type is not allowed for this account."
            reason = "mime_type_blocked"

        if allowed:
            storage_cap = int(quota_policy.get("max_storage_bytes", 0) or 0)
            if int(snapshot.get("storage_used_bytes", 0) or 0) + requested_size > storage_cap:
                allowed = False
                status_code = 403
                detail = "Storage quota is exhausted for this account."
                reason = "storage_full"

        if allowed:
            bandwidth_cap = int(
                quota_policy.get("max_upload_bandwidth_day_bytes", 0) or 0
            )
            if int(snapshot.get("daily_upload_bytes", 0) or 0) + requested_size > bandwidth_cap:
                allowed = False
                status_code = 403
                detail = "Daily upload bandwidth quota is exhausted."
                reason = "daily_bandwidth_exceeded"

        rate_limit_count = int(upload_policy.get("rate_limit_count", 0) or 0)
        rate_limit_window_seconds = int(
            upload_policy.get("rate_limit_window_seconds", 300) or 300
        )
        if state_token == "throttled":
            rate_limit_count = max(1, rate_limit_count // 2)

        attempts, retry_after_seconds = self._upload_attempts_within_window(
            user_id,
            window_seconds=rate_limit_window_seconds,
        )
        if allowed and attempts >= rate_limit_count:
            allowed = False
            status_code = 429
            detail = "Upload rate limit exceeded for this account."
            reason = "rate_limited"

        threshold = int(upload_policy.get("abuse_escalation_threshold", 5) or 5)
        if not allowed and reason in {
            "file_too_large",
            "mime_type_blocked",
            "daily_bandwidth_exceeded",
            "rate_limited",
        }:
            abuse_state = self._record_abuse_violation(user_id, reason, threshold)
        else:
            abuse_state = self.persistence.get_abuse_enforcement_state(user_id)

        return {
            "allowed": allowed,
            "detail": detail,
            "reason": reason,
            "status_code": status_code,
            "retry_after_seconds": retry_after_seconds,
            "file_name": str(file_name or "").strip(),
            "content_type": str(content_type or "").strip() or "application/octet-stream",
            "size_bytes": requested_size,
            "project_id": _normalize_project_id(project_id),
            "plan_tier": plan_tier,
            "quota_snapshot": snapshot,
            "quota_policy": quota_policy,
            "upload_policy": upload_policy,
            "abuse_state": abuse_state,
        }

    def enforce_upload(
        self,
        user_id: str,
        *,
        file_name: str,
        content_type: str,
        size_bytes: int,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        payload = self.check_upload(
            user_id,
            file_name=file_name,
            content_type=content_type,
            size_bytes=size_bytes,
            project_id=project_id,
        )
        if not payload["allowed"]:
            raise UploadPolicyViolation(
                str(payload.get("detail", "Upload is not allowed.")),
                status_code=int(payload.get("status_code", 403) or 403),
                payload=payload,
            )
        return payload

    def record_managed_upload(
        self,
        user_id: str,
        *,
        size_bytes: int,
        project_id: str | None = None,
        event_source: str = "api_runtime",
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self.persistence.append_usage_metering_event(
            user_id,
            {
                "resource_type": "upload",
                "delta_bytes": max(0, int(size_bytes or 0)),
                "delta_count": 1,
                "project_id": _normalize_project_id(project_id),
                "event_source": event_source,
                "metadata": dict(metadata or {}),
            },
        )
        snapshot = self.refresh_quota_snapshot(user_id)
        updated_daily_bytes = int(snapshot.get("daily_upload_bytes", 0) or 0) + max(
            0, int(size_bytes or 0)
        )
        return self.persistence.upsert_quota_snapshot(
            user_id,
            {
                "daily_upload_bytes": updated_daily_bytes,
            },
        )

    def record_storage_refresh(self, user_id: str) -> Dict[str, Any]:
        return self.refresh_quota_snapshot(user_id)

    def get_profile(
        self,
        user_id: str,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        payload = current_user if isinstance(current_user, dict) else {}
        profile = self.persistence.get_marketplace_user_profile(
            user_id,
            email=str(payload.get("email", "")).strip(),
            name=str(payload.get("name", "")).strip(),
        )
        # SQLite keeps the canonical forge name in account_identities. The
        # marketplace profile store is an auxiliary store in local dev, so
        # never let its stale profile shadow the identity record.
        identity = self.persistence.get_account_identity(
            user_id,
            email=str(payload.get("email", "")).strip(),
            display_name=str(payload.get("name", "")).strip(),
        )
        for key in (
            "username",
            "forge_name",
            "forge_name_set_at",
            "username_last_changed_at",
            "username_can_change_at",
            "member_number",
        ):
            if key in identity:
                profile[key] = identity[key]
        profile["needs_forge_name"] = not bool(
            str(identity.get("forge_name", "")).strip()
        )
        display_name = str(profile.get("display_name", "")).strip() or str(
            payload.get("name", "")
        ).strip()
        profile["display_name"] = display_name
        profile["email"] = str(profile.get("email", "")).strip().lower() or str(
            payload.get("email", "")
        ).strip().lower()
        profile["roles"] = self._roles(payload)
        profile["is_admin"] = "admin" in profile["roles"]
        profile["is_seller"] = "seller" in profile["roles"]
        return profile

    def update_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        allowed_fields = {"username", "display_name", "avatar_url", "bio"}
        sanitized = {
            key: changes.get(key)
            for key in allowed_fields
            if key in changes
        }
        profile = self.persistence.upsert_marketplace_user_profile(user_id, sanitized)
        return self.get_profile(user_id, current_user=current_user or profile)

    def set_forge_name(
        self,
        user_id: str,
        forge_name: str,
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self.persistence.set_forge_name(user_id, forge_name)
        return self.get_profile(user_id, current_user=current_user)

    def upload_avatar(
        self,
        user_id: str,
        *,
        file_name: str,
        content_type: str,
        size_bytes: int,
    ) -> Dict[str, Any]:
        self.enforce_upload(
            user_id,
            file_name=file_name,
            content_type=content_type,
            size_bytes=size_bytes,
        )
        scope = get_user_runtime_scope(user_id)
        safe_name = Path(str(file_name or "avatar")).name or "avatar"
        avatar_path = scope.avatar_root / safe_name
        avatar_url = f"/api/account/profile/avatar/{_filesystem_token(user_id)}/{safe_name}"
        self.persistence.upsert_marketplace_user_profile(
            user_id,
            {"avatar_url": avatar_url},
        )
        self.record_managed_upload(
            user_id,
            size_bytes=size_bytes,
            event_source="avatar_upload",
            metadata={"avatar_path": str(avatar_path)},
        )
        return {
            "uploaded": True,
            "avatar_url": avatar_url,
            "path": str(avatar_path),
        }

    def list_sessions(self, user_id: str) -> Dict[str, Any]:
        sessions = auth_state.list_security_sessions(user_id)
        return {"count": len(sessions), "sessions": sessions}

    def revoke_session(self, user_id: str, session_id: str) -> Dict[str, Any]:
        revoked = auth_state.revoke_security_session(user_id, session_id)
        if not revoked:
            raise KeyError(f"Unknown session '{session_id}'")
        return {"session_id": str(session_id).strip(), "revoked": True}

    def get_billing_state(self, user_id: str) -> Dict[str, Any]:
        plan = self.persistence.get_account_plan(user_id)
        billing = self.persistence.get_plan_billing_state(user_id)
        return {
            "plan": plan,
            "billing_state": billing,
        }

    def get_receipts(
        self,
        user_id: str,
        *,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        rows = self.persistence.list_marketplace_receipts(
            user_id,
            limit=max(1, page) * max(1, min(int(per_page or 20), 100)),
        )
        per_page_value = max(1, min(int(per_page or 20), 100))
        page_value = max(1, int(page or 1))
        start = (page_value - 1) * per_page_value
        end = start + per_page_value
        return {
            "page": page_value,
            "per_page": per_page_value,
            "total": len(rows),
            "receipts": rows[start:end],
        }

    def get_billing_portal_url(self, user_id: str) -> Dict[str, Any]:
        billing = self.persistence.get_plan_billing_state(user_id)
        enabled = bool(str(billing.get("stripe_customer_id", "")).strip())
        return {
            "available": enabled,
            "url": "",
        }

    def get_spend_summary(self, user_id: str) -> Dict[str, Any]:
        receipts = self.persistence.list_marketplace_receipts(user_id, limit=200)
        provider_estimates = self.persistence.list_provider_usage_estimates(user_id, limit=200)
        marketplace_cents = sum(int(item.get("total_cents", 0) or 0) for item in receipts)
        refunded_cents = sum(int(item.get("refunded_cents", 0) or 0) for item in receipts)
        byok_cents = sum(
            int(item.get("estimated_cost_cents", 0) or 0) for item in provider_estimates
        )
        return {
            "marketplace_billed_cents": marketplace_cents,
            "marketplace_refunded_cents": refunded_cents,
            "marketplace_net_cents": max(0, marketplace_cents - refunded_cents),
            "marketplace_receipt_count": len(receipts),
            "byok_estimated_cents": byok_cents,
            "byok_estimates_are_authoritative": False,
        }

    def get_usage_summary(self, user_id: str) -> Dict[str, Any]:
        snapshot = self.refresh_quota_snapshot(user_id)
        provider_estimates = self.persistence.list_provider_usage_estimates(user_id, limit=20)
        return {
            "quota_snapshot": snapshot,
            "provider_usage_estimates": provider_estimates,
            "spend_summary": self.get_spend_summary(user_id),
        }

    def get_limits(self, user_id: str) -> Dict[str, Any]:
        plan = self.persistence.get_account_plan(user_id)
        return {
            "plan": plan,
            "quota_policy": self._effective_quota_policy(user_id, plan=plan),
            "upload_policy": self._effective_upload_policy(user_id, plan=plan),
            "abuse_state": self.persistence.get_abuse_enforcement_state(user_id),
            "spend_summary": self.get_spend_summary(user_id),
        }

    def get_project_settings(self, user_id: str, project_id: str) -> Dict[str, Any]:
        self.ensure_project_access(user_id, project_id)
        return self.persistence.get_marketplace_project_settings(user_id, project_id)

    def update_project_settings(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        self.ensure_project_access(user_id, project_id)
        sanitized: Dict[str, Any] = {}
        if "default_model" in changes:
            sanitized["default_model"] = str(changes.get("default_model", "")).strip()
        if "default_agent" in changes:
            sanitized["default_agent"] = str(changes.get("default_agent", "")).strip()
        if "theme" in changes:
            sanitized["theme"] = str(changes.get("theme", "")).strip()
        if "package_activation" in changes:
            raw = changes.get("package_activation") or []
            if not isinstance(raw, list):
                raise ValueError("package_activation must be a list.")
            sanitized["package_activation"] = [
                str(item).strip() for item in raw if str(item).strip()
            ]
        if "archive_state" in changes:
            archive_state = str(changes.get("archive_state", "")).strip().lower()
            if archive_state not in {"active", "archived"}:
                raise ValueError("archive_state must be 'active' or 'archived'.")
            project = self._project_record(user_id, project_id)
            currently_archived = bool(project.get("archived_at"))
            if archive_state == "active" and currently_archived:
                self.ensure_can_activate_project(user_id, project_id)
                self.persistence.update_project(user_id, project_id, {"archived_at": ""})
            elif archive_state == "archived" and not currently_archived:
                self.persistence.update_project(
                    user_id,
                    project_id,
                    {"archived_at": _utc_now()},
                )
            sanitized["archive_state"] = archive_state
        updated = self.persistence.upsert_marketplace_project_settings(
            user_id,
            project_id,
            sanitized,
        )
        self.refresh_quota_snapshot(user_id)
        return updated

    def get_budget_policy(self, user_id: str, project_id: str) -> Dict[str, Any]:
        self.ensure_project_access(user_id, project_id)
        return self.persistence.get_project_budget_policy(user_id, project_id)

    def update_budget_policy(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        self.ensure_project_access(user_id, project_id)
        sanitized: Dict[str, Any] = {}
        for key in ("spend_warning_cents", "hard_cap_cents"):
            if key in changes:
                sanitized[key] = max(0, int(changes.get(key, 0) or 0))
        for key in ("notification_email", "notification_in_app"):
            if key in changes:
                sanitized[key] = bool(changes.get(key))
        return self.persistence.upsert_project_budget_policy(
            user_id,
            project_id,
            sanitized,
        )

    def list_entitlements(self, user_id: str) -> Dict[str, Any]:
        rows = self.persistence.list_entitlements(user_id)
        return {"count": len(rows), "entitlements": rows}

    def has_package_access(
        self,
        user_id: str,
        *,
        listing_id: str,
        listing_metadata: Dict[str, Any] | None = None,
    ) -> bool:
        metadata = dict(listing_metadata or {})
        price_cents = max(0, int(metadata.get("price_cents", 0) or 0))
        seller_user_id = str(metadata.get("seller_user_id", "")).strip()
        if seller_user_id and seller_user_id == str(user_id).strip():
            return True
        if price_cents <= 0:
            return True
        return self.persistence.has_active_entitlement(user_id, listing_id)
