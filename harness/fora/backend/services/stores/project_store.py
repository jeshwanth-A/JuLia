"""Project and conversation persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


# Striped locks: a conversation always maps to the same lock, and the table
# stays a fixed size however many conversations exist.
_APPEND_LOCKS = tuple(RLock() for _ in range(64))


def _conversation_append_lock(user_id: str, conversation_id: str) -> RLock:
    """Lock for read-merge-write appends to one conversation (this process)."""
    key = f"{user_id}\0{str(conversation_id).strip()}"
    return _APPEND_LOCKS[hash(key) % len(_APPEND_LOCKS)]


class ProjectStore(StoreBase):
    def list_projects(
        self, user_id: str, include_archived: bool = False
    ) -> List[Dict[str, Any]]:
        def filter_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            normalized = [_normalize_project(row) for row in rows]
            if include_archived:
                return normalized
            return [row for row in normalized if not row.get("archived_at")]

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PROJECTS.get(user_id, {}).values())
                rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
                return [deepcopy(row) for row in filter_rows(rows)]

        try:
            response = (
                self._client.table("projects")
                .select("*")
                .eq("user_id", user_id)
                .order("updated_at", desc=True)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to list projects: {exc}") from exc

        rows = response.data or []
        return filter_rows(rows)

    def create_project(
        self,
        user_id: str,
        name: str,
        model_type: str,
        parameters: Dict[str, Any],
        state: Dict[str, Any],
    ) -> Dict[str, Any]:
        title = str(name).strip() or "Untitled Project"
        model = str(model_type).strip().lower() or "chair"
        payload = {
            "user_id": user_id,
            "name": title,
            "model_type": model,
            "parameters": _json_object(parameters),
            "state": _json_object(state),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                now = _utc_now()
                row = {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "name": title,
                    "model_type": model,
                    "parameters": payload["parameters"],
                    "state": payload["state"],
                    "created_at": now,
                    "updated_at": now,
                }
                _LOCAL_PROJECTS.setdefault(user_id, {})[row["id"]] = row
                _persist_local_state()
                return deepcopy(_normalize_project(row))

        try:
            response = self._client.table("projects").insert(payload).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to create project: {exc}") from exc

        rows = response.data or []
        if not rows:
            raise RuntimeError("Supabase did not return created project.")
        return _normalize_project(rows[0])

    def get_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECTS.get(user_id, {}).get(token)
                if row is None:
                    raise KeyError(f"Unknown project '{token}'")
                return deepcopy(_normalize_project(row))

        try:
            response = (
                self._client.table("projects")
                .select("*")
                .eq("id", token)
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch project: {exc}") from exc

        rows = response.data or []
        if not rows:
            raise KeyError(f"Unknown project '{token}'")
        return _normalize_project(rows[0])

    def find_project_owner(self, project_id: str) -> str | None:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                for user_id, projects in _LOCAL_PROJECTS.items():
                    if token in projects:
                        owner_id = str(user_id).strip()
                        return owner_id or None
                return None

        try:
            response = (
                self._client.table("projects")
                .select("user_id")
                .eq("id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to resolve project owner: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        owner_id = str(rows[0].get("user_id", "")).strip()
        return owner_id or None

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(project_id).strip()
        if not token:
            raise ValueError("project_id is required.")
        if not isinstance(changes, dict) or not changes:
            return self.get_project(user_id, token)

        existing = self.get_project(user_id, token)

        payload: Dict[str, Any] = {}
        if "name" in changes:
            payload["name"] = str(changes.get("name", "")).strip() or "Untitled Project"
        if "model_type" in changes:
            payload["model_type"] = str(changes.get("model_type", "")).strip().lower()
        if "parameters" in changes:
            payload["parameters"] = _json_object(changes.get("parameters"))
        state_payload = _json_object(existing.get("state"))
        if "state" in changes:
            state_payload = _json_object(changes.get("state"))
        if "archived_at" in changes:
            archived_value = changes.get("archived_at")
            archived_token = (
                str(archived_value).strip() if isinstance(archived_value, str) else ""
            )
            if archived_token:
                state_payload["archived_at"] = archived_token
            else:
                state_payload.pop("archived_at", None)
        if "state" in changes or "archived_at" in changes:
            payload["state"] = state_payload
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECTS.get(user_id, {}).get(token)
                if row is None:
                    raise KeyError(f"Unknown project '{token}'")
                row.update(payload)
                _persist_local_state()
                return deepcopy(_normalize_project(row))

        try:
            response = (
                self._client.table("projects")
                .update(payload)
                .eq("id", token)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to update project: {exc}") from exc

        rows = response.data or []
        if rows:
            return _normalize_project(rows[0])
        return self.get_project(user_id, token)

    def delete_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        existing = self.get_project(user_id, project_id)
        token = existing["id"]

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECTS.get(user_id, {}).pop(token, None)
                conversations = _LOCAL_CONVERSATIONS.get(user_id, {})
                stale = [
                    convo_id
                    for convo_id, row in conversations.items()
                    if str(row.get("project_id")) == token
                ]
                for convo_id in stale:
                    conversations.pop(convo_id, None)
                _persist_local_state()
            return {"project_id": token, "deleted": True}

        try:
            (
                self._client.table("projects")
                .delete()
                .eq("id", token)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to delete project: {exc}") from exc
        return {"project_id": token, "deleted": True}

    def list_conversations(
        self,
        user_id: str,
        project_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        token = str(project_id).strip() if isinstance(project_id, str) else ""

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_CONVERSATIONS.get(user_id, {}).values())
                if token:
                    rows = [row for row in rows if str(row.get("project_id")) == token]
                rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
                return [deepcopy(_normalize_conversation(row)) for row in rows]

        query = self._client.table("conversations").select("*").eq("user_id", user_id)
        if token:
            query = query.eq("project_id", token)
        try:
            response = query.order("created_at", desc=True).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to list conversations: {exc}") from exc
        rows = response.data or []
        return [_normalize_conversation(row) for row in rows]

    def create_conversation(
        self,
        user_id: str,
        project_id: str,
        messages: List[Dict[str, Any]] | None = None,
        summary: str = "",
    ) -> Dict[str, Any]:
        project = self.get_project(user_id, project_id)
        payload = {
            "user_id": user_id,
            "project_id": project["id"],
            "messages": _messages(messages),
            "summary": str(summary),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "project_id": project["id"],
                    "messages": payload["messages"],
                    "summary": payload["summary"],
                    "created_at": _utc_now(),
                }
                _LOCAL_CONVERSATIONS.setdefault(user_id, {})[row["id"]] = row
                _persist_local_state()
                return deepcopy(_normalize_conversation(row))

        try:
            response = self._client.table("conversations").insert(payload).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to create conversation: {exc}") from exc
        rows = response.data or []
        if not rows:
            raise RuntimeError("Supabase did not return created conversation.")
        return _normalize_conversation(rows[0])

    def ensure_conversation(
        self,
        user_id: str,
        project_id: str,
        conversation_id: str,
        messages: List[Dict[str, Any]] | None = None,
        summary: str = "",
    ) -> Dict[str, Any]:
        token = str(conversation_id).strip()
        if not token:
            raise ValueError("conversation_id is required.")
        project = self.get_project(user_id, project_id)
        try:
            existing = self.get_conversation(user_id, token)
        except KeyError:
            existing = None
        if existing is not None:
            if str(existing.get("project_id", "")) != str(project["id"]):
                raise ValueError("Conversation does not belong to the requested project.")
            return existing

        row = {
            "id": token,
            "user_id": user_id,
            "project_id": project["id"],
            "messages": _messages(messages),
            "summary": str(summary),
            "created_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_CONVERSATIONS.setdefault(user_id, {})[token] = row
                _persist_local_state()
                return deepcopy(_normalize_conversation(row))

        try:
            response = self._client.table("conversations").insert(row).execute()
        except Exception as exc:
            raise RuntimeError(f"Failed to ensure conversation: {exc}") from exc
        rows = response.data or []
        return _normalize_conversation(rows[0]) if rows else _normalize_conversation(row)

    def get_conversation(self, user_id: str, conversation_id: str) -> Dict[str, Any]:
        token = str(conversation_id).strip()
        if not token:
            raise ValueError("conversation_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_CONVERSATIONS.get(user_id, {}).get(token)
                if row is None:
                    raise KeyError(f"Unknown conversation '{token}'")
                return deepcopy(_normalize_conversation(row))

        try:
            response = (
                self._client.table("conversations")
                .select("*")
                .eq("id", token)
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch conversation: {exc}") from exc
        rows = response.data or []
        if not rows:
            raise KeyError(f"Unknown conversation '{token}'")
        return _normalize_conversation(rows[0])

    def append_conversation_messages(
        self,
        user_id: str,
        conversation_id: str,
        messages: List[Dict[str, Any]],
        summary: str | None = None,
    ) -> Dict[str, Any]:
        # Read-merge-write must be one step per conversation, or two writers
        # that read the same list each write back only their own addition.
        with _conversation_append_lock(user_id, conversation_id):
            current = self.get_conversation(user_id, conversation_id)
            merged_messages = current["messages"] + _messages(messages)
            payload: Dict[str, Any] = {"messages": merged_messages}
            if summary is not None:
                payload["summary"] = str(summary)

            if self._client is None:
                with _LOCAL_LOCK:
                    row = _LOCAL_CONVERSATIONS.get(user_id, {}).get(current["id"])
                    if row is None:
                        raise KeyError(f"Unknown conversation '{conversation_id}'")
                    row.update(payload)
                    _persist_local_state()
                    return deepcopy(_normalize_conversation(row))

            try:
                response = (
                    self._client.table("conversations")
                    .update(payload)
                    .eq("id", current["id"])
                    .eq("user_id", user_id)
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to update conversation: {exc}") from exc
            rows = response.data or []
            if rows:
                return _normalize_conversation(rows[0])
            return self.get_conversation(user_id, current["id"])

    def get_marketplace_project_settings(
        self,
        user_id: str,
        project_id: str,
    ) -> Dict[str, Any]:
        self.get_project(user_id, project_id)
        token = str(project_id).strip()
        default_payload = {
            "project_id": token,
            "user_id": str(user_id).strip(),
            "default_model": "",
            "default_agent": "",
            "package_activation": [],
            "archive_state": "active",
            "theme": "",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECT_SETTINGS.get(token)
                if not isinstance(row, dict):
                    _LOCAL_PROJECT_SETTINGS[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_PROJECT_SETTINGS[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("marketplace_project_settings")
                .select("*")
                .eq("project_id", token)
                .eq("user_id", str(user_id).strip())
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch project settings: {exc}") from exc
        rows = response.data or []
        if not rows:
            try:
                saved = (
                    self._client.table("marketplace_project_settings")
                    .upsert(default_payload, on_conflict="project_id")
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to save project settings: {exc}") from exc
            saved_rows = saved.data or []
            return _json_object(saved_rows[0]) if saved_rows else default_payload
        payload = _json_object(rows[0])
        payload["package_activation"] = _string_list(payload.get("package_activation"))
        return payload

    def upsert_marketplace_project_settings(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(project_id).strip()
        payload = {
            **self.get_marketplace_project_settings(user_id, token),
            **_json_object(changes),
        }
        payload["project_id"] = token
        payload["user_id"] = str(user_id).strip()
        payload["package_activation"] = _string_list(payload.get("package_activation"))
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECT_SETTINGS[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("marketplace_project_settings")
                .upsert(payload, on_conflict="project_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save project settings: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload

    def get_project_budget_policy(
        self, user_id: str, project_id: str
    ) -> Dict[str, Any]:
        self.get_project(user_id, project_id)
        token = str(project_id).strip()
        default_payload = {
            "project_id": token,
            "user_id": str(user_id).strip(),
            "spend_warning_cents": 0,
            "hard_cap_cents": 0,
            "notification_email": True,
            "notification_in_app": True,
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PROJECT_BUDGET_POLICIES.get(token)
                if not isinstance(row, dict):
                    _LOCAL_PROJECT_BUDGET_POLICIES[token] = deepcopy(default_payload)
                    _persist_local_state()
                    row = _LOCAL_PROJECT_BUDGET_POLICIES[token]
                return deepcopy(row)

        try:
            response = (
                self._client.table("project_budget_policy")
                .select("*")
                .eq("project_id", token)
                .eq("user_id", str(user_id).strip())
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch project budget policy: {exc}") from exc
        rows = response.data or []
        if not rows:
            try:
                saved = (
                    self._client.table("project_budget_policy")
                    .upsert(default_payload, on_conflict="project_id")
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to save project budget policy: {exc}") from exc
            saved_rows = saved.data or []
            return _json_object(saved_rows[0]) if saved_rows else default_payload
        return _json_object(rows[0])

    def upsert_project_budget_policy(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(project_id).strip()
        payload = {
            **self.get_project_budget_policy(user_id, token),
            **_json_object(changes),
        }
        payload["project_id"] = token
        payload["user_id"] = str(user_id).strip()
        payload["updated_at"] = _utc_now()

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECT_BUDGET_POLICIES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("project_budget_policy")
                .upsert(payload, on_conflict="project_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save project budget policy: {exc}") from exc
        rows = response.data or []
        return _json_object(rows[0]) if rows else payload
