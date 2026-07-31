"""Project and conversation API routes."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user
from dev.backend.services.container import get_project_service
from dev.backend.services.contracts import ProjectServicePort


router = APIRouter(
    prefix="/api/projects",
    tags=["projects"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class CreateProjectRequest(BaseModel):
    name: str
    model_type: str | None = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    state: Dict[str, Any] = Field(default_factory=dict)


class UpdateProjectRequest(BaseModel):
    name: str | None = None
    model_type: str | None = None
    parameters: Dict[str, Any] | None = None
    state: Dict[str, Any] | None = None


class SaveProjectRequest(BaseModel):
    name: str | None = None


class CreateConversationRequest(BaseModel):
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    summary: str = ""


class AppendConversationRequest(BaseModel):
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    summary: str | None = None


def _payload(model: BaseModel) -> Dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_none=True)
    return model.dict(exclude_none=True)


@router.get("")
def list_projects(
    include_archived: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return service.list_projects(
            current_user["id"], include_archived=include_archived
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("")
def create_project(
    payload: CreateProjectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        project = service.create_project(
            user_id=current_user["id"],
            name=payload.name,
            model_type=payload.model_type,
            parameters=payload.parameters,
            state=payload.state,
        )
        return {"project": project}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/{project_id}")
def get_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return {"project": service.get_project(current_user["id"], project_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.patch("/{project_id}")
def update_project(
    project_id: str,
    payload: UpdateProjectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        project = service.update_project(
            user_id=current_user["id"],
            project_id=project_id,
            changes=_payload(payload),
        )
        return {"project": project}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.delete("/{project_id}")
def delete_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return service.delete_project(current_user["id"], project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{project_id}/duplicate")
def duplicate_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        project = service.duplicate_project(current_user["id"], project_id)
        return {"project": project}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{project_id}/archive")
def archive_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        project = service.archive_project(current_user["id"], project_id)
        return {"project": project}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{project_id}/save")
def save_project(
    project_id: str,
    payload: SaveProjectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        project = service.save_runtime_state(
            user_id=current_user["id"],
            project_id=project_id,
            name=payload.name,
        )
        return {"project": project}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{project_id}/load")
def load_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return service.load_project(current_user["id"], project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/{project_id}/conversations")
def list_conversations(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return service.list_conversations(current_user["id"], project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/{project_id}/conversations/{conversation_id}")
def get_conversation(
    project_id: str,
    conversation_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        get_conversation_fn = getattr(service, "get_conversation", None)
        if not callable(get_conversation_fn):
            # Fallback for older service ports: list and filter.
            listed = service.list_conversations(current_user["id"], project_id)
            rows = list(listed.get("conversations") or [])
            match = next(
                (
                    row
                    for row in rows
                    if isinstance(row, dict)
                    and str(row.get("id") or "") == str(conversation_id)
                ),
                None,
            )
            if match is None:
                raise KeyError(f"Unknown conversation '{conversation_id}'")
            return {"conversation": match}
        conversation = get_conversation_fn(
            current_user["id"], project_id, conversation_id
        )
        return {"conversation": conversation}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{project_id}/conversations")
def create_conversation(
    project_id: str,
    payload: CreateConversationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        conversation = service.create_conversation(
            user_id=current_user["id"],
            project_id=project_id,
            messages=payload.messages,
            summary=payload.summary,
        )
        return {"conversation": conversation}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.patch("/{project_id}/conversations/{conversation_id}")
def append_conversation(
    project_id: str,
    conversation_id: str,
    payload: AppendConversationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        conversation = service.append_conversation_messages(
            user_id=current_user["id"],
            project_id=project_id,
            conversation_id=conversation_id,
            messages=payload.messages,
            summary=payload.summary,
        )
        return {"conversation": conversation}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/{project_id}/export")
def export_project(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return service.export_project_bundle(current_user["id"], project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/exports/{file_name}")
def download_project_export(
    file_name: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ProjectServicePort = Depends(get_project_service),
) -> FileResponse:
    try:
        target = service.resolve_project_export_file(current_user["id"], file_name)
        return FileResponse(path=str(target), filename=target.name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


