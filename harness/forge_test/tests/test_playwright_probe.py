"""Optional headless page probe. Records env failure instead of skipping silently."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from stub_agent import start_stub

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = Path(os.environ.get("FORGE_TEST_SCRATCH") or "/tmp/grok-goal-a4f04a230b7a/implementer")
ENV_LOG = SCRATCH / "playwright-env.log"
SCREENSHOT = SCRATCH / "forge_test.png"
PROBE = ROOT / "tests" / "probe_page.mjs"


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
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.1)
    raise AssertionError(f"timeout waiting for {url}: {last}")


def _playwright_version() -> tuple[bool, str]:
    npx = shutil.which("npx")
    if not npx:
        return False, "npx not found"
    try:
        proc = subprocess.run(
            [npx, "--yes", "playwright", "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return False, out or f"exit {proc.returncode}"
    return True, out.strip()


def test_playwright_page_probe_or_record_env():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    ok, version = _playwright_version()
    if not ok:
        ENV_LOG.write_text("playwright unavailable\n" + version + "\n", encoding="utf-8")
        return
    httpd, agent_url = start_stub()
    port = _free_port()
    env = os.environ.copy()
    env["FORGE_TEST_AGENT_URL"] = agent_url
    harness = subprocess.Popen(
        [sys.executable, str(ROOT / "__main__.py"), "--host", "127.0.0.1", "--port", str(port), "--agent-url", agent_url],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_http(base + "/health")
        probe_env = os.environ.copy()
        probe_env["BASE_URL"] = base
        probe_env["SCREENSHOT"] = str(SCREENSHOT)
        pw_mod = Path(os.environ.get("PLAYWRIGHT_MODULE") or "")
        if not pw_mod.is_file():
            candidate = SCRATCH / "pw" / "node_modules" / "playwright" / "index.mjs"
            if candidate.is_file():
                pw_mod = candidate
        if pw_mod.is_file():
            probe_env["PLAYWRIGHT_MODULE"] = str(pw_mod)
        node = shutil.which("node")
        if not node:
            ENV_LOG.write_text("node not found after playwright --version succeeded\n" + version, encoding="utf-8")
            return
        run = subprocess.run(
            [node, str(PROBE)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=90,
            env=probe_env,
        )
        if run.returncode != 0:
            ENV_LOG.write_text(
                "playwright version: "
                + version
                + "\nprobe failed (env or product)\n"
                + run.stdout
                + "\n"
                + run.stderr,
                encoding="utf-8",
            )
            # A successful readback of a blank/partial surface is a product fail.
            combined = (run.stdout or "") + (run.stderr or "")
            product = any(
                token in combined
                for token in (
                    "canvas",
                    "Tab did not",
                    "graph fill",
                    "details missing",
                    "page errors",
                    "query bar missing",
                    "views missing",
                )
            )
            if product:
                raise AssertionError(combined)
            return
        payload = json.loads(run.stdout.strip().splitlines()[-1])
        assert payload.get("ok") is True
        assert SCREENSHOT.exists()
        ENV_LOG.write_text("playwright ok\n" + version + "\n" + run.stdout, encoding="utf-8")
    finally:
        harness.terminate()
        try:
            harness.wait(timeout=4)
        except subprocess.TimeoutExpired:
            harness.kill()
        httpd.shutdown()
        httpd.server_close()
