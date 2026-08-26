from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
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


def _auth_context(
    prefix: str,
    name: str,
    *,
    admin: bool = False,
) -> tuple[dict[str, str], str]:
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
    if admin:
        auth_module.grant_user_role(user_id, "admin")
    return {"Authorization": f"Bearer {token}"}, user_id


def _activate_seller(headers: dict[str, str]) -> str:
    onboarding = client.post(
        "/api/billing/seller/onboarding",
        headers=headers,
        json={},
    )
    assert onboarding.status_code == 200, onboarding.text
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
    assert activated.status_code == 200, activated.text
    assert activated.json()["onboarding_status"] == "active"
    return stripe_account_id


def test_phase6_seller_console_surfaces_listing_ops_finance_and_notifications() -> None:
    seller_headers, _seller_id = _auth_context("phase6-seller", "Phase 6 Seller")
    admin_headers, _admin_id = _auth_context(
        "phase6-admin",
        "Phase 6 Admin",
        admin=True,
    )
    buyer_headers, _buyer_id = _auth_context("phase6-buyer", "Phase 6 Buyer")
    plugin_id = f"phase6-package-{uuid.uuid4().hex[:8]}"

    profile = client.get("/api/seller/profile", headers=seller_headers)
    assert profile.status_code == 200, profile.text
    assert profile.json()["seller_profile"]["approval_state"] == "pending"

    created = client.post(
        "/api/seller/listings",
        headers=seller_headers,
        json={
            "id": plugin_id,
            "name": "Phase 6 Package",
            "description": "Seller console listing created during Phase 6 backend test.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": 1800,
            "compatibility": {"min_julia_version": "0.1.0"},
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["package"]["approval_state"] == "draft"

    version = client.post(
        f"/api/seller/listings/{plugin_id}/versions",
        headers=seller_headers,
        json={
            "version": "1.0.0",
            "changelog": "Major update for the seller console test.",
            "download_url": "https://example.com/download",
            "compatibility": {"min_julia_version": "0.1.0"},
            "file_size_bytes": 4096,
        },
    )
    assert version.status_code == 200, version.text
    assert version.json()["version"]["semver"] == "1.0.0"
    assert version.json()["submission"]["status"] == "draft"

    updated = client.patch(
        f"/api/seller/listings/{plugin_id}",
        headers=seller_headers,
        json={
            "description": "Updated seller-facing description before submission.",
            "price_cents": 2100,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["package"]["approval_state"] == "draft"
    assert updated.json()["submission"]["status"] == "draft"

    _activate_seller(seller_headers)
    submitted = client.post(
        f"/api/seller/listings/{plugin_id}/submit",
        headers=seller_headers,
    )
    assert submitted.status_code == 200, submitted.text
    submission_id = str(submitted.json()["submission"]["id"]).strip()
    assert submission_id

    queue = client.get("/api/admin/submissions", headers=admin_headers)
    assert queue.status_code == 200, queue.text
    queue_item = next(row for row in queue.json()["items"] if row["plugin_id"] == plugin_id)
    assert queue_item["submission"]["id"] == submission_id

    approved = client.post(
        f"/api/admin/submissions/{submission_id}/review",
        headers=admin_headers,
        json={"decision": "approved", "reason": "Ready for storefront testing."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["submission"]["status"] == "published"

    notifications = client.get("/api/seller/notifications", headers=seller_headers)
    assert notifications.status_code == 200
    assert any(
        row["event_type"] == "submission_reviewed"
        for row in notifications.json()["items"]
    )

    checkout = client.post(
        f"/api/billing/packages/{plugin_id}/checkout",
        headers=buyer_headers,
    )
    assert checkout.status_code == 200, checkout.text

    finance = client.get("/api/seller/finance-summary", headers=seller_headers)
    assert finance.status_code == 200
    assert finance.json()["order_count"] >= 1
    assert finance.json()["gross_cents"] >= 2100

    payouts = client.get("/api/seller/payouts", headers=seller_headers)
    assert payouts.status_code == 200
    assert payouts.json()["total"] >= 1
    assert payouts.json()["can_receive_payouts"] is True

    analytics = client.get("/api/seller/analytics", headers=seller_headers)
    assert analytics.status_code == 200
    assert analytics.json()["completed_order_count"] >= 1

    tax = client.get("/api/seller/tax-readiness", headers=seller_headers)
    assert tax.status_code == 200
    assert tax.json()["onboarding_status"] == "active"

    feedback = client.get(
        f"/api/seller/listings/{plugin_id}/moderation-feedback",
        headers=seller_headers,
    )
    assert feedback.status_code == 200
    assert any(
        row["decision"] == "approved"
        for row in feedback.json()["decisions"]
    )


def test_phase6_admin_backoffice_support_ops_and_account_overrides() -> None:
    seller_headers, _seller_id = _auth_context(
        "phase6-adminops-seller",
        "Admin Ops Seller",
    )
    admin_headers, _admin_id = _auth_context(
        "phase6-adminops-admin",
        "Admin Ops Admin",
        admin=True,
    )
    buyer_headers, buyer_id = _auth_context(
        "phase6-adminops-buyer",
        "Admin Ops Buyer",
    )
    plugin_id = f"phase6-adminops-{uuid.uuid4().hex[:8]}"

    created = client.post(
        "/api/seller/listings",
        headers=seller_headers,
        json={
            "id": plugin_id,
            "name": "Admin Ops Package",
            "description": "Package used for admin Phase 6 support tooling coverage.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": 1500,
            "compatibility": {"min_julia_version": "0.1.0"},
        },
    )
    assert created.status_code == 200, created.text
    _activate_seller(seller_headers)

    submitted = client.post(
        f"/api/seller/listings/{plugin_id}/submit",
        headers=seller_headers,
    )
    assert submitted.status_code == 200, submitted.text
    submission_id = str(submitted.json()["submission"]["id"]).strip()
    assert submission_id

    approved = client.post(
        f"/api/admin/submissions/{submission_id}/review",
        headers=admin_headers,
        json={"decision": "approved", "reason": "Approved for Phase 6 admin testing."},
    )
    assert approved.status_code == 200, approved.text

    checkout = client.post(
        f"/api/billing/packages/{plugin_id}/checkout",
        headers=buyer_headers,
    )
    assert checkout.status_code == 200, checkout.text
    order_id = str(checkout.json()["order_id"]).strip()
    assert order_id

    persistence = PersistenceService()
    refund_case = persistence.upsert_refund_case(
        order_id,
        {
            "reason": "Support-approved refund request",
            "status": "requested",
            "refund_amount_cents": 1500,
        },
    )
    refund_case_id = str(refund_case["id"]).strip()

    refunds = client.get("/api/admin/refunds?status=requested", headers=admin_headers)
    assert refunds.status_code == 200
    assert any(
        row["refund_case"]["id"] == refund_case_id
        for row in refunds.json()["items"]
    )

    processed_refund = client.post(
        f"/api/admin/refunds/{refund_case_id}/process",
        headers=admin_headers,
        json={"decision": "approve", "reason": "Refund approved after support review."},
    )
    assert processed_refund.status_code == 200, processed_refund.text
    assert processed_refund.json()["refund_case"]["status"] == "processed"
    assert processed_refund.json()["order"]["status"] == "refunded"

    lookup = client.get(f"/api/admin/support/orders/{order_id}", headers=admin_headers)
    assert lookup.status_code == 200
    assert lookup.json()["order"]["refund_case"]["status"] == "processed"
    assert len(lookup.json()["payment_events"]) >= 1

    repaired = client.post(
        "/api/admin/support/entitlements/repair",
        headers=admin_headers,
        json={
            "buyer_user_id": buyer_id,
            "listing_id": plugin_id,
            "action": "grant",
            "reason": "Support override after manual review.",
        },
    )
    assert repaired.status_code == 200, repaired.text
    assert repaired.json()["entitlement"]["status"] == "active"

    account_before = client.get(f"/api/admin/accounts/{buyer_id}", headers=admin_headers)
    assert account_before.status_code == 200
    assert account_before.json()["account_plan"]["plan_tier"] == "free"

    account_after = client.patch(
        f"/api/admin/accounts/{buyer_id}",
        headers=admin_headers,
        json={
            "quota_overrides": {"max_file_size_bytes": 10},
            "abuse_state": "warned",
            "abuse_reason": "Admin reviewing repeated upload issues.",
        },
    )
    assert account_after.status_code == 200, account_after.text
    assert account_after.json()["limits"]["quota_policy"]["max_file_size_bytes"] == 10
    assert account_after.json()["abuse_state"]["state"] == "warned"

    upload_check = client.post(
        "/api/account/uploads/check",
        headers=buyer_headers,
        json={
            "file_name": "large.txt",
            "content_type": "text/plain",
            "size_bytes": 11,
        },
    )
    assert upload_check.status_code == 200
    assert upload_check.json()["allowed"] is False
    assert upload_check.json()["reason"] == "file_too_large"

    abuse_queue = client.get(
        "/api/admin/accounts/abuse-queue?state=warned",
        headers=admin_headers,
    )
    assert abuse_queue.status_code == 200
    assert any(
        row["user_id"] == buyer_id
        for row in abuse_queue.json()["items"]
    )

    usage_repair = client.post(
        f"/api/admin/accounts/{buyer_id}/usage-repair",
        headers=admin_headers,
        json={"daily_upload_bytes": 0},
    )
    assert usage_repair.status_code == 200
    assert usage_repair.json()["quota_snapshot"]["daily_upload_bytes"] == 0

    storage_cleanup = client.post(
        f"/api/admin/accounts/{buyer_id}/storage-cleanup",
        headers=admin_headers,
    )
    assert storage_cleanup.status_code == 200
    assert storage_cleanup.json()["cleaned"] is True

    reconciliation = client.post(
        "/api/admin/finance/reconciliation/run",
        headers=admin_headers,
    )
    assert reconciliation.status_code == 200
    assert reconciliation.json()["run"]["status"] in {"passed", "needs_repair"}

    audit = client.get(
        "/api/admin/audit?action_type=refund_processed",
        headers=admin_headers,
    )
    assert audit.status_code == 200
    assert audit.json()["total"] >= 1

    notifications = client.get("/api/admin/notifications", headers=admin_headers)
    assert notifications.status_code == 200
    assert notifications.json()["count"] >= 1

    health = client.get("/api/admin/platform-health", headers=admin_headers)
    assert health.status_code == 200
    assert "submission_backlog" in health.json()
