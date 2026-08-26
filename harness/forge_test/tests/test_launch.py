"""Dual independent boots of the real harness entry against the stub agent."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from stub_agent import STUB_MARKER, start_stub

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "__main__.py"
SCRATCH = Path(os.environ.get("FORGE_TEST_SCRATCH") or "/tmp/grok-goal-a4f04a230b7a/implementer")
USER_TEXT = "visualise this run"


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def _wait_http(url: str, timeout: float = 8.0) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if 200 <= response.status < 300:
                    return
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(0.1)
    raise AssertionError(f"timeout waiting for {url}: {last}")


def _request(method: str, url: str, payload: dict | None = None) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = json.loads(response.read().decode("utf-8") or "{}")
            return int(response.status), body
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw or "{}")
        except json.JSONDecodeError:
            parsed = {"error": raw}
        return int(exc.code), parsed


def _boot(agent_url: str, log_path: Path) -> tuple[subprocess.Popen, str]:
    port = _free_port()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path.open("w", encoding="utf-8")
    env = os.environ.copy()
    env["FORGE_TEST_AGENT_URL"] = agent_url
    proc = subprocess.Popen(
        [
            sys.executable,
            str(ENTRY),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--agent-url",
            agent_url,
        ],
        cwd=str(ROOT),
        stdout=log,
        stderr=subprocess.STDOUT,
        env=env,
        text=True,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_http(base + "/health")
    except Exception:
        log.close()
        proc.terminate()
        raise
    return proc, base


def _drive(base: str) -> dict:
    status, posted = _request("POST", base + "/api/send", {"text": USER_TEXT})
    assert status == 200, posted
    assert posted.get("ok") is True
    blob = json.dumps(posted)
    assert STUB_MARKER in blob
    applied = posted.get("applied") or {}
    nodes = applied.get("nodes") or (posted.get("layout") or {}).get("nodes") or []
    ids = {node.get("id") for node in nodes}
    assert "stub_god" in ids
    assert "stub_child" in ids
    get_status, gotten = _request("GET", base + "/api/send?text=" + USER_TEXT.replace(" ", "+"))
    assert get_status == 200, gotten
    assert STUB_MARKER in json.dumps(gotten)
    return posted


def test_dual_independent_harness_launches_against_stub():
    httpd, agent_url = start_stub()
    logs = [SCRATCH / "launch-1.log", SCRATCH / "launch-2.log"]
    boots: list[subprocess.Popen] = []
    try:
        for log_path in logs:
            proc, base = _boot(agent_url, log_path)
            boots.append(proc)
            _drive(base)
            health_status, health = _request("GET", base + "/health")
            assert health_status == 200
            assert health.get("ok") is True
    finally:
        for proc in boots:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
        httpd.shutdown()
        httpd.server_close()
        for log_path in logs:
            if log_path.exists():
                extra = log_path.read_text(encoding="utf-8")
                log_path.write_text(extra + "\n# dual-launch drive completed\n", encoding="utf-8")
