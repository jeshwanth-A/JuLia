"""Tests for the CollaborationPolicyEngine (Phase 3 core).

Validates the ask-vs-infer decision logic, annotations, presets,
correction recording, and prompt block generation.
"""

from __future__ import annotations


from system.collaboration import (
    ActionAnnotation,
    ActionClassification,
    ActionContext,
    CollaborationPolicyEngine,
    CorrectionRecord,
    PolicyDecision,
    POLICY_PRESETS,
)
from system.contracts import CollaborationPolicy


# =========================================================================
# Fixtures
# =========================================================================


def _default_policy(**overrides) -> CollaborationPolicy:
    """Build a CollaborationPolicy with optional field overrides."""
    kwargs = {
        "ask_before_irreversible": True,
        "propose_plan_threshold": 3,
        "max_unsolicited_questions_per_turn": 2,
        "prefer_infer_over_ask": False,
        "inline_explanation_depth": "brief",
        "show_inferred_defaults": True,
        "show_tool_usage": False,
        "auto_run_validation": False,
    }
    kwargs.update(overrides)
    return CollaborationPolicy(**kwargs)


def _engine(policy: CollaborationPolicy | None = None, provenance=None):
    return CollaborationPolicyEngine(
        policy or _default_policy(),
        merge_provenance=provenance,
    )


# =========================================================================
# ActionClassification enum
# =========================================================================


class TestActionClassification:
    def test_enum_values(self):
        assert ActionClassification.ASK.value == "ask"
        assert ActionClassification.INFER.value == "infer"
        assert ActionClassification.PRESENT_OPTIONS.value == "present_options"
        assert ActionClassification.EXECUTE.value == "execute"

    def test_all_variants_present(self):
        values = {e.value for e in ActionClassification}
        assert values == {"ask", "infer", "present_options", "execute"}


# =========================================================================
# ActionContext
# =========================================================================


class TestActionContext:
    def test_defaults(self):
        ctx = ActionContext()
        assert ctx.action_type == "tool_exec"
        assert ctx.risk_level == "routine"
        assert ctx.is_multi_step is False
        assert ctx.estimated_steps == 1
        assert ctx.has_ambiguity is False
        assert ctx.missing_information == []
        assert ctx.is_external is False

    def test_to_dict(self):
        ctx = ActionContext(
            action_type="file_delete",
            risk_level="destructive",
            action_description="Delete config.yml",
        )
        d = ctx.to_dict()
        assert d["action_type"] == "file_delete"
        assert d["risk_level"] == "destructive"
        assert d["action_description"] == "Delete config.yml"


# =========================================================================
# ActionAnnotation
# =========================================================================


class TestActionAnnotation:
    def test_format_for_user_with_inferred(self):
        ann = ActionAnnotation(
            inferred_fields={"risk": "moderate", "format": "json"},
            explanation_text="Chose JSON based on file extension.",
        )
        text = ann.format_for_user(show_inferred_defaults=True)
        assert "Inferred defaults:" in text
        assert "format=json" in text
        assert "risk=moderate" in text

    def test_format_for_user_without_inferred(self):
        ann = ActionAnnotation(
            inferred_fields={"risk": "moderate"},
            explanation_text="Chose JSON.",
        )
        text = ann.format_for_user(show_inferred_defaults=False)
        # Should NOT include inferred defaults
        assert "Inferred defaults:" not in text
        assert "Chose JSON." in text

    def test_format_for_user_empty(self):
        ann = ActionAnnotation()
        assert ann.format_for_user() == ""

    def test_to_dict(self):
        ann = ActionAnnotation(
            inferred_fields={"a": 1},
            confirmed_fields={"b": 2},
            source_layers={"field": "user"},
            explanation_text="Test.",
        )
        d = ann.to_dict()
        assert d["inferred_fields"] == {"a": 1}
        assert d["confirmed_fields"] == {"b": 2}
        assert d["source_layers"] == {"field": "user"}
        assert d["explanation_text"] == "Test."


