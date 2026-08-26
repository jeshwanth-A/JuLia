"""Test API routes."""

from __future__ import annotations

from typing import Any, Dict, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_test_service
from harness.fora.backend.services.contracts import TestServicePort
from system.kernel.custom_code_execution_policy import require_custom_code_execution


router = APIRouter(
    prefix="/api/tests",
    tags=["tests"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class RunTestRequest(BaseModel):
    test_id: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    compute: str | None = None
    model_id: str | None = None


class RunCustomTestRequest(BaseModel):
    code: str
    name: str = "Custom Test"
    parameters: Dict[str, Any] = Field(default_factory=dict)
    model_data: Literal["bbox", "mesh"] = "bbox"
    compute: str | None = None
    model_id: str | None = None


@router.get("")
def list_tests(service: TestServicePort = Depends(get_test_service)) -> Dict[str, Any]:
    return service.list_tests()


@router.post("/run")
def run_test(
    payload: RunTestRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestServicePort = Depends(get_test_service),
) -> Dict[str, Any]:
    try:
        return service.run_test(
            test_id=payload.test_id,
            parameters=payload.parameters,
            compute=payload.compute,
            model_id=payload.model_id,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/custom", include_in_schema=False)
def run_custom(
    payload: RunCustomTestRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestServicePort = Depends(get_test_service),
) -> Dict[str, Any]:
    require_custom_code_execution(
        source="api.tests.custom",
        current_user=current_user,
        trusted_execution=True,
    )
    try:
        return service.run_custom_test(
            code=payload.code,
            name=payload.name,
            parameters=payload.parameters,
            model_data=payload.model_data,
            compute=payload.compute,
            model_id=payload.model_id,
            user_id=str(current_user.get("id", "")).strip() or None,
            trusted_execution=True,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/results")
def list_results(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: TestServicePort = Depends(get_test_service),
) -> Dict[str, Any]:
    return service.list_results(
        limit=limit,
        user_id=str(current_user.get("id", "")).strip(),
        is_admin=bool(current_user.get("is_admin")),
    )

