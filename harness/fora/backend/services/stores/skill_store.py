"""Project skills persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict

from harness.fora.backend.services.stores._base import (
    _LOCAL_LOCK,
    _LOCAL_PROJECT_SKILLS,
    _is_missing_supabase_table_error,
    _json_object,
    _persist_local_state,
    StoreBase,
)

_SKILL_NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_skill(row: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(row)
    payload["enabled"] = bool(payload.get("enabled", True))
    payload["name"] = str(payload.get("name") or "").strip()
    payload["trigger_description"] = str(payload.get("trigger_description") or "")
    payload["body"] = str(payload.get("body") or "")
    return payload


class SkillStore(StoreBase):
    def list_skills(
        self,
        user_id: str,
        project_id: str,
        enabled_only: bool = False,
    ) -> list[Dict[str, Any]]:
        token_user = str(user_id).strip()
        token_project = str(project_id).strip()
        if not token_user or not token_project:
            raise ValueError("user_id and project_id are required.")

        if self._client is None:
            with _LOCAL_LOCK:
                rows = _LOCAL_PROJECT_SKILLS.get(token_user, {}).get(
                    token_project, {}
                ).values()
                out = [
                    deepcopy(_normalize_skill(row))
                    for row in sorted(rows, key=lambda item: item.get("name") or "")
                    if (not enabled_only or bool(row.get("enabled")))
                ]
                return out

        try:
            query = (
                self._client.table("project_skills")
                .select("*")
                .eq("user_id", token_user)
                .eq("project_id", token_project)
            )
            if enabled_only:
                query = query.eq("enabled", True)
            response = query.order("name").execute()
        except Exception as exc:
            if _is_missing_supabase_table_error(exc, "project_skills"):
                return []
            raise RuntimeError(f"Failed to list project skills: {exc}") from exc

        return [
            _normalize_skill(row)
            for row in (response.data or [])
            if not enabled_only or bool(row.get("enabled"))
        ]

    def get_skill(
        self,
        user_id: str,
        project_id: str,
        name_or_id: str,
    ) -> Dict[str, Any] | None:
        token_user = str(user_id).strip()
        token_project = str(project_id).strip()
        token_target = str(name_or_id).strip()
        if not token_user or not token_project or not token_target:
            raise ValueError("user_id, project_id, and name_or_id are required.")

        for row in self.list_skills(token_user, token_project):
            if row["id"] == token_target or row["name"] == token_target:
                return row
        return None

    def save_skill(
        self,
        user_id: str,
        project_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        token_user = str(user_id).strip()
        token_project = str(project_id).strip()
        if not token_user or not token_project:
            raise ValueError("user_id and project_id are required.")

        data = _json_object(payload)
        name = str(data.get("name") or "").strip()
        if not _SKILL_NAME_PATTERN.fullmatch(name):
            raise ValueError(
                "Skill name must be lowercase letters, digits, or hyphens."
            )

        existing = None
        for row in self.list_skills(token_user, token_project):
            if row["name"] == name:
                existing = row
                break

        now = _utc_now_iso()
        row = {
            "id": (existing or {}).get("id") or str(uuid.uuid4()),
            "user_id": token_user,
            "project_id": token_project,
            "name": name,
            "trigger_description": str(data.get("trigger_description") or ""),
            "body": str(data.get("body") or ""),
            "enabled": bool(data.get("enabled", True)),
            "created_at": (existing or {}).get("created_at") or now,
            "updated_at": now,
        }

        if self._client is None:
            with _LOCAL_LOCK:
                user_bucket = _LOCAL_PROJECT_SKILLS.setdefault(token_user, {})
                project_bucket = user_bucket.setdefault(token_project, {})
                project_bucket[row["id"]] = deepcopy(row)
                _persist_local_state()
                return deepcopy(_normalize_skill(row))

        try:
            response = (
                self._client.table("project_skills")
                .upsert(row)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to save project skill: {exc}") from exc

        rows = response.data or []
        return _normalize_skill(rows[0]) if rows else _normalize_skill(row)

    def delete_skill(self, user_id: str, project_id: str, skill_id: str) -> bool:
        token_user = str(user_id).strip()
        token_project = str(project_id).strip()
        token_skill = str(skill_id).strip()
        if not token_user or not token_project or not token_skill:
            raise ValueError("user_id, project_id, and skill_id are required.")

        if self._client is None:
            with _LOCAL_LOCK:
                user_bucket = _LOCAL_PROJECT_SKILLS.get(token_user, {})
                project_bucket = user_bucket.get(token_project, {})
                if token_skill in project_bucket:
                    del project_bucket[token_skill]
                    _persist_local_state()
                    return True
                return False

        try:
            response = (
                self._client.table("project_skills")
                .delete()
                .eq("id", token_skill)
                .eq("user_id", token_user)
                .eq("project_id", token_project)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to delete project skill: {exc}") from exc

        return bool(response.data)


__all__ = ["SkillStore"]
