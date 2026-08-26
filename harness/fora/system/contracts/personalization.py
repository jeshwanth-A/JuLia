"""Personalization profile and collaboration policy contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

from .core import _utc_now


PERSONALIZATION_SCHEMA_NAMES_V1: Dict[str, str] = {
    "user_profile": "user_profile_v1",
    "project_profile": "project_profile_v1",
    "collaboration_policy": "collaboration_policy_v1",
    "turn_injection_payload": "turn_injection_payload_v1",
}


def _safe_int(value: Any, default: int) -> int:
    """Parse ints from profiles without crashing on bad strings."""
    if value is None or value is False:
        return int(default)
    if isinstance(value, bool):
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)

# ===========================================================================
# Phase 1 — Canonical Personalization Contracts
# ===========================================================================
# All dataclasses below implement the user profile, project profile,
# collaboration policy, and turn injection payload schemas defined in
# ADR-0007 and Phase 1 of the personalization plan.
# Merge precedence (lowest → highest): system defaults → user profile →
# project profile → session overrides.
# ===========================================================================


# ---------------------------------------------------------------------------
# User profile sub-preference records
# ---------------------------------------------------------------------------


@dataclass
class AutonomyPreferences:
    """Controls how much the agent acts before pausing for user confirmation."""

    # "low" = ask before almost every action
    # "medium" = ask before irreversible or expensive actions (default)
    # "high" = mostly autonomous, only ask for destructive boundary crossings
    level: str = "medium"
    ask_before_irreversible: bool = True
    propose_plan_for_multi_step: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.level,
            "ask_before_irreversible": bool(self.ask_before_irreversible),
            "propose_plan_for_multi_step": bool(self.propose_plan_for_multi_step),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AutonomyPreferences":
        return cls(
            level=str(data.get("level", "medium")),
            ask_before_irreversible=bool(data.get("ask_before_irreversible", True)),
            propose_plan_for_multi_step=bool(
                data.get("propose_plan_for_multi_step", True)
            ),
        )


@dataclass
class ClarificationPreferences:
    """Controls how often the agent asks clarifying questions."""

    # "low" = infer and proceed; minimal questions
    # "medium" = ask when genuinely ambiguous
    # "high" = ask before most assumptions
    frequency: str = "low"
    max_unsolicited_questions_per_turn: int = 0
    prefer_infer_over_ask: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frequency": self.frequency,
            "max_unsolicited_questions_per_turn": int(
                self.max_unsolicited_questions_per_turn
            ),
            "prefer_infer_over_ask": bool(self.prefer_infer_over_ask),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ClarificationPreferences":
        return cls(
            frequency=str(data.get("frequency", "low")),
            max_unsolicited_questions_per_turn=int(
                data.get("max_unsolicited_questions_per_turn", 0)
            ),
            prefer_infer_over_ask=bool(data.get("prefer_infer_over_ask", True)),
        )


@dataclass
class ExplanationPreferences:
    """Controls how much the agent explains its reasoning and intermediate steps."""

    # "none" = no inline explanation
    # "brief" = one-sentence summary of reasoning (default)
    # "full" = detailed step-by-step explanation
    depth: str = "brief"
    show_inferred_defaults: bool = True
    show_tool_usage: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "depth": self.depth,
            "show_inferred_defaults": bool(self.show_inferred_defaults),
            "show_tool_usage": bool(self.show_tool_usage),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExplanationPreferences":
        return cls(
            depth=str(data.get("depth", "brief")),
            show_inferred_defaults=bool(data.get("show_inferred_defaults", True)),
            show_tool_usage=bool(data.get("show_tool_usage", False)),
        )


@dataclass
class CodingStylePreferences:
    """Formatting, idiom, and test coverage preferences for code generation."""

    # e.g. "pep8", "google", "black", "project-local"
    style_guide: str = "project-local"
    # e.g. "snake_case", "camelCase"
    naming_convention: str = "snake_case"
    prefer_type_hints: bool = True
    prefer_docstrings: bool = True
    max_function_length_lines: Optional[int] = None
    # Extra free-form notes the user may add (e.g. "always use f-strings")
    extra_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "style_guide": self.style_guide,
            "naming_convention": self.naming_convention,
            "prefer_type_hints": bool(self.prefer_type_hints),
            "prefer_docstrings": bool(self.prefer_docstrings),
            "max_function_length_lines": self.max_function_length_lines,
            "extra_notes": self.extra_notes,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CodingStylePreferences":
        mfl = data.get("max_function_length_lines")
        return cls(
            style_guide=str(data.get("style_guide", "project-local")),
            naming_convention=str(data.get("naming_convention", "snake_case")),
            prefer_type_hints=bool(data.get("prefer_type_hints", True)),
            prefer_docstrings=bool(data.get("prefer_docstrings", True)),
            max_function_length_lines=int(mfl) if mfl is not None else None,
            extra_notes=str(data.get("extra_notes", "")),
        )


@dataclass
class ValidationPreferences:
    """Default verification behavior for code changes."""

    # "auto" = always run tests automatically
    # "propose" = propose a test plan first (default)
    # "skip" = do not run tests unless asked
    mode: str = "propose"
    auto_run_on_save: bool = False
    require_passing_tests_before_commit: bool = False
    preferred_test_command: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "auto_run_on_save": bool(self.auto_run_on_save),
            "require_passing_tests_before_commit": bool(
                self.require_passing_tests_before_commit
            ),
            "preferred_test_command": self.preferred_test_command,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ValidationPreferences":
        return cls(
            mode=str(data.get("mode", "propose")),
            auto_run_on_save=bool(data.get("auto_run_on_save", False)),
            require_passing_tests_before_commit=bool(
                data.get("require_passing_tests_before_commit", False)
            ),
            preferred_test_command=str(data.get("preferred_test_command", "")),
        )


@dataclass
class RiskTolerancePreferences:
    """Controls how cautiously the agent treats potentially destructive operations."""

    # "low" = pause on anything potentially destructive (default)
    # "medium" = only pause on clearly destructive ops
    # "high" = proceed optimistically, undo-friendly workflow preferred
    level: str = "low"
    confirm_file_deletions: bool = True
    confirm_schema_migrations: bool = True
    confirm_external_api_calls: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.level,
            "confirm_file_deletions": bool(self.confirm_file_deletions),
            "confirm_schema_migrations": bool(self.confirm_schema_migrations),
            "confirm_external_api_calls": bool(self.confirm_external_api_calls),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RiskTolerancePreferences":
        return cls(
            level=str(data.get("level", "low")),
            confirm_file_deletions=bool(data.get("confirm_file_deletions", True)),
            confirm_schema_migrations=bool(data.get("confirm_schema_migrations", True)),
            confirm_external_api_calls=bool(
                data.get("confirm_external_api_calls", True)
            ),
        )


@dataclass
class BrainDefaultPreferences:
    """Preferred brain or model identifiers, keyed by context or task type.

    Keys are freeform context labels (e.g. "coding", "writing", "analysis").
    Values are adapter/model IDs.
    Brain-specific sub-preferences may be stored under a keyed namespace.
    """

    # context_type → adapter_or_model_id
    context_defaults: Dict[str, str] = field(default_factory=dict)
    # adapter_id → adapter-specific config dict (brain-specific overrides)
    adapter_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "context_defaults": dict(self.context_defaults),
            "adapter_overrides": {
                k: dict(v) for k, v in self.adapter_overrides.items()
            },
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BrainDefaultPreferences":
        ctx = data.get("context_defaults") or {}
        overrides = data.get("adapter_overrides") or {}
        return cls(
            context_defaults={str(k): str(v) for k, v in ctx.items()},
            adapter_overrides={
                str(k): dict(v) for k, v in overrides.items() if isinstance(v, dict)
            },
        )


@dataclass
class CommunicationPreferences:
    """Response length, formality, and pacing preferences."""

    # "concise" | "balanced" | "verbose"
    response_length: str = "balanced"
    # "formal" | "professional" | "casual"
    tone: str = "professional"
    # Summarise at the end of long multi-step responses
    summarize_long_responses: bool = True
    # Offer a TL;DR at the start of very long responses
    tldr_on_long_responses: bool = False
    # Preferred human language (BCP-47 tag)
    language: str = "en"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "response_length": self.response_length,
            "tone": self.tone,
            "summarize_long_responses": bool(self.summarize_long_responses),
            "tldr_on_long_responses": bool(self.tldr_on_long_responses),
            "language": self.language,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CommunicationPreferences":
        return cls(
            response_length=str(data.get("response_length", "balanced")),
            tone=str(data.get("tone", "professional")),
            summarize_long_responses=bool(data.get("summarize_long_responses", True)),
            tldr_on_long_responses=bool(data.get("tldr_on_long_responses", False)),
            language=str(data.get("language", "en")),
        )


# ---------------------------------------------------------------------------
# User profile
# ---------------------------------------------------------------------------


@dataclass
class UserProfile:
    """Durable, JuLia-owned cross-session, cross-project user preference record.

    Schema version: user_profile_v1
    Owned by JuLia. Agent brains receive a read-only snapshot per turn.
    Never mutated by a brain directly; brains may propose updates only.
    """

    user_id: str = ""
    schema_version: str = "user_profile_v1"
    autonomy: AutonomyPreferences = field(default_factory=AutonomyPreferences)
    clarification: ClarificationPreferences = field(
        default_factory=ClarificationPreferences
    )
    explanation: ExplanationPreferences = field(default_factory=ExplanationPreferences)
    coding_style: CodingStylePreferences = field(default_factory=CodingStylePreferences)
    validation: ValidationPreferences = field(default_factory=ValidationPreferences)
    risk_tolerance: RiskTolerancePreferences = field(
        default_factory=RiskTolerancePreferences
    )
    brain_defaults: BrainDefaultPreferences = field(
        default_factory=BrainDefaultPreferences
    )
    communication: CommunicationPreferences = field(
        default_factory=CommunicationPreferences
    )
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["user_profile"],
            "schema_version": self.schema_version,
            "user_id": self.user_id,
            "autonomy": self.autonomy.to_dict(),
            "clarification": self.clarification.to_dict(),
            "explanation": self.explanation.to_dict(),
            "coding_style": self.coding_style.to_dict(),
            "validation": self.validation.to_dict(),
            "risk_tolerance": self.risk_tolerance.to_dict(),
            "brain_defaults": self.brain_defaults.to_dict(),
            "communication": self.communication.to_dict(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        return cls(
            user_id=str(data.get("user_id", "")),
            schema_version=str(data.get("schema_version", "user_profile_v1")),
            autonomy=AutonomyPreferences.from_dict(data.get("autonomy") or {}),
            clarification=ClarificationPreferences.from_dict(
                data.get("clarification") or {}
            ),
            explanation=ExplanationPreferences.from_dict(data.get("explanation") or {}),
            coding_style=CodingStylePreferences.from_dict(
                data.get("coding_style") or {}
            ),
            validation=ValidationPreferences.from_dict(data.get("validation") or {}),
            risk_tolerance=RiskTolerancePreferences.from_dict(
                data.get("risk_tolerance") or {}
            ),
            brain_defaults=BrainDefaultPreferences.from_dict(
                data.get("brain_defaults") or {}
            ),
            communication=CommunicationPreferences.from_dict(
                data.get("communication") or {}
            ),
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
        )


# ---------------------------------------------------------------------------
# Project profile sub-preference records
# ---------------------------------------------------------------------------


@dataclass
class ProjectConventions:
    """Repository structure, naming rules, and code style overrides for a project."""

    # e.g. "src-layout", "flat"
    directory_layout: str = ""
    # e.g. "snake_case", "kebab-case"
    file_naming: str = ""
    # Short free-form description of repo conventions
    description: str = ""
    # Key-value style linter or formatter settings
    lint_rules: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "directory_layout": self.directory_layout,
            "file_naming": self.file_naming,
            "description": self.description,
            "lint_rules": dict(self.lint_rules),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectConventions":
        return cls(
            directory_layout=str(data.get("directory_layout", "")),
            file_naming=str(data.get("file_naming", "")),
            description=str(data.get("description", "")),
            lint_rules=dict(data.get("lint_rules") or {}),
        )


@dataclass
class ProjectVerificationFlow:
    """Project-local default for how code changes are verified."""

    # "ci" | "local" | "manual" | "none"
    primary_method: str = "local"
    ci_command: str = ""
    local_test_command: str = ""
    require_green_before_merge: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "primary_method": self.primary_method,
            "ci_command": self.ci_command,
            "local_test_command": self.local_test_command,
            "require_green_before_merge": bool(self.require_green_before_merge),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectVerificationFlow":
        return cls(
            primary_method=str(data.get("primary_method", "local")),
            ci_command=str(data.get("ci_command", "")),
            local_test_command=str(data.get("local_test_command", "")),
            require_green_before_merge=bool(
                data.get("require_green_before_merge", False)
            ),
        )


@dataclass
class ProjectPlanningStyle:
    """Whether the agent proposes multi-step plans for review before acting."""

    # "auto" = agent decides based on task size
    # "always" = always propose a plan before acting
    # "never" = execute immediately
    mode: str = "auto"
    # Number of steps at which a plan review is offered
    propose_plan_threshold: int = 3
    include_rollback_note: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "propose_plan_threshold": int(self.propose_plan_threshold),
            "include_rollback_note": bool(self.include_rollback_note),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectPlanningStyle":
        return cls(
            mode=str(data.get("mode", "auto")),
            propose_plan_threshold=_safe_int(data.get("propose_plan_threshold"), 3),
            include_rollback_note=bool(data.get("include_rollback_note", True)),
        )


# ---------------------------------------------------------------------------
# Project profile
# ---------------------------------------------------------------------------


@dataclass
class ProjectProfile:
    """Durable, JuLia-owned project-local preference override record.

    Schema version: project_profile_v1
    Merged over the user profile at turn time (higher priority than user profile).
    Owned by JuLia; agent brains may propose updates only.
    """

    project_id: str = ""
    schema_version: str = "project_profile_v1"
    project_conventions: ProjectConventions = field(default_factory=ProjectConventions)
    verification_flow: ProjectVerificationFlow = field(
        default_factory=ProjectVerificationFlow
    )
    planning_style: ProjectPlanningStyle = field(default_factory=ProjectPlanningStyle)
    # Project-local default configurations for specific tools or integrations
    # tool_id → config dict
    tool_defaults: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # Project-local default brain/model selection, overrides user brain_defaults
    # context_type → adapter_or_model_id
    model_defaults: Dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["project_profile"],
            "schema_version": self.schema_version,
            "project_id": self.project_id,
            "project_conventions": self.project_conventions.to_dict(),
            "verification_flow": self.verification_flow.to_dict(),
            "planning_style": self.planning_style.to_dict(),
            "tool_defaults": {k: dict(v) for k, v in self.tool_defaults.items()},
            "model_defaults": dict(self.model_defaults),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectProfile":
        td = data.get("tool_defaults") or {}
        md = data.get("model_defaults") or {}
        return cls(
            project_id=str(data.get("project_id", "")),
            schema_version=str(data.get("schema_version", "project_profile_v1")),
            project_conventions=ProjectConventions.from_dict(
                data.get("project_conventions") or {}
            ),
            verification_flow=ProjectVerificationFlow.from_dict(
                data.get("verification_flow") or {}
            ),
            planning_style=ProjectPlanningStyle.from_dict(
                data.get("planning_style") or {}
            ),
            tool_defaults={
                str(k): dict(v) for k, v in td.items() if isinstance(v, dict)
            },
            model_defaults={str(k): str(v) for k, v in md.items()},
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
        )


# ---------------------------------------------------------------------------
# Collaboration policy (computed, not stored directly)
# ---------------------------------------------------------------------------


@dataclass
class CollaborationPolicy:
    """Computed behavioral rules for a turn, derived by merging profiles.

    Schema version: collaboration_policy_v1
    This record is NOT stored directly.  It is derived at turn time by
    merge_personalization_context() and included in TurnInjectionPayload.
    """

    schema_version: str = "collaboration_policy_v1"
    # From autonomy
    ask_before_irreversible: bool = True
    # From autonomy / planning_style
    propose_plan_threshold: int = 3
    # From clarification
    max_unsolicited_questions_per_turn: int = 0
    prefer_infer_over_ask: bool = True
    # From explanation
    inline_explanation_depth: str = "brief"  # "none" | "brief" | "full"
    show_inferred_defaults: bool = True
    show_tool_usage: bool = False
    # From validation
    auto_run_validation: bool = False
    # From communication
    response_length: str = "balanced"
    tone: str = "professional"
    summarize_long_responses: bool = True
    language: str = "en"
    # Active brain/model for this turn (resolved from context_type)
    active_brain_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["collaboration_policy"],
            "schema_version": self.schema_version,
            "ask_before_irreversible": bool(self.ask_before_irreversible),
            "propose_plan_threshold": int(self.propose_plan_threshold),
            "max_unsolicited_questions_per_turn": int(
                self.max_unsolicited_questions_per_turn
            ),
            "prefer_infer_over_ask": bool(self.prefer_infer_over_ask),
            "inline_explanation_depth": self.inline_explanation_depth,
            "show_inferred_defaults": bool(self.show_inferred_defaults),
            "show_tool_usage": bool(self.show_tool_usage),
            "auto_run_validation": bool(self.auto_run_validation),
            "response_length": self.response_length,
            "tone": self.tone,
            "summarize_long_responses": bool(self.summarize_long_responses),
            "language": self.language,
            "active_brain_id": self.active_brain_id,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CollaborationPolicy":
        return cls(
            schema_version=str(data.get("schema_version", "collaboration_policy_v1")),
            ask_before_irreversible=bool(data.get("ask_before_irreversible", True)),
            propose_plan_threshold=_safe_int(data.get("propose_plan_threshold"), 3),
            max_unsolicited_questions_per_turn=_safe_int(
                data.get("max_unsolicited_questions_per_turn"), 0
            ),
            prefer_infer_over_ask=bool(data.get("prefer_infer_over_ask", True)),
            inline_explanation_depth=str(data.get("inline_explanation_depth", "brief")),
            show_inferred_defaults=bool(data.get("show_inferred_defaults", True)),
            show_tool_usage=bool(data.get("show_tool_usage", False)),
            auto_run_validation=bool(data.get("auto_run_validation", False)),
            response_length=str(data.get("response_length", "balanced")),
            tone=str(data.get("tone", "professional")),
            summarize_long_responses=bool(data.get("summarize_long_responses", True)),
            language=str(data.get("language", "en")),
            active_brain_id=data.get("active_brain_id"),
        )


# ---------------------------------------------------------------------------
# Turn injection payload (ephemeral, not persisted)
# ---------------------------------------------------------------------------


@dataclass
class TurnInjectionPayload:
    """Per-turn, read-only personalization snapshot delivered to the active brain.

    Schema version: turn_injection_payload_v1
    Created at turn time, discarded after the turn completes.
    Contains the merged collaboration policy slice plus relevant profile fields.
    Must never be stored as a durable record.
    """

    schema_version: str = "turn_injection_payload_v1"
    turn_id: str = ""
    session_id: str = ""
    user_id: str = ""
    project_id: str = ""
    # Fully merged behavioral rules for this turn
    collaboration_policy: CollaborationPolicy = field(
        default_factory=CollaborationPolicy
    )
    # Frontend-safe subset of user profile fields (no secrets, no PII beyond user_id)
    user_profile_slice: Dict[str, Any] = field(default_factory=dict)
    # Frontend-safe subset of project profile fields
    project_profile_slice: Dict[str, Any] = field(default_factory=dict)
    # Within-session ephemeral hints (not persisted)
    ephemeral_session_hints: Dict[str, Any] = field(default_factory=dict)
    # Merge provenance for transparency: which layer contributed which fields
    merge_provenance: Dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PERSONALIZATION_SCHEMA_NAMES_V1["turn_injection_payload"],
            "schema_version": self.schema_version,
            "turn_id": self.turn_id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "collaboration_policy": self.collaboration_policy.to_dict(),
            "user_profile_slice": dict(self.user_profile_slice),
            "project_profile_slice": dict(self.project_profile_slice),
            "ephemeral_session_hints": dict(self.ephemeral_session_hints),
            "merge_provenance": dict(self.merge_provenance),
            "created_at": self.created_at,
        }

    @classmethod
    def from_mapping(cls, data: Optional[Mapping[str, Any]]) -> "TurnInjectionPayload":
        payload = dict(data or {})
        collaboration_policy = payload.get("collaboration_policy")
        if isinstance(collaboration_policy, CollaborationPolicy):
            policy = collaboration_policy
        elif isinstance(collaboration_policy, Mapping):
            policy = CollaborationPolicy.from_dict(dict(collaboration_policy))
        else:
            policy = CollaborationPolicy()
        return cls(
            schema_version=str(
                payload.get("schema_version", "turn_injection_payload_v1")
            ),
            turn_id=str(payload.get("turn_id", "") or ""),
            session_id=str(payload.get("session_id", "") or ""),
            user_id=str(payload.get("user_id", "") or ""),
            project_id=str(payload.get("project_id", "") or ""),
            collaboration_policy=policy,
            user_profile_slice=(
                dict(payload.get("user_profile_slice") or {})
                if isinstance(payload.get("user_profile_slice"), Mapping)
                else {}
            ),
            project_profile_slice=(
                dict(payload.get("project_profile_slice") or {})
                if isinstance(payload.get("project_profile_slice"), Mapping)
                else {}
            ),
            ephemeral_session_hints=(
                dict(payload.get("ephemeral_session_hints") or {})
                if isinstance(payload.get("ephemeral_session_hints"), Mapping)
                else {}
            ),
            merge_provenance={
                str(key): str(value)
                for key, value in dict(payload.get("merge_provenance") or {}).items()
                if str(key).strip()
            }
            if isinstance(payload.get("merge_provenance"), Mapping)
            else {},
            created_at=str(payload.get("created_at") or _utc_now()),
        )


# ---------------------------------------------------------------------------
# Merge function (system → user profile → project profile → session overrides)
# ---------------------------------------------------------------------------

# System-level defaults for all collaboration policy fields.
# These are the lowest-priority values; any profile layer overrides them.
SYSTEM_PERSONALIZATION_DEFAULTS: Dict[str, Any] = {
    "ask_before_irreversible": True,
    "propose_plan_threshold": 3,
    "max_unsolicited_questions_per_turn": 0,
    "prefer_infer_over_ask": True,
    "inline_explanation_depth": "brief",
    "show_inferred_defaults": True,
    "show_tool_usage": False,
    "auto_run_validation": False,
    "response_length": "balanced",
    "tone": "professional",
    "summarize_long_responses": True,
    "language": "en",
    "active_brain_id": None,
    "propose_plan_threshold_project": 3,
}


def _autonomy_plan_threshold(level: Any, propose_plan_for_multi_step: Any) -> int:
    token = str(level or "medium").strip().lower()
    if not bool(propose_plan_for_multi_step):
        return 10
    if token == "low":
        return 1
    if token == "high":
        return 5
    return 3


def _clarification_question_budget(frequency: Any, configured_budget: Any) -> int:
    try:
        budget = max(0, int(configured_budget))
    except Exception:
        budget = 0
    token = str(frequency or "low").strip().lower()
    if budget != 0:
        return budget
    if token == "high":
        return 3
    if token == "medium":
        return 1
    return 0


def _clarification_prefer_infer(frequency: Any, configured_preference: Any) -> bool:
    token = str(frequency or "low").strip().lower()
    preference = bool(configured_preference)
    if token in {"medium", "high"} and preference is True:
        return False
    return preference


def merge_personalization_context(
    *,
    user_profile: Optional[UserProfile] = None,
    project_profile: Optional[ProjectProfile] = None,
    session_overrides: Optional[Dict[str, Any]] = None,
    context_type: str = "coding",
    turn_id: str = "",
    session_id: str = "",
) -> TurnInjectionPayload:
    """Merge system defaults → user profile → project profile → session overrides.

    Returns a TurnInjectionPayload for delivery to the active brain on this turn.
    The payload is ephemeral and must not be persisted after the turn completes.

    Args:
        user_profile: The durable user preference record (may be None → use defaults).
        project_profile: The durable project preference record (may be None → skip).
        session_overrides: Within-session ephemeral hints (not persisted).
        context_type: Used to resolve the preferred brain from brain_defaults /
            project model_defaults (e.g. "coding", "writing", "analysis").
        turn_id: Opaque identifier for the current turn.
        session_id: Opaque identifier for the current session.
    """
    overrides = dict(session_overrides or {})
    up = user_profile or UserProfile()
    pp = project_profile or ProjectProfile()
    provenance: Dict[str, str] = {}
    autonomy_plan_threshold = _autonomy_plan_threshold(
        up.autonomy.level,
        up.autonomy.propose_plan_for_multi_step,
    )
    clarification_question_budget = _clarification_question_budget(
        up.clarification.frequency,
        up.clarification.max_unsolicited_questions_per_turn,
    )
    prefer_infer_over_ask = _clarification_prefer_infer(
        up.clarification.frequency,
        up.clarification.prefer_infer_over_ask,
    )

    def _pick(
        field_name: str, user_val: Any, project_val: Any, override_val: Any
    ) -> Any:
        """Return value following merge precedence, recording provenance."""
        default_val = SYSTEM_PERSONALIZATION_DEFAULTS.get(field_name)
        if override_val is not None:
            provenance[field_name] = "session_override"
            return override_val
        if project_val is not None and project_val != default_val:
            provenance[field_name] = "project_profile"
            return project_val
        if user_val is not None and user_val != default_val:
            provenance[field_name] = "user_profile"
            return user_val
        provenance[field_name] = "system_default"
        return default_val

    # Resolve active brain
    user_brain = up.brain_defaults.context_defaults.get(context_type)
    project_brain = pp.model_defaults.get(context_type)
    override_brain = overrides.get("active_brain_id")
    active_brain_id = _pick(
        "active_brain_id", user_brain, project_brain, override_brain
    )

    policy = CollaborationPolicy(
        ask_before_irreversible=_pick(
            "ask_before_irreversible",
            up.autonomy.ask_before_irreversible,
            None,
            overrides.get("ask_before_irreversible"),
        ),
        propose_plan_threshold=_pick(
            "propose_plan_threshold",
            autonomy_plan_threshold,
            pp.planning_style.propose_plan_threshold,
            overrides.get("propose_plan_threshold"),
        ),
        max_unsolicited_questions_per_turn=_pick(
            "max_unsolicited_questions_per_turn",
            clarification_question_budget,
            None,
            overrides.get("max_unsolicited_questions_per_turn"),
        ),
        prefer_infer_over_ask=_pick(
            "prefer_infer_over_ask",
            prefer_infer_over_ask,
            None,
            overrides.get("prefer_infer_over_ask"),
        ),
        inline_explanation_depth=_pick(
            "inline_explanation_depth",
            up.explanation.depth,
            None,
            overrides.get("inline_explanation_depth"),
        ),
        show_inferred_defaults=_pick(
            "show_inferred_defaults",
            up.explanation.show_inferred_defaults,
            None,
            overrides.get("show_inferred_defaults"),
        ),
        show_tool_usage=_pick(
            "show_tool_usage",
            up.explanation.show_tool_usage,
            None,
            overrides.get("show_tool_usage"),
        ),
        auto_run_validation=_pick(
            "auto_run_validation",
            up.validation.mode == "auto",
            pp.verification_flow.primary_method in ("ci", "local"),
            overrides.get("auto_run_validation"),
        ),
        response_length=_pick(
            "response_length",
            up.communication.response_length,
            None,
            overrides.get("response_length"),
        ),
        tone=_pick(
            "tone",
            up.communication.tone,
            None,
            overrides.get("tone"),
        ),
        summarize_long_responses=_pick(
            "summarize_long_responses",
            up.communication.summarize_long_responses,
            None,
            overrides.get("summarize_long_responses"),
        ),
        language=_pick(
            "language",
            up.communication.language,
            None,
            overrides.get("language"),
        ),
        active_brain_id=active_brain_id,
    )

    # Frontend-safe slices: expose only non-sensitive fields
    user_profile_slice: Dict[str, Any] = {
        "autonomy_level": up.autonomy.level,
        "clarification_frequency": up.clarification.frequency,
        "explanation_depth": up.explanation.depth,
        "response_length": up.communication.response_length,
        "tone": up.communication.tone,
        "language": up.communication.language,
        "validation_mode": up.validation.mode,
        "risk_tolerance_level": up.risk_tolerance.level,
        "coding_style": up.coding_style.to_dict(),
        "validation_preferences": up.validation.to_dict(),
    }
    project_profile_slice: Dict[str, Any] = {
        "planning_mode": pp.planning_style.mode,
        "propose_plan_threshold": pp.planning_style.propose_plan_threshold,
        "verification_method": pp.verification_flow.primary_method,
        "model_defaults": dict(pp.model_defaults),
        "project_conventions": pp.project_conventions.to_dict(),
        "verification_flow": pp.verification_flow.to_dict(),
        "planning_style": pp.planning_style.to_dict(),
    }

    return TurnInjectionPayload(
        turn_id=turn_id,
        session_id=session_id,
        user_id=up.user_id,
        project_id=pp.project_id,
        collaboration_policy=policy,
        user_profile_slice=user_profile_slice,
        project_profile_slice=project_profile_slice,
        ephemeral_session_hints=dict(overrides),
        merge_provenance=provenance,
    )

__all__ = [
    "AutonomyPreferences",
    "BrainDefaultPreferences",
    "ClarificationPreferences",
    "CodingStylePreferences",
    "CollaborationPolicy",
    "CommunicationPreferences",
    "ExplanationPreferences",
    "PERSONALIZATION_SCHEMA_NAMES_V1",
    "ProjectConventions",
    "ProjectPlanningStyle",
    "ProjectProfile",
    "ProjectVerificationFlow",
    "RiskTolerancePreferences",
    "SYSTEM_PERSONALIZATION_DEFAULTS",
    "TurnInjectionPayload",
    "UserProfile",
    "ValidationPreferences",
    "merge_personalization_context",
]
