from __future__ import annotations

import json
from types import SimpleNamespace
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services import billing_service as billing_module
from harness.fora.backend.services.billing_service import BillingService
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(tmp_path / "auth_state.json"))
    monkeypatch.setenv(
        "JULIA_PERSISTENCE_STATE_FILE",
        str(tmp_path / "persistence_state.json"),
    )
    clear_local_persistence_state()
    clear_service_container()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()
    billing_module._SUBSCRIPTIONS.clear()
    billing_module._PURCHASES.clear()
    billing_module._CHECKOUTS.clear()


def _auth_context(prefix: str, name: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": name},
    )
    assert response.status_code == 200
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user = body.get("user") or {}
    user_id = str(user.get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _publish_listing(plugin_id: str) -> dict[str, object]:
    persistence = PersistenceService()
    existing = persistence.get_plugin_marketplace_item(plugin_id)
    payload = {
        **existing,
        "visibility": "public",
        "approval_state": "published",
        "moderation_state": {"state": "approved"},
    }
    persistence.upsert_plugin_marketplace_item(plugin_id, payload)
    return payload


def _setup_paid_listing() -> tuple[dict[str, str], str, dict[str, str], str, str]:
    seller_headers, seller_id = _auth_context("phase4-seller", "Phase 4 Seller")
    buyer_headers, buyer_id = _auth_context("phase4-buyer", "Phase 4 Buyer")
    plugin_id = f"phase4-package-{uuid.uuid4().hex[:8]}"

    uploaded = client.post(
        "/api/packages/upload",
        headers=seller_headers,
        json={
            "id": plugin_id,
            "name": "Phase 4 Package",
            "description": "Phase 4 commerce test package",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": 1500,
        },
    )
    assert uploaded.status_code == 200

    onboarding = client.post(
        "/api/billing/seller/onboarding",
        headers=seller_headers,
        json={},
    )
    assert onboarding.status_code == 200
    stripe_account = onboarding.json()["stripe_account"]
    stripe_account_id = str(stripe_account["stripe_account_id"]).strip()
    assert stripe_account_id

    activated = client.post(
        "/api/billing/webhooks/stripe",
        headers={"Stripe-Signature": "mock"},
        content=json.dumps(
            {
                "id": f"evt-account-{uuid.uuid4().hex[:8]}",
                "type": "account.updated",
                "data": {
                    "object": {
                        "id": stripe_account_id,
                        "charges_enabled": True,
                        "payouts_enabled": True,
                        "details_submitted": True,
                        "capabilities": {"transfers": "active"},
                    }
                },
            }
        ),
    )
    assert activated.status_code == 200
    assert activated.json()["onboarding_status"] == "active"

    _publish_listing(plugin_id)
    return seller_headers, seller_id, buyer_headers, buyer_id, plugin_id


def _seed_published_listing(
    plugin_id: str,
    *,
    seller_user_id: str = "seller-webhook",
    display_name: str = "Webhook Seller",
    price_cents: int = 499,
) -> PersistenceService:
    persistence = PersistenceService()
    seller_profile = persistence.upsert_seller_profile(
        seller_user_id,
        {"display_name": display_name},
    )
    persistence.upsert_seller_stripe_account(
        str(seller_profile["id"]),
        {
            "stripe_account_id": f"acct_{uuid.uuid4().hex[:12]}",
            "onboarding_status": "active",
        },
    )
    persistence.upsert_plugin_marketplace_item(
        plugin_id,
        {
            "plugin_id": plugin_id,
            "price_cents": price_cents,
            "currency": "usd",
            "download_url": "",
            "uploaded_by": display_name,
            "uploaded_at": "2026-03-24T00:00:00+00:00",
            "signature_sha256": "",
            "compatibility": {},
            "visibility": "public",
            "approval_state": "published",
            "seller_user_id": seller_user_id,
            "seller_display_name": display_name,
            "finance_state": {"platform_fee_bps": 500},
            "moderation_state": {"state": "approved"},
        },
    )
    return persistence


def _fake_stripe_module(calls: list[dict[str, object]]) -> object:
    def _create(**kwargs):
        calls.append(dict(kwargs))
        mode = str(kwargs.get("mode", "")).strip().lower()
        prefix = "cs_sub" if mode == "subscription" else "cs_pay"
        return SimpleNamespace(
            id=f"{prefix}_{uuid.uuid4().hex[:8]}",
            url=f"https://stripe.example/{prefix}",
        )

    return SimpleNamespace(
        checkout=SimpleNamespace(
            Session=SimpleNamespace(create=_create),
        )
    )


def test_phase4_api_flow_creates_receipt_grade_purchase_truth() -> None:
    seller_headers, _seller_id, buyer_headers, _buyer_id, plugin_id = _setup_paid_listing()

    seller_status = client.get("/api/billing/seller/onboarding", headers=seller_headers)
    assert seller_status.status_code == 200
    assert seller_status.json()["stripe_account"]["onboarding_status"] == "active"

    checkout = client.post(
        f"/api/billing/packages/{plugin_id}/checkout",
        headers=buyer_headers,
    )
    assert checkout.status_code == 200
    checkout_payload = checkout.json()
    assert checkout_payload["status"] == "completed"
    assert checkout_payload["order_id"]

    receipts = client.get("/api/account/receipts", headers=buyer_headers)
    assert receipts.status_code == 200
    receipt = receipts.json()["receipts"][0]
    assert receipt["plugin_id"] == plugin_id
    assert receipt["receipt_grade"] is True
    assert receipt["order_lines"][0]["listing_plugin_id"] == plugin_id

    spend = client.get("/api/account/spend-summary", headers=buyer_headers)
    assert spend.status_code == 200
    assert spend.json()["marketplace_billed_cents"] == 1500
    assert spend.json()["marketplace_net_cents"] == 1500

    entitlements = client.get("/api/account/entitlements", headers=buyer_headers)
    assert entitlements.status_code == 200
    assert any(
        row["listing_id"] == plugin_id and row["status"] == "active"
        for row in entitlements.json()["entitlements"]
    )

    install = client.post(f"/api/packages/{plugin_id}/install", headers=buyer_headers)
    assert install.status_code == 200
    assert install.json()["id"] == plugin_id


def test_phase4_webhooks_handle_refunds_disputes_and_payout_updates() -> None:
    service = BillingService()
    persistence = PersistenceService()

    seller_profile = persistence.upsert_seller_profile(
        "seller-webhook",
        {"display_name": "Webhook Seller"},
    )
    persistence.upsert_seller_stripe_account(
        str(seller_profile["id"]),
        {
            "stripe_account_id": "acct_mock_ready",
            "onboarding_status": "active",
        },
    )
    persistence.upsert_plugin_marketplace_item(
        "tool-webhook",
        {
            "plugin_id": "tool-webhook",
            "price_cents": 499,
            "currency": "usd",
            "download_url": "",
            "uploaded_by": "Webhook Seller",
            "uploaded_at": "2026-03-24T00:00:00+00:00",
            "signature_sha256": "",
            "compatibility": {},
            "visibility": "public",
            "approval_state": "published",
            "seller_user_id": "seller-webhook",
            "seller_display_name": "Webhook Seller",
            "finance_state": {"platform_fee_bps": 500},
            "moderation_state": {"state": "approved"},
        },
    )

    checkout = service.create_plugin_checkout(
        user_id="buyer-webhook",
        plugin_id="tool-webhook",
        plugin_name="Tool Webhook",
        amount_cents=499,
    )
    order_id = str(checkout["order_id"]).strip()
    order = persistence.get_marketplace_order(order_id)
    payout = persistence.get_payout_ledger_entry_by_order(order_id)
    persistence.upsert_payout_ledger_entry(
        order_id,
        str(payout["seller_id"]),
        {
            "seller_user_id": str(order["seller_user_id"]),
            "gross_cents": int(payout["gross_cents"]),
            "platform_fee_cents": int(payout["platform_fee_cents"]),
            "net_cents": int(payout["net_cents"]),
            "stripe_transfer_id": "tr_phase4_paid",
        },
    )

    transfer_paid = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_transfer_paid",
                "type": "transfer.paid",
                "data": {"object": {"id": "tr_phase4_paid"}},
            }
        ).encode("utf-8"),
        signature="mock",
    )
    assert transfer_paid["event_type"] == "transfer.paid"
    assert persistence.get_payout_ledger_entry_by_order(order_id)["payout_status"] == "paid"

    dispute_open = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_dispute_open",
                "type": "charge.dispute.created",
                "data": {
                    "object": {
                        "id": "dp_phase4",
                        "payment_intent": order["stripe_payment_intent_id"],
                        "reason": "fraudulent",
                    }
                },
            }
        ).encode("utf-8"),
        signature="mock",
    )
    assert dispute_open["event_type"] == "charge.dispute.created"
    assert persistence.get_marketplace_order(order_id)["status"] == "disputed"

    dispute_closed = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_dispute_closed",
                "type": "charge.dispute.closed",
                "data": {
                    "object": {
                        "id": "dp_phase4",
                        "payment_intent": order["stripe_payment_intent_id"],
                        "status": "lost",
                        "reason": "fraudulent",
                    }
                },
            }
        ).encode("utf-8"),
        signature="mock",
    )
    assert dispute_closed["event_type"] == "charge.dispute.closed"
    entitlements = persistence.list_entitlements("buyer-webhook")
    assert any(
        row["listing_id"] == "tool-webhook" and row["status"] == "revoked"
        for row in entitlements
    )
    assert persistence.get_payout_ledger_entry_by_order(order_id)["payout_status"] == "failed"

    refund_first = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_refund_phase4",
                "type": "charge.refunded",
                "data": {
                    "object": {
                        "id": "ch_phase4",
                        "payment_intent": order["stripe_payment_intent_id"],
                        "amount_refunded": 499,
                        "refunds": {
                            "data": [
                                {"id": "re_phase4", "reason": "requested_by_customer"}
                            ]
                        },
                    }
                },
            }
        ).encode("utf-8"),
        signature="mock",
    )
    refund_second = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_refund_phase4",
                "type": "charge.refunded",
                "data": {
                    "object": {
                        "id": "ch_phase4",
                        "payment_intent": order["stripe_payment_intent_id"],
                        "amount_refunded": 499,
                        "refunds": {
                            "data": [
                                {"id": "re_phase4", "reason": "requested_by_customer"}
                            ]
                        },
                    }
                },
            }
        ).encode("utf-8"),
        signature="mock",
    )
    assert refund_first["duplicate"] is False
    assert refund_second["duplicate"] is True
    receipt = persistence.list_marketplace_receipts("buyer-webhook", limit=10)[0]
    assert receipt["refunded_cents"] == 499


