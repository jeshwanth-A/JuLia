"""Marketplace seller, Stripe, and payout persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class MarketplaceSellerStore(StoreBase):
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

    def list_seller_profiles(self, *, limit: int = 50) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_SELLER_PROFILES.values()]
            rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
            return rows[: max(1, int(limit or 50))]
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
