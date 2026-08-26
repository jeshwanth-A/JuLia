"""Apply & start wraps engine URL onto a spawned agent (temp tree, not JuLia)."""

from __future__ import annotations

import json
import os
import socket
import time
import urllib.request
from pathlib import Path

from stack import StackSupervisor


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


AGENT_SCRIPT = r"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, sys

ENGINE = os.environ.get("FORGE_ENGINE_URL", "")
Path = __import__("pathlib").Path
Path(sys.argv[1]).write_text(ENGINE, encoding="utf-8")

class H(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return
    def _send(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == "/health":
            self._send({"ok": True, "id": "forge", "engine": {"url": ENGINE, "ok": True}})
            return
        self._send({"error": "not_found"})
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode() or "{}")
        if self.path == "/v1/engine/bind":
            global ENGINE
            ENGINE = str(data.get("engine_url") or "")
            Path(sys.argv[1]).write_text("bound:" + ENGINE, encoding="utf-8")
            self._send({"engine_url": ENGINE})
            return
        self._send({"error": "not_found"})

port = int(os.environ["FORGE_AGENT_PORT"])
ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
"""

ENGINE_SCRIPT = r"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os

class H(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return
    def do_GET(self):
        body = json.dumps({"ok": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

port = int(os.environ["JULIA_OPENCODE_PORT"])
ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
"""


def test_apply_and_start_starts_engine_then_agent_and_binds(tmp_path: Path):
    agent_port = _free_port()
    engine_port = _free_port()
    seen = tmp_path / "engine_url.txt"
    agent_py = tmp_path / "agent_srv.py"
    engine_py = tmp_path / "engine_srv.py"
    agent_py.write_text(AGENT_SCRIPT, encoding="utf-8")
    engine_py.write_text(ENGINE_SCRIPT, encoding="utf-8")
    agent_dir = tmp_path / "agent" / "forge"
    engine_dir = tmp_path / "engine" / "opencode"
    agent_dir.mkdir(parents=True)
    engine_dir.mkdir(parents=True)
    (agent_dir / "MANIFEST.json").write_text(
        json.dumps(
            {
                "id": "forge",
                "kind": "agent",
                "needs_engine": True,
                "start": {
                    "cwd": str(tmp_path),
                    "command": ["python", str(agent_py), str(seen)],
                    "port_env": "FORGE_AGENT_PORT",
                    "default_port": agent_port,
                    "health": "/health",
                },
            }
        ),
        encoding="utf-8",
    )
    (engine_dir / "MANIFEST.json").write_text(
        json.dumps(
            {
                "id": "opencode",
                "kind": "engine",
                "start": {
                    "cwd": str(tmp_path),
                    "command": ["python", str(engine_py)],
                    "port_env": "JULIA_OPENCODE_PORT",
                    "default_port": engine_port,
                    "health": "/",
                },
            }
        ),
        encoding="utf-8",
    )
    os.environ.pop("FORGE_TEST_AGENT_URL", None)
    os.environ.pop("FORGE_TEST_ENGINE_URL", None)
    supervisor = StackSupervisor(tmp_path)
    snap = supervisor.apply_and_start("forge", "opencode")
    try:
        assert snap["selected"]["agent_id"] == "forge"
        assert snap["selected"]["engine_id"] == "opencode"
        assert snap["statuses"]["engine"]["ok"] is True
        assert snap["statuses"]["agent"]["ok"] is True
        deadline = time.time() + 4
        text = ""
        while time.time() < deadline:
            if seen.exists():
                text = seen.read_text(encoding="utf-8")
                if "127.0.0.1" in text:
                    break
            time.sleep(0.05)
        assert str(engine_port) in text
        with urllib.request.urlopen(f"http://127.0.0.1:{agent_port}/health", timeout=2) as response:
            health = json.loads(response.read().decode())
        assert health["engine"]["url"].endswith(str(engine_port)) or "bound:" in text
    finally:
        supervisor.stop()
