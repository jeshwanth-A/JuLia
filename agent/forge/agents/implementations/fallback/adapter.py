"""Honest fallback adapter backed by the embedded ReAct runtime."""

from __future__ import annotations

from inspect import Parameter, signature
from typing import Any, Dict, Optional

from ...adapter_contract import AdapterHealth
from ...contracts import AgentAdapterManifest
from ..react import AgentConfig, AgentContext, AgentOutput, ReactAgent


class FallbackAdapter:
    """Transparent wrapper that delegates to the embedded ReAct brain."""

    adapter: str = "fallback"

    def __init__(
        self,
        *,
        fallback_agent: Optional[ReactAgent] = None,
        **_kwargs: Any,
    ):
        self._fallback_agent = fallback_agent or ReactAgent(config=AgentConfig())

    @property
    def fallback_agent(self) -> ReactAgent:
        return self._fallback_agent

    @property
    def plugin_manager(self) -> Any:
        return self._fallback_agent.plugin_manager

    @property
    def project_state(self) -> Any:
        return self._fallback_agent.project_state

    @property
    def config(self) -> AgentConfig:
        return self._fallback_agent.config

    @property
    def last_error(self) -> str:
        return self._fallback_agent.last_error

    def _forward_runtime_binding(self, **kwargs: Any) -> None:
        binder = self._fallback_agent.bind_runtime
        try:
            parameters = signature(binder).parameters.values()
        except (TypeError, ValueError):
            binder(**kwargs)
            return

        if any(parameter.kind == Parameter.VAR_KEYWORD for parameter in parameters):
            binder(**kwargs)
            return

        allowed = {
            parameter.name
            for parameter in parameters
            if parameter.kind in {Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY}
        }
        binder(**{key: value for key, value in kwargs.items() if key in allowed})

    def bind_runtime(self, **kwargs: Any) -> None:
        self._forward_runtime_binding(**kwargs)

    def update_config(self, **kwargs: Any) -> None:
        self._fallback_agent.update_config(**kwargs)

    def reset(self) -> None:
        self._fallback_agent.reset()

    def respond(self, query: str, context: AgentContext) -> AgentOutput:
        return self._fallback_agent.respond(query, context)

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        return self._fallback_agent.run_tool(name, arguments)

    def get_budget_snapshot(self) -> Dict[str, Any]:
        return self._fallback_agent.get_budget_snapshot()

    def is_native(self) -> bool:
        return False

    def get_settings_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "string",
                    "description": "Named fallback profile reference",
                },
                "settings_ref": {
                    "type": "string",
                    "description": "Opaque JuLia-managed fallback settings reference",
                },
            },
        }

    def get_manifest(self) -> AgentAdapterManifest:
        return AgentAdapterManifest(
            adapter_id="fallback",
            label="Fallback",
            mode="fallback",
            description="Transparent fallback adapter that delegates to ReAct",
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
                "delegates_to": "react",
                "fallback": True,
                "native_runtime": False,
            },
            feature_flags={
                "fallback_wrapper": True,
                "supports_runtime_tools": True,
            },
            metadata={
                "display_name": "Fallback",
                "supports_streaming": False,
                "supports_tool_calling": True,
                "runtime_binding_key": "shared.react",
                "backing_adapter": "react",
                "native_implementation": False,
            },
        )

    def describe_adapter(self) -> Dict[str, Any]:
        manifest = self.get_manifest().to_dict()
        manifest["display_name"] = "Fallback"
        manifest["supports_streaming"] = False
        manifest["supports_tool_calling"] = True
        manifest["runtime_binding_key"] = "shared.react"
        return manifest

    def validate_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(settings or {})
        validated: Dict[str, Any] = {}
        for key in ("profile", "settings_ref"):
            if key in payload:
                validated[key] = str(payload.get(key) or "").strip()
        return {"validated": True, "settings": validated}

    def get_health(self) -> AdapterHealth:
        return AdapterHealth(
            ok=True,
            status="fallback",
            details={
                "adapter": "fallback",
                "backing_adapter": "react",
                "fallback": True,
                "native_implementation": False,
            },
        )

    def healthcheck(self) -> Dict[str, Any]:
        return self.get_health().to_dict()


FallbackAgentAdapter = FallbackAdapter

__all__ = ["FallbackAdapter", "FallbackAgentAdapter"]
