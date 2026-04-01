"""Backend logging configuration and structured event helpers."""

from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any


_CONFIGURED = False


def configure_logging(level: str | None = None) -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

    resolved = str(level or os.getenv("JULIA_LOG_LEVEL", "INFO")).strip().upper()
    target_level = getattr(logging, resolved, logging.INFO)
    logging.basicConfig(
        level=target_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
    )
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    payload = {"event": event, **fields}
    logger.info(json.dumps(payload, sort_keys=True, default=str))

