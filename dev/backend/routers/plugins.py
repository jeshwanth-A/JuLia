"""Package API routes with backward-compatible plugin aliases."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user
from dev.backend.services.container import get_package_service
from dev.backend.services.contracts import PackageServicePort


router = APIRouter(
    prefix="/api/packages",
    tags=["packages"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)
legacy_router = APIRouter(
    prefix="/api/plugins",
    tags=["plugins"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class UploadPluginRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=4096)
    type: str = Field(default="tool", pattern=r"^(tool|model|memory|router|card|loop|preset|provider)$")
    version: str = Field(default="0.1.0", pattern=r"^v?\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9.\-]+)?$")
    author: str | None = None
    entry: str = "main.py"
    requires: list[str] = Field(default_factory=list)
    python_requires: list[str] = Field(default_factory=list)
    settings: Dict[str, Any] = Field(default_factory=dict)
    hooks: Dict[str, Any] = Field(default_factory=dict)
    overrides: Dict[str, Any] = Field(default_factory=dict)
    icon: str = ""
    price_cents: int = Field(default=0, ge=0, le=100_000_000)
    currency: str = Field(default="usd", min_length=3, max_length=8)
    download_url: str = ""


@router.get("/marketplace")
@legacy_router.get("/marketplace", deprecated=True)
def marketplace(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    return service.marketplace(page=page, per_page=per_page)


@router.post("/preset/{preset_id}/apply")
@legacy_router.post("/preset/{preset_id}/apply", deprecated=True)
def apply_preset(
    preset_id: str,
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.apply_preset(preset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
@legacy_router.get("", deprecated=True)
def list_plugins(service: PackageServicePort = Depends(get_package_service)) -> Dict[str, Any]:
    payload = service.list_plugins()
    plugin_items = payload.get("plugins")
    if isinstance(plugin_items, list):
        payload.setdefault("packages", plugin_items)
    return payload


@router.post("/upload")
@legacy_router.post("/upload", deprecated=True)
def upload_plugin(
    payload: UploadPluginRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        body = (
            payload.model_dump(exclude_none=True)
            if hasattr(payload, "model_dump")
            else payload.dict(exclude_none=True)
        )
        plugin = service.upload_plugin(user_id=current_user["id"], payload=body)
        return {"plugin": plugin, "package": plugin}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{plugin_id}")
@legacy_router.get("/{plugin_id}", deprecated=True)
def get_plugin(
    plugin_id: str,
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.get_plugin(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{plugin_id}/install")
@legacy_router.post("/{plugin_id}/install", deprecated=True)
def install_plugin(
    plugin_id: str,
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.install_plugin(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{plugin_id}/uninstall")
@legacy_router.post("/{plugin_id}/uninstall", deprecated=True)
def uninstall_plugin(
    plugin_id: str,
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.uninstall_plugin(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{plugin_id}/enable")
@legacy_router.post("/{plugin_id}/enable", deprecated=True)
def enable_plugin(
    plugin_id: str,
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.enable_plugin(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{plugin_id}/disable")
@legacy_router.post("/{plugin_id}/disable", deprecated=True)
def disable_plugin(
    plugin_id: str,
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.disable_plugin(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{plugin_id}/rollback")
@legacy_router.post("/{plugin_id}/rollback", deprecated=True)
def rollback_plugin(
    plugin_id: str,
    version: str | None = Query(default=None),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.rollback_plugin(plugin_id, version=version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

