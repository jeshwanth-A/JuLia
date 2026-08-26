"""Marketplace account and ownership API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_marketplace_account_service
from harness.fora.backend.services.contracts import MarketplaceAccountServicePort
from harness.fora.backend.services.marketplace_account_service import UploadPolicyViolation


router = APIRouter(
    prefix="/api/account",
    tags=["account"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class ProfilePatchRequest(BaseModel):
    username: str | None = Field(default=None, max_length=32)
    display_name: str | None = Field(default=None, max_length=200)
    avatar_url: str | None = Field(default=None, max_length=2048)
    bio: str | None = Field(default=None, max_length=4000)


class AvatarUploadRequest(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(ge=0, le=10_000_000_000)


class ForgeNameRequest(BaseModel):
    forge_name: str = Field(min_length=1, max_length=48)


class ProjectSettingsPatchRequest(BaseModel):
    default_model: str | None = None
    default_agent: str | None = None
    package_activation: list[str] | None = None
    archive_state: str | None = None
    theme: str | None = None


class BudgetPolicyPatchRequest(BaseModel):
    spend_warning_cents: int | None = Field(default=None, ge=0)
    hard_cap_cents: int | None = Field(default=None, ge=0)
    notification_email: bool | None = None
    notification_in_app: bool | None = None


class UploadCheckRequest(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(ge=0, le=10_000_000_000)
    project_id: str | None = None


@router.get("/profile")
def get_profile(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_profile(current_user["id"], current_user=current_user)


@router.patch("/profile")
def update_profile(
    payload: ProfilePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.update_profile(
        current_user["id"],
        payload.model_dump(exclude_none=True),
        current_user=current_user,
    )


@router.post("/forge-name")
def set_forge_name(
    payload: ForgeNameRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.set_forge_name(
        current_user["id"],
        payload.forge_name,
        current_user=current_user,
    )


@router.post("/profile/avatar")
def upload_avatar(
    payload: AvatarUploadRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    try:
        return service.upload_avatar(
            current_user["id"],
            file_name=payload.file_name,
            content_type=payload.content_type,
            size_bytes=payload.size_bytes,
        )
    except UploadPolicyViolation as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


@router.get("/sessions")
def list_sessions(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.list_sessions(current_user["id"])


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    try:
        return service.revoke_session(current_user["id"], session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/billing")
def get_billing_state(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_billing_state(current_user["id"])


@router.get("/receipts")
def get_receipts(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_receipts(current_user["id"], page=page, per_page=per_page)


@router.get("/billing-portal")
def get_billing_portal(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_billing_portal_url(current_user["id"])


@router.get("/usage")
def get_usage(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_usage_summary(current_user["id"])


@router.get("/limits")
def get_limits(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_limits(current_user["id"])


@router.get("/spend-summary")
def get_spend_summary(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_spend_summary(current_user["id"])


@router.get("/entitlements")
def list_entitlements(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.list_entitlements(current_user["id"])


@router.get("/projects/{project_id}/settings")
def get_project_settings(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_project_settings(current_user["id"], project_id)


@router.patch("/projects/{project_id}/settings")
def update_project_settings(
    project_id: str,
    payload: ProjectSettingsPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.update_project_settings(
        current_user["id"],
        project_id,
        payload.model_dump(exclude_none=True),
    )


@router.get("/projects/{project_id}/budget-policy")
def get_budget_policy(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.get_budget_policy(current_user["id"], project_id)


@router.patch("/projects/{project_id}/budget-policy")
def update_budget_policy(
    project_id: str,
    payload: BudgetPolicyPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.update_budget_policy(
        current_user["id"],
        project_id,
        payload.model_dump(exclude_none=True),
    )


@router.post("/uploads/check")
def check_upload(
    payload: UploadCheckRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MarketplaceAccountServicePort = Depends(get_marketplace_account_service),
) -> Dict[str, Any]:
    return service.check_upload(
        current_user["id"],
        file_name=payload.file_name,
        content_type=payload.content_type,
        size_bytes=payload.size_bytes,
        project_id=payload.project_id,
    )
