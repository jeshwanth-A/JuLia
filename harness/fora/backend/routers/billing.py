"""Billing API routes (Stripe + subscription scaffolding)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_billing_service, get_package_service
from harness.fora.backend.services.contracts import BillingServicePort, PackageServicePort


router = APIRouter(
    prefix="/api/billing",
    tags=["billing"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)

webhook_router = APIRouter(
    prefix="/api/billing",
    tags=["billing"],
    route_class=ErrorHandlingRoute,
)


class StartSubscriptionRequest(BaseModel):
    plan_id: str = "gpu-pro"


class SellerOnboardingRequest(BaseModel):
    pass


def _marketplace_plugin(
    package_service: PackageServicePort, plugin_id: str
) -> Dict[str, Any]:
    try:
        return dict(package_service.get_plugin(plugin_id))
    except KeyError as exc:
        raise KeyError(f"Plugin '{plugin_id}' not found in marketplace.") from exc


@router.get("/subscription")
def get_subscription(
    current_user: Dict[str, Any] = Depends(get_current_user),
    billing_service: BillingServicePort = Depends(get_billing_service),
) -> Dict[str, Any]:
    try:
        return billing_service.get_subscription(current_user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/subscription")
def start_subscription(
    payload: StartSubscriptionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    billing_service: BillingServicePort = Depends(get_billing_service),
) -> Dict[str, Any]:
    try:
        return billing_service.start_subscription(
            user_id=current_user["id"],
            plan_id=payload.plan_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.delete("/subscription")
def cancel_subscription(
    current_user: Dict[str, Any] = Depends(get_current_user),
    billing_service: BillingServicePort = Depends(get_billing_service),
) -> Dict[str, Any]:
    try:
        return billing_service.cancel_subscription(current_user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/seller/onboarding")
def get_seller_onboarding(
    current_user: Dict[str, Any] = Depends(get_current_user),
    billing_service: BillingServicePort = Depends(get_billing_service),
) -> Dict[str, Any]:
    try:
        return billing_service.get_seller_onboarding(current_user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/seller/onboarding")
def create_seller_onboarding(
    _payload: SellerOnboardingRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    billing_service: BillingServicePort = Depends(get_billing_service),
) -> Dict[str, Any]:
    try:
        return billing_service.create_seller_onboarding(current_user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/packages/{plugin_id}/checkout")
@router.post("/plugins/{plugin_id}/checkout", deprecated=True)
def checkout_plugin(
    plugin_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    billing_service: BillingServicePort = Depends(get_billing_service),
    package_service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    token = str(plugin_id).strip()
    if not token:
        raise HTTPException(status_code=400, detail="plugin_id is required.")
    try:
        plugin = _marketplace_plugin(package_service, token)
        approval_state = str(plugin.get("approval_state", "")).strip().lower()
        if approval_state != "published":
            raise HTTPException(
                status_code=403,
                detail=f"Plugin '{token}' is not currently approved for purchase.",
            )
        amount_cents = int(plugin.get("price_cents", 0))
        if amount_cents <= 0:
            raise ValueError(f"Plugin '{token}' is free and does not require checkout.")
        return billing_service.create_plugin_checkout(
            user_id=current_user["id"],
            plugin_id=token,
            plugin_name=str(plugin.get("name", token)),
            amount_cents=amount_cents,
            currency=str(plugin.get("currency", "usd")),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@webhook_router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    billing_service: BillingServicePort = Depends(get_billing_service),
) -> Dict[str, Any]:
    payload = await request.body()
    try:
        return billing_service.process_webhook(
            payload=payload,
            signature=stripe_signature,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
