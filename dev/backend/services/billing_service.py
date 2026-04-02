"""Billing service with optional Stripe integration and local fallback."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import os
from threading import RLock
from typing import Any, Dict, Set
import uuid

from dev.backend.adapters.stripe_adapter import get_stripe_client


_BILLING_LOCK = RLock()
_SUBSCRIPTIONS: Dict[str, Dict[str, Any]] = {}
_PURCHASES: Dict[str, Set[str]] = {}
_CHECKOUTS: Dict[str, Dict[str, Any]] = {}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _stripe_module() -> Any | None:
    key = str(os.getenv("STRIPE_SECRET_KEY", "")).strip()
    return get_stripe_client(key)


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
    if not str(os.getenv("STRIPE_SECRET_KEY", "")).strip():
        raise RuntimeError("STRIPE_SECRET_KEY is required in production.")
    if not str(os.getenv("STRIPE_WEBHOOK_SECRET", "")).strip():
        raise RuntimeError("STRIPE_WEBHOOK_SECRET is required in production.")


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
    def get_subscription(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        return _subscription_snapshot(token)

    def start_subscription(self, user_id: str, plan_id: str) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        plan_token = str(plan_id).strip().lower()
        if not user_token:
            raise ValueError("user_id is required.")
        if not plan_token:
            raise ValueError("plan_id is required.")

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

        stripe_module = _stripe_module()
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
                    metadata={"user_id": user_token, "plugin_id": plugin_token},
                )
            except Exception as exc:
                raise RuntimeError(f"Stripe checkout failed: {exc}") from exc

            session_id = str(getattr(session, "id", "")).strip()
            with _BILLING_LOCK:
                if session_id:
                    _CHECKOUTS[session_id] = {
                        "type": "plugin_purchase",
                        "user_id": user_token,
                        "plugin_id": plugin_token,
                        "status": "pending",
                    }
            return {
                "provider": "stripe",
                "status": "pending",
                "plugin_id": plugin_token,
                "session_id": session_id,
                "checkout_url": str(getattr(session, "url", "")),
                "amount_cents": money,
                "currency": currency_token,
            }

        session_id = f"mock_{uuid.uuid4().hex}"
        with _BILLING_LOCK:
            _PURCHASES.setdefault(user_token, set()).add(plugin_token)
            _CHECKOUTS[session_id] = {
                "type": "plugin_purchase",
                "user_id": user_token,
                "plugin_id": plugin_token,
                "status": "completed",
            }
        return {
            "provider": "mock",
            "status": "completed",
            "plugin_id": plugin_token,
            "session_id": session_id,
            "checkout_url": "",
            "amount_cents": money,
            "currency": currency_token,
            "purchased": True,
        }
