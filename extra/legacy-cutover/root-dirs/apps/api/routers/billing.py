"""Billing API routes (Stripe + subscription scaffolding)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user
from dev.backend.services.container import get_billing_service, get_package_service
from dev.backend.services.contracts import BillingServicePort, PackageServicePort


router = APIRouter(
    prefix="/api/billing",
    tags=["billing"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class StartSubscriptionRequest(BaseModel):
    plan_id: str = "gpu-pro"


def _marketplace_plugin(package_service: PackageServicePort, plugin_id: str) -> Dict[str, Any]:
    payload = package_service.marketplace(page=1, per_page=500)
    for item in payload.get("items", []):
        if str(item.get("id", "")).strip() == plugin_id:
            return dict(item)
    raise KeyError(f"Plugin '{plugin_id}' not found in marketplace.")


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

