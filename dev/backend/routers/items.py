"""Item API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from dev.backend.services.container import get_items_service
from dev.backend.services.contracts import ItemsServicePort


router = APIRouter(
    prefix="/api/items",
    tags=["items"],
    route_class=ErrorHandlingRoute,
)


class ItemCreateRequest(BaseModel):
    kind: str = "response"
    content: str
    title: str = ""
    media_type: str = ""
    data_ref: str = ""
    tags: list[str] = Field(default_factory=list)
    related_vision_ids: list[str] = Field(default_factory=list)
    related_tool_ids: list[str] = Field(default_factory=list)
    session_id: str = ""
    project_id: str | None = None


@router.get("")
def list_items(
    session_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    kind: str | None = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.list_items(
        limit=limit,
        kind=kind,
        session_id=session_id,
        project_id=project_id,
    )


@router.post("")
def create_item(
    payload: ItemCreateRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.create_item(payload.model_dump(exclude_none=True))


@router.delete("/{item_id}")
def delete_item(
    item_id: str,
    project_id: str | None = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.delete_item(item_id, project_id=project_id)
