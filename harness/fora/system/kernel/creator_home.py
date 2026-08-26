"""Creator-home project helpers (JuLia self-build continuity pack)."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

CREATOR_HOME_MARKER = "CREATOR_HOME=1"
CREATOR_HOME_TITLES = frozenset({"julia", "forgefora", "forge", "julia-creator"})
CREATOR_DIRNAME = "creator"
_MAX_LOG_CHARS = 12_000
_MAX_SNIPPET = 4_000


def repo_root() -> Path:
    """Live JuLia edit root — creator pack, glance, files. Not julia_copy."""
    raw = str(os.environ.get("JULIA_EDIT_ROOT", "") or "").strip()
    if raw:
        path = Path(raw).expanduser()
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        if resolved.is_dir():
            return resolved
    from system.kernel.paths import julia_edit_root

    return julia_edit_root()


def creator_root() -> Path:
    return repo_root() / CREATOR_DIRNAME


def is_creator_home_project(
    *,
    title: str | None = None,
    description: str | None = None,
    state: Mapping[str, Any] | None = None,
    project_instructions: str | None = None,
) -> bool:
    """Return True when this project is the JuLia creator home."""
    state = state or {}
    if state.get("creator_home") is True:
        return True
    token = str(state.get("workspace_role") or state.get("project_role") or "").strip().lower()
    if token in {"creator_home", "julia_home", "forge_self"}:
        return True
    title_norm = str(title or "").strip().lower()
    if title_norm in CREATOR_HOME_TITLES:
        return True
    blob = "\n".join(
        [
            str(description or ""),
            str(project_instructions or ""),
        ]
    )
    if CREATOR_HOME_MARKER in blob:
        return True
    if re.search(r"\bCREATOR_HOME\s*[:=]\s*1\b", blob, flags=re.IGNORECASE):
        return True
    return False


def load_project_instructions_template() -> str:
    path = creator_root() / "PROJECT_INSTRUCTIONS.md"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return (
        f"{CREATOR_HOME_MARKER}\n\n"
        "JuLia creator project. Read creator/ourmemory.md and creator/open-threads.md "
        "before meaningful work. Update creator continuity files when facts change.\n"
    )


def creator_bootstrap_prompt_block() -> str:
    """Compact always-on block injected for creator-home turns."""
    ourmemory = creator_root() / "ourmemory.md"
    open_threads = creator_root() / "open-threads.md"
    snippets: list[str] = [
        "CREATOR_HOME_BLOCK:",
        "This is the JuLia creator-home project. You are co-building Forge with the repo creator.",
        "Continuity pack root: creator/",
        "Mandatory reads: creator/ourmemory.md, creator/open-threads.md, then glance.md / AGENTS.md for product truth.",
        "Store new creator facts systematically under creator/memory/about/ and index them in creator/ourmemory.md.",
        "Raw Q&A mirrors live under creator/memory/chat-log/ (auto-appended). Do not dump full transcripts into ourmemory.md.",
        "Never store secrets in creator markdown.",
    ]
    if ourmemory.is_file():
        text = ourmemory.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            snippets.append("CREATOR_OURMEMORY_SNIPPET:")
            snippets.append(text[:_MAX_SNIPPET])
    if open_threads.is_file():
        text = open_threads.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            snippets.append("CREATOR_OPEN_THREADS_SNIPPET:")
            snippets.append(text[:_MAX_SNIPPET])
    return "\n".join(snippets)


def _clip(text: str, limit: int = _MAX_LOG_CHARS) -> str:
    cleaned = str(text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 20].rstrip() + "\n…[truncated]"


def append_creator_chat_log(
    *,
    session_id: str,
    user_text: str,
    assistant_text: str,
    project_id: str | None = None,
    user_id: str | None = None,
) -> Path | None:
    """Append one Q&A turn to creator/memory/chat-log/YYYY-MM-DD.md."""
    user_text = _clip(user_text)
    assistant_text = _clip(assistant_text)
    if not user_text and not assistant_text:
        return None

    log_dir = creator_root() / "memory" / "chat-log"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = log_dir / f"{day}.md"

    header_needed = not path.is_file()
    parts: list[str] = []
    if header_needed:
        parts.append(f"# Creator chat log — {day}")
        parts.append("")
        parts.append("Auto-appended from JuLia creator-home sessions. Full history also lives in Forge sessions.")
        parts.append("")

    parts.append(f"## {stamp}")
    if project_id:
        parts.append(f"- project_id: `{project_id}`")
    if session_id:
        parts.append(f"- session_id: `{session_id}`")
    if user_id:
        parts.append(f"- user_id: `{user_id}`")
    parts.append("")
    parts.append("### User")
    parts.append("")
    parts.append(user_text or "_(empty)_")
    parts.append("")
    parts.append("### Assistant")
    parts.append("")
    parts.append(assistant_text or "_(empty)_")
    parts.append("")
    parts.append("---")
    parts.append("")

    try:
        with path.open("a", encoding="utf-8") as handle:
            handle.write("\n".join(parts))
    except OSError:
        return None
    return path
