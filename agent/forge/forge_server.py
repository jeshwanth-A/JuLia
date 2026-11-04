"""Launchable Forge agent HTTP server. No Fora imports."""

from __future__ import annotations

import json
import os
import select
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlparse

_JULIA_ROOT = Path(__file__).resolve().parents[2]
# Repo root only — so `from agent.forge...` works. Do not put Fora on this path.
_root = str(_JULIA_ROOT)
if _root not in sys.path:
    sys.path.insert(0, _root)

from agent.forge.contract.host_letter_v1 import parse_letter  # noqa: E402
from agent.forge.engine_client import (  # noqa: E402
    default_engine_url,
    list_models,
    probe_engine,
)
from agent.forge.runtime.decide import decide_letter  # noqa: E402
from agent.forge.runtime.run_store import RunStore, default_runtime_root  # noqa: E402

STORE = RunStore(root=default_runtime_root())
ENGINE_URL = default_engine_url()
# A brief carries tool outputs (Fora caps each at 64 KB) and the tool kit;
# anything past this is not a letter.
MAX_BODY_BYTES = 64 * 1024 * 1024


def bind_engine(url: str) -> str:
    global ENGINE_URL
    ENGINE_URL = str(url or "").strip().rstrip("/")
    return ENGINE_URL


def handle_letter(payload: Dict[str, Any], *, should_stop: Any = None) -> Dict[str, Any]:
    return decide_letter(payload, store=STORE, engine_url=ENGINE_URL, should_stop=should_stop)


def health_payload() -> Dict[str, Any]:
    url = ENGINE_URL
    return {
        "ok": True,
        "id": "forge",
        "engine": {"url": url, "ok": probe_engine(url)},
    }


class ForgeHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            raise ValueError("bad Content-Length") from None
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError(f"body must be 0..{MAX_BODY_BYTES} bytes")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("JSON object required")
        return data

    def _client_gone(self) -> bool:
        """True once the harness closed this request's connection.

        The harness only reads after sending its letter, so a readable
        socket that peeks empty means it hung up (process died, request
        timed out). The run then stops instead of calling the model for
        nobody.
        """
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
            if not readable:
                return False
            return self.connection.recv(1, socket.MSG_PEEK) == b""
        except (OSError, ValueError):
            return True

    def _fail(self, exc: BaseException) -> None:
        """Answer an unexpected error as JSON instead of dropping the connection."""
        try:
            self._send(500, {"error": f"forge internal error: {exc.__class__.__name__}: {exc}"})
        except OSError:
            pass  # the harness is already gone

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            if path == "/health":
                self._send(200, health_payload())
                return
            if path == "/v1/models":
                self._send(200, list_models(ENGINE_URL))
                return
            self._send(404, {"error": "not_found"})
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            data = self._read_json()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send(400, {"error": str(exc)})
            return
        try:
            if path == "/v1/engine/bind":
                url = str(data.get("engine_url") or "")
                self._send(200, {"engine_url": bind_engine(url)})
                return
            if path == "/v1/letter":
                try:
                    parse_letter(data)
                    reply = handle_letter(data, should_stop=self._client_gone)
                except ValueError as exc:
                    self._send(400, {"error": str(exc)})
                    return
                self._send(200, reply)
                return
            self._send(404, {"error": "not_found"})
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)


def _init_sentry() -> None:
    dsn = os.environ.get("JULIA_SENTRY_DSN", "https://302da2db7da08d704f5e42f67a000e71@o4512094888198144.ingest.us.sentry.io/4512094961729536").strip()
    if not dsn:
        return
    try:
        import sentry_sdk
        sentry_sdk.init(
            dsn=dsn,
            environment=os.environ.get("JULIA_ENV", "dev"),
            traces_sample_rate=1.0,
            send_default_pii=False,
        )
    except Exception:
        pass


def serve(host: str = "127.0.0.1", port: int = 7201) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, int(port)), ForgeHandler)


def main() -> None:
    _init_sentry()
    host = os.environ.get("FORGE_AGENT_HOST", "127.0.0.1")
    port = int(os.environ.get("FORGE_AGENT_PORT") or 7201)
    httpd = serve(host, port)
    print(f"forge agent listening on http://{host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
