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
from harness.fora.backend.services.plugin_service import PackageService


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
    return stripe_account_id


def _create_listing(plugin_id: str, headers: dict[str, str]) -> dict[str, object]:
    response = client.post(
        "/api/packages/upload",
        headers=headers,
        json={
            "id": plugin_id,
            "name": "Phase 5 Package",
            "description": "A Phase 5 marketplace trust backend test package.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": 1500,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["plugin"]


def _publish_listing(
    plugin_id: str,
    seller_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> str:
    submit = client.post(f"/api/packages/{plugin_id}/submit", headers=seller_headers)
    assert submit.status_code == 200, submit.text
    pending = client.get("/api/packages/admin/submissions", headers=admin_headers)
    assert pending.status_code == 200, pending.text
    item = next(row for row in pending.json()["items"] if row["plugin_id"] == plugin_id)
    submission_id = str(item["submission"]["id"]).strip()
    assert submission_id
    approved = client.post(
        f"/api/packages/admin/submissions/{submission_id}/review",
        headers=admin_headers,
        json={"decision": "approved", "reason": "Approved during Phase 5 test"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["submission"]["status"] == "published"
    return submission_id


def _publish_listing_rejected(
    plugin_id: str,
    seller_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> str:
    submit = client.post(f"/api/packages/{plugin_id}/submit", headers=seller_headers)
    assert submit.status_code == 200, submit.text
    pending = client.get("/api/packages/admin/submissions", headers=admin_headers)
    assert pending.status_code == 200, pending.text
    item = next(row for row in pending.json()["items"] if row["plugin_id"] == plugin_id)
    submission_id = str(item["submission"]["id"]).strip()
    assert submission_id
    rejected = client.post(
        f"/api/packages/admin/submissions/{submission_id}/review",
        headers=admin_headers,
        json={"decision": "rejected", "reason": "Needs more validation detail."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["submission"]["status"] == "rejected"
    return submission_id


def test_phase5_submission_workflow_enforces_review_and_publishes_trust_signals() -> None:
    seller_headers, _seller_id = _auth_context("phase5-seller", "Phase 5 Seller")
    admin_headers, _admin_id = _auth_context(
        "phase5-admin",
        "Phase 5 Admin",
        admin=True,
    )
    buyer_headers, _buyer_id = _auth_context("phase5-buyer", "Phase 5 Buyer")
    plugin_id = f"phase5-package-{uuid.uuid4().hex[:8]}"

    uploaded = _create_listing(plugin_id, seller_headers)
    assert uploaded["approval_state"] == "draft"
    assert uploaded["submission"]["status"] == "draft"
    assert uploaded["policy_report"]["submission_allowed"] is False
    assert any(
        item["code"] == "seller_onboarding"
        for item in uploaded["policy_report"]["blockers"]
    )

    seller_listings = client.get("/api/packages/seller/listings", headers=seller_headers)
    assert seller_listings.status_code == 200
    seller_item = next(
        item for item in seller_listings.json()["items"] if item["id"] == plugin_id
    )
    assert seller_item["trust_signals"]["latest_submission_status"] == "draft"

    _activate_seller(seller_headers)
    submitted = client.post(f"/api/packages/{plugin_id}/submit", headers=seller_headers)
    assert submitted.status_code == 200, submitted.text
    submitted_payload = submitted.json()
    assert submitted_payload["submission"]["status"] == "submitted"
    assert submitted_payload["policy_report"]["submission_allowed"] is True

    pending = client.get("/api/packages/admin/submissions", headers=admin_headers)
    assert pending.status_code == 200
    queue_item = next(row for row in pending.json()["items"] if row["plugin_id"] == plugin_id)
    assert any(
        risk["code"] == "new_listing_review"
        for risk in queue_item["risk_summary"]
    )

    _publish_listing(plugin_id, seller_headers, admin_headers)

    package_detail = client.get(f"/api/packages/{plugin_id}", headers=buyer_headers)
    assert package_detail.status_code == 200, package_detail.text
    trust = package_detail.json()["trust_signals"]
    assert trust["approval_badge"] is True
    assert trust["approval_state"] == "published"
    assert trust["version_history_count"] >= 1
    assert trust["seller_identity"]["display_name"] == "Phase 5 Seller"
    assert trust["review_count"] == 0


def test_phase5_verified_reviews_can_be_reported_and_hidden_by_moderation() -> None:
    seller_headers, _seller_id = _auth_context("phase5-review-seller", "Review Seller")
    admin_headers, _admin_id = _auth_context(
        "phase5-review-admin",
        "Review Admin",
        admin=True,
    )
    buyer_headers, _buyer_id = _auth_context("phase5-review-buyer", "Review Buyer")
    reporter_headers, _reporter_id = _auth_context(
        "phase5-review-reporter",
        "Review Reporter",
    )
    plugin_id = f"phase5-review-{uuid.uuid4().hex[:8]}"

    _create_listing(plugin_id, seller_headers)
    _activate_seller(seller_headers)
    _publish_listing(plugin_id, seller_headers, admin_headers)

    checkout = client.post(
        f"/api/billing/packages/{plugin_id}/checkout",
        headers=buyer_headers,
    )
    assert checkout.status_code == 200, checkout.text
    order_id = str(checkout.json()["order_id"]).strip()
    assert order_id

    review_response = client.post(
        f"/api/packages/{plugin_id}/reviews",
        headers=buyer_headers,
        json={
            "order_id": order_id,
            "rating": 5,
            "title": "Excellent package",
            "body": "This package worked smoothly and felt production-ready for the test.",
        },
    )
    assert review_response.status_code == 200, review_response.text
    review = review_response.json()["review"]
    review_id = str(review["id"]).strip()
    assert review["moderation_state"] == "visible"
    assert review_response.json()["package"]["review_summary"]["count"] == 1

    reviews_before = client.get(
        f"/api/packages/{plugin_id}/reviews",
        headers=buyer_headers,
    )
    assert reviews_before.status_code == 200
    assert reviews_before.json()["total"] == 1

    reported = client.post(
        f"/api/packages/reviews/{review_id}/report",
        headers=reporter_headers,
        json={"reason": "Potentially misleading marketing language."},
    )
    assert reported.status_code == 200, reported.text
    assert reported.json()["review"]["moderation_state"] == "flagged"

    report_queue = client.get(
        "/api/packages/admin/review-reports",
        headers=admin_headers,
    )
    assert report_queue.status_code == 200
    review_report = next(
        row for row in report_queue.json()["items"] if row["review"]["id"] == review_id
    )
    assert review_report["report"]["status"] == "open"

    hidden = client.post(
        f"/api/packages/admin/reviews/{review_id}/moderate",
        headers=admin_headers,
        json={"action": "hide", "reason": "Hidden after moderation review."},
    )
    assert hidden.status_code == 200, hidden.text
    assert hidden.json()["review"]["moderation_state"] == "hidden"
    assert all(report["status"] == "resolved" for report in hidden.json()["reports"])

    reviews_after = client.get(
        f"/api/packages/{plugin_id}/reviews",
        headers=buyer_headers,
    )
    assert reviews_after.status_code == 200
    assert reviews_after.json()["total"] == 0

    package_after = client.get(f"/api/packages/{plugin_id}", headers=buyer_headers)
    assert package_after.status_code == 200
    assert package_after.json()["trust_signals"]["review_count"] == 0


def test_phase5_reviews_require_completed_purchase() -> None:
    persistence = PersistenceService()
    service = PackageService()
    buyer_id = "phase5-pending-review-buyer"
    plugin_id = f"phase5-pending-review-{uuid.uuid4().hex[:8]}"

    persistence.upsert_plugin_marketplace_item(
        plugin_id,
        {
            "plugin_id": plugin_id,
            "name": "Pending Review Package",
            "description": "Paid package review gate fixture.",
            "version": "0.1.0",
            "type": "tool",
            "entry": "main.py",
            "price_cents": 1500,
            "currency": "usd",
            "visibility": "public",
            "approval_state": "published",
            "seller_user_id": "phase5-review-seller",
            "seller_display_name": "Review Seller",
            "moderation_state": {"state": "approved"},
        },
    )
    pending_order_id = f"order_pending_review_{uuid.uuid4().hex[:8]}"
    persistence.upsert_marketplace_order(
        pending_order_id,
        {
            "buyer_user_id": buyer_id,
            "seller_user_id": "phase5-review-seller",
            "primary_listing_plugin_id": plugin_id,
            "plugin_id": plugin_id,
            "status": "pending",
            "currency": "usd",
            "total_cents": 1500,
            "pending_checkout_session_id": "cs_pending_review",
        },
    )

    with pytest.raises(PermissionError, match="completed purchases"):
        service.submit_review(
            buyer_id,
            plugin_id,
            {
                "order_id": pending_order_id,
                "rating": 5,
                "title": "Unpaid review",
                "body": "This should not be accepted before payment completion.",
            },
        )

    completed_order_id = f"order_completed_review_{uuid.uuid4().hex[:8]}"
    persistence.upsert_marketplace_order(
        completed_order_id,
        {
            "buyer_user_id": buyer_id,
            "seller_user_id": "phase5-review-seller",
            "primary_listing_plugin_id": plugin_id,
            "plugin_id": plugin_id,
            "status": "completed",
            "currency": "usd",
            "total_cents": 1500,
        },
    )

    with pytest.raises(PermissionError, match="active entitlement"):
        service.submit_review(
            buyer_id,
            plugin_id,
            {
                "order_id": completed_order_id,
                "rating": 5,
                "title": "Missing entitlement",
                "body": "A completed order still needs the matching entitlement.",
            },
        )

    persistence.upsert_entitlement(
        buyer_id,
        plugin_id,
        {
            "order_id": completed_order_id,
            "status": "active",
        },
    )
    review_response = service.submit_review(
        buyer_id,
        plugin_id,
        {
            "order_id": completed_order_id,
            "rating": 5,
            "title": "Verified review",
            "body": "Completed purchases with active entitlement can review.",
        },
    )
    assert review_response["review"]["moderation_state"] == "visible"
    assert service.list_plugin_reviews(plugin_id)["total"] == 1


def test_phase5_rejected_listing_can_request_appeal() -> None:
    seller_headers, _seller_id = _auth_context("phase5-appeal-seller", "Appeal Seller")
    admin_headers, _admin_id = _auth_context(
        "phase5-appeal-admin",
        "Appeal Admin",
        admin=True,
    )
    plugin_id = f"phase5-appeal-{uuid.uuid4().hex[:8]}"

    _create_listing(plugin_id, seller_headers)
    _activate_seller(seller_headers)
    submission_id = _publish_listing_rejected(plugin_id, seller_headers, admin_headers)

    feedback = client.get(
        f"/api/packages/{plugin_id}/moderation-feedback",
        headers=seller_headers,
    )
    assert feedback.status_code == 200
    assert feedback.json()["submission"]["id"] == submission_id
    assert feedback.json()["submission"]["status"] == "rejected"

    appealed = client.post(
        f"/api/packages/{plugin_id}/appeal",
        headers=seller_headers,
        json={"reason": "We fixed the concerns and want another review pass."},
    )
    assert appealed.status_code == 200, appealed.text
    assert appealed.json()["submission"]["appeal_state"] == "requested"
    assert appealed.json()["package"]["submission"]["appeal_state"] == "requested"


def test_phase5_suspension_preserves_entitlements_and_blocks_new_commerce() -> None:
    seller_headers, _seller_id = _auth_context(
        "phase5-suspend-seller",
        "Suspend Seller",
    )
    admin_headers, _admin_id = _auth_context(
        "phase5-suspend-admin",
        "Suspend Admin",
        admin=True,
    )
    buyer_headers, buyer_id = _auth_context("phase5-suspend-buyer", "Suspend Buyer")
    second_buyer_headers, _other_buyer_id = _auth_context(
        "phase5-suspend-other",
        "Second Buyer",
    )
    plugin_id = f"phase5-suspend-{uuid.uuid4().hex[:8]}"

    _create_listing(plugin_id, seller_headers)
    _activate_seller(seller_headers)
    _publish_listing(plugin_id, seller_headers, admin_headers)

    checkout = client.post(
        f"/api/billing/packages/{plugin_id}/checkout",
        headers=buyer_headers,
    )
    assert checkout.status_code == 200, checkout.text

    suspended = client.post(
        f"/api/packages/admin/listings/{plugin_id}/moderate",
        headers=admin_headers,
        json={"action": "suspend", "reason": "Security issue discovered."},
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["package"]["approval_state"] == "suspended"

    entitlements = client.get("/api/account/entitlements", headers=buyer_headers)
    assert entitlements.status_code == 200
    assert any(
        row["listing_id"] == plugin_id and row["status"] == "active"
        for row in entitlements.json()["entitlements"]
    )

    blocked_checkout = client.post(
        f"/api/billing/packages/{plugin_id}/checkout",
        headers=second_buyer_headers,
    )
    assert blocked_checkout.status_code == 403
    assert "not currently approved" in blocked_checkout.json()["detail"]

    blocked_install = client.post(
        f"/api/packages/{plugin_id}/install",
        headers=buyer_headers,
    )
    assert blocked_install.status_code == 403
    assert "new installations are blocked" in blocked_install.json()["detail"]

    persistence = PersistenceService()
    assert persistence.has_active_entitlement(buyer_id, plugin_id) is True
