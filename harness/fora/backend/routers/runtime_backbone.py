"""Runtime backbone API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user_or_dev
from harness.fora.backend.services.container import get_runtime_backbone_service
from harness.fora.backend.services.contracts import RuntimeBackboneServicePort
from harness.fora.backend.services.runtime_backbone_service import RuntimeResourceServiceError


router = APIRouter(
    prefix="/api/runtime",
    tags=["runtime"],
    route_class=ErrorHandlingRoute,
)


def _resource_error_response(exc: RuntimeResourceServiceError) -> JSONResponse:
    payload = exc.to_dict()
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": payload, "error": payload},
    )


class FileMetadataPatchRequest(BaseModel):
    project_id: str | None = None
    path: str | None = None
    title: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    role: str | None = None
    favorite: bool | None = None
    archived: bool | None = None


class FileCreateRequest(BaseModel):
    project_id: str | None = None
    path: str | None = None
    filename: str | None = None
    content: str | None = None
    content_base64: str | None = None
    media_type: str | None = None
    source: str | None = "local"
    title: str | None = None
    description: str | None = None
    notes: str | None = None
    tags: list[str] | None = None
    role: str | None = None
    favorite: bool | None = None
    archived: bool | None = None
    query_id: str | None = None
    related_vision_ids: list[str] | None = None
    source_tool_name: str | None = None


class FileContentUpdateRequest(BaseModel):
    project_id: str | None = None
    content: str


class FileTransferRequest(BaseModel):
    source_project_id: str | None = None
    target_project_id: str
    path: str | None = None
    mode: str = "copy"


class RunnableFileRunRequest(BaseModel):
    project_id: str
    args: list[str] | None = None
    stdin: str | None = None
    timeout_seconds: int | None = None
    working_directory: str | None = None


class RunCreateRequest(BaseModel):
    project_id: str
    name: str
    command: str
    launch_type: str = "terminal"
    setup: str | None = None
    on_setup: str | None = None
    start: bool | None = None

class RunUpdateRequest(BaseModel):
    project_id: str | None = None
    name: str | None = None
    command: str | None = None
    launch_type: str | None = None
    setup: str | None = None
    on_setup: str | None = None

class RunExecuteRequest(BaseModel):
    project_id: str
    timeout_seconds: int | None = None
    approve_setup: bool | None = None


class RunStopRequest(BaseModel):
    project_id: str


class VisionCreateRequest(BaseModel):
    project_id: str | None = None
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
    project_id: str | None = None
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
    project_id: str | None = None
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
    project_id: str | None = None
    state: Dict[str, Any] = Field(default_factory=dict)
    activate: bool = True
    commit_template: bool = False


class SaveViewRequest(BaseModel):
    project_id: str | None = None
    name: str | None = None
    description: str = ""
    view_id: str | None = None
    view_type: str | None = None
    state: Dict[str, Any] | None = None


class UpdateSavedViewRequest(BaseModel):
    project_id: str | None = None
    name: str | None = None
    description: str | None = None
    view_type: str | None = None
    state: Dict[str, Any] | None = None


class ActionApprovalRequest(BaseModel):
    project_id: str | None = None
    approved: bool = True


class WorkItemPatchRequest(BaseModel):
    project_id: str | None = None
    title: str | None = None
    status: str | None = None
    query_text: str | None = None
    content: str | None = None
    tags: list[str] | None = None
    clarifying_questions: list[str] | None = None
    test_proposals: list[Dict[str, Any]] | None = None
    custom_tests: list[Dict[str, Any]] | None = None
    steps: list[Dict[str, Any]] | None = None
    related_vision_ids: list[str] | None = None
    related_file_ids: list[str] | None = None
    related_tool_ids: list[str] | None = None
    related_action_ids: list[str] | None = None
    task: Dict[str, Any] | None = None
    response_interaction: Dict[str, Any] | None = None


@router.get("/capability-matrix")
def get_capability_matrix(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_capability_matrix(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/confirmation-policy")
def get_confirmation_policy(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_confirmation_policy(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/view-state")
def get_view_state(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_view_state(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.patch("/view-state")
def update_view_state(
    payload: ViewStatePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.update_view_state(
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.get("/workspace-state")
def get_workspace_state(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_view_state(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.patch("/workspace-state")
def update_workspace_state(
    payload: ViewStatePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.update_view_state(
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.get("/views")
def list_saved_views(
    limit: int = Query(default=50, ge=1, le=200),
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_saved_views(
        limit=limit,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/views")
def save_view(
    payload: SaveViewRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.save_view(
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.get("/views/{view_id}")
def get_saved_view(
    view_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_saved_view(
        view_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.patch("/views/{view_id}")
def update_saved_view(
    view_id: str,
    payload: UpdateSavedViewRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.update_saved_view(
        view_id,
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.delete("/views/{view_id}")
def delete_saved_view(
    view_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_saved_view(
        view_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/views/{view_id}/apply")
def apply_saved_view(
    view_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.apply_saved_view(
        view_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/files")
def list_files(
    limit: int = Query(default=50, ge=1, le=500),
    project_id: str | None = Query(default=None),
    role: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_files(
        limit=limit,
        role=role,
        favorite=favorite,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/files")
def create_file(
    payload: FileCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.create_file(
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.get("/files/{file_id}")
def get_file(
    file_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_file(
        file_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/files/{file_id}/download")
def download_file(
    file_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> FileResponse:
    target, filename, media_type = service.resolve_file_download(
        file_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )
    return FileResponse(
        path=str(target),
        filename=filename,
        media_type=media_type or "application/octet-stream",
    )


@router.get("/files/{file_id}/content")
def get_file_content(
    file_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    try:
        return service.get_file_content(
            file_id,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
    except RuntimeResourceServiceError as exc:
        return _resource_error_response(exc)


@router.put("/files/{file_id}/content")
def update_file_content(
    file_id: str,
    payload: FileContentUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    request = payload.model_dump(exclude_none=True)
    try:
        return service.update_file_content(
            file_id,
            request,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=request.get("project_id"),
        )
    except RuntimeResourceServiceError as exc:
        return _resource_error_response(exc)


@router.get("/files/{file_id}/preview")
def get_file_preview(
    file_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    try:
        return service.get_file_preview(
            file_id,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        )
    except RuntimeResourceServiceError as exc:
        return _resource_error_response(exc)


@router.patch("/files/{file_id}")
def update_file(
    file_id: str,
    payload: FileMetadataPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.update_file(
        file_id,
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.delete("/files/{file_id}")
def delete_file(
    file_id: str,
    project_id: str | None = Query(default=None),
    delete_file: bool = Query(default=True),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_file(
        file_id,
        delete_file=delete_file,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/files/{file_id}/transfer")
def transfer_file(
    file_id: str,
    payload: FileTransferRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.transfer_file(
        file_id,
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
    )


@router.get("/runnable-files")
def list_runnable_files(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_runnable_files(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/runnable-files/{runnable_file_id}/run")
def run_runnable_file(
    runnable_file_id: str,
    payload: RunnableFileRunRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    request = payload.model_dump(exclude_none=True)
    try:
        return service.run_runnable_file(
            runnable_file_id,
            request,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=request.get("project_id"),
        )
    except RuntimeResourceServiceError as exc:
        return _resource_error_response(exc)


@router.get("/runs")
def list_runs(
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_runs(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/runs")
def create_run(
    payload: RunCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.create_run(
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.patch("/runs/{run_id}")
def update_run(
    run_id: str,
    payload: RunUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    request = payload.model_dump(exclude_none=True)
    try:
        return service.update_run(
            run_id,
            request,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=request.get("project_id"),
        )
    except RuntimeResourceServiceError as exc:
        return _resource_error_response(exc)


@router.delete("/runs/{run_id}")
def delete_run(
    run_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_run(
        run_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/runs/{run_id}/execute")
def execute_run(
    run_id: str,
    payload: RunExecuteRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    request = payload.model_dump(exclude_none=True)
    try:
        return service.execute_run(
            run_id,
            request,
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=request.get("project_id"),
        )
    except RuntimeResourceServiceError as exc:
        return _resource_error_response(exc)


@router.post("/runs/{run_id}/stop")
def stop_run(
    run_id: str,
    payload: RunStopRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    return service.stop_run(
        run_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=payload.project_id,
    )


@router.get("/runs/{run_id}/status")
def get_run_status(
    run_id: str,
    project_id: str = Query(...),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Any:
    return service.get_run_status(
        run_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/files/{file_id}/promote-to-vision")
def promote_file_to_vision(
    file_id: str,
    payload: PromoteFileRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.promote_file_to_vision(
        file_id,
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.get("/action-logs")
def list_action_logs(
    limit: int = Query(default=50, ge=1, le=200),
    tool_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
    job_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_action_logs(
        limit=limit,
        tool_name=tool_name,
        status=status,
        job_id=job_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/action-logs/{action_id}")
def get_action_log(
    action_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_action_log(
        action_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/action-logs/{action_id}/approve")
def approve_action_log(
    action_id: str,
    payload: ActionApprovalRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.approve_action_log(
        action_id,
        approved=payload.approved,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=payload.project_id,
    )


@router.get("/job-checkpoints/{job_id}")
def list_job_checkpoints(
    job_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_job_checkpoints(
        job_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/job-checkpoints/record/{checkpoint_id}")
def get_job_checkpoint(
    checkpoint_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_job_checkpoint(
        checkpoint_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/work-items")
def list_work_items(
    limit: int = Query(default=50, ge=1, le=200),
    status: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_work_items(
        limit=limit,
        status=status,
        kind=kind,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/work-items/{work_item_id}")
def get_work_item(
    work_item_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_work_item(
        work_item_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.patch("/work-items/{work_item_id}")
def update_work_item(
    work_item_id: str,
    payload: WorkItemPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.update_work_item(
        work_item_id,
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.delete("/work-items/{work_item_id}")
def delete_work_item(
    work_item_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_work_item(
        work_item_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.get("/visions")
def list_visions(
    limit: int = Query(default=50, ge=1, le=200),
    kind: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.list_visions(
        limit=limit,
        kind=kind,
        favorite=favorite,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.post("/visions")
def create_vision(
    payload: VisionCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.create_vision(
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.get("/visions/{vision_id}")
def get_vision(
    vision_id: str,
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.get_vision(
        vision_id,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )


@router.patch("/visions/{vision_id}")
def update_vision(
    vision_id: str,
    payload: VisionMetadataPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    request = payload.model_dump(exclude_none=True)
    return service.update_vision(
        vision_id,
        request,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=request.get("project_id"),
    )


@router.delete("/visions/{vision_id}")
def delete_vision(
    vision_id: str,
    delete_file: bool = Query(default=True),
    project_id: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: RuntimeBackboneServicePort = Depends(get_runtime_backbone_service),
) -> Dict[str, Any]:
    return service.delete_vision(
        vision_id,
        delete_file=delete_file,
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
    )