def test_phase4_stripe_checkout_session_completed_finalizes_pending_purchase() -> None:
    service = BillingService()
    persistence = _seed_published_listing("tool-stripe-session")
    stripe_calls: list[dict[str, object]] = []

    fake_stripe = _fake_stripe_module(stripe_calls)
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_phase4")
        monkeypatch.setattr(
            billing_module,
            "get_stripe_client",
            lambda secret_key: fake_stripe if secret_key else None,
        )
        checkout = service.create_plugin_checkout(
            user_id="buyer-stripe-session",
            plugin_id="tool-stripe-session",
            plugin_name="Tool Stripe Session",
            amount_cents=499,
        )

    assert checkout["provider"] == "stripe"
    assert checkout["status"] == "pending"
    order_id = str(checkout["order_id"]).strip()
    session_id = str(checkout["session_id"]).strip()
    assert order_id
    assert session_id
    assert stripe_calls[0]["client_reference_id"] == order_id
    assert stripe_calls[0]["metadata"]["order_id"] == order_id
    assert stripe_calls[0]["payment_intent_data"]["metadata"]["order_id"] == order_id

    pending_order = persistence.get_marketplace_order(order_id)
    assert pending_order["status"] == "pending"
    assert pending_order["pending_checkout_session_id"] == session_id

    event_payload = {
        "id": "evt_checkout_complete_phase4",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "mode": "payment",
                "payment_intent": "pi_phase4_checkout",
                "amount_total": 499,
                "currency": "usd",
                "metadata": dict(stripe_calls[0]["metadata"]),
            }
        },
    }
    first = service.process_webhook(
        payload=json.dumps(event_payload).encode("utf-8"),
        signature="mock",
    )
    second = service.process_webhook(
        payload=json.dumps(event_payload).encode("utf-8"),
        signature="mock",
    )

    assert first["duplicate"] is False
    assert second["duplicate"] is True
    finalized_order = persistence.get_marketplace_order(order_id)
    assert finalized_order["status"] == "completed"
    assert finalized_order["stripe_payment_intent_id"] == "pi_phase4_checkout"
    assert finalized_order["pending_checkout_session_id"] == ""
    entitlements = persistence.list_entitlements("buyer-stripe-session")
    assert [
        row
        for row in entitlements
        if row["listing_id"] == "tool-stripe-session" and row["status"] == "active"
    ]
    payout = persistence.get_payout_ledger_entry_by_order(order_id)
    assert payout["payout_status"] == "pending"
    payment_events = persistence.list_payment_events(order_id)
    assert [
        row
        for row in payment_events
        if row["id"] == "evt_checkout_complete_phase4"
    ]


def test_phase4_subscription_checkout_session_completed_activates_stripe_subscription() -> None:
    service = BillingService()
    stripe_calls: list[dict[str, object]] = []
    fake_stripe = _fake_stripe_module(stripe_calls)

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_phase4")
        monkeypatch.setenv("STRIPE_PRICE_ID_GPU_PRO", "price_gpu_pro")
        monkeypatch.setattr(
            billing_module,
            "get_stripe_client",
            lambda secret_key: fake_stripe if secret_key else None,
        )
        subscription = service.start_subscription("buyer-subscription", "gpu-pro")

    assert subscription["status"] == "pending"
    session_id = str(subscription["session_id"]).strip()
    assert session_id
    assert stripe_calls[0]["subscription_data"]["metadata"]["plan_id"] == "gpu-pro"

    event_payload = {
        "id": "evt_subscription_checkout",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "mode": "subscription",
                "subscription": "sub_phase4",
                "metadata": dict(stripe_calls[0]["metadata"]),
            }
        },
    }
    result = service.process_webhook(
        payload=json.dumps(event_payload).encode("utf-8"),
        signature="mock",
    )

    assert result["subscription"]["status"] == "active"
    assert result["subscription"]["provider"] == "stripe"
    assert result["subscription"]["plan_id"] == "gpu-pro"
    assert result["subscription"]["subscription_id"] == "sub_phase4"


