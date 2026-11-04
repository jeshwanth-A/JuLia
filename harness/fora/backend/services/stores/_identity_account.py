"""Account plan, quota, and abuse mixin for the identity store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class IdentityAccountMixin:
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
            try:
                response = (
                    self._client.table("plan_billing_state")
                    .upsert(default_payload, on_conflict="user_id")
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to initialize billing state: {exc}") from exc
            rows = response.data or []
            return _json_object(rows[0]) if rows else deepcopy(default_payload)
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

    def list_abuse_enforcement_states(
        self,
        *,
        state: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_state = str(state or "").strip().lower()
        if self._client is not None:
            query = self._client.table("abuse_enforcement_state").select("*")
            if expected_state:
                query = query.eq("state", expected_state)
            try:
                response = (
                    query.order("updated_at", desc=True)
                    .limit(max(1, int(limit or 50)))
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to list abuse states: {exc}") from exc
            return [_json_object(row) for row in (response.data or [])]
        with _LOCAL_LOCK:
            rows = [deepcopy(row) for row in _LOCAL_ABUSE_ENFORCEMENT_STATES.values()]
        if expected_state:
            rows = [
                row
                for row in rows
                if str(row.get("state", "")).strip().lower() == expected_state
            ]
        rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]
