"""Scoped memory and provider-usage persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class MemoryStore(StoreBase):
    def list_scoped_memory_records(
        self,
        user_id: str,
        *,
        scope: str = "conversation",
        project_id: str | None = None,
        session_id: str | None = None,
        include_inherited: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        scope_token = _normalize_memory_scope(scope)
        project_token = str(project_id or "").strip() or None
        session_token = str(session_id or "").strip() or None
        row_limit = max(1, min(int(limit or 50), 200))

        def _matches(row: Dict[str, Any]) -> bool:
            row_scope = _normalize_memory_scope(row.get("scope"))
            row_project_id = str(row.get("project_id") or "").strip() or None
            row_session_id = str(row.get("session_id") or "").strip() or None
            if include_inherited:
                if scope_token == "conversation":
                    if row_scope == "conversation":
                        return (
                            session_token is not None
                            and row_session_id == session_token
                        )
                    if row_scope == "project":
                        return (
                            project_token is not None
                            and row_project_id == project_token
                        )
                    return row_scope == "workspace"
                if scope_token == "project":
                    if row_scope == "project":
                        return (
                            project_token is not None
                            and row_project_id == project_token
                        )
                    return row_scope == "workspace"
                return row_scope == "workspace"
            if row_scope != scope_token:
                return False
            if row_scope == "conversation":
                return session_token is not None and row_session_id == session_token
            if row_scope == "project":
                return project_token is not None and row_project_id == project_token
            return True

        rows: List[Dict[str, Any]]
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    _normalize_scoped_memory_record(row)
                    for row in _LOCAL_SCOPED_MEMORY_RECORDS.get(user_token, {}).values()
                ]
        else:
            try:
                response = (
                    self._client.table("scoped_memory_records")
                    .select("*")
                    .eq("user_id", user_token)
                    .execute()
                )
                rows = [
                    _normalize_scoped_memory_record(row)
                    for row in list(response.data or [])
                ]
            except Exception as exc:
                if _is_missing_supabase_table_error(exc, "scoped_memory_records"):
                    _ensure_local_state_loaded()
                    with _LOCAL_LOCK:
                        rows = [
                            _normalize_scoped_memory_record(row)
                            for row in _LOCAL_SCOPED_MEMORY_RECORDS.get(
                                user_token, {}
                            ).values()
                        ]
                else:
                    raise RuntimeError(
                        f"Failed to list scoped memory records: {exc}"
                    ) from exc

        filtered = [row for row in rows if _matches(row)]
        filtered.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        filtered.sort(key=lambda row: _scope_rank(row.get("scope")))
        return filtered[:row_limit]

    def create_scoped_memory_record(
        self,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        raw_payload = _json_object(payload)
        scope_token = _normalize_memory_scope(raw_payload.get("scope"))
        project_token = str(raw_payload.get("project_id") or "").strip() or None
        session_token = str(raw_payload.get("session_id") or "").strip() or None
        text = str(raw_payload.get("text") or "").strip()
        if not text:
            raise ValueError("text is required.")
        if scope_token == "conversation" and session_token is None:
            raise ValueError("session_id is required for conversation memory.")
        if scope_token == "project" and project_token is None:
            raise ValueError("project_id is required for project memory.")

        record = _normalize_scoped_memory_record(
            {
                **raw_payload,
                "id": str(raw_payload.get("id") or uuid.uuid4().hex).strip(),
                "user_id": user_token,
                "scope": scope_token,
                "project_id": project_token,
                "session_id": session_token,
                "text": text,
                "created_at": _utc_now(),
                "updated_at": _utc_now(),
            }
        )

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                bucket[record["id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)

        try:
            response = (
                self._client.table("scoped_memory_records")
                .upsert(record, on_conflict="id")
                .execute()
            )
            rows = response.data or []
            return (
                _normalize_scoped_memory_record(rows[0]) if rows else deepcopy(record)
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "scoped_memory_records"):
                _ensure_local_state_loaded()
                with _LOCAL_LOCK:
                    bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                    bucket[record["id"]] = deepcopy(record)
                    _persist_local_state()
                    return deepcopy(record)
            raise RuntimeError(f"Failed to save scoped memory record: {exc}") from exc

    def delete_scoped_memory_record(
        self, user_id: str, memory_id: str
    ) -> Dict[str, Any]:
        user_token = str(user_id or "").strip()
        memory_token = str(memory_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not memory_token:
            raise ValueError("memory_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                if memory_token not in bucket:
                    raise KeyError(f"Unknown scoped memory record '{memory_token}'")
                bucket.pop(memory_token, None)
                _persist_local_state()
                return {"memory_id": memory_token, "deleted": True}

        try:
            response = (
                self._client.table("scoped_memory_records")
                .delete()
                .eq("id", memory_token)
                .eq("user_id", user_token)
                .execute()
            )
            rows = response.data or []
            if not rows:
                raise KeyError(f"Unknown scoped memory record '{memory_token}'")
            return {"memory_id": memory_token, "deleted": True}
        except KeyError:
            raise
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "scoped_memory_records"):
                _ensure_local_state_loaded()
                with _LOCAL_LOCK:
                    bucket = _LOCAL_SCOPED_MEMORY_RECORDS.setdefault(user_token, {})
                    if memory_token not in bucket:
                        raise KeyError(f"Unknown scoped memory record '{memory_token}'")
                    bucket.pop(memory_token, None)
                    _persist_local_state()
                    return {"memory_id": memory_token, "deleted": True}
            raise RuntimeError(f"Failed to delete scoped memory record: {exc}") from exc

    def list_provider_usage_estimates(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        count = max(1, int(limit or 50))

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PROVIDER_USAGE_ESTIMATES.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows[:count]]

        try:
            response = (
                self._client.table("provider_usage_estimate")
                .select("*")
                .eq("user_id", token)
                .order("created_at", desc=True)
                .limit(count)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to list provider usage estimates: {exc}"
            ) from exc
        return [_json_object(row) for row in (response.data or [])]
