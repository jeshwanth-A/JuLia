"""Observation record contract v1 — authoritative result of a governed execution.

Every governed tool execution produces an ``ObservationRecord`` that the
kernel persists in the observation store.  Follow-up turns reuse these
records instead of relying on prose memory.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from system.contracts.visibility import VisibilityTier


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


SCHEMA_NAME = "observation_record_v1"


class Completeness(str, enum.Enum):
    """Whether the observation covers the full result set."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    PAGINATED = "paginated"


@dataclass(frozen=True)
class ObservationRecord:
    """Authoritative result of a governed execution."""

    observation_id: str
    turn_id: str
    tool_name: str
    timestamp: str = field(default_factory=_utc_now)
    input_summary: Dict[str, Any] = field(default_factory=dict)
    output_summary: Dict[str, Any] = field(default_factory=dict)
    raw_output: Dict[str, Any] = field(default_factory=dict)
    completeness: Completeness = Completeness.COMPLETE
    cursor: Optional[str] = None
    visibility: VisibilityTier = VisibilityTier.BRAIN_VISIBLE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "observation_id": self.observation_id,
            "turn_id": self.turn_id,
            "tool_name": self.tool_name,
            "timestamp": self.timestamp,
            "input_summary": dict(self.input_summary),
            "output_summary": dict(self.output_summary),
            "raw_output": dict(self.raw_output),
            "completeness": self.completeness.value,
            "cursor": self.cursor,
            "visibility": self.visibility.value,
        }


__all__ = ["SCHEMA_NAME", "Completeness", "ObservationRecord"]
