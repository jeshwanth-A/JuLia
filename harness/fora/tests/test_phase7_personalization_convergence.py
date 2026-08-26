from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.personalization_service import PersonalizationService


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")


def _auth_headers(prefix: str) -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "Phase 7 Personalization User",
        },
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_phase7_convergence_report_covers_all_personalization_scenarios() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    report = service.get_convergence_report(user_id, project_id)

    scenario_ids = {scenario["scenario_id"] for scenario in report["scenarios"]}
    assert scenario_ids == {
        "low_question_user",
        "high_explanation_user",
        "speed_first_coding_user",
        "safety_first_user",
        "project_specific_conventions",
        "brain_switching_preserves_user_fit",
    }
    assert set(report["metrics"]) == {
        "unnecessary_questions_reduced",
        "successful_default_inference_increased",
        "user_override_frequency_reduced",
        "consistency_across_brains_improved",
    }
    assert report["status"] == "pass"


def test_phase7_prompt_block_includes_project_commands_and_coding_preferences() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    service.update_user_profile(
        user_id,
        {
            "coding_style": {
                "style_guide": "pep8",
                "naming_convention": "snake_case",
                "prefer_type_hints": True,
                "extra_notes": "Keep changes small unless the task explicitly needs a refactor.",
            }
        },
    )
    service.update_project_profile(
        user_id,
        project_id,
        {
            "project_conventions": {
                "description": "Prefer src/modules layout.",
                "file_naming": "kebab-case",
            },
            "verification_flow": {
                "primary_method": "local",
                "local_test_command": "pytest -q",
            },
        },
    )

    prompt = service.get_collaboration_prompt_block(user_id, project_id)["prompt_block"]
    assert "Preferred style guide: pep8." in prompt
    assert "Preferred naming convention: snake_case." in prompt
    assert "Prefer adding or preserving type hints" in prompt
    assert (
        "Additional coding notes: Keep changes small unless the task explicitly needs a refactor."
        in prompt
    )
    assert "Project convention: Prefer src/modules layout." in prompt
    assert "Preferred local verification command: pytest -q" in prompt


def test_phase7_turn_payload_exposes_project_conventions_in_safe_slice() -> None:
    service = PersonalizationService()
    user_id = f"user-{uuid.uuid4().hex[:8]}"
    project_id = f"project-{uuid.uuid4().hex[:8]}"

    service.update_user_profile(
        user_id,
        {
            "coding_style": {
                "extra_notes": "Always preserve the public REST contract.",
            }
        },
    )

    service.update_project_profile(
        user_id,
        project_id,
        {
            "project_conventions": {
                "description": "Prefer feature folders.",
                "file_naming": "kebab-case",
            },
            "verification_flow": {
                "primary_method": "local",
                "local_test_command": "npm test",
            },
        },
    )

    payload = service.get_turn_injection_payload(user_id, project_id)
    assert (
        payload["user_profile_slice"]["coding_style"]["extra_notes"]
        == "Always preserve the public REST contract."
    )
    assert (
        payload["project_profile_slice"]["project_conventions"]["description"]
        == "Prefer feature folders."
    )
    assert (
        payload["project_profile_slice"]["project_conventions"]["file_naming"]
        == "kebab-case"
    )
    assert (
        payload["project_profile_slice"]["verification_flow"]["local_test_command"]
        == "npm test"
    )


def test_phase7_evaluation_route_returns_convergence_report() -> None:
    headers = _auth_headers("phase7-personalization")

    response = client.get("/api/preferences/evaluation", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "pass"
    assert body["metrics"]["unnecessary_questions_reduced"]["passed"] is True
    assert any(
        scenario["scenario_id"] == "brain_switching_preserves_user_fit"
        for scenario in body["scenarios"]
    )
