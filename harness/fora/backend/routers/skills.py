"""Project skills CRUD API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import (
    ErrorHandlingRoute,
    get_current_user,
)
from harness.fora.backend.services.persistence_service import PersistenceService


router = APIRouter(
    prefix="/api/skills",
    tags=["skills"],
    route_class=ErrorHandlingRoute,
)


def _get_persistence() -> PersistenceService:
    return PersistenceService()


class SkillCreateRequest(BaseModel):
    project_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    trigger_description: str = ""
    body: str = ""
    enabled: bool = True


class SkillPatchRequest(BaseModel):
    trigger_description: str | None = None
    body: str | None = None
    enabled: bool | None = None


@router.get("/builtins/list")
def list_builtin_skills() -> Dict[str, Any]:
    """Builtin skills shipped with fora — no auth needed beyond the router guard."""
    from harness.fora.backend.services.builtin_skills_registry import (
        builtin_skill_names,
        builtin_trigger_overrides,
        get_builtin_skill,
    )

    skills = []
    for name in builtin_skill_names():
        skill = get_builtin_skill(name) or {}
        skill["trigger_description"] = (
            builtin_trigger_overrides().get(name)
            or skill.get("trigger_description")
            or ""
        )
        skills.append(skill)
    return {"skills": skills}


@router.get("")
def list_skills(
    project_id: str,
    enabled_only: bool = False,
    current_user: Dict[str, Any] = Depends(get_current_user),
    persistence: PersistenceService = Depends(_get_persistence),
) -> Dict[str, Any]:
    try:
        skills = persistence.list_skills(
            current_user["id"], project_id, enabled_only=enabled_only
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skills": skills}


@router.post("")
def create_skill(
    payload: SkillCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    persistence: PersistenceService = Depends(_get_persistence),
) -> Dict[str, Any]:
    try:
        skill = persistence.save_skill(
            current_user["id"],
            payload.project_id,
            {
                "name": payload.name,
                "trigger_description": payload.trigger_description,
                "body": payload.body,
                "enabled": payload.enabled,
            },
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skill": skill}


@router.get("/{skill_id}")
def get_skill(
    project_id: str,
    skill_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    persistence: PersistenceService = Depends(_get_persistence),
) -> Dict[str, Any]:
    try:
        skill = persistence.get_skill(current_user["id"], project_id, skill_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if skill is None:
        raise HTTPException(status_code=404, detail=f"Unknown skill '{skill_id}'")
    return {"skill": skill}


@router.patch("/{skill_id}")
def update_skill(
    skill_id: str,
    payload: SkillPatchRequest,
    project_id: str = "",
    current_user: Dict[str, Any] = Depends(get_current_user),
    persistence: PersistenceService = Depends(_get_persistence),
) -> Dict[str, Any]:
    try:
        existing = persistence.get_skill(current_user["id"], project_id, skill_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if existing is None and not project_id:
        raise HTTPException(status_code=404, detail=f"Unknown skill '{skill_id}'")
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Unknown skill '{skill_id}'")

    updates: Dict[str, Any] = {}
    if payload.trigger_description is not None:
        updates["trigger_description"] = payload.trigger_description
    if payload.body is not None:
        updates["body"] = payload.body
    if payload.enabled is not None:
        updates["enabled"] = payload.enabled
    if not updates:
        return {"skill": existing}

    merged = dict(existing)
    merged.update(updates)
    try:
        skill = persistence.save_skill(
            current_user["id"], existing["project_id"], merged
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skill": skill}


@router.delete("/{skill_id}")
def delete_skill(
    skill_id: str,
    project_id: str = "",
    current_user: Dict[str, Any] = Depends(get_current_user),
    persistence: PersistenceService = Depends(_get_persistence),
) -> Dict[str, Any]:
    try:
        existing = persistence.get_skill(current_user["id"], project_id, skill_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Unknown skill '{skill_id}'")

    try:
        deleted = persistence.delete_skill(
            current_user["id"], existing["project_id"], existing["id"]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skill_id": existing["id"], "skill_name": existing["name"], "deleted": deleted}
