"""Select and start an agent + engine. Fora wraps ENGINE_URL onto the agent."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

from harness.fora.supervisor.discover import discover_stack

_PYTHON_NAMES = frozenset({"python", "python3", "python.exe", "python3.exe"})


def resolve_launcher(command: List[str] | None) -> List[str]:
    """Rewrite a bare `python`/`python3` token to this process's executable."""
    argv = [str(part) for part in list(command or [])]
    if not argv:
        return argv
    head = Path(argv[0]).name.lower()
    if head in _PYTHON_NAMES:
        argv[0] = sys.executable
    return argv

SELECTION_FILENAME = "stack-selection.json"


def selection_path(state_dir: Path | str) -> Path:
    return Path(state_dir) / SELECTION_FILENAME


def load_selection(state_dir: Path | str) -> Dict[str, str]:
    path = selection_path(state_dir)
    if not path.is_file():
        return {"agent_id": "forge", "engine_id": "opencode"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"agent_id": "forge", "engine_id": "opencode"}
    if not isinstance(data, dict):
        return {"agent_id": "forge", "engine_id": "opencode"}
    return {
        "agent_id": str(data.get("agent_id") or "forge"),
        "engine_id": str(data.get("engine_id") or "opencode"),
    }


def persist_selection(state_dir: Path | str, *, agent_id: str, engine_id: str) -> Dict[str, str]:
    path = selection_path(state_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"agent_id": str(agent_id), "engine_id": str(engine_id)}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def _find(items: List[Dict[str, Any]], ident: str) -> Dict[str, Any]:
    for item in items:
        if item.get("id") == ident:
            return item
    raise KeyError(ident)


def start_stack(
    root: Path | str,
    *,
    agent_id: str,
    engine_id: str,
    state_dir: Path | str,
    runner: Callable[[List[str], Dict[str, str], str], Any],
) -> Dict[str, Any]:
    """Persist selection, start engine then agent with FORGE_ENGINE_URL (the wrap)."""
    found = discover_stack(root)
    agent = _find(found["agents"], agent_id)
    engine = _find(found["engines"], engine_id)
    persist_selection(state_dir, agent_id=agent_id, engine_id=engine_id)

    engine_start = dict(engine.get("start") or {})
    agent_start = dict(agent.get("start") or {})
    engine_port = int(engine_start.get("default_port") or 4096)
    agent_port = int(agent_start.get("default_port") or 7201)
    engine_url = f"http://127.0.0.1:{engine_port}"
    agent_url = f"http://127.0.0.1:{agent_port}"

    started: List[Dict[str, Any]] = []
    if agent.get("needs_engine"):
        env = {
            str(engine_start.get("port_env") or "JULIA_OPENCODE_PORT"): str(engine_port),
            "FORGE_ENGINE_PORT": str(engine_port),
        }
        cwd = str(Path(root) / str(engine_start.get("cwd") or engine["path"]))
        command = resolve_launcher(list(engine_start.get("command") or []))
        runner(command, env, cwd)
        started.append({"id": engine_id, "kind": "engine", "url": engine_url})

    agent_env = {
        str(agent_start.get("port_env") or "FORGE_AGENT_PORT"): str(agent_port),
        "FORGE_ENGINE_URL": engine_url,
        "FORA_AGENT_URL": agent_url,
    }
    agent_cwd = str(Path(root) / str(agent_start.get("cwd") or agent["path"]))
    agent_command = resolve_launcher(list(agent_start.get("command") or []))
    runner(agent_command, agent_env, agent_cwd)
    started.append({"id": agent_id, "kind": "agent", "url": agent_url})

    os.environ["FORGE_ENGINE_URL"] = engine_url
    os.environ["FORA_AGENT_URL"] = agent_url
    os.environ["FORA_INLINE_AGENT"] = "0"
    return {
        "selected": {"agent_id": agent_id, "engine_id": engine_id},
        "agent_url": agent_url,
        "engine_url": engine_url,
        "started": started,
    }
