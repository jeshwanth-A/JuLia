"""Core account identity mixin for the identity store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from datetime import timedelta

from harness.fora.backend.forge_config import (
    FORGE_ADMIN_EMAIL,
    FORGE_PRODUCT_NAME,
    FORGE_USERNAME_CHANGE_COOLDOWN_DAYS,
    format_card_title,
)
from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class IdentityCoreMixin:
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
            raw = row.get("member_number")
            if raw in (None, ""):
                continue
            if int(raw) == target:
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
            int(row["member_number"])
            for row in self._all_identity_records()
            if row.get("member_number") not in (None, "")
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
                if suffix == 0:
                    candidate = base[:32].rstrip("-")
                else:
                    tail = f"-{suffix + 1}"
                    candidate = f"{base[: 32 - len(tail)].rstrip('-')}{tail}"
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
        if email_token == FORGE_ADMIN_EMAIL.strip().lower():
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
