"""NVIDIA NIM and generic OpenAI-compatible providers."""

from __future__ import annotations

from typing import Any, Callable, Dict, List
import json
import os

import requests

from .base import LLMResponse, ProviderAdapter, ProviderCredentials, ToolCall
from .credential_resolver import resolve_provider_key
from .openai_provider import to_openai_message, to_openai_tools

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODELS = [
    "deepseek-ai/deepseek-v3.2",
    "deepseek-ai/deepseek-v3.1-terminus",
    "deepseek-ai/deepseek-v3.1",
    "deepseek-ai/deepseek-r1-distill-llama-8b",
    "deepseek-ai/deepseek-r1-distill-qwen-32b",
    "google/gemma-3-4b-it",
    "google/gemma-3-12b-it",
    "google/gemma-3-27b-it",
    "google/gemma-4-31b-it",
    "minimaxai/minimax-m2.7",
    "minimaxai/minimax-m2.5",
]
NVIDIA_MODEL_PREFIXES = ("deepseek-ai/", "minimaxai/")
NVIDIA_DEPRECATED_MODEL_REPLACEMENTS = {
    "minimaxai/minimax-m2": "minimaxai/minimax-m2.7",
}
NVIDIA_REQUEST_READ_TIMEOUT_FLOOR_SECONDS = 180
NVIDIA_MAX_COMPLETION_TOKENS = 1024
GENERIC_OPENAI_COMPATIBLE_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "xai": "https://api.x.ai/v1",
    "together": "https://api.together.xyz/v1",
    "tokenharbor": "https://tokenharbor.ai/v1",
}
GENERIC_OPENAI_COMPATIBLE_DISPLAY_NAMES = {
    "groq": "Groq",
    "mistral": "Mistral",
    "openrouter": "OpenRouter",
    "xai": "xAI",
    "together": "Together",
    "tokenharbor": "Token Harbor",
}


