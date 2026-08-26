"""Contract-compatible stub agent for harness tests. Not live JuLia Forge."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any, Dict
from urllib.parse import urlparse
from uuid import uuid4

STUB_MARKER = "FORGE_TEST_STUB_OK"
STUB_NODES = [
    {
        "id": "stub_god",
        "role": "god",
        "status": "running",
        "heading": "Stub god",
        "summary": "owns the stub run",
        "charter": "mint runtime and finish",
        "artifacts": [],
    },
    {
        "id": "stub_child",
        "role": "child",
        "status": "done",
        "heading": "Stub child",
        "summary": "writes the marker",
        "boss_id": "stub_god",
        "charter": "public_text + done",
    },
]


def mint_runtime_id() -> str:
    return f"rt_{uuid4().hex}"


def handle_letter(payload: Dict[str, Any], store: Dict[str, Any]) -> Dict[str, Any]:
    runtime_id = payload.get("runtime_id")
    if runtime_id is not None:
        runtime_id = str(runtime_id).strip() or None
    if not runtime_id:
        runtime_id = mint_runtime_id()
        store[runtime_id] = {"nodes": list(STUB_NODES)}
    latest = payload.get("latest") or {}
    text = ""
    if isinstance(latest, dict):
        body = latest.get("body") or {}
        if isinstance(body, dict):
            text = str(body.get("text") or "")
    public = f"{STUB_MARKER} :: {text}".strip()
    return {
        "schema": "host_letter_v1",
        "direction": "ask",
        "from": {"kind": "agent", "id": "forge"},
        "to": {"kind": "harness", "id": "forge_test"},
        "runtime_id": runtime_id,
        "runtime": {
            "status": "done",
            "mode": "god",
            "nodes": list(STUB_NODES),
        },
        "asks": [
            {"kind": "public_text", "text": public},
            {"kind": "done"},
        ],
        "public_text": public,
        "error": None,
    }


class _Handler(BaseHTTPRequestHandler):
    store: Dict[str, Any] = {}

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            self._send(200, {"ok": True, "id": "forge", "engine": {"url": "", "ok": False}})
            return
        if path == "/v1/models":
            self._send(200, {"models": [{"id": "stub/echo"}]})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "invalid json"})
            return
        if path == "/v1/engine/bind":
            self._send(200, {"engine_url": str((data or {}).get("engine_url") or "")})
            return
        if path == "/v1/letter":
            if not isinstance(data, dict):
                self._send(400, {"error": "object required"})
                return
            self._send(200, handle_letter(data, self.store))
            return
        self._send(404, {"error": "not_found"})


def serve(host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    _Handler.store = {}
    return ThreadingHTTPServer((host, int(port)), _Handler)


def start_stub(host: str = "127.0.0.1", port: int = 0):
    httpd = serve(host, port)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    bound_host, bound_port = httpd.server_address[:2]
    return httpd, f"http://{bound_host}:{bound_port}"


def main() -> None:
    import os

    host = os.environ.get("FORGE_TEST_STUB_HOST", "127.0.0.1")
    port = int(os.environ.get("FORGE_TEST_STUB_PORT") or 0)
    httpd = serve(host, port)
    bound_host, bound_port = httpd.server_address[:2]
    print(f"stub agent listening on http://{bound_host}:{bound_port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
