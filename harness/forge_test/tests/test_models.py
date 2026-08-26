"""Harness /v1/models is a flat list. Never the engine {all: providers} blob."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from session import flatten_model_catalog, get_models_http
from stub_agent import start_stub

from test_launch import _boot, _request


def test_flatten_engine_directory_and_flat_agent_list():
    catalog = {
        "models": {
            "all": [
                {
                    "id": "zhipuai",
                    "models": {
                        "glm-5": {"id": "glm-5", "providerID": "zhipuai", "name": "GLM-5"},
                    },
                }
            ]
        }
    }
    rows = flatten_model_catalog(catalog)
    assert rows[0]["id"] == "zhipuai/glm-5"
    assert rows[0]["name"] == "GLM-5"
    already = flatten_model_catalog({"models": [{"id": "stub/echo", "name": "Echo"}]})
    assert already == [{"id": "stub/echo", "name": "Echo", "provider": ""}]


def test_harness_get_v1_models_is_a_list(tmp_path):
    httpd, agent_url = start_stub()
    try:
        proc, base = _boot(agent_url, tmp_path / "models-boot.log")
        try:
            status, body = _request("GET", base + "/v1/models")
            assert status == 200, body
            assert isinstance(body.get("models"), list)
            assert body["models"][0]["id"] == "stub/echo"
        finally:
            proc.terminate()
            proc.wait(timeout=4)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_get_models_http_flattens_nested_agent_payload():
    catalog = {
        "all": [
            {
                "id": "zhipuai",
                "models": {"glm-5": {"id": "glm-5", "providerID": "zhipuai", "name": "GLM-5"}},
            }
        ],
        "connected": ["zhipuai"],
    }

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A003
            return

        def do_GET(self):  # noqa: N802
            body = json.dumps({"models": catalog}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    try:
        payload = get_models_http(f"http://{host}:{port}")
        assert [row["id"] for row in payload["models"]] == ["zhipuai/glm-5"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_get_models_http_prefers_connected_providers():
    payload = {
        "all": [
            {
                "id": "zhipuai",
                "models": {"glm-5": {"id": "glm-5", "providerID": "zhipuai", "name": "GLM-5"}},
            },
            {
                "id": "openai",
                "models": {"gpt-5": {"id": "gpt-5", "providerID": "openai", "name": "GPT-5"}},
            },
        ],
        "connected": ["openai"],
    }

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A003
            return

        def do_GET(self):  # noqa: N802
            body = json.dumps({"models": payload, "connected": ["openai"]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    try:
        got = get_models_http(f"http://{host}:{port}")
        assert [row["id"] for row in got["models"]] == ["openai/gpt-5"]
    finally:
        httpd.shutdown()
        httpd.server_close()
