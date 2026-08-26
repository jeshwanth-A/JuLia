"""Super Multi Agent run-graph persistence store."""

# ruff: noqa: F405

from __future__ import annotations

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


def _normalize_super_multi_agent_run_record(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    run_id = str(payload.get("run_id") or uuid.uuid4().hex).strip() or uuid.uuid4().hex
    user_id = str(payload.get("user_id") or "").strip()
    project_id = str(payload.get("project_id") or "").strip()
    session_id = str(payload.get("session_id") or "").strip()
    now = _utc_now()
    payload["run_id"] = run_id
    payload["user_id"] = user_id
    payload["project_id"] = project_id
    payload["session_id"] = session_id
    payload["schema"] = str(payload.get("schema") or "super_multi_agent_run_graph_v1")
    payload["created_at"] = str(payload.get("created_at") or now)
    payload["updated_at"] = str(payload.get("updated_at") or now)
    return payload


class SuperMultiAgentStore(StoreBase):
    def list_super_multi_agent_runs(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        project_token = str(project_id or "").strip()
        session_token = str(session_id or "").strip()
        status_token = str(status or "").strip().lower()
        row_limit = max(1, min(int(limit or 50), 200))

        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    _normalize_super_multi_agent_run_record(row)
                    for row in _LOCAL_SUPER_MULTI_AGENT_RUNS.get(
                        user_token, {}
                    ).values()
                ]
        else:
            try:
                query = (
                    self._client.table("super_multi_agent_runs")
                    .select("*")
                    .eq("user_id", user_token)
                )
                if project_token:
                    query = query.eq("project_id", project_token)
                if session_token:
                    query = query.eq("session_id", session_token)
                if status_token:
                    query = query.eq("status", status_token)
                response = query.order("updated_at", desc=True).limit(row_limit).execute()
                rows = [
                    _normalize_super_multi_agent_run_record(row)
                    for row in list(response.data or [])
                ]
            except Exception as exc:
                if _is_missing_supabase_table_error(exc, "super_multi_agent_runs"):
                    _ensure_local_state_loaded()
                    with _LOCAL_LOCK:
                        rows = [
                            _normalize_super_multi_agent_run_record(row)
                            for row in _LOCAL_SUPER_MULTI_AGENT_RUNS.get(
                                user_token, {}
                            ).values()
                        ]
                else:
                    raise RuntimeError(
                        f"Failed to list Super Multi Agent runs: {exc}"
                    ) from exc

        filtered = []
        for row in rows:
            if project_token and str(row.get("project_id") or "") != project_token:
                continue
            if session_token and str(row.get("session_id") or "") != session_token:
                continue
            if status_token and str(row.get("status") or "") != status_token:
                continue
            filtered.append(row)
        filtered.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
        return [deepcopy(row) for row in filtered[:row_limit]]

    def get_super_multi_agent_run(self, user_id: str, run_id: str) -> Dict[str, Any]:
        user_token = str(user_id or "").strip()
        run_token = str(run_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not run_token:
            raise ValueError("run_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_SUPER_MULTI_AGENT_RUNS.get(user_token, {}).get(run_token)
                if row is None:
                    raise KeyError(f"Unknown Super Multi Agent run '{run_token}'")
                return deepcopy(_normalize_super_multi_agent_run_record(row))

        try:
            response = (
                self._client.table("super_multi_agent_runs")
                .select("*")
                .eq("run_id", run_token)
                .eq("user_id", user_token)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            if not rows:
                raise KeyError(f"Unknown Super Multi Agent run '{run_token}'")
            return _normalize_super_multi_agent_run_record(rows[0])
        except KeyError:
            raise
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "super_multi_agent_runs"):
                _ensure_local_state_loaded()
                with _LOCAL_LOCK:
                    row = _LOCAL_SUPER_MULTI_AGENT_RUNS.get(user_token, {}).get(
                        run_token
                    )
                    if row is None:
                        raise KeyError(
                            f"Unknown Super Multi Agent run '{run_token}'"
                        )
                    return deepcopy(_normalize_super_multi_agent_run_record(row))
            raise RuntimeError(f"Failed to fetch Super Multi Agent run: {exc}") from exc

    def upsert_super_multi_agent_run(
        self,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id or "").strip()
        if not user_token:
            raise ValueError("user_id is required.")
        record = _normalize_super_multi_agent_run_record(
            {**_json_object(payload), "user_id": user_token}
        )
        if not record.get("project_id"):
            raise ValueError("project_id is required.")
        if not record.get("session_id"):
            raise ValueError("session_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_SUPER_MULTI_AGENT_RUNS.setdefault(user_token, {})
                bucket[record["run_id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)

        try:
            response = (
                self._client.table("super_multi_agent_runs")
                .upsert(record, on_conflict="run_id")
                .execute()
            )
            rows = response.data or []
            return (
                _normalize_super_multi_agent_run_record(rows[0])
                if rows
                else deepcopy(record)
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "super_multi_agent_runs"):
                _ensure_local_state_loaded()
                with _LOCAL_LOCK:
                    bucket = _LOCAL_SUPER_MULTI_AGENT_RUNS.setdefault(user_token, {})
                    bucket[record["run_id"]] = deepcopy(record)
                    _persist_local_state()
                    return deepcopy(record)
            raise RuntimeError(f"Failed to save Super Multi Agent run: {exc}") from exc
