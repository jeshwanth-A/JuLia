"""Compatibility wrapper over the ReAct agent core."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .react_agent import (
    ALL_MODELS,
    ANTIGRAVITY_MODELS,
    DEFAULT_NVIDIA_API_KEY,
    DEFAULT_PROXY_API_KEY,
    DEFAULT_PROXY_MODEL,
    DEFAULT_PROXY_URL,
    NVIDIA_MODELS,
    AgentConfig,
    AgentContext,
    AgentOutput,
    ReactAgent,
)


class UnifiedWorkflowAgent:
    """Legacy entrypoint that delegates behavior to ReactAgent."""

    def __init__(
        self,
        base_url: str = DEFAULT_PROXY_URL,
        model: str = DEFAULT_PROXY_MODEL,
        api_key: str = DEFAULT_PROXY_API_KEY,
        nvidia_api_key: str = DEFAULT_NVIDIA_API_KEY,
        timeout_seconds: int = 18,
        max_history_messages: int = 30,
        **kwargs: Any,
    ):
        config = AgentConfig.from_legacy(
            base_url=base_url,
            model=model,
            api_key=api_key,
            nvidia_api_key=nvidia_api_key,
            timeout_seconds=timeout_seconds,
            max_history_messages=max_history_messages,
            **kwargs,
        )
        self._react = ReactAgent(config)

    @property
    def model(self) -> str:
        return self._react.config.active_model

    @property
    def last_error(self) -> str:
        return self._react.last_error

    @property
    def history(self) -> List[Dict[str, str]]:
        return list(self._react.memory.recent)

    def bind_runtime(self, **kwargs: Any) -> None:
        self._react.bind_runtime(**kwargs)

    def update_config(
        self,
        *,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        nvidia_api_key: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        payload: Dict[str, Any] = dict(kwargs)
        if base_url is not None:
            payload["base_url"] = base_url
        if model is not None:
            payload["model"] = model
            payload["active_model"] = model
        if api_key is not None:
            payload["api_key"] = api_key
        if nvidia_api_key is not None:
            payload["nvidia_api_key"] = nvidia_api_key
        self._react.update_config(**payload)

    def apply_settings(self, settings: Dict[str, Any]) -> None:
        self._react.update_config(**dict(settings or {}))

    def reset(self) -> None:
        self._react.reset()

    def respond(
        self,
        query: str,
        attached_visions_count: int = 0,
        unresolved_vagueness_count: int = 0,
        test_catalog: str = "",
        allow_custom_tests: bool = False,
        **kwargs: Any,
    ) -> AgentOutput:
        context_payload: Dict[str, Any] = {
            "attached_visions_count": attached_visions_count,
            "unresolved_vagueness_count": unresolved_vagueness_count,
            "test_catalog": test_catalog,
            "allow_custom_tests": allow_custom_tests,
        }
        context_payload.update(kwargs)
        context = AgentContext.from_legacy(**context_payload)
        return self._react.respond(query, context)

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        return self._react.run_tool(name, arguments)

    def get_budget_snapshot(self) -> Dict[str, Any]:
        return self._react.get_budget_snapshot()

    def set_parameter(self, name: str, value: float) -> Any:
        return self.run_tool("set_parameter", {"name": name, "value": value})

    def get_model_info(self) -> Any:
        return self.run_tool("get_model_info", {})
