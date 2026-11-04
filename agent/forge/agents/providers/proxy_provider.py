"""Legacy Anthropic-style proxy provider."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple
import json

from system.kernel.http_client import HttpRequestError, fetch_url_bytes

from .base import LLMResponse, ProviderAdapter, ProviderCredentials, ToolCall
from .openai_provider import coerce_json_object


class ProxyProvider(ProviderAdapter):
    provider_id = "proxy"
    display_name = "Proxy"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:8080",
        api_key: str = "",
        settings_getter: Callable[[str, Any], Any] | None = None,
    ):
        self.base_url = base_url
        self.api_key = api_key
        self._get_setting = settings_getter or (lambda _key, default=None: default)

    def resolve_credentials(self) -> ProviderCredentials:
        api_key = str(
            self.api_key
            or self._get_setting("plugin.providers.proxy.api_key", "")
            or ""
        ).strip()
        return ProviderCredentials(
            api_key=api_key, base_url=self.base_url, is_connected=bool(api_key)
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
        system_parts: List[str] = []
        non_system_messages: List[Dict[str, Any]] = []
        for message in messages:
            role = str(message.get("role", "user"))
            content = message.get("content", "")
            if role == "system":
                if isinstance(content, str):
                    system_parts.append(content)
                elif isinstance(content, list):
                    text_fragments = [
                        str(block.get("text", ""))
                        for block in content
                        if isinstance(block, dict) and block.get("type") == "text"
                    ]
                    if text_fragments:
                        system_parts.append("\n".join(text_fragments))
                continue
            non_system_messages.append(self._to_messages_api_item(role, content))

        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": 1800,
            "system": "\n\n".join([item for item in system_parts if item]),
            "messages": non_system_messages,
        }
        if tools:
            payload["tools"] = tools
        response_json = self._post_messages(payload, timeout_seconds=timeout_seconds)
        text, tool_calls = self._extract_response_payload(response_json)
        if not text and not tool_calls:
            raise RuntimeError("Proxy returned an empty response")
        from .base import coerce_token_usage

        input_tokens, output_tokens = coerce_token_usage(response_json)
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            raw=response_json,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def _post_messages(
        self, payload: Dict[str, Any], *, timeout_seconds: int
    ) -> Dict[str, Any]:
        creds = self.resolve_credentials()
        if not creds.api_key:
            raise RuntimeError(
                "Proxy API key is required. Set JULIA_PROXY_API_KEY/PROXY_API_KEY or update settings."
            )
        body = json.dumps(payload).encode("utf-8")
        try:
            response = fetch_url_bytes(
                f"{creds.base_url.rstrip('/')}/v1/messages",
                method="POST",
                data=body,
                headers={
                    "content-type": "application/json",
                    "x-api-key": creds.api_key,
                    "anthropic-version": "2023-06-01",
                },
                timeout=timeout_seconds,
            )
            raw = response.body.decode("utf-8", errors="replace")
        except HttpRequestError as exc:
            detail = exc.body.decode("utf-8", errors="replace")
            message = detail.strip().splitlines()[0] if detail.strip() else str(exc)
            raise RuntimeError(f"Proxy HTTP error {exc.status}: {message}") from exc
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Proxy unavailable: {exc}") from exc

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Proxy returned non-JSON response") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("Unexpected proxy response shape")
        return parsed

    def _to_messages_api_item(self, role: str, content: Any) -> Dict[str, Any]:
        if isinstance(content, list):
            blocks: List[Dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    blocks.append({"type": "text", "text": str(block.get("text", ""))})
                elif block_type == "image":
                    source = block.get("source")
                    if isinstance(source, dict):
                        blocks.append({"type": "image", "source": source})
                elif block_type == "tool_use":
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": str(block.get("id", "")),
                            "name": str(block.get("name", "")),
                            "input": coerce_json_object(block.get("input", {})),
                        }
                    )
                elif block_type == "tool_result":
                    result: Dict[str, Any] = {
                        "type": "tool_result",
                        "tool_use_id": str(block.get("tool_use_id", "")),
                        "content": block.get("content", ""),
                    }
                    if block.get("is_error"):
                        result["is_error"] = True
                    blocks.append(result)
            if not blocks:
                blocks = [{"type": "text", "text": ""}]
            return {"role": role, "content": blocks}
        return {"role": role, "content": [{"type": "text", "text": str(content)}]}

    def _extract_response_payload(
        self, payload: Dict[str, Any]
    ) -> Tuple[str, List[ToolCall]]:
        text_parts: List[str] = []
        tool_calls: List[ToolCall] = []

        content = payload.get("content")
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    text = str(block.get("text", "")).strip()
                    if text:
                        text_parts.append(text)
                elif block_type in {"tool_use", "tool_call", "function_call"}:
                    name = str(
                        block.get("name") or block.get("tool_name") or ""
                    ).strip()
                    args = coerce_json_object(
                        block.get("input", block.get("arguments", {}))
                    )
                    if name:
                        tool_calls.append(ToolCall(name=name, arguments=args))

        for key in ("output_text", "text"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                text_parts.append(value.strip())

        payload_tool_calls = payload.get("tool_calls")
        if isinstance(payload_tool_calls, list):
            for item in payload_tool_calls:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()
                args = coerce_json_object(item.get("arguments", {}))
                if name:
                    tool_calls.append(ToolCall(name=name, arguments=args))

        text = "\n".join([fragment for fragment in text_parts if fragment]).strip()
        return text, tool_calls
