"""OpenAI provider adapter."""

from __future__ import annotations

from typing import Any, Callable, Dict, List
import json
import os
import time
import re

import requests

from .base import (
    LLMResponse,
    ProviderAdapter,
    ProviderCredentials,
    ToolCall,
    coerce_token_usage,
)
from .credential_resolver import read_auth_state, refresh_openai_oauth, resolve_provider_key

OPENAI_CODEX_API_ENDPOINT = "https://chatgpt.com/backend-api/codex/responses"

# Keep the default fallback models first, then mirror the current OpenCode
# models.dev OpenAI catalog so provider/model tokens are not silently remapped.
OPENAI_MODELS = [
    "gpt-5",
    "gpt-5-mini",
    "gpt-5.5",
    "gpt-5.4",
    "gpt-5.4-pro",
    "gpt-5.4-mini",
    "gpt-5.4-nano",
    "gpt-5.3-codex",
    "gpt-5.3-codex-spark",
    "gpt-5.3-chat-latest",
    "gpt-5.2",
    "gpt-5.2-pro",
    "gpt-5.2-codex",
    "gpt-5.2-chat-latest",
    "gpt-5.1",
    "gpt-5.1-codex",
    "gpt-5.1-codex-max",
    "gpt-5.1-codex-mini",
    "gpt-5.1-chat-latest",
    "gpt-5-codex",
    "gpt-5-nano",
    "gpt-5-pro",
    "gpt-5-chat-latest",
    "gpt-4.1",
    "gpt-4.1-mini",
    "gpt-4.1-nano",
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4o-2024-11-20",
    "gpt-4o-2024-08-06",
    "gpt-4o-2024-05-13",
    "gpt-4-turbo",
    "gpt-4",
    "gpt-3.5-turbo",
    "o4-mini",
    "o4-mini-deep-research",
    "o3",
    "o3-mini",
    "o3-pro",
    "o3-deep-research",
    "o1",
    "o1-mini",
    "o1-preview",
    "o1-pro",
    "gpt-image-1.5",
    "gpt-image-1",
    "gpt-image-1-mini",
    "chatgpt-image-latest",
    "text-embedding-3-large",
    "text-embedding-3-small",
    "text-embedding-ada-002",
]

OPENAI_CODEX_OAUTH_FALLBACK_MODELS = [
    "gpt-5.3-codex",
    "gpt-5.3-codex-spark",
    "gpt-5-codex",
    "gpt-5.2-codex",
    "gpt-5.1-codex",
]

OPENAI_CODEX_OAUTH_UNSUPPORTED_MODEL_MARKERS = (
    "model is not supported when using codex with a chatgpt account",
    "not supported when using codex with a chatgpt account",
)


def codex_oauth_model_candidates(requested_model: str) -> List[str]:
    primary = requested_model if requested_model in OPENAI_MODELS else OPENAI_MODELS[0]
    candidates = [primary]
    for fallback in OPENAI_CODEX_OAUTH_FALLBACK_MODELS:
        if fallback in OPENAI_MODELS and fallback not in candidates:
            candidates.append(fallback)
    return candidates


def is_codex_oauth_unsupported_model_error(detail: str) -> bool:
    normalized = " ".join(str(detail or "").lower().split())
    return any(
        marker in normalized
        for marker in OPENAI_CODEX_OAUTH_UNSUPPORTED_MODEL_MARKERS
    )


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


def sanitize_openai_tool_schema(schema: Any) -> Dict[str, Any]:
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}, "additionalProperties": False}
    allowed = {
        "type",
        "properties",
        "required",
        "description",
        "enum",
        "items",
        "additionalProperties",
    }

    def _sanitize(node: Any) -> Any:
        if not isinstance(node, dict):
            return node
        cleaned: Dict[str, Any] = {}
        for key, value in node.items():
            if key not in allowed:
                continue
            if key == "properties" and isinstance(value, dict):
                cleaned[key] = {
                    str(prop): _sanitize(prop_schema)
                    for prop, prop_schema in value.items()
                    if isinstance(prop, str)
                }
                continue
            if key == "items":
                cleaned[key] = _sanitize(value)
                continue
            cleaned[key] = value
        if cleaned.get("type") == "object":
            cleaned.setdefault("properties", {})
            cleaned.setdefault("additionalProperties", False)
        if cleaned.get("type") == "array" and not isinstance(
            cleaned.get("items"), dict
        ):
            cleaned["items"] = {"type": "string"}
        return cleaned

    normalized = _sanitize(schema)
    if not isinstance(normalized, dict):
        return {"type": "object", "properties": {}, "additionalProperties": False}
    normalized.setdefault("type", "object")
    if normalized.get("type") == "object":
        normalized.setdefault("properties", {})
        normalized.setdefault("additionalProperties", False)
    if normalized.get("type") == "array" and "items" not in normalized:
        normalized["items"] = {"type": "string"}
    return normalized


