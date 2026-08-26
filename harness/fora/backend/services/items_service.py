"""Item API service."""

from __future__ import annotations

from typing import Any, Dict

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.marketplace_account_service import get_scoped_context_store
from harness.fora.backend.services.persistence_service import PersistenceService
from system.storage.context_store import ContextStore


def _normalize_project_id(project_id: Any) -> str | None:
    token = str(project_id or "").strip()
    return token or None


def _normalize_user_id(user_id: Any) -> str | None:
    token = str(user_id or "").strip()
    return token or None


def _coerce_string_list(values: Any) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        candidates = values.split(",")
    elif isinstance(values, (list, tuple, set)):
        candidates = list(values)
    else:
        raise ValueError("Expected a list of strings.")
    return sorted({str(item).strip() for item in candidates if str(item).strip()})


class ItemsService:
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

    def list_items(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        session_id: str | None = None,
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
            rows = store.list_items(
                limit=max(1, min(int(limit or 50), 200)),
                kind=kind,
                session_id=session_id,
            )
            return {"count": len(rows), "items": [row.to_dict() for row in rows]}

    def get_item(
        self,
        item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(item_id).strip()
        if not token:
            raise ValueError("item_id is required.")

        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            record = store.get_item(token)
            if record is None:
                raise KeyError(f"Unknown item '{token}'")
            return record.to_dict()

    def create_item(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        if "content" not in request:
            raise ValueError("content is required.")

        runtime = self._runtime(
            user_id=user_id,
            project_id=request.get("project_id"),
        )
        with runtime.lock:
            self._ensure_project_access(
                user_id=user_id,
                project_id=request.get("project_id"),
            )
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=request.get("project_id"),
            )
            record = store.create_item(
                kind=str(request.get("kind", "response") or "response").strip()
                or "response",
                content=str(request.get("content", "")),
                title=str(request.get("title", "") or "").strip(),
                media_type=str(request.get("media_type", "") or "").strip(),
                data_ref=str(request.get("data_ref", "") or "").strip(),
                tags=_coerce_string_list(request.get("tags")),
                related_vision_ids=_coerce_string_list(request.get("related_vision_ids")),
                related_tool_ids=_coerce_string_list(request.get("related_tool_ids")),
                session_id=str(request.get("session_id", "") or "").strip(),
            )
            return record.to_dict()

    def delete_item(
        self,
        item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(item_id).strip()
        if not token:
            raise ValueError("item_id is required.")

        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            self._ensure_project_access(user_id=user_id, project_id=project_id)
            store = self._context_store(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            deleted = store.delete_item(token)
            if not deleted:
                raise KeyError(f"Unknown item '{token}'")
            return {"item_id": token, "deleted": True}
