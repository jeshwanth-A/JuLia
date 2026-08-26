"""Tools API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from harness.fora.backend.services.container import get_tools_service
from harness.fora.backend.services.contracts import ToolsServicePort


router = APIRouter(
    prefix="/api/tools",
    tags=["tools"],
    route_class=ErrorHandlingRoute,
)


class ToolPatchRequest(BaseModel):
    enabled: bool | None = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] | None = None


class ToolCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")
    description: str = Field(min_length=1)
    interaction_type: str = "toggle"
    category: str = "general"
    tool_type: str = "system"
    parameters: Dict[str, Any] = Field(default_factory=dict)
    defaults: Dict[str, Any] = Field(default_factory=dict)
    output_message: str = ""
    handler_code: str | None = None
    blueprint: Dict[str, Any] | None = None
    planning_status: str | None = None
    install_status: str | None = None
    test_status: str | None = None
    secret_requirements: list[Any] = Field(default_factory=list)
    secret_values: Dict[str, Any] | None = None
    network_access: bool = False
    network_allowlist: list[str] = Field(default_factory=list)
    metadata: Dict[str, Any] | None = None
    output_schema: Dict[str, Any] | None = None
    compute: Dict[str, Any] | None = None
    enabled: bool = True
    source: str = "dynamic"


class ToolTestRequest(BaseModel):
    arguments: Dict[str, Any] = Field(default_factory=dict)


@router.get("")
def list_tools(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    try:
        return service.list_tools(
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("")
def create_tool(
    payload: ToolCreateRequest,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    try:
        return service.create_tool(
            payload.model_dump(exclude_none=True),
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{tool_id}")
def update_tool(
    tool_id: str,
    payload: ToolPatchRequest,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    try:
        updated = service.update_tool(
            tool_id,
            enabled=payload.enabled,
            parameters=payload.parameters,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
        return {"tool": updated}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{tool_id}/test")
def test_tool(
    tool_id: str,
    payload: ToolTestRequest,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    try:
        return service.test_tool(
            tool_id,
            arguments=payload.arguments,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{tool_id}")
def delete_tool(
    tool_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    try:
        return service.delete_tool(
            tool_id,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
