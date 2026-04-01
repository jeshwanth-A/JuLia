from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from dev.backend.main import app
from dev.backend.services import auth_service as auth_module
from dev.backend.services.billing_service import BillingService
from dev.backend.services.container import clear_service_container
from dev.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    clear_local_persistence_state()
    clear_service_container()
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()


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
