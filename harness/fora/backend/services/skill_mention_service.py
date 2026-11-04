"""#skill / @skill mention extraction and resolution for prompt injection."""

from __future__ import annotations

import logging
import re
from typing import Callable, Iterable

logger = logging.getLogger(__name__)

_MENTION_PATTERN = re.compile(r"\B[#@]([a-z0-9][a-z0-9-]*)")


def extract_mentions(message: str) -> list[str]:
    """Return skill names mentioned as #name (or legacy @name), deduped, order preserved."""
    seen: set[str] = set()
    out: list[str] = []
    for match in _MENTION_PATTERN.finditer(message or ""):
        name = match.group(1)
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def resolve_mentions(
    lookup: Callable[[str], dict | None],
    message: str,
) -> list[tuple[str, dict]]:
    """Mentions that resolve to an enabled skill, in mention order."""
    resolved: list[tuple[str, dict]] = []
    for name in extract_mentions(message):
        try:
            skill = lookup(name)
        except Exception:
            logger.warning("skill lookup failed for #%s", name, exc_info=True)
            continue
        if not isinstance(skill, dict) or not skill.get("enabled", True):
            continue
        resolved.append((name, skill))
    return resolved


SKILL_BLOCK_HEADER = "Skill #{name} (loaded because you mentioned it):"


def skill_block_text(name: str, body: str) -> str:
    from harness.fora.backend.services.memory_context_builder import PromptBlock

    return PromptBlock(
        id=f"forge-skill-{name}",
        kind="skill",
        text=SKILL_BLOCK_HEADER.format(name=name) + "\n" + (body or "").strip(),
        trusted=True,
    )  # type: ignore[return-value]


__all__ = [
    "extract_mentions",
    "resolve_mentions",
    "skill_block_text",
    "SKILL_BLOCK_HEADER",
]
