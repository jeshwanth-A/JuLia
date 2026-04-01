"""Runtime backbone API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from dev.backend.services.container import get_runtime_backbone_service
from dev.backend.services.contracts import RuntimeBackboneServicePort


router = APIRouter(
    prefix="/api/runtime",
    tags=["runtime"],
    route_class=ErrorHandlingRoute,
)


class FileMetadataPatchRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    role: str | None = None
    favorite: bool | None = None
    archived: bool | None = None


class VisionCreateRequest(BaseModel):
    kind: str | None = None
    title: str | None = None
    source: str = "local"
    location: str | None = None
    preview: str | None = None
    description: str = ""
    notes: str = ""
    tags: list[str] = Field(default_factory=list)
    role: str = "reference"
    thumbnail_ref: str = ""
    favorite: bool = False
    archived: bool = False
    query_id: str | None = None
    parent_vision_id: str | None = None
    source_file_id: str | None = None
    source_tool_name: str = ""


class VisionMetadataPatchRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    role: str | None = None
    preview: str | None = None
    thumbnail_ref: str | None = None
    favorite: bool | None = None
    archived: bool | None = None


class PromoteFileRequest(BaseModel):
    kind: str | None = None
    title: str | None = None
    source: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    role: str | None = None
    thumbnail_ref: str | None = None
    favorite: bool | None = None
    archived: bool | None = None
    query_id: str | None = None
    parent_vision_id: str | None = None


class ViewStatePatchRequest(BaseModel):
    state: Dict[str, Any] = Field(default_factory=dict)
    activate: bool = True
    commit_template: bool = False


class SaveViewRequest(BaseModel):
    name: str | None = None
    description: str = ""
    view_id: str | None = None
    view_type: str | None = None
    state: Dict[str, Any] | None = None


class UpdateSavedViewRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    view_type: str | None = None
    state: Dict[str, Any] | None = None


class ActionApprovalRequest(BaseModel):
    approved: bool = True


@router.get("/capability-matrix")
def get_capability_matrix(
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_capability_matrix()


@router.get("/confirmation-policy")
def get_confirmation_policy(
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_confirmation_policy()


@router.get("/view-state")
def get_view_state(
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_view_state()


@router.patch("/view-state")
def update_view_state(
    payload: ViewStatePatchRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.update_view_state(payload.model_dump(exclude_none=True))


@router.get("/views")
def list_saved_views(
    limit: int = Query(default=50, ge=1, le=200),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_saved_views(limit=limit)


@router.post("/views")
def save_view(
    payload: SaveViewRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.save_view(payload.model_dump(exclude_none=True))


@router.get("/views/{view_id}")
def get_saved_view(
    view_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_saved_view(view_id)


@router.patch("/views/{view_id}")
def update_saved_view(
    view_id: str,
    payload: UpdateSavedViewRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.update_saved_view(view_id, payload.model_dump(exclude_none=True))


@router.delete("/views/{view_id}")
def delete_saved_view(
    view_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_saved_view(view_id)


@router.post("/views/{view_id}/apply")
def apply_saved_view(
    view_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.apply_saved_view(view_id)


@router.get("/files")
def list_files(
    limit: int = Query(default=50, ge=1, le=200),
    role: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_files(limit=limit, role=role, favorite=favorite)


@router.get("/files/{file_id}")
def get_file(
    file_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_file(file_id)


@router.patch("/files/{file_id}")
def update_file(
    file_id: str,
    payload: FileMetadataPatchRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.update_file(file_id, payload.model_dump(exclude_none=True))


@router.delete("/files/{file_id}")
def delete_file(
    file_id: str,
    delete_file: bool = Query(default=True),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_file(file_id, delete_file=delete_file)


@router.post("/files/{file_id}/promote-to-vision")
def promote_file_to_vision(
    file_id: str,
    payload: PromoteFileRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.promote_file_to_vision(
        file_id,
        payload.model_dump(exclude_none=True),
    )


@router.get("/action-logs")
def list_action_logs(
    limit: int = Query(default=50, ge=1, le=200),
    tool_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
    job_id: str | None = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_action_logs(
        limit=limit,
        tool_name=tool_name,
        status=status,
        job_id=job_id,
    )


@router.get("/action-logs/{action_id}")
def get_action_log(
    action_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_action_log(action_id)


@router.post("/action-logs/{action_id}/approve")
def approve_action_log(
    action_id: str,
    payload: ActionApprovalRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.approve_action_log(action_id, approved=payload.approved)


@router.get("/job-checkpoints/{job_id}")
def list_job_checkpoints(
    job_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_job_checkpoints(job_id)


@router.get("/job-checkpoints/record/{checkpoint_id}")
def get_job_checkpoint(
    checkpoint_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_job_checkpoint(checkpoint_id)


@router.get("/work-items")
def list_work_items(
    limit: int = Query(default=50, ge=1, le=200),
    status: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_work_items(limit=limit, status=status, kind=kind)


@router.get("/work-items/{work_item_id}")
def get_work_item(
    work_item_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_work_item(work_item_id)


@router.get("/visions")
def list_visions(
    limit: int = Query(default=50, ge=1, le=200),
    kind: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_visions(limit=limit, kind=kind, favorite=favorite)


@router.post("/visions")
def create_vision(
    payload: VisionCreateRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.create_vision(payload.model_dump(exclude_none=True))


@router.get("/visions/{vision_id}")
def get_vision(
    vision_id: str,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_vision(vision_id)


@router.patch("/visions/{vision_id}")
def update_vision(
    vision_id: str,
    payload: VisionMetadataPatchRequest,
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.update_vision(vision_id, payload.model_dump(exclude_none=True))


@router.delete("/visions/{vision_id}")
def delete_vision(
    vision_id: str,
    delete_file: bool = Query(default=True),
    _: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_vision(vision_id, delete_file=delete_file)