# =========================================================================
# PolicyDecision
# =========================================================================


class TestPolicyDecision:
    def test_defaults(self):
        d = PolicyDecision()
        assert d.classification == ActionClassification.EXECUTE
        assert d.confidence == 1.0

    def test_to_dict(self):
        d = PolicyDecision(
            classification=ActionClassification.ASK,
            reason="Missing info",
            confidence=0.9,
            source_policy_field="prefer_infer_over_ask",
        )
        result = d.to_dict()
        assert result["classification"] == "ask"
        assert result["reason"] == "Missing info"
        assert result["confidence"] == 0.9
        assert result["source_policy_field"] == "prefer_infer_over_ask"


# =========================================================================
# CorrectionRecord
# =========================================================================


class TestCorrectionRecord:
    def test_auto_generates_id_and_timestamp(self):
        cr = CorrectionRecord(user_id="u1")
        assert cr.correction_id  # non-empty
        assert cr.timestamp  # non-empty
        assert len(cr.correction_id) == 16

    def test_to_dict(self):
        cr = CorrectionRecord(
            user_id="u1",
            original_classification="ask",
            corrected_to="execute",
            category="autonomy",
        )
        d = cr.to_dict()
        assert d["user_id"] == "u1"
        assert d["original_classification"] == "ask"
        assert d["corrected_to"] == "execute"
        assert d["category"] == "autonomy"
        assert d["status"] == "pending"


# =========================================================================
# CollaborationPolicyEngine — evaluate() logic
# =========================================================================


class TestEngineEvaluate:
    """Tests for the main evaluate() cascading logic."""

    def test_missing_info_asks_when_not_prefer_infer(self):
        engine = _engine(_default_policy(prefer_infer_over_ask=False))
        ctx = ActionContext(missing_information=["target file"])
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK
        assert "Missing information" in decision.reason

    def test_missing_info_executes_when_prefer_infer(self):
        engine = _engine(_default_policy(prefer_infer_over_ask=True))
        ctx = ActionContext(missing_information=["target file"])
        # When prefer_infer_over_ask is True, missing info check is skipped
        decision = engine.evaluate(ctx)
        # Should NOT be ASK (missing_info branch is guarded by not prefer_infer)
        assert decision.classification != ActionClassification.ASK

    def test_missing_user_facts_ask_even_when_prefer_infer(self):
        engine = _engine(
            _default_policy(
                ask_before_irreversible=False,
                prefer_infer_over_ask=True,
            )
        )
        ctx = ActionContext(
            action_type="file_delete",
            risk_level="destructive",
            missing_user_facts=["which file or files"],
        )
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK
        assert "user-exclusive" in decision.reason

    def test_irreversible_action_asks_when_policy_requires(self):
        engine = _engine(_default_policy(ask_before_irreversible=True))
        ctx = ActionContext(
            action_type="file_delete",
            risk_level="destructive",
        )
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK
        assert "destructive" in decision.reason

    def test_irreversible_action_executes_when_policy_allows(self):
        engine = _engine(_default_policy(ask_before_irreversible=False))
        ctx = ActionContext(
            action_type="file_delete",
            risk_level="destructive",
        )
        decision = engine.evaluate(ctx)
        # Not ASK (irreversible check is off)
        assert decision.classification != ActionClassification.ASK

    def test_multi_step_above_threshold_presents_options(self):
        engine = _engine(_default_policy(propose_plan_threshold=3))
        ctx = ActionContext(is_multi_step=True, estimated_steps=5)
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.PRESENT_OPTIONS
        assert "5 steps" in decision.reason

    def test_multi_step_below_threshold_executes(self):
        engine = _engine(_default_policy(propose_plan_threshold=10))
        ctx = ActionContext(is_multi_step=True, estimated_steps=3)
        decision = engine.evaluate(ctx)
        # Below threshold, no other triggers
        assert decision.classification == ActionClassification.EXECUTE

    def test_ambiguity_asks_when_not_prefer_infer(self):
        engine = _engine(
            _default_policy(
                prefer_infer_over_ask=False,
                max_unsolicited_questions_per_turn=2,
            )
        )
        ctx = ActionContext(has_ambiguity=True)
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK
        assert "Ambiguous intent" in decision.reason

    def test_ambiguity_infers_when_prefer_infer(self):
        engine = _engine(_default_policy(prefer_infer_over_ask=True))
        ctx = ActionContext(has_ambiguity=True)
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.INFER
        assert "inferring" in decision.reason.lower()

    def test_ambiguity_infers_when_question_budget_exhausted(self):
        engine = _engine(
            _default_policy(
                prefer_infer_over_ask=False,
                max_unsolicited_questions_per_turn=0,
            )
        )
        ctx = ActionContext(has_ambiguity=True)
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.INFER
        assert "budget exhausted" in decision.reason.lower()

    def test_external_moderate_risk_asks(self):
        engine = _engine(_default_policy(ask_before_irreversible=False))
        ctx = ActionContext(
            action_type="external_call",
            risk_level="moderate",
            is_external=True,
        )
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK
        assert "External action" in decision.reason

    def test_routine_action_executes(self):
        engine = _engine()
        ctx = ActionContext(action_type="code_change", risk_level="routine")
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.EXECUTE
        assert decision.confidence == 1.0

    def test_evaluate_returns_annotation(self):
        engine = _engine()
        ctx = ActionContext(action_type="file_delete")
        decision = engine.evaluate(ctx)
        assert isinstance(decision.annotation, ActionAnnotation)
        assert isinstance(decision.annotation.source_layers, dict)


