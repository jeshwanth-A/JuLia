"""Builtin skills — shipped with fora, present in every project.

Builtin skills live as markdown files in `backend/services/builtin_skills/`.
They behave like enabled project skills everywhere: they appear in the
abilities note and resolve on @mention, without needing a per-project row.
A project can still create its own skill with the same name to override
the builtin body (project rows win over builtins).
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import Any

_BUILTIN_SKILLS_PACKAGE = "harness.fora.backend.services.builtin_skills"


@lru_cache(maxsize=None)
def _builtin_skill_files() -> dict[str, str]:
    """Name -> body for every .md file in the builtin_skills package."""
    out: dict[str, str] = {}
    try:
        package = resources.files(_BUILTIN_SKILLS_PACKAGE)
    except ModuleNotFoundError:
        return out
    for entry in package.iterdir():
        if entry.name.endswith(".md"):
            name = entry.name[:-3]
            try:
                out[name] = entry.read_text(encoding="utf-8")
            except OSError:
                continue
    return out


def builtin_skill_names() -> list[str]:
    return sorted(_builtin_skill_files())


def get_builtin_skill(name: str) -> dict[str, Any] | None:
    body = _builtin_skill_files().get(str(name).strip())
    if body is None:
        return None
    return {
        "id": f"builtin:{name}",
        "name": name,
        "trigger_description": "",
        "body": body,
        "enabled": True,
        "builtin": True,
    }


def builtin_trigger_overrides() -> dict[str, str]:
    """Optional trigger copy for builtins, keyed by name."""
    return {
        "whatif": "file a strange idea upward for allocation",
        "discuss": "load when the user wants to talk and explore ideas, not build",
        "glancing": "install or refresh AGENTS.md + glance.md pair on a folder",
    }
