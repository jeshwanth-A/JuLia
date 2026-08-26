"""OpenAI-compatible provider that routes through local CLIProxyAPI.

No JuLia/OpenCode re-login: OAuth stays on CLIProxyAPI (management panel).
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from .base import LLMResponse, coerce_token_usage
from .cliproxy_catalog import (
    CLIPROXY_DEFAULT_API_KEY,
    CLIPROXY_DEFAULT_BASE_URL,
    CLIPROXY_DEFAULT_MODEL,
    CLIPROXY_DISPLAY_NAME,
    CLIPROXY_PROVIDER_ID,
    cliproxy_api_key,
    cliproxy_base_url,
    default_reasoning_effort,
    list_cliproxy_models,
    model_supports_reasoning,
)
from .nvidia_provider import GenericOpenAIProvider
from .openai_provider import (
    ensure_messages_end_with_user,
    to_openai_message,
    to_openai_tools,
)


class CliproxyProvider(GenericOpenAIProvider):
    """Forge chat transport for CLIProxyAPI models (Grok 4.5, etc.)."""

    DEFAULT_REASONING_EFFORT = "high"

    def __init__(self, *, settings_getter: Callable[[str, Any], Any]):
        super().__init__(
            provider_id=CLIPROXY_PROVIDER_ID,
            display_name=CLIPROXY_DISPLAY_NAME,
            base_url=cliproxy_base_url() or CLIPROXY_DEFAULT_BASE_URL,
            settings_getter=settings_getter,
        )

    def _reasoning_effort_for_model(self, model: str) -> str | None:
        """Always send reasoning_effort for thinking-capable CLIProxy models.

        Verified 2026-08-08 against local CLIProxyAPI:
        - Claude/Gemini need top-level ``reasoning_effort`` on chat/completions
          or thinking text (``reasoning_content``) does not surface.
        - Media / ``non-reasoning`` models must omit effort.
        - Model-id suffixes (``gemini-*-high``) seed the default when settings
          do not override; UI/settings still win when valid.
        """
        token = str(model or "").strip()
        if not model_supports_reasoning(token):
            return None
        configured = str(
            self._get_setting(
                f"plugin.providers.{self.provider_id}.reasoning_effort",
                self.DEFAULT_REASONING_EFFORT,
            )
            or self.DEFAULT_REASONING_EFFORT
        ).strip().lower()
        if configured == "max":
            configured = "xhigh"
        if configured not in {"minimal", "low", "medium", "high", "xhigh"}:
            configured = self.DEFAULT_REASONING_EFFORT
        return default_reasoning_effort(token, configured=configured)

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
        # Vertex/Claude via CLIProxy is extremely picky:
        # - last message must be user (no assistant prefill)
        # - empty assistant rows are invalid even mid-history
        # - mid-list system rows may be dropped, re-exposing assistant last
        openai_messages = self._cliproxy_safe_messages(messages)
        payload: Dict[str, Any] = {
            "model": model,
            "messages": openai_messages,
            "max_tokens": 4096,
        }
        # OpenAI Python SDK rejects unknown kwargs like reasoning_effort on
        # Completions.create(); xAI still needs it in the JSON body, so use
        # extra_body (works on both older and newer openai package versions).
        effort = self._reasoning_effort_for_model(model)
        if effort:
            payload["extra_body"] = {"reasoning_effort": effort}
        openai_tools = to_openai_tools(tools)
        if openai_tools:
            payload["tools"] = openai_tools
            payload["tool_choice"] = "auto"
        try:
            completion = client.chat.completions.create(**payload)
        except Exception as exc:
            # Prefill / message-shape 400s: recover without immediately killing tools.
            # 1) re-send already-safe messages (idempotent shape guarantee)
            # 2) collapse to system + last user, still with tools
            # 3) last resort: minimal + no native tools (text path only)
            if self._is_prefill_or_message_shape_error(exc):
                last_retry_exc: Exception = exc
                recovery_attempts = (
                    {"messages": openai_messages, "keep_tools": True},
                    {
                        "messages": self._cliproxy_minimal_messages(messages),
                        "keep_tools": True,
                    },
                    {
                        "messages": self._cliproxy_minimal_messages(messages),
                        "keep_tools": False,
                    },
                )
                completion = None
                for attempt in recovery_attempts:
                    try:
                        retry_payload = dict(payload)
                        retry_payload["messages"] = list(attempt["messages"] or [])
                        if not attempt["keep_tools"]:
                            retry_payload.pop("tools", None)
                            retry_payload.pop("tool_choice", None)
                        # Absolute last-role guarantee before every retry.
                        msgs = list(retry_payload.get("messages") or [])
                        if (
                            not msgs
                            or str(msgs[-1].get("role") or "").lower() != "user"
                        ):
                            msgs.append({"role": "user", "content": "Continue."})
                        retry_payload["messages"] = msgs
                        completion = client.chat.completions.create(**retry_payload)
                        break
                    except Exception as retry_exc:
                        last_retry_exc = retry_exc
                        completion = None
                        continue
                if completion is None:
                    raise RuntimeError(
                        f"{self.display_name} unavailable: {last_retry_exc}"
                    ) from last_retry_exc
            else:
                raise RuntimeError(f"{self.display_name} unavailable: {exc}") from exc
        if not getattr(completion, "choices", None):
            raise RuntimeError(f"{self.display_name} returned no choices")
        message = completion.choices[0].message
        text = message.content.strip() if isinstance(message.content, str) else ""
        from .base import ToolCall
        from .nvidia_provider import coerce_json_object

        tool_calls: List[ToolCall] = []
        for item in list(getattr(message, "tool_calls", None) or []):
            function = getattr(item, "function", None)
            name = str(getattr(function, "name", "") or "").strip()
            args = coerce_json_object(getattr(function, "arguments", {}))
            if name:
                tool_calls.append(ToolCall(name=name, arguments=args))
        if not text and not tool_calls:
            raise RuntimeError(f"{self.display_name} returned an empty response")
        input_tokens, output_tokens = coerce_token_usage(getattr(completion, "usage", None))
        raw = {}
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

    @staticmethod
    def _is_prefill_or_message_shape_error(exc: Exception) -> bool:
        text = str(exc or "").lower()
        return any(
            token in text
            for token in (
                "assistant message prefill",
                "must end with a user message",
                "invalid_request_error",
                "invalid argument",
                "request contains an invalid argument",
            )
        )

    def _cliproxy_safe_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        safe = ensure_messages_end_with_user(messages)
        openai_messages = [to_openai_message(message) for message in safe]
        cleaned: List[Dict[str, Any]] = []
        for message in openai_messages:
            role = str(message.get("role") or "user").strip().lower() or "user"
            content = message.get("content", "")
            if role == "assistant":
                if isinstance(content, str) and not content.strip():
                    continue
                if isinstance(content, list) and not content:
                    continue
                # Drop model-echoed protocol-punt drafts from history so they
                # cannot poison the next turn or look like assistant prefill.
                if isinstance(content, str) and self._looks_like_protocol_punt(content):
                    continue
            # Vertex Claude is picky about consecutive same-role rows; merge them.
            if (
                cleaned
                and str(cleaned[-1].get("role") or "").lower() == role
                and isinstance(cleaned[-1].get("content"), str)
                and isinstance(content, str)
            ):
                prev = str(cleaned[-1].get("content") or "").rstrip()
                nxt = content.strip()
                if nxt and nxt not in prev:
                    cleaned[-1] = {
                        "role": role,
                        "content": f"{prev}\n\n{nxt}".strip() if prev else nxt,
                    }
                continue
            cleaned.append({"role": role, "content": content})
        if not cleaned or str(cleaned[-1].get("role") or "").lower() != "user":
            cleaned.append({"role": "user", "content": "Continue."})
        # Absolute last-role check after filters.
        if str(cleaned[-1].get("role") or "").lower() != "user":
            cleaned.append({"role": "user", "content": "Continue."})
        return cleaned

    @staticmethod
    def _looks_like_protocol_punt(text: str) -> bool:
        value = str(text or "").strip().lower()
        if not value:
            return False
        return any(
            token in value
            for token in (
                "tool-call format slipped",
                "tool call format slipped",
                "format slipped",
                "try that once more and i'll continue here",
                "try that once more and i will continue here",
            )
        )

    def _cliproxy_minimal_messages(
        self, messages: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Collapse a poisoned transcript to system + last user text."""
        system_parts: List[str] = []
        last_user = "Continue."
        for message in messages or []:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role") or "").strip().lower()
            content = message.get("content", "")
            text = content if isinstance(content, str) else ""
            if isinstance(content, list):
                bits = [
                    str(block.get("text") or "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text"
                ]
                text = "\n".join(bit for bit in bits if bit).strip()
            text = str(text or "").strip()
            if not text:
                continue
            if role == "system" and len(system_parts) < 2:
                system_parts.append(text[:6000])
            if role == "user":
                last_user = text[:12000]
        out: List[Dict[str, Any]] = []
        if system_parts:
            out.append({"role": "system", "content": "\n\n".join(system_parts)})
        out.append({"role": "user", "content": last_user})
        return out

    def resolve_credentials(self):  # type: ignore[override]
        from .base import ProviderCredentials
        from .credential_resolver import resolve_provider_key

        configured_base = str(
            self._get_setting(f"plugin.providers.{self.provider_id}.base_url", "")
            or ""
        ).strip()
        api_key = resolve_provider_key(
            self.provider_id,
            cliproxy_api_key(),
            legacy_key=self._get_setting(
                f"plugin.providers.{self.provider_id}.api_key", ""
            ),
        )
        # Proxy already holds OAuth; any non-empty client key is fine.
        if not api_key:
            api_key = CLIPROXY_DEFAULT_API_KEY
        return ProviderCredentials(
            api_key=api_key,
            base_url=configured_base or self.base_url or CLIPROXY_DEFAULT_BASE_URL,
            is_connected=True,
        )

    def supports_model(self, model: str) -> bool:
        token = str(model or "").strip()
        if not token:
            return False
        return token in self.list_models() or token.startswith("grok-")

    def default_model(self) -> str:
        models = self.list_models()
        if CLIPROXY_DEFAULT_MODEL in models:
            return CLIPROXY_DEFAULT_MODEL
        return models[0] if models else CLIPROXY_DEFAULT_MODEL

    def list_models(self) -> List[str]:
        return list_cliproxy_models(prefer_live=True)
