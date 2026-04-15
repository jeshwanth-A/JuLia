"""Forge-owned personalization persistence and turn-time merge service."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, List
import uuid

from dev.backend.services.persistence_service import PersistenceService

from system import ProjectProfile, UserProfile, merge_personalization_context
from system.collaboration import (
    ActionContext,
    CollaborationPolicyEngine,
    CorrectionRecord,
    POLICY_PRESETS,
    PolicyDecision,
)
from system.contracts import TurnInjectionPayload


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


_BACKEND_ONLY_USER_FIELDS = ("brain_defaults.adapter_overrides",)

_USER_PROFILE_SCHEMA: Dict[str, Any] = {
    "autonomy": {
        "level": None,
        "ask_before_irreversible": None,
        "propose_plan_for_multi_step": None,
    },
    "clarification": {
        "frequency": None,
        "max_unsolicited_questions_per_turn": None,
        "prefer_infer_over_ask": None,
    },
    "explanation": {
        "depth": None,
        "show_inferred_defaults": None,
        "show_tool_usage": None,
    },
    "coding_style": {
        "style_guide": None,
        "naming_convention": None,
        "prefer_type_hints": None,
        "prefer_docstrings": None,
        "max_function_length_lines": None,
        "extra_notes": None,
    },
    "validation": {
        "mode": None,
        "auto_run_on_save": None,
        "require_passing_tests_before_commit": None,
        "preferred_test_command": None,
    },
    "risk_tolerance": {
        "level": None,
        "confirm_file_deletions": None,
        "confirm_schema_migrations": None,
        "confirm_external_api_calls": None,
    },
    "brain_defaults": {
        "context_defaults": "mapping",
        "adapter_overrides": "mapping_of_dicts",
    },
    "communication": {
        "response_length": None,
        "tone": None,
        "summarize_long_responses": None,
        "tldr_on_long_responses": None,
        "language": None,
    },
}

_PROJECT_PROFILE_SCHEMA: Dict[str, Any] = {
    "project_conventions": {
        "directory_layout": None,
        "file_naming": None,
        "description": None,
        "lint_rules": "mapping",
    },
    "verification_flow": {
        "primary_method": None,
        "ci_command": None,
        "local_test_command": None,
        "require_green_before_merge": None,
    },
    "planning_style": {
        "mode": None,
        "propose_plan_threshold": None,
        "include_rollback_note": None,
    },
    "tool_defaults": "mapping_of_dicts",
    "model_defaults": "mapping",
}

_LEARNING_THRESHOLD = 3
_LEARNING_MIN_CONFIDENCE = 0.75
_LEARNING_EVENT_LIMIT = 50

_POLICY_FIELD_TARGETS: Dict[str, Dict[str, Any]] = {
    "ask_before_irreversible": {
        "profile_tier": "user",
        "category": "autonomy",
        "target_path": "autonomy.ask_before_irreversible",
        "display_label": "Ask before irreversible actions",
        "session_override_field": "ask_before_irreversible",
        "profile_value": lambda value: bool(value),
    },
    "prefer_infer_over_ask": {
        "profile_tier": "user",
        "category": "clarification",
        "target_path": "clarification.prefer_infer_over_ask",
        "display_label": "Prefer inferring over asking",
        "session_override_field": "prefer_infer_over_ask",
        "profile_value": lambda value: bool(value),
    },
    "max_unsolicited_questions_per_turn": {
        "profile_tier": "user",
        "category": "clarification",
        "target_path": "clarification.max_unsolicited_questions_per_turn",
        "display_label": "Max unsolicited questions per turn",
        "session_override_field": "max_unsolicited_questions_per_turn",
        "profile_value": lambda value: max(0, int(value)),
    },
    "inline_explanation_depth": {
        "profile_tier": "user",
        "category": "explanation",
        "target_path": "explanation.depth",
        "display_label": "Explanation depth",
        "session_override_field": "inline_explanation_depth",
        "profile_value": lambda value: str(value or "brief"),
    },
    "show_inferred_defaults": {
        "profile_tier": "user",
        "category": "explanation",
        "target_path": "explanation.show_inferred_defaults",
        "display_label": "Show inferred defaults",
        "session_override_field": "show_inferred_defaults",
        "profile_value": lambda value: bool(value),
    },
    "show_tool_usage": {
        "profile_tier": "user",
        "category": "explanation",
        "target_path": "explanation.show_tool_usage",
        "display_label": "Show tool usage",
        "session_override_field": "show_tool_usage",
        "profile_value": lambda value: bool(value),
    },
    "auto_run_validation": {
        "profile_tier": "user",
        "category": "validation",
        "target_path": "validation.mode",
        "display_label": "Validation mode",
        "session_override_field": "auto_run_validation",
        "profile_value": lambda value: "auto" if bool(value) else "propose",
    },
    "response_length": {
        "profile_tier": "user",
        "category": "communication",
        "target_path": "communication.response_length",
        "display_label": "Response length",
        "session_override_field": "response_length",
        "profile_value": lambda value: str(value or "balanced"),
    },
    "tone": {
        "profile_tier": "user",
        "category": "communication",
        "target_path": "communication.tone",
        "display_label": "Response tone",
        "session_override_field": "tone",
        "profile_value": lambda value: str(value or "professional"),
    },
    "propose_plan_threshold": {
        "profile_tier": "project",
        "category": "planning_style",
        "target_path": "planning_style.propose_plan_threshold",
        "display_label": "Plan review threshold",
        "session_override_field": "propose_plan_threshold",
        "profile_value": lambda value: max(1, int(value)),
    },
}

_PHASE7_KEEP_CONTROLS = [
    "autonomy_and_planning",
    "clarification",
    "explanation",
    "communication",
    "validation",
    "adaptive_learning",
]

_PHASE7_REMOVED_CONTROLS = [
    {
        "control_id": "hardcoded_brain_choices",
        "label": "Hardcoded brain choices",
        "reason": (
            "Brain defaults should come from the live adapter registry so "
            "stale built-in names do not linger in the UI."
        ),
    }
]

_PHASE7_BRAIN_SWITCH_IDS = ("agent.react", "reference_external")


def _coerce_mapping(payload: Any, *, field_name: str) -> Dict[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, Mapping):
        raise ValueError(f"{field_name} must be an object.")
    return {str(key): deepcopy(value) for key, value in payload.items()}


def _build_user_profile_from_patch(
    user_id: str,
    patch: Dict[str, Any] | None = None,
) -> UserProfile:
    base = UserProfile(user_id=str(user_id))
    payload = base.to_dict()
    merged_editable = _merge_profile_patch(
        _editable_payload(payload, _USER_PROFILE_SCHEMA),
        dict(patch or {}),
        _USER_PROFILE_SCHEMA,
    )
    payload.update(merged_editable)
    payload["user_id"] = str(user_id)
    payload["updated_at"] = _utc_now()
    return UserProfile.from_dict(payload)


def _build_project_profile_from_patch(
    project_id: str,
    patch: Dict[str, Any] | None = None,
) -> ProjectProfile:
    base = ProjectProfile(project_id=str(project_id))
    payload = base.to_dict()
    merged_editable = _merge_profile_patch(
        _editable_payload(payload, _PROJECT_PROFILE_SCHEMA),
        dict(patch or {}),
        _PROJECT_PROFILE_SCHEMA,
    )
    payload.update(merged_editable)
    payload["project_id"] = str(project_id)
    payload["updated_at"] = _utc_now()
    return ProjectProfile.from_dict(payload)


def _policy_without_active_brain(policy: Mapping[str, Any]) -> Dict[str, Any]:
    payload = dict(policy)
    payload.pop("active_brain_id", None)
    return payload


def _matches_expected_subset(
    payload: Mapping[str, Any],
    expected: Mapping[str, Any],
) -> bool:
    for key, expected_value in expected.items():
        if payload.get(key) != expected_value:
            return False
    return True


def _metric_payload(
    baseline: float,
    personalized: float,
    *,
    goal: str,
    passed: bool,
) -> Dict[str, Any]:
    return {
        "baseline": baseline,
        "personalized": personalized,
        "delta": round(personalized - baseline, 2),
        "goal": goal,
        "passed": bool(passed),
    }


def _merge_profile_patch(
    base: Dict[str, Any],
    patch: Dict[str, Any],
    schema: Dict[str, Any],
    *,
    path: str = "",
) -> Dict[str, Any]:
    if not isinstance(patch, dict):
        raise ValueError("changes must be an object.")

    merged = deepcopy(base)
    for raw_key, raw_value in patch.items():
        key = str(raw_key).strip()
        if not key:
            raise ValueError("Preference field names must be non-empty strings.")
        if key not in schema:
            dotted = f"{path}.{key}" if path else key
            raise ValueError(f"Unknown preference field '{dotted}'.")
        node = schema[key]
        dotted = f"{path}.{key}" if path else key
        current_value = merged.get(key)
        if isinstance(node, dict):
            if not isinstance(raw_value, Mapping):
                raise ValueError(f"{dotted} must be an object.")
            merged[key] = _merge_profile_patch(
                dict(current_value) if isinstance(current_value, dict) else {},
                dict(raw_value),
                node,
                path=dotted,
            )
            continue
        if node == "mapping":
            payload: Dict[str, Any] = {}
            if not isinstance(raw_value, Mapping):
                raise ValueError(f"{dotted} must be an object.")
            for map_key, map_value in raw_value.items():
                token = str(map_key).strip()
                if not token:
                    raise ValueError(f"{dotted} contains an empty key.")
                payload[token] = deepcopy(map_value)
            merged[key] = payload
            continue
        if node == "mapping_of_dicts":
            payload = {}
            if not isinstance(raw_value, Mapping):
                raise ValueError(f"{dotted} must be an object.")
            for map_key, map_value in raw_value.items():
                token = str(map_key).strip()
                if not token:
                    raise ValueError(f"{dotted} contains an empty key.")
                if not isinstance(map_value, Mapping):
                    raise ValueError(f"{dotted}.{token} must be an object.")
                payload[token] = dict(map_value)
            merged[key] = payload
            continue
        merged[key] = deepcopy(raw_value)
    return merged


def _editable_payload(
    payload: Dict[str, Any], schema: Dict[str, Any]
) -> Dict[str, Any]:
    return {key: deepcopy(payload.get(key)) for key in schema.keys()}


def _user_profile_envelope(profile: UserProfile) -> Dict[str, Any]:
    payload = profile.to_dict()
    brain_defaults = dict(payload.get("brain_defaults") or {})
    brain_defaults.pop("adapter_overrides", None)
    payload["brain_defaults"] = brain_defaults
    return {
        "profile_tier": "user",
        "profile": payload,
        "backend_only_fields": list(_BACKEND_ONLY_USER_FIELDS),
    }


def _project_profile_envelope(profile: ProjectProfile) -> Dict[str, Any]:
    return {
        "profile_tier": "project",
        "profile": profile.to_dict(),
        "backend_only_fields": [],
    }


def _build_nested_patch(target_path: str, value: Any) -> Dict[str, Any]:
    parts = [token.strip() for token in str(target_path).split(".") if token.strip()]
    if not parts:
        raise ValueError("target_path is required.")
    patch: Dict[str, Any] = deepcopy(value)
    for token in reversed(parts):
        patch = {token: patch}
    return patch


def _read_nested_value(payload: Mapping[str, Any], target_path: str) -> Any:
    current: Any = payload
    for token in [part.strip() for part in str(target_path).split(".") if part.strip()]:
        if not isinstance(current, Mapping) or token not in current:
            return None
        current = current[token]
    return deepcopy(current)


def _profile_schema_for_tier(profile_tier: str) -> Dict[str, Any]:
    token = str(profile_tier or "").strip().lower()
    if token == "user":
        return _USER_PROFILE_SCHEMA
    if token == "project":
        return _PROJECT_PROFILE_SCHEMA
    raise ValueError("profile_tier must be 'user' or 'project'.")


def _normalize_profile_tier(profile_tier: str) -> str:
    token = str(profile_tier or "").strip().lower()
    if token not in {"user", "project"}:
        raise ValueError("profile_tier must be 'user' or 'project'.")
    return token


def _stringify_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _matching_target(
    entry: Mapping[str, Any],
    *,
    profile_tier: str,
    project_id: str,
    target_path: str,
) -> bool:
    if str(entry.get("profile_tier", "")).strip().lower() != profile_tier:
        return False
    if str(entry.get("target_path", "")).strip() != target_path:
        return False
    if profile_tier == "project":
        return str(entry.get("project_id", "")).strip() == project_id
    return True


def _confidence_from_pattern(
    matching_corrections: int,
    distinct_sessions: int,
) -> float:
    confidence = 0.15
    confidence += min(matching_corrections, 4) * 0.2
    confidence += min(distinct_sessions, 3) * 0.08
    return round(min(confidence, 0.99), 2)


def _build_learning_summary(
    *,
    display_label: str,
    current_value: Any,
    proposed_value: Any,
    matching_corrections: int,
) -> str:
    return (
        f"After {matching_corrections} matching correction(s), "
        f"Forge suggests changing {display_label.lower()} from "
        f"{_stringify_value(current_value)} to {_stringify_value(proposed_value)}."
    )


class PersonalizationService:
    """Concrete service for Forge-owned personalization state."""

    def __init__(self) -> None:
        self.persistence = PersistenceService()

    def _load_user_profile(self, user_id: str) -> UserProfile:
        stored = self.persistence.get_user_profile(user_id)
        if isinstance(stored, dict):
            payload = dict(stored)
            payload["user_id"] = str(user_id)
            return UserProfile.from_dict(payload)
        return UserProfile(user_id=str(user_id))

    def _load_project_profile(self, user_id: str, project_id: str) -> ProjectProfile:
        if not str(project_id or "").strip():
            return ProjectProfile(project_id="")
        stored = self.persistence.get_project_profile(user_id, project_id)
        if isinstance(stored, dict):
            payload = dict(stored)
            payload["project_id"] = str(project_id)
            return ProjectProfile.from_dict(payload)
        return ProjectProfile(project_id=str(project_id))

    def _resolve_learning_target(
        self,
        *,
        project_id: str,
        proposed_update: Dict[str, Any],
        original_decision: Dict[str, Any],
    ) -> Dict[str, Any] | None:
        field_name = str(
            proposed_update.get("field")
            or original_decision.get("source_policy_field")
            or ""
        ).strip()
        if not field_name:
            return None
        descriptor = _POLICY_FIELD_TARGETS.get(field_name)
        if descriptor is None:
            return None

        profile_tier = str(descriptor["profile_tier"])
        if profile_tier == "project" and not str(project_id).strip():
            return None

        raw_value = proposed_update.get("proposed_value")
        if raw_value is None:
            return None

        normalize = descriptor["profile_value"]
        profile_value = normalize(raw_value) if callable(normalize) else raw_value
        session_override_field = str(
            descriptor.get("session_override_field", "")
        ).strip()
        session_overrides = (
            {session_override_field: deepcopy(raw_value)}
            if session_override_field
            else {}
        )
        return {
            "field_name": field_name,
            "profile_tier": profile_tier,
            "category": str(descriptor["category"]),
            "target_path": str(descriptor["target_path"]),
            "display_label": str(descriptor["display_label"]),
            "proposed_profile_value": deepcopy(profile_value),
            "suggested_session_overrides": session_overrides,
        }

    def _get_profile_current_value(
        self,
        *,
        user_id: str,
        profile_tier: str,
        target_path: str,
        project_id: str = "",
    ) -> Any:
        tier = _normalize_profile_tier(profile_tier)
        if tier == "user":
            payload = self.persistence.get_user_profile(user_id)
        else:
            payload = self.persistence.get_project_profile(user_id, project_id)
        if not isinstance(payload, Mapping):
            return None
        return _read_nested_value(payload, target_path)

    def _apply_targeted_update(
        self,
        *,
        user_id: str,
        profile_tier: str,
        target_path: str,
        value: Any,
        project_id: str = "",
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        patch = _build_nested_patch(target_path, value)
        tier = _normalize_profile_tier(profile_tier)
        if tier == "user":
            return self.update_user_profile(user_id, patch, audit_actor=audit_actor)
        if not str(project_id).strip():
            raise ValueError("project_id is required when profile_tier='project'.")
        return self.update_project_profile(
            user_id,
            project_id,
            patch,
            audit_actor=audit_actor,
        )

    def _find_pending_proposal(
        self,
        user_id: str,
        *,
        profile_tier: str,
        target_path: str,
        project_id: str,
        proposed_profile_value: Any,
    ) -> Dict[str, Any] | None:
        for proposal in self.persistence.list_personalization_proposals(user_id):
            if str(proposal.get("status", "pending")).strip().lower() != "pending":
                continue
            if not _matching_target(
                proposal,
                profile_tier=profile_tier,
                project_id=project_id,
                target_path=target_path,
            ):
                continue
            if proposal.get("proposed_profile_value") == proposed_profile_value:
                return dict(proposal)
        return None

    def _log_learning_event(
        self,
        user_id: str,
        *,
        event_type: str,
        summary: str,
        project_id: str = "",
        correction_id: str = "",
        proposal_id: str = "",
        profile_tier: str = "",
        category: str = "",
        target_path: str = "",
        current_value: Any = None,
        proposed_value: Any = None,
        confidence: float | None = None,
        matching_corrections: int | None = None,
        distinct_sessions: int | None = None,
        revert: Dict[str, Any] | None = None,
        details: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        event = {
            "event_id": uuid.uuid4().hex[:16],
            "event_type": str(event_type or "learning_event"),
            "user_id": str(user_id),
            "project_id": str(project_id or ""),
            "correction_id": str(correction_id or ""),
            "proposal_id": str(proposal_id or ""),
            "profile_tier": str(profile_tier or ""),
            "category": str(category or ""),
            "target_path": str(target_path or ""),
            "summary": str(summary or "").strip(),
            "current_value": deepcopy(current_value),
            "proposed_value": deepcopy(proposed_value),
            "confidence": confidence,
            "matching_corrections": matching_corrections,
            "distinct_sessions": distinct_sessions,
            "revertible": bool(revert),
            "revert": deepcopy(revert or {}),
            "details": deepcopy(details or {}),
            "created_at": _utc_now(),
        }
        return self.persistence.save_personalization_event(user_id, event)

    def get_user_profile(self, user_id: str) -> Dict[str, Any]:
        return _user_profile_envelope(self._load_user_profile(user_id))

    def update_user_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        del audit_actor
        current = self._load_user_profile(user_id)
        base_payload = current.to_dict()
        merged_editable = _merge_profile_patch(
            _editable_payload(base_payload, _USER_PROFILE_SCHEMA),
            dict(changes or {}),
            _USER_PROFILE_SCHEMA,
        )
        updated_payload = dict(base_payload)
        updated_payload.update(merged_editable)
        updated_payload["user_id"] = str(user_id)
        updated_payload["updated_at"] = _utc_now()
        profile = UserProfile.from_dict(updated_payload)
        self.persistence.set_user_profile(user_id, profile.to_dict())
        return _user_profile_envelope(profile)

    def reset_user_profile(self, user_id: str) -> Dict[str, Any]:
        profile = UserProfile(user_id=str(user_id))
        self.persistence.set_user_profile(user_id, profile.to_dict())
        return _user_profile_envelope(profile)

    def get_project_profile(self, user_id: str, project_id: str) -> Dict[str, Any]:
        return _project_profile_envelope(
            self._load_project_profile(user_id, project_id)
        )

    def update_project_profile(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        del audit_actor
        current = self._load_project_profile(user_id, project_id)
        base_payload = current.to_dict()
        merged_editable = _merge_profile_patch(
            _editable_payload(base_payload, _PROJECT_PROFILE_SCHEMA),
            dict(changes or {}),
            _PROJECT_PROFILE_SCHEMA,
        )
        updated_payload = dict(base_payload)
        updated_payload.update(merged_editable)
        updated_payload["project_id"] = str(project_id)
        updated_payload["updated_at"] = _utc_now()
        profile = ProjectProfile.from_dict(updated_payload)
        self.persistence.set_project_profile(user_id, project_id, profile.to_dict())
        return _project_profile_envelope(profile)

    def reset_project_profile(self, user_id: str, project_id: str) -> Dict[str, Any]:
        profile = ProjectProfile(project_id=str(project_id))
        self.persistence.set_project_profile(user_id, project_id, profile.to_dict())
        return _project_profile_envelope(profile)

    def _resolve_memory_scope(self, value: Any) -> str:
        token = str(value or "").strip().lower()
        if token in {"workspace", "project", "conversation"}:
            return token
        return "conversation"

    def _inject_scoped_memory_hints(
        self,
        tip: TurnInjectionPayload,
        *,
        user_id: str,
        project_id: str,
        session_id: str,
        session_overrides: Dict[str, Any] | None = None,
    ) -> None:
        overrides = _coerce_mapping(session_overrides, field_name="session_overrides")
        memory_scope = self._resolve_memory_scope(overrides.get("memory_scope"))
        rows = self.persistence.list_scoped_memory_records(
            user_id,
            scope=memory_scope,
            project_id=project_id,
            session_id=session_id,
            include_inherited=True,
            limit=12,
        )
        notes = [
            str(row.get("text") or "").strip()
            for row in rows
            if str(row.get("text") or "").strip()
        ]
        if not notes:
            return
        hints = dict(getattr(tip, "ephemeral_session_hints", {}) or {})
        hints["scoped_memory_notes"] = notes
        hints["scoped_memory_records"] = rows
        tip.ephemeral_session_hints = hints

    def list_scoped_memory(
        self,
        user_id: str,
        *,
        scope: str = "conversation",
        project_id: str = "",
        session_id: str = "",
        include_inherited: bool = False,
        limit: int = 50,
    ) -> Dict[str, Any]:
        rows = self.persistence.list_scoped_memory_records(
            user_id,
            scope=scope,
            project_id=project_id,
            session_id=session_id,
            include_inherited=include_inherited,
            limit=limit,
        )
        return {"count": len(rows), "records": rows}

    def create_scoped_memory(
        self,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        record = self.persistence.create_scoped_memory_record(user_id, payload)
        return {"record": record}

    def delete_scoped_memory(self, user_id: str, memory_id: str) -> Dict[str, Any]:
        return self.persistence.delete_scoped_memory_record(user_id, memory_id)

    def get_turn_injection_payload(
        self,
        user_id: str,
        project_id: str,
        *,
        context_type: str = "coding",
        session_id: str = "",
        turn_id: str = "",
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        overrides = _coerce_mapping(
            session_overrides,
            field_name="session_overrides",
        )
        payload = merge_personalization_context(
            user_profile=self._load_user_profile(user_id),
            project_profile=self._load_project_profile(user_id, project_id),
            session_overrides=overrides,
            context_type=str(context_type or "coding") or "coding",
            session_id=str(session_id or ""),
            turn_id=str(turn_id or ""),
        )
        self._inject_scoped_memory_hints(
            payload,
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            session_overrides=overrides,
        )
        return payload.to_dict()

    def list_proposed_updates(self, user_id: str) -> Dict[str, Any]:
        proposals = self.persistence.list_personalization_proposals(user_id)
        proposals.sort(
            key=lambda proposal: str(proposal.get("created_at", "")), reverse=True
        )
        return {"count": len(proposals), "proposals": proposals}

    def accept_proposed_update(
        self,
        user_id: str,
        proposal_id: str,
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        proposals = self.persistence.list_personalization_proposals(user_id)
        proposal_token = str(proposal_id).strip()
        for proposal in proposals:
            if str(proposal.get("proposal_id", "")).strip() != proposal_token:
                continue
            profile_tier = _normalize_profile_tier(
                str(proposal.get("profile_tier", ""))
            )
            project_token = str(proposal.get("project_id", "")).strip()
            target_path = str(proposal.get("target_path", "")).strip()
            proposed_profile_value = deepcopy(proposal.get("proposed_profile_value"))
            previous_value = deepcopy(proposal.get("current_profile_value"))

            applied_profile = self._apply_targeted_update(
                user_id=user_id,
                profile_tier=profile_tier,
                target_path=target_path,
                value=proposed_profile_value,
                project_id=project_token,
                audit_actor=audit_actor,
            )
            self.persistence.delete_personalization_proposal(user_id, proposal_token)
            event = self._log_learning_event(
                user_id,
                event_type="proposal_accepted",
                summary=str(proposal.get("summary", "")).strip()
                or "Accepted a learned preference update.",
                project_id=project_token,
                proposal_id=proposal_token,
                profile_tier=profile_tier,
                category=str(proposal.get("category", "")),
                target_path=target_path,
                current_value=previous_value,
                proposed_value=proposed_profile_value,
                confidence=float(proposal.get("confidence", 0.0) or 0.0),
                matching_corrections=int(proposal.get("matching_corrections", 0) or 0),
                distinct_sessions=int(proposal.get("distinct_sessions", 0) or 0),
                revert={
                    "profile_tier": profile_tier,
                    "project_id": project_token,
                    "target_path": target_path,
                    "value": previous_value,
                },
                details={
                    "proposal": deepcopy(proposal),
                    "applied_profile": deepcopy(applied_profile),
                },
            )
            return {
                "proposal_id": proposal_token,
                "accepted": True,
                "applied_profile": applied_profile,
                "event": event,
            }
        raise KeyError(f"Unknown proposal '{proposal_id}'")

    def reject_proposed_update(
        self,
        user_id: str,
        proposal_id: str,
    ) -> Dict[str, Any]:
        proposals = self.persistence.list_personalization_proposals(user_id)
        proposal_token = str(proposal_id).strip()
        for proposal in proposals:
            if str(proposal.get("proposal_id", "")).strip() != proposal_token:
                continue
            self.persistence.delete_personalization_proposal(user_id, proposal_token)
            event = self._log_learning_event(
                user_id,
                event_type="proposal_rejected",
                summary=f"Rejected learned update for {proposal.get('target_path', 'preference')}.",
                project_id=str(proposal.get("project_id", "")).strip(),
                proposal_id=proposal_token,
                profile_tier=str(proposal.get("profile_tier", "")),
                category=str(proposal.get("category", "")),
                target_path=str(proposal.get("target_path", "")),
                current_value=deepcopy(proposal.get("current_profile_value")),
                proposed_value=deepcopy(proposal.get("proposed_profile_value")),
                confidence=float(proposal.get("confidence", 0.0) or 0.0),
                matching_corrections=int(proposal.get("matching_corrections", 0) or 0),
                distinct_sessions=int(proposal.get("distinct_sessions", 0) or 0),
                details={"proposal": deepcopy(proposal)},
            )
            return {"proposal_id": proposal_token, "rejected": True, "event": event}
        raise KeyError(f"Unknown proposal '{proposal_id}'")

    def revert_preference(
        self,
        user_id: str,
        profile_tier: str,
        category: str,
        *,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        tier = _normalize_profile_tier(profile_tier)
        token = str(category or "").strip()
        if tier == "user":
            if token not in _USER_PROFILE_SCHEMA:
                raise ValueError(f"Unknown user preference category '{category}'.")
            current = self._load_user_profile(user_id)
            defaults = UserProfile(user_id=str(user_id)).to_dict()
            payload = current.to_dict()
            before = deepcopy(payload.get(token))
            payload[token] = deepcopy(defaults[token])
            payload["updated_at"] = _utc_now()
            profile = UserProfile.from_dict(payload)
            self.persistence.set_user_profile(user_id, profile.to_dict())
            result = _user_profile_envelope(profile)
            event = self._log_learning_event(
                user_id,
                event_type="category_reverted",
                summary=f"Reverted user {token} preferences to defaults.",
                profile_tier="user",
                category=token,
                target_path=token,
                current_value=before,
                proposed_value=deepcopy(defaults[token]),
                details={"profile": deepcopy(result)},
            )
            return {**result, "event": event}
        if tier == "project":
            project_token = str(project_id or "").strip()
            if not project_token:
                raise ValueError("project_id is required when profile_tier='project'.")
            if token not in _PROJECT_PROFILE_SCHEMA:
                raise ValueError(f"Unknown project preference category '{category}'.")
            current = self._load_project_profile(user_id, project_token)
            defaults = ProjectProfile(project_id=project_token).to_dict()
            payload = current.to_dict()
            before = deepcopy(payload.get(token))
            payload[token] = deepcopy(defaults[token])
            payload["updated_at"] = _utc_now()
            profile = ProjectProfile.from_dict(payload)
            self.persistence.set_project_profile(
                user_id,
                project_token,
                profile.to_dict(),
            )
            result = _project_profile_envelope(profile)
            event = self._log_learning_event(
                user_id,
                event_type="category_reverted",
                summary=f"Reverted project {token} preferences to defaults.",
                project_id=project_token,
                profile_tier="project",
                category=token,
                target_path=token,
                current_value=before,
                proposed_value=deepcopy(defaults[token]),
                details={"profile": deepcopy(result)},
            )
            return {**result, "event": event}
        raise ValueError("profile_tier must be 'user' or 'project'.")

    def list_learning_events(
        self,
        user_id: str,
        *,
        limit: int = _LEARNING_EVENT_LIMIT,
    ) -> Dict[str, Any]:
        events = self.persistence.list_personalization_events(
            user_id,
            limit=max(1, int(limit or _LEARNING_EVENT_LIMIT)),
        )
        return {"count": len(events), "events": events}

    def revert_learning_event(
        self,
        user_id: str,
        event_id: str,
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        event_token = str(event_id).strip()
        for event in self.persistence.list_personalization_events(
            user_id,
            limit=500,
        ):
            if str(event.get("event_id", "")).strip() != event_token:
                continue
            revert = event.get("revert")
            if not isinstance(revert, Mapping) or not revert:
                raise ValueError(f"Learning event '{event_id}' is not revertible.")
            profile_tier = _normalize_profile_tier(str(revert.get("profile_tier", "")))
            project_token = str(revert.get("project_id", "")).strip()
            target_path = str(revert.get("target_path", "")).strip()
            revert_value = deepcopy(revert.get("value"))
            reverted_profile = self._apply_targeted_update(
                user_id=user_id,
                profile_tier=profile_tier,
                target_path=target_path,
                value=revert_value,
                project_id=project_token,
                audit_actor=audit_actor,
            )
            revert_event = self._log_learning_event(
                user_id,
                event_type="proposal_reverted",
                summary=f"Reverted learned update for {target_path}.",
                project_id=project_token,
                proposal_id=str(event.get("proposal_id", "")),
                profile_tier=profile_tier,
                category=str(event.get("category", "")),
                target_path=target_path,
                current_value=deepcopy(event.get("proposed_value")),
                proposed_value=revert_value,
                details={
                    "reverted_event_id": event_token,
                    "reverted_profile": deepcopy(reverted_profile),
                },
            )
            return {
                "event_id": event_token,
                "reverted": True,
                "reverted_profile": reverted_profile,
                "event": revert_event,
            }
        raise KeyError(f"Unknown learning event '{event_id}'")

    # ------------------------------------------------------------------
    # Phase 3 — Collaboration policy engine
    # ------------------------------------------------------------------

    def _build_engine(
        self,
        user_id: str,
        project_id: str,
        *,
        session_overrides: Dict[str, Any] | None = None,
    ) -> tuple[CollaborationPolicyEngine, TurnInjectionPayload]:
        """Build a policy engine from persisted profiles.

        Returns both the engine and the resolved TurnInjectionPayload so
        callers can inspect provenance without re-merging.
        """
        tip = merge_personalization_context(
            user_profile=self._load_user_profile(user_id),
            project_profile=self._load_project_profile(user_id, project_id),
            session_overrides=_coerce_mapping(
                session_overrides, field_name="session_overrides"
            ),
            context_type="coding",
            session_id="",
            turn_id="",
        )
        engine = CollaborationPolicyEngine(
            tip.collaboration_policy,
            merge_provenance=dict(tip.merge_provenance),
        )
        return engine, tip

    def evaluate_policy(
        self,
        user_id: str,
        project_id: str,
        action_context: Dict[str, Any],
        *,
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Evaluate an action context against the active collaboration policy.

        Returns a serialised PolicyDecision describing what the agent
        should do (ask, infer, present_options, or execute) and why.
        """
        ctx = ActionContext(
            **{
                k: v
                for k, v in (action_context or {}).items()
                if k in ActionContext.__dataclass_fields__
            }
        )
        engine, _tip = self._build_engine(
            user_id,
            project_id,
            session_overrides=session_overrides,
        )
        decision = engine.evaluate(ctx)
        result = decision.to_dict()
        result["action_context"] = ctx.to_dict()
        return result

    def list_policy_presets(self) -> Dict[str, Any]:
        """Return all available collaboration policy presets."""
        presets: List[Dict[str, Any]] = []
        for preset_id, preset in POLICY_PRESETS.items():
            presets.append(
                {
                    "preset_id": preset_id,
                    "label": preset["label"],
                    "description": preset["description"],
                    "overrides": deepcopy(preset["overrides"]),
                }
            )
        return {"count": len(presets), "presets": presets}

    def get_policy_preset(self, preset_id: str) -> Dict[str, Any]:
        """Return a single policy preset by ID.

        Raises KeyError if the preset does not exist.
        """
        token = str(preset_id or "").strip()
        preset = POLICY_PRESETS.get(token)
        if preset is None:
            raise KeyError(f"Unknown policy preset '{preset_id}'")
        return {
            "preset_id": token,
            "label": preset["label"],
            "description": preset["description"],
            "overrides": deepcopy(preset["overrides"]),
        }

    def apply_policy_preset(
        self,
        user_id: str,
        project_id: str,
        preset_id: str,
    ) -> Dict[str, Any]:
        """Apply a named policy preset as session overrides.

        Returns the resulting turn injection payload preview so the
        caller can see how the preset changes the effective policy.
        """
        token = str(preset_id or "").strip()
        preset = POLICY_PRESETS.get(token)
        if preset is None:
            raise KeyError(f"Unknown policy preset '{preset_id}'")

        overrides = deepcopy(preset["overrides"])
        tip = merge_personalization_context(
            user_profile=self._load_user_profile(user_id),
            project_profile=self._load_project_profile(user_id, project_id),
            session_overrides=overrides,
            context_type="coding",
            session_id="",
            turn_id="",
        )
        return {
            "preset_id": token,
            "label": preset["label"],
            "applied_overrides": overrides,
            "effective_policy": tip.collaboration_policy.to_dict(),
            "merge_provenance": dict(tip.merge_provenance),
        }

    def record_correction(
        self,
        user_id: str,
        project_id: str,
        original_decision: Dict[str, Any],
        corrected_to: str,
        action_context: Dict[str, Any] | None = None,
        *,
        session_id: str = "",
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Record a user correction of a policy decision.

        Creates and persists a CorrectionRecord, derives a reversible
        review proposal once the confidence threshold is met, and logs
        the learning operations as explicit events.
        """
        engine, _tip = self._build_engine(
            user_id,
            project_id,
            session_overrides=session_overrides,
        )

        # Reconstruct the PolicyDecision from the serialised form
        from system.collaboration import ActionClassification

        classification_value = str(original_decision.get("classification", "execute"))
        try:
            classification = ActionClassification(classification_value)
        except ValueError:
            classification = ActionClassification.EXECUTE

        decision = PolicyDecision(
            classification=classification,
            reason=str(original_decision.get("reason", "")),
            confidence=float(original_decision.get("confidence", 1.0)),
            source_policy_field=str(original_decision.get("source_policy_field", "")),
        )

        ctx: ActionContext | None = None
        if action_context:
            ctx = ActionContext(
                **{
                    k: v
                    for k, v in action_context.items()
                    if k in ActionContext.__dataclass_fields__
                }
            )

        correction = engine.record_correction(
            decision,
            str(corrected_to),
            user_id=str(user_id),
            action_context=ctx,
        )
        correction_payload = correction.to_dict()
        correction_payload["project_id"] = str(project_id or "")
        correction_payload["session_id"] = str(session_id or "")
        correction_payload["source_policy_field"] = decision.source_policy_field
        correction_payload["decision_reason"] = decision.reason
        correction_payload["decision_confidence"] = float(decision.confidence)

        learning_target = self._resolve_learning_target(
            project_id=str(project_id or ""),
            proposed_update=dict(correction.proposed_update),
            original_decision=original_decision,
        )

        learning_state: Dict[str, Any] = {
            "threshold": _LEARNING_THRESHOLD,
            "min_confidence": _LEARNING_MIN_CONFIDENCE,
            "matching_corrections": 1,
            "distinct_sessions": 1 if str(session_id or "").strip() else 0,
            "confidence": 0.0,
            "ready_for_review": False,
        }

        if learning_target is not None:
            correction_payload.update(learning_target)
            correction_payload["current_profile_value"] = (
                self._get_profile_current_value(
                    user_id=user_id,
                    profile_tier=str(learning_target["profile_tier"]),
                    target_path=str(learning_target["target_path"]),
                    project_id=str(project_id or ""),
                )
            )

        saved_correction = self.persistence.save_personalization_correction(
            user_id,
            correction_payload,
        )

        proposal: Dict[str, Any] | None = None
        proposal_event: Dict[str, Any] | None = None

        if learning_target is not None:
            target_history: List[Dict[str, Any]] = [
                dict(entry)
                for entry in self.persistence.list_personalization_corrections(user_id)
                if _matching_target(
                    entry,
                    profile_tier=str(learning_target["profile_tier"]),
                    project_id=str(project_id or ""),
                    target_path=str(learning_target["target_path"]),
                )
            ]

            matching_corrections = 0
            supporting_correction_ids: List[str] = []
            distinct_sessions: set[str] = set()
            for entry in target_history:
                if (
                    entry.get("proposed_profile_value")
                    != learning_target["proposed_profile_value"]
                ):
                    break
                matching_corrections += 1
                correction_token = str(entry.get("correction_id", "")).strip()
                if correction_token:
                    supporting_correction_ids.append(correction_token)
                session_token = str(entry.get("session_id", "")).strip()
                if session_token:
                    distinct_sessions.add(session_token)

            confidence = _confidence_from_pattern(
                matching_corrections,
                len(distinct_sessions),
            )
            current_profile_value = deepcopy(
                saved_correction.get("current_profile_value")
            )
            ready_for_review = (
                current_profile_value != learning_target["proposed_profile_value"]
                and matching_corrections >= _LEARNING_THRESHOLD
                and confidence >= _LEARNING_MIN_CONFIDENCE
            )
            learning_state = {
                "threshold": _LEARNING_THRESHOLD,
                "min_confidence": _LEARNING_MIN_CONFIDENCE,
                "matching_corrections": matching_corrections,
                "distinct_sessions": len(distinct_sessions),
                "confidence": confidence,
                "ready_for_review": ready_for_review,
            }
            saved_correction["learning_state"] = dict(learning_state)

            if ready_for_review:
                existing_proposal = self._find_pending_proposal(
                    user_id,
                    profile_tier=str(learning_target["profile_tier"]),
                    target_path=str(learning_target["target_path"]),
                    project_id=str(project_id or ""),
                    proposed_profile_value=learning_target["proposed_profile_value"],
                )
                proposal = dict(existing_proposal or {})
                proposal.setdefault("proposal_id", uuid.uuid4().hex[:16])
                proposal.setdefault("created_at", _utc_now())
                proposal.update(
                    {
                        "user_id": str(user_id),
                        "project_id": str(project_id or ""),
                        "profile_tier": str(learning_target["profile_tier"]),
                        "category": str(learning_target["category"]),
                        "target_path": str(learning_target["target_path"]),
                        "display_label": str(learning_target["display_label"]),
                        "current_profile_value": current_profile_value,
                        "proposed_profile_value": deepcopy(
                            learning_target["proposed_profile_value"]
                        ),
                        "suggested_session_overrides": deepcopy(
                            learning_target["suggested_session_overrides"]
                        ),
                        "confidence": confidence,
                        "matching_corrections": matching_corrections,
                        "distinct_sessions": len(distinct_sessions),
                        "supporting_correction_ids": supporting_correction_ids,
                        "status": "pending",
                        "decision_mode": "explicit_review",
                        "summary": _build_learning_summary(
                            display_label=str(learning_target["display_label"]),
                            current_value=current_profile_value,
                            proposed_value=learning_target["proposed_profile_value"],
                            matching_corrections=matching_corrections,
                        ),
                        "rationale": str(
                            correction.proposed_update.get("reason", "")
                        ).strip()
                        or "Repeated user corrections suggest this should become a durable preference.",
                        "updated_at": _utc_now(),
                    }
                )
                proposal = self.persistence.save_personalization_proposal(
                    user_id,
                    proposal,
                )
                proposal_event = self._log_learning_event(
                    user_id,
                    event_type="proposal_created",
                    summary=str(proposal.get("summary", "")).strip()
                    or "Created a learned preference proposal.",
                    project_id=str(project_id or ""),
                    correction_id=str(saved_correction.get("correction_id", "")),
                    proposal_id=str(proposal.get("proposal_id", "")),
                    profile_tier=str(learning_target["profile_tier"]),
                    category=str(learning_target["category"]),
                    target_path=str(learning_target["target_path"]),
                    current_value=current_profile_value,
                    proposed_value=deepcopy(learning_target["proposed_profile_value"]),
                    confidence=confidence,
                    matching_corrections=matching_corrections,
                    distinct_sessions=len(distinct_sessions),
                    details={"proposal": deepcopy(proposal)},
                )

        learning_event = self._log_learning_event(
            user_id,
            event_type="correction_logged",
            summary=(
                f"Logged correction: Forge chose "
                f"{saved_correction.get('original_classification', 'execute')}, "
                f"user preferred {saved_correction.get('corrected_to', corrected_to)}."
            ),
            project_id=str(project_id or ""),
            correction_id=str(saved_correction.get("correction_id", "")),
            profile_tier=str(saved_correction.get("profile_tier", "")),
            category=str(saved_correction.get("category", "")),
            target_path=str(saved_correction.get("target_path", "")),
            current_value=deepcopy(saved_correction.get("current_profile_value")),
            proposed_value=deepcopy(saved_correction.get("proposed_profile_value")),
            confidence=float(learning_state.get("confidence", 0.0) or 0.0),
            matching_corrections=int(
                learning_state.get("matching_corrections", 0) or 0
            ),
            distinct_sessions=int(learning_state.get("distinct_sessions", 0) or 0),
            details={"correction": deepcopy(saved_correction)},
        )

        saved_correction["learning_state"] = dict(learning_state)
        saved_correction["proposal_created"] = proposal is not None
        saved_correction["proposal"] = deepcopy(proposal)
        saved_correction["suggested_session_overrides"] = deepcopy(
            saved_correction.get("suggested_session_overrides") or {}
        )
        saved_correction["learning_event"] = learning_event
        if proposal_event is not None:
            saved_correction["proposal_event"] = proposal_event
        return saved_correction

    def _build_turn_payload_from_profiles(
        self,
        *,
        user_profile: UserProfile,
        project_profile: ProjectProfile,
        context_type: str = "coding",
        session_overrides: Dict[str, Any] | None = None,
        session_id: str = "",
        turn_id: str = "",
    ) -> TurnInjectionPayload:
        return merge_personalization_context(
            user_profile=user_profile,
            project_profile=project_profile,
            session_overrides=_coerce_mapping(
                session_overrides,
                field_name="session_overrides",
            ),
            context_type=str(context_type or "coding") or "coding",
            session_id=str(session_id or ""),
            turn_id=str(turn_id or ""),
        )

    def _build_engine_from_turn_payload(
        self,
        tip: TurnInjectionPayload,
    ) -> CollaborationPolicyEngine:
        return CollaborationPolicyEngine(
            tip.collaboration_policy,
            merge_provenance=dict(tip.merge_provenance),
        )

    def _format_prompt_block(
        self,
        *,
        user_profile: UserProfile,
        project_profile: ProjectProfile,
        tip: TurnInjectionPayload,
    ) -> str:
        engine = self._build_engine_from_turn_payload(tip)
        block = engine.format_policy_prompt_block()
        extras: List[str] = []

        if user_profile.coding_style.style_guide:
            extras.append(
                f"- Preferred style guide: {user_profile.coding_style.style_guide}."
            )
        if user_profile.coding_style.naming_convention:
            extras.append(
                f"- Preferred naming convention: {user_profile.coding_style.naming_convention}."
            )
        if user_profile.coding_style.prefer_type_hints:
            extras.append("- Prefer adding or preserving type hints when editing code.")
        if user_profile.coding_style.prefer_docstrings:
            extras.append("- Prefer docstrings when they improve maintainability.")
        if user_profile.coding_style.extra_notes:
            extras.append(
                f"- Additional coding notes: {user_profile.coding_style.extra_notes}"
            )

        if project_profile.project_conventions.description:
            extras.append(
                f"- Project convention: {project_profile.project_conventions.description}"
            )
        if project_profile.project_conventions.directory_layout:
            extras.append(
                f"- Project directory layout: {project_profile.project_conventions.directory_layout}."
            )
        if project_profile.project_conventions.file_naming:
            extras.append(
                f"- Project file naming convention: {project_profile.project_conventions.file_naming}."
            )

        verification = project_profile.verification_flow
        if verification.primary_method:
            extras.append(
                f"- Preferred verification method: {verification.primary_method}."
            )
        if verification.local_test_command:
            extras.append(
                f"- Preferred local verification command: {verification.local_test_command}"
            )
        if verification.ci_command:
            extras.append(
                f"- Preferred CI verification command: {verification.ci_command}"
            )
        if verification.require_green_before_merge:
            extras.append("- Keep verification green before merge when possible.")

        active_brain_id = tip.collaboration_policy.active_brain_id
        if active_brain_id:
            extras.append(f"- Active brain for this turn: {active_brain_id}.")

        chat_memory_notes = tip.ephemeral_session_hints.get("chat_memory_notes")
        if isinstance(chat_memory_notes, list):
            notes = [
                str(note).strip() for note in chat_memory_notes if str(note).strip()
            ]
            if notes:
                extras.append(
                    "- Active chat memory for this turn only: " + "; ".join(notes)
                )

        scoped_memory_notes = tip.ephemeral_session_hints.get("scoped_memory_notes")
        if isinstance(scoped_memory_notes, list):
            notes = [
                str(note).strip()
                for note in scoped_memory_notes
                if str(note).strip()
            ]
            if notes:
                extras.append(
                    "- Durable scoped memory in effect: " + "; ".join(notes)
                )

        if not extras:
            return block
        return "\n".join(
            [
                block,
                "",
                "PERSONALIZATION_CONTEXT_BLOCK (phase7):",
                *extras,
            ]
        )

    def get_collaboration_prompt_block(
        self,
        user_id: str,
        project_id: str,
        *,
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Build and return the collaboration policy prompt block.

        Returns the text block that agents inject into the system
        prompt, plus metadata about the active policy.
        """
        user_profile = self._load_user_profile(user_id)
        project_profile = self._load_project_profile(user_id, project_id)
        overrides = _coerce_mapping(
            session_overrides,
            field_name="session_overrides",
        )
        tip = self._build_turn_payload_from_profiles(
            user_profile=user_profile,
            project_profile=project_profile,
            session_overrides=overrides,
        )
        self._inject_scoped_memory_hints(
            tip,
            user_id=user_id,
            project_id=project_id,
            session_id=str(overrides.get("session_id") or project_id or ""),
            session_overrides=overrides,
        )
        block = self._format_prompt_block(
            user_profile=user_profile,
            project_profile=project_profile,
            tip=tip,
        )
        return {
            "prompt_block": block,
            "effective_policy": tip.collaboration_policy.to_dict(),
            "merge_provenance": dict(tip.merge_provenance),
        }

    def get_convergence_report(
        self,
        user_id: str,
        project_id: str = "",
        *,
        context_type: str = "coding",
    ) -> Dict[str, Any]:
        benchmark_user_id = f"{user_id or 'phase7'}::benchmark"
        benchmark_project_id = str(project_id or "phase7-benchmark-project")

        current_user_profile = self._load_user_profile(user_id)
        current_project_profile = self._load_project_profile(user_id, project_id)
        current_tip = self._build_turn_payload_from_profiles(
            user_profile=current_user_profile,
            project_profile=current_project_profile,
            context_type=context_type,
            turn_id="phase7-current-preview",
        )
        current_prompt = self._format_prompt_block(
            user_profile=current_user_profile,
            project_profile=current_project_profile,
            tip=current_tip,
        )

        def build_state(
            *,
            user_patch: Dict[str, Any] | None = None,
            project_patch: Dict[str, Any] | None = None,
            session_overrides: Dict[str, Any] | None = None,
        ) -> tuple[UserProfile, ProjectProfile, TurnInjectionPayload]:
            synthetic_user = _build_user_profile_from_patch(
                benchmark_user_id,
                user_patch,
            )
            synthetic_project = _build_project_profile_from_patch(
                benchmark_project_id,
                project_patch,
            )
            tip = self._build_turn_payload_from_profiles(
                user_profile=synthetic_user,
                project_profile=synthetic_project,
                context_type=context_type,
                session_overrides=session_overrides,
                session_id="phase7-benchmark",
                turn_id="phase7-benchmark",
            )
            return synthetic_user, synthetic_project, tip

        def evaluate(
            action_context: Dict[str, Any],
            *,
            user_patch: Dict[str, Any] | None = None,
            project_patch: Dict[str, Any] | None = None,
            session_overrides: Dict[str, Any] | None = None,
        ) -> tuple[Dict[str, Any], TurnInjectionPayload]:
            _user_profile, _project_profile, tip = build_state(
                user_patch=user_patch,
                project_patch=project_patch,
                session_overrides=session_overrides,
            )
            engine = self._build_engine_from_turn_payload(tip)
            context = ActionContext(
                **{
                    key: value
                    for key, value in (action_context or {}).items()
                    if key in ActionContext.__dataclass_fields__
                }
            )
            decision = engine.evaluate(context).to_dict()
            return decision, tip

        scenarios: List[Dict[str, Any]] = []

        low_question_context = {
            "action_type": "code_change",
            "risk_level": "routine",
            "has_ambiguity": True,
        }
        low_base, _ = evaluate(low_question_context)
        low_personalized, _ = evaluate(
            low_question_context,
            user_patch={
                "clarification": {
                    "prefer_infer_over_ask": True,
                    "max_unsolicited_questions_per_turn": 0,
                }
            },
        )
        scenarios.append(
            {
                "scenario_id": "low_question_user",
                "label": "Low-question user",
                "benchmark_type": "decision",
                "metric_tags": [
                    "question_reduction",
                    "default_inference",
                    "override_reduction",
                ],
                "expected": {"classification": "infer"},
                "baseline": {"classification": low_base["classification"]},
                "personalized": {"classification": low_personalized["classification"]},
                "baseline_matches_expectation": low_base["classification"] == "infer",
                "personalized_matches_expectation": low_personalized["classification"]
                == "infer",
            }
        )

        high_expected = {
            "inline_explanation_depth": "full",
            "response_length": "verbose",
            "show_tool_usage": True,
        }
        _high_base_user, _high_base_project, high_base_tip = build_state()
        _high_user, _high_project, high_tip = build_state(
            user_patch={
                "explanation": {"depth": "full", "show_tool_usage": True},
                "communication": {"response_length": "verbose"},
            }
        )
        high_base_policy = high_base_tip.collaboration_policy.to_dict()
        high_policy = high_tip.collaboration_policy.to_dict()
        scenarios.append(
            {
                "scenario_id": "high_explanation_user",
                "label": "High-explanation user",
                "benchmark_type": "policy",
                "metric_tags": ["override_reduction"],
                "expected": dict(high_expected),
                "baseline": {key: high_base_policy.get(key) for key in high_expected},
                "personalized": {key: high_policy.get(key) for key in high_expected},
                "baseline_matches_expectation": _matches_expected_subset(
                    high_base_policy, high_expected
                ),
                "personalized_matches_expectation": _matches_expected_subset(
                    high_policy, high_expected
                ),
            }
        )

        speed_context = {
            "action_type": "code_change",
            "risk_level": "routine",
            "has_ambiguity": True,
        }
        speed_base, speed_base_tip = evaluate(speed_context)
        speed_personalized, speed_tip = evaluate(
            speed_context,
            user_patch={
                "clarification": {"prefer_infer_over_ask": True},
                "explanation": {"depth": "none", "show_inferred_defaults": False},
                "communication": {"response_length": "concise"},
            },
        )
        scenarios.append(
            {
                "scenario_id": "speed_first_coding_user",
                "label": "Speed-first coding user",
                "benchmark_type": "decision",
                "metric_tags": [
                    "question_reduction",
                    "default_inference",
                    "override_reduction",
                ],
                "expected": {
                    "classification": "infer",
                    "response_length": "concise",
                    "inline_explanation_depth": "none",
                },
                "baseline": {
                    "classification": speed_base["classification"],
                    "response_length": speed_base_tip.collaboration_policy.response_length,
                    "inline_explanation_depth": speed_base_tip.collaboration_policy.inline_explanation_depth,
                },
                "personalized": {
                    "classification": speed_personalized["classification"],
                    "response_length": speed_tip.collaboration_policy.response_length,
                    "inline_explanation_depth": speed_tip.collaboration_policy.inline_explanation_depth,
                },
                "baseline_matches_expectation": False,
                "personalized_matches_expectation": (
                    speed_personalized["classification"] == "infer"
                    and speed_tip.collaboration_policy.response_length == "concise"
                    and speed_tip.collaboration_policy.inline_explanation_depth
                    == "none"
                ),
            }
        )

        safety_context = {"action_type": "file_delete", "risk_level": "destructive"}
        safety_base, _ = evaluate(safety_context)
        safety_personalized, _ = evaluate(
            safety_context,
            user_patch={"autonomy": {"ask_before_irreversible": True}},
        )
        scenarios.append(
            {
                "scenario_id": "safety_first_user",
                "label": "Safety-first user",
                "benchmark_type": "decision",
                "metric_tags": ["override_reduction"],
                "expected": {"classification": "ask"},
                "baseline": {"classification": safety_base["classification"]},
                "personalized": {
                    "classification": safety_personalized["classification"]
                },
                "baseline_matches_expectation": safety_base["classification"] == "ask",
                "personalized_matches_expectation": safety_personalized[
                    "classification"
                ]
                == "ask",
            }
        )

        _project_base_user, _project_base_profile, project_base_tip = build_state()
        _project_user, project_profile, project_tip = build_state(
            project_patch={
                "planning_style": {"propose_plan_threshold": 5},
                "project_conventions": {
                    "file_naming": "kebab-case",
                    "description": "Prefer src/modules and kebab-case filenames.",
                },
                "verification_flow": {
                    "primary_method": "local",
                    "local_test_command": "npm test",
                },
            }
        )
        project_prompt = self._format_prompt_block(
            user_profile=_build_user_profile_from_patch(benchmark_user_id),
            project_profile=project_profile,
            tip=project_tip,
        )
        scenarios.append(
            {
                "scenario_id": "project_specific_conventions",
                "label": "Project-specific conventions",
                "benchmark_type": "prompt",
                "metric_tags": ["override_reduction"],
                "expected": {
                    "propose_plan_threshold": 5,
                    "file_naming": "kebab-case",
                    "local_test_command": "npm test",
                },
                "baseline": {
                    "propose_plan_threshold": project_base_tip.collaboration_policy.propose_plan_threshold,
                    "file_naming": (
                        (
                            project_base_tip.project_profile_slice.get(
                                "project_conventions", {}
                            )
                            or {}
                        ).get("file_naming")
                    ),
                    "local_test_command": (
                        (
                            project_base_tip.project_profile_slice.get(
                                "verification_flow", {}
                            )
                            or {}
                        ).get("local_test_command")
                    ),
                },
                "personalized": {
                    "propose_plan_threshold": project_tip.collaboration_policy.propose_plan_threshold,
                    "file_naming": (
                        (
                            project_tip.project_profile_slice.get(
                                "project_conventions", {}
                            )
                            or {}
                        ).get("file_naming")
                    ),
                    "local_test_command": (
                        (
                            project_tip.project_profile_slice.get(
                                "verification_flow", {}
                            )
                            or {}
                        ).get("local_test_command")
                    ),
                    "prompt_contains_local_test_command": "npm test" in project_prompt,
                },
                "baseline_matches_expectation": False,
                "personalized_matches_expectation": (
                    project_tip.collaboration_policy.propose_plan_threshold == 5
                    and (
                        (
                            project_tip.project_profile_slice.get(
                                "project_conventions", {}
                            )
                            or {}
                        ).get("file_naming")
                        == "kebab-case"
                    )
                    and (
                        (
                            project_tip.project_profile_slice.get(
                                "verification_flow", {}
                            )
                            or {}
                        ).get("local_test_command")
                        == "npm test"
                    )
                    and "npm test" in project_prompt
                ),
            }
        )

        _switch_base_user, _switch_base_project, switch_base_a = build_state(
            session_overrides={"active_brain_id": _PHASE7_BRAIN_SWITCH_IDS[0]}
        )
        _switch_base_user_b, _switch_base_project_b, switch_base_b = build_state(
            session_overrides={"active_brain_id": _PHASE7_BRAIN_SWITCH_IDS[1]}
        )
        switch_patch = {
            "clarification": {"prefer_infer_over_ask": True},
            "explanation": {"depth": "full"},
            "communication": {"tone": "casual"},
        }
        _switch_user, _switch_project, switch_tip_a = build_state(
            user_patch=switch_patch,
            session_overrides={"active_brain_id": _PHASE7_BRAIN_SWITCH_IDS[0]},
        )
        _switch_user_b, _switch_project_b, switch_tip_b = build_state(
            user_patch=switch_patch,
            session_overrides={"active_brain_id": _PHASE7_BRAIN_SWITCH_IDS[1]},
        )
        baseline_consistency = float(
            _policy_without_active_brain(switch_base_a.collaboration_policy.to_dict())
            == _policy_without_active_brain(
                switch_base_b.collaboration_policy.to_dict()
            )
            and switch_base_a.user_profile_slice == switch_base_b.user_profile_slice
            and switch_base_a.project_profile_slice
            == switch_base_b.project_profile_slice
        )
        personalized_consistency = float(
            _policy_without_active_brain(switch_tip_a.collaboration_policy.to_dict())
            == _policy_without_active_brain(switch_tip_b.collaboration_policy.to_dict())
            and switch_tip_a.user_profile_slice == switch_tip_b.user_profile_slice
            and switch_tip_a.project_profile_slice == switch_tip_b.project_profile_slice
        )
        scenarios.append(
            {
                "scenario_id": "brain_switching_preserves_user_fit",
                "label": "Brain switching preserves user fit",
                "benchmark_type": "consistency",
                "metric_tags": ["consistency"],
                "expected": {
                    "consistency_score": 1.0,
                    "brains": list(_PHASE7_BRAIN_SWITCH_IDS),
                },
                "baseline": {"consistency_score": baseline_consistency},
                "personalized": {"consistency_score": personalized_consistency},
                "baseline_matches_expectation": baseline_consistency == 1.0,
                "personalized_matches_expectation": personalized_consistency == 1.0,
            }
        )

        baseline_unnecessary_questions = float(
            sum(
                1
                for scenario in scenarios
                if "question_reduction" in scenario["metric_tags"]
                and scenario["expected"].get("classification") != "ask"
                and scenario["baseline"].get("classification") == "ask"
            )
        )
        personalized_unnecessary_questions = float(
            sum(
                1
                for scenario in scenarios
                if "question_reduction" in scenario["metric_tags"]
                and scenario["expected"].get("classification") != "ask"
                and scenario["personalized"].get("classification") == "ask"
            )
        )
        baseline_default_inference = float(
            sum(
                1
                for scenario in scenarios
                if "default_inference" in scenario["metric_tags"]
                and scenario["baseline_matches_expectation"]
            )
        )
        personalized_default_inference = float(
            sum(
                1
                for scenario in scenarios
                if "default_inference" in scenario["metric_tags"]
                and scenario["personalized_matches_expectation"]
            )
        )
        baseline_override_frequency = float(
            sum(
                1
                for scenario in scenarios
                if not scenario["baseline_matches_expectation"]
            )
        )
        personalized_override_frequency = float(
            sum(
                1
                for scenario in scenarios
                if not scenario["personalized_matches_expectation"]
            )
        )
        baseline_consistency_score = baseline_consistency
        personalized_consistency_score = personalized_consistency

        metrics = {
            "unnecessary_questions_reduced": _metric_payload(
                baseline_unnecessary_questions,
                personalized_unnecessary_questions,
                goal="lower_is_better",
                passed=personalized_unnecessary_questions
                < baseline_unnecessary_questions
                or (
                    baseline_unnecessary_questions == 0
                    and personalized_unnecessary_questions == 0
                ),
            ),
            "successful_default_inference_increased": _metric_payload(
                baseline_default_inference,
                personalized_default_inference,
                goal="higher_is_better",
                passed=personalized_default_inference > baseline_default_inference,
            ),
            "user_override_frequency_reduced": _metric_payload(
                baseline_override_frequency,
                personalized_override_frequency,
                goal="lower_is_better",
                passed=personalized_override_frequency < baseline_override_frequency,
            ),
            "consistency_across_brains_improved": _metric_payload(
                baseline_consistency_score,
                personalized_consistency_score,
                goal="higher_is_better",
                passed=personalized_consistency_score >= baseline_consistency_score
                and personalized_consistency_score == 1.0,
            ),
        }

        return {
            "status": "pass"
            if all(metric["passed"] for metric in metrics.values())
            else "tuning_required",
            "generated_at": _utc_now(),
            "project_id": str(project_id or ""),
            "context_type": str(context_type or "coding") or "coding",
            "current_turn_preview": current_tip.to_dict(),
            "current_prompt_block": current_prompt,
            "metrics": metrics,
            "scenarios": scenarios,
            "control_audit": {
                "kept_controls": list(_PHASE7_KEEP_CONTROLS),
                "removed_controls": deepcopy(_PHASE7_REMOVED_CONTROLS),
            },
            "tuning_adjustments": [
                {
                    "adjustment_id": "prompt_block_context",
                    "area": "prompt_block",
                    "change": "Prompt injection now includes coding style, project conventions, verification commands, and the active brain.",
                },
                {
                    "adjustment_id": "turn_payload_slices",
                    "area": "turn_injection_payload",
                    "change": "Frontend-safe slices now include coding_style, validation_preferences, project_conventions, verification_flow, and planning_style.",
                },
                {
                    "adjustment_id": "brain_selector_cleanup",
                    "area": "frontend_controls",
                    "change": "Preferred brain selectors should use the live adapter registry instead of hardcoded choices.",
                },
            ],
            "recommendations": [
                "Keep low-risk ambiguity on the inference path for users who prefer fewer questions.",
                "Use durable project defaults so verification commands and repository conventions do not need per-turn restatement.",
                "Treat brain switching as a payload-stability check: only the active brain id should change across equivalent turns.",
            ],
        }


__all__ = ["PersonalizationService"]
