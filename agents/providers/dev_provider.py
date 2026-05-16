"""Development-mode provider adapter.

Surfaces free models through the embedded engine bridge when
``JULIA_TRUSTED_DEV_EXECUTION=1`` so developers can test the full
Forge chat loop without configuring external API keys.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, List

from .base import LLMResponse, ProviderAdapter, ProviderCredentials
from .engine_provider import EngineProvider

TRUSTED_DEV_ENV = "JULIA_TRUSTED_DEV_EXECUTION"

# Models surfaced by the dev provider.  These route through the embedded
# OpenCode engine which may serve them for free (e.g. local Ollama, or a
# provider configured at the engine level).  The list intentionally stays
# small; users who need more models should connect a real provider.
DEV_FREE_MODELS = [
    "google/gemma-4-31b-it",
    "google/gemma-3-27b-it",
    "google/gemma-3-12b-it",
    "google/gemma-3-4b-it",
    "deepseek-ai/deepseek-r1-distill-qwen-32b",
    "deepseek-ai/deepseek-r1-distill-llama-8b",
]


def is_dev_execution() -> bool:
    """Return ``True`` when trusted dev execution is active."""
    return os.getenv(TRUSTED_DEV_ENV, "").strip() in {"1", "true", "yes"}


class DevProvider(ProviderAdapter):
    """Engine-backed provider that requires no external API key.

    This adapter delegates to :class:`EngineProvider` so every call goes
    through the local embedded runtime.  It is only registered when the
    process runs with ``JULIA_TRUSTED_DEV_EXECUTION=1``.
    """

    provider_id = "dev"
    display_name = "Dev (Free)"

    def __init__(
        self,
        *,
        settings_getter: Callable[[str, Any], Any],
    ):
        self._get_setting = settings_getter
        self._engine = EngineProvider(
            provider_id="dev",
            display_name="Dev (Free)",
            settings_getter=settings_getter,
        )

    def resolve_credentials(self) -> ProviderCredentials:
        if not is_dev_execution():
            return ProviderCredentials(
                api_key="",
                base_url="",
                is_connected=False,
            )
        return self._engine.resolve_credentials()

    def call(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_id: str = "",
    ) -> LLMResponse:
        if not is_dev_execution():
            raise RuntimeError(
                "Dev provider is only available when JULIA_TRUSTED_DEV_EXECUTION=1."
            )
        return self._engine.call(
            messages=messages,
            model=model,
            tools=tools,
            timeout_seconds=timeout_seconds,
            session_id=session_id,
        )

    def supports_model(self, model: str) -> bool:
        return model in DEV_FREE_MODELS

    def default_model(self) -> str:
        return DEV_FREE_MODELS[0] if DEV_FREE_MODELS else ""

    def list_models(self) -> List[str]:
        return list(DEV_FREE_MODELS)
