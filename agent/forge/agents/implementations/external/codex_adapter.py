"""Codex-backed external adapter."""

from __future__ import annotations

from typing import Any, Dict

from ...contracts import AgentAdapterManifest
from .base_external_adapter import BaseExternalAdapter
from .codex_protocol_service import CodexExternalBrainService


_DEFAULT_ENGINE_URL = "http://codex.local"
_DEFAULT_MODEL = "gpt-5.3-codex"
_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_VALID_REASONING_EFFORTS = {"low", "medium", "high", "xhigh"}


class CodexExternalAdapter(BaseExternalAdapter):
    """External adapter that gives JuLia a dedicated Codex orchestration brain."""

    adapter = "codex"
    label = "Codex"
    description = (
        "Codex external brain that runs its own tool-calling orchestration loop "
        "while JuLia retains authority over tool execution and state."
    )

    _shared_protocol_service = CodexExternalBrainService()

    def __init__(
        self,
        *,
        protocol_service: CodexExternalBrainService | None = None,
        settings: Dict[str, Any] | None = None,
        transport=None,
        **kwargs: Any,
    ) -> None:
        self._protocol_service = protocol_service or self._shared_protocol_service
        merged_settings = dict(settings or {})
        merged_settings.setdefault("engine_url", _DEFAULT_ENGINE_URL)
        super().__init__(
            settings=merged_settings,
            transport=transport or self._build_local_transport(),
            **kwargs,
        )

    def _build_local_transport(self):
        def _transport(
            method: str,
            url: str,
            payload: Dict[str, Any],
            headers: Dict[str, str],
            timeout: float,
        ) -> Dict[str, Any]:
            return self._protocol_service.handle_request(
                method,
                url,
                payload,
                headers,
                timeout,
                settings=dict(self._settings),
            )

        return _transport

    def get_settings_schema(self) -> Dict[str, Any]:
        schema = super().get_settings_schema()
        properties = dict(schema.get("properties", {}))
        properties["engine_url"] = {
            "type": "string",
            "default": _DEFAULT_ENGINE_URL,
            "description": (
                "Optional protocol endpoint override for the Codex orchestration service."
            ),
        }
        properties["base_url"] = {
            "type": "string",
            "default": _DEFAULT_BASE_URL,
            "description": "OpenAI-compatible base URL used for Codex model calls.",
        }
        properties["model"] = {
            "type": "string",
            "default": _DEFAULT_MODEL,
            "description": "Codex model identifier to use for orchestration.",
        }
        properties["reasoning_effort"] = {
            "type": "string",
            "enum": ["low", "medium", "high", "xhigh"],
            "default": "medium",
            "description": "Reasoning effort passed to the Codex model when supported.",
        }
        properties["api_key"] = {
            "type": "string",
            "format": "password",
            "description": "Credential used for Codex/OpenAI-compatible requests.",
        }
        schema["properties"] = properties
        return schema

    def validate_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        validated = super().validate_settings(settings)
        payload = dict(validated.get("settings") or {})
        base_url = str(payload.get("base_url") or settings.get("base_url") or "").strip()
        if base_url:
            from system.kernel.http_client import validate_http_url

            validate_http_url(base_url)
            payload["base_url"] = base_url
        else:
            payload["base_url"] = _DEFAULT_BASE_URL

        model = str(payload.get("model") or settings.get("model") or "").strip()
        payload["model"] = model or _DEFAULT_MODEL

        reasoning_effort = str(
            payload.get("reasoning_effort")
            or settings.get("reasoning_effort")
            or ""
        ).strip()
        if reasoning_effort:
            if reasoning_effort.lower() not in _VALID_REASONING_EFFORTS:
                raise ValueError(
                    "reasoning_effort must be one of: low, medium, high, xhigh"
                )
            payload["reasoning_effort"] = reasoning_effort.lower()
        else:
            payload["reasoning_effort"] = "medium"

        payload.setdefault("engine_url", _DEFAULT_ENGINE_URL)
        validated["settings"] = payload
        return validated

    def get_manifest(self) -> AgentAdapterManifest:
        manifest = super().get_manifest()
        return AgentAdapterManifest(
            adapter_id=manifest.adapter_id,
            label=manifest.label,
            mode=manifest.mode,
            description=manifest.description,
            settings_schema=manifest.settings_schema,
            health_schema=manifest.health_schema,
            capability_discovery=manifest.capability_discovery,
            feature_flags={
                **manifest.feature_flags,
                "requires_remote_runtime": False,
                "supports_local_protocol_service": True,
            },
            metadata={
                **manifest.metadata,
                "runtime_transport": "local_protocol_service",
            },
        )


__all__ = ["CodexExternalAdapter"]
