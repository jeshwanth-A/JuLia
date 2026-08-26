"""Personalization persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class PersonalizationStore(StoreBase):
    def get_user_profile(self, user_id: str) -> Dict[str, Any] | None:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                payload = _LOCAL_USER_PROFILES.get(token)
                return deepcopy(payload) if isinstance(payload, dict) else None

        try:
            response = (
                self._client.table("user_personalization_profiles")
                .select("profile")
                .eq("user_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "user_personalization_profiles"):
                with _LOCAL_LOCK:
                    payload = _LOCAL_USER_PROFILES.get(token)
                    return deepcopy(payload) if isinstance(payload, dict) else None
            raise RuntimeError(f"Failed to fetch user profile: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        return _json_object(rows[0].get("profile"))

    def set_user_profile(self, user_id: str, profile: Dict[str, Any]) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        payload = _json_object(profile)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_USER_PROFILES[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("user_personalization_profiles")
                .upsert(
                    {"user_id": token, "profile": payload},
                    on_conflict="user_id",
                )
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "user_personalization_profiles"):
                with _LOCAL_LOCK:
                    _LOCAL_USER_PROFILES[token] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(f"Failed to save user profile: {exc}") from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0].get("profile"))
        return payload

    def delete_user_profile(self, user_id: str) -> Dict[str, Any]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_USER_PROFILES.pop(token, None)
                _persist_local_state()
            return {"user_id": token, "deleted": True}

        try:
            (
                self._client.table("user_personalization_profiles")
                .delete()
                .eq("user_id", token)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "user_personalization_profiles"):
                with _LOCAL_LOCK:
                    _LOCAL_USER_PROFILES.pop(token, None)
                    _persist_local_state()
                return {"user_id": token, "deleted": True}
            raise RuntimeError(f"Failed to delete user profile: {exc}") from exc
        return {"user_id": token, "deleted": True}

    def get_project_profile(
        self, user_id: str, project_id: str
    ) -> Dict[str, Any] | None:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not project_token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                payload = _LOCAL_PROJECT_PROFILES.get(user_token, {}).get(project_token)
                return deepcopy(payload) if isinstance(payload, dict) else None

        try:
            response = (
                self._client.table("project_personalization_profiles")
                .select("profile")
                .eq("user_id", user_token)
                .eq("project_id", project_token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(
                exc, "project_personalization_profiles"
            ):
                with _LOCAL_LOCK:
                    payload = _LOCAL_PROJECT_PROFILES.get(user_token, {}).get(
                        project_token
                    )
                    return deepcopy(payload) if isinstance(payload, dict) else None
            raise RuntimeError(f"Failed to fetch project profile: {exc}") from exc

        rows = response.data or []
        if not rows:
            return None
        return _json_object(rows[0].get("profile"))

    def set_project_profile(
        self,
        user_id: str,
        project_id: str,
        profile: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not project_token:
            raise ValueError("project_id is required.")
        payload = _json_object(profile)

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PROJECT_PROFILES.setdefault(user_token, {})[project_token] = (
                    payload
                )
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("project_personalization_profiles")
                .upsert(
                    {
                        "user_id": user_token,
                        "project_id": project_token,
                        "profile": payload,
                    },
                    on_conflict="user_id,project_id",
                )
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(
                exc, "project_personalization_profiles"
            ):
                with _LOCAL_LOCK:
                    _LOCAL_PROJECT_PROFILES.setdefault(user_token, {})[
                        project_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(f"Failed to save project profile: {exc}") from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0].get("profile"))
        return payload

    def delete_project_profile(self, user_id: str, project_id: str) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        project_token = str(project_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not project_token:
            raise ValueError("project_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_PROJECT_PROFILES.get(user_token, {})
                bucket.pop(project_token, None)
                _persist_local_state()
            return {
                "user_id": user_token,
                "project_id": project_token,
                "deleted": True,
            }

        try:
            (
                self._client.table("project_personalization_profiles")
                .delete()
                .eq("user_id", user_token)
                .eq("project_id", project_token)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(
                exc, "project_personalization_profiles"
            ):
                with _LOCAL_LOCK:
                    bucket = _LOCAL_PROJECT_PROFILES.get(user_token, {})
                    bucket.pop(project_token, None)
                    _persist_local_state()
                return {
                    "user_id": user_token,
                    "project_id": project_token,
                    "deleted": True,
                }
            raise RuntimeError(f"Failed to delete project profile: {exc}") from exc
        return {
            "user_id": user_token,
            "project_id": project_token,
            "deleted": True,
        }

    def list_personalization_proposals(self, user_id: str) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PERSONALIZATION_PROPOSALS.get(token, {}).values())
                return [deepcopy(_json_object(row)) for row in rows]

        try:
            response = (
                self._client.table("personalization_proposals")
                .select("*")
                .eq("user_id", token)
                .order("created_at", desc=True)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_proposals"):
                with _LOCAL_LOCK:
                    rows = list(
                        _LOCAL_PERSONALIZATION_PROPOSALS.get(token, {}).values()
                    )
                    return [deepcopy(_json_object(row)) for row in rows]
            raise RuntimeError(
                f"Failed to list personalization proposals: {exc}"
            ) from exc

        rows = response.data or []
        return [_json_object(row) for row in rows]

    def save_personalization_proposal(
        self,
        user_id: str,
        proposal: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        payload = _json_object(proposal)
        proposal_token = str(payload.get("proposal_id", "")).strip()
        if not proposal_token:
            raise ValueError("proposal_id is required.")

        payload["user_id"] = user_token

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PERSONALIZATION_PROPOSALS.setdefault(user_token, {})[
                    proposal_token
                ] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("personalization_proposals")
                .upsert(payload, on_conflict="proposal_id")
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_proposals"):
                with _LOCAL_LOCK:
                    _LOCAL_PERSONALIZATION_PROPOSALS.setdefault(user_token, {})[
                        proposal_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(
                f"Failed to save personalization proposal: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload

    def delete_personalization_proposal(
        self,
        user_id: str,
        proposal_id: str,
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        proposal_token = str(proposal_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        if not proposal_token:
            raise ValueError("proposal_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                bucket = _LOCAL_PERSONALIZATION_PROPOSALS.get(user_token, {})
                bucket.pop(proposal_token, None)
                _persist_local_state()
            return {"proposal_id": proposal_token, "deleted": True}

        try:
            (
                self._client.table("personalization_proposals")
                .delete()
                .eq("user_id", user_token)
                .eq("proposal_id", proposal_token)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_proposals"):
                with _LOCAL_LOCK:
                    bucket = _LOCAL_PERSONALIZATION_PROPOSALS.get(user_token, {})
                    bucket.pop(proposal_token, None)
                    _persist_local_state()
                return {"proposal_id": proposal_token, "deleted": True}
            raise RuntimeError(
                f"Failed to delete personalization proposal: {exc}"
            ) from exc
        return {"proposal_id": proposal_token, "deleted": True}

    def list_personalization_corrections(self, user_id: str) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PERSONALIZATION_CORRECTIONS.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("timestamp", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows]

        try:
            response = (
                self._client.table("personalization_corrections")
                .select("*")
                .eq("user_id", token)
                .order("timestamp", desc=True)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_corrections"):
                with _LOCAL_LOCK:
                    rows = list(
                        _LOCAL_PERSONALIZATION_CORRECTIONS.get(token, {}).values()
                    )
                rows.sort(key=lambda row: str(row.get("timestamp", "")), reverse=True)
                return [deepcopy(_json_object(row)) for row in rows]
            raise RuntimeError(
                f"Failed to list personalization corrections: {exc}"
            ) from exc

        rows = response.data or []
        return [_json_object(row) for row in rows]

    def save_personalization_correction(
        self,
        user_id: str,
        correction: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        payload = _json_object(correction)
        correction_token = str(payload.get("correction_id", "")).strip()
        if not correction_token:
            raise ValueError("correction_id is required.")

        payload["user_id"] = user_token

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PERSONALIZATION_CORRECTIONS.setdefault(user_token, {})[
                    correction_token
                ] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("personalization_corrections")
                .upsert(payload, on_conflict="correction_id")
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_corrections"):
                with _LOCAL_LOCK:
                    _LOCAL_PERSONALIZATION_CORRECTIONS.setdefault(user_token, {})[
                        correction_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(
                f"Failed to save personalization correction: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload

    def list_personalization_events(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        token = str(user_id).strip()
        if not token:
            raise ValueError("user_id is required.")
        count = max(1, int(limit or 50))

        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PERSONALIZATION_EVENTS.get(token, {}).values())
            rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
            return [deepcopy(_json_object(row)) for row in rows[:count]]

        try:
            response = (
                self._client.table("personalization_learning_events")
                .select("*")
                .eq("user_id", token)
                .order("created_at", desc=True)
                .limit(count)
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_learning_events"):
                with _LOCAL_LOCK:
                    rows = list(_LOCAL_PERSONALIZATION_EVENTS.get(token, {}).values())
                rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
                return [deepcopy(_json_object(row)) for row in rows[:count]]
            raise RuntimeError(
                f"Failed to list personalization learning events: {exc}"
            ) from exc

        rows = response.data or []
        return [_json_object(row) for row in rows]

    def save_personalization_event(
        self,
        user_id: str,
        event: Dict[str, Any],
    ) -> Dict[str, Any]:
        user_token = str(user_id).strip()
        if not user_token:
            raise ValueError("user_id is required.")
        payload = _json_object(event)
        event_token = str(payload.get("event_id", "")).strip()
        if not event_token:
            raise ValueError("event_id is required.")

        payload["user_id"] = user_token

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PERSONALIZATION_EVENTS.setdefault(user_token, {})[
                    event_token
                ] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("personalization_learning_events")
                .upsert(payload, on_conflict="event_id")
                .execute()
            )
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "personalization_learning_events"):
                with _LOCAL_LOCK:
                    _LOCAL_PERSONALIZATION_EVENTS.setdefault(user_token, {})[
                        event_token
                    ] = payload
                    _persist_local_state()
                    return deepcopy(payload)
            raise RuntimeError(
                f"Failed to save personalization learning event: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload
