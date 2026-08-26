"""Dev-only session feedback reports written to harness/fora/reports/inbox/."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from harness.fora.backend.config.dynamic_env import active_runtime_mode
from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.session_report import save_session_report

router = APIRouter(
    prefix="/api/dev/session-reports",
    tags=["session-reports"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class SessionReportRequest(BaseModel):
    note: str = Field(min_length=1)
    session_id: Optional[str] = None
    session_title: Optional[str] = None
    project_id: Optional[str] = None
    transcript: Optional[str] = None


def _require_dev() -> None:
    mode = str(active_runtime_mode.get() or os.environ.get("JULIA_ENV") or "dev")
    if mode not in {"dev", "forge"}:
        raise HTTPException(status_code=403, detail="Session reports are Dev-only.")


@router.post("")
def post_session_report(
    payload: SessionReportRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    del current_user
    _require_dev()
    return dict(
        save_session_report(
            note=payload.note,
            session_id=payload.session_id,
            session_title=payload.session_title,
            project_id=payload.project_id,
            transcript=payload.transcript,
        )
    )
