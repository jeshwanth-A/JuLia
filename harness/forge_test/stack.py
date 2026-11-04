"""Discover JuLia agent/engine manifests and wrap engine onto agent."""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

DEFAULT_AGENT_ID = "forge"
DEFAULT_ENGINE_ID = "opencode"
DEFAULT_AGENT_PORT = 7201
DEFAULT_ENGINE_PORT = 4096
DEFAULT_AGENT_HEALTH = "/health"
DEFAULT_ENGINE_HEALTH = "/global/health"
HARNESS_ID = "forge_test"

_KINDS = ("harness", "agent", "engine")


def default_selected_ids() -> Dict[str, str]:
    return {"agent_id": DEFAULT_AGENT_ID, "engine_id": DEFAULT_ENGINE_ID}


def default_julia_root() -> Path:
    env = os.environ.get("JULIA_ROOT") or os.environ.get("FORGE_TEST_JULIA_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    candidate = here.parents[1] / "JuLia"
    if candidate.is_dir():
        return candidate
    return Path("/mnt/data/JuLia")


def _load_manifest(path: Path) -> Dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    ident = str(raw.get("id") or "").strip()
    if kind not in _KINDS or not ident:
        return None
    raw["kind"] = kind
    raw["id"] = ident
    raw["path"] = str(path.parent)
    if kind == "agent":
        raw["needs_engine"] = bool(raw.get("needs_engine"))
    return raw


def discover_stack(root: Path | str | None = None) -> Dict[str, List[Dict[str, Any]]]:
    """Walk {root}/{harness,agent,engine}/*/MANIFEST.json when the tree exists."""
    base = Path(root) if root is not None else default_julia_root()
    found: Dict[str, List[Dict[str, Any]]] = {
        "harnesses": [],
        "agents": [],
        "engines": [],
    }
    bucket = {"harness": "harnesses", "agent": "agents", "engine": "engines"}
    if not base.is_dir():
        return found
    for kind in _KINDS:
        kind_dir = base / kind
        if not kind_dir.is_dir():
            continue
        try:
            children = sorted(kind_dir.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            manifest = _load_manifest(child / "MANIFEST.json")
            if manifest is None:
                continue
            if manifest["kind"] != kind:
                continue
            found[bucket[kind]].append(manifest)
    return found


def _start_block(manifest: Dict[str, Any] | None) -> Dict[str, Any]:
    if not manifest:
        return {}
    start = manifest.get("start")
    return dict(start) if isinstance(start, dict) else {}


def pick_manifest(items: List[Dict[str, Any]], ident: str) -> Dict[str, Any] | None:
    for item in items:
        if item.get("id") == ident:
            return item
    return None


def resolve_ports(agent: Dict[str, Any] | None, engine: Dict[str, Any] | None) -> Dict[str, Any]:
    agent_start = _start_block(agent)
    engine_start = _start_block(engine)
    return {
        "agent_port": int(agent_start.get("default_port") or DEFAULT_AGENT_PORT),
        "agent_health": str(agent_start.get("health") or DEFAULT_AGENT_HEALTH),
        "engine_port": int(engine_start.get("default_port") or DEFAULT_ENGINE_PORT),
        "engine_health": str(engine_start.get("health") or DEFAULT_ENGINE_HEALTH),
    }


def _resolve_command(command: list[str]) -> list[str]:
    if not command:
        return command
    head = command[0]
    if head == "python" and shutil.which("python") is None and shutil.which("python3"):
        return ["python3", *command[1:]]
    return command


def agent_url(port: int | None = None, host: str = "127.0.0.1") -> str:
    return f"http://{host}:{int(port or DEFAULT_AGENT_PORT)}"


def engine_url(port: int | None = None, host: str = "127.0.0.1") -> str:
    return f"http://{host}:{int(port or DEFAULT_ENGINE_PORT)}"


def probe_url(base: str, health: str, timeout: float = 1.5) -> Dict[str, Any]:
    url = base.rstrip("/") + (health if health.startswith("/") else "/" + health)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            ok = 200 <= int(response.status) < 300
            return {"ok": ok, "url": url, "status": int(response.status), "body": body[:400]}
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError) as exc:
        return {"ok": False, "url": url, "status": 0, "error": str(exc)}


class StackSupervisor:
    """Start engine then agent (engine URL wrapped onto the agent)."""

    def __init__(self, julia_root: Path | str | None = None) -> None:
        self.julia_root = Path(julia_root) if julia_root else default_julia_root()
        defaults = default_selected_ids()
        self.agent_id = defaults["agent_id"]
        self.engine_id = defaults["engine_id"]
        self.agent_base = os.environ.get("FORGE_TEST_AGENT_URL", "").strip().rstrip("/")
        self.engine_base = os.environ.get("FORGE_TEST_ENGINE_URL", "").strip().rstrip("/")
        self._procs: list[subprocess.Popen[Any]] = []

    def snapshot(self) -> Dict[str, Any]:
        found = discover_stack(self.julia_root)
        agent = pick_manifest(found["agents"], self.agent_id)
        engine = pick_manifest(found["engines"], self.engine_id)
        ports = resolve_ports(agent, engine)
        if not self.agent_base:
            self.agent_base = agent_url(ports["agent_port"])
        if not self.engine_base:
            self.engine_base = engine_url(ports["engine_port"])
        agent_health = probe_url(self.agent_base, ports["agent_health"])
        engine_health = probe_url(self.engine_base, ports["engine_health"])
        return {
            "agents": found["agents"],
            "engines": found["engines"],
            "selected": {"agent_id": self.agent_id, "engine_id": self.engine_id},
            "defaults": default_selected_ids(),
            "urls": {"agent": self.agent_base, "engine": self.engine_base},
            "statuses": {
                "agent": agent_health,
                "engine": engine_health,
            },
            "ports": ports,
            "julia_root": str(self.julia_root),
        }

    def select(self, agent_id: str | None, engine_id: str | None) -> None:
        defaults = default_selected_ids()
        self.agent_id = (agent_id or "").strip() or defaults["agent_id"]
        self.engine_id = (engine_id or "").strip() or defaults["engine_id"]

    def apply_and_start(self, agent_id: str | None = None, engine_id: str | None = None) -> Dict[str, Any]:
        self.select(agent_id, engine_id)
        found = discover_stack(self.julia_root)
        agent = pick_manifest(found["agents"], self.agent_id)
        engine = pick_manifest(found["engines"], self.engine_id)
        ports = resolve_ports(agent, engine)
        if os.environ.get("FORGE_TEST_AGENT_URL"):
            self.agent_base = os.environ["FORGE_TEST_AGENT_URL"].strip().rstrip("/")
            return self.snapshot()

        if engine is not None or (agent or {}).get("needs_engine"):
            self.engine_base = self._ensure_process(
                engine,
                kind="engine",
                default_port=ports["engine_port"],
                health=ports["engine_health"],
            )
        self.agent_base = self._ensure_process(
            agent,
            kind="agent",
            default_port=ports["agent_port"],
            health=ports["agent_health"],
            extra_env={"FORGE_ENGINE_URL": self.engine_base} if self.engine_base else None,
        )
        if self.engine_base:
            self._bind_engine(self.agent_base, self.engine_base)
        return self.snapshot()

    def _ensure_process(
        self,
        manifest: Dict[str, Any] | None,
        *,
        kind: str,
        default_port: int,
        health: str,
        extra_env: Dict[str, str] | None = None,
    ) -> str:
        start = _start_block(manifest)
        port = int(start.get("default_port") or default_port)
        base = f"http://127.0.0.1:{port}"
        if probe_url(base, health).get("ok"):
            return base
        if not manifest or not start.get("command"):
            return base
        cwd_rel = str(start.get("cwd") or manifest.get("path") or ".")
        cwd = Path(cwd_rel)
        if not cwd.is_absolute():
            cwd = self.julia_root / cwd_rel
        command = _resolve_command([str(part) for part in start["command"]])
        env = os.environ.copy()
        port_env = str(start.get("port_env") or "")
        if port_env:
            env[port_env] = str(port)
        if extra_env:
            env.update(extra_env)
        self._procs = [p for p in self._procs if p.poll() is None]  # drop exited children
        proc = subprocess.Popen(  # noqa: S603 — manifest-defined start
            command,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._procs.append(proc)
        deadline = time.time() + 20
        while time.time() < deadline:
            if probe_url(base, health, timeout=0.6).get("ok"):
                return base
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        return base

    def _bind_engine(self, agent_base: str, engine_base: str) -> None:
        url = agent_base.rstrip("/") + "/v1/engine/bind"
        raw = json.dumps({"engine_url": engine_base}).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=raw,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                response.read()
        except (urllib.error.URLError, TimeoutError, OSError):
            return

    def stop(self) -> None:
        for proc in self._procs:
            if proc.poll() is None:
                proc.terminate()
        for proc in self._procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self._procs.clear()
