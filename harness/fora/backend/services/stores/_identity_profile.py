"""Marketplace-profile mixin for the identity store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.forge_config import (
    FORGE_PRODUCT_NAME,
    FORGE_USERNAME_CHANGE_COOLDOWN_DAYS,
)
from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class IdentityProfileMixin:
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
