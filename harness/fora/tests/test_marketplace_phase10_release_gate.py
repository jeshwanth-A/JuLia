from __future__ import annotations

import json
from threading import RLock
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.adapters.stripe_adapter import construct_stripe_event
from harness.fora.backend.main import app
from harness.fora.backend.services import auth_service as auth_module
from harness.fora.backend.services import billing_service as billing_module
from harness.fora.backend.services import plugin_service as plugin_module
from harness.fora.backend.services.billing_service import BillingService, validate_billing_guardrails
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.backend.services.plugin_service import PluginService
from system.packages.plugin_manifest import validate_plugin_entry_path


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    client.cookies.clear()
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.delenv("PYTHON_ENV", raising=False)
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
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
    assert response.status_code == 200, response.text
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user = body.get("user") or {}
    user_id = str(user.get("id", "")).strip()
    assert token
    assert user_id
    if admin:
        auth_module.grant_user_role(user_id, "admin")
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_listing(headers: dict[str, str], plugin_id: str, *, price_cents: int) -> None:
    response = client.post(
        "/api/seller/listings",
        headers=headers,
        json={
            "id": plugin_id,
            "name": plugin_id.replace("-", " ").title(),
            "description": f"{plugin_id} listing for Phase 10 release-gate coverage.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": price_cents,
            "compatibility": {"min_julia_version": "0.1.0"},
        },
    )
    assert response.status_code == 200, response.text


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


