"""Admin backoffice API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user
from dev.backend.services.container import get_admin_backoffice_service
from dev.backend.services.contracts import AdminBackofficeServicePort


router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class SubmissionDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected|needs_changes)$")
    reason: str = Field(default="", max_length=2000)


class SellerManageRequest(BaseModel):
    action: str = Field(pattern=r"^(approve|suspend|reinstate)$")
    reason: str = Field(default="", max_length=2000)


class RefundProcessRequest(BaseModel):
    decision: str = Field(pattern=r"^(approve|deny)$")
    reason: str = Field(default="", max_length=2000)


class DisputeManageRequest(BaseModel):
    action: str = Field(pattern=r"^(submit_evidence|resolve_won|resolve_lost)$")
    reason: str = Field(default="", max_length=2000)
    evidence: Dict[str, Any] = Field(default_factory=dict)


class ReviewModerationRequest(BaseModel):
    action: str = Field(pattern=r"^(hide|restore|dismiss)$")
    reason: str = Field(default="", max_length=2000)


class EntitlementRepairRequest(BaseModel):
    buyer_user_id: str = Field(min_length=1, max_length=128)
    listing_id: str = Field(min_length=1, max_length=128)
    action: str = Field(pattern=r"^(grant|revoke|replay)$")
    reason: str = Field(default="", max_length=2000)


class EmergencyListingActionRequest(BaseModel):
    action: str = Field(pattern=r"^(suspend|reinstate|delist|takedown)$")
    reason: str = Field(default="", max_length=2000)


class AccountOperationsPatchRequest(BaseModel):
    plan_tier: str | None = Field(default=None, max_length=32)
    billing_status: str | None = Field(default=None, max_length=32)
    abuse_state: str | None = Field(default=None, max_length=32)
    abuse_reason: str | None = Field(default=None, max_length=2000)
    quota_overrides: Dict[str, Any] | None = None
    upload_policy_overrides: Dict[str, Any] | None = None


class UsageRepairRequest(BaseModel):
    storage_used_bytes: int | None = Field(default=None, ge=0)
    active_project_count: int | None = Field(default=None, ge=0)
    daily_upload_bytes: int | None = Field(default=None, ge=0)
    recompute: bool = False


def _map_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    raise HTTPException(status_code=500, detail="Internal server error.")


@router.get("/submissions")
def list_pending_submissions(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.list_pending_submissions(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        page=page,
        per_page=per_page,
    )


@router.post("/submissions/{submission_id}/review")
def review_submission(
    submission_id: str,
    payload: SubmissionDecisionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.review_submission(
            submission_id,
            payload.decision,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.post("/sellers/{seller_id}/manage")
def manage_seller(
    seller_id: str,
    payload: SellerManageRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.manage_seller(
            seller_id,
            payload.action,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.get("/refunds")
def list_refunds(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.list_refunds(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        page=page,
        per_page=per_page,
        status=status,
    )


@router.post("/refunds/{refund_case_id}/process")
def process_refund(
    refund_case_id: str,
    payload: RefundProcessRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.process_refund(
            refund_case_id,
            payload.decision,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.get("/disputes")
def list_disputes(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.list_disputes(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        page=page,
        per_page=per_page,
        status=status,
    )


@router.post("/disputes/{dispute_case_id}/manage")
def manage_dispute(
    dispute_case_id: str,
    payload: DisputeManageRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.manage_dispute(
            dispute_case_id,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            action=payload.action,
            evidence=payload.evidence,
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.get("/review-reports")
def list_review_reports(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.list_review_reports(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        page=page,
        per_page=per_page,
        status=status,
    )


@router.post("/reviews/{review_id}/moderate")
def moderate_review(
    review_id: str,
    payload: ReviewModerationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.moderate_review(
            review_id,
            payload.action,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.get("/finance/reconciliation")
def get_finance_reconciliation(
    run_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.get_finance_reconciliation(
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            run_id=run_id,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.post("/finance/reconciliation/run")
def run_finance_reconciliation(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.run_finance_reconciliation(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
    )


@router.get("/support/orders/{order_id}")
def lookup_order(
    order_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.lookup_order(
            order_id,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.post("/support/entitlements/repair")
def repair_entitlement(
    payload: EntitlementRepairRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.repair_entitlement(
            payload.buyer_user_id,
            payload.listing_id,
            payload.action,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.post("/support/listings/{plugin_id}/emergency-action")
def emergency_listing_action(
    plugin_id: str,
    payload: EmergencyListingActionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    try:
        return service.emergency_listing_action(
            plugin_id,
            payload.action,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except Exception as exc:
        raise _map_errors(exc) from exc


@router.get("/platform-health")
def get_platform_health(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.get_platform_health(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
    )


@router.get("/audit")
def export_audit(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=100, ge=1, le=200),
    actor_id: str | None = Query(default=None),
    action_type: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.export_audit(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        page=page,
        per_page=per_page,
        actor_id=actor_id,
        action_type=action_type,
    )


@router.get("/notifications")
def list_admin_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.list_notifications(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        limit=limit,
    )


@router.get("/accounts/abuse-queue")
def list_abuse_queue(
    state: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.list_abuse_queue(
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        state=state,
        page=page,
        per_page=per_page,
    )


@router.get("/accounts/{target_user_id}")
def get_account_operations(
    target_user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.get_account_operations(
        target_user_id,
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
    )


@router.patch("/accounts/{target_user_id}")
def update_account_operations(
    target_user_id: str,
    payload: AccountOperationsPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.update_account_operations(
        target_user_id,
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        changes=payload.model_dump(exclude_none=True),
    )


@router.post("/accounts/{target_user_id}/storage-cleanup")
def cleanup_storage(
    target_user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.cleanup_storage(
        target_user_id,
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
    )


@router.post("/accounts/{target_user_id}/usage-repair")
def repair_usage(
    target_user_id: str,
    payload: UsageRepairRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AdminBackofficeServicePort = Depends(get_admin_backoffice_service),
) -> Dict[str, Any]:
    return service.repair_usage(
        target_user_id,
        user_id=current_user["id"],
        is_admin=bool(current_user.get("is_admin")),
        changes=payload.model_dump(exclude_none=True),
    )
