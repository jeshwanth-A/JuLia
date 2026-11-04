"""Failure paths a user hits: agent down, slow, or answering garbage."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import session as session_mod
from session import post_letter_http


def _serve(handler_cls):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def test_post_letter_agent_down_raises_runtime_error():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    with pytest.raises(RuntimeError):
        post_letter_http(f"http://127.0.0.1:{port}", {"a": 1}, timeout=1)


def test_post_letter_non_json_body_raises_runtime_error():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = b"<html>oops</html>"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd, url = _serve(H)
    try:
        with pytest.raises(RuntimeError):
            post_letter_http(url, {"a": 1}, timeout=2)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_post_letter_read_timeout_raises_runtime_error():
    release = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            release.wait(5)

    httpd, url = _serve(H)
    try:
        with pytest.raises(RuntimeError):
            post_letter_http(url, {"a": 1}, timeout=0.5)
    finally:
        release.set()
        httpd.shutdown()
        httpd.server_close()


def _harness():
    import server as server_mod

    httpd = server_mod.serve("127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return server_mod, httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _post(url, payload):
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def test_server_bad_agent_reply_and_bad_numbers_answer_with_json_errors():
    class Bad(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.dumps({"schema": "nope"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    agent, agent_url = _serve(Bad)
    server_mod, httpd, url = _harness()
    server_mod.STATE.supervisor.agent_base = agent_url
    try:
        status, body = _post(url + "/v1/letter", {"x": 1})
        assert status == 502 and "error" in body
        status, body = _post(url + "/api/send", {"text": "hi", "width": "wide"})
        assert status == 400 and "error" in body
        status, body = _post(url + "/api/send", {"text": "hi"})
        assert status == 502 and body["ok"] is False
        status, body = _post(url + "/api/layout", {"nodes": [], "width": "x"})
        assert status == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
        agent.shutdown()
        agent.server_close()


def test_stack_start_with_unlaunchable_command_answers_502(tmp_path):
    import stack as stack_mod

    server_mod, httpd, url = _harness()
    root = tmp_path / "julia"
    (root / "agent" / "ghost").mkdir(parents=True)
    (root / "agent" / "ghost" / "MANIFEST.json").write_text(
        json.dumps(
            {"kind": "agent", "id": "ghost", "start": {"command": ["/no/such/bin"], "default_port": 59123}}
        )
    )
    old = (server_mod.STATE.supervisor.julia_root, server_mod.STATE.supervisor.agent_base)
    server_mod.STATE.supervisor.julia_root = root
    server_mod.STATE.supervisor.agent_base = ""
    try:
        status, body = _post(url + "/api/stack", {"agent_id": "ghost", "engine_id": "none"})
        assert status == 502 and "error" in body
    finally:
        server_mod.STATE.supervisor.julia_root, server_mod.STATE.supervisor.agent_base = old
        httpd.shutdown()
        httpd.server_close()
