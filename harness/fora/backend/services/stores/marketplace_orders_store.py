"""Marketplace orders, receipts, payments, and entitlements persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class MarketplaceOrdersStore(StoreBase):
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
        try:
            response = (
                self._client.table("marketplace_order")
                .select("*")
                .eq("id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to load marketplace order: {exc}") from exc
        rows = response.data or []
        if not rows:
            raise KeyError(f"Unknown order '{token}'")
        return _json_object(rows[0])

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
        try:
            response = self._client.table("marketplace_order").upsert(payload).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to save marketplace order: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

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
