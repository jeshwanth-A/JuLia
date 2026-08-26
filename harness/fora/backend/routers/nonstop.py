"""Nonstop runtime API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_nonstop_service
from harness.fora.backend.services.contracts import NonstopRunServicePort


router = APIRouter(
    prefix="/api/nonstop",
    tags=["nonstop"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class NonstopRunCreateRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    objective: str = Field(min_length=1)
    selected_model_token: str | None = None
    agent_structure: str = "single_agent"
    capability_selection: list[str] = Field(
        default_factory=lambda: ["use_existing_tools", "create_tools"]
    )
    control_policy: str = "forge_chooses"
    memory_scope: str = "conversation"
    access_scope: str = "project"
    budget: Dict[str, Any] = Field(default_factory=dict)
    continuation_state: Dict[str, Any] = Field(default_factory=dict)
    created_by_turn_id: str | None = None
    latest_user_request: str | None = None
    known_context: list[str] = Field(default_factory=list)
    run_immediately: bool = False
    max_auto_iterations: int = 1


class NonstopControlRequest(BaseModel):
    client_action_id: str | None = None
    max_iterations: int = 1
    reason: str | None = None


@router.post("/runs")
def start_nonstop_run(
    payload: NonstopRunCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    return service.start(
        str(current_user.get("id", "") or ""),
        payload.model_dump(exclude_none=True),
    )


@router.get("/runs")
def list_nonstop_runs(
    project_id: str | None = None,
    session_id: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    return service.list(
        str(current_user.get("id", "") or ""),
        project_id=project_id,
        session_id=session_id,
        status=status,
        limit=limit,
    )


@router.get("/runs/{run_id}")
def get_nonstop_run(
    run_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    return service.get(str(current_user.get("id", "") or ""), run_id)


@router.post("/runs/{run_id}/iterations")
def run_nonstop_iteration(
    run_id: str,
    payload: NonstopControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    body = payload or NonstopControlRequest()
    return service.run_one_iteration(
        str(current_user.get("id", "") or ""),
        run_id,
        client_action_id=body.client_action_id,
    )


@router.post("/runs/{run_id}/pause")
def pause_nonstop_run(
    run_id: str,
    payload: NonstopControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    body = payload or NonstopControlRequest()
    return service.pause(
        str(current_user.get("id", "") or ""),
        run_id,
        client_action_id=body.client_action_id,
    )


@router.post("/runs/{run_id}/resume")
def resume_nonstop_run(
    run_id: str,
    payload: NonstopControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    body = payload or NonstopControlRequest()
    return service.resume(
        str(current_user.get("id", "") or ""),
        run_id,
        client_action_id=body.client_action_id,
        max_iterations=body.max_iterations,
    )


@router.post("/runs/{run_id}/stop")
def stop_nonstop_run(
    run_id: str,
    payload: NonstopControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    body = payload or NonstopControlRequest()
    return service.stop(
        str(current_user.get("id", "") or ""),
        run_id,
        client_action_id=body.client_action_id,
        reason=body.reason or "user_stopped",
    )


@router.post("/runs/{run_id}/retry")
def retry_nonstop_run(
    run_id: str,
    payload: NonstopControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    body = payload or NonstopControlRequest()
    return service.retry(
        str(current_user.get("id", "") or ""),
        run_id,
        client_action_id=body.client_action_id,
        max_iterations=body.max_iterations,
    )


@router.post("/runs/{run_id}/recover")
def recover_nonstop_run(
    run_id: str,
    payload: NonstopControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: NonstopRunServicePort = Depends(get_nonstop_service),
) -> Dict[str, Any]:
    body = payload or NonstopControlRequest()
    return service.recover(
        str(current_user.get("id", "") or ""),
        run_id,
        client_action_id=body.client_action_id,
    )
