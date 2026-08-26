"""Tests for Phase 3 PersonalizationService methods and router endpoints.

Validates that the policy engine, preset, correction, and prompt block
methods work correctly through the service layer and the API router.
"""

from __future__ import annotations

import pytest

from harness.fora.backend.services.personalization_service import PersonalizationService
from harness.fora.backend.routers.preferences import (
    CorrectionRecordRequest,
    PolicyEvaluateRequest,
    PolicyPresetApplyRequest,
    PromptBlockRequest,
    router,
)


# =========================================================================
# Service layer
# =========================================================================


@pytest.fixture()
def service() -> PersonalizationService:
    return PersonalizationService()


USER_ID = "test-user-phase3"
PROJECT_ID = "test-project-phase3"


class TestServiceListPolicyPresets:
    def test_list_returns_all_presets(self, service: PersonalizationService):
        result = service.list_policy_presets()
        assert result["count"] >= 6
        ids = {p["preset_id"] for p in result["presets"]}
        assert "ask_me_less" in ids
        assert "cautious" in ids
        assert "always_run_tests" in ids

    def test_preset_shape(self, service: PersonalizationService):
        result = service.list_policy_presets()
        for preset in result["presets"]:
            assert "preset_id" in preset
            assert "label" in preset
            assert "description" in preset
            assert "overrides" in preset
            assert isinstance(preset["overrides"], dict)


class TestServiceGetPolicyPreset:
    def test_get_existing_preset(self, service: PersonalizationService):
        result = service.get_policy_preset("ask_me_less")
        assert result["preset_id"] == "ask_me_less"
        assert result["label"] == "Ask me less"
        assert result["overrides"]["prefer_infer_over_ask"] is True

    def test_get_unknown_preset_raises(self, service: PersonalizationService):
        with pytest.raises(KeyError, match="Unknown policy preset"):
            service.get_policy_preset("nonexistent_preset")


class TestServiceEvaluatePolicy:
    def test_routine_action_returns_execute(self, service: PersonalizationService):
        result = service.evaluate_policy(
            USER_ID,
            PROJECT_ID,
            {"action_type": "code_change", "risk_level": "routine"},
        )
        assert result["classification"] == "execute"
        assert "action_context" in result
        assert result["action_context"]["action_type"] == "code_change"

    def test_destructive_action_returns_ask(self, service: PersonalizationService):
        result = service.evaluate_policy(
            USER_ID,
            PROJECT_ID,
            {"action_type": "file_delete", "risk_level": "destructive"},
        )
        assert result["classification"] == "ask"

    def test_unknown_fields_ignored(self, service: PersonalizationService):
        # Extra keys in action_context that are not ActionContext fields
        result = service.evaluate_policy(
            USER_ID,
            PROJECT_ID,
            {"action_type": "code_change", "bogus_field": "whatever"},
        )
        assert result["classification"] == "execute"

    def test_empty_context_defaults(self, service: PersonalizationService):
        result = service.evaluate_policy(USER_ID, PROJECT_ID, {})
        assert "classification" in result

    def test_session_overrides_affect_policy(self, service: PersonalizationService):
        # With ask_before_irreversible=False override, destructive should not ask
        result = service.evaluate_policy(
            USER_ID,
            PROJECT_ID,
            {"action_type": "file_delete", "risk_level": "destructive"},
            session_overrides={"ask_before_irreversible": False},
        )
        # The override should flow through to the policy engine
        assert result["classification"] != "ask"

    def test_result_contains_annotation(self, service: PersonalizationService):
        result = service.evaluate_policy(
            USER_ID,
            PROJECT_ID,
            {"action_type": "code_change"},
        )
        assert "annotation" in result
        assert "source_layers" in result["annotation"]


class TestServiceApplyPolicyPreset:
    def test_apply_valid_preset(self, service: PersonalizationService):
        result = service.apply_policy_preset(USER_ID, PROJECT_ID, "ask_me_less")
        assert result["preset_id"] == "ask_me_less"
        assert "applied_overrides" in result
        assert "effective_policy" in result
        assert "merge_provenance" in result
        # The effective policy should reflect the preset's overrides
        assert result["effective_policy"]["prefer_infer_over_ask"] is True

    def test_apply_unknown_preset_raises(self, service: PersonalizationService):
        with pytest.raises(KeyError, match="Unknown policy preset"):
            service.apply_policy_preset(USER_ID, PROJECT_ID, "nonexistent")

    def test_apply_cautious_preset(self, service: PersonalizationService):
        result = service.apply_policy_preset(USER_ID, PROJECT_ID, "cautious")
        assert result["effective_policy"]["ask_before_irreversible"] is True
        assert result["effective_policy"]["prefer_infer_over_ask"] is False


