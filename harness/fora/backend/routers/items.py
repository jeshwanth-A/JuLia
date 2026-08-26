"""Item API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from harness.fora.backend.services.container import get_items_service
from harness.fora.backend.services.contracts import ItemsServicePort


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
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.list_items(
        limit=limit,
        kind=kind,
        session_id=session_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/{item_id}")
def get_item(
    item_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.get_item(
        item_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("")
def create_item(
    payload: ItemCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.create_item(
        payload.model_dump(exclude_none=True),
        user_id=str(current_user.get("id", "")).strip() or None,
    )


@router.delete("/{item_id}")
def delete_item(
    item_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ItemsServicePort = Depends(get_items_service),
) -> Dict[str, Any]:
    return service.delete_item(
        item_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )
