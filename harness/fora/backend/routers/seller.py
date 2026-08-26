"""Seller console API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_seller_console_service
from harness.fora.backend.services.contracts import SellerConsoleServicePort


router = APIRouter(
    prefix="/api/seller",
    tags=["seller"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class SellerProfilePatchRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    bio: str | None = Field(default=None, max_length=4000)
    website: str | None = Field(default=None, max_length=2048)


class SellerListingCreateRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=4096)
    type: str = Field(
        default="tool",
        pattern=r"^(tool|model|memory|router|card|loop|preset|provider)$",
    )
    version: str = Field(
        default="0.1.0",
        pattern=r"^v?\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9.\-]+)?$",
    )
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
    compatibility: Dict[str, Any] = Field(default_factory=dict)


class SellerListingUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, min_length=1, max_length=4096)
    icon: str | None = Field(default=None, max_length=2048)
    price_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    download_url: str | None = Field(default=None, max_length=4096)
    compatibility: Dict[str, Any] | None = None


class SellerVersionCreateRequest(BaseModel):
    version: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^v?\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9.\-]+)?$",
    )
    changelog: str = Field(default="", max_length=4000)
    package_hash: str = Field(default="", max_length=128)
    download_url: str = Field(default="", max_length=4096)
    compatibility: Dict[str, Any] = Field(default_factory=dict)
    file_size_bytes: int = Field(default=0, ge=0)


@router.get("/profile")
def get_seller_profile(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_seller_profile(current_user["id"])


@router.patch("/profile")
def update_seller_profile(
    payload: SellerProfilePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.update_seller_profile(
        current_user["id"],
        payload.model_dump(exclude_none=True),
    )


@router.get("/onboarding")
def get_seller_onboarding(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_seller_profile(current_user["id"])


@router.get("/listings")
def list_seller_listings(
    status: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.list_seller_listings(current_user["id"], status=status)


@router.post("/listings")
def create_seller_listing(
    payload: SellerListingCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.create_listing(
        current_user["id"],
        payload.model_dump(exclude_none=True),
    )


@router.patch("/listings/{listing_id}")
def update_seller_listing(
    listing_id: str,
    payload: SellerListingUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.update_listing(
        current_user["id"],
        listing_id,
        payload.model_dump(exclude_none=True),
    )


@router.post("/listings/{listing_id}/versions")
def create_seller_listing_version(
    listing_id: str,
    payload: SellerVersionCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.create_version(
        current_user["id"],
        listing_id,
        payload.model_dump(exclude_none=True),
    )


@router.post("/listings/{listing_id}/submit")
def submit_seller_listing(
    listing_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    try:
        return service.submit_for_review(current_user["id"], listing_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/listings/{listing_id}/moderation-feedback")
def get_seller_listing_moderation_feedback(
    listing_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_moderation_feedback(current_user["id"], listing_id)


@router.get("/analytics")
def get_seller_analytics(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_seller_analytics(current_user["id"])


@router.get("/finance-summary")
def get_seller_finance_summary(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_seller_finance_summary(current_user["id"])


@router.get("/payouts")
def get_seller_payout_status(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_payout_status(
        current_user["id"],
        page=page,
        per_page=per_page,
    )


@router.get("/tax-readiness")
def get_seller_tax_readiness(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.get_tax_readiness(current_user["id"])


@router.get("/notifications")
def list_seller_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: SellerConsoleServicePort = Depends(get_seller_console_service),
) -> Dict[str, Any]:
    return service.list_notifications(current_user["id"], limit=limit)
