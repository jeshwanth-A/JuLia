"""Tests for Phase 1 baseline default changes (doctrine v1 alignment).

Validates that:
1. CollaborationPolicy defaults are infer-first
2. SYSTEM_PERSONALIZATION_DEFAULTS match
3. ClarificationPreferences defaults are infer-first
4. CollaborationPolicyEngine with default policy and ambiguous context returns INFER
"""

from __future__ import annotations

import pytest

from system.contracts import (
    ClarificationPreferences,
    CollaborationPolicy,
    SYSTEM_PERSONALIZATION_DEFAULTS,
    TurnInjectionPayload,
)
from system.collaboration import (
    ActionClassification,
    ActionContext,
    CollaborationPolicyEngine,
)


class TestCollaborationPolicyDefaults:
    """CollaborationPolicy() must default to infer-first per doctrine v1."""

    def test_prefer_infer_over_ask_default_is_true(self):
        policy = CollaborationPolicy()
        assert policy.prefer_infer_over_ask is True

    def test_max_unsolicited_questions_default_is_zero(self):
        policy = CollaborationPolicy()
        assert policy.max_unsolicited_questions_per_turn == 0

    def test_ask_before_irreversible_still_true(self):
        """Hard-wall boundary: destructive actions still require confirmation."""
        policy = CollaborationPolicy()
        assert policy.ask_before_irreversible is True


class TestSystemPersonalizationDefaults:
    """SYSTEM_PERSONALIZATION_DEFAULTS must align with doctrine v1."""

    def test_prefer_infer_over_ask(self):
        assert SYSTEM_PERSONALIZATION_DEFAULTS["prefer_infer_over_ask"] is True

    def test_max_unsolicited_questions(self):
        assert SYSTEM_PERSONALIZATION_DEFAULTS["max_unsolicited_questions_per_turn"] == 0


class TestClarificationPreferencesDefaults:
    """ClarificationPreferences() must default to low-frequency, infer-first."""

    def test_frequency_is_low(self):
        prefs = ClarificationPreferences()
        assert prefs.frequency == "low"

    def test_prefer_infer_over_ask_is_true(self):
        prefs = ClarificationPreferences()
        assert prefs.prefer_infer_over_ask is True

    def test_max_unsolicited_questions_is_zero(self):
        prefs = ClarificationPreferences()
        assert prefs.max_unsolicited_questions_per_turn == 0


class TestPolicyEngineInferFirst:
    """With default policy, ambiguous contexts should INFER, not ASK."""

    def test_ambiguous_context_returns_infer(self):
        engine = CollaborationPolicyEngine(CollaborationPolicy())
        ctx = ActionContext(has_ambiguity=True)
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.INFER

    def test_routine_action_still_executes(self):
        engine = CollaborationPolicyEngine(CollaborationPolicy())
        ctx = ActionContext(action_type="code_change", risk_level="routine")
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.EXECUTE

    def test_destructive_action_still_asks(self):
        """Hard-wall boundary: destructive actions always ask."""
        engine = CollaborationPolicyEngine(CollaborationPolicy())
        ctx = ActionContext(action_type="file_delete", risk_level="destructive")
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK


class TestContractParsingDefaults:
    def test_collaboration_policy_from_dict_preserves_infer_first_defaults(self):
        policy = CollaborationPolicy.from_dict({})
        assert policy.prefer_infer_over_ask is True
        assert policy.max_unsolicited_questions_per_turn == 0

    def test_turn_injection_payload_from_mapping_parses_policy(self):
        payload = TurnInjectionPayload.from_mapping(
            {
                "turn_id": "turn-1",
                "collaboration_policy": {
                    "prefer_infer_over_ask": False,
                    "max_unsolicited_questions_per_turn": 1,
                },
            }
        )
        assert payload.turn_id == "turn-1"
        assert payload.collaboration_policy.prefer_infer_over_ask is False
        assert payload.collaboration_policy.max_unsolicited_questions_per_turn == 1
