"""Focus API routes — session groups inside a project."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.focus_service import FocusService


router = APIRouter(
    prefix="/api/projects/{project_id}/focuses",
    tags=["focuses"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


def _get_focus_service() -> FocusService:
    return FocusService()


class CreateFocusRequest(BaseModel):
    name: str
    instructions: str = ""
    auto_update_instructions: bool = True


class UpdateFocusRequest(BaseModel):
    name: str | None = None
    instructions: str | None = None
    auto_update_instructions: bool | None = None


class AutoUpdateToggleRequest(BaseModel):
    enabled: bool
    focus_id: str | None = None


class AssignSessionRequest(BaseModel):
    session_id: str = Field(min_length=1)


@router.get("")
def list_focuses(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        return service.list_focuses(current_user["id"], project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("")
def create_focus(
    project_id: str,
    payload: CreateFocusRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        focus = service.create_focus(
            user_id=current_user["id"],
            project_id=project_id,
            name=payload.name,
            instructions=payload.instructions,
            auto_update_instructions=payload.auto_update_instructions,
        )
        return {"focus": focus}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/active")
def get_active_focus(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        focus = service.get_active_focus(current_user["id"], project_id)
        return {"focus": focus}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{focus_id}")
def get_focus(
    project_id: str,
    focus_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        focus = service.get_focus(current_user["id"], project_id, focus_id)
        return {"focus": focus}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{focus_id}")
def update_focus(
    project_id: str,
    focus_id: str,
    payload: UpdateFocusRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    changes: Dict[str, Any] = {}
    if payload.name is not None:
        changes["name"] = payload.name
    if payload.instructions is not None:
        changes["instructions"] = payload.instructions
    if payload.auto_update_instructions is not None:
        changes["auto_update_instructions"] = payload.auto_update_instructions
    try:
        focus = service.update_focus(
            current_user["id"], project_id, focus_id, changes
        )
        return {"focus": focus}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{focus_id}")
def delete_focus(
    project_id: str,
    focus_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        return service.delete_focus(current_user["id"], project_id, focus_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{focus_id}/activate")
def activate_focus(
    project_id: str,
    focus_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        focus = service.activate_focus(current_user["id"], project_id, focus_id)
        return {"focus": focus}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{focus_id}/deactivate")
def deactivate_focus(
    project_id: str,
    focus_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        focus = service.deactivate_focus(
            current_user["id"], project_id, focus_id
        )
        return {"focus": focus}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{focus_id}/sessions")
def assign_session(
    project_id: str,
    focus_id: str,
    payload: AssignSessionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        return service.assign_session(
            current_user["id"],
            project_id,
            focus_id,
            payload.session_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{focus_id}/sessions/{session_id}")
def unassign_session(
    project_id: str,
    focus_id: str,
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        return service.unassign_session(
            current_user["id"],
            project_id,
            session_id,
            focus_id=focus_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auto-update")
def toggle_auto_update(
    project_id: str,
    payload: AutoUpdateToggleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: FocusService = Depends(_get_focus_service),
) -> Dict[str, Any]:
    try:
        result = service.set_auto_update_instructions(
            user_id=current_user["id"],
            project_id=project_id,
            enabled=payload.enabled,
            focus_id=payload.focus_id,
        )
        return {"result": result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
