"""Shared audit summarization and adapter health normalization helpers."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Dict


_SENSITIVE_FIELD_KEYWORDS = (
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "password",
    "private_key",
    "secret",
    "token",
)

_ADAPTER_CONNECTION_STATE_ALIASES = {
    "available": "connected",
    "connected": "connected",
    "enabled": "connected",
    "fallback": "degraded",
    "failed": "disconnected",
    "forbidden": "unauthorized",
    "healthy": "connected",
    "invalid_configuration": "misconfigured",
    "missing_configuration": "misconfigured",
    "missing_credentials": "misconfigured",
    "offline": "disconnected",
    "ok": "connected",
    "partial": "degraded",
    "permission_denied": "unauthorized",
    "ready": "connected",
    "timeout": "disconnected",
    "unauthorized": "unauthorized",
    "unavailable": "disconnected",
    "unreachable": "disconnected",
    "warn": "degraded",
    "warning": "degraded",
}


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def is_sensitive_field(
    key: str,
    *,
    secret_fields: Iterable[str] = (),
) -> bool:
    token = str(key or "").strip().lower()
    if not token:
        return False
    normalized_secret_fields = {
        str(item).strip().lower() for item in secret_fields if str(item).strip()
    }
    if token in normalized_secret_fields:
        return True
    return any(keyword in token for keyword in _SENSITIVE_FIELD_KEYWORDS)


def sanitize_sensitive_data(
    value: Any,
    *,
    secret_fields: Iterable[str] = (),
    preserve_keys: Iterable[str] = (),
) -> Any:
    preserved = {str(item).strip() for item in preserve_keys if str(item).strip()}
    if isinstance(value, Mapping):
        sanitized: Dict[str, Any] = {}
        for raw_key, raw_value in value.items():
            key = str(raw_key)
            if key in preserved:
                if isinstance(raw_value, (Mapping, list, tuple)):
                    sanitized[key] = sanitize_sensitive_data(
                        raw_value,
                        secret_fields=secret_fields,
                        preserve_keys=preserve_keys,
                    )
                else:
                    sanitized[key] = (
                        "<redacted>"
                        if is_sensitive_field(key, secret_fields=secret_fields)
                        else raw_value
                    )
                continue
            if is_sensitive_field(key, secret_fields=secret_fields):
                sanitized[key] = "<redacted>"
                continue
            sanitized[key] = sanitize_sensitive_data(
                raw_value,
                secret_fields=secret_fields,
                preserve_keys=preserve_keys,
            )
        return sanitized
    if isinstance(value, list):
        return [
            sanitize_sensitive_data(
                item,
                secret_fields=secret_fields,
                preserve_keys=preserve_keys,
            )
            for item in value
        ]
    if isinstance(value, tuple):
        return tuple(
            sanitize_sensitive_data(
                item,
                secret_fields=secret_fields,
                preserve_keys=preserve_keys,
            )
            for item in value
        )
    return value


def summarize_for_audit(
    value: Any,
    *,
    key: str = "",
    depth: int = 0,
    max_depth: int = 3,
    max_items: int = 20,
) -> Any:
    if depth >= max_depth:
        return f"<{type(value).__name__}>"
    if isinstance(value, Mapping):
        summary: Dict[str, Any] = {}
        items = list(value.items())
        for index, (raw_key, raw_value) in enumerate(items):
            if index >= max_items:
                summary["_truncated_items"] = len(items) - max_items
                break
            token = str(raw_key)
            if token in {"content", "code", "preview", "state"} and isinstance(
                raw_value, str
            ):
                summary[token] = {
                    "length_chars": len(raw_value),
                    "preview": raw_value[:120]
                    + ("..." if len(raw_value) > 120 else ""),
                }
                continue
            summary[token] = summarize_for_audit(
                raw_value,
                key=token,
                depth=depth + 1,
                max_depth=max_depth,
                max_items=max_items,
            )
        return summary
    if isinstance(value, list):
        rows = [
            summarize_for_audit(
                item,
                depth=depth + 1,
                max_depth=max_depth,
                max_items=max_items,
            )
            for item in value[:10]
        ]
        if len(value) > 10:
            rows.append({"_truncated_items": len(value) - 10})
        return rows
    if isinstance(value, tuple):
        return [
            summarize_for_audit(
                item,
                depth=depth + 1,
                max_depth=max_depth,
                max_items=max_items,
            )
            for item in value[:10]
        ]
    if isinstance(value, str):
        max_chars = 400 if key in {"stdout", "stderr", "preview"} else 240
        return value if len(value) <= max_chars else value[: max_chars - 3] + "..."
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def resolve_adapter_connection_state(
    status: str | None,
    *,
    ok: bool | None = None,
) -> str:
    token = (_optional_text(status) or "unknown").lower()
    if token in {
        "connected",
        "degraded",
        "disconnected",
        "misconfigured",
        "unauthorized",
        "unknown",
    }:
        return token
    mapped = _ADAPTER_CONNECTION_STATE_ALIASES.get(token)
    if mapped is not None:
        return mapped
    if token == "disabled":
        return "disconnected"
    if ok is None:
        return "unknown"
    return "connected" if ok else "degraded"


def normalize_adapter_health(
    payload: Mapping[str, Any] | None,
    *,
    secret_fields: Iterable[str] = (),
) -> Dict[str, Any]:
    raw = dict(payload or {})
    normalized_status = (_optional_text(raw.get("status")) or "unknown").lower()
    default_ok = normalized_status not in {
        "disconnected",
        "disabled",
        "misconfigured",
        "unauthorized",
        "unavailable",
    }
    raw_ok = raw.get("ok", default_ok)
    if isinstance(raw_ok, str):
        token_ok = raw_ok.strip().lower()
        ok = token_ok == "true" if token_ok in {"true", "false"} else default_ok
    else:
        ok = bool(raw_ok)
    connection_state = resolve_adapter_connection_state(normalized_status, ok=ok)
    details = sanitize_sensitive_data(
        raw.get("details", {}),
        secret_fields=secret_fields,
        preserve_keys=("secret_fields",),
    )
    if not isinstance(details, dict):
        details = {"value": details}
    result: Dict[str, Any] = {
        "ok": ok,
        "status": normalized_status,
        "connection_state": connection_state,
        "details": details,
    }
    for raw_key, raw_value in raw.items():
        key = str(raw_key).strip()
        if not key or key in {"ok", "status", "details", "connection_state"}:
            continue
        if is_sensitive_field(key, secret_fields=secret_fields):
            result[key] = "<redacted>"
            continue
        result[key] = sanitize_sensitive_data(
            raw_value,
            secret_fields=secret_fields,
            preserve_keys=("secret_fields",),
        )
    return result


__all__ = [
    "is_sensitive_field",
    "normalize_adapter_health",
    "resolve_adapter_connection_state",
    "sanitize_sensitive_data",
    "summarize_for_audit",
]
