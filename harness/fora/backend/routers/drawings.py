"""Drawing API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from harness.fora.backend.services.drawings_service import (
    DrawingAccessError,
    DrawingNotFoundError,
    DrawingsService,
    infer_scope,
)


router = APIRouter(
    prefix="/api/drawings",
    tags=["drawings"],
    route_class=ErrorHandlingRoute,
)


class DrawingCreateRequest(BaseModel):
    name: str = "Tab 1"
    scope: str | None = None
    project_id: str | None = None
    focus_id: str | None = None
    session_id: str | None = None
    pinned: bool = False
    width: int | None = None
    height: int | None = None
    background: str | None = None
    shapes: list[Dict[str, Any]] = Field(default_factory=list, max_length=5000)


class DrawingPatchRequest(BaseModel):
    name: str | None = None
    scope: str | None = None
    project_id: str | None = None
    focus_id: str | None = None
    session_id: str | None = None
    pinned: bool | None = None
    width: int | None = None
    height: int | None = None
    background: str | None = None
    shapes: list[Dict[str, Any]] | None = Field(default=None, max_length=5000)


class DrawingShapesRequest(BaseModel):
    shapes: list[Dict[str, Any]] = Field(default_factory=list, max_length=5000)
    replace: bool = False
    clear: bool = False


def get_drawings_service() -> DrawingsService:
    return DrawingsService()


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DrawingNotFoundError):
        return HTTPException(status_code=404, detail=f"Unknown drawing '{exc}'.")
    if isinstance(exc, DrawingAccessError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    raise exc


@router.get("")
def list_drawings(
    project_id: str | None = Query(default=None),
    focus_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    focus_session_ids: str | None = Query(default=None),
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Dict[str, Any]:
    extra_sessions = [
        token.strip()
        for token in str(focus_session_ids or "").split(",")
        if token.strip()
    ]
    try:
        drawings = service.list_drawings(
            project_id=project_id,
            focus_id=focus_id,
            session_id=session_id,
            focus_session_ids=extra_sessions,
            access_scope="workspace",
        )
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"drawings": [item.to_dict() for item in drawings]}


@router.get("/{drawing_id}")
def get_drawing(
    drawing_id: str,
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Dict[str, Any]:
    try:
        return {"drawing": service.get_drawing(drawing_id).to_dict()}
    except Exception as exc:
        raise _http_error(exc) from exc


@router.get("/{drawing_id}/preview")
def get_drawing_preview(
    drawing_id: str,
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Response:
    try:
        payload = service.preview_png(drawing_id)
    except Exception as exc:
        raise _http_error(exc) from exc
    return Response(content=payload, media_type="image/png")


@router.post("")
def create_drawing(
    payload: DrawingCreateRequest,
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Dict[str, Any]:
    data = payload.model_dump(exclude_none=True)
    data.setdefault(
        "scope",
        infer_scope(
            project_id=payload.project_id,
            focus_id=payload.focus_id,
            session_id=payload.session_id,
        ),
    )
    try:
        record = service.create_drawing(data)
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"drawing": record.to_dict()}


@router.patch("/{drawing_id}")
def update_drawing(
    drawing_id: str,
    payload: DrawingPatchRequest,
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Dict[str, Any]:
    try:
        record = service.update_drawing(drawing_id, payload.model_dump(exclude_none=True))
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"drawing": record.to_dict()}


@router.post("/{drawing_id}/shapes")
def draw_on_drawing(
    drawing_id: str,
    payload: DrawingShapesRequest,
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Dict[str, Any]:
    try:
        record = service.draw_on_drawing(
            drawing_id,
            payload.shapes,
            replace=payload.replace,
            clear=payload.clear,
        )
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"drawing": record.to_dict()}


@router.delete("/{drawing_id}")
def delete_drawing(
    drawing_id: str,
    _current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: DrawingsService = Depends(get_drawings_service),
) -> Dict[str, Any]:
    try:
        return service.delete_drawing(drawing_id)
    except Exception as exc:
        raise _http_error(exc) from exc
