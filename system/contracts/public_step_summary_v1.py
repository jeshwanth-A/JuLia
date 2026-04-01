"""Public step summary contract v1 — safe progress reporting.

A ``PublicStepSummary`` replaces raw ``thought`` or planner trace in
user-visible output.  It carries only information that is safe to show
the user: what tool ran, whether it succeeded, how long it took, and
a human-readable description.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


SCHEMA_NAME = "public_step_summary_v1"


class StepResultType(str, enum.Enum):
    FILE = "file"
    VISION = "vision"
    DATA = "data"
    STATUS = "status"
    ERROR = "error"


@dataclass(frozen=True)
class PublicStepSummary:
    """User-safe progress summary for a single execution step."""

    step_id: str
    tool_name: str
    status: str = "completed"
    description: str = ""
    result_type: StepResultType = StepResultType.DATA
    cost_usd: float = 0.0
    duration_ms: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "step_id": self.step_id,
            "tool_name": self.tool_name,
            "status": self.status,
            "description": self.description,
            "result_type": self.result_type.value,
            "cost_usd": float(self.cost_usd),
            "duration_ms": int(self.duration_ms),
            "metadata": dict(self.metadata),
        }


__all__ = ["SCHEMA_NAME", "PublicStepSummary", "StepResultType"]
