"""Compose canonical public response envelopes from internal agent output."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from system.contracts.response_envelope_v1 import ResponseEnvelope
from system.kernel.visibility_firewall import VisibilityFirewall


@dataclass
class PresentationComposer:
    """Build user-safe response envelopes from raw agent output."""

    firewall: VisibilityFirewall = field(default_factory=VisibilityFirewall)

    def compose_response_envelope(
        self,
        *,
        turn_id: str,
        response_text: Any,
        raw_steps: Any = None,
        status: str = "complete",
        work_item_id: str | None = None,
        work_item_ref: str | None = None,
        response_interaction: Mapping[str, Any] | None = None,
        irb: Mapping[str, Any] | None = None,
        action_truth: Mapping[str, Any] | None = None,
    ) -> ResponseEnvelope:
        envelope = ResponseEnvelope(
            turn_id=str(turn_id or "").strip() or "turn.unknown",
            status=str(status or "complete").strip() or "complete",
            public_text=self.firewall.sanitize_text(response_text),
            public_steps=self.firewall.build_public_steps(raw_steps),
            work_item_id=str(work_item_id or "").strip() or None,
            work_item_ref=str(work_item_ref or "").strip() or None,
            observations_summary=self.firewall.build_observations_summary(raw_steps),
            response_interaction=(
                self.firewall.sanitize_mapping(response_interaction)
                if isinstance(response_interaction, Mapping)
                else None
            ),
            irb=(
                self.firewall.sanitize_mapping(irb)
                if isinstance(irb, Mapping)
                else None
            ),
            action_truth=(
                self.firewall.sanitize_mapping(action_truth)
                if isinstance(action_truth, Mapping)
                else None
            ),
        )
        self.firewall.validate_public_payload(envelope.to_dict())
        return envelope

    def compose_from_output(
        self,
        output: Any,
        *,
        turn_id: str,
        work_item_ref: str | None = None,
    ) -> ResponseEnvelope:
        payload = self._coerce_mapping(output)
        return self.compose_response_envelope(
            turn_id=turn_id,
            response_text=payload.get("response") or payload.get("public_text") or "",
            raw_steps=payload.get("steps"),
            status=str(payload.get("status", "complete") or "complete"),
            work_item_id=str(payload.get("work_item_id", "") or "") or None,
            work_item_ref=(
                work_item_ref
                or (str(payload.get("work_item_ref", "") or "") or None)
            ),
            response_interaction=(
                payload.get("response_interaction")
                if isinstance(payload.get("response_interaction"), Mapping)
                else None
            ),
            irb=(
                payload.get("irb")
                if isinstance(payload.get("irb"), Mapping)
                else None
            ),
            action_truth=(
                payload.get("action_truth")
                if isinstance(payload.get("action_truth"), Mapping)
                else None
            ),
        )

    def _coerce_mapping(self, value: Any) -> Mapping[str, Any]:
        if isinstance(value, Mapping):
            return value
        return {}


__all__ = ["PresentationComposer"]
