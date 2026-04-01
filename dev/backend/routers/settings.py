"""Settings API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from dev.backend.routers.deps import (
    ErrorHandlingRoute,
    get_current_user_or_dev,
)
from dev.backend.services.container import get_settings_service
from dev.backend.services.contracts import SettingsServicePort


router = APIRouter(
    prefix="/api/settings",
    tags=["settings"],
    route_class=ErrorHandlingRoute,
)


class SettingsPatchRequest(BaseModel):
    settings: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_settings_keys(self) -> "SettingsPatchRequest":
        invalid = [key for key in self.settings.keys() if not str(key).strip()]
        if invalid:
            raise ValueError("settings keys must be non-empty strings.")
        return self


@router.get("")
def get_settings(
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: SettingsServicePort = Depends(get_settings_service),
) -> Dict[str, Any]:
    try:
        return service.get_settings(current_user["id"])
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/schema")
def get_schema(
    service: SettingsServicePort = Depends(get_settings_service),
) -> Dict[str, Any]:
    return service.get_schema()


@router.patch("")
def update_settings(
    payload: SettingsPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: SettingsServicePort = Depends(get_settings_service),
) -> Dict[str, Any]:
    try:
        return service.update_settings(current_user["id"], payload.settings)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/reset")
def reset_settings(
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: SettingsServicePort = Depends(get_settings_service),
) -> Dict[str, Any]:
    try:
        return service.reset_settings(current_user["id"])
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

