"""Event bus for plugin communication."""

from __future__ import annotations

from collections import defaultdict
import logging
import os
from typing import Any, Callable, Dict, List, Set


EventCallback = Callable[..., None]
logger = logging.getLogger(__name__)


class EventBus:
    """Simple pub/sub event dispatcher."""

    EVENTS: Set[str] = {
        "on_session_start",
        "on_session_end",
        "on_query_submitted",
        "on_agent_response",
        "on_param_changed",
        "on_test_completed",
        "on_model_loaded",
        "on_model_exported",
        "on_tool_executed",
        "on_checkpoint_created",
        "on_error",
        "on_plugin_loaded",
        "on_plugin_unloaded",
        "on_settings_changed",
    }

    def __init__(self):
        self._subscribers: Dict[str, List[EventCallback]] = defaultdict(list)
        self.raise_subscriber_errors = str(
            os.getenv("JULIA_EVENT_BUS_RAISE_ERRORS", "")
        ).strip().lower() in {"1", "true", "yes", "on"}

    def subscribe(self, event: str, callback: EventCallback) -> None:
        token = str(event).strip()
        if not token:
            raise ValueError("Event name cannot be empty")
        callbacks = self._subscribers[token]
        if callback in callbacks:
            return
        callbacks.append(callback)

    def unsubscribe(self, event: str, callback: EventCallback) -> None:
        token = str(event).strip()
        callbacks = self._subscribers.get(token)
        if not callbacks:
            return
        self._subscribers[token] = [item for item in callbacks if item != callback]

    def emit(
        self,
        event: str,
        *,
        raise_on_error: bool | None = None,
        **data: Any,
    ) -> None:
        token = str(event).strip()
        callbacks = list(self._subscribers.get(token, []))
        failures: List[Exception] = []
        for callback in callbacks:
            try:
                callback(**data)
            except Exception as exc:
                failures.append(exc)
                logger.exception(
                    "Event subscriber failed for event '%s' (callback=%r)",
                    token,
                    callback,
                )
        should_raise = (
            self.raise_subscriber_errors if raise_on_error is None else raise_on_error
        )
        if failures and should_raise:
            raise RuntimeError(
                f"Event '{token}' failed for {len(failures)} subscriber(s)."
            ) from failures[0]
