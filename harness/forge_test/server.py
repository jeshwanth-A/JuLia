"""Local harness HTTP: static page + stack + send proxy to the selected agent."""

from __future__ import annotations

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, urlparse

from graph import hit_test, layout_graph, node_detail
from session import ChatSession, get_models_http, post_letter_http
from stack import HARNESS_ID, StackSupervisor, default_selected_ids
from views import toggle_view

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DEFAULT_PORT = int(os.environ.get("FORGE_TEST_PORT") or 7300)


class HarnessState:
    def __init__(self) -> None:
        self.supervisor = StackSupervisor()
        if os.environ.get("FORGE_TEST_AGENT_URL"):
            self.supervisor.agent_base = os.environ["FORGE_TEST_AGENT_URL"].rstrip("/")
        self.session = ChatSession(agent_id=self.supervisor.agent_id, harness_id=HARNESS_ID)

    def reset_session(self) -> None:
        self.session = ChatSession(agent_id=self.supervisor.agent_id, harness_id=HARNESS_ID)


STATE = HarnessState()


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload).encode("utf-8")


class HarnessHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(STATIC), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        line = "%s - %s" % (self.address_string(), format % args)
        print(line, flush=True)

    def _send_json(self, status: int, payload: Any) -> None:
        body = _json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length < 0 or length > 1_000_000:
            raise ValueError("bad content length")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("JSON object required")
        return data

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/index.html"}:
            return super().do_GET() if path == "/index.html" else self._serve_index()
        if path == "/health":
            self._send_json(200, {"ok": True, "id": HARNESS_ID, "agent": STATE.supervisor.agent_base})
            return
        if path == "/api/stack":
            self._send_json(200, STATE.supervisor.snapshot())
            return
        if path == "/api/session":
            self._send_json(200, STATE.session.snapshot())
            return
        if path == "/api/send":
            query = parse_qs(parsed.query)
            text = (query.get("text") or [""])[0]
            self._handle_send({"text": text})
            return
        if path == "/v1/models":
            try:
                self._send_json(200, get_models_http(STATE.supervisor.agent_base))
            except RuntimeError as exc:
                self._send_json(502, {"error": str(exc)})
            return
        if path.startswith("/static/"):
            self.path = path[len("/static") :]
            return super().do_GET()
        return super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            data = self._read_json()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": str(exc)})
            return
        if path == "/api/stack":
            try:
                snap = STATE.supervisor.apply_and_start(
                    data.get("agent_id"),
                    data.get("engine_id"),
                )
            except (OSError, ValueError, TypeError) as exc:
                # bad manifest or a start command that will not launch
                self._send_json(502, {"error": f"stack start failed: {exc}"})
                return
            STATE.session.agent_id = STATE.supervisor.agent_id
            self._send_json(200, snap)
            return
        if path == "/api/stack/stop":
            STATE.supervisor.stop()
            self._send_json(200, STATE.supervisor.snapshot())
            return
        if path == "/api/session/reset":
            STATE.reset_session()
            self._send_json(200, STATE.session.snapshot())
            return
        if path == "/api/send":
            self._handle_send(data)
            return
        if path == "/api/layout":
            nodes = data.get("nodes") or []
            try:
                width = int(data.get("width") or 960)
                height = int(data.get("height") or 640)
            except (TypeError, ValueError):
                self._send_json(400, {"error": "width and height must be integers"})
                return
            if not isinstance(nodes, list):
                self._send_json(400, {"error": "nodes must be a list"})
                return
            self._send_json(200, layout_graph(nodes, width=width, height=height))
            return
        if path == "/api/hit":
            layout = data.get("layout") or STATE.session.last_layout or {}
            try:
                px, py = float(data.get("x") or 0), float(data.get("y") or 0)
            except (TypeError, ValueError):
                self._send_json(400, {"error": "x and y must be numbers"})
                return
            node = hit_test(layout, px, py)
            self._send_json(200, {"node": node_detail(node) if node else None})
            return
        if path == "/api/view/toggle":
            STATE.session.view = toggle_view(STATE.session.view)
            self._send_json(200, {"view": STATE.session.view})
            return
        if path == "/v1/letter":
            try:
                ask = post_letter_http(STATE.supervisor.agent_base, data)
                remembered = STATE.session.remember_ask(ask)
                self._send_json(
                    200,
                    {
                        "ask": ask,
                        "applied": remembered["applied"],
                        "layout": remembered["layout"],
                    },
                )
            except (RuntimeError, ValueError) as exc:
                self._send_json(502, {"error": str(exc)})
            return
        self._send_json(404, {"error": "not_found"})

    def _handle_send(self, data: Dict[str, Any]) -> None:
        text = str(data.get("text") or "").strip()
        if not text:
            self._send_json(400, {"error": "text required"})
            return
        model_token = str(data.get("model_token") or "")
        mode = str(data.get("mode") or "")
        thinking = str(data.get("thinking") or "")
        try:
            pane_w = int(data.get("width") or 960)
            pane_h = int(data.get("height") or 640)
        except (TypeError, ValueError):
            self._send_json(400, {"error": "width and height must be integers"})
            return
        if data.get("agent_id"):
            STATE.session.agent_id = str(data["agent_id"])
        try:
            result = STATE.session.send(
                text,
                lambda brief: post_letter_http(STATE.supervisor.agent_base, brief),
                model_token=model_token,
                mode=mode,
                thinking=thinking,
            )
            result["layout"] = layout_graph(
                result["applied"]["nodes"], width=pane_w, height=pane_h
            )
            STATE.session.last_layout = result["layout"]
            result["session"] = STATE.session.snapshot()
            result["ok"] = True
            self._send_json(200, result)
        except (RuntimeError, ValueError) as exc:
            self._send_json(502, {"ok": False, "error": str(exc)})

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _serve_index(self) -> None:
        path = STATIC / "index.html"
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, int(port)), HarnessHandler)


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Forge test harness — letter-only chat")
    parser.add_argument("--host", default=os.environ.get("FORGE_TEST_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--agent-url", default=os.environ.get("FORGE_TEST_AGENT_URL", ""))
    parser.add_argument("--julia-root", default=os.environ.get("JULIA_ROOT", ""))
    args = parser.parse_args(argv)
    if args.agent_url:
        os.environ["FORGE_TEST_AGENT_URL"] = args.agent_url.rstrip("/")
        STATE.supervisor.agent_base = args.agent_url.rstrip("/")
    if args.julia_root:
        from pathlib import Path as _Path

        STATE.supervisor.julia_root = _Path(args.julia_root)
    if not STATE.supervisor.agent_base:
        snap = STATE.supervisor.snapshot()
        STATE.supervisor.agent_base = snap["urls"]["agent"]
    httpd = serve(args.host, args.port)
    bound_host, bound_port = httpd.server_address[:2]
    print(f"forge_test listening on http://{bound_host}:{bound_port}", flush=True)
    print(f"agent {STATE.supervisor.agent_base}  defaults {default_selected_ids()}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        STATE.supervisor.stop()
        httpd.server_close()


if __name__ == "__main__":
    main()