def coerce_json_object(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            parsed = None
        if isinstance(parsed, dict):
            return parsed
    return {}


def normalize_nvidia_model(model: str) -> str:
    token = str(model or "").strip()
    return NVIDIA_DEPRECATED_MODEL_REPLACEMENTS.get(token, token)


def nvidia_request_timeout_seconds(timeout_seconds: int) -> int:
    try:
        configured = int(timeout_seconds)
    except Exception:
        configured = 0
    return max(NVIDIA_REQUEST_READ_TIMEOUT_FLOOR_SECONDS, configured)


def nvidia_timeout_message(
    provider_name: str,
    model: str,
    timeout_seconds: int,
) -> str:
    return (
        f"{provider_name} timed out waiting for model {model} after "
        f"{timeout_seconds}s. The provider connection is configured, but the "
        "model did not return a completion in time. Retry or choose a faster "
        "NVIDIA model."
    )


def nvidia_safe_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep NVIDIA NIM requests on the provider shape that returns reliably."""
    for message in reversed(messages):
        if str(message.get("role", "")).strip().lower() != "user":
            continue
        content = message.get("content")
        if isinstance(content, str) and not content.strip():
            continue
        return [dict(message)]
    if messages:
        return [dict(messages[-1])]
    return [{"role": "user", "content": "Hello."}]


def provider_http_error_message(
    provider_name: str,
    model: str,
    *,
    status_code: int,
    detail: str,
) -> str:
    normalized_detail = " ".join(str(detail or "").split())
    if status_code == 410 and "end of life" in normalized_detail.lower():
        replacement = NVIDIA_DEPRECATED_MODEL_REPLACEMENTS.get(model)
        if replacement:
            return (
                f"{provider_name} model {model} is no longer available. "
                f"Forge will use {replacement} for this legacy selection."
            )
    return (
        f"{provider_name} unavailable: "
        f"{normalized_detail or f'HTTP {status_code}'}"
    )


def parse_openai_compatible_chat_response(
    response_json: Dict[str, Any],
) -> tuple[str, List[ToolCall], bool]:
    choices = response_json.get("choices")
    if not isinstance(choices, list) or not choices:
        return "", [], False
    choice = choices[0] if isinstance(choices[0], dict) else {}
    message = choice.get("message") if isinstance(choice, dict) else {}
    if not isinstance(message, dict):
        return "", [], True

    content = message.get("content")
    if isinstance(content, str):
        text = content.strip()
    elif isinstance(content, list):
        text_parts: List[str] = []
        for part in content:
            if not isinstance(part, dict):
                continue
            part_text = part.get("text")
            if isinstance(part_text, str) and part_text.strip():
                text_parts.append(part_text.strip())
        text = "\n".join(text_parts).strip()
    else:
        text = ""

    tool_calls: List[ToolCall] = []
    raw_tool_calls = message.get("tool_calls")
    if isinstance(raw_tool_calls, list):
        for item in raw_tool_calls:
            if not isinstance(item, dict):
                continue
            function = item.get("function")
            if not isinstance(function, dict):
                continue
            name = str(function.get("name", "") or "").strip()
            arguments = coerce_json_object(function.get("arguments", {}))
            if name:
                tool_calls.append(ToolCall(name=name, arguments=arguments))

    return text, tool_calls, True


class NvidiaProvider(ProviderAdapter):
    provider_id = "nvidia_nim"
    display_name = "NVIDIA"
    MODELS = NVIDIA_MODELS

    def __init__(
        self,
        *,
        settings_getter: Callable[[str, Any], Any],
        legacy_api_key: str = "",
        provider_id: str = "nvidia_nim",
        display_name: str = "NVIDIA",
        default_base_url: str = NVIDIA_BASE_URL,
    ):
        self._get_setting = settings_getter
        self._legacy_api_key = legacy_api_key
        self.provider_id = provider_id
        self.display_name = display_name
        self.default_base_url = default_base_url

    def resolve_credentials(self) -> ProviderCredentials:
        if self.provider_id == "netmind_nim":
            api_key = resolve_provider_key(
                "netmind_nim",
                os.getenv("NETMIND_API_KEY"),
                os.getenv("JULIA_NETMIND_API_KEY"),
                legacy_key=self._get_setting(
                    "plugin.providers.netmind_nim.api_key", ""
                ),
            )
            base_url = str(
                os.getenv("NETMIND_BASE_URL")
                or self._get_setting("plugin.providers.netmind_nim.base_url", "")
                or ""
            ).strip()
        else:
            api_key = resolve_provider_key(
                "nvidia_nim",
                os.getenv("NVIDIA_NIM_API_KEY"),
                os.getenv("NVIDIA_API_KEY"),
                os.getenv("JULIA_NVIDIA_API_KEY"),
                legacy_key=self._legacy_api_key
                or self._get_setting("plugin.providers.nvidia_nim.api_key", ""),
            )
            base_url = str(
                self._get_setting(
                    "plugin.providers.nvidia_nim.base_url", self.default_base_url
                )
                or self.default_base_url
            ).strip()
        return ProviderCredentials(
            api_key=api_key, base_url=base_url, is_connected=bool(api_key)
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
        del session_id
        creds = self.resolve_credentials()
        if self.provider_id == "netmind_nim" and not creds.base_url:
            raise RuntimeError(
                "NetMind base URL is required. Set NETMIND_BASE_URL or update Settings > APIs > NetMind base URL."
            )
        return self._call_chat_completion(
            base_url=creds.base_url,
            api_key=creds.api_key,
            provider_name=self.display_name,
            messages=messages,
            model=model,
            tools=tools,
            timeout_seconds=timeout_seconds,
        )

    def _call_chat_completion(
        self,
        *,
        base_url: str,
        api_key: str,
        provider_name: str,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int,
    ) -> LLMResponse:
        if not api_key:
            raise RuntimeError(
                f"{provider_name} API key is required. Connect it in Settings > Model Connections."
            )
        provider_model = normalize_nvidia_model(model)
        request_timeout_seconds = nvidia_request_timeout_seconds(timeout_seconds)
        payload: Dict[str, Any] = {
            "model": provider_model,
            "messages": [
                to_openai_message(message) for message in nvidia_safe_messages(messages)
            ],
            "max_tokens": NVIDIA_MAX_COMPLETION_TOKENS,
            "stream": False,
        }
        del tools
        # NVIDIA NIM currently stalls on chat completions with OpenAI tool schemas.
        # Keep the request text-only and let the ReAct prompt/parser handle tools.
        try:
            response = requests.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=(10, request_timeout_seconds),
            )
        except requests.Timeout as exc:
            raise RuntimeError(
                nvidia_timeout_message(
                    provider_name, provider_model, request_timeout_seconds
                )
            ) from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"{provider_name} unavailable: {exc}") from exc
        if response.status_code >= 400:
            detail = response.text.strip()
            raise RuntimeError(
                provider_http_error_message(
                    provider_name,
                    provider_model,
                    status_code=response.status_code,
                    detail=detail,
                )
            )
        try:
            response_json = response.json()
        except ValueError as exc:
            raise RuntimeError(f"{provider_name} returned a non-JSON response") from exc
        if not isinstance(response_json, dict):
            raise RuntimeError(f"{provider_name} returned a malformed response")

        text, tool_calls, has_choices = parse_openai_compatible_chat_response(
            response_json
        )
        if not has_choices:
            raise RuntimeError(f"{provider_name} returned no choices")
        if not text and not tool_calls:
            raise RuntimeError(f"{provider_name} returned an empty response")
        input_tokens, output_tokens = (0, 0)
        try:
            from .base import coerce_token_usage

            input_tokens, output_tokens = coerce_token_usage(response_json)
        except Exception:
            input_tokens, output_tokens = 0, 0
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            raw=response_json,
            model=provider_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def supports_model(self, model: str) -> bool:
        return model in self.MODELS or model.startswith(NVIDIA_MODEL_PREFIXES)

    def default_model(self) -> str:
        return self.MODELS[0]

    def list_models(self) -> List[str]:
        return list(self.MODELS)


class GenericOpenAIProvider(ProviderAdapter):
    KNOWN_BASE_URLS = GENERIC_OPENAI_COMPATIBLE_BASE_URLS

    def __init__(
        self,
        *,
        provider_id: str,
        display_name: str,
        base_url: str,
        settings_getter: Callable[[str, Any], Any],
    ):
        self.provider_id = provider_id
        self.display_name = display_name
        self.base_url = base_url
        self._get_setting = settings_getter

    def resolve_credentials(self) -> ProviderCredentials:
        api_key = resolve_provider_key(
            self.provider_id,
            os.getenv(f"{self.provider_id.upper()}_API_KEY"),
            legacy_key=self._get_setting(
                f"plugin.providers.{self.provider_id}.api_key", ""
            ),
        )
        configured_base_url = str(
            self._get_setting(f"plugin.providers.{self.provider_id}.base_url", "")
            or ""
        ).strip()
        return ProviderCredentials(
            api_key=api_key,
            base_url=configured_base_url or self.base_url,
            is_connected=bool(api_key),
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
        del session_id
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                f"openai package is required for {self.display_name} models. Install with: pip install openai"
            ) from exc
        creds = self.resolve_credentials()
        if not creds.api_key:
            raise RuntimeError(
                f"{self.display_name} API key is required. Connect it in Settings > Model Connections."
            )
        client = OpenAI(
            base_url=creds.base_url,
            api_key=creds.api_key,
            timeout=timeout_seconds,
            max_retries=0,
        )
        from .openai_provider import ensure_messages_end_with_user

        safe_messages = ensure_messages_end_with_user(messages)
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [to_openai_message(message) for message in safe_messages],
            "max_tokens": 4096,
        }
        openai_tools = to_openai_tools(tools)
        if openai_tools:
            payload["tools"] = openai_tools
            payload["tool_choice"] = "auto"
        create_kwargs: Dict[str, Any] = dict(payload)
        if self.provider_id == "openrouter":
            create_kwargs["extra_body"] = {
                "reasoning": {"enabled": True, "effort": "high"}
            }
            create_kwargs["extra_headers"] = {
                "HTTP-Referer": "https://forgefora.com",
                "X-Title": "Fora",
            }
        try:
            completion = client.chat.completions.create(**create_kwargs)
        except Exception as exc:
            raise RuntimeError(f"{self.display_name} unavailable: {exc}") from exc
        if not getattr(completion, "choices", None):
            raise RuntimeError(f"{self.display_name} returned no choices")
        message = completion.choices[0].message
        text = message.content.strip() if isinstance(message.content, str) else ""
        tool_calls: List[ToolCall] = []
        for item in list(getattr(message, "tool_calls", None) or []):
            function = getattr(item, "function", None)
            name = str(getattr(function, "name", "") or "").strip()
            args = coerce_json_object(getattr(function, "arguments", {}))
            if name:
                tool_calls.append(ToolCall(name=name, arguments=args))
        if not text and not tool_calls:
            raise RuntimeError(f"{self.display_name} returned an empty response")
        return LLMResponse(text=text, tool_calls=tool_calls, raw={}, model=model)