def to_openai_message(message: Dict[str, Any]) -> Dict[str, Any]:
    role = str(message.get("role", "user"))
    content = message.get("content", "")
    if isinstance(content, str):
        return {"role": role, "content": content}
    if isinstance(content, list):
        chunks: List[Dict[str, Any]] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            block_type = str(block.get("type", "")).strip().lower()
            if block_type == "text":
                chunks.append({"type": "text", "text": str(block.get("text", ""))})
            elif block_type == "image":
                source = block.get("source")
                if not isinstance(source, dict):
                    continue
                data = str(source.get("data", "")).strip()
                media_type = str(source.get("media_type", "image/png"))
                if data:
                    chunks.append(
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{data}",
                            },
                        }
                    )
        if chunks:
            return {"role": role, "content": chunks}
    return {"role": role, "content": str(content)}


def _message_text_content(message: Dict[str, Any]) -> str:
    content = message.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if str(block.get("type", "")).strip().lower() == "text":
                text = str(block.get("text", "")).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts).strip()
    return str(content or "").strip()


def ensure_messages_end_with_user(
    messages: List[Dict[str, Any]],
    *,
    fallback_user_text: str = "Continue.",
) -> List[Dict[str, Any]]:
    """Force a Claude/Vertex/CLIProxy-safe chat shape.

    Those routes reject:
    - assistant as the last message (assistant prefill)
    - often drop mid-list ``system`` rows, which can *expose* a prior assistant
      as the new last message

    So we:
    1. Keep only the first system block (if any)
    2. Convert later system/tool rows into user content
    3. Drop empty assistant rows
    4. Guarantee the final role is user
    """
    if not messages:
        return [{"role": "user", "content": fallback_user_text}]

    raw: List[Dict[str, Any]] = [dict(item) for item in messages if isinstance(item, dict)]
    if not raw:
        return [{"role": "user", "content": fallback_user_text}]

    first_system: Dict[str, Any] | None = None
    body_rows: List[Dict[str, Any]] = []
    for item in raw:
        role = str(item.get("role") or "user").strip().lower() or "user"
        text = _message_text_content(item)
        # Preserve non-text multimodal content by stringifying when needed.
        content = item.get("content", "")
        if role == "system":
            # Tool-result / retry blocks are not true system prompts — promote to user
            # so proxies that drop mid-list system rows cannot leave assistant last.
            looks_like_runtime_block = bool(
                text
                and (
                    "TOOL_RESULTS" in text
                    or "TOOL_RESULT" in text
                    or "USER_REQUEST:" in text
                    or "Retry once now" in text
                    or "Forge executed workspace tools" in text
                )
            )
            if first_system is None and text and not looks_like_runtime_block:
                first_system = {"role": "system", "content": content if content else text}
            elif text:
                body_rows.append(
                    {
                        "role": "user",
                        "content": text if looks_like_runtime_block else f"[SYSTEM]\n{text}",
                    }
                )
            continue
        if role in {"tool", "function"}:
            if text:
                body_rows.append({"role": "user", "content": f"TOOL_RESULT:\n{text}"})
            continue
        if role == "assistant":
            # Vertex Claude rejects empty/whitespace assistant rows even when a
            # later user message exists ("invalid argument" / prefill family).
            has_multimodal = isinstance(content, list) and any(
                isinstance(block, dict) and str(block.get("type") or "") not in {"", "text"}
                for block in content
            )
            if not text and not has_multimodal:
                continue
            body_rows.append(
                {"role": "assistant", "content": content if has_multimodal else text}
            )
            continue
        # user / unknown → user
        has_multimodal = isinstance(content, list) and any(
            isinstance(block, dict) and str(block.get("type") or "") not in {"", "text"}
            for block in content
        )
        if not text and not has_multimodal:
            continue
        body_rows.append(
            {"role": "user", "content": content if has_multimodal else (content if content else text)}
        )

    # Collapse trailing non-user rows into one final user turn.
    trailing: List[Dict[str, Any]] = []
    while body_rows and str(body_rows[-1].get("role") or "").strip().lower() != "user":
        trailing.append(body_rows.pop())
    trailing.reverse()

    if trailing:
        chunks: List[str] = []
        for item in trailing:
            role = str(item.get("role") or "assistant").strip().lower()
            text = _message_text_content(item)
            if not text:
                continue
            if role == "assistant":
                chunks.append(f"ASSISTANT_DRAFT:\n{text}")
            else:
                chunks.append(text)
        body = "\n\n".join(chunks).strip() or fallback_user_text
        if body != fallback_user_text:
            body = (
                f"{body}\n\n"
                "Respond to the user now. Do not claim background work. "
                "If TOOL_RESULT blocks are present, use them as ground truth."
            )
        if body_rows and str(body_rows[-1].get("role") or "").strip().lower() == "user":
            existing = _message_text_content(body_rows[-1])
            body_rows[-1] = {
                "role": "user",
                "content": f"{existing}\n\n{body}".strip() if existing else body,
            }
        else:
            body_rows.append({"role": "user", "content": body})

    if not body_rows:
        body_rows = [{"role": "user", "content": fallback_user_text}]
    elif str(body_rows[-1].get("role") or "").strip().lower() != "user":
        body_rows.append({"role": "user", "content": fallback_user_text})
    elif not _message_text_content(body_rows[-1]) and not isinstance(
        body_rows[-1].get("content"), list
    ):
        body_rows[-1] = {"role": "user", "content": fallback_user_text}

    out: List[Dict[str, Any]] = []
    if first_system is not None and _message_text_content(first_system):
        out.append(first_system)
    out.extend(body_rows)

    # Absolute guarantee for picky Vertex/Claude OpenAI-compat proxies.
    if not out or str(out[-1].get("role") or "").strip().lower() != "user":
        out.append({"role": "user", "content": fallback_user_text})
    return out