# =========================================================================
# Engine — question budget tracking
# =========================================================================


class TestEngineQuestionBudget:
    def test_register_question_decrements_budget(self):
        engine = _engine(_default_policy(max_unsolicited_questions_per_turn=1))
        ctx = ActionContext(has_ambiguity=True)

        # First evaluation: should ASK
        d1 = engine.evaluate(ctx)
        assert d1.classification == ActionClassification.ASK

        # Register that we asked
        engine.register_question_asked()

        # Second evaluation: budget is exhausted, should INFER
        d2 = engine.evaluate(ctx)
        assert d2.classification == ActionClassification.INFER


# =========================================================================
# Engine — convenience methods
# =========================================================================


class TestEngineConvenience:
    def test_should_ask(self):
        engine = _engine(_default_policy(ask_before_irreversible=True))
        ctx = ActionContext(action_type="file_delete", risk_level="destructive")
        assert engine.should_ask(ctx) is True

    def test_should_present_options(self):
        engine = _engine(_default_policy(propose_plan_threshold=2))
        ctx = ActionContext(is_multi_step=True, estimated_steps=5)
        assert engine.should_present_options(ctx) is True

    def test_should_execute(self):
        engine = _engine()
        ctx = ActionContext(action_type="code_change", risk_level="routine")
        assert engine.should_execute(ctx) is True

    def test_should_execute_includes_infer(self):
        engine = _engine(_default_policy(prefer_infer_over_ask=True))
        ctx = ActionContext(has_ambiguity=True)
        assert engine.should_execute(ctx) is True  # INFER counts


# =========================================================================
# Engine — format_annotation
# =========================================================================


class TestEngineFormatAnnotation:
    def test_format_annotation_with_defaults(self):
        engine = _engine(_default_policy(show_inferred_defaults=True))
        ctx = ActionContext(action_type="file_delete")
        decision = engine.evaluate(ctx)
        text = engine.format_annotation(decision)
        assert isinstance(text, str)

    def test_format_annotation_without_defaults(self):
        engine = _engine(_default_policy(show_inferred_defaults=False))
        ctx = ActionContext(action_type="code_change", risk_level="routine")
        decision = engine.evaluate(ctx)
        text = engine.format_annotation(decision)
        assert "Inferred defaults:" not in text


# =========================================================================
# Engine — format_policy_prompt_block
# =========================================================================


