"""Package API routes with backward-compatible plugin aliases."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_package_service
from harness.fora.backend.services.contracts import PackageServicePort
from harness.fora.backend.services.persistence_service import PersistenceService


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


class SubmissionDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected|needs_changes)$")
    reason: str = Field(default="", max_length=2000)


class AppealRequest(BaseModel):
    reason: str = Field(default="", max_length=2000)


class ReviewCreateRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=128)
    rating: int = Field(ge=1, le=5)
    title: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=4000)


class ReviewReportRequest(BaseModel):
    reason: str = Field(default="", max_length=2000)


class ReviewModerationRequest(BaseModel):
    action: str = Field(pattern=r"^(hide|restore|dismiss)$")
    reason: str = Field(default="", max_length=2000)


class ListingModerationRequest(BaseModel):
    action: str = Field(pattern=r"^(suspend|reinstate|delist|takedown)$")
    reason: str = Field(default="", max_length=2000)


def _can_view_listing(
    listing: Dict[str, Any],
    current_user: Dict[str, Any],
) -> bool:
    if bool(current_user.get("is_admin")):
        return True
    user_id = str(current_user.get("id", "")).strip()
    seller_user_id = str(listing.get("seller_user_id", "")).strip()
    if user_id and user_id == seller_user_id:
        return True
    visibility = str(listing.get("visibility", "")).strip().lower()
    approval_state = str(listing.get("approval_state", "")).strip().lower()
    return visibility == "public" and approval_state == "published"


def _paginate_items(
    items: list[Dict[str, Any]],
    *,
    page: int,
    per_page: int,
) -> Dict[str, Any]:
    page_value = max(1, int(page))
    per_page_value = max(1, min(100, int(per_page)))
    start = (page_value - 1) * per_page_value
    end = start + per_page_value
    return {
        "page": page_value,
        "per_page": per_page_value,
        "total": len(items),
        "items": items[start:end],
    }


def _require_runtime_package_admin(current_user: Dict[str, Any]) -> None:
    if bool(current_user.get("is_admin")):
        return
    raise HTTPException(
        status_code=403,
        detail="Admin access is required for runtime package management.",
    )


@router.get("/marketplace")
@legacy_router.get("/marketplace", deprecated=True)
def marketplace(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    if hasattr(service, "_catalog_listings"):
        items = service._catalog_listings(  # type: ignore[attr-defined]
            viewer_user_id=current_user["id"]
        )
        visible = [
            item for item in items if _can_view_listing(item, current_user)
        ]
        user_id = str(current_user.get("id", "")).strip()
        visible.sort(
            key=lambda item: (
                0
                if str(item.get("seller_user_id", "")).strip() == user_id
                else 1,
                str(item.get("id", "")).strip(),
            )
        )
        return _paginate_items(visible, page=page, per_page=per_page)
    payload = service.marketplace(
        page=page,
        per_page=per_page,
        user_id=str(current_user.get("id", "")).strip() or None,
    )
    payload["items"] = [
        item
        for item in payload.get("items", [])
        if isinstance(item, dict) and _can_view_listing(item, current_user)
    ]
    payload["total"] = len(payload["items"])
    return payload


@router.post("/preset/{preset_id}/apply")
@legacy_router.post("/preset/{preset_id}/apply", deprecated=True)
def apply_preset(
    preset_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        _require_runtime_package_admin(current_user)
        return service.apply_preset(
            preset_id,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
@legacy_router.get("", deprecated=True)
def list_plugins(
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    payload = service.list_plugins(
        user_id=str(current_user.get("id", "")).strip() or None
    )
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        plugin = service.get_plugin(
            plugin_id,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
        if not _can_view_listing(plugin, current_user):
            raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found.")
        return plugin
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{plugin_id}/install")
@legacy_router.post("/{plugin_id}/install", deprecated=True)
def install_plugin(
    plugin_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        user_id = str(current_user.get("id", "")).strip()
        plugin = service.get_plugin(plugin_id, user_id=user_id or None)
        is_owner = user_id and user_id == str(plugin.get("seller_user_id", "")).strip()
        is_admin = bool(current_user.get("is_admin"))
        approval_state = str(plugin.get("approval_state", "")).strip().lower()
        if not (is_owner or is_admin):
            if approval_state == "suspended":
                raise HTTPException(
                    status_code=403,
                    detail="Plugin is suspended; new installations are blocked.",
                )
            if not _can_view_listing(plugin, current_user):
                raise HTTPException(
                    status_code=403,
                    detail="Plugin is not currently available for installation.",
                )
            if int(plugin.get("price_cents", 0) or 0) > 0 and not PersistenceService().has_active_entitlement(
                user_id,
                plugin_id,
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Purchase is required before installation.",
                )
        return service.install_plugin(plugin_id, user_id=user_id or None)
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        _require_runtime_package_admin(current_user)
        return service.uninstall_plugin(
            plugin_id,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        _require_runtime_package_admin(current_user)
        return service.enable_plugin(
            plugin_id,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        _require_runtime_package_admin(current_user)
        return service.disable_plugin(
            plugin_id,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{plugin_id}/rollback")
@legacy_router.post("/{plugin_id}/rollback", deprecated=True)
def rollback_plugin(
    plugin_id: str,
    version: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        _require_runtime_package_admin(current_user)
        return service.rollback_plugin(
            plugin_id,
            version=version,
            user_id=str(current_user.get("id", "")).strip() or None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/seller/listings")
def list_seller_listings(
    status: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.list_seller_plugins(user_id=current_user["id"], status=status)  # type: ignore[attr-defined]
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{plugin_id}/submit")
def submit_plugin_for_review(
    plugin_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.submit_plugin_for_review(plugin_id, user_id=current_user["id"])  # type: ignore[attr-defined]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{plugin_id}/moderation-feedback")
def get_moderation_feedback(
    plugin_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.get_plugin_moderation_feedback(plugin_id, user_id=current_user["id"])  # type: ignore[attr-defined]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{plugin_id}/appeal")
def request_listing_appeal(
    plugin_id: str,
    payload: AppealRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.request_plugin_appeal(  # type: ignore[attr-defined]
            plugin_id,
            user_id=current_user["id"],
            reason=payload.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{plugin_id}/reviews")
def submit_review(
    plugin_id: str,
    payload: ReviewCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.submit_review(  # type: ignore[attr-defined]
            current_user["id"],
            plugin_id,
            payload.model_dump(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{plugin_id}/reviews")
def list_reviews(
    plugin_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    del current_user
    try:
        return service.list_plugin_reviews(plugin_id)  # type: ignore[attr-defined]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reviews/{review_id}/report")
def report_review(
    review_id: str,
    payload: ReviewReportRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.report_review(  # type: ignore[attr-defined]
            current_user["id"],
            review_id,
            payload.model_dump(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/admin/submissions")
def list_pending_submissions(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.list_pending_submissions(  # type: ignore[attr-defined]
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            page=page,
            per_page=per_page,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/admin/submissions/{submission_id}/review")
def review_submission(
    submission_id: str,
    payload: SubmissionDecisionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.review_package_submission(  # type: ignore[attr-defined]
            submission_id,
            payload.decision,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/admin/review-reports")
def list_review_reports(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.list_review_reports(  # type: ignore[attr-defined]
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            page=page,
            per_page=per_page,
            status=status,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/admin/reviews/{review_id}/moderate")
def moderate_review(
    review_id: str,
    payload: ReviewModerationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.moderate_plugin_review(  # type: ignore[attr-defined]
            review_id,
            payload.action,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/admin/listings/{plugin_id}/moderate")
def moderate_listing(
    plugin_id: str,
    payload: ListingModerationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: PackageServicePort = Depends(get_package_service),
) -> Dict[str, Any]:
    try:
        return service.moderate_plugin_listing(  # type: ignore[attr-defined]
            plugin_id,
            payload.action,
            user_id=current_user["id"],
            is_admin=bool(current_user.get("is_admin")),
            reason=payload.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

