"""Dev-only local filesystem helpers."""

from __future__ import annotations

import os
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from harness.fora.backend.config.dynamic_env import active_runtime_mode
from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.local_directory_picker import pick_local_directory


router = APIRouter(
    prefix="/api/dev",
    tags=["dev"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


def _require_dev() -> None:
    mode = str(active_runtime_mode.get() or os.environ.get("JULIA_ENV") or "dev")
    if mode not in {"dev", "forge"}:
        raise HTTPException(status_code=403, detail="Local directory picking is Dev-only.")


@router.post("/directory-picker")
def post_directory_picker(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, str | None]:
    del current_user
    _require_dev()
    return {"directory": pick_local_directory()}
