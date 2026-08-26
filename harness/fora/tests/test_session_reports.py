from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.session_report import (
    build_report_markdown,
    report_filename,
    save_session_report,
)

client = TestClient(app)


def _auth_headers() -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"report-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Report User"},
    )
    assert signup.status_code == 200
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_build_report_markdown_puts_note_above_session_transcript() -> None:
    created = datetime(2026, 8, 17, 14, 30, 22, tzinfo=timezone.utc)
    markdown = build_report_markdown(
        note="Query bar vanished after Enter.",
        session_id="ses_123",
        session_title="Broken send",
        project_id="proj_1",
        transcript="## User\n\nhello",
        created_at=created,
    )

    assert markdown.startswith("# Feedback")
    assert "- Created: 2026-08-17T14:30:22+00:00" in markdown
    assert "- Session: Broken send" in markdown
    assert "- Session ID: ses_123" in markdown
    assert "- Project ID: proj_1" in markdown
    note_at = markdown.index("## Note")
    session_at = markdown.index("## Session")
    assert note_at < session_at
    assert "Query bar vanished after Enter." in markdown[note_at:session_at]
    assert "## User\n\nhello" in markdown[session_at:]


def test_report_filename_uses_utc_stamp_and_safe_slug() -> None:
    created = datetime(2026, 8, 17, 14, 30, 22, tzinfo=timezone.utc)
    name = report_filename(
        created_at=created,
        session_title="Broken send?? / path/../escape",
        session_id="ses_123",
    )
    assert name == "2026-08-17T143022Z-broken-send-path-escape.md"
    assert "/" not in name
    assert ".." not in name


def test_save_session_report_writes_markdown_only_inside_inbox(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    created = datetime(2026, 8, 17, 14, 30, 22, tzinfo=timezone.utc)
    result = save_session_report(
        note="  The board is blank.  ",
        session_id="ses_123",
        session_title="Blank board",
        project_id="proj_1",
        transcript="## Assistant\n\nstuck",
        inbox_dir=inbox,
        created_at=created,
    )

    path = Path(result["path"])
    assert path.parent == inbox.resolve()
    assert path.name == "2026-08-17T143022Z-blank-board.md"
    assert result["filename"] == path.name
    text = path.read_text(encoding="utf-8")
    assert "The board is blank." in text
    assert "## Assistant\n\nstuck" in text


def test_save_session_report_rejects_empty_note(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="note"):
        save_session_report(
            note="   ",
            session_id="ses_123",
            session_title="Demo",
            project_id=None,
            transcript="",
            inbox_dir=tmp_path,
        )
    assert list(tmp_path.iterdir()) == []


def test_post_session_report_saves_markdown_in_dev(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inbox = tmp_path / "inbox"
    monkeypatch.setenv("FORA_SESSION_REPORTS_DIR", str(inbox))
    monkeypatch.setenv("JULIA_ENV", "dev")
    response = client.post(
        "/api/dev/session-reports",
        headers=_auth_headers(),
        json={
            "note": "Chat froze after submit.",
            "session_id": "ses_123",
            "session_title": "Frozen chat",
            "project_id": "proj_1",
            "transcript": "## User\n\nhello",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    saved = inbox / payload["filename"]
    assert saved.is_file()
    text = saved.read_text(encoding="utf-8")
    assert "Chat froze after submit." in text
    assert "## User\n\nhello" in text
    assert payload["relative_path"].startswith("reports/inbox/")


def test_post_session_report_is_forbidden_outside_dev(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORA_SESSION_REPORTS_DIR", str(tmp_path))
    monkeypatch.setenv("JULIA_ENV", "desktop")
    response = client.post(
        "/api/dev/session-reports",
        headers=_auth_headers(),
        json={"note": "Should not save", "transcript": "nope"},
    )
    assert response.status_code == 403
    assert list(tmp_path.iterdir()) == []
