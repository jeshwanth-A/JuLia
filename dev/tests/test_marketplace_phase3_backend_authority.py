from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from dev.backend.main import app
from dev.backend.services.persistence_service import PersistenceService


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_state(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 3 User"},
    )
    assert response.status_code == 200
    body = response.json()
    token = str(body.get("access_token", "")).strip()
    user = body.get("user") or {}
    user_id = str(user.get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post(
        "/api/projects",
        headers=headers,
        json={"name": name},
    )
    assert response.status_code == 200
    project = response.json()["project"]
    project_id = str(project["id"]).strip()
    assert project_id
    return project_id


def test_account_routes_cover_profile_sessions_limits_and_project_settings() -> None:
    headers, _user_id = _auth_context("phase3-account")
    project_id = _create_project(headers, "Phase 3 Account Project")

    profile = client.get("/api/account/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["user_id"]
    assert "buyer" in profile.json()["roles"]

    updated_profile = client.patch(
        "/api/account/profile",
        headers=headers,
        json={"display_name": "Phase 3 Display", "bio": "Account bio"},
    )
    assert updated_profile.status_code == 200
    assert updated_profile.json()["display_name"] == "Phase 3 Display"
    assert updated_profile.json()["bio"] == "Account bio"

    avatar = client.post(
        "/api/account/profile/avatar",
        headers=headers,
        json={
            "file_name": "avatar.png",
            "content_type": "image/png",
            "size_bytes": 128,
        },
    )
    assert avatar.status_code == 200
    assert avatar.json()["uploaded"] is True
    assert avatar.json()["avatar_url"]

    sessions = client.get("/api/account/sessions", headers=headers)
    assert sessions.status_code == 200
    assert sessions.json()["count"] >= 1
    assert sessions.json()["sessions"]

    billing = client.get("/api/account/billing", headers=headers)
    assert billing.status_code == 200
    assert billing.json()["plan"]["plan_tier"] == "free"

    usage = client.get("/api/account/usage", headers=headers)
    assert usage.status_code == 200
    assert "quota_snapshot" in usage.json()

    limits = client.get("/api/account/limits", headers=headers)
    assert limits.status_code == 200
    assert limits.json()["quota_policy"]["max_active_projects"] >= 1

    spend = client.get("/api/account/spend-summary", headers=headers)
    assert spend.status_code == 200
    assert spend.json()["marketplace_billed_cents"] == 0

    entitlements = client.get("/api/account/entitlements", headers=headers)
    assert entitlements.status_code == 200
    assert entitlements.json()["count"] == 0

    upload_check = client.post(
        "/api/account/uploads/check",
        headers=headers,
        json={
            "file_name": "notes.txt",
            "content_type": "text/plain",
            "size_bytes": 256,
            "project_id": project_id,
        },
    )
    assert upload_check.status_code == 200
    assert upload_check.json()["allowed"] is True
    assert upload_check.json()["project_id"] == project_id

    project_settings = client.get(
        f"/api/account/projects/{project_id}/settings",
        headers=headers,
    )
    assert project_settings.status_code == 200
    assert project_settings.json()["archive_state"] == "active"

    updated_settings = client.patch(
        f"/api/account/projects/{project_id}/settings",
        headers=headers,
        json={
            "default_model": "workspace",
            "default_agent": "agent.react",
            "theme": "sunrise",
            "package_activation": ["demo-package"],
        },
    )
    assert updated_settings.status_code == 200
    assert updated_settings.json()["default_agent"] == "agent.react"
    assert updated_settings.json()["theme"] == "sunrise"
    assert updated_settings.json()["package_activation"] == ["demo-package"]

    budget_policy = client.patch(
        f"/api/account/projects/{project_id}/budget-policy",
        headers=headers,
        json={
            "spend_warning_cents": 2500,
            "hard_cap_cents": 5000,
            "notification_email": True,
        },
    )
    assert budget_policy.status_code == 200
    assert budget_policy.json()["spend_warning_cents"] == 2500
    assert budget_policy.json()["hard_cap_cents"] == 5000
    assert budget_policy.json()["notification_email"] is True


def test_project_owned_runtime_scope_blocks_other_users() -> None:
    owner_headers, _owner_id = _auth_context("phase3-owner")
    intruder_headers, _intruder_id = _auth_context("phase3-intruder")
    project_id = _create_project(owner_headers, "Phase 3 Ownership Project")

    created = client.post(
        "/api/items",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "title": "Owner item",
            "content": "visible only to owner",
        },
    )
    assert created.status_code == 200
    item_id = created.json()["item_id"]

    forbidden_listing = client.get(
        "/api/items",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_listing.status_code == 404

    forbidden_item = client.get(
        f"/api/items/{item_id}",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_item.status_code == 404

    forbidden_tool_scope = client.get(
        "/api/tools",
        headers=intruder_headers,
        params={"project_id": project_id},
    )
    assert forbidden_tool_scope.status_code == 404


def test_private_listing_visibility_and_paid_entitlement_gate() -> None:
    seller_headers, seller_id = _auth_context("phase3-seller")
    buyer_headers, buyer_id = _auth_context("phase3-buyer")
    plugin_id = f"phase3-package-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()

    uploaded = client.post(
        "/api/packages/upload",
        headers=seller_headers,
        json={
            "id": plugin_id,
            "name": "Phase 3 Package",
            "description": "Private draft listing",
            "type": "tool",
            "version": "0.1.0",
            "entry": "main.py",
            "price_cents": 1500,
        },
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["plugin"]["id"] == plugin_id

    me_after_upload = client.get("/api/auth/me", headers=seller_headers)
    assert me_after_upload.status_code == 200
    assert me_after_upload.json()["user"]["is_seller"] is True

    seller_marketplace = client.get(
        "/api/packages/marketplace",
        headers=seller_headers,
        params={"per_page": 100},
    )
    assert seller_marketplace.status_code == 200
    seller_items = seller_marketplace.json()["items"]
    seller_listing = next(item for item in seller_items if item["id"] == plugin_id)
    assert seller_listing["visibility"] == "private"
    assert seller_listing["approval_state"] == "draft"

    buyer_marketplace = client.get(
        "/api/packages/marketplace",
        headers=buyer_headers,
        params={"per_page": 100},
    )
    assert buyer_marketplace.status_code == 200
    assert all(item["id"] != plugin_id for item in buyer_marketplace.json()["items"])

    persistence.upsert_plugin_marketplace_item(
        plugin_id,
        {
            "plugin_id": plugin_id,
            "price_cents": 1500,
            "currency": "usd",
            "download_url": "",
            "uploaded_by": seller_listing["uploaded_by"],
            "uploaded_at": seller_listing["uploaded_at"],
            "signature_sha256": seller_listing["signature_sha256"],
            "compatibility": seller_listing["compatibility"],
            "visibility": "public",
            "approval_state": "published",
            "seller_user_id": seller_id,
            "seller_display_name": seller_listing["seller_display_name"],
            "finance_state": seller_listing["finance_state"],
            "moderation_state": {"state": "approved"},
        },
    )

    public_marketplace = client.get(
        "/api/packages/marketplace",
        headers=buyer_headers,
        params={"per_page": 100},
    )
    assert public_marketplace.status_code == 200
    public_listing = next(
        item for item in public_marketplace.json()["items"] if item["id"] == plugin_id
    )
    assert public_listing["requires_purchase"] is True
    assert public_listing["has_access"] is False

    blocked_install = client.post(
        f"/api/packages/{plugin_id}/install",
        headers=buyer_headers,
    )
    assert blocked_install.status_code == 403

    persistence.upsert_entitlement(
        buyer_id,
        plugin_id,
        {
            "status": "active",
        },
    )

    buyer_entitlements = client.get("/api/account/entitlements", headers=buyer_headers)
    assert buyer_entitlements.status_code == 200
    assert any(
        row["listing_id"] == plugin_id
        for row in buyer_entitlements.json()["entitlements"]
    )

    installed = client.post(
        f"/api/packages/{plugin_id}/install",
        headers=buyer_headers,
    )
    assert installed.status_code == 200
    assert installed.json()["id"] == plugin_id
    assert installed.json()["installed"] is True
