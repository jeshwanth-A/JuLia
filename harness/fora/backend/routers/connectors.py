"""External connector API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.connector_service import CONNECTOR_API_PREFIX, CONNECTOR_PROTOCOL_ID
from harness.fora.backend.services.container import get_connector_service
from harness.fora.backend.services.contracts import ConnectorServicePort


router = APIRouter(
    prefix=CONNECTOR_API_PREFIX,
    tags=["connectors"],
    route_class=ErrorHandlingRoute,
)


class ConnectorInvokeRequest(BaseModel):
    operation: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_.-]+$",
    )
    payload: Dict[str, Any] = Field(default_factory=dict)


@router.get("/manifest")
def get_manifest(
    _: Dict[str, Any] = Depends(get_current_user),
    service: ConnectorServicePort = Depends(get_connector_service),
) -> Dict[str, Any]:
    payload = service.get_manifest()
    payload["protocol_id"] = CONNECTOR_PROTOCOL_ID
    return payload


@router.post("/invoke")
def invoke_operation(
    request: ConnectorInvokeRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ConnectorServicePort = Depends(get_connector_service),
) -> Dict[str, Any]:
    return {
        "protocol": CONNECTOR_PROTOCOL_ID,
        "operation": request.operation,
        "result": service.invoke(
            request.operation,
            request.payload,
            current_user=current_user,
        ),
    }
