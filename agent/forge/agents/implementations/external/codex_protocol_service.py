"""Codex-backed external brain service for the JuLia adapter protocol."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from typing import Any, Dict, Iterable, List, Mapping
from urllib.parse import urlparse


_DEFAULT_MODEL = "gpt-5.3-codex"
_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_DEFAULT_REASONING_EFFORT = "medium"
_VALID_REASONING_EFFORTS = {"low", "medium", "high", "xhigh"}


def _optional_text(value: Any) -> str:
    token = str(value or "").strip()
    return token


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _json_for_prompt(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=True, indent=2, default=str)
    except Exception:
        return json.dumps(str(value), ensure_ascii=True)


@dataclass
class CodexModelResponse:
    text: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    model_used: str = ""


class CodexExternalBrainService:
    """Local protocol service that lets a Codex model drive JuLia tools."""

    def handle_request(
        self,
        method: str,
        url: str,
        payload: Dict[str, Any],
        headers: Dict[str, str],
        timeout_seconds: float,
        *,
        settings: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        path = urlparse(url).path.rstrip("/").lower()
        resolved_settings = dict(settings or {})
        if path.endswith("/agent/health"):
            return self.health(
                settings=resolved_settings,
                headers=headers,
                timeout_seconds=timeout_seconds,
            )
        if path.endswith("/agent/respond"):
            return self.respond(
                payload,
                settings=resolved_settings,
                headers=headers,
                timeout_seconds=timeout_seconds,
            )
        if path.endswith("/agent/tool-call"):
            return self.tool_call(
                payload,
                settings=resolved_settings,
                headers=headers,
                timeout_seconds=timeout_seconds,
            )
        raise RuntimeError(
            f"Unsupported Codex protocol path '{path}' for method '{method}'."
        )

    def health(
        self,
        *,
        settings: Dict[str, Any] | None = None,
        headers: Dict[str, str] | None = None,
        timeout_seconds: float = 15,
    ) -> Dict[str, Any]:
        resolved_settings = dict(settings or {})
        api_key = self._resolve_api_key(resolved_settings, headers=headers)
        if not api_key:
            return {
                "ok": False,
                "status": "misconfigured",
                "details": {
                    "adapter": "codex",
                    "reason": "api_key is required",
                    "model": self._resolve_model(resolved_settings),
                },
            }
        try:
            self._create_client(
                base_url=self._resolve_base_url(resolved_settings),
                api_key=api_key,
                timeout_seconds=timeout_seconds,
            )
        except Exception as exc:
            return {
                "ok": False,
                "status": "misconfigured",
                "details": {
                    "adapter": "codex",
                    "error": str(exc),
                    "model": self._resolve_model(resolved_settings),
                },
            }
        return {
            "ok": True,
            "status": "connected",
            "details": {
                "adapter": "codex",
                "model": self._resolve_model(resolved_settings),
                "base_url": self._resolve_base_url(resolved_settings),
                "transport": "local_protocol_service",
            },
        }

    def respond(
        self,
        payload: Dict[str, Any],
        *,
        settings: Dict[str, Any] | None = None,
        headers: Dict[str, str] | None = None,
        timeout_seconds: float = 15,
    ) -> Dict[str, Any]:
        return self._complete_turn(
            payload,
            settings=dict(settings or {}),
            headers=headers,
            timeout_seconds=timeout_seconds,
        )

    def tool_call(
        self,
        payload: Dict[str, Any],
        *,
        settings: Dict[str, Any] | None = None,
        headers: Dict[str, str] | None = None,
        timeout_seconds: float = 15,
    ) -> Dict[str, Any]:
        return self._complete_turn(
            payload,
            settings=dict(settings or {}),
            headers=headers,
            timeout_seconds=timeout_seconds,
        )

    def _complete_turn(
        self,
        payload: Dict[str, Any],
        *,
        settings: Dict[str, Any],
        headers: Dict[str, str] | None,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        messages = [
            {"role": "system", "content": self._system_prompt()},
            {"role": "user", "content": self._build_user_prompt(payload)},
        ]
        tool_schemas = self._coerce_tool_schemas(payload.get("tools"))
        result = self._call_model(
            messages=messages,
            tools=tool_schemas,
            settings=settings,
            headers=headers,
            timeout_seconds=timeout_seconds,
        )
        if result.tool_calls:
            return {
                "thought": result.text
                or "I need JuLia-managed tool results before I can answer safely.",
                "tool_calls": list(result.tool_calls),
                "tags": ["codex", "external"],
                "model_used": result.model_used or self._resolve_model(settings),
            }
        if result.text:
            return {
                "response": result.text,
                "tags": ["codex", "external"],
                "model_used": result.model_used or self._resolve_model(settings),
            }
        raise RuntimeError("Codex returned neither tool calls nor a final response.")

    def _system_prompt(self) -> str:
        return "\n".join(
            [
                "You are Codex, the dedicated external JuLia brain.",
                "JuLia owns tools, state, permissions, and persistence.",
                "You decide what to do next; JuLia executes any tool calls and sends back observations.",
                "Rules:",
                "- For counts, inventories, CRUD, or inspection tasks, use the provided tools instead of guessing.",
                "- Base your answer only on the user query, supplied context, and JuLia tool results.",
                "- If a tool reports an error or permission denial, acknowledge it honestly and adapt.",
                "- Return either function tool calls or a final textual answer.",
                "- Keep the final answer concise and grounded.",
            ]
        )

    def _build_user_prompt(self, payload: Dict[str, Any]) -> str:
        query = _optional_text(payload.get("query") or payload.get("text"))
        context = _mapping_to_dict(payload.get("context"))
        workspace_context = _mapping_to_dict(payload.get("workspace_context"))
        steps = payload.get("steps", [])
        observations = payload.get("observations", [])
        sections = [
            f"User query:\n{query or '(empty)'}",
            f"Turn context:\n{_json_for_prompt(context)}",
            f"Workspace context:\n{_json_for_prompt(workspace_context)}",
        ]
        if isinstance(steps, list) and steps:
            sections.append(f"Previous orchestration steps:\n{_json_for_prompt(steps)}")
        if isinstance(observations, list) and observations:
            sections.append(
                f"Most recent JuLia tool observations:\n{_json_for_prompt(observations)}"
            )
        sections.append(
            "\nDecide the next action. If more information or mutation is needed, call the appropriate tool. "
            "If you can answer safely now, respond directly."
        )
        return "\n\n".join(sections)

    def _call_model(
        self,
        *,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        settings: Dict[str, Any],
        headers: Dict[str, str] | None,
        timeout_seconds: float,
    ) -> CodexModelResponse:
        api_key = self._resolve_api_key(settings, headers=headers)
        if not api_key:
            raise RuntimeError("Codex api_key is required.")

        model = self._resolve_model(settings)
        client = self._create_client(
            base_url=self._resolve_base_url(settings),
            api_key=api_key,
            timeout_seconds=timeout_seconds,
        )
        request_payload: Dict[str, Any] = {
            "model": model,
            "messages": self._coerce_messages(messages),
            "max_tokens": 2048,
        }
        openai_tools = self._to_openai_tools(tools)
        if openai_tools:
            request_payload["tools"] = openai_tools
            request_payload["tool_choice"] = "auto"

        completion = None
        reasoning_effort = self._resolve_reasoning_effort(settings)
        if reasoning_effort:
            with_reasoning = dict(request_payload)
            with_reasoning["reasoning"] = {"effort": reasoning_effort}
            try:
                completion = client.chat.completions.create(**with_reasoning)
            except TypeError:
                completion = None
            except Exception as exc:
                lowered = str(exc).lower()
                if "reasoning" not in lowered or not any(
                    token in lowered
                    for token in {"unknown", "unsupported", "invalid", "unrecognized"}
                ):
                    raise

        if completion is None:
            completion = client.chat.completions.create(**request_payload)
        choices = getattr(completion, "choices", None) or []
        if not choices:
            raise RuntimeError("Codex returned no choices.")

        message = choices[0].message
        text = self._extract_text(message)
        tool_calls = self._extract_tool_calls(getattr(message, "tool_calls", None))
        if not text and not tool_calls:
            raise RuntimeError("Codex returned an empty response.")
        return CodexModelResponse(
            text=text,
            tool_calls=tool_calls,
            model_used=str(getattr(completion, "model", "") or model),
        )

    def _resolve_api_key(
        self,
        settings: Dict[str, Any],
        *,
        headers: Dict[str, str] | None = None,
    ) -> str:
        token = _optional_text(settings.get("api_key"))
        if token:
            return token
        if headers:
            authorization = _optional_text(headers.get("Authorization"))
            if authorization.lower().startswith("bearer "):
                bearer = authorization.split(" ", 1)[1].strip()
                if bearer:
                    return bearer
        return _optional_text(os.getenv("OPENAI_API_KEY"))

    def _resolve_base_url(self, settings: Dict[str, Any]) -> str:
        return _optional_text(settings.get("base_url")) or _optional_text(
            os.getenv("OPENAI_BASE_URL")
        ) or _DEFAULT_BASE_URL

    def _resolve_model(self, settings: Dict[str, Any]) -> str:
        return _optional_text(settings.get("model")) or _DEFAULT_MODEL

    def _resolve_reasoning_effort(self, settings: Dict[str, Any]) -> str:
        raw = _optional_text(settings.get("reasoning_effort")) or _optional_text(
            os.getenv("CODEX_REASONING_EFFORT")
        ) or _DEFAULT_REASONING_EFFORT
        lowered = raw.lower()
        if lowered not in _VALID_REASONING_EFFORTS:
            return _DEFAULT_REASONING_EFFORT
        return lowered

    def _create_client(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: float,
    ) -> Any:
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise RuntimeError(
                "openai package is required for the Codex external brain."
            ) from exc
        return OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=float(timeout_seconds),
        )

    def _coerce_messages(self, messages: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        for message in messages:
            if not isinstance(message, Mapping):
                continue
            payload.append(
                {
                    "role": _optional_text(message.get("role")) or "user",
                    "content": str(message.get("content") or ""),
                }
            )
        return payload

    def _coerce_tool_schemas(self, payload: Any) -> List[Dict[str, Any]]:
        if not isinstance(payload, list):
            return []
        return [dict(item) for item in payload if isinstance(item, Mapping)]

    def _to_openai_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        for tool in tools:
            name = _optional_text(tool.get("name"))
            if not name:
                continue
            payload.append(
                {
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": str(tool.get("description") or ""),
                        "parameters": self._sanitize_tool_schema(
                            tool.get("input_schema", {})
                        ),
                    },
                }
            )
        return payload

    def _sanitize_tool_schema(self, schema: Any) -> Dict[str, Any]:
        if not isinstance(schema, dict):
            return {"type": "object", "properties": {}, "additionalProperties": False}

        allowed_keys = {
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
                if key not in allowed_keys:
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

    def _extract_text(self, message: Any) -> str:
        content = getattr(message, "content", "")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts: List[str] = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    parts.append(str(part.get("text", "")).strip())
            return "\n".join([item for item in parts if item]).strip()
        return str(content or "").strip()

    def _extract_tool_calls(self, items: Any) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        if not items:
            return payload
        for item in items:
            function = getattr(item, "function", None)
            name = _optional_text(getattr(function, "name", ""))
            if not name:
                continue
            arguments = self._coerce_json_object(getattr(function, "arguments", {}))
            payload.append({"name": name, "arguments": arguments})
        return payload

    def _coerce_json_object(self, value: Any) -> Dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except Exception:
                return {}
            if isinstance(parsed, dict):
                return parsed
        return {}


__all__ = ["CodexExternalBrainService", "CodexModelResponse"]
