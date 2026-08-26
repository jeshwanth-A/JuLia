"""Collaboration Policy Engine — Phase 3 of the personalization plan.

This module converts the persisted CollaborationPolicy (computed from user
profile, project profile, and session overrides) into concrete, per-action
runtime decisions:

    * Should the agent ask a clarifying question?
    * Should it infer a reasonable default and proceed?
    * Should it present options to the user?
    * Should it execute immediately?

The engine is stateless per turn — it receives a snapshot of the merged
CollaborationPolicy and evaluates each action candidate against it.

Correction tracking is decoupled: the engine can *create* a CorrectionRecord
when the user overrides a decision, but persistence and review are delegated
to the PersonalizationService (Phase 6).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
import uuid


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# =========================================================================
# Action classification
# =========================================================================


class ActionClassification(str, Enum):
    """What the engine decided the agent should do for a candidate action."""

    ASK = "ask"
    """Ask the user a clarifying question before proceeding."""

    INFER = "infer"
    """Infer a reasonable default and proceed without asking."""

    PRESENT_OPTIONS = "present_options"
    """Present multiple options for the user to choose from."""

    EXECUTE = "execute"
    """Execute the action immediately without asking."""


# =========================================================================
# Action context — describes a candidate action for evaluation
# =========================================================================


@dataclass
class ActionContext:
    """Describes a candidate action so the policy engine can evaluate it.

    Agents build an ActionContext before performing a substantive operation
    and pass it to the engine to receive a PolicyDecision.

    Attributes:
        action_type: Coarse category such as ``"file_delete"``,
            ``"code_change"``, ``"external_call"``, ``"tool_exec"``,
            ``"schema_migration"``, ``"test_run"``, ``"plan_creation"``.
        risk_level: Agent-estimated risk: ``"routine"``, ``"moderate"``,
            ``"destructive"``, ``"irreversible"``.
        is_multi_step: Whether this action involves more than one step.
        estimated_steps: Estimated number of steps if multi-step.
        has_ambiguity: Whether the user's intent is ambiguous.
        missing_information: List of concrete missing facts.
        action_description: Short human-readable description of the action.
        tool_name: Tool that would be executed (if any).
        is_external: Whether the action calls an external network service.
    """

    action_type: str = "tool_exec"
    risk_level: str = "routine"
    is_multi_step: bool = False
    estimated_steps: int = 1
    has_ambiguity: bool = False
    missing_information: List[str] = field(default_factory=list)
    action_description: str = ""
    tool_name: str = ""
    is_external: bool = False
    is_reversible: bool = True
    missing_user_facts: List[str] = field(default_factory=list)
    turn_class: str = ""
    route_candidates: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        deduped_missing: List[str] = []
        seen_missing: set[str] = set()
        for item in list(self.missing_information or []):
            token = str(item or "").strip()
            if not token or token in seen_missing:
                continue
            seen_missing.add(token)
            deduped_missing.append(token)
        deduped_user_facts: List[str] = []
        seen_user_facts: set[str] = set()
        for item in list(self.missing_user_facts or []):
            token = str(item or "").strip()
            if not token or token in seen_user_facts:
                continue
            seen_user_facts.add(token)
            deduped_user_facts.append(token)
            if token not in seen_missing:
                seen_missing.add(token)
                deduped_missing.append(token)
        self.missing_information = deduped_missing
        self.missing_user_facts = deduped_user_facts

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type,
            "risk_level": self.risk_level,
            "is_multi_step": bool(self.is_multi_step),
            "estimated_steps": int(self.estimated_steps),
            "has_ambiguity": bool(self.has_ambiguity),
            "missing_information": list(self.missing_information),
            "missing_user_facts": list(self.missing_user_facts),
            "action_description": self.action_description,
            "tool_name": self.tool_name,
            "is_external": bool(self.is_external),
            "is_reversible": bool(self.is_reversible),
            "turn_class": self.turn_class,
            "route_candidates": [
                dict(item) for item in self.route_candidates if isinstance(item, dict)
            ],
        }


# =========================================================================
# Action annotation — records what was inferred vs confirmed
# =========================================================================


@dataclass
class ActionAnnotation:
    """Runtime annotation that records what the agent inferred vs confirmed.

    This is surfaced to the user in agent responses so they can see
    *why* a decision was made and *what defaults* were assumed.
    """

    inferred_fields: Dict[str, Any] = field(default_factory=dict)
    confirmed_fields: Dict[str, Any] = field(default_factory=dict)
    source_layers: Dict[str, str] = field(default_factory=dict)
    explanation_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "inferred_fields": dict(self.inferred_fields),
            "confirmed_fields": dict(self.confirmed_fields),
            "source_layers": dict(self.source_layers),
            "explanation_text": self.explanation_text,
        }

    def format_for_user(self, *, show_inferred_defaults: bool = True) -> str:
        """Build a concise user-facing annotation string."""
        parts: List[str] = []
        if show_inferred_defaults and self.inferred_fields:
            defaults_text = ", ".join(
                f"{k}={v}" for k, v in sorted(self.inferred_fields.items())
            )
            parts.append(f"Inferred defaults: {defaults_text}")
        if self.explanation_text:
            parts.append(self.explanation_text)
        return " | ".join(parts) if parts else ""


# =========================================================================
# Policy decision — output of the engine
# =========================================================================


@dataclass
class PolicyDecision:
    """The result of evaluating an ActionContext against the active policy."""

    classification: ActionClassification = ActionClassification.EXECUTE
    reason: str = ""
    confidence: float = 1.0
    source_policy_field: str = ""
    inferred_defaults: Dict[str, Any] = field(default_factory=dict)
    annotation: ActionAnnotation = field(default_factory=ActionAnnotation)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "classification": self.classification.value,
            "reason": self.reason,
            "confidence": float(self.confidence),
            "source_policy_field": self.source_policy_field,
            "inferred_defaults": dict(self.inferred_defaults),
            "annotation": self.annotation.to_dict(),
        }


# =========================================================================
# Correction record — captures user overrides for Phase 6
# =========================================================================


@dataclass
class CorrectionRecord:
    """Records a user correction of a policy decision.

    Created by the engine when the user overrides a decision.
    Persistence and review (accept / reject / revert) are handled by
    the PersonalizationService in Phase 6.
    """

    correction_id: str = ""
    user_id: str = ""
    timestamp: str = ""
    original_classification: str = ""
    corrected_to: str = ""
    action_context: Dict[str, Any] = field(default_factory=dict)
    category: str = ""
    proposed_update: Dict[str, Any] = field(default_factory=dict)
    status: str = "pending"

    def __post_init__(self) -> None:
        if not self.correction_id:
            self.correction_id = uuid.uuid4().hex[:16]
        if not self.timestamp:
            self.timestamp = _utc_now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "correction_id": self.correction_id,
            "user_id": self.user_id,
            "timestamp": self.timestamp,
            "original_classification": self.original_classification,
            "corrected_to": self.corrected_to,
            "action_context": dict(self.action_context),
            "category": self.category,
            "proposed_update": dict(self.proposed_update),
            "status": self.status,
        }


# =========================================================================
# Policy presets — named shorthand profiles
# =========================================================================

POLICY_PRESETS: Dict[str, Dict[str, Any]] = {
    "ask_me_less": {
        "label": "Ask me less",
        "description": "High autonomy, minimal questions, infer reasonable defaults.",
        "overrides": {
            "prefer_infer_over_ask": True,
            "max_unsolicited_questions_per_turn": 0,
            "ask_before_irreversible": False,
            "inline_explanation_depth": "brief",
        },
    },
    "show_options_before_risky_work": {
        "label": "Show options before risky work",
        "description": "Always present options before destructive or irreversible actions.",
        "overrides": {
            "ask_before_irreversible": True,
            "prefer_infer_over_ask": False,
        },
    },
    "always_run_tests": {
        "label": "Always run tests",
        "description": "Automatically run validation after code changes.",
        "overrides": {
            "auto_run_validation": True,
        },
    },
    "prefer_speed_over_explanation": {
        "label": "Prefer speed over explanation",
        "description": "Concise responses, no inline explanations, fast execution.",
        "overrides": {
            "inline_explanation_depth": "none",
            "response_length": "concise",
            "show_inferred_defaults": False,
            "show_tool_usage": False,
        },
    },
    "detailed_explanations": {
        "label": "Detailed explanations",
        "description": "Full step-by-step explanations, verbose responses.",
        "overrides": {
            "inline_explanation_depth": "full",
            "response_length": "verbose",
            "show_inferred_defaults": True,
            "show_tool_usage": True,
        },
    },
    "cautious": {
        "label": "Cautious",
        "description": "Ask before most actions, confirm everything destructive.",
        "overrides": {
            "ask_before_irreversible": True,
            "prefer_infer_over_ask": False,
            "max_unsolicited_questions_per_turn": 3,
            "propose_plan_threshold": 2,
        },
    },
}

# ---- Risk mappings -------------------------------------------------------

# action_type -> default risk_level when not specified
_DEFAULT_RISK_LEVELS: Dict[str, str] = {
    "file_delete": "destructive",
    "file_overwrite": "moderate",
    "code_change": "routine",
    "external_call": "moderate",
    "tool_exec": "routine",
    "schema_migration": "destructive",
    "test_run": "routine",
    "plan_creation": "routine",
    "install_dependency": "moderate",
    "system_config_change": "destructive",
    "network_request": "moderate",
}

_RISK_ORDER = {"routine": 0, "moderate": 1, "destructive": 2, "irreversible": 3}


# =========================================================================
# CollaborationPolicyEngine
# =========================================================================


class CollaborationPolicyEngine:
    """Evaluates candidate actions against the active collaboration policy.

    This engine is instantiated once per turn with the merged
    CollaborationPolicy snapshot and merge provenance.  It is stateless
    across turns.

    Usage::

        from system.contracts import CollaborationPolicy
        from system.collaboration import CollaborationPolicyEngine, ActionContext

        policy = CollaborationPolicy(...)  # from merge_personalization_context
        engine = CollaborationPolicyEngine(policy, merge_provenance={...})

        ctx = ActionContext(action_type="file_delete", risk_level="destructive")
        decision = engine.evaluate(ctx)

        if decision.classification == ActionClassification.ASK:
            # ask the user
            ...
        elif decision.classification == ActionClassification.EXECUTE:
            # proceed
            ...
    """

    def __init__(
        self,
        policy: Any,
        merge_provenance: Optional[Dict[str, str]] = None,
    ) -> None:
        self._policy = policy
        self._provenance = dict(merge_provenance or {})
        self._questions_asked_this_turn: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(self, context: ActionContext) -> PolicyDecision:
        """Evaluate a candidate action against the active policy.

        Returns a PolicyDecision describing what the agent should do.
        """
        effective_risk = self._effective_risk(context)
        annotation = self._build_annotation(context, effective_risk)

        # 1. Missing information that only the user can provide
        if context.missing_user_facts:
            return PolicyDecision(
                classification=ActionClassification.ASK,
                reason=(
                    "Missing user-exclusive information: "
                    + ", ".join(context.missing_user_facts)
                ),
                confidence=0.9,
                source_policy_field="missing_information",
                annotation=annotation,
            )

        # 2. Generic missing information may be inferred depending on policy
        if context.missing_information and not self._policy.prefer_infer_over_ask:
            return PolicyDecision(
                classification=ActionClassification.ASK,
                reason=(
                    "Missing information: " + ", ".join(context.missing_information)
                ),
                confidence=0.9,
                source_policy_field="missing_information",
                annotation=annotation,
            )

        # 3. Irreversible action with ask_before_irreversible
        if (
            effective_risk in ("irreversible", "destructive")
            and self._policy.ask_before_irreversible
        ):
            return PolicyDecision(
                classification=ActionClassification.ASK,
                reason=f"Action is {effective_risk} and policy requires confirmation.",
                confidence=0.95,
                source_policy_field="ask_before_irreversible",
                annotation=annotation,
            )

        # 4. Multi-step action above the plan threshold
        if (
            context.is_multi_step
            and context.estimated_steps >= self._policy.propose_plan_threshold
        ):
            return PolicyDecision(
                classification=ActionClassification.PRESENT_OPTIONS,
                reason=(
                    f"Action has {context.estimated_steps} steps "
                    f"(threshold: {self._policy.propose_plan_threshold}). "
                    "Proposing a plan for review."
                ),
                confidence=0.9,
                source_policy_field="propose_plan_threshold",
                annotation=annotation,
            )

        # 5. External/network action with moderate or higher risk
        if context.is_external and effective_risk in ("moderate", "destructive"):
            return PolicyDecision(
                classification=ActionClassification.ASK,
                reason="External action with non-trivial risk — confirming before proceeding.",
                confidence=0.85,
                source_policy_field="ask_before_irreversible",
                annotation=annotation,
            )

        # 6. Ambiguous intent — check clarification policy
        if context.has_ambiguity:
            if self._policy.prefer_infer_over_ask:
                return PolicyDecision(
                    classification=ActionClassification.INFER,
                    reason="Ambiguous intent — inferring reasonable defaults per user preference.",
                    confidence=0.7,
                    source_policy_field="prefer_infer_over_ask",
                    inferred_defaults=annotation.inferred_fields,
                    annotation=annotation,
                )
            if self._questions_budget_remaining() > 0:
                return PolicyDecision(
                    classification=ActionClassification.ASK,
                    reason="Ambiguous intent — asking for clarification.",
                    confidence=0.8,
                    source_policy_field="max_unsolicited_questions_per_turn",
                    annotation=annotation,
                )
            # Budget exhausted: infer instead
            return PolicyDecision(
                classification=ActionClassification.INFER,
                reason=(
                    "Ambiguous intent but question budget exhausted — "
                    "inferring reasonable defaults."
                ),
                confidence=0.6,
                source_policy_field="max_unsolicited_questions_per_turn",
                inferred_defaults=annotation.inferred_fields,
                annotation=annotation,
            )

        # 7. Default: execute immediately
        return PolicyDecision(
            classification=ActionClassification.EXECUTE,
            reason="Action is routine and within policy bounds — executing.",
            confidence=1.0,
            source_policy_field="",
            annotation=annotation,
        )

    def should_ask(self, context: ActionContext) -> bool:
        """Convenience: does the policy say we should ask for this action?"""
        decision = self.evaluate(context)
        return decision.classification == ActionClassification.ASK

    def should_present_options(self, context: ActionContext) -> bool:
        """Convenience: should the agent propose options/plan?"""
        decision = self.evaluate(context)
        return decision.classification == ActionClassification.PRESENT_OPTIONS

    def should_execute(self, context: ActionContext) -> bool:
        """Convenience: can the agent execute immediately?"""
        decision = self.evaluate(context)
        return decision.classification in (
            ActionClassification.EXECUTE,
            ActionClassification.INFER,
        )

    def register_question_asked(self) -> None:
        """Track that a clarifying question was asked this turn.

        Agents should call this each time they ask the user a question
        so the engine can enforce the per-turn question budget.
        """
        self._questions_asked_this_turn += 1

    def format_annotation(self, decision: PolicyDecision) -> str:
        """Build a user-facing annotation for display or prompt injection."""
        return decision.annotation.format_for_user(
            show_inferred_defaults=self._policy.show_inferred_defaults,
        )

    def format_policy_prompt_block(self) -> str:
        """Build a text block summarising the active collaboration policy.

        Agents inject this into the system prompt so the LLM respects
        the user's ask-vs-infer, explanation, and validation preferences.
        """
        lines = [
            "COLLABORATION_POLICY_BLOCK (collaboration_policy_v1):",
            "Respect the user's active collaboration preferences for this turn:",
            "",
        ]
        _add = lines.append
        p = self._policy

        # Autonomy
        if p.ask_before_irreversible:
            _add(
                "- Before performing any irreversible or destructive action, ask the user for confirmation."
            )
        else:
            _add(
                "- The user prefers autonomous execution. Only pause for hard safety boundaries."
            )

        # Plan threshold
        _add(
            f"- If an action involves {p.propose_plan_threshold}+ steps, propose a plan for review before executing."
        )

        # Clarification
        if p.prefer_infer_over_ask:
            _add(
                "- When intent is ambiguous, infer a reasonable default and proceed. Do NOT ask clarifying questions unless information is truly missing."
            )
        else:
            _add(
                f"- When intent is ambiguous, you may ask up to {p.max_unsolicited_questions_per_turn} clarifying question(s) per turn."
            )

        # Explanation
        if p.inline_explanation_depth == "none":
            _add(
                "- Do NOT include inline explanations of your reasoning. Just show results."
            )
        elif p.inline_explanation_depth == "full":
            _add(
                "- Include detailed step-by-step explanations of your reasoning process."
            )
        else:
            _add(
                "- Include a brief one-sentence summary of your reasoning for each action."
            )

        # Inferred defaults
        if p.show_inferred_defaults:
            _add(
                "- When you infer a default or make an assumption, briefly note what you assumed."
            )
        else:
            _add("- Do NOT call out inferred defaults. Just proceed.")

        # Tool usage
        if p.show_tool_usage:
            _add("- Show which tools you used and their results.")

        # Validation
        if p.auto_run_validation:
            _add(
                "- After code changes, automatically run tests/validation without asking."
            )
        else:
            _add(
                "- After code changes, propose a test plan but do NOT automatically run tests."
            )

        # Response style
        if p.response_length == "concise":
            _add("- Keep responses concise and to the point. No verbose explanations.")
        elif p.response_length == "verbose":
            _add("- Provide thorough, comprehensive responses.")

        if p.tone == "casual":
            _add("- Use a casual, friendly tone.")
        elif p.tone == "formal":
            _add("- Use a formal, structured tone.")

        if p.summarize_long_responses:
            _add("- Summarise at the end of long multi-step responses.")

        return "\n".join(lines)

    def record_correction(
        self,
        decision: PolicyDecision,
        corrected_to: str,
        *,
        user_id: str = "",
        action_context: Optional[ActionContext] = None,
    ) -> CorrectionRecord:
        """Create a CorrectionRecord when the user overrides a decision.

        The record captures the original decision and what the user
        wanted instead.  Persistence is handled by the caller (the
        PersonalizationService in Phase 6).

        Args:
            decision: The original PolicyDecision the engine produced.
            corrected_to: What the user wanted (e.g. "execute", "ask", etc.).
            user_id: User identifier for the correction.
            action_context: The original ActionContext (for provenance).

        Returns:
            A CorrectionRecord ready for persistence.
        """
        category = self._correction_category(decision)
        proposed_update = self._propose_preference_update(decision, corrected_to)

        return CorrectionRecord(
            user_id=user_id,
            original_classification=decision.classification.value,
            corrected_to=corrected_to,
            action_context=action_context.to_dict() if action_context else {},
            category=category,
            proposed_update=proposed_update,
        )

    # ------------------------------------------------------------------
    # Internal evaluation helpers
    # ------------------------------------------------------------------

    def _effective_risk(self, context: ActionContext) -> str:
        """Determine effective risk for a context.

        Uses the explicit risk_level if provided, otherwise falls back
        to the default risk for the action_type.
        """
        if context.risk_level and context.risk_level != "routine":
            return context.risk_level
        return _DEFAULT_RISK_LEVELS.get(context.action_type, "routine")

    def _questions_budget_remaining(self) -> int:
        budget = self._policy.max_unsolicited_questions_per_turn
        return max(0, budget - self._questions_asked_this_turn)

    def _build_annotation(
        self,
        context: ActionContext,
        effective_risk: str,
    ) -> ActionAnnotation:
        """Build an annotation describing the evaluation context."""
        inferred: Dict[str, Any] = {}
        source_layers: Dict[str, str] = {}

        # Record which policy fields are driving the evaluation
        for field_name in (
            "ask_before_irreversible",
            "propose_plan_threshold",
            "prefer_infer_over_ask",
            "max_unsolicited_questions_per_turn",
            "inline_explanation_depth",
            "auto_run_validation",
        ):
            layer = self._provenance.get(field_name, "system_default")
            source_layers[field_name] = layer

        if context.risk_level == "routine" and effective_risk != "routine":
            inferred["effective_risk_level"] = effective_risk
            inferred["risk_source"] = "action_type_default"

        explanation_parts: List[str] = []
        if inferred:
            defaults_str = ", ".join(f"{k}={v}" for k, v in sorted(inferred.items()))
            explanation_parts.append(f"Inferred: {defaults_str}")

        return ActionAnnotation(
            inferred_fields=inferred,
            confirmed_fields={},
            source_layers=source_layers,
            explanation_text=" | ".join(explanation_parts),
        )

    def _correction_category(self, decision: PolicyDecision) -> str:
        """Map a decision to the preference category it relates to."""
        field_name = decision.source_policy_field
        if field_name in ("ask_before_irreversible",):
            return "autonomy"
        if field_name in (
            "prefer_infer_over_ask",
            "max_unsolicited_questions_per_turn",
        ):
            return "clarification"
        if field_name in (
            "inline_explanation_depth",
            "show_inferred_defaults",
            "show_tool_usage",
        ):
            return "explanation"
        if field_name in ("auto_run_validation",):
            return "validation"
        if field_name in ("propose_plan_threshold",):
            return "planning"
        return "general"

    def _propose_preference_update(
        self,
        decision: PolicyDecision,
        corrected_to: str,
    ) -> Dict[str, Any]:
        """Propose a preference update based on the correction.

        For Phase 6: this produces a structured update proposal that
        the PersonalizationService can present to the user for review.
        """
        category = self._correction_category(decision)
        original = decision.classification.value
        update: Dict[str, Any] = {
            "category": category,
            "reason": f"User corrected {original} to {corrected_to}",
        }

        # Map common correction patterns to preference deltas
        if original == "ask" and corrected_to in ("execute", "infer"):
            if category == "autonomy":
                update["field"] = "ask_before_irreversible"
                update["proposed_value"] = False
            elif category == "clarification":
                update["field"] = "prefer_infer_over_ask"
                update["proposed_value"] = True
        elif original == "execute" and corrected_to == "ask":
            if category == "autonomy":
                update["field"] = "ask_before_irreversible"
                update["proposed_value"] = True
            elif category == "clarification":
                update["field"] = "prefer_infer_over_ask"
                update["proposed_value"] = False
        elif original == "present_options" and corrected_to == "execute":
            update["field"] = "propose_plan_threshold"
            update["proposed_value"] = min(self._policy.propose_plan_threshold + 2, 10)

        return update


__all__ = [
    "ActionAnnotation",
    "ActionClassification",
    "ActionContext",
    "CollaborationPolicyEngine",
    "CorrectionRecord",
    "POLICY_PRESETS",
    "PolicyDecision",
]
