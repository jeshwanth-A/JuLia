"""Stack select+start wrap tests."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from harness.fora.supervisor.discover import discover_stack
from harness.fora.supervisor.stack import (
    load_selection,
    persist_selection,
    resolve_launcher,
    start_stack,
)


def test_persist_and_load_selection(tmp_path: Path):
    persist_selection(tmp_path, agent_id="forge", engine_id="opencode")
    loaded = load_selection(tmp_path)
    assert loaded == {"agent_id": "forge", "engine_id": "opencode"}


def test_start_wraps_engine_url_onto_agent(tmp_path: Path, monkeypatch):
    # start_stack points this process at the agent it started (os.environ).
    # Register the keys so they are restored: the leaked FORA_AGENT_URL sent
    # every later AgentService.query test to a Forge that is not running.
    for key in ("FORGE_ENGINE_URL", "FORA_AGENT_URL", "FORA_INLINE_AGENT"):
        monkeypatch.setenv(key, "")
    root = Path(__file__).resolve().parents[3]
    calls: list[tuple] = []

    def runner(command, env, cwd):
        calls.append((list(command), dict(env), str(cwd)))

    result = start_stack(
        root,
        agent_id="forge",
        engine_id="opencode",
        state_dir=tmp_path,
        runner=runner,
    )
    assert result["selected"] == {"agent_id": "forge", "engine_id": "opencode"}
    assert result["engine_url"].endswith(":4096")
    assert result["agent_url"].endswith(":7201")
    assert load_selection(tmp_path)["agent_id"] == "forge"
    assert len(calls) == 2
    engine_call, agent_call = calls
    assert agent_call[1]["FORGE_ENGINE_URL"] == result["engine_url"]
    assert "FORGE_ENGINE_URL" not in engine_call[1]
    assert agent_call[0][0] == sys.executable
    assert agent_call[0][1:] == ["-m", "forge_server"]


def test_resolve_launcher_rewrites_bare_python():
    resolved = resolve_launcher(["python", "-m", "forge_server"])
    assert resolved[0] == sys.executable
    assert Path(resolved[0]).exists()
    assert resolved[1:] == ["-m", "forge_server"]


def test_manifest_agent_command_actually_spawns():
    """Drive the shipped manifest argv through resolve_launcher and Popen."""
    root = Path(__file__).resolve().parents[3]
    found = discover_stack(root)
    agent = next(item for item in found["agents"] if item["id"] == "forge")
    start = dict(agent.get("start") or {})
    command = resolve_launcher(list(start.get("command") or []))
    assert command[0] == sys.executable
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    env = dict(os.environ)
    env["FORGE_AGENT_PORT"] = str(port)
    env["FORGE_ENGINE_URL"] = ""
    cwd = str(root / str(start.get("cwd") or "agent/forge"))
    proc = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    health = None
    try:
        deadline = time.time() + 8
        while time.time() < deadline:
            if proc.poll() is not None:
                err = (proc.stderr.read() or b"").decode("utf-8", errors="replace")
                raise AssertionError(f"agent exited {proc.returncode}: {err}")
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=0.4
                ) as response:
                    health = json.loads(response.read().decode("utf-8"))
                    break
            except (OSError, TimeoutError, json.JSONDecodeError):
                time.sleep(0.1)
        assert health is not None, "spawned agent never answered /health"
        assert health.get("id") == "forge"
        assert health.get("ok") is True
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
