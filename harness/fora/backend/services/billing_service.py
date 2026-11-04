"""Billing service with optional Stripe integration and local fallback."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import os
from threading import RLock
from typing import Any, Dict, Set
import uuid

from harness.fora.backend.adapters.stripe_adapter import (
    construct_stripe_event,
    get_stripe_client,
)
from harness.fora.backend.services.auth_service import grant_user_role
from harness.fora.backend.services.marketplace_ops_support import MarketplaceOperationsRecorder
from harness.fora.backend.services.persistence_service import PersistenceService


_BILLING_LOCK = RLock()
_SUBSCRIPTIONS: Dict[str, Dict[str, Any]] = {}
_PURCHASES: Dict[str, Set[str]] = {}
_CHECKOUTS: Dict[str, Dict[str, Any]] = {}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _stripe_module() -> Any | None:
    key = str(os.getenv("STRIPE_SECRET_KEY", "")).strip()
    return get_stripe_client(key)


def _stripe_secret_key() -> str:
    return str(os.getenv("STRIPE_SECRET_KEY", "")).strip()


def _webhook_secret() -> str:
    return str(os.getenv("STRIPE_WEBHOOK_SECRET", "")).strip()


def _require_stripe_checkout_ready(action: str) -> None:
    if _is_production_mode() and not _stripe_secret_key():
        raise RuntimeError(
            f"Stripe credentials are required in production to {action}."
        )
    if _is_production_mode() and _stripe_module() is None:
        raise RuntimeError(
            f"Stripe client is unavailable in production to {action}."
        )


def _resolve_webhook_secret() -> str:
    secret = _webhook_secret()
    if secret:
        return secret
    if _is_production_mode():
        raise RuntimeError(
            "Stripe credentials are required in production: missing STRIPE_WEBHOOK_SECRET."
        )
    return "whsec_mock"


def _stripe_price_id(plan_id: str) -> str:
    token = str(plan_id).strip().upper().replace("-", "_")
    if not token:
        return ""
    return str(os.getenv(f"STRIPE_PRICE_ID_{token}", "")).strip()


def _success_url() -> str:
    return str(
        os.getenv("STRIPE_CHECKOUT_SUCCESS_URL")
        or os.getenv("WEB_BASE_URL")
        or "http://localhost:3000/plugins?checkout=success"
    ).strip()


def _cancel_url() -> str:
    return str(
        os.getenv("STRIPE_CHECKOUT_CANCEL_URL")
        or os.getenv("WEB_BASE_URL")
        or "http://localhost:3000/plugins?checkout=cancelled"
    ).strip()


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


def validate_billing_guardrails() -> None:
    if not _is_production_mode():
        return
    if not _stripe_secret_key():
        raise RuntimeError(
            "Stripe credentials are required in production: missing STRIPE_SECRET_KEY."
        )
    if not _webhook_secret():
        raise RuntimeError(
            "Stripe credentials are required in production: missing STRIPE_WEBHOOK_SECRET."
        )


def _subscription_snapshot(user_id: str) -> Dict[str, Any]:
    with _BILLING_LOCK:
        payload = deepcopy(_SUBSCRIPTIONS.get(user_id, {}))
        purchased = sorted(_PURCHASES.get(user_id, set()))
    if not payload:
        payload = {
            "user_id": user_id,
            "plan_id": None,
            "status": "inactive",
            "provider": None,
            "started_at": None,
            "current_period_end": None,
        }
    payload["purchased_plugin_ids"] = purchased
    return payload


class BillingService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()
        self.ops_recorder = MarketplaceOperationsRecorder()

    def get_seller_onboarding(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        seller_profile = self.persistence.upsert_seller_profile(token, {})
        seller_id = str(seller_profile.get("id", "")).strip()
        stripe_account = self.persistence.get_seller_stripe_account(seller_id)
        onboarding_status = (
            str(stripe_account.get("onboarding_status", "pending")).strip().lower()
            or "pending"
        )
        can_receive_payouts = (
            onboarding_status == "active"
            and bool(stripe_account.get("charges_enabled", False))
            and bool(stripe_account.get("payouts_enabled", False))
        )
        return {
            "seller_profile": seller_profile,
            "seller_id": seller_id,
            "stripe_account": stripe_account,
            "onboarding_url": str(stripe_account.get("onboarding_url", "")).strip(),
            "can_receive_payouts": can_receive_payouts,
        }

    def create_seller_onboarding(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        validate_billing_guardrails()
        grant_user_role(token, "seller")

        seller_profile = self.persistence.upsert_seller_profile(token, {})
        seller_id = str(seller_profile.get("id", "")).strip()
        existing = self.persistence.get_seller_stripe_account(seller_id)
        existing_account_id = str(existing.get("stripe_account_id", "")).strip()
        stripe_module = _stripe_module()
        provider = "mock"
        onboarding_url = str(existing.get("onboarding_url", "")).strip()

        if stripe_module is not None:
            provider = "stripe"
            stripe_account_id = existing_account_id
            if not stripe_account_id:
                try:
                    account = stripe_module.Account.create(
                        type="express",
                        metadata={"seller_user_id": token, "seller_id": seller_id},
                    )
                except Exception as exc:
                    raise RuntimeError(
                        f"Stripe seller onboarding failed: {exc}"
                    ) from exc
                stripe_account_id = str(getattr(account, "id", "")).strip()
            try:
                account_link = stripe_module.AccountLink.create(
                    account=stripe_account_id,
                    refresh_url=_cancel_url(),
                    return_url=_success_url(),
                    type="account_onboarding",
                )
                onboarding_url = str(getattr(account_link, "url", "")).strip()
            except Exception as exc:
                raise RuntimeError(
                    f"Stripe seller onboarding link failed: {exc}"
                ) from exc
        else:
            if _is_production_mode():
                raise RuntimeError(
                    "Stripe credentials are required in production to create seller onboarding."
                )
            stripe_account_id = (
                existing_account_id or f"acct_mock_{uuid.uuid4().hex[:16]}"
            )
            if not onboarding_url:
                onboarding_url = (
                    f"{_success_url()}{'&' if '?' in _success_url() else '?'}seller_onboarding={stripe_account_id}"
                )

        saved_account = self.persistence.upsert_seller_stripe_account(
            seller_id,
            {
                "stripe_account_id": stripe_account_id,
                "provider": provider,
                "onboarding_status": str(
                    existing.get("onboarding_status", "pending") or "pending"
                )
                .strip()
                .lower()
                or "pending",
                "charges_enabled": bool(existing.get("charges_enabled", False)),
                "payouts_enabled": bool(existing.get("payouts_enabled", False)),
                "details_submitted": bool(existing.get("details_submitted", False)),
                "capabilities": dict(existing.get("capabilities", {}))
                if isinstance(existing.get("capabilities"), dict)
                else {},
                "onboarding_url": onboarding_url,
            },
        )
        self.ops_recorder.audit_action(
            actor_user_id=token,
            actor_role="seller",
            action_type="seller_onboarding_link_created",
            target_type="seller_stripe_account",
            target_id=stripe_account_id,
            metadata={
                "seller_id": seller_id,
                "provider": provider,
                "onboarding_url": onboarding_url,
            },
        )
        return {
            "seller_profile": seller_profile,
            "seller_id": seller_id,
            "stripe_account": saved_account,
            "onboarding_url": onboarding_url,
            "can_receive_payouts": False,
        }

    def get_subscription(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        return _subscription_snapshot(token)

    def _order_for_payment_intent(self, payment_intent_id: str) -> Dict[str, Any] | None:
        token = str(payment_intent_id).strip()
        if not token:
            return None
        for row in self.persistence.list_marketplace_orders(limit=500):
            if str(row.get("stripe_payment_intent_id", "")).strip() == token:
                return row
        return None

    def _order_for_checkout_session(self, checkout_session_id: str) -> Dict[str, Any] | None:
        token = str(checkout_session_id).strip()
        if not token:
            return None
        for row in self.persistence.list_marketplace_orders(limit=500):
            if (
                str(row.get("stripe_checkout_session_id", "")).strip() == token
                or str(row.get("pending_checkout_session_id", "")).strip() == token
            ):
                return row
        return None

    def _payout_for_transfer(self, transfer_id: str) -> Dict[str, Any] | None:
        token = str(transfer_id).strip()
        if not token:
            return None
        for row in self.persistence.list_payout_ledger_entries(limit=500):
            if str(row.get("stripe_transfer_id", "")).strip() == token:
                return row
        return None

    def _payment_event_exists(self, order_id: str, event_id: str) -> bool:
        order_token = str(order_id).strip()
        event_token = str(event_id).strip()
        if not order_token or not event_token:
            return False
        return any(
            str(row.get("id", "")).strip() == event_token
            for row in self.persistence.list_payment_events(order_token)
        )

    def _plugin_checkout_context(
        self,
        *,
        plugin_id: str,
        amount_cents: int,
        currency: str,
        fallback_order: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        fallback = fallback_order if isinstance(fallback_order, dict) else {}
        try:
            listing = self.persistence.get_plugin_marketplace_item(plugin_id)
        except KeyError:
            listing = {}
        seller_user_id = str(
            listing.get("seller_user_id", fallback.get("seller_user_id", ""))
        ).strip()
        seller_display_name = str(
            listing.get(
                "seller_display_name",
                fallback.get("seller_display_name", listing.get("uploaded_by", "")),
            )
        ).strip()
        finance_state = (
            dict(listing.get("finance_state", {}))
            if isinstance(listing.get("finance_state"), dict)
            else {}
        )
        platform_fee_bps = int(finance_state.get("platform_fee_bps", 500) or 500)
        platform_fee_cents = max(0, (int(amount_cents) * platform_fee_bps) // 10_000)
        seller_profile = (
            self.persistence.upsert_seller_profile(seller_user_id, {})
            if seller_user_id
            else {}
        )
        return {
            "listing": listing,
            "seller_user_id": seller_user_id,
            "seller_display_name": seller_display_name,
            "seller_id": str(seller_profile.get("id", "")).strip(),
            "platform_fee_cents": platform_fee_cents,
            "currency": str(currency).strip().lower() or "usd",
            "amount_cents": int(amount_cents),
        }

    def _finalize_plugin_checkout(
        self,
        *,
        order_id: str,
        user_id: str,
        plugin_id: str,
        amount_cents: int,
        currency: str,
        checkout_session_id: str = "",
        payment_intent_id: str = "",
        event_id: str = "",
        event_type: str = "",
    ) -> Dict[str, Any]:
        existing_order = self.persistence.get_marketplace_order(order_id)
        context = self._plugin_checkout_context(
            plugin_id=plugin_id or str(existing_order.get("plugin_id", "")).strip(),
            amount_cents=int(amount_cents or existing_order.get("total_cents", 0) or 0),
            currency=str(currency or existing_order.get("currency", "usd")).strip()
            or "usd",
            fallback_order=existing_order,
        )
        finalized_order = self.persistence.upsert_marketplace_order(
            order_id,
            {
                **existing_order,
                "buyer_user_id": user_id or str(existing_order.get("buyer_user_id", "")).strip(),
                "seller_user_id": context["seller_user_id"]
                or str(existing_order.get("seller_user_id", "")).strip(),
                "seller_display_name": context["seller_display_name"]
                or str(existing_order.get("seller_display_name", "")).strip(),
                "primary_listing_plugin_id": plugin_id
                or str(existing_order.get("primary_listing_plugin_id", "")).strip(),
                "plugin_id": plugin_id or str(existing_order.get("plugin_id", "")).strip(),
                "status": "completed",
                "currency": context["currency"],
                "total_cents": context["amount_cents"],
                "receipt_grade": True,
                "stripe_payment_intent_id": payment_intent_id
                or str(existing_order.get("stripe_payment_intent_id", "")).strip(),
                "stripe_checkout_session_id": checkout_session_id
                or str(existing_order.get("stripe_checkout_session_id", "")).strip(),
                "pending_checkout_session_id": "",
                "order_lines": existing_order.get("order_lines")
                or [
                    {
                        "listing_plugin_id": plugin_id,
                        "amount_cents": context["amount_cents"],
                        "currency": context["currency"],
                    }
                ],
            },
        )
        if event_id and not self._payment_event_exists(order_id, event_id):
            self.persistence.append_payment_event(
                order_id,
                {
                    "id": event_id,
                    "type": event_type,
                    "metadata": {
                        "checkout_session_id": checkout_session_id,
                        "payment_intent_id": payment_intent_id,
                    },
                },
            )
        entitlement = self.persistence.upsert_entitlement(
            user_id or str(finalized_order.get("buyer_user_id", "")).strip(),
            plugin_id or str(finalized_order.get("plugin_id", "")).strip(),
            {
                "order_id": order_id,
                "status": "active",
                "granted_at": _utc_now(),
                "revoked_at": None,
                "revoke_reason": "",
            },
        )
        payout = self.persistence.upsert_payout_ledger_entry(
            order_id,
            context["seller_id"],
            {
                "seller_user_id": context["seller_user_id"]
                or str(finalized_order.get("seller_user_id", "")).strip(),
                "gross_cents": context["amount_cents"],
                "platform_fee_cents": int(context["platform_fee_cents"]),
                "refund_amount_cents": 0,
                "net_cents": max(
                    0,
                    int(context["amount_cents"]) - int(context["platform_fee_cents"]),
                ),
                "payout_status": "pending",
            },
        )
        with _BILLING_LOCK:
            _PURCHASES.setdefault(
                user_id or str(finalized_order.get("buyer_user_id", "")).strip(),
                set(),
            ).add(plugin_id or str(finalized_order.get("plugin_id", "")).strip())
            if checkout_session_id:
                _CHECKOUTS.setdefault(checkout_session_id, {}).update(
                    {
                        "type": "plugin_purchase",
                        "user_id": user_id
                        or str(finalized_order.get("buyer_user_id", "")).strip(),
                        "plugin_id": plugin_id
                        or str(finalized_order.get("plugin_id", "")).strip(),
                        "order_id": order_id,
                        "status": "completed",
                        "payment_intent_id": payment_intent_id,
                    }
                )
        return {
            "order": finalized_order,
            "entitlement": entitlement,
            "payout": payout,
        }

    def _fail_plugin_checkout(
        self,
        *,
        order_id: str,
        payment_intent_id: str = "",
        event_id: str = "",
        event_type: str = "",
    ) -> Dict[str, Any]:
        existing_order = self.persistence.get_marketplace_order(order_id)
        failed_order = self.persistence.upsert_marketplace_order(
            order_id,
            {
                **existing_order,
                "status": "failed"
                if str(existing_order.get("status", "")).strip().lower() == "pending"
                else str(existing_order.get("status", "")).strip().lower(),
                "stripe_payment_intent_id": payment_intent_id
                or str(existing_order.get("stripe_payment_intent_id", "")).strip(),
                "pending_checkout_session_id": "",
            },
        )
        if event_id and not self._payment_event_exists(order_id, event_id):
            self.persistence.append_payment_event(
                order_id,
                {
                    "id": event_id,
                    "type": event_type,
                    "metadata": {"payment_intent_id": payment_intent_id},
                },
            )
        checkout_session_id = str(
            failed_order.get("stripe_checkout_session_id", "")
            or failed_order.get("pending_checkout_session_id", "")
        ).strip()
        if checkout_session_id:
            with _BILLING_LOCK:
                _CHECKOUTS.setdefault(checkout_session_id, {}).update(
                    {
                        "type": "plugin_purchase",
                        "order_id": order_id,
                        "status": "failed",
                        "payment_intent_id": payment_intent_id,
                    }
                )
        return {"order": failed_order}

    def _revoke_order_entitlement(self, order: Dict[str, Any], *, reason: str) -> Dict[str, Any]:
        buyer_user_id = str(order.get("buyer_user_id", "")).strip()
        listing_id = str(order.get("primary_listing_plugin_id", "")).strip()
        entitlement = self.persistence.upsert_entitlement(
            buyer_user_id,
            listing_id,
            {
                "order_id": str(order.get("id", "")).strip(),
                "status": "revoked",
                "revoked_at": _utc_now(),
                "revoke_reason": str(reason).strip(),
            },
        )
        with _BILLING_LOCK:
            _PURCHASES.get(buyer_user_id, set()).discard(listing_id)
        self.ops_recorder.audit_action(
            actor_user_id="system",
            actor_role="system",
            action_type="entitlement_revoked",
            target_type="entitlement",
            target_id=str(entitlement.get("id", "")).strip(),
            metadata={
                "order_id": str(order.get("id", "")).strip(),
                "listing_id": listing_id,
                "reason": str(reason).strip(),
            },
        )
        return entitlement

    def run_finance_reconciliation(self) -> Dict[str, Any]:
        orders = self.persistence.list_marketplace_orders(limit=500, status="completed")
        payouts = {
            str(row.get("order_id", "")).strip()
            for row in self.persistence.list_payout_ledger_entries(limit=500)
        }
        missing_payouts = [
            str(row.get("id", "")).strip()
            for row in orders
            if str(row.get("id", "")).strip() not in payouts
        ]
        status = "needs_repair" if missing_payouts else "passed"
        return self.persistence.upsert_finance_reconciliation_run(
            {
                "status": status,
                "summary": {
                    "completed_orders": len(orders),
                    "missing_payout_orders": missing_payouts,
                },
            }
        )

    def process_webhook(
        self, *, payload: bytes, signature: str | None
    ) -> Dict[str, Any]:
        event = construct_stripe_event(
            payload=payload,
            signature=signature,
            webhook_secret=_resolve_webhook_secret(),
        )
        event_payload = dict(event) if isinstance(event, dict) else {}
        event_type = str(event_payload.get("type", "")).strip()
        event_id = str(event_payload.get("id", "")).strip()
        data = event_payload.get("data")
        data_object = data.get("object") if isinstance(data, dict) else {}
        metadata = (
            dict(data_object.get("metadata", {}))
            if isinstance(data_object, dict) and isinstance(data_object.get("metadata"), dict)
            else {}
        )
        if event_type == "checkout.session.completed" and isinstance(data_object, dict):
            session_id = str(data_object.get("id", "")).strip()
            payment_intent_id = str(data_object.get("payment_intent", "")).strip()
            with _BILLING_LOCK:
                checkout = deepcopy(_CHECKOUTS.get(session_id, {}))
            checkout_type = str(checkout.get("type", "")).strip().lower()
            if not checkout_type:
                checkout_type = (
                    "subscription"
                    if str(data_object.get("mode", "")).strip().lower() == "subscription"
                    else "plugin_purchase"
                )
            if checkout_type == "subscription":
                user_id = str(
                    checkout.get("user_id", metadata.get("user_id", ""))
                ).strip()
                plan_id = str(
                    checkout.get("plan_id", metadata.get("plan_id", ""))
                ).strip().lower()
                if user_id and plan_id:
                    with _BILLING_LOCK:
                        _SUBSCRIPTIONS[user_id] = {
                            "user_id": user_id,
                            "plan_id": plan_id,
                            "status": "active",
                            "provider": "stripe",
                            "started_at": _utc_now(),
                            "current_period_end": _SUBSCRIPTIONS.get(user_id, {}).get(
                                "current_period_end"
                            ),
                            "session_id": session_id,
                            "subscription_id": str(
                                data_object.get("subscription", "")
                            ).strip(),
                        }
                        if session_id:
                            _CHECKOUTS.setdefault(session_id, {}).update(
                                {
                                    "type": "subscription",
                                    "user_id": user_id,
                                    "plan_id": plan_id,
                                    "status": "completed",
                                }
                            )
                    return {
                        "event_id": event_id,
                        "event_type": event_type,
                        "subscription": _subscription_snapshot(user_id),
                    }
            order_id = str(
                checkout.get("order_id", metadata.get("order_id", ""))
            ).strip()
            order = self._order_for_checkout_session(session_id) if session_id else None
            if not order and order_id:
                try:
                    order = self.persistence.get_marketplace_order(order_id)
                except KeyError:
                    order = None
            if isinstance(order, dict):
                order_id = str(order.get("id", order_id)).strip()
            user_id = str(
                checkout.get(
                    "user_id",
                    metadata.get(
                        "user_id",
                        order.get("buyer_user_id", "") if isinstance(order, dict) else "",
                    ),
                )
            ).strip()
            plugin_id = str(
                checkout.get(
                    "plugin_id",
                    metadata.get(
                        "plugin_id",
                        order.get("plugin_id", "") if isinstance(order, dict) else "",
                    ),
                )
            ).strip()
            amount_cents = int(
                (
                    checkout.get(
                        "amount_cents",
                        data_object.get(
                            "amount_total",
                            order.get("total_cents", 0) if isinstance(order, dict) else 0,
                        ),
                    )
                )
                or 0
            )
            currency_token = str(
                checkout.get(
                    "currency",
                    data_object.get(
                        "currency",
                        order.get("currency", "usd") if isinstance(order, dict) else "usd",
                    ),
                )
            ).strip().lower() or "usd"
            if order_id and user_id and plugin_id and amount_cents > 0:
                duplicate = self._payment_event_exists(order_id, event_id)
                if duplicate:
                    return {"event_id": event_id, "event_type": event_type, "duplicate": True}
                result = self._finalize_plugin_checkout(
                    order_id=order_id,
                    user_id=user_id,
                    plugin_id=plugin_id,
                    amount_cents=amount_cents,
                    currency=currency_token,
                    checkout_session_id=session_id,
                    payment_intent_id=payment_intent_id,
                    event_id=event_id,
                    event_type=event_type,
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "duplicate": duplicate,
                    **result,
                }
        if event_type == "payment_intent.succeeded" and isinstance(data_object, dict):
            payment_intent_id = str(data_object.get("id", "")).strip()
            order = self._order_for_payment_intent(payment_intent_id)
            metadata_order_id = str(metadata.get("order_id", "")).strip()
            if order is None and metadata_order_id:
                try:
                    order = self.persistence.get_marketplace_order(metadata_order_id)
                except KeyError:
                    order = None
            if isinstance(order, dict):
                order_id = str(order.get("id", metadata_order_id)).strip()
                user_id = str(
                    metadata.get("user_id", order.get("buyer_user_id", ""))
                ).strip()
                plugin_id = str(
                    metadata.get("plugin_id", order.get("plugin_id", ""))
                ).strip()
                amount_cents = int(data_object.get("amount", order.get("total_cents", 0)) or 0)
                currency_token = str(
                    data_object.get("currency", order.get("currency", "usd"))
                ).strip().lower() or "usd"
                checkout_session_id = str(
                    order.get("stripe_checkout_session_id", "")
                    or order.get("pending_checkout_session_id", "")
                ).strip()
                duplicate = self._payment_event_exists(order_id, event_id)
                if duplicate:
                    return {"event_id": event_id, "event_type": event_type, "duplicate": True}
                result = self._finalize_plugin_checkout(
                    order_id=order_id,
                    user_id=user_id,
                    plugin_id=plugin_id,
                    amount_cents=amount_cents,
                    currency=currency_token,
                    checkout_session_id=checkout_session_id,
                    payment_intent_id=payment_intent_id,
                    event_id=event_id,
                    event_type=event_type,
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "duplicate": duplicate,
                    **result,
                }
        if event_type == "payment_intent.payment_failed" and isinstance(data_object, dict):
            payment_intent_id = str(data_object.get("id", "")).strip()
            order = self._order_for_payment_intent(payment_intent_id)
            metadata_order_id = str(metadata.get("order_id", "")).strip()
            if order is None and metadata_order_id:
                try:
                    order = self.persistence.get_marketplace_order(metadata_order_id)
                except KeyError:
                    order = None
            if isinstance(order, dict):
                order_id = str(order.get("id", metadata_order_id)).strip()
                duplicate = self._payment_event_exists(order_id, event_id)
                result = self._fail_plugin_checkout(
                    order_id=order_id,
                    payment_intent_id=payment_intent_id,
                    event_id=event_id,
                    event_type=event_type,
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "duplicate": duplicate,
                    **result,
                }
        if event_type == "account.updated" and isinstance(data_object, dict):
            stripe_account_id = str(data_object.get("id", "")).strip()
            lookup = getattr(
                self.persistence,
                "find_seller_stripe_account_by_provider_account",
                None,
            )
            existing = lookup(stripe_account_id) if callable(lookup) else None
            if isinstance(existing, dict):
                seller_id = str(existing.get("seller_id", "")).strip()
                charges_enabled = bool(data_object.get("charges_enabled", False))
                payouts_enabled = bool(data_object.get("payouts_enabled", False))
                details_submitted = bool(data_object.get("details_submitted", False))
                status = (
                    "active"
                    if charges_enabled and payouts_enabled and details_submitted
                    else "pending"
                )
                stripe_account = self.persistence.upsert_seller_stripe_account(
                    seller_id,
                    {
                        **existing,
                        "stripe_account_id": stripe_account_id,
                        "onboarding_status": status,
                        "charges_enabled": charges_enabled,
                        "payouts_enabled": payouts_enabled,
                        "details_submitted": details_submitted,
                        "capabilities": dict(data_object.get("capabilities", {}))
                        if isinstance(data_object.get("capabilities"), dict)
                        else {},
                    },
                )
                self.ops_recorder.audit_action(
                    actor_user_id=str(existing.get("seller_id", "")).strip()
                    or "system",
                    actor_role="system",
                    action_type="seller_onboarding_updated",
                    target_type="seller_stripe_account",
                    target_id=stripe_account_id,
                    metadata={"event_id": event_id, "onboarding_status": status},
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "stripe_account": stripe_account,
                    "onboarding_status": status,
                }
        if event_type == "transfer.paid" and isinstance(data_object, dict):
            payout = self._payout_for_transfer(str(data_object.get("id", "")).strip())
            if isinstance(payout, dict):
                updated = self.persistence.upsert_payout_ledger_entry(
                    str(payout.get("order_id", "")).strip(),
                    str(payout.get("seller_id", "")).strip(),
                    {**payout, "payout_status": "paid"},
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "payout": updated,
                }
        if event_type == "transfer.failed" and isinstance(data_object, dict):
            payout = self._payout_for_transfer(str(data_object.get("id", "")).strip())
            if isinstance(payout, dict):
                updated = self.persistence.upsert_payout_ledger_entry(
                    str(payout.get("order_id", "")).strip(),
                    str(payout.get("seller_id", "")).strip(),
                    {**payout, "payout_status": "failed"},
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "payout": updated,
                }
        if event_type == "charge.dispute.created" and isinstance(data_object, dict):
            order = self._order_for_payment_intent(
                str(data_object.get("payment_intent", "")).strip()
            )
            if isinstance(order, dict):
                updated_order = self.persistence.update_marketplace_order(
                    str(order.get("id", "")).strip(),
                    {"status": "disputed"},
                )
                dispute = self.persistence.upsert_dispute_case(
                    str(order.get("id", "")).strip(),
                    {
                        "stripe_dispute_id": str(data_object.get("id", "")).strip(),
                        "status": "open",
                        "reason": str(data_object.get("reason", "")).strip(),
                    },
                )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "order": updated_order,
                    "dispute_case": dispute,
                }
        if event_type == "charge.dispute.closed" and isinstance(data_object, dict):
            order = self._order_for_payment_intent(
                str(data_object.get("payment_intent", "")).strip()
            )
            if isinstance(order, dict):
                status_token = str(data_object.get("status", "")).strip().lower()
                updated_order = self.persistence.update_marketplace_order(
                    str(order.get("id", "")).strip(),
                    {"status": "disputed" if status_token == "lost" else "completed"},
                )
                dispute = self.persistence.upsert_dispute_case(
                    str(order.get("id", "")).strip(),
                    {
                        "stripe_dispute_id": str(data_object.get("id", "")).strip(),
                        "status": status_token or "closed",
                        "reason": str(data_object.get("reason", "")).strip(),
                        "resolved_at": _utc_now(),
                    },
                )
                if status_token == "lost":
                    self._revoke_order_entitlement(
                        updated_order,
                        reason="stripe_dispute_lost",
                    )
                    try:
                        payout = self.persistence.get_payout_ledger_entry_by_order(
                            str(order.get("id", "")).strip()
                        )
                    except KeyError:
                        payout = None
                    if isinstance(payout, dict):
                        self.persistence.upsert_payout_ledger_entry(
                            str(order.get("id", "")).strip(),
                            str(payout.get("seller_id", "")).strip(),
                            {**payout, "payout_status": "failed"},
                        )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "order": updated_order,
                    "dispute_case": dispute,
                }
        if event_type == "charge.refunded" and isinstance(data_object, dict):
            order = self._order_for_payment_intent(
                str(data_object.get("payment_intent", "")).strip()
            )
            if isinstance(order, dict):
                existing_events = self.persistence.list_payment_events(
                    str(order.get("id", "")).strip()
                )
                duplicate = any(
                    str(row.get("id", "")).strip() == event_id for row in existing_events
                )
                if not duplicate:
                    refunded_cents = int(data_object.get("amount_refunded", 0) or 0)
                    refunds = data_object.get("refunds")
                    refund_rows = (
                        refunds.get("data")
                        if isinstance(refunds, dict) and isinstance(refunds.get("data"), list)
                        else []
                    )
                    refund_reason = ""
                    if refund_rows:
                        refund_reason = str(refund_rows[0].get("reason", "")).strip()
                    total_cents = int(order.get("total_cents", 0) or 0)
                    fully_refunded = total_cents <= 0 or refunded_cents >= total_cents
                    updated_order = self.persistence.update_marketplace_order(
                        str(order.get("id", "")).strip(),
                        {
                            "status": "refunded" if fully_refunded else "partially_refunded",
                            "refunded_cents": refunded_cents,
                        },
                    )
                    refund_case = self.persistence.upsert_refund_case(
                        str(order.get("id", "")).strip(),
                        {
                            "status": "processed",
                            "reason": refund_reason,
                            "refund_amount_cents": refunded_cents,
                            "resolved_at": _utc_now(),
                        },
                    )
                    self.persistence.update_marketplace_order(
                        str(order.get("id", "")).strip(),
                        {"refund_case": refund_case},
                    )
                    if fully_refunded:
                        self._revoke_order_entitlement(
                            updated_order,
                            reason="stripe_refund",
                        )
                    try:
                        payout = self.persistence.get_payout_ledger_entry_by_order(
                            str(order.get("id", "")).strip()
                        )
                    except KeyError:
                        payout = None
                    if isinstance(payout, dict):
                        gross_cents = int(payout.get("gross_cents", 0) or 0)
                        platform_fee_cents = int(payout.get("platform_fee_cents", 0) or 0)
                        self.persistence.upsert_payout_ledger_entry(
                            str(order.get("id", "")).strip(),
                            str(payout.get("seller_id", "")).strip(),
                            {
                                **payout,
                                "refund_amount_cents": refunded_cents,
                                "net_cents": max(
                                    0,
                                    gross_cents - platform_fee_cents - refunded_cents,
                                ),
                                "payout_status": "failed",
                            },
                        )
                    self.persistence.append_payment_event(
                        str(order.get("id", "")).strip(),
                        {"id": event_id, "type": event_type},
                    )
                return {
                    "event_id": event_id,
                    "event_type": event_type,
                    "duplicate": duplicate,
                }
        return {"event_id": event_id, "event_type": event_type, "handled": False}

    def start_subscription(self, user_id: str, plan_id: str) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        plan_token = str(plan_id).strip().lower()
        if not user_token:
            raise ValueError("user_id is required.")
        if not plan_token:
            raise ValueError("plan_id is required.")

        _require_stripe_checkout_ready("start subscriptions")

        stripe_module = _stripe_module()
        price_id = _stripe_price_id(plan_token)
        if stripe_module is not None and price_id:
            try:
                session = stripe_module.checkout.Session.create(
                    mode="subscription",
                    success_url=_success_url(),
                    cancel_url=_cancel_url(),
                    line_items=[{"price": price_id, "quantity": 1}],
                    metadata={"user_id": user_token, "plan_id": plan_token},
                    subscription_data={
                        "metadata": {
                            "user_id": user_token,
                            "plan_id": plan_token,
                        }
                    },
                )
            except Exception as exc:
                raise RuntimeError(
                    f"Stripe subscription checkout failed: {exc}"
                ) from exc

            with _BILLING_LOCK:
                _SUBSCRIPTIONS[user_token] = {
                    "user_id": user_token,
                    "plan_id": plan_token,
                    "status": "pending",
                    "provider": "stripe",
                    "started_at": _utc_now(),
                    "current_period_end": None,
                    "session_id": str(getattr(session, "id", "")),
                }
                if getattr(session, "id", None):
                    _CHECKOUTS[str(session.id)] = {
                        "type": "subscription",
                        "user_id": user_token,
                        "plan_id": plan_token,
                        "status": "pending",
                    }
            payload = _subscription_snapshot(user_token)
            payload["session_id"] = str(getattr(session, "id", ""))
            payload["checkout_url"] = str(getattr(session, "url", ""))
            return payload

        with _BILLING_LOCK:
            _SUBSCRIPTIONS[user_token] = {
                "user_id": user_token,
                "plan_id": plan_token,
                "status": "active",
                "provider": "mock",
                "started_at": _utc_now(),
                "current_period_end": None,
            }
        return _subscription_snapshot(user_token)

    def cancel_subscription(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        with _BILLING_LOCK:
            payload = _SUBSCRIPTIONS.get(token)
            if payload is None:
                return _subscription_snapshot(token)
            stripe_subscription_id = str(payload.get("subscription_id", "")).strip()
            if payload.get("provider") == "stripe" and stripe_subscription_id:
                stripe_module = _stripe_module()
                if stripe_module is None:
                    raise RuntimeError("Stripe client is unavailable to cancel the subscription.")
                try:
                    stripe_module.Subscription.cancel(stripe_subscription_id)
                except Exception as exc:
                    raise RuntimeError(f"Stripe subscription cancel failed: {exc}") from exc
            payload["status"] = "cancelled"
            payload["cancelled_at"] = _utc_now()
        return _subscription_snapshot(token)

    def create_plugin_checkout(
        self,
        *,
        user_id: str,
        plugin_id: str,
        plugin_name: str,
        amount_cents: int,
        currency: str = "usd",
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        plugin_token = str(plugin_id).strip()
        title = str(plugin_name).strip() or plugin_token
        money = int(amount_cents)
        currency_token = str(currency).strip().lower() or "usd"
        if not user_token:
            raise ValueError("user_id is required.")
        if not plugin_token:
            raise ValueError("plugin_id is required.")
        if money <= 0:
            raise ValueError("amount_cents must be greater than 0.")

        _require_stripe_checkout_ready("create paid package checkouts")

        stripe_module = _stripe_module()
        listing = self.persistence.get_plugin_marketplace_item(plugin_token)
        seller_user_id = str(listing.get("seller_user_id", "")).strip()
        seller_display_name = str(
            listing.get("seller_display_name", listing.get("uploaded_by", ""))
        ).strip()
        finance_state = (
            dict(listing.get("finance_state", {}))
            if isinstance(listing.get("finance_state"), dict)
            else {}
        )
        platform_fee_bps = int(finance_state.get("platform_fee_bps", 500) or 500)
        platform_fee_cents = max(0, (money * platform_fee_bps) // 10_000)
        seller_profile = (
            self.persistence.upsert_seller_profile(seller_user_id, {})
            if seller_user_id
            else {}
        )
        seller_id = str(seller_profile.get("id", "")).strip()
        order_id = f"order_{uuid.uuid4().hex[:16]}"
        if stripe_module is not None:
            try:
                session = stripe_module.checkout.Session.create(
                    mode="payment",
                    success_url=_success_url(),
                    cancel_url=_cancel_url(),
                    line_items=[
                        {
                            "price_data": {
                                "currency": currency_token,
                                "unit_amount": money,
                                "product_data": {"name": title},
                            },
                            "quantity": 1,
                        }
                    ],
                    metadata={
                        "user_id": user_token,
                        "plugin_id": plugin_token,
                        "order_id": order_id,
                    },
                    payment_intent_data={
                        "metadata": {
                            "user_id": user_token,
                            "plugin_id": plugin_token,
                            "order_id": order_id,
                        }
                    },
                    client_reference_id=order_id,
                )
            except Exception as exc:
                raise RuntimeError(f"Stripe checkout failed: {exc}") from exc

            session_id = str(getattr(session, "id", "")).strip()
            self.persistence.upsert_marketplace_order(
                order_id,
                {
                    "buyer_user_id": user_token,
                    "seller_user_id": seller_user_id,
                    "seller_display_name": seller_display_name,
                    "primary_listing_plugin_id": plugin_token,
                    "plugin_id": plugin_token,
                    "status": "pending",
                    "currency": currency_token,
                    "total_cents": money,
                    "refunded_cents": 0,
                    "receipt_grade": True,
                    "stripe_checkout_session_id": session_id,
                    "pending_checkout_session_id": session_id,
                    "order_lines": [
                        {
                            "listing_plugin_id": plugin_token,
                            "amount_cents": money,
                            "currency": currency_token,
                        }
                    ],
                },
            )
            with _BILLING_LOCK:
                if session_id:
                    _CHECKOUTS[session_id] = {
                        "type": "plugin_purchase",
                        "user_id": user_token,
                        "plugin_id": plugin_token,
                        "order_id": order_id,
                        "amount_cents": money,
                        "currency": currency_token,
                        "status": "pending",
                    }
            return {
                "provider": "stripe",
                "status": "pending",
                "plugin_id": plugin_token,
                "order_id": order_id,
                "session_id": session_id,
                "checkout_url": str(getattr(session, "url", "")),
                "amount_cents": money,
                "currency": currency_token,
            }

        session_id = f"mock_{uuid.uuid4().hex}"
        stripe_payment_intent_id = f"pi_{uuid.uuid4().hex[:16]}"
        with _BILLING_LOCK:
            _PURCHASES.setdefault(user_token, set()).add(plugin_token)
            _CHECKOUTS[session_id] = {
                "type": "plugin_purchase",
                "user_id": user_token,
                "plugin_id": plugin_token,
                "order_id": order_id,
                "amount_cents": money,
                "currency": currency_token,
                "status": "completed",
            }
        order = self.persistence.upsert_marketplace_order(
            order_id,
            {
                "buyer_user_id": user_token,
                "seller_user_id": seller_user_id,
                "seller_display_name": seller_display_name,
                "primary_listing_plugin_id": plugin_token,
                "plugin_id": plugin_token,
                "status": "completed",
                "currency": currency_token,
                "total_cents": money,
                "refunded_cents": 0,
                "receipt_grade": True,
                "stripe_payment_intent_id": stripe_payment_intent_id,
                "stripe_checkout_session_id": session_id,
                "pending_checkout_session_id": "",
                "order_lines": [
                    {
                        "listing_plugin_id": plugin_token,
                        "amount_cents": money,
                        "currency": currency_token,
                    }
                ],
            },
        )
        self.persistence.append_payment_event(
            order_id,
            {"type": "checkout_completed"},
        )
        entitlement = self.persistence.upsert_entitlement(
            user_token,
            plugin_token,
            {
                "order_id": order_id,
                "status": "active",
                "granted_at": _utc_now(),
                "revoked_at": None,
                "revoke_reason": "",
            },
        )
        payout = self.persistence.upsert_payout_ledger_entry(
            order_id,
            seller_id,
            {
                "seller_user_id": seller_user_id,
                "gross_cents": money,
                "platform_fee_cents": platform_fee_cents,
                "refund_amount_cents": 0,
                "net_cents": max(0, money - platform_fee_cents),
                "payout_status": "pending",
            },
        )
        self.ops_recorder.audit_action(
            actor_user_id=user_token,
            actor_role="buyer",
            action_type="checkout_created",
            target_type="marketplace_order",
            target_id=order_id,
            metadata={"plugin_id": plugin_token, "amount_cents": money},
        )
        self.ops_recorder.audit_action(
            actor_user_id=user_token,
            actor_role="buyer",
            action_type="entitlement_granted",
            target_type="entitlement",
            target_id=str(entitlement.get("id", "")).strip(),
            metadata={"order_id": order_id, "listing_id": plugin_token},
        )
        return {
            "provider": "mock",
            "status": "completed",
            "plugin_id": plugin_token,
            "order_id": str(order.get("id", "")).strip(),
            "session_id": session_id,
            "checkout_url": "",
            "amount_cents": money,
            "currency": currency_token,
            "purchased": True,
            "payout_status": str(payout.get("payout_status", "")).strip(),
        }
