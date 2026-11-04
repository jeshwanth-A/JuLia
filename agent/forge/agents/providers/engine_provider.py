"""Embedded-engine backed provider adapter."""

from __future__ import annotations

from typing import Any, Callable, Dict, List
import os

import requests

from .base import LLMResponse, ProviderAdapter, ProviderCredentials
from .credential_resolver import scoped_engine_directory


def default_engine_base_url() -> str:
    """Resolve the local embedded engine URL used by the web workspace."""
    explicit = (
        os.getenv("JULIA_OPENCODE_URL")
        or os.getenv("OPENCODE_URL")
        or os.getenv("NEXT_PUBLIC_OPENCODE_URL")
    )
    if explicit:
        return explicit.rstrip("/")

    host = str(os.getenv("JULIA_OPENCODE_HOST", "127.0.0.1")).strip() or "127.0.0.1"
    port = str(os.getenv("JULIA_OPENCODE_PORT", "4096")).strip() or "4096"
    return f"http://{host}:{port}"


class EngineProvider(ProviderAdapter):
    """Route provider-scoped Forge chat requests through the embedded engine.

    This is intentionally schema-free: Forge may ask tool-capable engine
    models to emit strict TOOL_CALLS JSON, but all workspace effects are still
    parsed and executed by Forge rather than by the embedded engine.
    """

    def __init__(
        self,
        *,
        provider_id: str,
        settings_getter: Callable[[str, Any], Any],
        display_name: str = "",
        base_url: str = "",
    ):
        self.provider_id = provider_id
        self.display_name = display_name or provider_id
        self._get_setting = settings_getter
        self._base_url = base_url

    def resolve_credentials(self) -> ProviderCredentials:
        base_url = str(
            self._base_url
            or self._get_setting("plugin.providers.engine.base_url", "")
            or default_engine_base_url()
        ).rstrip("/")
        return ProviderCredentials(
            api_key="engine",
            base_url=base_url,
            is_connected=bool(base_url),
        )

    def call(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_id: str = "",
    ) -> LLMResponse:
        del tools
        creds = self.resolve_credentials()
        if not creds.base_url:
            raise RuntimeError(
                "Forge engine URL is required. Start the embedded runtime or set JULIA_OPENCODE_URL."
            )

        try:
            timeout = max(1, int(timeout_seconds or 60))
        except (TypeError, ValueError, OverflowError):
            timeout = 60

        payload: Dict[str, Any] = {
            "providerID": self.provider_id,
            "modelID": model,
            "messages": messages,
            "timeoutSeconds": timeout,
        }
        if session_id:
            payload["sessionID"] = session_id

        try:
            params = {}
            directory = scoped_engine_directory()
            if directory:
                params["directory"] = directory
            response = requests.post(
                f"{creds.base_url}/provider/chat",
                params=params or None,
                json=payload,
                timeout=(10, timeout + 10),
            )
        except requests.Timeout as exc:
            raise RuntimeError(
                f"{self.display_name} timed out through the Forge engine after {timeout_seconds}s."
            ) from exc
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Forge engine provider bridge unavailable: {exc}"
            ) from exc

        try:
            response_json = response.json() if response.content else {}
        except ValueError:
            response_json = {"message": response.text.strip()}

        if response.status_code >= 400:
            detail = ""
            if isinstance(response_json, dict):
                detail = str(
                    response_json.get("message")
                    or response_json.get("data")
                    or response_json.get("error")
                    or ""
                ).strip()
            if not detail:
                detail = response.text.strip() or f"HTTP {response.status_code}"
            # Include the model name and HTTP status so the user knows
            # exactly which model failed and can take action.
            hint = (
                " The model may be unsupported or temporarily unavailable"
                " on this provider."
                if response.status_code in {400, 404, 422}
                else ""
            )
            raise RuntimeError(
                f"{self.display_name} model {model} unavailable"
                f" (HTTP {response.status_code}): {detail.rstrip('.')}.{hint}"
            )

        if not isinstance(response_json, dict):
            raise RuntimeError(f"{self.display_name} returned a malformed response")

        text = str(response_json.get("text") or "").strip()
        if not text:
            raise RuntimeError(f"{self.display_name} returned an empty response")

        model_used = str(response_json.get("modelID") or model).strip() or model
        provider_used = str(response_json.get("providerID") or self.provider_id).strip()
        return LLMResponse(
            text=text,
            tool_calls=[],
            raw=response_json,
            model=f"{provider_used}/{model_used}" if provider_used else model_used,
        )
