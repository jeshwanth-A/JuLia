"""Model API routes."""

from __future__ import annotations

from typing import Any, Dict, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_model_service
from harness.fora.backend.services.contracts import ModelServicePort


router = APIRouter(
    prefix="/api/models",
    tags=["models"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class ParamsUpdateRequest(BaseModel):
    params: Dict[str, Any] = Field(default_factory=dict)


class ExportRequest(BaseModel):
    format: Literal["step", "stl", "obj", "gltf"]
    filename: str | None = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


@router.get("")
def list_models(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> Dict[str, Any]:
    return service.list_models(user_id=current_user["id"])


@router.get("/{model_id}")
def get_model(
    model_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> Dict[str, Any]:
    try:
        return service.get_model(model_id, user_id=current_user["id"])
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{model_id}/mesh")
def get_mesh(
    model_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> Dict[str, Any]:
    try:
        return service.get_mesh(model_id, user_id=current_user["id"])
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{model_id}/params")
def update_params(
    model_id: str,
    payload: ParamsUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> Dict[str, Any]:
    try:
        return service.update_params(
            model_id,
            payload.params,
            user_id=current_user["id"],
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{model_id}/export")
def export_model(
    model_id: str,
    payload: ExportRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> Dict[str, Any]:
    try:
        return service.export_model(
            model_id,
            payload.format,
            payload.filename,
            user_id=current_user["id"],
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{model_id}/exports/{file_name}")
def download_export(
    model_id: str,
    file_name: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> FileResponse:
    try:
        if "/" in file_name or "\\" in file_name or "\x00" in file_name:
            raise HTTPException(status_code=404, detail="Export not found")
        target = service.resolve_export_file(
            model_id,
            file_name,
            user_id=current_user["id"],
        )
        if not target.is_file():
            raise FileNotFoundError(f"Export not found: {file_name}")
        return FileResponse(path=str(target), filename=target.name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{model_id}/snapshot")
def snapshot(
    model_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ModelServicePort = Depends(get_model_service),
) -> Dict[str, Any]:
    try:
        return service.snapshot(model_id, user_id=current_user["id"])
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
