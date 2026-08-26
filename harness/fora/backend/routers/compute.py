"""Compute API routes for GPU integration and job tracking."""

from __future__ import annotations

from typing import Any, Dict, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_compute_service
from harness.fora.backend.services.contracts import ComputeServicePort
from system.kernel.custom_code_execution_policy import require_custom_code_execution


router = APIRouter(
    prefix="/api/compute",
    tags=["compute"],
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


class SimulationJobRequest(BaseModel):
    name: str = "Simulation"
    content: str = ""
    view_state: Dict[str, Any] = Field(default_factory=dict)
    environment: Dict[str, Any] = Field(default_factory=dict)
    compute: str | None = None
    model_id: str | None = None


class ResumeJobRequest(BaseModel):
    checkpoint_id: str | None = None


@router.get("/providers")
def providers(service: ComputeServicePort = Depends(get_compute_service)) -> Dict[str, Any]:
    return service.provider_status()


@router.post("/tests/run")
def run_test(
    payload: RunTestRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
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
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/tests/custom", include_in_schema=False)
def run_custom(
    payload: RunCustomTestRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    require_custom_code_execution(
        source="api.compute.tests.custom",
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
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/tests/jobs")
def submit_test_job(
    payload: RunTestRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.submit_test_job(
            user_id=str(current_user.get("id", "")).strip(),
            test_id=payload.test_id,
            parameters=payload.parameters,
            compute=payload.compute,
            model_id=payload.model_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/tests/custom/jobs", include_in_schema=False)
def submit_custom_test_job(
    payload: RunCustomTestRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    require_custom_code_execution(
        source="api.compute.tests.custom.jobs",
        current_user=current_user,
        trusted_execution=True,
    )
    try:
        return service.submit_custom_test_job(
            user_id=str(current_user.get("id", "")).strip(),
            code=payload.code,
            name=payload.name,
            parameters=payload.parameters,
            model_data=payload.model_data,
            compute=payload.compute,
            model_id=payload.model_id,
            current_user=current_user,
            trusted_execution=True,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/simulations/jobs")
def submit_simulation_job(
    payload: SimulationJobRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.submit_simulation_job(
            user_id=str(current_user.get("id", "")).strip(),
            name=payload.name,
            content=payload.content,
            view_state=payload.view_state,
            environment=payload.environment,
            compute=payload.compute,
            model_id=payload.model_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jobs")
def list_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    return service.list_jobs(
        limit=limit,
        user_id=str(current_user.get("id", "")).strip(),
        is_admin=bool(current_user.get("is_admin")),
    )


@router.get("/jobs/history")
def list_job_history(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    return service.list_history(
        limit=limit,
        user_id=str(current_user.get("id", "")).strip(),
        is_admin=bool(current_user.get("is_admin")),
    )


@router.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.get_job(
            job_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.cancel_job(
            job_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/retry")
def retry_job(
    job_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.retry_job(
            job_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/pause")
def pause_job(
    job_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.pause_job(
            job_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/resume")
def resume_job(
    job_id: str,
    payload: ResumeJobRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.resume_job(
            job_id,
            checkpoint_id=payload.checkpoint_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jobs/{job_id}/checkpoints")
def list_checkpoints(
    job_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.list_checkpoints(
            job_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/checkpoints/{checkpoint_id}/restore")
def restore_checkpoint(
    job_id: str,
    checkpoint_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ComputeServicePort = Depends(get_compute_service),
) -> Dict[str, Any]:
    try:
        return service.restore_checkpoint(
            job_id,
            checkpoint_id,
            user_id=str(current_user.get("id", "")).strip(),
            is_admin=bool(current_user.get("is_admin")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

