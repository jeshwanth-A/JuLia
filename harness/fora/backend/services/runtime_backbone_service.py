"""Runtime backbone service for files, visions, work items, and action logs."""

from __future__ import annotations

import base64
import binascii
from copy import deepcopy
from datetime import datetime, timezone
import mimetypes
import os
from pathlib import Path
import shlex
import subprocess
import sys
from typing import Any, Dict
import uuid

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.run_process_manager import get_run_process_manager
from harness.fora.backend.services.vision_source_service import (
    resolve_managed_vision_location,
)
from system.kernel.project_workspace import (
    WORKSPACE_FILE_ID_PREFIX,
    get_project_file_root,
    list_workspace_files,
    rel_from_file_id,
    resolve_under_workspace,
    workspace_file_record,
    write_workspace_file_content,
)
from system.kernel.sandbox import local_execution_profile_status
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


TEXT_FILE_EXTENSIONS = {
    ".csv",
    ".ini",
    ".log",
    ".md",
    ".rst",
    ".text",
    ".toml",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
CODE_FILE_EXTENSIONS = {
    ".bat",
    ".cjs",
    ".cmd",
    ".css",
    ".html",
    ".js",
    ".json",
    ".jsx",
    ".mjs",
    ".py",
    ".sh",
    ".sql",
    ".ts",
    ".tsx",
}
RUNNABLE_FILE_RUNNERS = {
    ".py": "python",
    ".js": "node",
    ".mjs": "node",
    ".cjs": "node",
    ".sh": "shell",
    ".bat": "cmd",
    ".cmd": "cmd",
    ".html": "html",
    ".htm": "html",
}
TEXT_CONTENT_MAX_BYTES = 512_000
TEXT_PREVIEW_MAX_BYTES = 32_000
TEXT_PREVIEW_MAX_CHARS = 4_000


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _runtime_resource_error(
    code: str,
    message: str,
    *,
    recoverable: bool = True,
    details: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "code": code,
        "message": message,
        "recoverable": bool(recoverable),
    }
    if details:
        payload["details"] = dict(details)
    return payload


class RuntimeResourceServiceError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        recoverable: bool = True,
        details: Dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.recoverable = recoverable
        self.details = dict(details or {})

    def to_dict(self) -> Dict[str, Any]:
        return _runtime_resource_error(
            self.code,
            str(self),
            recoverable=self.recoverable,
            details=self.details,
        )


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

    def _load_project(
        self,
        *,
        user_id: str | None,
        project_id: str | None,
    ) -> Dict[str, Any] | None:
        effective_user_id = _normalize_user_id(user_id)
        effective_project_id = _normalize_project_id(project_id)
        if effective_user_id is None or effective_project_id is None:
            return None
        try:
            project = self._persistence.get_project(
                effective_user_id, effective_project_id
            )
        except Exception:
            return None
        return project if isinstance(project, dict) else None

    def _project_workspace_path(
        self,
        *,
        user_id: str | None,
        project_id: str | None,
    ) -> Path | None:
        return get_project_file_root(
            self._load_project(user_id=user_id, project_id=project_id)
        )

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
            project_workspace=self._project_workspace_path(
                user_id=user_id,
                project_id=effective_project_id,
            ),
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

    def _resolve_existing_file_path(self, store: ContextStore, record: Any) -> Path:
        resolved = store.resolve_file_location(record)
        if resolved is None:
            raise FileNotFoundError(f"File content is not local: {record.location}")
        target = Path(resolved).resolve()
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {record.location}")
        return target

    @staticmethod
    def _download_filename(location: str, title: str = "") -> str:
        from_location = Path(str(location or "").replace("\\", "/")).name.strip()
        from_title = Path(str(title or "").replace("\\", "/")).name.strip()
        return from_location or from_title or "download"

    def _file_media_type(self, record: Any, resolved_path: Path | None = None) -> str:
        explicit = str(getattr(record, "media_type", "") or "").strip()
        if explicit:
            return explicit
        candidate = resolved_path or Path(str(getattr(record, "location", "") or ""))
        guessed, _encoding = mimetypes.guess_type(str(candidate))
        return str(guessed or "")

    def _file_preview_kind(self, record: Any, resolved_path: Path | None = None) -> str:
        candidate = resolved_path or Path(str(getattr(record, "location", "") or ""))
        suffix = candidate.suffix.lower() or Path(str(getattr(record, "location", "") or "")).suffix.lower()
        media_type = self._file_media_type(record, candidate).lower()
        if suffix in CODE_FILE_EXTENSIONS:
            return "code"
        if suffix in TEXT_FILE_EXTENSIONS or media_type.startswith("text/"):
            return "text"
        if suffix == ".pdf" or media_type == "application/pdf":
            return "pdf"
        if media_type.startswith("image/") or suffix in getattr(ContextStore, "IMAGE_SUFFIXES", set()):
            return "image"
        if not suffix and not media_type:
            return "unknown"
        return "binary"

    def _file_is_editable(self, record: Any, resolved_path: Path | None = None) -> bool:
        return self._file_preview_kind(record, resolved_path) in {"text", "code"}

    def _read_text_content(
        self,
        resolved_path: Path,
        *,
        max_bytes: int = TEXT_CONTENT_MAX_BYTES,
    ) -> tuple[str, bool, int, int]:
        size_bytes = int(resolved_path.stat().st_size)
        with resolved_path.open("rb") as handle:
            raw = handle.read(max_bytes + 1)
        truncated = len(raw) > max_bytes
        if truncated:
            raw = raw[:max_bytes]
        content = raw.decode("utf-8", errors="replace")
        line_count = 0 if not content else content.count("\n") + 1
        return content, truncated, size_bytes, line_count

    def _file_content_response(
        self,
        store: ContextStore,
        record: Any,
        *,
        include_content: bool = True,
        max_bytes: int = TEXT_CONTENT_MAX_BYTES,
    ) -> Dict[str, Any]:
        resolved_path = self._resolve_existing_file_path(store, record)
        preview_kind = self._file_preview_kind(record, resolved_path)
        editable = preview_kind in {"text", "code"}
        size_bytes = int(resolved_path.stat().st_size)
        if not editable:
            return {
                "schema": "runtime_file_content_v1",
                "file": record.to_dict(),
                "content": None,
                "encoding": "none",
                "editable": False,
                "truncated": False,
                "size_bytes": size_bytes,
                "line_count": None,
                "error": _runtime_resource_error(
                    "unsupported_media_type",
                    "Raw content is only available for text and code files.",
                    recoverable=True,
                    details={"preview_kind": preview_kind},
                ),
            }

        content = ""
        truncated = False
        line_count = 0
        if include_content:
            content, truncated, size_bytes, line_count = self._read_text_content(
                resolved_path,
                max_bytes=max_bytes,
            )
        return {
            "schema": "runtime_file_content_v1",
            "file": record.to_dict(),
            "content": content if include_content else None,
            "encoding": "utf-8",
            "editable": True,
            "truncated": truncated,
            "size_bytes": size_bytes,
            "line_count": line_count,
            "error": None,
        }

    def _file_preview_response(self, store: ContextStore, record: Any) -> Dict[str, Any]:
        resolved_path = self._resolve_existing_file_path(store, record)
        preview_kind = self._file_preview_kind(record, resolved_path)
        editable = preview_kind in {"text", "code"}
        warnings: list[str] = []
        text_excerpt: str | None = None
        if editable:
            text_excerpt, truncated, _size, _line_count = self._read_text_content(
                resolved_path,
                max_bytes=TEXT_PREVIEW_MAX_BYTES,
            )
            if len(text_excerpt) > TEXT_PREVIEW_MAX_CHARS:
                text_excerpt = text_excerpt[:TEXT_PREVIEW_MAX_CHARS]
                truncated = True
            if truncated:
                warnings.append("text_excerpt_truncated")
        return {
            "schema": "runtime_file_preview_v1",
            "file": record.to_dict(),
            "preview_kind": preview_kind,
            "media_type": self._file_media_type(record, resolved_path),
            "editable": editable,
            "text_excerpt": text_excerpt,
            "image_url": None,
            "pdf_page_count": None,
            "size_bytes": int(resolved_path.stat().st_size),
            "warnings": warnings,
        }

    def _workspace_file_preview_response(
        self,
        workspace: Path,
        file_id: str,
        *,
        project_id: str | None,
    ) -> Dict[str, Any]:
        rel = rel_from_file_id(file_id)
        target = resolve_under_workspace(workspace, rel)
        record = workspace_file_record(workspace, rel, project_id=project_id)
        media_type = str(record.get("media_type") or "")
        preview_kind = self._workspace_preview_kind(record, target)
        editable = preview_kind in {"text", "code"}
        warnings: list[str] = []
        text_excerpt: str | None = None
        if editable:
            text_excerpt, truncated, _size, _line_count = self._read_text_content(
                target,
                max_bytes=TEXT_PREVIEW_MAX_BYTES,
            )
            if len(text_excerpt) > TEXT_PREVIEW_MAX_CHARS:
                text_excerpt = text_excerpt[:TEXT_PREVIEW_MAX_CHARS]
                truncated = True
            if truncated:
                warnings.append("text_excerpt_truncated")
        return {
            "schema": "runtime_file_preview_v1",
            "file": record,
            "preview_kind": preview_kind,
            "media_type": media_type,
            "editable": editable,
            "text_excerpt": text_excerpt,
            "image_url": None,
            "pdf_page_count": None,
            "size_bytes": int(target.stat().st_size),
            "warnings": warnings,
        }

    @staticmethod
    def _workspace_preview_kind(record: Dict[str, Any], target: Path) -> str:
        media_type = str(record.get("media_type") or "")
        suffix = target.suffix.lower()
        if suffix in CODE_FILE_EXTENSIONS:
            return "code"
        if suffix in TEXT_FILE_EXTENSIONS or media_type.startswith("text/"):
            return "text"
        if suffix == ".pdf" or media_type == "application/pdf":
            return "pdf"
        if media_type.startswith("image/"):
            return "image"
        return "binary" if suffix or media_type else "unknown"

    def _workspace_file_content_response(
        self,
        workspace: Path,
        file_id: str,
        *,
        project_id: str | None,
    ) -> Dict[str, Any]:
        rel = rel_from_file_id(file_id)
        target = resolve_under_workspace(workspace, rel)
        record = workspace_file_record(workspace, rel, project_id=project_id)
        preview_kind = self._workspace_preview_kind(record, target)
        editable = preview_kind in {"text", "code"}
        if not editable:
            return {
                "schema": "runtime_file_content_v1",
                "file": record,
                "content": None,
                "encoding": "none",
                "editable": False,
                "truncated": False,
                "size_bytes": int(target.stat().st_size),
                "line_count": None,
                "error": _runtime_resource_error(
                    "unsupported_media_type",
                    "Raw content is only available for text and code files.",
                    recoverable=True,
                    details={"preview_kind": preview_kind},
                ),
            }
        content, truncated, size_bytes, line_count = self._read_text_content(target)
        return {
            "schema": "runtime_file_content_v1",
            "file": record,
            "content": content,
            "encoding": "utf-8",
            "editable": True,
            "truncated": truncated,
            "size_bytes": size_bytes,
            "line_count": line_count,
            "error": None,
        }

    def _runnable_record(
        self,
        record: Any,
        *,
        run_requires_confirmation: bool = False,
    ) -> Dict[str, Any] | None:
        suffix = Path(str(getattr(record, "location", "") or "")).suffix.lower()
        runner = RUNNABLE_FILE_RUNNERS.get(suffix)
        if not runner:
            return None
        return {
            "schema": "runtime_runnable_file_v1",
            "runnable_file_id": str(getattr(record, "file_id", "")),
            "file_id": str(getattr(record, "file_id", "")),
            "project_id": str(getattr(record, "project_id", "") or ""),
            "title": str(getattr(record, "title", "") or ""),
            "location": str(getattr(record, "location", "") or ""),
            "extension": suffix,
            "runner": runner,
            "media_type": self._file_media_type(record),
            "size_bytes": int(getattr(record, "size_bytes", 0) or 0),
            "updated_at": str(getattr(record, "updated_at", "") or ""),
            "source_editable": self._file_is_editable(record),
            "run_requires_confirmation": bool(run_requires_confirmation and runner != "html"),
        }

    def _run_script_command(
        self,
        *,
        runner: str,
        script_path: Path,
        args: list[str],
        working_directory: Path,
    ) -> str:
        if runner == "python":
            command_parts = [sys.executable, str(script_path), *args]
        elif runner == "node":
            command_parts = ["node", str(script_path), *args]
        elif runner == "cmd":
            command_parts = [str(script_path), *args]
        else:
            command_parts = (
                ["sh", str(script_path), *args]
                if os.name == "nt"
                else ["/bin/sh", str(script_path), *args]
            )

        if os.name == "nt":
            command = subprocess.list2cmdline(command_parts)
            return f"cd /d {subprocess.list2cmdline([str(working_directory)])}\n{command}"

        command = " ".join(shlex.quote(part) for part in command_parts)
        return f"cd {shlex.quote(str(working_directory))}\n{command}"

    def _latest_pending_action_log(
        self,
        store: ContextStore,
        *,
        before_ids: set[str],
    ) -> Any | None:
        for record in store.list_action_logs(
            limit=10,
            tool_name="run_script",
            status="pending_confirmation",
        ):
            if str(record.action_id) not in before_ids:
                return record
        return None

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
            cap = max(1, min(int(limit or 50), 500))
            # Project bound to a real directory → Files shows that tree.
            workspace = self._project_workspace_path(
                user_id=user_id, project_id=project_id
            )
            files: list[Dict[str, Any]] = []
            if workspace is not None and favorite is not True:
                if role is None or str(role).strip().lower() in {
                    "",
                    "all",
                    "file",
                    "repo",
                }:
                    files.extend(
                        list_workspace_files(
                            workspace,
                            project_id=project_id,
                            limit=cap,
                        )
                    )
            remaining = max(0, cap - len(files))
            if remaining > 0:
                rows = store.list_file_records(
                    limit=cap,
                    role=role,
                    favorite=favorite,
                )
                seen_storage = {
                    str(row.get("storage_ref", "") or "").strip().lower()
                    for row in files
                    if str(row.get("storage_ref", "") or "").strip()
                }
                for row in rows:
                    payload = row.to_dict()
                    storage_ref = str(payload.get("storage_ref", "") or "").strip().lower()
                    if storage_ref and storage_ref in seen_storage:
                        continue
                    files.append(payload)
                    if len(files) >= cap:
                        break
            return {"count": len(files), "files": files}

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

            workspace = self._project_workspace_path(
                user_id=user_id,
                project_id=effective_project_id,
            )
            if workspace is not None:
                if raw_path:
                    target = resolve_under_workspace(workspace, raw_path)
                else:
                    if not filename:
                        filename = f"runtime-file-{uuid.uuid4().hex[:10]}.txt"
                    safe_name = Path(filename).name
                    target = resolve_under_workspace(workspace, safe_name)
                    if target.exists():
                        target = resolve_under_workspace(
                            workspace,
                            f"{uuid.uuid4().hex[:8]}-{safe_name}",
                        )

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
                return workspace_file_record(
                    workspace,
                    target.relative_to(workspace).as_posix(),
                    project_id=effective_project_id,
                )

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
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            workspace = self._project_workspace_path(
                user_id=user_id, project_id=project_id
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            return workspace_file_record(
                workspace,
                rel_from_file_id(token),
                project_id=project_id,
            )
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

    def get_file_content(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            workspace = self._project_workspace_path(
                user_id=user_id, project_id=project_id
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            return self._workspace_file_content_response(
                workspace,
                token,
                project_id=project_id,
            )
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
            return self._file_content_response(store, record)

    def resolve_file_download(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> tuple[Path, str, str]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            workspace = self._project_workspace_path(
                user_id=user_id, project_id=project_id
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            rel = rel_from_file_id(token)
            target = resolve_under_workspace(workspace, rel)
            if not target.exists() or not target.is_file():
                raise KeyError(f"Unknown file '{token}'")
            guessed, _encoding = mimetypes.guess_type(str(target))
            media_type = str(guessed or "").strip() or "application/octet-stream"
            return target, self._download_filename(rel), media_type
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
            try:
                target = self._resolve_existing_file_path(store, record)
            except FileNotFoundError as exc:
                raise KeyError(f"Unknown file '{token}'") from exc
            media_type = (
                self._file_media_type(record, target).strip()
                or "application/octet-stream"
            )
            filename = self._download_filename(
                str(getattr(record, "location", "") or ""),
                str(getattr(record, "title", "") or ""),
            )
            return target, filename, media_type

    def update_file_content(
        self,
        file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            workspace = self._project_workspace_path(
                user_id=user_id, project_id=project_id
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            request = payload if isinstance(payload, dict) else {}
            if "content" not in request and not str(
                request.get("content_base64") or ""
            ).strip():
                raise ValueError("content or content_base64 is required.")
            write_workspace_file_content(
                workspace,
                token,
                content=request.get("content"),
                content_base64=request.get("content_base64"),
            )
            return self._workspace_file_content_response(
                workspace,
                token,
                project_id=project_id,
            )
        if not token:
            raise ValueError("file_id is required.")
        request = payload if isinstance(payload, dict) else {}
        if "content" not in request:
            raise ValueError("content is required.")
        effective_project_id = project_id or request.get("project_id")
        runtime = self._runtime(user_id=user_id, project_id=effective_project_id)
        with runtime.lock:
            self._ensure_project_access(
                user_id=user_id,
                project_id=effective_project_id,
            )
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            record = store.get_file_record(token)
            if record is None:
                raise KeyError(f"Unknown file '{token}'")
            resolved_path = self._resolve_existing_file_path(store, record)
            preview_kind = self._file_preview_kind(record, resolved_path)
            if preview_kind not in {"text", "code"}:
                raise RuntimeResourceServiceError(
                    "unsupported_media_type",
                    "Only text and code files can be edited through this endpoint.",
                    status_code=415,
                    recoverable=True,
                    details={"preview_kind": preview_kind},
                )
            content = str(request.get("content", ""))
            size_bytes = len(content.encode("utf-8"))
            if size_bytes > TEXT_CONTENT_MAX_BYTES:
                raise RuntimeResourceServiceError(
                    "content_too_large",
                    f"File content exceeds {TEXT_CONTENT_MAX_BYTES} bytes.",
                    status_code=413,
                    recoverable=True,
                    details={"max_bytes": TEXT_CONTENT_MAX_BYTES},
                )
            resolved_path.write_text(content, encoding="utf-8")
            updated = store.update_file(
                token,
                audit_actor="user",
                audit_actor_id=user_id,
            )
            if updated is None:
                raise KeyError(f"Unknown file '{token}'")
            return self._file_content_response(store, updated)

    def get_file_preview(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(file_id).strip()
        if not token:
            raise ValueError("file_id is required.")
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            workspace = self._project_workspace_path(
                user_id=user_id,
                project_id=project_id,
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            return self._workspace_file_preview_response(
                workspace,
                token,
                project_id=project_id,
            )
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
            return self._file_preview_response(store, record)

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
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            effective_project_id = project_id or payload.get("project_id")
            self._ensure_project_access(
                user_id=user_id,
                project_id=effective_project_id,
            )
            workspace = self._project_workspace_path(
                user_id=user_id,
                project_id=effective_project_id,
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            unsupported_metadata_keys = {
                "description",
                "notes",
                "tags",
                "role",
                "favorite",
                "archived",
            }
            if unsupported_metadata_keys.intersection(payload):
                raise ValueError(
                    "Workspace file metadata is derived from disk and cannot be updated."
                )
            raw_path = str(payload.get("path") or "").strip()
            source = resolve_under_workspace(workspace, rel_from_file_id(token))
            if not source.is_file():
                raise KeyError(f"Unknown file '{token}'")
            raw_title = str(payload.get("title") or "").strip()
            if raw_path:
                target = resolve_under_workspace(workspace, raw_path)
                if raw_title and Path(raw_title).name != target.name:
                    raise ValueError("title must match the filename in path.")
            elif raw_title:
                if raw_title in {".", ".."} or Path(raw_title).name != raw_title:
                    raise ValueError("title must be a filename, not a path.")
                target = resolve_under_workspace(
                    workspace,
                    source.relative_to(workspace).with_name(raw_title).as_posix(),
                )
            else:
                raise ValueError(
                    "path or title is required when renaming a workspace file."
                )
            if target.exists() and target != source:
                raise FileExistsError(f"File already exists: {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source.replace(target)
            return workspace_file_record(
                workspace,
                target.relative_to(workspace).as_posix(),
                project_id=effective_project_id,
            )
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
        if token.startswith(WORKSPACE_FILE_ID_PREFIX):
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            workspace = self._project_workspace_path(
                user_id=user_id,
                project_id=project_id,
            )
            if workspace is None:
                raise KeyError(f"Unknown file '{token}'")
            if not delete_file:
                raise ValueError(
                    "Workspace file records are derived from disk; delete_file must be true."
                )
            target = resolve_under_workspace(workspace, rel_from_file_id(token))
            if not target.is_file():
                raise KeyError(f"Unknown file '{token}'")
            target.unlink()
            return {"file_id": token, "deleted": True, "delete_file": True}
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
            if mode == "move" and target_path.resolve() == source_path.resolve():
                raise ValueError("Move target must differ from source.")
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

    def list_runnable_files(
        self,
        *,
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
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            requires_confirmation = False
            resolver = getattr(manager, "_resolve_tool_permission_mode", None)
            if callable(resolver):
                try:
                    tool = manager.get_tool_definition("run_script")
                    requires_confirmation = resolver("run_script", tool=tool) == "ask"
                except Exception:
                    requires_confirmation = False
            if local_execution_profile_status()["enabled"]:
                requires_confirmation = False
            rows = store.list_file_records(limit=200)
            runnable_files = [
                payload
                for record in rows
                if (
                    payload := self._runnable_record(
                        record,
                        run_requires_confirmation=requires_confirmation,
                    )
                )
                is not None
            ]
            runnable_files.sort(
                key=lambda item: str(item.get("updated_at", "")),
                reverse=True,
            )
            return {
                "schema": "runtime_runnable_files_v1",
                "project_id": str(store.project_id or ""),
                "count": len(runnable_files),
                "runnable_files": runnable_files,
                "execution_profile": local_execution_profile_status(),
            }

    def run_runnable_file(
        self,
        runnable_file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(runnable_file_id).strip()
        if not token:
            raise ValueError("runnable_file_id is required.")
        request = payload if isinstance(payload, dict) else {}
        effective_project_id = project_id or request.get("project_id")
        if not effective_project_id:
            raise ValueError("project_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=effective_project_id)
        with runtime.lock:
            self._ensure_project_access(
                user_id=user_id,
                project_id=effective_project_id,
            )
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            record = store.get_file_record(token)
            if record is None:
                raise KeyError(f"Unknown runnable file '{token}'")
            runnable = self._runnable_record(record)
            if runnable is None:
                raise RuntimeResourceServiceError(
                    "unsupported_media_type",
                    "This file type is not runnable.",
                    status_code=400,
                    recoverable=True,
                    details={"location": str(getattr(record, "location", "") or "")},
                )
            script_path = self._resolve_existing_file_path(store, record)
            raw_args = request.get("args", [])
            args = [str(item) for item in raw_args] if isinstance(raw_args, list) else []
            raw_working_directory = str(
                request.get("working_directory", "") or ""
            ).strip()
            working_directory = (
                self._resolve_store_path(store, raw_working_directory)
                if raw_working_directory
                else script_path.parent
            )
            if not working_directory.exists() or not working_directory.is_dir():
                raise ValueError("working_directory must be an existing directory.")
            timeout_seconds = int(request.get("timeout_seconds", 300) or 300)
            started_at = _utc_now()
            if str(runnable["runner"]) == "html":
                completed_at = _utc_now()
                return {
                    "schema": "runtime_runnable_file_run_v1",
                    "project_id": str(effective_project_id),
                    "runnable_file_id": token,
                    "file_id": str(record.file_id),
                    "status": "completed",
                    "exit_code": 0,
                    "stdout": (
                        f"HTML preview is ready for {str(getattr(record, 'location', '') or record.file_id)}. "
                        "Forge opens it through the Files overview instead of executing terminal code."
                    ),
                    "stderr": "",
                    "started_at": started_at,
                    "completed_at": completed_at,
                    "action_log_id": None,
                    "execution_profile": local_execution_profile_status(),
                    "irb": None,
                    "error": None,
                }
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            before_ids = {
                str(item.action_id)
                for item in store.list_action_logs(limit=20, tool_name="run_script")
            }
            command = self._run_script_command(
                runner=str(runnable["runner"]),
                script_path=script_path,
                args=args,
                working_directory=working_directory,
            )
            execute_payload: Dict[str, Any] = {
                "code": command,
                "language": "shell",
                "timeout_seconds": max(1, min(timeout_seconds, 900)),
                "allowed_paths": [str(working_directory)],
            }
            execution_profile = local_execution_profile_status()
            if execution_profile["enabled"]:
                execute_payload["_permission_approved"] = True
            try:
                result = manager.execute("run_script", execute_payload)
            except RuntimeError as exc:
                pending = self._latest_pending_action_log(store, before_ids=before_ids)
                if pending is None:
                    raise
                return {
                    "schema": "runtime_runnable_file_run_v1",
                    "project_id": str(effective_project_id),
                    "runnable_file_id": token,
                    "file_id": str(record.file_id),
                    "status": "blocked",
                    "exit_code": None,
                    "stdout": "",
                    "stderr": "",
                    "started_at": started_at,
                    "completed_at": None,
                    "action_log_id": pending.action_id,
                    "execution_profile": local_execution_profile_status(),
                    "irb": None,
                    "error": _runtime_resource_error(
                        "confirmation_required",
                        str(exc),
                        recoverable=True,
                        details={"action_log_id": pending.action_id},
                    ),
                }
            completed_at = _utc_now()
            result_payload = result if isinstance(result, dict) else {}
            exit_code = int(result_payload.get("exit_code", 1) or 0)
            action_log = dict(result_payload.get("_action_log", {}) or {})
            status = "completed" if exit_code == 0 else "failed"
            return {
                "schema": "runtime_runnable_file_run_v1",
                "project_id": str(effective_project_id),
                "runnable_file_id": token,
                "file_id": str(record.file_id),
                "status": status,
                "exit_code": exit_code,
                "stdout": str(result_payload.get("stdout", "") or ""),
                "stderr": str(result_payload.get("stderr", "") or ""),
                "started_at": started_at,
                "completed_at": completed_at,
                "action_log_id": str(action_log.get("action_id", "") or "") or None,
                "execution_profile": local_execution_profile_status(),
                "irb": None,
                "error": None
                if status == "completed"
                else _runtime_resource_error(
                    "execution_failed",
                    "Runnable file execution failed.",
                    recoverable=True,
                    details={"exit_code": exit_code},
                ),
            }

    def list_runs(
        self,
        *,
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
            rows = store.list_runs(limit=200)
            manager = get_run_process_manager()
            runs_list = []
            for r in rows:
                item = r.to_dict()
                live = manager.get_status(
                    run_id=r.run_id,
                    user_id=user_id,
                    project_id=str(project_id or ""),
                )
                if live:
                    item["last_execution"] = {
                        "schema": "forge_run_execute_v1",
                        "run_id": r.run_id,
                        "project_id": str(project_id or ""),
                        "status": live.get("status", "completed"),
                        "exit_code": live.get("exit_code"),
                        "stdout": str(live.get("stdout", "") or ""),
                        "stderr": str(live.get("stderr", "") or ""),
                        "process_id": live.get("process_id"),
                        "url": live.get("url"),
                        "cwd": live.get("cwd"),
                        "command": live.get("command", r.command),
                        "started_at": live.get("started_at"),
                        "completed_at": live.get("completed_at"),
                    }
                runs_list.append(item)
            return {
                "schema": "forge_runs_v1",
                "project_id": str(project_id or ""),
                "count": len(runs_list),
                "runs": runs_list,
            }

    def create_run(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        effective_project_id = project_id or request.get("project_id")
        if not effective_project_id:
            raise ValueError("project_id is required.")
        name = str(request.get("name", "") or "").strip()
        command = str(request.get("command", "") or "")
        if not name:
            raise ValueError("name is required.")
        if not command:
            raise ValueError("command is required.")
        from harness.fora.backend.services.run_command import (
            format_missing_script_error,
            missing_script_report,
            normalize_on_setup,
            rewrite_python_module_clis,
        )

        runtime = self._runtime(user_id=user_id, project_id=effective_project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=effective_project_id)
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
            rewritten = rewrite_python_module_clis(command)
            root = manager._access_scope_root()
            missing = missing_script_report(rewritten, root) or missing_script_report(
                command, root
            )
            if missing:
                raise ValueError(format_missing_script_error(missing))
            record = store.create_run(
                name=name,
                command=rewritten,
                setup=str(request.get("setup", "") or ""),
                on_setup=normalize_on_setup(request.get("on_setup")),
            )
            payload = record.to_dict()
            if bool(request.get("start")):
                result = get_run_process_manager().start_or_get(
                    run_id=record.run_id,
                    user_id=user_id,
                    project_id=str(effective_project_id),
                    command=record.command,
                    cwd=root,
                    log_root=manager.sandbox.root_dir / "named_runs",
                    setup=record.setup,
                    on_setup=record.on_setup,
                )
                payload["execution"] = result
            else:
                payload["execution"] = {
                    "status": "untested",
                    "verified": False,
                    "note": (
                        "Run saved but not started. Saved is not ready."
                    ),
                }
            return payload

    def update_run(
        self,
        run_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(run_id).strip()
        if not token:
            raise ValueError("run_id is required.")
        request = payload if isinstance(payload, dict) else {}
        effective_project_id = project_id or request.get("project_id")
        if not effective_project_id:
            raise ValueError("project_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=effective_project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=effective_project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            updates: Dict[str, Any] = {}
            if "name" in request:
                updates["name"] = request["name"]
            if "command" in request:
                from harness.fora.backend.services.run_command import (
                    format_missing_script_error,
                    missing_script_report,
                    rewrite_python_module_clis,
                )

                manager = self._tool_manager(
                    runtime,
                    user_id=user_id,
                    project_id=effective_project_id,
                )
                rewritten = rewrite_python_module_clis(str(request["command"] or ""))
                root = manager._access_scope_root()
                missing = missing_script_report(rewritten, root)
                if missing:
                    raise ValueError(format_missing_script_error(missing))
                updates["command"] = rewritten
            if "setup" in request:
                updates["setup"] = request["setup"]
            if "on_setup" in request:
                from harness.fora.backend.services.run_command import (
                    normalize_on_setup,
                )

                updates["on_setup"] = normalize_on_setup(request["on_setup"])
            record = store.update_run(token, **updates)
            if record is None:
                raise KeyError(f"Unknown run '{token}'")
            return record.to_dict()

    def delete_run(
        self,
        run_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(run_id).strip()
        if not token:
            raise ValueError("run_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            deleted = store.delete_run(token)
            if not deleted:
                raise KeyError(f"Unknown run '{token}'")
            return {"run_id": token, "deleted": True}

    def execute_run(
        self,
        run_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(run_id).strip()
        if not token:
            raise ValueError("run_id is required.")
        request = payload if isinstance(payload, dict) else {}
        effective_project_id = project_id or request.get("project_id")
        if not effective_project_id:
            raise ValueError("project_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=effective_project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=effective_project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            record = store.get_run(token)
            if record is None:
                raise KeyError(f"Unknown run '{token}'")
            # Named runs are shell commands executed from the project scope.
            # This is the attached real directory when one exists; otherwise
            # ToolManager resolves the project-owned internal workspace.
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            try:
                result = get_run_process_manager().start_or_get(
                    run_id=token,
                    user_id=user_id,
                    project_id=str(effective_project_id),
                    command=record.command,
                    cwd=manager._access_scope_root(),
                    log_root=manager.sandbox.root_dir / "named_runs",
                    setup=str(getattr(record, "setup", "") or ""),
                    on_setup=str(getattr(record, "on_setup", "auto") or "auto"),
                    approve_setup=bool(request.get("approve_setup")),
                )
            except Exception as exc:
                result = {
                    "status": "failed",
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": str(exc),
                    "process_id": None,
                    "url": None,
                    "cwd": str(manager._access_scope_root()),
                    "command": record.command,
                    "started_at": _utc_now(),
                    "completed_at": _utc_now(),
                }
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc).isoformat()
            payload = {
                "schema": "forge_run_execute_v1",
                "run_id": token,
                "project_id": effective_project_id,
                "status": result.get("status", "failed"),
                "exit_code": result.get("exit_code"),
                "stdout": str(result.get("stdout", "") or ""),
                "stderr": str(result.get("stderr", "") or ""),
                "process_id": result.get("process_id"),
                "url": result.get("url"),
                "cwd": result.get("cwd"),
                "command": result.get("command", record.command),
                "started_at": result.get("started_at") or now,
                "completed_at": result.get("completed_at"),
            }
            if result.get("reused_existing"):
                payload["reused_existing"] = True
            if result.get("setup_needed"):
                payload["setup_needed"] = True
                payload["setup_command"] = result.get("setup_command")
                payload["error"] = {
                    "code": "setup_needed",
                    "message": "Install dependencies so this run can start?",
                    "recoverable": True,
                    "details": {"setup_command": result.get("setup_command")},
                }
            return payload

    def stop_run(
        self,
        run_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(run_id).strip()
        if not token:
            raise ValueError("run_id is required.")
        if not project_id:
            raise ValueError("project_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            if store.get_run(token) is None:
                raise KeyError(f"Unknown run '{token}'")
            result = get_run_process_manager().stop(
                run_id=token,
                user_id=user_id,
                project_id=str(project_id),
            )
            return {
                "schema": "forge_run_execute_v1",
                "run_id": token,
                "project_id": project_id,
                **result,
            }

    def get_run_status(
        self,
        run_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(run_id).strip()
        if not token:
            raise ValueError("run_id is required.")
        if not project_id:
            raise ValueError("project_id is required.")
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_run(token)
            if record is None:
                raise KeyError(f"Unknown run '{token}'")
            live = get_run_process_manager().get_status(
                run_id=token,
                user_id=user_id,
                project_id=str(project_id),
            )
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc).isoformat()
            if live:
                return {
                    "schema": "forge_run_execute_v1",
                    "run_id": token,
                    "project_id": project_id,
                    "status": live.get("status", "stopped"),
                    "exit_code": live.get("exit_code"),
                    "stdout": str(live.get("stdout", "") or ""),
                    "stderr": str(live.get("stderr", "") or ""),
                    "process_id": live.get("process_id"),
                    "url": live.get("url"),
                    "cwd": live.get("cwd"),
                    "command": live.get("command", record.command),
                    "started_at": live.get("started_at") or now,
                    "completed_at": live.get("completed_at"),
                }
            return {
                "schema": "forge_run_execute_v1",
                "run_id": token,
                "project_id": project_id,
                "status": "stopped",
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "process_id": None,
                "url": None,
                "cwd": None,
                "command": record.command,
                "started_at": now,
                "completed_at": now,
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
