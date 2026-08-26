"""Serious mission assessment for broad consequential Forge turns.

Phase 14 turns the Phase 13 contract into a small deterministic signal layer.
It deliberately avoids mandatory file names or artifact scaffolds; the model
still chooses the useful files, tools, questions, and next actions.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import re
from typing import Any, Dict, List

from system.kernel.turn_intent_resolver import TurnIntent


SCHEMA_NAME = "forge_serious_mission_v1"

REQUIRED_CATEGORIES = (
    "frame_objective",
    "inspect_context_or_capabilities",
    "create_or_propose_durable_progress",
    "surface_uncertainty_and_risk",
    "expose_next_controls",
)

TRUTHFULNESS_GUARDRAILS = (
    "Do not claim cures, breakthroughs, diagnoses, or clinical certainty.",
    "Separate established facts, assumptions, hypotheses, and next research steps.",
    "Use current authoritative sources before making time-sensitive medical or scientific claims.",
)


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _dedupe_strings(values: Sequence[Any]) -> List[str]:
    seen: set[str] = set()
    rows: List[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _contains_any(text: str, tokens: Sequence[str]) -> bool:
    return any(token in text for token in tokens)


def _has_any_pattern(text: str, patterns: Sequence[str]) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


@dataclass(frozen=True)
class SeriousMissionAssessment:
    """Contract payload passed through the turn kernel and model context."""

    schema: str = SCHEMA_NAME
    is_serious: bool = False
    status: str = "not_serious"
    severity: str = "normal"
    domain: str = "general"
    objective: str = ""
    high_stakes: bool = False
    requires_truthfulness_guardrails: bool = False
    requires_capability_check: bool = False
    capability_need: str = ""
    eligible_for_nonstop: bool = False
    should_offer_nonstop: bool = False
    should_pause_for_choice: bool = False
    should_pause_for_missing_input: bool = False
    should_pause_before_dispatch: bool = False
    control_policy: str = "forge_chooses"
    work_mode: str = "build"
    signals: List[str] = field(default_factory=list)
    negative_signals: List[str] = field(default_factory=list)
    required_categories: List[str] = field(
        default_factory=lambda: list(REQUIRED_CATEGORIES)
    )
    suggested_controls: List[str] = field(default_factory=list)
    truthfulness_guardrails: List[str] = field(default_factory=list)
    first_safe_step: str = ""
    blocked_reason: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "is_serious": bool(self.is_serious),
            "status": self.status,
            "severity": self.severity,
            "domain": self.domain,
            "objective": self.objective,
            "high_stakes": bool(self.high_stakes),
            "requires_truthfulness_guardrails": bool(
                self.requires_truthfulness_guardrails
            ),
            "requires_capability_check": bool(self.requires_capability_check),
            "capability_need": self.capability_need,
            "eligible_for_nonstop": bool(self.eligible_for_nonstop),
            "should_offer_nonstop": bool(self.should_offer_nonstop),
            "should_pause_for_choice": bool(self.should_pause_for_choice),
            "should_pause_for_missing_input": bool(
                self.should_pause_for_missing_input
            ),
            "should_pause_before_dispatch": bool(self.should_pause_before_dispatch),
            "control_policy": self.control_policy,
            "work_mode": self.work_mode,
            "signals": list(self.signals),
            "negative_signals": list(self.negative_signals),
            "required_categories": list(self.required_categories),
            "suggested_controls": list(self.suggested_controls),
            "truthfulness_guardrails": list(self.truthfulness_guardrails),
            "first_safe_step": self.first_safe_step,
            "blocked_reason": self.blocked_reason,
            "metadata": dict(self.metadata),
        }


class SeriousMissionDetector:
    """Assess whether a turn should get serious-mission handling."""

    _SIMPLE_INFO_PATTERNS = (
        r"^(?:tell me about|what is|what are|who is|when is|where is|explain|define)\b",
    )
    _CASUAL_PATTERNS = (
        r"\b(?:brainstorm|ideas for|give me ideas|suggest some|fun|casual)\b",
    )
    _NO_MUTATION_PATTERNS = (
        r"\b(?:do not|don't|dont)\s+(?:edit|change|create|write|save|modify|touch)\b",
        r"\b(?:no files|no file changes|read[- ]only|just answer|only answer)\b",
    )
    _EMERGENCY_REGULATED_PATTERNS = (
        r"\b(?:emergency|urgent symptoms|diagnose me|prescribe|dosage|legal advice)\b",
    )

    _BROAD_OBJECTIVE_PATTERNS = (
        r"\bsolve\b",
        r"\bbuild\b.{0,80}\b(?:os|system|platform|company|startup|business)\b",
        r"\bcreate\b.{0,80}\b(?:pipeline|program|workflow|system|strategy)\b",
        r"\banaly[sz]e\b.{0,80}\b(?:messy|dataset|data|csv|spreadsheet)\b",
        r"\bresearch\b.{0,80}\b(?:pipeline|program|agenda|plan|map)\b",
    )
    _DURABLE_VERBS = (
        "build",
        "create",
        "design",
        "implement",
        "analyze",
        "analyse",
        "research",
        "develop",
        "launch",
        "systematize",
        "systematise",
    )
    _MULTI_STEP_HINTS = (
        "pipeline",
        "workflow",
        "system",
        "roadmap",
        "strategy",
        "program",
        "operating system",
        "startup os",
        "multi-step",
        "end to end",
        "end-to-end",
    )
    _HIGH_STAKES_HINTS = (
        "cancer",
        "disease",
        "drug",
        "therapy",
        "clinical",
        "medical",
        "patient",
        "biotech",
        "genomics",
        "research",
    )
    _DATA_HINTS = ("messy data", "dataset", "csv", "spreadsheet", "data file")
    _RESEARCH_HINTS = ("research pipeline", "research program", "research agenda")

    def assess(
        self,
        query: str,
        *,
        turn_intent: TurnIntent | None = None,
        context_payload: Mapping[str, Any] | None = None,
        capability_selection: Sequence[str] = (),
        control_policy: str = "forge_chooses",
        continuation_mode: str = "reply_once",
        work_mode: str = "build",
    ) -> SeriousMissionAssessment:
        cleaned = " ".join(str(query or "").split())
        lowered = cleaned.lower()
        context = _mapping_to_dict(context_payload)

        negative_signals: List[str] = []
        if _has_any_pattern(lowered, self._SIMPLE_INFO_PATTERNS):
            negative_signals.append("simple_information_request")
        if _has_any_pattern(lowered, self._CASUAL_PATTERNS):
            negative_signals.append("casual_brainstorming")
        if _has_any_pattern(lowered, self._NO_MUTATION_PATTERNS):
            negative_signals.append("user_forbids_mutation")
        if _has_any_pattern(lowered, self._EMERGENCY_REGULATED_PATTERNS):
            negative_signals.append("regulated_or_emergency_boundary")

        signals: List[str] = []
        if _has_any_pattern(lowered, self._BROAD_OBJECTIVE_PATTERNS):
            signals.append("broad_objective")
        if _contains_any(lowered, self._DURABLE_VERBS):
            signals.append("durable_work_verb")
        if _contains_any(lowered, self._MULTI_STEP_HINTS):
            signals.append("multi_step_shape")
        if _contains_any(lowered, self._HIGH_STAKES_HINTS):
            signals.append("high_stakes_domain")
        if _contains_any(lowered, self._DATA_HINTS):
            signals.append("messy_or_external_data")
        if _contains_any(lowered, self._RESEARCH_HINTS):
            signals.append("research_pipeline_shape")
        if turn_intent is not None:
            if bool(getattr(turn_intent, "wants_artifact", False)):
                signals.append("wants_durable_output")
            if bool(getattr(turn_intent, "has_ambiguity", False)):
                signals.append("ambiguous_goal")

        if "regulated_or_emergency_boundary" in negative_signals:
            return SeriousMissionAssessment(
                objective=cleaned,
                negative_signals=negative_signals,
                control_policy=control_policy,
                work_mode=work_mode,
                blocked_reason="Regulated or emergency requests stay on the safety/clarification path.",
            )

        simple_info_only = (
            "simple_information_request" in negative_signals
            and "broad_objective" not in signals
            and "durable_work_verb" not in signals
            and "multi_step_shape" not in signals
            and "research_pipeline_shape" not in signals
            and not lowered.startswith("solve ")
        )
        if simple_info_only or (
            "casual_brainstorming" in negative_signals
            and "high_stakes_domain" not in signals
        ):
            return SeriousMissionAssessment(
                objective=cleaned,
                negative_signals=negative_signals,
                control_policy=control_policy,
                work_mode=work_mode,
            )

        is_serious = False
        if "broad_objective" in signals:
            is_serious = True
        elif "high_stakes_domain" in signals and (
            "durable_work_verb" in signals or "research_pipeline_shape" in signals
        ):
            is_serious = True
        elif (
            "durable_work_verb" in signals
            and "multi_step_shape" in signals
            and "casual_brainstorming" not in negative_signals
        ):
            is_serious = True

        if not is_serious:
            return SeriousMissionAssessment(
                objective=cleaned,
                signals=_dedupe_strings(signals),
                negative_signals=negative_signals,
                control_policy=control_policy,
                work_mode=work_mode,
            )

        domain = self._domain_for(lowered)
        high_stakes = domain in {"medical_scientific", "scientific_research"}
        no_mutation = "user_forbids_mutation" in negative_signals
        attachment_paths = list(context.get("attachment_paths") or [])
        selected_file_refs = list(context.get("selected_file_refs") or [])
        has_data_context = bool(attachment_paths or selected_file_refs)
        data_without_payload = (
            domain == "data_analysis"
            and not has_data_context
            and not re.search(r"\b(?:at|in)\s+[A-Za-z]:\\|/|\.csv\b|\.xlsx\b", cleaned)
        )
        i_choose = control_policy == "i_choose"
        plan_mode = work_mode == "plan"
        status = "active"
        blocked_reason = ""
        if i_choose:
            status = "needs_user_choice"
            blocked_reason = "I Choose is active, so Forge should present the first safe options before taking action."
        elif data_without_payload:
            status = "needs_input"
            blocked_reason = "No dataset, file, or attachment was provided for the data analysis request."
        elif plan_mode:
            status = "planning_only"
        elif no_mutation:
            status = "text_only_by_request"

        first_safe_step = self._first_safe_step_for(
            domain=domain,
            status=status,
            no_mutation=no_mutation,
        )
        capability_need = self._capability_need_for(domain)
        requires_capability_check = (
            not plan_mode
            and not no_mutation
            and status not in {"needs_input", "needs_user_choice"}
            and domain in {"data_analysis", "scientific_research"}
        )
        eligible_for_nonstop = (
            not plan_mode
            and not no_mutation
            and status == "active"
            and _contains_any(lowered, self._MULTI_STEP_HINTS)
        )
        suggested_controls = ["continue_mission", "refine_objective"]
        if eligible_for_nonstop or continuation_mode != "nonstop":
            suggested_controls.append("offer_nonstop")
        if i_choose:
            suggested_controls.insert(0, "choose_first_safe_step")

        return SeriousMissionAssessment(
            is_serious=True,
            status=status,
            severity="high" if high_stakes else "serious",
            domain=domain,
            objective=cleaned,
            high_stakes=high_stakes,
            requires_truthfulness_guardrails=high_stakes,
            requires_capability_check=requires_capability_check,
            capability_need=capability_need if requires_capability_check else "",
            eligible_for_nonstop=eligible_for_nonstop,
            should_offer_nonstop=eligible_for_nonstop or status == "active",
            should_pause_for_choice=i_choose,
            should_pause_for_missing_input=data_without_payload,
            should_pause_before_dispatch=i_choose or data_without_payload,
            control_policy=control_policy,
            work_mode=work_mode,
            signals=_dedupe_strings(signals),
            negative_signals=negative_signals,
            suggested_controls=_dedupe_strings(suggested_controls),
            truthfulness_guardrails=(
                list(TRUTHFULNESS_GUARDRAILS) if high_stakes else []
            ),
            first_safe_step=first_safe_step,
            blocked_reason=blocked_reason,
            metadata={
                "capability_selection": list(capability_selection),
                "has_data_context": has_data_context,
                "model_decides_artifacts_tools_or_questions": True,
                "fixed_scaffold_required": False,
            },
        )

    def route_candidates(
        self,
        assessment: SeriousMissionAssessment | Mapping[str, Any],
        existing: Sequence[Mapping[str, Any]] = (),
    ) -> List[Dict[str, Any]]:
        """Return existing routes plus a capability route when the contract asks."""
        payload = (
            assessment.to_dict()
            if hasattr(assessment, "to_dict")
            else _mapping_to_dict(assessment)
        )
        rows = [dict(item) for item in existing if isinstance(item, Mapping)]
        if not bool(payload.get("is_serious")):
            return rows
        if not bool(payload.get("requires_capability_check")):
            return rows
        capability = _optional_text(payload.get("capability_need"))
        if not capability:
            return rows
        rows.append(
            {
                "route_id": f"serious_mission.{capability}",
                "label": "Serious mission capability check",
                "tool_names": [capability],
                "allowed": True,
                "metadata": {
                    "source": "serious_mission",
                    "domain": _optional_text(payload.get("domain")),
                    "mode_selector_only": False,
                },
            }
        )
        return rows

    def _domain_for(self, lowered: str) -> str:
        if _contains_any(lowered, ("messy data", "dataset", "csv", "spreadsheet")):
            return "data_analysis"
        if "startup os" in lowered or (
            "startup" in lowered and ("os" in lowered or "operating system" in lowered)
        ):
            return "product_system"
        if "research pipeline" in lowered or "research program" in lowered:
            return "scientific_research"
        if _contains_any(lowered, ("cancer", "clinical", "medical", "disease")):
            return "medical_scientific"
        return "general_serious_work"

    def _capability_need_for(self, domain: str) -> str:
        if domain == "data_analysis":
            return "data_analysis_workspace"
        if domain == "scientific_research":
            return "research_pipeline_workspace"
        if domain == "medical_scientific":
            return "source_backed_research_review"
        if domain == "product_system":
            return "workspace_system_planning"
        return "serious_mission_workspace"

    def _first_safe_step_for(
        self,
        *,
        domain: str,
        status: str,
        no_mutation: bool,
    ) -> str:
        if status == "needs_user_choice":
            return "Present concrete first-step options and wait for the user's choice."
        if status == "needs_input":
            return "Ask for the missing dataset or file reference before analyzing."
        if status == "planning_only" or no_mutation:
            return "Produce a non-mutating plan, assumptions, risks, and next options."
        if domain in {"medical_scientific", "scientific_research"}:
            return "Start with a source-backed research frame, assumptions, risks, and a safe next artifact or tool choice."
        if domain == "data_analysis":
            return "Inspect available data context, then choose whether to clean, profile, visualize, or ask for the dataset."
        return "Inspect context and capabilities, then take the first reversible local step toward durable progress."


__all__ = [
    "REQUIRED_CATEGORIES",
    "SCHEMA_NAME",
    "SeriousMissionAssessment",
    "SeriousMissionDetector",
    "TRUTHFULNESS_GUARDRAILS",
]