class TestEnginePolicyPromptBlock:
    def test_contains_header(self):
        engine = _engine()
        block = engine.format_policy_prompt_block()
        assert "COLLABORATION_POLICY_BLOCK" in block

    def test_ask_before_irreversible_on(self):
        engine = _engine(_default_policy(ask_before_irreversible=True))
        block = engine.format_policy_prompt_block()
        assert "irreversible" in block.lower()
        assert "confirmation" in block.lower()

    def test_ask_before_irreversible_off(self):
        engine = _engine(_default_policy(ask_before_irreversible=False))
        block = engine.format_policy_prompt_block()
        assert "autonomous execution" in block.lower()

    def test_prefer_infer_over_ask_on(self):
        engine = _engine(_default_policy(prefer_infer_over_ask=True))
        block = engine.format_policy_prompt_block()
        assert "infer a reasonable default" in block.lower()

    def test_prefer_infer_over_ask_off(self):
        engine = _engine(
            _default_policy(
                prefer_infer_over_ask=False,
                max_unsolicited_questions_per_turn=2,
            )
        )
        block = engine.format_policy_prompt_block()
        assert "2 clarifying question" in block

    def test_explanation_depth_none(self):
        engine = _engine(_default_policy(inline_explanation_depth="none"))
        block = engine.format_policy_prompt_block()
        assert "Do NOT include inline explanations" in block

    def test_explanation_depth_full(self):
        engine = _engine(_default_policy(inline_explanation_depth="full"))
        block = engine.format_policy_prompt_block()
        assert "step-by-step" in block.lower()

    def test_auto_run_validation(self):
        engine = _engine(_default_policy(auto_run_validation=True))
        block = engine.format_policy_prompt_block()
        assert "automatically run tests" in block.lower()

    def test_concise_response(self):
        policy = _default_policy()
        policy.response_length = "concise"
        engine = _engine(policy)
        block = engine.format_policy_prompt_block()
        assert "concise" in block.lower()

    def test_summarize_long(self):
        policy = _default_policy()
        policy.summarize_long_responses = True
        engine = _engine(policy)
        block = engine.format_policy_prompt_block()
        assert "Summarise" in block or "summarise" in block.lower()


# =========================================================================
# Engine — record_correction
# =========================================================================


class TestEngineRecordCorrection:
    def test_correction_ask_to_execute(self):
        engine = _engine()
        decision = PolicyDecision(
            classification=ActionClassification.ASK,
            reason="destructive action",
            source_policy_field="ask_before_irreversible",
        )
        ctx = ActionContext(action_type="file_delete", risk_level="destructive")
        correction = engine.record_correction(
            decision,
            "execute",
            user_id="u1",
            action_context=ctx,
        )
        assert isinstance(correction, CorrectionRecord)
        assert correction.user_id == "u1"
        assert correction.original_classification == "ask"
        assert correction.corrected_to == "execute"
        assert correction.category == "autonomy"
        assert correction.proposed_update.get("field") == "ask_before_irreversible"
        assert correction.proposed_update.get("proposed_value") is False

    def test_correction_execute_to_ask(self):
        engine = _engine()
        decision = PolicyDecision(
            classification=ActionClassification.EXECUTE,
            source_policy_field="ask_before_irreversible",
        )
        correction = engine.record_correction(
            decision,
            "ask",
            user_id="u2",
        )
        assert correction.category == "autonomy"
        assert correction.proposed_update.get("proposed_value") is True

    def test_correction_ask_to_infer_clarification(self):
        engine = _engine()
        decision = PolicyDecision(
            classification=ActionClassification.ASK,
            source_policy_field="prefer_infer_over_ask",
        )
        correction = engine.record_correction(
            decision,
            "infer",
            user_id="u3",
        )
        assert correction.category == "clarification"
        assert correction.proposed_update.get("field") == "prefer_infer_over_ask"
        assert correction.proposed_update.get("proposed_value") is True

    def test_correction_has_action_context(self):
        engine = _engine()
        decision = PolicyDecision(classification=ActionClassification.ASK)
        ctx = ActionContext(action_type="test_run")
        correction = engine.record_correction(
            decision,
            "execute",
            action_context=ctx,
        )
        assert correction.action_context["action_type"] == "test_run"


