"""Shared backend helpers for JSON parsing, path safety, and retries."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Callable, Iterable, TypeVar


T = TypeVar("T")


def safe_json_loads(
    raw: str,
    default: T,
    *,
    expected_type: type | tuple[type, ...] | None = None,
) -> T:
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return default
    if expected_type is not None and not isinstance(parsed, expected_type):
        return default
    return parsed


def safe_json_load_file(
    path: Path | str,
    default: T,
    *,
    expected_type: type | tuple[type, ...] | None = None,
) -> T:
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return default
    return safe_json_loads(raw, default, expected_type=expected_type)


def resolve_safe_path(root: Path | str, target: Path | str) -> Path:
    base = Path(root).expanduser().resolve()
    raw_target = Path(target).expanduser()
    candidate = raw_target.resolve() if raw_target.is_absolute() else (base / raw_target).resolve()
    if candidate != base and base not in candidate.parents:
        raise ValueError(f"Path '{candidate}' is outside '{base}'.")
    return candidate


def retry(
    operation: Callable[[], T],
    *,
    attempts: int = 3,
    backoff_seconds: float = 0.0,
    retry_on: Iterable[type[Exception]] | tuple[type[Exception], ...] = (Exception,),
) -> T:
    max_attempts = max(1, int(attempts))
    errors = tuple(retry_on)
    if not errors:
        errors = (Exception,)

    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except errors:
            if attempt >= max_attempts:
                raise
            if backoff_seconds > 0:
                time.sleep(backoff_seconds * attempt)

    raise RuntimeError("retry() reached an unreachable state.")

