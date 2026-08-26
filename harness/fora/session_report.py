"""Write Dev session-feedback reports into harness/fora/reports/inbox/."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_FORA_ROOT = Path(__file__).resolve().parent
DEFAULT_INBOX_DIR = _FORA_ROOT / "reports" / "inbox"


def default_inbox_dir() -> Path:
    override = str(os.environ.get("FORA_SESSION_REPORTS_DIR") or "").strip()
    if override:
        return Path(override).expanduser()
    return DEFAULT_INBOX_DIR


def _utc_now(created_at: datetime | None) -> datetime:
    if created_at is None:
        return datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        return created_at.replace(tzinfo=timezone.utc)
    return created_at.astimezone(timezone.utc)


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def report_filename(
    *,
    created_at: datetime,
    session_title: str | None,
    session_id: str | None,
) -> str:
    stamp = _utc_now(created_at).strftime("%Y-%m-%dT%H%M%SZ")
    slug_source = _clean_text(session_title) or _clean_text(session_id) or "session"
    slug = re.sub(r"-{2,}", "-", _SLUG_RE.sub("-", slug_source.lower())).strip("-")[:48] or "session"
    return f"{stamp}-{slug}.md"


def build_report_markdown(
    *,
    note: str,
    session_id: str | None = None,
    session_title: str | None = None,
    project_id: str | None = None,
    transcript: str | None = None,
    created_at: datetime | None = None,
) -> str:
    cleaned_note = _clean_text(note)
    if not cleaned_note:
        raise ValueError("note is required")
    created = _utc_now(created_at)
    title = _clean_text(session_title)
    session = _clean_text(session_id)
    project = _clean_text(project_id)
    body = _clean_text(transcript) or "_(No session transcript attached.)_"
    lines = [
        "# Feedback",
        "",
        f"- Created: {created.isoformat()}",
        f"- Session: {title}" if title else None,
        f"- Session ID: {session}" if session else None,
        f"- Project ID: {project}" if project else None,
        "",
        "## Note",
        "",
        cleaned_note,
        "",
        "## Session",
        "",
        body,
        "",
    ]
    return "\n".join(line for line in lines if line is not None)


def save_session_report(
    *,
    note: str,
    session_id: str | None = None,
    session_title: str | None = None,
    project_id: str | None = None,
    transcript: str | None = None,
    inbox_dir: str | Path | None = None,
    created_at: datetime | None = None,
) -> Mapping[str, Any]:
    created = _utc_now(created_at)
    markdown = build_report_markdown(
        note=note,
        session_id=session_id,
        session_title=session_title,
        project_id=project_id,
        transcript=transcript,
        created_at=created,
    )
    inbox = Path(inbox_dir) if inbox_dir is not None else default_inbox_dir()
    inbox = inbox.expanduser().resolve()
    inbox.mkdir(parents=True, exist_ok=True)
    filename = report_filename(
        created_at=created,
        session_title=session_title,
        session_id=session_id,
    )
    path = (inbox / filename).resolve()
    if path.parent != inbox:
        raise ValueError("report path must stay inside the inbox")
    if path.exists():
        stem = path.stem
        suffix = path.suffix
        index = 2
        while True:
            candidate = inbox / f"{stem}-{index}{suffix}"
            if not candidate.exists():
                path = candidate
                filename = candidate.name
                break
            index += 1
    path.write_text(markdown, encoding="utf-8")
    return {
        "filename": filename,
        "path": str(path),
        "relative_path": f"reports/inbox/{filename}",
    }
