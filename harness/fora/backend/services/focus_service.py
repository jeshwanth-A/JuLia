"""Focus service — a named group of sessions inside a project.

A focus is a heading over related sessions. Those sessions share
instructions and a memory chunk. Prompt injection follows the
*session's* focus, not a project-wide active flag.
"""

from __future__ import annotations

from typing import Any, Dict

from harness.fora.backend.services.persistence_service import PersistenceService


class FocusService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def list_focuses(self, user_id: str, project_id: str) -> Dict[str, Any]:
        focuses = self.persistence.list_focuses(user_id, project_id)
        return {"focuses": focuses}

    def get_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> Dict[str, Any]:
        return self.persistence.get_focus(user_id, project_id, focus_id)

    def create_focus(
        self,
        user_id: str,
        project_id: str,
        name: str,
        instructions: str = "",
        auto_update_instructions: bool = True,
    ) -> Dict[str, Any]:
        return self.persistence.create_focus(
            user_id=user_id,
            project_id=project_id,
            name=name,
            instructions=instructions,
            auto_update_instructions=auto_update_instructions,
        )

    def update_focus(
        self,
        user_id: str,
        project_id: str,
        focus_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self.persistence.update_focus(
            user_id=user_id,
            project_id=project_id,
            focus_id=focus_id,
            changes=changes,
        )

    def delete_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> Dict[str, Any]:
        return self.persistence.delete_focus(user_id, project_id, focus_id)

    # ------------------------------------------------------------------
    # Session membership
    # ------------------------------------------------------------------

    def assign_session(
        self,
        user_id: str,
        project_id: str,
        focus_id: str,
        session_id: str,
    ) -> Dict[str, Any]:
        return self.persistence.set_session_focus(
            user_id, project_id, session_id, focus_id
        )

    def unassign_session(
        self,
        user_id: str,
        project_id: str,
        session_id: str,
        *,
        focus_id: str | None = None,
    ) -> Dict[str, Any]:
        if focus_id:
            current = self.get_focus_for_session(user_id, project_id, session_id)
            if current is None or str(current.get("id") or "") != str(focus_id):
                raise KeyError("Session is not in that focus.")
        return self.persistence.set_session_focus(
            user_id, project_id, session_id, None
        )

    def get_focus_for_session(
        self, user_id: str, project_id: str, session_id: str
    ) -> Dict[str, Any] | None:
        getter = getattr(self.persistence, "get_focus_for_session", None)
        if not callable(getter):
            return None
        return getter(user_id, project_id, session_id)

    # ------------------------------------------------------------------
    # Activation (legacy project-wide flag; not used for prompt injection)
    # ------------------------------------------------------------------

    def activate_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> Dict[str, Any]:
        return self.persistence.activate_focus(user_id, project_id, focus_id)

    def deactivate_focus(
        self, user_id: str, project_id: str, focus_id: str
    ) -> Dict[str, Any]:
        return self.persistence.deactivate_focus(user_id, project_id, focus_id)

    def get_active_focus(
        self, user_id: str, project_id: str
    ) -> Dict[str, Any] | None:
        return self.persistence.get_active_focus(user_id, project_id)

    # ------------------------------------------------------------------
    # Auto-update instructions (agent calls this)
    # ------------------------------------------------------------------

    def maybe_update_instructions(
        self,
        user_id: str,
        project_id: str,
        *,
        session_id: str | None = None,
        focus_instructions: str | None = None,
        project_instructions: str | None = None,
        project_goals: str | None = None,
        work_state: str | None = None,
    ) -> Dict[str, Any]:
        """Update instructions and goals if auto-update is enabled.

        Focus updates apply to the session's focus group, not a
        project-wide active flag. Goals follow the same auto-update
        gate as instructions; the work-state note always applies so a
        shift can be journaled regardless of toggles.
        """
        result: Dict[str, Any] = {"updated": []}

        target_focus = None
        if session_id:
            target_focus = self.get_focus_for_session(
                user_id, project_id, session_id
            )
        if (
            target_focus is not None
            and focus_instructions is not None
            and target_focus.get("auto_update_instructions", True)
        ):
            self.update_focus(
                user_id,
                project_id,
                target_focus["id"],
                {"instructions": focus_instructions},
            )
            result["updated"].append("focus")

        if project_instructions is not None or project_goals is not None:
            auto_update = self.persistence.get_project_auto_update_instructions(
                user_id, project_id
            )
            if auto_update:
                project = self.persistence.get_project(user_id, project_id)
                state = dict(project.get("state") or {})
                if project_instructions is not None:
                    state["project_instructions"] = project_instructions
                    result["updated"].append("project")
                if project_goals is not None:
                    state["project_goals"] = project_goals
                    result["updated"].append("project_goals")
                self.persistence.update_project(
                    user_id, project_id, {"state": state}
                )

        if work_state is not None:
            project = self.persistence.get_project(user_id, project_id)
            state = dict(project.get("state") or {})
            state["work_state"] = work_state
            self.persistence.update_project(
                user_id, project_id, {"state": state}
            )
            result["updated"].append("work_state")

        return result

    # ------------------------------------------------------------------
    # Toggle auto-update
    # ------------------------------------------------------------------

    def set_auto_update_instructions(
        self,
        user_id: str,
        project_id: str,
        enabled: bool,
        *,
        focus_id: str | None = None,
    ) -> Dict[str, Any]:
        """Toggle auto-update for project or a specific focus."""
        if focus_id:
            return self.update_focus(
                user_id,
                project_id,
                focus_id,
                {"auto_update_instructions": enabled},
            )
        project = self.persistence.get_project(user_id, project_id)
        state = dict(project.get("state") or {})
        state["auto_update_instructions"] = enabled
        return self.persistence.update_project(
            user_id, project_id, {"state": state}
        )

    # ------------------------------------------------------------------
    # Context for prompt builder
    # ------------------------------------------------------------------

    def get_focus_context(
        self,
        user_id: str,
        project_id: str,
        session_id: str | None = None,
    ) -> Dict[str, Any] | None:
        """Return this session's focus context for prompt injection, or None."""
        active = None
        if session_id:
            active = self.get_focus_for_session(user_id, project_id, session_id)
        if active is None:
            return None
        session_ids = [
            str(item).strip()
            for item in list(active.get("session_ids") or [])
            if str(item).strip()
        ]
        return {
            "focus_id": active["id"],
            "focus_name": active["name"],
            "focus_instructions": active["instructions"],
            "auto_update_instructions": active.get(
                "auto_update_instructions", True
            ),
            "session_ids": session_ids,
        }
