"""Reference external adapter that speaks the JuLia external runtime protocol."""

from __future__ import annotations

from typing import Any, Dict

from .base_external_adapter import BaseExternalAdapter


class ReferenceExternalAdapter(BaseExternalAdapter):
    """Reference HTTP adapter for externally hosted agent brains."""

    adapter = "reference_external"
    label = "Reference External"
    description = (
        "Reference external agent adapter that lets a remote runtime orchestrate "
        "JuLia-managed tool execution over HTTP."
    )

    def get_settings_schema(self) -> Dict[str, Any]:
        schema = super().get_settings_schema()
        properties = dict(schema.get("properties", {}))
        properties["engine_url"] = {
            "type": "string",
            "description": (
                "Base URL for the external brain. The runtime is expected to expose "
                "/agent/respond, /agent/tool-call, and /agent/health."
            ),
        }
        properties["max_round_trips"] = {
            "type": "integer",
            "minimum": 1,
            "maximum": 12,
            "default": self.default_max_round_trips,
            "description": "Maximum external orchestration turns JuLia will allow.",
        }
        schema["properties"] = properties
        return schema

    def validate_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        validated = super().validate_settings(settings)
        payload = dict(validated.get("settings") or {})
        if not str(payload.get("engine_url") or "").strip():
            payload.setdefault("engine_url", "")
        validated["settings"] = payload
        return validated


__all__ = ["ReferenceExternalAdapter"]