class TestServiceRecordCorrection:
    def test_record_correction_basic(self, service: PersonalizationService):
        result = service.record_correction(
            USER_ID,
            PROJECT_ID,
            original_decision={
                "classification": "ask",
                "reason": "destructive",
                "source_policy_field": "ask_before_irreversible",
            },
            corrected_to="execute",
        )
        assert result["user_id"] == USER_ID
        assert result["original_classification"] == "ask"
        assert result["corrected_to"] == "execute"
        assert result["category"] == "autonomy"
        assert result["correction_id"]  # non-empty
        assert result["timestamp"]  # non-empty

    def test_record_correction_with_action_context(
        self, service: PersonalizationService
    ):
        result = service.record_correction(
            USER_ID,
            PROJECT_ID,
            original_decision={"classification": "ask"},
            corrected_to="execute",
            action_context={"action_type": "file_delete", "risk_level": "destructive"},
        )
        assert result["action_context"]["action_type"] == "file_delete"

    def test_record_correction_proposes_update(self, service: PersonalizationService):
        result = service.record_correction(
            USER_ID,
            PROJECT_ID,
            original_decision={
                "classification": "ask",
                "source_policy_field": "prefer_infer_over_ask",
            },
            corrected_to="infer",
        )
        assert result["proposed_update"].get("field") == "prefer_infer_over_ask"
        assert result["proposed_update"].get("proposed_value") is True

    def test_record_correction_invalid_classification_defaults(
        self, service: PersonalizationService
    ):
        # Invalid classification value should default to EXECUTE
        result = service.record_correction(
            USER_ID,
            PROJECT_ID,
            original_decision={"classification": "invalid_value"},
            corrected_to="ask",
        )
        assert result["original_classification"] == "execute"


class TestServiceGetCollaborationPromptBlock:
    def test_returns_prompt_block(self, service: PersonalizationService):
        result = service.get_collaboration_prompt_block(USER_ID, PROJECT_ID)
        assert "prompt_block" in result
        assert "effective_policy" in result
        assert "merge_provenance" in result
        assert "COLLABORATION_POLICY_BLOCK" in result["prompt_block"]

    def test_prompt_block_with_overrides(self, service: PersonalizationService):
        result = service.get_collaboration_prompt_block(
            USER_ID,
            PROJECT_ID,
            session_overrides={"prefer_infer_over_ask": True},
        )
        block = result["prompt_block"]
        assert "infer a reasonable default" in block.lower()

    def test_prompt_block_effective_policy_shape(self, service: PersonalizationService):
        result = service.get_collaboration_prompt_block(USER_ID, PROJECT_ID)
        policy = result["effective_policy"]
        assert "ask_before_irreversible" in policy
        assert "propose_plan_threshold" in policy
        assert "prefer_infer_over_ask" in policy


# =========================================================================
# Router request model validation
# =========================================================================


class TestRequestModels:
    def test_policy_evaluate_request_defaults(self):
        req = PolicyEvaluateRequest()
        assert req.project_id == ""
        assert req.action_context == {}
        assert req.session_overrides == {}

    def test_policy_preset_apply_requires_preset_id(self):
        with pytest.raises(Exception):
            PolicyPresetApplyRequest(project_id="")  # type: ignore[call-arg]

    def test_correction_record_requires_corrected_to(self):
        with pytest.raises(Exception):
            CorrectionRecordRequest(  # type: ignore[call-arg]
                original_decision={"classification": "ask"},
            )

    def test_prompt_block_request_defaults(self):
        req = PromptBlockRequest()
        assert req.project_id == ""
        assert req.session_overrides == {}


# =========================================================================
# Router structure
# =========================================================================


class TestRouterStructure:
    def test_router_has_policy_endpoints(self):
        paths = [getattr(route, "path", "") for route in router.routes]
        assert "/api/preferences/policy/evaluate" in paths
        assert "/api/preferences/policy/presets" in paths
        assert "/api/preferences/policy/presets/{preset_id}" in paths
        assert "/api/preferences/policy/presets/{preset_id}/apply" in paths
        assert "/api/preferences/policy/corrections" in paths
        assert "/api/preferences/policy/prompt-block" in paths

    def test_router_preserves_existing_endpoints(self):
        paths = [getattr(route, "path", "") for route in router.routes]
        assert "/api/preferences/user" in paths
        assert "/api/preferences/projects/{project_id}" in paths
        assert "/api/preferences/turn-payload" in paths

    def test_router_prefix(self):
        assert router.prefix == "/api/preferences"

    def test_router_tags(self):
        assert "preferences" in router.tags


# =========================================================================
# PersonalizationServicePort contract compliance
# =========================================================================


class TestServicePortCompliance:
    """Verify PersonalizationService implements Phase 3 methods."""

    def test_has_evaluate_policy(self, service: PersonalizationService):
        assert callable(getattr(service, "evaluate_policy", None))

    def test_has_list_policy_presets(self, service: PersonalizationService):
        assert callable(getattr(service, "list_policy_presets", None))

    def test_has_get_policy_preset(self, service: PersonalizationService):
        assert callable(getattr(service, "get_policy_preset", None))

    def test_has_apply_policy_preset(self, service: PersonalizationService):
        assert callable(getattr(service, "apply_policy_preset", None))

    def test_has_record_correction(self, service: PersonalizationService):
        assert callable(getattr(service, "record_correction", None))

    def test_has_get_collaboration_prompt_block(self, service: PersonalizationService):
        assert callable(getattr(service, "get_collaboration_prompt_block", None))
