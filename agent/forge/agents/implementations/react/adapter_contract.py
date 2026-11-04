"""Public adapter contract methods for the ReAct agent."""

from __future__ import annotations

from typing import Any, Dict

from ...adapter_contract import AdapterHealth
from ...contracts import AgentAdapterManifest


class AdapterContractMixin:
    """Mixin for UI/runtime adapter contract methods."""

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Execute a tool directly from UI interactions."""
        result = self.tool_manager.execute(name, arguments)
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        return result

    def get_budget_snapshot(self) -> Dict[str, Any]:
        return self.tool_manager.get_budget_snapshot()

    def is_native(self) -> bool:
        return True

    def get_settings_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "string",
                    "description": "Optional named profile reference for the embedded ReAct runtime.",
                },
                "settings_ref": {
                    "type": "string",
                    "description": "Opaque JuLia-managed settings reference.",
                },
                "base_url": {
                    "type": "string",
                    "default": self.config.base_url,
                    "description": "OpenAI-compatible proxy base URL used by the embedded ReAct runtime.",
                },
                "model": {
                    "type": "string",
                    "default": self.config.active_model,
                    "description": "Primary model identifier used by ReAct.",
                },
                "api_key": {
                    "type": "string",
                    "format": "password",
                    "description": "Credential used for the configured model proxy when required.",
                },
                "tool_mode": {
                    "type": "string",
                    "enum": ["text_parse", "function_calling", "mcp"],
                    "default": self.config.tool_mode,
                    "description": "Tool-calling strategy used by the embedded ReAct runtime.",
                },
                "include_viewport": {
                    "type": "boolean",
                    "default": bool(self.config.include_viewport),
                    "description": "Whether viewport capture is included in turn context when available.",
                },
                "self_correct": {
                    "type": "boolean",
                    "default": bool(self.config.self_correct),
                    "description": "Whether the ReAct loop continues after tool observations.",
                },
                "max_iterations": {
                    "type": "integer",
                    "minimum": 1,
                    "default": int(self.config.max_iterations),
                    "description": "Maximum number of reasoning/tool iterations per turn.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "minimum": 1,
                    "default": int(self.config.timeout_seconds),
                    "description": "HTTP timeout used for model calls.",
                },
            },
        }

    def get_manifest(self) -> AgentAdapterManifest:
        return AgentAdapterManifest(
            adapter_id="react",
            label="ReAct",
            mode="embedded",
            description="Embedded ReAct runtime adapter",
            settings_schema=self.get_settings_schema(),
            health_schema={
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "status": {"type": "string"},
                    "details": {"type": "object"},
                },
            },
            capability_discovery={
                "native_runtime": True,
                "tool_execution": "julia_managed",
                "tool_discovery_endpoint": "/api/agent/tools",
            },
            feature_flags={
                "supports_runtime_tools": True,
                "supports_connector_protocol": False,
            },
            metadata={
                "display_name": "ReAct",
                "supports_streaming": False,
                "supports_tool_calling": True,
                "runtime_binding_key": "shared.react",
                "native_implementation": True,
            },
        )

    def describe_adapter(self) -> Dict[str, Any]:
        manifest = self.get_manifest().to_dict()
        manifest["display_name"] = "ReAct"
        manifest["supports_streaming"] = False
        manifest["supports_tool_calling"] = True
        manifest["runtime_binding_key"] = "shared.react"
        return manifest

    def validate_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(settings or {})
        validated: Dict[str, Any] = {}
        for key in ("profile", "settings_ref", "base_url", "tool_mode"):
            if key in payload:
                validated[key] = str(payload.get(key) or "").strip()
        if "model" in payload:
            validated["model"] = str(payload.get("model") or "").strip()
        for key in ("include_viewport", "self_correct"):
            if key in payload:
                validated[key] = bool(payload.get(key))
        for key in ("max_iterations", "timeout_seconds"):
            if key in payload:
                raw = payload.get(key)
                if isinstance(raw, bool):
                    raise ValueError(f"{key} must be an integer")
                try:
                    value = int(raw or 0)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{key} must be an integer") from exc
                if value < 1:
                    raise ValueError(f"{key} must be >= 1")
                validated[key] = value
        return {"validated": True, "settings": validated}

    def get_health(self) -> AdapterHealth:
        details: Dict[str, Any] = {
            "adapter": "react",
            "active_model": self.model_router.active_model,
            "tool_mode": self.config.tool_mode,
        }
        if self.last_error:
            details["error"] = self.last_error
            return AdapterHealth(ok=False, status="degraded", details=details)
        return AdapterHealth(ok=True, status="ready", details=details)

    def healthcheck(self) -> Dict[str, Any]:
        return self.get_health().to_dict()
