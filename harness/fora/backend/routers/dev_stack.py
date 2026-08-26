"""Dev-only agent/engine stack select and start."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from harness.fora.backend.config.dynamic_env import active_runtime_mode
from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.supervisor.discover import discover_stack
from harness.fora.supervisor.stack import load_selection, start_stack

router = APIRouter(
    prefix="/api/dev/stack",
    tags=["dev-stack"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class StackSelectRequest(BaseModel):
    agent_id: str = Field(min_length=1)
    engine_id: str = Field(min_length=1)
    start: bool = True


def _julia_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _state_dir() -> Path:
    return Path.home() / ".forge" / "data"


def _require_dev() -> None:
    mode = str(active_runtime_mode.get() or os.environ.get("JULIA_ENV") or "dev")
    if mode not in {"dev", "forge"}:
        raise HTTPException(status_code=403, detail="Stack picker is Dev-only.")


def _default_runner(command, env, cwd):
    import subprocess

    from harness.fora.supervisor.stack import resolve_launcher

    merged = dict(os.environ)
    merged.update(env)
    subprocess.Popen(resolve_launcher(list(command)), cwd=cwd, env=merged)


@router.get("")
def get_stack(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    del current_user
    _require_dev()
    root = _julia_root()
    found = discover_stack(root)
    selected = load_selection(_state_dir())
    return {
        "agents": found["agents"],
        "engines": found["engines"],
        "selected": selected,
        "agent_url": os.environ.get("FORA_AGENT_URL") or "http://127.0.0.1:7201",
        "engine_url": os.environ.get("FORGE_ENGINE_URL") or "http://127.0.0.1:4096",
    }


@router.post("")
def post_stack(
    payload: StackSelectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    del current_user
    _require_dev()
    try:
        result = start_stack(
            _julia_root(),
            agent_id=payload.agent_id,
            engine_id=payload.engine_id,
            state_dir=_state_dir(),
            runner=_default_runner if payload.start else (lambda *_a, **_k: None),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown stack instance: {exc}") from exc
    return result