def test_phase4_payment_intent_and_transfer_failure_webhooks_reconcile_pending_stripe_orders() -> None:
    service = BillingService()
    persistence = _seed_published_listing("tool-stripe-intent")
    stripe_calls: list[dict[str, object]] = []
    fake_stripe = _fake_stripe_module(stripe_calls)

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_phase4")
        monkeypatch.setattr(
            billing_module,
            "get_stripe_client",
            lambda secret_key: fake_stripe if secret_key else None,
        )
        success_checkout = service.create_plugin_checkout(
            user_id="buyer-stripe-intent",
            plugin_id="tool-stripe-intent",
            plugin_name="Tool Stripe Intent",
            amount_cents=499,
        )
        failed_checkout = service.create_plugin_checkout(
            user_id="buyer-stripe-failed",
            plugin_id="tool-stripe-intent",
            plugin_name="Tool Stripe Intent",
            amount_cents=499,
        )

    success_payment = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_intent_success_phase4",
                "type": "payment_intent.succeeded",
                "data": {
                    "object": {
                        "id": "pi_phase4_success",
                        "amount": 499,
                        "currency": "usd",
                        "metadata": dict(
                            stripe_calls[0]["payment_intent_data"]["metadata"]
                        ),
                    }
                },
            }
        ).encode("utf-8"),
        signature="mock",
    )
    assert success_payment["order"]["status"] == "completed"
    success_order_id = str(success_checkout["order_id"]).strip()
    persistence.upsert_payout_ledger_entry(
        success_order_id,
        str(success_payment["payout"]["seller_id"]).strip(),
        {
            **success_payment["payout"],
            "stripe_transfer_id": "tr_phase4_failed",
        },
    )
    transfer_failed = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_transfer_failed_phase4",
                "type": "transfer.failed",
                "data": {"object": {"id": "tr_phase4_failed"}},
            }
        ).encode("utf-8"),
        signature="mock",
    )
    assert transfer_failed["payout"]["payout_status"] == "failed"

    failed_payment = service.process_webhook(
        payload=json.dumps(
            {
                "id": "evt_intent_failed_phase4",
                "type": "payment_intent.payment_failed",
                "data": {
                    "object": {
                        "id": "pi_phase4_failed",
                        "metadata": dict(
                            stripe_calls[1]["payment_intent_data"]["metadata"]
                        ),
                    }
                },
            }
        ).encode("utf-8"),
        signature="mock",
    )
    failed_order = persistence.get_marketplace_order(str(failed_checkout["order_id"]).strip())
    assert failed_payment["order"]["status"] == "failed"
    assert failed_order["status"] == "failed"
    entitlements = persistence.list_entitlements("buyer-stripe-failed")
    assert not entitlements
