"""Super Multi Agent run graph control API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_super_multi_agent_service
from harness.fora.backend.services.contracts import SuperMultiAgentRunServicePort


router = APIRouter(
    prefix="/api/super-multi-agent",
    tags=["super-multi-agent"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class SuperMultiAgentControlRequest(BaseModel):
    reason: str | None = None


def _user_id(current_user: Dict[str, Any]) -> str:
    return str(current_user.get("id", "") or "")


@router.get("/runs/{run_id}")
def get_super_multi_agent_run(
    run_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SuperMultiAgentRunServicePort = Depends(get_super_multi_agent_service),
) -> Dict[str, Any]:
    return service.get(_user_id(current_user), run_id)


@router.post("/runs/{run_id}/pause")
def pause_super_multi_agent_run(
    run_id: str,
    payload: SuperMultiAgentControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SuperMultiAgentRunServicePort = Depends(get_super_multi_agent_service),
) -> Dict[str, Any]:
    body = payload or SuperMultiAgentControlRequest()
    return service.pause_graph(
        _user_id(current_user),
        run_id,
        actor_id="user",
        reason=body.reason or "User paused the Super graph.",
    )


@router.post("/runs/{run_id}/stop")
def stop_super_multi_agent_run(
    run_id: str,
    payload: SuperMultiAgentControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SuperMultiAgentRunServicePort = Depends(get_super_multi_agent_service),
) -> Dict[str, Any]:
    body = payload or SuperMultiAgentControlRequest()
    return service.stop_graph(
        _user_id(current_user),
        run_id,
        actor_id="user",
        reason=body.reason or "User stopped the Super graph.",
    )


@router.post("/runs/{run_id}/recover")
def recover_super_multi_agent_run(
    run_id: str,
    _payload: SuperMultiAgentControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SuperMultiAgentRunServicePort = Depends(get_super_multi_agent_service),
) -> Dict[str, Any]:
    return service.recover_graph(_user_id(current_user), run_id)


@router.post("/runs/{run_id}/commands/{command_id}/retry")
def retry_super_multi_agent_command(
    run_id: str,
    command_id: str,
    _payload: SuperMultiAgentControlRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SuperMultiAgentRunServicePort = Depends(get_super_multi_agent_service),
) -> Dict[str, Any]:
    return service.retry_command(_user_id(current_user), run_id, command_id)
