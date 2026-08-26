"""Personalization and collaboration preference API routes."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from harness.fora.backend.services.container import get_personalization_service
from harness.fora.backend.services.contracts import PersonalizationServicePort


router = APIRouter(
    prefix="/api/preferences",
    tags=["preferences"],
    route_class=ErrorHandlingRoute,
)


class PreferencePatchRequest(BaseModel):
    changes: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_changes(self) -> "PreferencePatchRequest":
        invalid = [key for key in self.changes.keys() if not str(key).strip()]
        if invalid:
            raise ValueError("changes keys must be non-empty strings.")
        return self


class TurnPayloadPreviewRequest(BaseModel):
    project_id: str = ""
    context_type: str = "coding"
    session_id: str = ""
    turn_id: str = ""
    session_overrides: Dict[str, Any] = Field(default_factory=dict)


# ------------------------------------------------------------------
# Phase 3 — Collaboration policy engine request models
# ------------------------------------------------------------------


class PolicyEvaluateRequest(BaseModel):
    """Evaluate a candidate action against the active collaboration policy."""

    project_id: str = ""
    action_context: Dict[str, Any] = Field(default_factory=dict)
    session_overrides: Dict[str, Any] = Field(default_factory=dict)


class PolicyPresetApplyRequest(BaseModel):
    """Apply a named policy preset as session overrides."""

    project_id: str = ""
    preset_id: str


class CorrectionRecordRequest(BaseModel):
    """Record a user correction of a policy decision."""

    project_id: str = ""
    original_decision: Dict[str, Any] = Field(default_factory=dict)
    corrected_to: str
    action_context: Optional[Dict[str, Any]] = None
    session_id: str = ""
    session_overrides: Dict[str, Any] = Field(default_factory=dict)


class PromptBlockRequest(BaseModel):
    """Fetch the collaboration policy prompt block."""

    project_id: str = ""
    session_overrides: Dict[str, Any] = Field(default_factory=dict)


class RevertPreferenceRequest(BaseModel):
    """Revert a learned preference category back to defaults."""

    profile_tier: str
    category: str
    project_id: str = ""


# ==================================================================
# User profile endpoints
# ==================================================================


@router.get("/user")
def get_user_profile(
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    return service.get_user_profile(current_user["id"])


@router.patch("/user")
def update_user_profile(
    payload: PreferencePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.update_user_profile(current_user["id"], payload.changes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/user/reset")
def reset_user_profile(
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    return service.reset_user_profile(current_user["id"])


# ==================================================================
# Project profile endpoints
# ==================================================================


@router.get("/projects/{project_id}")
def get_project_profile(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.get_project_profile(current_user["id"], project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/projects/{project_id}")
def update_project_profile(
    project_id: str,
    payload: PreferencePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.update_project_profile(
            current_user["id"],
            project_id,
            payload.changes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/reset")
def reset_project_profile(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.reset_project_profile(current_user["id"], project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================================================================
# Turn injection payload
# ==================================================================


@router.post("/turn-payload")
def preview_turn_payload(
    payload: TurnPayloadPreviewRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.get_turn_injection_payload(
            current_user["id"],
            payload.project_id,
            context_type=payload.context_type,
            session_id=payload.session_id,
            turn_id=payload.turn_id,
            session_overrides=payload.session_overrides,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/evaluation")
def get_convergence_report(
    project_id: str = "",
    context_type: str = "coding",
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.get_convergence_report(
            current_user["id"],
            project_id,
            context_type=context_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================================================================
# Phase 6 — Adaptive preference learning
# ==================================================================


@router.get("/learning/proposals")
def list_learning_proposals(
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    return service.list_proposed_updates(current_user["id"])


@router.post("/learning/proposals/{proposal_id}/accept")
def accept_learning_proposal(
    proposal_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.accept_proposed_update(current_user["id"], proposal_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/learning/proposals/{proposal_id}/reject")
def reject_learning_proposal(
    proposal_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.reject_proposed_update(current_user["id"], proposal_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/learning/events")
def list_learning_events(
    limit: int = 50,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.list_learning_events(current_user["id"], limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/learning/events/{event_id}/revert")
def revert_learning_event(
    event_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.revert_learning_event(current_user["id"], event_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/learning/revert")
def revert_learning_preference_category(
    payload: RevertPreferenceRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    try:
        return service.revert_preference(
            current_user["id"],
            payload.profile_tier,
            payload.category,
            project_id=payload.project_id or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================================================================
# Phase 3 — Collaboration policy engine endpoints
# ==================================================================


@router.post("/policy/evaluate")
def evaluate_policy(
    payload: PolicyEvaluateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    """Evaluate a candidate action against the active collaboration policy.

    Returns a PolicyDecision with classification (ask / infer /
    present_options / execute), reason, confidence, and annotation.
    """
    try:
        return service.evaluate_policy(
            current_user["id"],
            payload.project_id,
            payload.action_context,
            session_overrides=payload.session_overrides or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/policy/presets")
def list_policy_presets(
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    """Return all available collaboration policy presets."""
    return service.list_policy_presets()


@router.get("/policy/presets/{preset_id}")
def get_policy_preset(
    preset_id: str,
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    """Return a single collaboration policy preset."""
    try:
        return service.get_policy_preset(preset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/policy/presets/{preset_id}/apply")
def apply_policy_preset(
    preset_id: str,
    payload: PolicyPresetApplyRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    """Apply a named policy preset as session overrides.

    Returns the effective policy after applying the preset, so
    the caller can preview the effect before committing.
    """
    try:
        return service.apply_policy_preset(
            current_user["id"],
            payload.project_id,
            preset_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/policy/corrections")
def record_correction(
    payload: CorrectionRecordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    """Record a user correction of a policy decision.

    Creates a CorrectionRecord with the original decision, what the
    user wanted instead, and a proposed preference update for review.
    """
    try:
        return service.record_correction(
            current_user["id"],
            payload.project_id,
            payload.original_decision,
            payload.corrected_to,
            action_context=payload.action_context,
            session_id=payload.session_id,
            session_overrides=payload.session_overrides or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/policy/prompt-block")
def get_collaboration_prompt_block(
    payload: PromptBlockRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: PersonalizationServicePort = Depends(get_personalization_service),
) -> Dict[str, Any]:
    """Build the collaboration policy prompt block for agent injection.

    Returns the text block and metadata about the active policy.
    """
    try:
        return service.get_collaboration_prompt_block(
            current_user["id"],
            payload.project_id,
            session_overrides=payload.session_overrides or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


__all__ = ["router"]
