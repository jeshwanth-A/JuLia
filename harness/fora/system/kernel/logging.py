"""Backend logging configuration and structured event helpers."""

from __future__ import annotations

from contextvars import ContextVar, Token
from datetime import datetime, timezone
import json
import logging
import os
import socket
import string
import sys
import uuid
from typing import Any, Dict


REQUEST_ID_HEADER = "X-Request-ID"
_CONFIGURED = False
_LOG_CONTEXT: ContextVar[Dict[str, Any]] = ContextVar("julia_log_context", default={})
_REQUEST_ID_ALLOWED_CHARS = set(string.ascii_letters + string.digits + "-_.")


def _environment_name() -> str:
    return (
        str(
            os.getenv("JULIA_ENV")
            or os.getenv("APP_ENV")
            or os.getenv("ENV")
            or os.getenv("PYTHON_ENV")
            or "development"
        )
        .strip()
        .lower()
        or "development"
    )


def ensure_request_id(value: str | None = None) -> str:
    token = "".join(
        character
        for character in str(value or "").strip()
        if character in _REQUEST_ID_ALLOWED_CHARS
    )
    if 8 <= len(token) <= 128:
        return token
    return f"req_{uuid.uuid4().hex}"


def bind_log_context(**fields: Any) -> Token[Dict[str, Any]]:
    payload = dict(_LOG_CONTEXT.get())
    payload.update({key: value for key, value in fields.items() if value is not None})
    return _LOG_CONTEXT.set(payload)


def reset_log_context(token: Token[Dict[str, Any]]) -> None:
    _LOG_CONTEXT.reset(token)


def get_log_context() -> Dict[str, Any]:
    return dict(_LOG_CONTEXT.get())


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        structured_fields = getattr(record, "structured_fields", {})
        if not isinstance(structured_fields, dict):
            structured_fields = {}

        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "service": str(os.getenv("JULIA_SERVICE_NAME") or "forge-api").strip()
            or "forge-api",
            "environment": _environment_name(),
            "hostname": socket.gethostname(),
            "message": record.getMessage(),
        }
        payload.update(get_log_context())
        payload.update(structured_fields)
        payload["event"] = str(payload.get("event") or record.getMessage()).strip()
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, sort_keys=True, default=str)


def configure_logging(level: str | None = None) -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

    resolved = str(level or os.getenv("JULIA_LOG_LEVEL", "INFO")).strip().upper()
    target_level = getattr(logging, resolved, logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    logging.basicConfig(level=target_level, handlers=[handler], force=True)
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
        uvicorn_logger.setLevel(target_level)
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    logger.log(
        level,
        event,
        extra={"structured_fields": {"event": event, **fields}},
    )

