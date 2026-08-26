"""Minimal semantic version helpers."""

from __future__ import annotations

import re
from typing import Tuple


SEMVER_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-(.+))?$")


def parse_version(version: str) -> Tuple[int, int, int, str]:
    match = SEMVER_PATTERN.match(str(version).strip())
    if not match:
        return (0, 0, 0, "")
    return (
        int(match.group(1)),
        int(match.group(2)),
        int(match.group(3)),
        match.group(4) or "",
    )


def is_newer(candidate: str, installed: str) -> bool:
    return parse_version(candidate)[:3] > parse_version(installed)[:3]


def is_same(a: str, b: str) -> bool:
    return parse_version(a)[:3] == parse_version(b)[:3]
