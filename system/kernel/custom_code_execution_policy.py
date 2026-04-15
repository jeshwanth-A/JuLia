"""Policy helpers for dangerous ad-hoc Python execution."""

from __future__ import annotations

import os
from typing import Any, Mapping

from system.kernel.logging import get_logger, log_event


CUSTOM_CODE_EXECUTION_ENV = "JULIA_ENABLE_CUSTOM_CODE_EXECUTION"
_TRUTHY_VALUES = {"1", "true", "yes", "on"}
logger = get_logger(__name__)


def is_custom_code_execution_enabled() -> bool:
    token = str(os.getenv(CUSTOM_CODE_EXECUTION_ENV, "")).strip().lower()
    return token in _TRUTHY_VALUES


def require_custom_code_execution(
    *,
    source: str,
    current_user: Mapping[str, Any] | None = None,
    trusted_execution: bool = False,
) -> None:
    actor_user_id = (
        str((current_user or {}).get("id", "")).strip() or None
        if current_user is not None
        else None
    )
    is_admin = (
        bool((current_user or {}).get("is_admin")) if current_user is not None else None
    )
    enabled = is_custom_code_execution_enabled()

    if not enabled:
        log_event(
            logger,
            "custom_code_execution_denied",
            source=source,
            reason="disabled",
            actor_user_id=actor_user_id,
            is_admin=is_admin,
            trusted_execution=trusted_execution,
            env_var=CUSTOM_CODE_EXECUTION_ENV,
        )
        raise PermissionError(
            "Custom code execution is disabled. "
            f"Set {CUSTOM_CODE_EXECUTION_ENV}=1 only for explicitly trusted admin workflows."
        )

    if current_user is not None and not bool(current_user.get("is_admin")):
        log_event(
            logger,
            "custom_code_execution_denied",
            source=source,
            reason="admin_only",
            actor_user_id=actor_user_id,
            is_admin=is_admin,
            trusted_execution=trusted_execution,
            env_var=CUSTOM_CODE_EXECUTION_ENV,
        )
        raise PermissionError(
            "Custom code execution is restricted to admin-only workflows."
        )

    if not trusted_execution:
        log_event(
            logger,
            "custom_code_execution_denied",
            source=source,
            reason="untrusted_path",
            actor_user_id=actor_user_id,
            is_admin=is_admin,
            trusted_execution=trusted_execution,
            env_var=CUSTOM_CODE_EXECUTION_ENV,
        )
        raise PermissionError(
            "Custom code execution requires an explicitly trusted internal call path."
        )

    log_event(
        logger,
        "custom_code_execution_allowed",
        source=source,
        actor_user_id=actor_user_id,
        is_admin=is_admin,
        trusted_execution=trusted_execution,
        env_var=CUSTOM_CODE_EXECUTION_ENV,
    )