def _submit_listing(headers: dict[str, str], plugin_id: str) -> str:
    submitted = client.post(
        f"/api/seller/listings/{plugin_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    submission_id = str(submitted.json()["submission"]["id"]).strip()
    assert submission_id
    return submission_id


def test_marketplace_rejects_unsafe_package_delivery_urls() -> None:
    seller_headers, _seller_id = _auth_context(
        "phase10-delivery-url",
        "Phase 10 Delivery Seller",
    )
    plugin_id = f"phase10-delivery-{uuid.uuid4().hex[:8]}"

    unsafe_create = client.post(
        "/api/seller/listings",
        headers=seller_headers,
        json={
            "id": f"{plugin_id}-bad",
            "name": "Unsafe Delivery Package",
            "description": "Attempts to persist an executable delivery URL.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "download_url": "javascript:alert(document.domain)",
        },
    )
    assert unsafe_create.status_code == 400, unsafe_create.text
    assert "http or https URL" in unsafe_create.text

    created = client.post(
        "/api/seller/listings",
        headers=seller_headers,
        json={
            "id": plugin_id,
            "name": "Safe Delivery Package",
            "description": "Uses a safe external delivery URL.",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "download_url": "https://packages.example.com/safe.zip",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["package"]["download_url"] == "https://packages.example.com/safe.zip"

    unsafe_update = client.patch(
        f"/api/seller/listings/{plugin_id}",
        headers=seller_headers,
        json={"download_url": "data:text/html,<script>alert(1)</script>"},
    )
    assert unsafe_update.status_code == 400, unsafe_update.text
    assert "http or https URL" in unsafe_update.text

    unsafe_version = client.post(
        f"/api/seller/listings/{plugin_id}/versions",
        headers=seller_headers,
        json={
            "version": "0.1.1",
            "download_url": "file:///tmp/package.zip",
        },
    )
    assert unsafe_version.status_code == 400, unsafe_version.text
    assert "http or https URL" in unsafe_version.text

    cleared = client.patch(
        f"/api/seller/listings/{plugin_id}",
        headers=seller_headers,
        json={"download_url": ""},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["package"]["download_url"] == ""


def test_phase10_package_upload_rejects_traversing_entry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    available_root = tmp_path / "packages" / "available"
    outside_entry = tmp_path / "packages" / "installed" / "base-providers" / "main.py"

    class _Runtime:
        def __init__(self) -> None:
            self.lock = RLock()
            self.packages_available_root = available_root

    runtime = _Runtime()
    monkeypatch.setattr(plugin_module, "get_runtime", lambda: runtime)

    with pytest.raises(ValueError, match="entry"):
        PluginService().upload_plugin(
            "seller-entry-scope",
            {
                "id": "phase10-entry-scope",
                "name": "Entry Scope Package",
                "description": "Rejects an entry path outside the package directory.",
                "type": "tool",
                "version": "0.1.0",
                "entry": "../../installed/base-providers/main.py",
                "download_url": "https://packages.example.com/safe.zip",
            },
        )

    assert not outside_entry.exists()
    assert not (available_root / "phase10-entry-scope").exists()


@pytest.mark.parametrize(
    "entry",
    [
        "../main.py",
        "nested/../main.py",
        "/tmp/main.py",
        "C:/tmp/main.py",
        "nested//main.py",
        "nested/./main.py",
        "nested/",
    ],
)
def test_phase10_package_manifest_rejects_unsafe_entry_segments(entry: str) -> None:
    with pytest.raises(ValueError, match="inside the plugin directory"):
        validate_plugin_entry_path(entry)


def _approve_submission(
    headers: dict[str, str],
    submission_id: str,
    *,
    reason: str,
) -> None:
    approved = client.post(
        f"/api/admin/submissions/{submission_id}/review",
        headers=headers,
        json={"decision": "approved", "reason": reason},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["submission"]["status"] == "published"


def test_phase10_production_blocks_mock_seller_onboarding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")

    class _StubPersistenceService:
        def upsert_seller_profile(self, user_id: str, _payload: dict[str, object]) -> dict[str, str]:
            return {"id": f"seller-{user_id}"}

        def upsert_seller_stripe_account(
            self,
            _seller_id: str,
            _payload: dict[str, object],
        ) -> dict[str, str]:
            return {}

        def get_seller_stripe_account(self, _seller_id: str) -> dict[str, str]:
            return {}

    class _StubOperationsRecorder:
        def audit_action(self, **_kwargs: object) -> dict[str, str]:
            return {}

    monkeypatch.setattr(billing_module, "PersistenceService", _StubPersistenceService)
    monkeypatch.setattr(
        billing_module,
        "MarketplaceOperationsRecorder",
        _StubOperationsRecorder,
    )

    service = BillingService()

    with pytest.raises(RuntimeError, match="Stripe credentials are required in production"):
        service.create_seller_onboarding(user_id="seller-phase10-prod")


def test_phase10_production_webhooks_require_verified_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_phase10")

    with pytest.raises(PermissionError, match="Stripe-Signature"):
        construct_stripe_event(
            payload=b"{}",
            signature=None,
            webhook_secret="whsec_phase10",
        )
    with pytest.raises(PermissionError, match="disabled in production"):
        construct_stripe_event(
            payload=b"{}",
            signature="mock",
            webhook_secret="whsec_phase10",
        )

    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="STRIPE_SECRET_KEY"):
        validate_billing_guardrails()


def test_phase10_production_billing_writes_fail_closed_without_stripe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)

    class _StubPersistenceService:
        pass

    class _StubOperationsRecorder:
        def audit_action(self, **_kwargs: object) -> dict[str, str]:
            return {}

    monkeypatch.setattr(billing_module, "PersistenceService", _StubPersistenceService)
    monkeypatch.setattr(
        billing_module,
        "MarketplaceOperationsRecorder",
        _StubOperationsRecorder,
    )

    service = BillingService()

    with pytest.raises(RuntimeError, match="start subscriptions"):
        service.start_subscription("buyer-phase10-prod", "pro")

    with pytest.raises(RuntimeError, match="create paid package checkouts"):
        service.create_plugin_checkout(
            user_id="buyer-phase10-prod",
            plugin_id="phase10-tool",
            plugin_name="Phase10 Tool",
            amount_cents=2500,
        )


def test_phase10_production_webhooks_require_configured_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)

    class _StubPersistenceService:
        pass

    class _StubOperationsRecorder:
        def audit_action(self, **_kwargs: object) -> dict[str, str]:
            return {}

    monkeypatch.setattr(billing_module, "PersistenceService", _StubPersistenceService)
    monkeypatch.setattr(
        billing_module,
        "MarketplaceOperationsRecorder",
        _StubOperationsRecorder,
    )

    service = BillingService()

    with pytest.raises(RuntimeError, match="STRIPE_WEBHOOK_SECRET"):
        service.process_webhook(payload=b"{}", signature="mock")


def test_phase10_platform_health_and_audit_cover_release_gate_flows() -> None:
    seller_headers, _seller_id = _auth_context("phase10-seller", "Phase 10 Seller")
    buyer_headers, _buyer_id = _auth_context("phase10-buyer", "Phase 10 Buyer")
    admin_headers, _admin_id = _auth_context(
        "phase10-admin",
        "Phase 10 Admin",
        admin=True,
    )

    released_plugin_id = f"phase10-release-{uuid.uuid4().hex[:8]}"
    queued_plugin_id = f"phase10-queued-{uuid.uuid4().hex[:8]}"

    _create_listing(seller_headers, released_plugin_id, price_cents=2400)
    _create_listing(seller_headers, queued_plugin_id, price_cents=1800)
    _activate_seller(seller_headers)

    released_submission_id = _submit_listing(seller_headers, released_plugin_id)
    _approve_submission(
        admin_headers,
        released_submission_id,
        reason="Approved for Phase 10 release-gate coverage.",
    )

    queued_submission_id = _submit_listing(seller_headers, queued_plugin_id)
    assert queued_submission_id

    checkout = client.post(
        f"/api/billing/packages/{released_plugin_id}/checkout",
        headers=buyer_headers,
    )
    assert checkout.status_code == 200, checkout.text
    assert checkout.json()["order_id"]

    health = client.get("/api/admin/platform-health", headers=admin_headers)
    assert health.status_code == 200, health.text
    payload = health.json()

    assert payload["pending_submissions_count"] == payload["submission_backlog"]
    assert payload["review_abuse_reports_count"] == payload["open_review_reports"]
    assert payload["payout_failures_count"] == payload["payout_failures"]
    assert payload["pending_refunds_count"] == payload["pending_refunds"]
    assert payload["open_disputes_count"] == payload["open_disputes"]
    assert payload["fraud_alert_count"] == payload["abuse_cases"]

    observability = payload["flow_observability"]
    assert observability["buyer_checkout"]["completed_orders"] >= 1
    assert observability["seller_onboarding"]["active_accounts"] >= 1
    assert observability["moderation"]["submitted_items"] >= 1
    assert observability["payout"]["pending_transfers"] >= 1
    assert observability["entitlement"]["active_entitlements"] >= 1

    persistence = PersistenceService()
    audit_rows = persistence.list_marketplace_audit_events(limit=100)
    action_types = {str(row.get("action_type", "")).strip() for row in audit_rows}
    assert "seller_onboarding_link_created" in action_types
    assert "checkout_created" in action_types
    assert "entitlement_granted" in action_types
