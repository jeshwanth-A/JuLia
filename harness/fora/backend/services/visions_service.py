"""Vision API service."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.marketplace_account_service import (
    get_scoped_context_store,
    get_user_runtime_scope,
)
from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.vision_source_service import (
    resolve_managed_vision_location,
)
from system.storage.context_store import ContextStore


def _normalize_project_id(project_id: Any) -> str | None:
    token = str(project_id or "").strip()
    return token or None


def _normalize_user_id(user_id: Any) -> str | None:
    token = str(user_id or "").strip()
    return token or None


def _coerce_string_list(values: Any) -> list[str] | None:
    if values is None:
        return None
    if isinstance(values, str):
        candidates = values.split(",")
    elif isinstance(values, (list, tuple, set)):
        candidates = list(values)
    else:
        raise ValueError("Expected a list of strings.")
    return sorted({str(item).strip() for item in candidates if str(item).strip()})


class VisionsService:
    def __init__(self) -> None:
        self._persistence = PersistenceService()

    def _runtime(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Any:
        normalized_user_id = _normalize_user_id(user_id)
        normalized_project_id = _normalize_project_id(project_id)
        try:
            return get_runtime(
                user_id=normalized_user_id,
                project_id=normalized_project_id,
            )
        except TypeError as exc:
            detail = str(exc)
            if "unexpected keyword" not in detail and "positional argument" not in detail:
                raise
            return get_runtime()

    def _ensure_project_access(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> None:
        effective_user_id = _normalize_user_id(user_id)
        effective_project_id = _normalize_project_id(project_id)
        if effective_user_id is None or effective_project_id is None:
            return
        owner_id = self._persistence.find_project_owner(effective_project_id)
        if owner_id is not None and owner_id != effective_user_id:
            raise KeyError(f"Unknown project '{effective_project_id}'")

    def _context_store(
        self,
        runtime: Any,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> ContextStore:
        effective_user_id = _normalize_user_id(user_id)
        effective_project_id = _normalize_project_id(project_id)
        base_store = runtime.tool_manager.context_store
        if effective_user_id is not None:
            if (
                getattr(runtime, "user_id", None) == effective_user_id
                and isinstance(base_store, ContextStore)
                and base_store.project_id == effective_project_id
            ):
                return base_store
            return get_scoped_context_store(
                effective_user_id,
                project_id=effective_project_id,
            )
        if base_store.project_id == effective_project_id:
            return base_store
        return ContextStore(root=base_store.root, project_id=effective_project_id)

    def _serialize_vision(self, record: Any) -> Dict[str, Any]:
        payload = record.to_dict()
        if getattr(record, "source_file_id", None):
            payload["file_id"] = record.source_file_id
        return payload

    def list_visions(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        favorite: bool | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            rows = store.list_vision_records(
                limit=max(1, min(int(limit or 50), 200)),
                kind=kind,
                favorite=favorite,
            )
            return {
                "count": len(rows),
                "visions": [self._serialize_vision(row) for row in rows],
            }

    def get_vision(
        self,
        vision_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(vision_id).strip()
        if not token:
            raise ValueError("vision_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_vision_record(token)
            if record is None:
                raise KeyError(f"Unknown vision '{token}'")
            return self._serialize_vision(record)

    def create_vision(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        source_file_id = str(request.get("source_file_id", "")).strip()
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or request.get("project_id"),
        )
        with runtime.lock:
            effective_user_id = _normalize_user_id(user_id)
            effective_project_id = project_id or request.get("project_id")
            self._ensure_project_access(
                user_id=user_id,
                project_id=effective_project_id,
            )
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            if source_file_id:
                asset = store.promote_file_to_vision(
                    source_file_id,
                    kind=str(request.get("kind", "")).strip() or None,
                    title=str(request.get("title", "")).strip(),
                    source=str(request.get("source", "local") or "local"),
                    description=(
                        str(request.get("description"))
                        if request.get("description") is not None
                        else None
                    ),
                    notes=(
                        str(request.get("notes"))
                        if request.get("notes") is not None
                        else None
                    ),
                    tags=_coerce_string_list(request.get("tags")),
                    role=(
                        str(request.get("role")).strip()
                        if request.get("role") is not None
                        else None
                    ),
                    query_id=str(request.get("query_id", "")).strip() or None,
                    parent_vision_id=str(request.get("parent_vision_id", "")).strip()
                    or None,
                    thumbnail_ref=str(request.get("thumbnail_ref", "") or ""),
                    favorite=(
                        bool(request.get("favorite"))
                        if request.get("favorite") is not None
                        else None
                    ),
                    archived=(
                        bool(request.get("archived"))
                        if request.get("archived") is not None
                        else None
                    ),
                    source_tool_name=str(
                        request.get("source_tool_name", "") or "create_vision"
                    ),
                    audit_actor=audit_actor,
                )
                record = store.get_vision_record(asset.id)
                if record is None:
                    raise RuntimeError(f"Failed to persist vision '{asset.id}'")
                response = self._serialize_vision(record)
                response["file_id"] = source_file_id
                return response

            location = str(request.get("location", "")).strip()
            if not location:
                raise ValueError("location or source_file_id is required.")

            resolved_location, normalized_location = resolve_managed_vision_location(
                store,
                location,
                working_dir=(
                    get_user_runtime_scope(effective_user_id).working_dir
                    if effective_user_id is not None
                    else runtime.workspace_root
                ),
            )

            file_record = None
            if resolved_location is not None and resolved_location.exists():
                if not resolved_location.is_file():
                    raise FileNotFoundError(f"File not found: {resolved_location}")
                file_record = store.register_file(
                    resolved_location,
                    title=str(request.get("title", "")).strip(),
                    source=str(request.get("source", "local") or "local"),
                    description=(
                        str(request.get("description"))
                        if request.get("description") is not None
                        else None
                    ),
                    notes=(
                        str(request.get("notes"))
                        if request.get("notes") is not None
                        else None
                    ),
                    tags=_coerce_string_list(request.get("tags")),
                    role=(
                        str(request.get("role")).strip()
                        if request.get("role") is not None
                        else None
                    ),
                    favorite=(
                        bool(request.get("favorite"))
                        if request.get("favorite") is not None
                        else None
                    ),
                    archived=(
                        bool(request.get("archived"))
                        if request.get("archived") is not None
                        else None
                    ),
                    query_id=str(request.get("query_id", "")).strip() or None,
                    source_tool_name=str(
                        request.get("source_tool_name", "") or "create_vision"
                    ),
                    audit_actor=audit_actor,
                )

            asset = store.create_vision(
                kind=str(request.get("kind", "")).strip(),
                title=(
                    str(request.get("title", "")).strip()
                    or (
                        file_record.title
                        if file_record is not None
                        else Path(location).name
                    )
                ),
                source=str(request.get("source", "local") or "local"),
                location=(
                    file_record.location
                    if file_record is not None
                    else normalized_location
                ),
                preview=(
                    str(request.get("preview"))
                    if request.get("preview") is not None
                    else (file_record.preview if file_record is not None else "")
                ),
                tags=_coerce_string_list(request.get("tags")),
                query_id=str(request.get("query_id", "")).strip() or None,
                parent_vision_id=str(request.get("parent_vision_id", "")).strip()
                or None,
                description=str(request.get("description", "") or ""),
                notes=str(request.get("notes", "") or ""),
                role=str(request.get("role", "reference") or "reference"),
                thumbnail_ref=str(request.get("thumbnail_ref", "") or ""),
                favorite=bool(request.get("favorite", False)),
                archived=bool(request.get("archived", False)),
                source_file_id=file_record.file_id if file_record is not None else None,
                source_tool_name=str(
                    request.get("source_tool_name", "") or "create_vision"
                ),
                audit_actor=audit_actor,
            )
            record = store.get_vision_record(asset.id)
            if record is None:
                raise RuntimeError(f"Failed to persist vision '{asset.id}'")
            response = self._serialize_vision(record)
            if file_record is not None:
                response["file_id"] = file_record.file_id
            return response

    def update_vision(
        self,
        vision_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(vision_id).strip()
        if not token:
            raise ValueError("vision_id is required.")
        payload = updates if isinstance(updates, dict) else {}
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or payload.get("project_id"),
        )
        with runtime.lock:
            effective_project_id = project_id or payload.get("project_id")
            self._ensure_project_access(
                user_id=user_id,
                project_id=effective_project_id,
            )
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            record = store.update_vision_metadata(
                token,
                title=(
                    str(payload.get("title")).strip()
                    if payload.get("title") is not None
                    else None
                ),
                description=(
                    str(payload.get("description"))
                    if payload.get("description") is not None
                    else None
                ),
                notes=(
                    str(payload.get("notes"))
                    if payload.get("notes") is not None
                    else None
                ),
                tags=_coerce_string_list(payload.get("tags")),
                role=(
                    str(payload.get("role")).strip()
                    if payload.get("role") is not None
                    else None
                ),
                preview=(
                    str(payload.get("preview"))
                    if payload.get("preview") is not None
                    else None
                ),
                thumbnail_ref=(
                    str(payload.get("thumbnail_ref"))
                    if payload.get("thumbnail_ref") is not None
                    else None
                ),
                favorite=(
                    bool(payload.get("favorite"))
                    if payload.get("favorite") is not None
                    else None
                ),
                archived=(
                    bool(payload.get("archived"))
                    if payload.get("archived") is not None
                    else None
                ),
                audit_actor=audit_actor,
            )
            if record is None:
                raise KeyError(f"Unknown vision '{token}'")
            return self._serialize_vision(record)

    def delete_vision(
        self,
        vision_id: str,
        *,
        delete_file: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(vision_id).strip()
        if not token:
            raise ValueError("vision_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            deleted = store.delete_vision(
                token,
                delete_file=bool(delete_file),
                audit_actor=audit_actor,
            )
            if not deleted:
                raise KeyError(f"Unknown vision '{token}'")
            return {
                "vision_id": token,
                "deleted": True,
                "delete_file": bool(delete_file),
            }

    def promote_item(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        item_id = str(request.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("item_id is required.")

        runtime = self._runtime(
            user_id=user_id,
            project_id=request.get("project_id"),
        )
        with runtime.lock:
            effective_project_id = request.get("project_id")
            self._ensure_project_access(
                user_id=user_id,
                project_id=effective_project_id,
            )
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            record = store.promote_item_to_vision(
                item_id,
                kind=str(request.get("kind", "")).strip() or None,
                title=str(request.get("title", "")).strip(),
                source=str(request.get("source", "item") or "item").strip() or "item",
                description=str(request.get("description", "") or ""),
                notes=str(request.get("notes", "") or ""),
                tags=_coerce_string_list(request.get("tags")),
            )
            response = self._serialize_vision(record)
            response["item_id"] = item_id
            return response
