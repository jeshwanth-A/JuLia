"""Runtime backbone service for files, visions, work items, and action logs."""

from __future__ import annotations

import base64
import binascii
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict
import uuid

from dev.backend.runtime import get_runtime
from dev.backend.services.persistence_service import PersistenceService
from dev.backend.services.vision_source_service import (
    resolve_managed_vision_location,
)
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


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


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class RuntimeBackboneService:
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
        fresh: bool = False,
    ) -> ContextStore:
        effective_project_id = _normalize_project_id(project_id)
        base_store = getattr(runtime.tool_manager, "context_store", None)
        if not isinstance(base_store, ContextStore):
            raise RuntimeError("Context store is unavailable.")
        if not fresh and base_store.project_id == effective_project_id:
            return base_store
        return ContextStore(root=base_store.root, project_id=effective_project_id)

    def _tool_manager(
        self,
        runtime: Any,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> ToolManager:
        effective_project_id = _normalize_project_id(project_id)
        if runtime.tool_manager.project_id == effective_project_id:
            return runtime.tool_manager
        manager = ToolManager(
            project_id=effective_project_id,
            context_store=self._context_store(runtime, project_id=effective_project_id),
            working_dir=runtime.tool_manager.working_dir,
            builder=runtime.current_builder(),
        )
        manager.bind_management_context(
            plugin_manager=getattr(runtime, "plugin_manager", None),
            settings_registry=getattr(runtime, "settings_registry", None),
            agent_controller=getattr(runtime, "agent_manager", None),
        )
        manager.bind_view_manager(getattr(runtime, "view_manager", None))
        return manager

    def _resolve_store_path(self, store: ContextStore, raw_path: str) -> Path:
        token = str(raw_path or "").strip()
        if not token:
            raise ValueError("path must not be blank.")

        boundary_root = (
            store.storage_root if store.project_id is not None else store.root
        ).resolve()
        candidate = Path(token).expanduser()
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (boundary_root / candidate).resolve()
        )
        if not _is_relative_to(resolved, boundary_root):
            raise PermissionError(
                f"Path '{resolved}' is outside the active storage boundary '{boundary_root}'."
            )
        return resolved

    def _active_agent_config(self, runtime: Any) -> Any:
        try:
            active_agent = runtime.agent_manager.get_active_agent()
        except Exception:
            active_agent = getattr(runtime, "agent", None)
        return getattr(active_agent, "config", None)

    def _get_view_manager(self, runtime: Any) -> Any:
        manager = getattr(runtime, "view_manager", None)
        if manager is None:
            raise RuntimeError("View manager is unavailable.")
        return manager

    def _serialize_view_state(self, runtime: Any) -> Dict[str, Any]:
        manager = self._get_view_manager(runtime)
        payload = manager.capture_active_view_state(include_transient=True)
        payload["available_views"] = manager.get_view_names()
        return payload

    def get_capability_matrix(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            config = self._active_agent_config(runtime)
            return runtime.tool_manager.get_capability_matrix(
                tool_mode=str(getattr(config, "tool_mode", "function_calling")),
                allow_custom_tests=False,
                include_viewport=bool(getattr(config, "include_viewport", True)),
                surface="api_runtime",
            )

    def get_confirmation_policy(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            return runtime.tool_manager.get_confirmation_policy()

    def get_view_state(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            return self._serialize_view_state(runtime)

    def update_view_state(
        self,
        payload: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("view state payload must be an object.")
        state = payload.get("state")
        if not isinstance(state, dict):
            raise ValueError("state is required.")
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or payload.get("project_id"),
        )
        with runtime.lock:
            manager = self._get_view_manager(runtime)
            manager.apply_view_state(
                deepcopy(state),
                actor="system",
                activate=bool(payload.get("activate", True)),
                commit_template=bool(payload.get("commit_template", False)),
            )
            return self._serialize_view_state(runtime)

    def list_saved_views(
        self,
        *,
        limit: int = 50,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            rows = store.list_saved_views(limit=max(1, min(int(limit or 50), 200)))
            return {"count": len(rows), "views": [row.to_dict() for row in rows]}

    def get_saved_view(
        self,
        view_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(view_id).strip()
        if not token:
            raise ValueError("view_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_saved_view(token)
            if record is None:
                raise KeyError(f"Unknown saved view '{token}'")
            return record.to_dict()

    def save_view(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or request.get("project_id"),
        )
        with runtime.lock:
            manager = self._get_view_manager(runtime)
            active_view = manager.get_active_view()
            raw_state = request.get("state")
            if raw_state is not None and not isinstance(raw_state, dict):
                raise ValueError("state must be an object when provided.")
            if raw_state is None and active_view is None:
                raise RuntimeError("No active view is available.")
            persistent_state = (
                manager.normalize_persistent_state(raw_state)
                if isinstance(raw_state, dict)
                else active_view.to_persistent_dict()
            )
            if active_view is not None:
                fallback_name = active_view.name
                fallback_type = active_view.view_type.name
                persistence_scope = active_view.persistence_scope()
            else:
                fallback_name = str(
                    persistent_state.get("name", "Workspace View") or "Workspace View"
                )
                fallback_type = str(
                    persistent_state.get("view_type", "PERSPECTIVE") or "PERSPECTIVE"
                )
                persistence_scope = manager.get_persistence_scope()
            effective_project_id = project_id or request.get("project_id")
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            record = store.save_view(
                name=str(
                    request.get("name", persistent_state.get("name", fallback_name))
                    or fallback_name
                ).strip()
                or fallback_name,
                description=str(request.get("description", "") or ""),
                view_id=str(request.get("view_id", "")).strip() or None,
                view_type=str(
                    persistent_state.get(
                        "view_type", request.get("view_type", fallback_type)
                    )
                    or fallback_type
                ),
                state=persistent_state,
                settings_snapshot=manager.get_settings_snapshot(),
                persistence_scope=persistence_scope,
                is_placeholder=False,
                audit_actor=audit_actor,
            )
            return record.to_dict()

    def update_saved_view(
        self,
        view_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(view_id).strip()
        if not token:
            raise ValueError("view_id is required.")
        request = dict(payload or {})
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or request.get("project_id"),
        )
        with runtime.lock:
            effective_project_id = project_id or request.get("project_id")
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            existing = store.get_saved_view(token)
            if existing is None:
                raise KeyError(f"Unknown saved view '{token}'")
            state = request.get("state", existing.state)
            if not isinstance(state, dict):
                raise ValueError("state must be an object when provided.")
            record = store.save_view(
                name=str(request.get("name", existing.name) or existing.name).strip()
                or existing.name,
                description=str(
                    request.get("description", existing.description)
                    or existing.description
                ),
                view_id=token,
                view_type=str(
                    request.get("view_type", existing.view_type) or existing.view_type
                ),
                state=deepcopy(state),
                settings_snapshot=deepcopy(existing.settings_snapshot),
                persistence_scope=deepcopy(existing.persistence_scope),
                is_placeholder=bool(existing.is_placeholder),
                provenance=existing.provenance,
                audit_actor=audit_actor,
            )
            return record.to_dict()

    def delete_saved_view(
        self,
        view_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(view_id).strip()
        if not token:
            raise ValueError("view_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            deleted = store.delete_saved_view(
                token,
                audit_actor=audit_actor,
            )
            if not deleted:
                raise KeyError(f"Unknown saved view '{token}'")
            return {"view_id": token, "deleted": True}

    def apply_saved_view(
        self,
        view_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(view_id).strip()
        if not token:
            raise ValueError("view_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_saved_view(token)
            if record is None:
                raise KeyError(f"Unknown saved view '{token}'")
            manager = self._get_view_manager(runtime)
            state_payload = deepcopy(record.state)
            state_payload.setdefault("name", record.name)
            state_payload.setdefault("view_type", record.view_type or "PERSPECTIVE")
            manager.apply_view_state(
                state_payload,
                actor="system",
                activate=True,
                commit_template=False,
            )
            return {
                "applied": True,
                "saved_view": record.to_dict(),
                "view_state": self._serialize_view_state(runtime),
            }

    def list_files(
        self,
        *,
        limit: int = 50,
        role: str | None = None,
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
            rows = store.list_file_records(
                limit=max(1, min(int(limit or 50), 200)),
                role=role,
                favorite=favorite,
            )
            return {"count": len(rows), "files": [row.to_dict() for row in rows]}

    def create_file(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or request.get("project_id"),
        )
        with runtime.lock:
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

            raw_path = str(request.get("path", "")).strip()
            filename = str(request.get("filename", "")).strip()
            source = str(request.get("source", "local") or "local")
            source_tool_name = str(
                request.get("source_tool_name", "") or "create_file"
            ).strip() or "create_file"

            content_base64 = str(request.get("content_base64", "") or "").strip()
            decoded_bytes: bytes | None = None
            if content_base64:
                try:
                    decoded_bytes = base64.b64decode(content_base64, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise ValueError("content_base64 must be valid base64.") from exc

            if raw_path:
                target = self._resolve_store_path(store, raw_path)
            else:
                if not filename:
                    filename = f"runtime-file-{uuid.uuid4().hex[:10]}.txt"
                safe_name = Path(filename).name
                target = store.files_dir / safe_name
                if target.exists():
                    target = store.files_dir / f"{uuid.uuid4().hex[:8]}-{safe_name}"

            if decoded_bytes is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(decoded_bytes)
            elif "content" in request:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(str(request.get("content", "")), encoding="utf-8")
            elif not target.exists() or not target.is_file():
                if raw_path:
                    raise FileNotFoundError(f"File not found: {target}")
                raise ValueError(
                    "content or content_base64 is required when path is not provided."
                )

            record = store.register_file(
                target,
                title=str(request.get("title", "")).strip(),
                source=source,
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
                tags=(
                    _coerce_string_list(request.get("tags"))
                    if request.get("tags") is not None
                    else None
                ),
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
                related_vision_ids=(
                    _coerce_string_list(request.get("related_vision_ids"))
                    if request.get("related_vision_ids") is not None
                    else None
                ),
                source_tool_name=source_tool_name,
            )
            return record.to_dict()

    def get_file(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_file_record(token)
            if record is None:
                raise KeyError(f"Unknown file '{token}'")
            return record.to_dict()

    def update_file(
        self,
        file_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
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
            record = store.update_file(
                token,
                path=(
                    self._resolve_store_path(store, str(payload.get("path", "")))
                    if payload.get("path") is not None
                    else None
                ),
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
                tags=(
                    [
                        str(item).strip()
                        for item in payload.get("tags", [])
                        if str(item).strip()
                    ]
                    if payload.get("tags") is not None
                    else None
                ),
                role=(
                    str(payload.get("role")).strip()
                    if payload.get("role") is not None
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
            )
            if record is None:
                raise KeyError(f"Unknown file '{token}'")
            return record.to_dict()

    def delete_file(
        self,
        file_id: str,
        *,
        delete_file: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            deleted = store.delete_file(
                token,
                delete_file=bool(delete_file),
            )
            if not deleted:
                raise KeyError(f"Unknown file '{token}'")
            return {"file_id": token, "deleted": True, "delete_file": bool(delete_file)}

    def transfer_file(
        self,
        file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        request = payload if isinstance(payload, dict) else {}
        source_project_id = str(request.get("source_project_id", "") or "").strip() or None
        target_project_id = str(request.get("target_project_id", "") or "").strip()
        mode = str(request.get("mode", "copy") or "copy").strip().lower() or "copy"
        raw_path = str(request.get("path", "") or "").strip()
        if not target_project_id:
            raise ValueError("target_project_id is required.")
        if mode not in {"copy", "move"}:
            raise ValueError("mode must be either 'copy' or 'move'.")

        runtime = self._runtime(
            user_id=user_id,
            project_id=source_project_id,
        )
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=source_project_id)
            self._ensure_project_access(user_id=user_id, project_id=target_project_id)
            source_store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=source_project_id,
            )
            target_store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=target_project_id,
            )

            record = source_store.get_file_record(token)
            if record is None:
                raise KeyError(f"Unknown file '{token}'")
            source_path = source_store.resolve_file_location(record)
            if source_path is None or not source_path.exists() or not source_path.is_file():
                raise FileNotFoundError(f"File not found: {record.location}")
            if (
                mode == "move"
                and str(source_store.project_id or "") == target_project_id
                and not raw_path
            ):
                raise ValueError(
                    "Move requires a different target project or target path."
                )

            if raw_path:
                target_path = self._resolve_store_path(target_store, raw_path)
            else:
                original_name = Path(record.location).name or source_path.name
                safe_name = Path(original_name).name or f"runtime-file-{uuid.uuid4().hex[:10]}"
                target_path = target_store.files_dir / safe_name
                if target_path.exists():
                    target_path = target_store.files_dir / f"{uuid.uuid4().hex[:8]}-{safe_name}"

            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(source_path.read_bytes())
            transferred = target_store.register_file(
                target_path,
                title=record.title,
                source=record.source,
                description=record.description,
                notes=record.notes,
                tags=list(record.tags),
                role=record.role,
                favorite=record.favorite,
                archived=record.archived,
                query_id=record.query_id,
                related_vision_ids=[],
                source_tool_name=record.source_tool_name or "file_transfer",
                audit_actor="user",
                audit_actor_id=user_id,
            )

            if mode == "move":
                source_store.delete_file(
                    token,
                    delete_file=True,
                    audit_actor="user",
                    audit_actor_id=user_id,
                )

            return {
                "file": transferred.to_dict(),
                "mode": mode,
                "source_file_id": token,
                "source_project_id": source_store.project_id,
                "target_project_id": target_store.project_id,
            }

    def promote_file_to_vision(
        self,
        file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        request = payload if isinstance(payload, dict) else {}
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or request.get("project_id"),
        )
        with runtime.lock:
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
            asset = store.promote_file_to_vision(
                token,
                kind=str(request.get("kind", "")).strip() or None,
                title=str(request.get("title", "")).strip(),
                source=str(request.get("source", "")).strip(),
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
                tags=(
                    [
                        str(item).strip()
                        for item in request.get("tags", [])
                        if str(item).strip()
                    ]
                    if request.get("tags") is not None
                    else None
                ),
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
            )
            record = store.get_vision_record(asset.id)
            if record is None:
                raise RuntimeError(f"Failed to persist vision '{asset.id}'")
            response: Dict[str, Any] = record.to_dict()
            response["file_id"] = token
            return response

    def list_action_logs(
        self,
        *,
        limit: int = 50,
        tool_name: str | None = None,
        status: str | None = None,
        job_id: str | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
                fresh=True,
            )
            rows = store.list_action_logs(
                limit=max(1, min(int(limit or 50), 200)),
                tool_name=tool_name,
                status=status,
                job_id=job_id,
            )
            return {"count": len(rows), "action_logs": [row.to_dict() for row in rows]}

    def get_action_log(
        self,
        action_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(action_id).strip()
        if not token:
            raise ValueError("action_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
                fresh=True,
            )
            record = store.get_action_log(token)
            if record is None:
                raise KeyError(f"Unknown action log '{token}'")
            return record.to_dict()

    def approve_action_log(
        self,
        action_id: str,
        *,
        approved: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(action_id).strip()
        if not token:
            raise ValueError("action_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            store = manager.context_store
            record = store.get_action_log(token)
            if record is None:
                raise KeyError(f"Unknown action log '{token}'")
            approval_request = dict(record.approval_request or {})
            approval_request["approved"] = bool(approved)
            approval_request["approval_state"] = "approved" if approved else "denied"
            if not approved:
                updated = store.update_action_log(
                    token,
                    status="blocked",
                    approval_request=approval_request,
                    error="Denied by user.",
                )
                if updated is None:
                    raise RuntimeError(f"Failed to update action log '{token}'")
                return updated.to_dict()

            replay_payload = deepcopy(dict(record.input_payload or {}))
            replay_payload["_cost_approved"] = True
            replay_payload["_permission_approved"] = True
            replay_payload["__approved__"] = True
            result = manager.execute(record.tool_name, replay_payload)
            related_action_id = str(
                dict(result.get("_action_log", {}) or {}).get("action_id", "")
                if isinstance(result, dict)
                else ""
            ).strip()
            approval_request["executed_action_id"] = related_action_id or None
            updated = store.update_action_log(
                token,
                status="approved",
                approval_request=approval_request,
                error="",
                related_action_id=related_action_id,
            )
            if updated is None:
                raise RuntimeError(f"Failed to update action log '{token}'")
            return {
                "approval": updated.to_dict(),
                "result": result,
            }

    def list_job_checkpoints(
        self,
        job_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
                fresh=True,
            )
            rows = store.list_job_checkpoints(token, limit=100)
            return {"job_id": token, "count": len(rows), "checkpoints": rows}

    def get_job_checkpoint(
        self,
        checkpoint_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(checkpoint_id).strip()
        if not token:
            raise ValueError("checkpoint_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
                fresh=True,
            )
            record = store.get_job_checkpoint(token)
            if record is None:
                raise KeyError(f"Unknown checkpoint '{token}'")
            return record

    def list_work_items(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        kind: str | None = None,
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
            rows = store.list_work_items(
                limit=max(1, min(int(limit or 50), 200)),
                status=status,
                kind=kind,
            )
            return {"count": len(rows), "work_items": [row.to_dict() for row in rows]}

    def get_work_item(
        self,
        work_item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(work_item_id).strip()
        if not token:
            raise ValueError("work_item_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_work_item(token)
            if record is None:
                raise KeyError(f"Unknown work item '{token}'")
            return record.to_dict()

    def update_work_item(
        self,
        work_item_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(work_item_id).strip()
        if not token:
            raise ValueError("work_item_id is required.")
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
            record = store.update_work_item(
                token,
                **payload,
            )
            if record is None:
                raise KeyError(f"Unknown work item '{token}'")
            return record.to_dict()

    def delete_work_item(
        self,
        work_item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(work_item_id).strip()
        if not token:
            raise ValueError("work_item_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            deleted = store.delete_work_item(token)
            if not deleted:
                raise KeyError(f"Unknown work item '{token}'")
            return {"work_item_id": token, "deleted": True}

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
            return {"count": len(rows), "visions": [row.to_dict() for row in rows]}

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
            return record.to_dict()

    def create_vision(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        source_file_id = str(request.get("source_file_id", "")).strip()
        runtime = self._runtime(
            user_id=user_id,
            project_id=project_id or request.get("project_id"),
        )
        with runtime.lock:
            if source_file_id:
                effective_project_id = project_id or request.get("project_id")
                return self.promote_file_to_vision(
                    source_file_id,
                    request,
                    user_id=user_id,
                    project_id=effective_project_id,
                )

            location = str(request.get("location", "")).strip()
            if not location:
                raise ValueError("location or source_file_id is required.")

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
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            resolved_location, normalized_location = resolve_managed_vision_location(
                store,
                location,
                working_dir=getattr(manager, "working_dir", None),
            )
            record = None
            if resolved_location is not None and resolved_location.exists():
                if not resolved_location.is_file():
                    raise FileNotFoundError(f"File not found: {resolved_location}")
                record = store.register_file(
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
                    tags=(
                        [
                            str(item).strip()
                            for item in request.get("tags", [])
                            if str(item).strip()
                        ]
                        if request.get("tags") is not None
                        else None
                    ),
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
                )

            asset = store.create_vision(
                kind=str(request.get("kind", "")).strip(),
                title=(
                    str(request.get("title", "")).strip()
                    or (
                        record.title
                        if record is not None
                        else Path(normalized_location).name
                    )
                ),
                source=str(request.get("source", "local") or "local"),
                location=(
                    record.location if record is not None else normalized_location
                ),
                preview=(
                    str(request.get("preview"))
                    if request.get("preview") is not None
                    else (record.preview if record is not None else "")
                ),
                tags=(
                    [
                        str(item).strip()
                        for item in request.get("tags", [])
                        if str(item).strip()
                    ]
                    if request.get("tags") is not None
                    else None
                ),
                query_id=str(request.get("query_id", "")).strip() or None,
                parent_vision_id=str(request.get("parent_vision_id", "")).strip()
                or None,
                description=str(request.get("description", "") or ""),
                notes=str(request.get("notes", "") or ""),
                role=str(request.get("role", "reference") or "reference"),
                thumbnail_ref=str(request.get("thumbnail_ref", "") or ""),
                favorite=bool(request.get("favorite", False)),
                archived=bool(request.get("archived", False)),
                source_file_id=record.file_id if record is not None else None,
                source_tool_name=str(
                    request.get("source_tool_name", "") or "create_vision"
                ),
            )
            vision_record = store.get_vision_record(asset.id)
            if vision_record is None:
                raise RuntimeError(f"Failed to persist vision '{asset.id}'")
            response = vision_record.to_dict()
            if record is not None:
                response["file_id"] = record.file_id
            return response

    def update_vision(
        self,
        vision_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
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
                tags=(
                    [
                        str(item).strip()
                        for item in payload.get("tags", [])
                        if str(item).strip()
                    ]
                    if payload.get("tags") is not None
                    else None
                ),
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
            )
            if record is None:
                raise KeyError(f"Unknown vision '{token}'")
            return record.to_dict()

    def delete_vision(
        self,
        vision_id: str,
        *,
        delete_file: bool = True,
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
            deleted = store.delete_vision(
                token,
                delete_file=bool(delete_file),
            )
            if not deleted:
                raise KeyError(f"Unknown vision '{token}'")
            return {
                "vision_id": token,
                "deleted": True,
                "delete_file": bool(delete_file),
            }