def to_openai_tools(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    payload: List[Dict[str, Any]] = []
    for tool in tools:
        name = str(tool.get("name", "")).strip()
        if not name:
            continue
        payload.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": str(tool.get("description", "")),
                    "parameters": sanitize_openai_tool_schema(
                        tool.get("input_schema", {})
                    ),
                },
            }
        )
    return payload


def text_tool_protocol_instruction(tools: List[Dict[str, Any]]) -> str:
    rows: List[Dict[str, Any]] = []
    for tool in tools:
        name = str(tool.get("name", "")).strip()
        if not name:
            continue
        rows.append(
            {
                "name": name,
                "description": str(tool.get("description", "")),
                "input_schema": sanitize_openai_tool_schema(
                    tool.get("input_schema", {})
                ),
            }
        )
    if not rows:
        return ""
    return (
        "TEXT_TOOL_PROTOCOL:\n"
        "When a workspace action is required, respond with only a TOOL_CALLS JSON list. "
        "Use only these tools and minimal safe arguments. If no tool is needed, answer normally. "
        "Do not claim an action completed unless a tool observation confirms it.\n"
        f"AVAILABLE_TOOLS_JSON:{json.dumps(rows, ensure_ascii=True)}"
    )


def parse_text_tool_calls(text: str) -> List[ToolCall]:
    raw = str(text or "")
    if not raw.strip():
        return []
    result_markers = list(re.finditer(r"\bTOOL_RESULTS\s*:?", raw, re.IGNORECASE))
    relevant_text = raw[result_markers[-1].end() :] if result_markers else raw
    payloads: List[Any] = []
    decoder = json.JSONDecoder()
    for marker in re.finditer(r"\bTOOL_CALLS\s*:?", relevant_text, re.IGNORECASE):
        tail = relevant_text[marker.end() :].lstrip()
        try:
            parsed, _end = decoder.raw_decode(tail)
        except Exception:
            continue
        payloads.append(parsed)
    for fence in re.findall(r"```(?:json)?\s*([\s\S]*?)```", relevant_text, re.IGNORECASE):
        if "name" not in fence or "arguments" not in fence:
            continue
        try:
            payloads.append(json.loads(fence.strip()))
        except Exception:
            continue
    if not payloads:
        return []

    calls: List[ToolCall] = []
    for payload in payloads:
        if isinstance(payload, dict):
            payload = [payload]
        if not isinstance(payload, list):
            continue
        for item in payload:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            args = coerce_json_object(item.get("arguments", {}))
            if name:
                calls.append(ToolCall(name=name, arguments=args))
    return calls