# =========================================================================
# Policy presets
# =========================================================================


class TestPolicyPresets:
    def test_all_presets_have_required_keys(self):
        for preset_id, preset in POLICY_PRESETS.items():
            assert "label" in preset, f"{preset_id} missing label"
            assert "description" in preset, f"{preset_id} missing description"
            assert "overrides" in preset, f"{preset_id} missing overrides"
            assert isinstance(preset["overrides"], dict)

    def test_expected_preset_ids(self):
        expected = {
            "ask_me_less",
            "show_options_before_risky_work",
            "always_run_tests",
            "prefer_speed_over_explanation",
            "detailed_explanations",
            "cautious",
        }
        assert set(POLICY_PRESETS.keys()) == expected

    def test_ask_me_less_overrides(self):
        overrides = POLICY_PRESETS["ask_me_less"]["overrides"]
        assert overrides["prefer_infer_over_ask"] is True
        assert overrides["max_unsolicited_questions_per_turn"] == 0

    def test_cautious_overrides(self):
        overrides = POLICY_PRESETS["cautious"]["overrides"]
        assert overrides["ask_before_irreversible"] is True
        assert overrides["prefer_infer_over_ask"] is False


# =========================================================================
# Risk level defaults
# =========================================================================


class TestEffectiveRisk:
    def test_file_delete_default_is_destructive(self):
        engine = _engine()
        ctx = ActionContext(action_type="file_delete")
        decision = engine.evaluate(ctx)
        # file_delete with default risk="routine" gets elevated to "destructive"
        # and ask_before_irreversible is True by default
        assert decision.classification == ActionClassification.ASK

    def test_explicit_risk_overrides_default(self):
        engine = _engine(_default_policy(ask_before_irreversible=True))
        # code_change default is "routine", but we set moderate explicitly
        ctx = ActionContext(action_type="code_change", risk_level="moderate")
        decision = engine.evaluate(ctx)
        # moderate is NOT destructive/irreversible, so ask_before_irreversible
        # doesn't fire; should execute
        assert decision.classification == ActionClassification.EXECUTE

    def test_schema_migration_is_destructive_by_default(self):
        engine = _engine(_default_policy(ask_before_irreversible=True))
        ctx = ActionContext(action_type="schema_migration")
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK


# =========================================================================
# Provenance tracking in annotations
# =========================================================================


class TestProvenanceAnnotation:
    def test_source_layers_from_provenance(self):
        provenance = {
            "ask_before_irreversible": "user_profile",
            "prefer_infer_over_ask": "session_override",
        }
        engine = _engine(provenance=provenance)
        ctx = ActionContext()
        decision = engine.evaluate(ctx)
        layers = decision.annotation.source_layers
        assert layers.get("ask_before_irreversible") == "user_profile"
        assert layers.get("prefer_infer_over_ask") == "session_override"
        # Fields without provenance get "system_default"
        assert layers.get("auto_run_validation") == "system_default"


# =========================================================================
# Edge cases
# =========================================================================


class TestEdgeCases:
    def test_evaluation_cascade_priority(self):
        """Missing info takes priority over irreversible check."""
        engine = _engine(
            _default_policy(
                ask_before_irreversible=True,
                prefer_infer_over_ask=False,
            )
        )
        ctx = ActionContext(
            action_type="file_delete",
            risk_level="destructive",
            missing_information=["which file?"],
        )
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.ASK
        assert "Missing information" in decision.reason

    def test_empty_action_context_executes(self):
        engine = _engine(_default_policy(ask_before_irreversible=False))
        ctx = ActionContext()
        decision = engine.evaluate(ctx)
        assert decision.classification == ActionClassification.EXECUTE
