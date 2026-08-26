"""Settings API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from harness.fora.backend.routers.deps import (
    ErrorHandlingRoute,
    get_current_user_or_dev,
)
from harness.fora.backend.services.container import get_settings_service
from harness.fora.backend.services.contracts import SettingsServicePort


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


def _contains_signup_email_otp_patch(settings: Dict[str, Any]) -> bool:
    security = settings.get("security")
    if not isinstance(security, dict):
        return False
    return "signup_email_otp_required" in security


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
        if _contains_signup_email_otp_patch(payload.settings) and not bool(
            current_user.get("is_admin")
        ):
            raise HTTPException(
                status_code=403,
                detail="Only admins can change signup email verification.",
            )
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