class OpenAIProvider(ProviderAdapter):
    provider_id = "openai"
    display_name = "OpenAI"
    MODELS = OPENAI_MODELS

    def __init__(self, *, settings_getter: Callable[[str, Any], Any]):
        self._get_setting = settings_getter

    def resolve_credentials(self) -> ProviderCredentials:
        base_url = str(
            os.getenv("OPENAI_BASE_URL")
            or self._get_setting(
                "plugin.providers.openai.base_url", "https://api.openai.com/v1"
            )
        ).strip() or "https://api.openai.com/v1"
        explicit_key = str(
            os.getenv("OPENAI_API_KEY")
            or self._get_setting("plugin.providers.openai.api_key", "")
            or ""
        ).strip()
        auth_state = read_auth_state("openai")
        if auth_state.get("disconnected") and not explicit_key:
            return ProviderCredentials(base_url=base_url, is_disconnected=True)
        if (
            auth_state.get("type") == "oauth"
            and auth_state.get("present")
            and not explicit_key
        ):
            return ProviderCredentials(
                base_url=base_url,
                auth_type="oauth",
                access_token=str(auth_state.get("access", "") or "").strip(),
                refresh_token=str(auth_state.get("refresh", "") or "").strip(),
                expires=int(auth_state.get("expires") or 0),
                account_id=str(auth_state.get("account_id", "") or "").strip(),
                is_connected=bool(auth_state.get("access")),
            )
        api_key = resolve_provider_key(
            "openai",
            os.getenv("OPENAI_API_KEY"),
            legacy_key=self._get_setting("plugin.providers.openai.api_key", ""),
        )
        return ProviderCredentials(
            api_key=api_key,
            base_url=base_url,
            auth_type="api",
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
        creds = self.resolve_credentials()
        if creds.auth_type == "oauth" and creds.access_token:
            return self._call_codex_oauth(
                creds=creds,
                messages=messages,
                model=model,
                tools=tools,
                timeout_seconds=timeout_seconds,
                session_id=session_id,
            )
        return self._call_api_key(
            creds=creds,
            messages=messages,
            model=model,
            tools=tools,
            timeout_seconds=timeout_seconds,
        )

    def _call_api_key(
        self,
        *,
        creds: ProviderCredentials,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int,
    ) -> LLMResponse:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "openai package is required for OpenAI models. Install with: pip install openai"
            ) from exc
        if not creds.api_key:
            raise RuntimeError(
                "OpenAI API key is required. Set OPENAI_API_KEY or update Settings > APIs > OpenAI API key."
            )
        client = OpenAI(base_url=creds.base_url, api_key=creds.api_key, timeout=timeout_seconds, max_retries=0)
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [to_openai_message(message) for message in messages],
            "max_tokens": 4096,
        }
        openai_tools = to_openai_tools(tools)
        if openai_tools:
            payload["tools"] = openai_tools
            payload["tool_choice"] = "auto"
        try:
            completion = client.chat.completions.create(**payload)
        except Exception as exc:
            raise RuntimeError(f"OpenAI unavailable: {exc}") from exc
        if not getattr(completion, "choices", None):
            raise RuntimeError("OpenAI returned no choices")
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
            raise RuntimeError("OpenAI returned an empty response")
        input_tokens, output_tokens = coerce_token_usage(getattr(completion, "usage", None))
        raw: Dict[str, Any] = {}
        if input_tokens or output_tokens:
            raw["usage"] = {
                "prompt_tokens": input_tokens,
                "completion_tokens": output_tokens,
            }
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            raw=raw,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def _call_codex_oauth(
        self,
        *,
        creds: ProviderCredentials,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int,
        session_id: str = "",
    ) -> LLMResponse:
        if not creds.access_token:
            raise RuntimeError(
                "OpenAI browser authentication is incomplete. Reconnect OpenAI in Settings > Model Connections."
            )
        auth_state = {
            "access": creds.access_token,
            "refresh": creds.refresh_token,
            "expires": creds.expires,
            "account_id": creds.account_id,
        }
        if creds.expires and creds.expires <= int(time.time() * 1000) + 3_000:
            auth_state = refresh_openai_oauth(auth_state)

        provider_models = codex_oauth_model_candidates(model)
        user_text_parts: List[str] = []
        system_text_parts: List[str] = []
        for message in messages:
            role = str(message.get("role", "")).strip()
            content = message.get("content")
            if role == "system":
                if isinstance(content, str) and content.strip():
                    system_text_parts.append(content.strip())
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("type") == "text":
                            text = str(part.get("text", "")).strip()
                            if text:
                                system_text_parts.append(text)
                continue
            if role != "user":
                continue
            if isinstance(content, str) and content.strip():
                user_text_parts.append(content.strip())
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = str(part.get("text", "")).strip()
                        if text:
                            user_text_parts.append(text)
        tool_protocol = text_tool_protocol_instruction(tools)
        if tool_protocol:
            system_text_parts.append(tool_protocol)

        payload_base: Dict[str, Any] = {
            "instructions": "\n\n".join(
                [
                    "You are Forge, a helpful assistant. Answer the user directly and concisely.",
                    *[item for item in system_text_parts if item],
                ]
            ),
            "input": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": "\n\n".join(user_text_parts).strip() or "Hello.",
                        }
                    ],
                }
            ],
            "stream": True,
            "store": False,
        }
        headers = {
            "authorization": f"Bearer {str(auth_state.get('access') or '').strip()}",
            "originator": "opencode",
            "User-Agent": "forge/0.1.0",
            "Content-Type": "application/json",
        }
        account_id = str(auth_state.get("account_id") or "").strip()
        if account_id:
            headers["ChatGPT-Account-Id"] = account_id
        if session_id:
            headers["session_id"] = session_id

        response = None
        provider_model = provider_models[0]
        for provider_model in provider_models:
            payload = {"model": provider_model, **payload_base}
            response = requests.post(
                OPENAI_CODEX_API_ENDPOINT,
                headers=headers,
                json=payload,
                stream=True,
                timeout=(10, timeout_seconds),
            )
            if response.status_code < 400:
                break
            detail = response.text.strip()
            if (
                is_codex_oauth_unsupported_model_error(detail)
                and provider_model != provider_models[-1]
            ):
                continue
            raise RuntimeError(
                f"OpenAI unavailable: {detail or f'HTTP {response.status_code}'}"
            )
        if response is None:
            raise RuntimeError("OpenAI returned no choices")

        text_parts: List[str] = []
        chunk_count = 0
        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = (
                raw_line.decode("utf-8", errors="ignore")
                if isinstance(raw_line, bytes)
                else str(raw_line)
            )
            if not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if not data:
                continue
            try:
                parsed = json.loads(data)
            except Exception:
                continue
            chunk_count += 1
            if parsed.get("type") == "response.output_text.delta" and isinstance(
                parsed.get("delta"), str
            ):
                text_parts.append(parsed["delta"])
            elif (
                parsed.get("type") == "response.output_text.done"
                and isinstance(parsed.get("text"), str)
                and not text_parts
            ):
                text_parts.append(parsed["text"])
        if chunk_count == 0:
            raise RuntimeError("OpenAI returned no choices")
        text = "".join(text_parts).strip()
        if not text:
            raise RuntimeError("OpenAI returned an empty response")
        return LLMResponse(
            text=text,
            tool_calls=parse_text_tool_calls(text),
            raw={},
            model=provider_model,
        )
