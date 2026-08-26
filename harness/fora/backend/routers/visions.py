"""Vision API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from harness.fora.backend.services.container import get_visions_service
from harness.fora.backend.services.contracts import VisionsServicePort


router = APIRouter(
    prefix="/api/visions",
    tags=["visions"],
    route_class=ErrorHandlingRoute,
)


class VisionMetadataPatchRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    role: str | None = None
    preview: str | None = None
    thumbnail_ref: str | None = None
    favorite: bool | None = None
    archived: bool | None = None


class PromoteItemRequest(BaseModel):
    item_id: str = Field(min_length=1)
    project_id: str | None = None
    kind: str | None = None
    title: str = ""
    source: str = "item"
    description: str = ""
    notes: str = ""
    tags: list[str] | None = None


class CreateVisionRequest(BaseModel):
    project_id: str | None = None
    kind: str | None = None
    title: str | None = None
    source: str = "local"
    location: str | None = None
    preview: str | None = None
    description: str = ""
    notes: str = ""
    tags: list[str] | None = None
    role: str | None = None
    thumbnail_ref: str | None = None
    favorite: bool | None = None
    archived: bool | None = None
    query_id: str | None = None
    parent_vision_id: str | None = None
    source_file_id: str | None = None
    source_tool_name: str | None = None


@router.get("")
def list_visions(
    project_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    kind: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: VisionsServicePort = Depends(get_visions_service),
) -> Dict[str, Any]:
    return service.list_visions(
        limit=limit,
        kind=kind,
        favorite=favorite,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("")
def create_vision(
    payload: CreateVisionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: VisionsServicePort = Depends(get_visions_service),
) -> Dict[str, Any]:
    return service.create_vision(
        payload.model_dump(exclude_none=True),
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=payload.project_id,
    )


@router.get("/{vision_id}")
def get_vision(
    vision_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: VisionsServicePort = Depends(get_visions_service),
) -> Dict[str, Any]:
    return service.get_vision(
        vision_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.patch("/{vision_id}")
def update_vision(
    vision_id: str,
    payload: VisionMetadataPatchRequest,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: VisionsServicePort = Depends(get_visions_service),
) -> Dict[str, Any]:
    return service.update_vision(
        vision_id,
        payload.model_dump(exclude_none=True),
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.delete("/{vision_id}")
def delete_vision(
    vision_id: str,
    project_id: str | None = Query(default=None),
    delete_file: bool = Query(default=True),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: VisionsServicePort = Depends(get_visions_service),
) -> Dict[str, Any]:
    return service.delete_vision(
        vision_id,
        delete_file=delete_file,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/promote")
def promote_item(
    payload: PromoteItemRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: VisionsServicePort = Depends(get_visions_service),
) -> Dict[str, Any]:
    return service.promote_item(
        payload.model_dump(exclude_none=True),
        user_id=str(current_user.get("id", "")).strip() or None,
    )
