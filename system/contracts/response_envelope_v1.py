"""Response envelope contract v1 — the only public response shape.

``ResponseEnvelope`` is the canonical shape for user-visible responses.
It explicitly forbids raw planner trace, ``<system-reminder>`` text,
and ``thought`` fields.  The visibility firewall in Phase 1 will
enforce that all public responses flow through this envelope.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .public_step_summary_v1 import PublicStepSummary
from .forge_irb_v2 import normalize_forge_irb_payload
from .action_truth_v1 import normalize_action_truth_record
from .response_interaction_v1 import (
    normalize_response_interaction_payload,
)
from .visibility import (
    FORBIDDEN_USER_KEYS,
    FORBIDDEN_USER_PATTERNS,
)


SCHEMA_NAME = "response_envelope_v1"


@dataclass(frozen=True)
class ResponseEnvelope:
    """The only shape public responses are allowed to take.

    Construction validates that the payload is user-safe.
    """

    turn_id: str
    status: str = "complete"
    public_text: str = ""
    public_steps: List[PublicStepSummary] = field(default_factory=list)
    work_item_id: Optional[str] = None
    work_item_ref: Optional[str] = None
    observations_summary: List[Dict[str, Any]] = field(default_factory=list)
    response_interaction: Optional[Dict[str, Any]] = None
    irb: Optional[Dict[str, Any]] = None
    action_truth: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        # Hard safety invariant: no forbidden patterns in public_text
        for pattern in FORBIDDEN_USER_PATTERNS:
            if pattern in self.public_text:
                raise ValueError(
                    f"ResponseEnvelope.public_text contains forbidden "
                    f"pattern '{pattern}'"
                )

    def to_dict(self) -> Dict[str, Any]:
        normalized_irb = normalize_forge_irb_payload(
            self.irb or self.response_interaction,
            turn_id=self.turn_id,
            work_item_id=self.work_item_id,
            work_item_ref=self.work_item_ref,
        )
        normalized_truth = (
            normalize_action_truth_record(self.action_truth)
            if self.action_truth
            else None
        )
        payload: Dict[str, Any] = {
            "schema": SCHEMA_NAME,
            "turn_id": self.turn_id,
            "status": self.status,
            "public_text": self.public_text,
            "public_steps": [step.to_dict() for step in self.public_steps],
            "work_item_id": self.work_item_id,
            "work_item_ref": self.work_item_ref,
            "observations_summary": list(self.observations_summary),
            "irb": normalized_irb or None,
            "response_interaction": (
                normalized_irb
                if normalized_irb
                else normalize_response_interaction_payload(
                    self.response_interaction,
                    turn_id=self.turn_id,
                    work_item_id=self.work_item_id,
                    work_item_ref=self.work_item_ref,
                )
                or None
            ),
            "action_truth": normalized_truth,
        }
        # Final safety check: no forbidden keys
        for key in FORBIDDEN_USER_KEYS:
            if key in payload:
                raise ValueError(
                    f"ResponseEnvelope payload contains forbidden key '{key}'"
                )
        return payload


__all__ = ["SCHEMA_NAME", "ResponseEnvelope"]
