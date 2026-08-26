from __future__ import annotations

import os
import uuid

from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.personalization_service import PersonalizationService


client = TestClient(app)


def _auth_headers(prefix: str) -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Phase 6 User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_single_correction_is_logged_but_does_not_create_proposal() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    result = service.record_correction(
        user_id,
        project_id,
        original_decision={
            "classification": "ask",
            "source_policy_field": "ask_before_irreversible",
        },
        corrected_to="execute",
        session_id="session-a",
    )

    assert result["proposal_created"] is False
    assert result["proposal"] is None
    assert result["learning_state"]["matching_corrections"] == 1
    assert result["learning_state"]["ready_for_review"] is False

    proposals = service.list_proposed_updates(user_id)
    assert proposals["count"] == 0

    events = service.list_learning_events(user_id)
    assert events["count"] >= 1
    assert any(event["event_type"] == "correction_logged" for event in events["events"])


def test_repeated_corrections_create_reviewable_proposal_and_accept_updates_profile() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    for index in range(3):
        result = service.record_correction(
            user_id,
            project_id,
            original_decision={
                "classification": "ask",
                "source_policy_field": "ask_before_irreversible",
            },
            corrected_to="execute",
            session_id=f"session-{index}",
        )

    assert result["proposal_created"] is True
    proposal = result["proposal"]
    assert proposal is not None
    assert proposal["profile_tier"] == "user"
    assert proposal["target_path"] == "autonomy.ask_before_irreversible"
    assert proposal["proposed_profile_value"] is False

    accepted = service.accept_proposed_update(user_id, proposal["proposal_id"])
    assert accepted["accepted"] is True

    user_profile = service.get_user_profile(user_id)
    assert user_profile["profile"]["autonomy"]["ask_before_irreversible"] is False

    events = service.list_learning_events(user_id)
    accepted_event = next(
        event for event in events["events"] if event["event_type"] == "proposal_accepted"
    )
    assert accepted_event["revertible"] is True


def test_revert_learning_event_restores_previous_value() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    proposal_id = ""
    for index in range(3):
        result = service.record_correction(
            user_id,
            project_id,
            original_decision={
                "classification": "ask",
                "source_policy_field": "prefer_infer_over_ask",
            },
            corrected_to="infer",
            session_id=f"session-{index}",
        )
        proposal = result.get("proposal")
        if proposal:
            proposal_id = str(proposal["proposal_id"])

    assert proposal_id
    accepted = service.accept_proposed_update(user_id, proposal_id)
    accepted_event_id = str(accepted["event"]["event_id"])

    reverted = service.revert_learning_event(user_id, accepted_event_id)
    assert reverted["reverted"] is True

    user_profile = service.get_user_profile(user_id)
    assert user_profile["profile"]["clarification"]["prefer_infer_over_ask"] is False


def test_phase6_learning_routes_support_review_and_revert_flow() -> None:
    headers = _auth_headers("phase6-learning")
    project_id = f"phase6-project-{uuid.uuid4().hex[:8]}"

    latest: dict[str, object] | None = None
    for index in range(3):
        response = client.post(
            "/api/preferences/policy/corrections",
            headers=headers,
            json={
                "project_id": project_id,
                "original_decision": {
                    "classification": "ask",
                    "source_policy_field": "ask_before_irreversible",
                },
                "corrected_to": "execute",
                "session_id": f"router-session-{index}",
            },
        )
        assert response.status_code == 200, response.text
        latest = response.json()

    assert latest is not None
    proposal = latest["proposal"]
    assert proposal["proposal_id"]

    proposals = client.get("/api/preferences/learning/proposals", headers=headers)
    assert proposals.status_code == 200, proposals.text
    assert proposals.json()["count"] >= 1

    accept = client.post(
        f"/api/preferences/learning/proposals/{proposal['proposal_id']}/accept",
        headers=headers,
    )
    assert accept.status_code == 200, accept.text
    accept_payload = accept.json()
    assert accept_payload["accepted"] is True
    accepted_event_id = accept_payload["event"]["event_id"]

    events = client.get("/api/preferences/learning/events?limit=20", headers=headers)
    assert events.status_code == 200, events.text
    assert any(
        event["event_type"] == "proposal_accepted" for event in events.json()["events"]
    )

    revert = client.post(
        f"/api/preferences/learning/events/{accepted_event_id}/revert",
        headers=headers,
    )
    assert revert.status_code == 200, revert.text
    assert revert.json()["reverted"] is True


def test_phase6_category_revert_route_resets_only_requested_category() -> None:
    headers = _auth_headers("phase6-category")

    updated = client.patch(
        "/api/preferences/user",
        headers=headers,
        json={
            "changes": {
                "autonomy": {"ask_before_irreversible": False},
                "communication": {"tone": "casual"},
            }
        },
    )
    assert updated.status_code == 200, updated.text
    payload = updated.json()["profile"]
    assert payload["autonomy"]["ask_before_irreversible"] is False
    assert payload["communication"]["tone"] == "casual"

    reverted = client.post(
        "/api/preferences/learning/revert",
        headers=headers,
        json={"profile_tier": "user", "category": "autonomy"},
    )
    assert reverted.status_code == 200, reverted.text
    reverted_payload = reverted.json()
    assert reverted_payload["profile"]["autonomy"]["ask_before_irreversible"] is True
    assert reverted_payload["profile"]["communication"]["tone"] == "casual"
    assert reverted_payload["event"]["event_type"] == "category_reverted"
