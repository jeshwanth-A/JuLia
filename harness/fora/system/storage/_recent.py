"""Pick the newest record files in a folder without parsing all of them.

Session folders under ``sessions/kernel`` only grow: the direct tool API
session alone held 13k+ JSON files (239 MB) by 2026-11. Parsing every file to
answer "the latest 3 turns" cost ~720 MB per tool call, and four parallel
tools pushed the Fora API past 2.5 GB. A ``stat`` per file is cheap, so the
stores rank by modification time first and parse only a small window.
"""

from __future__ import annotations

import heapq
from pathlib import Path
from typing import Iterable, List


def newest_paths(paths: Iterable[Path], keep: int | None = None) -> List[Path]:
    """Paths newest modification time first; at most ``keep`` when given."""
    stamped: list[tuple[int, str, Path]] = []
    for path in paths:
        try:
            stamped.append((path.stat().st_mtime_ns, str(path), path))
        except OSError:
            continue
    if keep is None or max(0, int(keep)) >= len(stamped):
        top = sorted(stamped, reverse=True)
    else:
        top = heapq.nlargest(max(0, int(keep)), stamped)
    return [item[2] for item in top]


def read_window(limit: int) -> int:
    """Files to parse when rows are re-sorted by a record key, not by mtime.

    A turn file is rewritten when the turn finishes, so file age and
    ``started_at`` can disagree a little; the slack keeps the answer exact in
    practice while staying bounded.
    """
    return max(0, int(limit)) * 4 + 16


__all__ = ["newest_paths", "read_window"]
