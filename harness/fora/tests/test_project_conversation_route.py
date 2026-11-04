"""GET /api/projects/{id}/conversations/{session}: a new session has no history.

Every new session asked for its stored transcript before its first exchange
and logged a 404 in the browser console (seen in the live Fora log as
`GET /api/projects/<id>/conversations/ses_... 404`).
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from harness.fora.backend.routers import projects as projects_router


class FakeProjectService:
    def __init__(self, *, projects: set[str], conversations: dict[str, dict]):
        self._projects = projects
        self._conversations = conversations

    def get_project(self, user_id: str, project_id: str) -> dict:
        del user_id
        if project_id not in self._projects:
            raise KeyError(f"Unknown project '{project_id}'")
        return {"project": {"id": project_id}}

    def get_conversation(self, user_id: str, project_id: str, conversation_id: str) -> dict:
        del user_id
        if conversation_id not in self._conversations:
            raise KeyError(f"Unknown conversation '{conversation_id}'")
        row = self._conversations[conversation_id]
        if row["project_id"] != project_id:
            raise ValueError("Conversation does not belong to the requested project.")
        return row


def _service() -> FakeProjectService:
    return FakeProjectService(
        projects={"proj-1", "proj-2"},
        conversations={"ses_old": {"id": "ses_old", "project_id": "proj-1", "messages": [{"role": "user"}]}},
    )


def _get(project_id: str, conversation_id: str):
    return projects_router.get_conversation(
        project_id,
        conversation_id,
        current_user={"id": "user-1"},
        service=_service(),
    )


def test_new_session_has_no_conversation_yet() -> None:
    assert _get("proj-1", "ses_brand_new") == {"conversation": None}


def test_stored_conversation_is_returned() -> None:
    assert _get("proj-1", "ses_old")["conversation"]["messages"] == [{"role": "user"}]


def test_unknown_project_is_still_404() -> None:
    with pytest.raises(HTTPException) as caught:
        _get("proj-missing", "ses_brand_new")
    assert caught.value.status_code == 404


def test_conversation_of_another_project_is_400() -> None:
    with pytest.raises(HTTPException) as caught:
        _get("proj-2", "ses_old")
    assert caught.value.status_code == 400
