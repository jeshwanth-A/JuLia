"""Helpers for validating local vision source paths."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from system.storage.context_store import ContextStore


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_external_vision_location(location: str) -> bool:
    token = str(location or "").strip().lower()
    return token.startswith("http://") or token.startswith("https://")


def resolve_managed_vision_location(
    store: ContextStore,
    location: str,
    *,
    working_dir: Path | None = None,
) -> tuple[Path | None, str]:
    token = str(location or "").strip()
    if not token:
        raise ValueError("location or source_file_id is required.")
    if is_external_vision_location(token):
        return None, token

    try:
        candidate = Path(token).expanduser()
    except RuntimeError as exc:
        raise ValueError(f"Cannot resolve home path in '{token}'.") from exc
    boundary_root = store.storage_root.resolve()
    allowed_roots = _allowed_roots(boundary_root, working_dir)

    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = _resolve_relative_candidate(candidate, allowed_roots)

    if not any(_is_relative_to(resolved, root) for root in allowed_roots):
        allowed_display = ", ".join(f"'{root}'" for root in allowed_roots)
        raise PermissionError(
            f"Path '{resolved}' is outside the active storage boundary {allowed_display}."
        )
    return resolved, store._to_stored_location(resolved)


def _allowed_roots(boundary_root: Path, working_dir: Path | None) -> list[Path]:
    roots = [boundary_root.resolve()]
    if working_dir is None:
        return roots
    resolved_working_dir = Path(working_dir).expanduser().resolve()
    if resolved_working_dir not in roots:
        roots.append(resolved_working_dir)
    return roots


def _resolve_relative_candidate(candidate: Path, allowed_roots: Iterable[Path]) -> Path:
    fallback: Path | None = None
    for root in allowed_roots:
        resolved = (root / candidate).resolve()
        if not _is_relative_to(resolved, root):
            continue
        if fallback is None:
            fallback = resolved
        if resolved.exists():
            return resolved
    if fallback is None:
        raise PermissionError(f"Path '{candidate}' is outside the active storage boundary.")
    return fallback
