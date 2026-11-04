"""Forge agent server tests — no Fora import."""

from __future__ import annotations

import importlib
import json
import sys
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen

import agent.forge.forge_server as forge_server
from agent.forge.contract.host_letter_v1 import make_brief, parse_letter
from agent.forge.runtime.decide import parse_tool_calls
from agent.forge.runtime.run_store import RunStore


def _fresh_server_module():
    forge_server.STORE = RunStore()
    forge_server.ENGINE_URL = ""
    return forge_server


def _start_server():
    mod = _fresh_server_module()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), mod.ForgeHandler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    return httpd, f"http://{host}:{port}"


def _post(url: str, path: str, payload: dict) -> dict:
    raw = json.dumps(payload).encode("utf-8")
    request = Request(
        url + path,
        data=raw,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def _brief(**kwargs):
    return make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=kwargs.get("runtime_id"),
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "single"},
        world={"user_text": kwargs.get("text", "hi")},
        latest={"kind": "user_said", "body": {"text": kwargs.get("text", "hi")}},
    )


def test_letter_mints_runtime_and_does_not_need_fora():
    httpd, base = _start_server()
    try:
        ask = parse_letter(_post(base, "/v1/letter", _brief()))
        assert ask["runtime_id"].startswith("rt_")
        kinds = {a["kind"] for a in ask["asks"]}
        assert kinds & {"done", "public_text", "run_tool", "blocked", "ask_human"}
        ids = {node["id"] for node in (ask.get("runtime") or {}).get("nodes") or []}
        assert ids == {"U0", "n0"}
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_second_brief_same_runtime():
    httpd, base = _start_server()
    try:
        first = parse_letter(_post(base, "/v1/letter", _brief(text="one")))
        rid = first["runtime_id"]
        follow = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={},
            latest={
                "kind": "tool_finished",
                "body": {
                    "call_id": "c1",
                    "name": "read_file",
                    "ok": True,
                    "output": "file-ok",
                },
            },
        )
        second = parse_letter(_post(base, "/v1/letter", follow))
        assert second["runtime_id"] == rid
        assert second["public_text"] == "file-ok"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_unknown_runtime_tool_finished_blocks():
    httpd, base = _start_server()
    try:
        letter = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id="rt_missing",
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={},
            latest={
                "kind": "tool_finished",
                "body": {"call_id": "c1", "name": "read_file", "ok": True, "output": "x"},
            },
        )
        ask = parse_letter(_post(base, "/v1/letter", letter))
        assert ask["asks"][0]["kind"] == "blocked"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_parse_tool_calls_from_engine_text():
    text = 'TOOL_CALLS:\n[{"name": "read_file", "arguments": {"path": "a.py"}}]'
    calls = parse_tool_calls(text)
    assert calls[0]["name"] == "read_file"
    assert calls[0]["args"]["path"] == "a.py"


def test_parse_tool_calls_keeps_brackets_inside_file_content():
    text = (
        "TOOL_CALLS:\n"
        '[{"name":"write_file","arguments":{"path":"index.html",'
        '"content":"<div class=\\"x\\">Hi [kawaii]</div>"}}]'
    )
    calls = parse_tool_calls(text)
    assert calls[0]["name"] == "write_file"
    assert "[kawaii]" in calls[0]["args"]["content"]


def test_decide_god_seeds_tree_and_runs_activation():
    from agent.forge.runtime.decide import decide_letter

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=None,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "multi"},
        world={"user_text": "build a website"},
        latest={"kind": "user_said", "body": {"text": "build a website"}},
    )

    def fake_complete(**_kwargs):
        return {
            "text": """```activation
[{"op":"create","role":"parent","heading":"Frontend"},{"op":"up","text":"allocated"}]
```"""
        }

    ask = decide_letter(
        brief,
        store=RunStore(),
        engine_url="http://engine.test",
        complete_fn=fake_complete,
    )
    ids = {node["id"] for node in (ask.get("runtime") or {}).get("nodes") or []}
    assert {"U0", "n0", "n0.0"} <= ids
    assert "allocated" in (ask.get("public_text") or "")


def test_decide_emits_run_tool_from_engine_without_reading_files(tmp_path):
    from agent.forge.runtime.decide import decide_letter

    target = tmp_path / "a.py"
    target.write_text("secret", encoding="utf-8")

    def fake_complete(**_kwargs):
        return {
            "text": 'TOOL_CALLS: [{"name": "read_file", "arguments": {"path": "a.py"}}]'
        }

    ask = decide_letter(
        _brief(text="read a.py"),
        store=RunStore(),
        engine_url="http://engine.test",
        complete_fn=fake_complete,
    )
    kinds = [item["kind"] for item in ask["asks"]]
    assert "run_tool" in kinds
    assert ask["asks"][0]["name"] == "read_file"
    assert target.read_text(encoding="utf-8") == "secret"


def test_list_models_flattens_engine_provider_directory():
    from agent.forge.engine_client import flatten_provider_catalog, list_models

    catalog = {
        "all": [
            {
                "id": "zhipuai",
                "name": "Zhipu AI",
                "models": {
                    "glm-5": {
                        "id": "glm-5",
                        "providerID": "zhipuai",
                        "name": "GLM-5",
                        "variants": {"high": {"reasoningEffort": "high"}},
                    },
                    "glm-5.1": {"id": "glm-5.1", "providerID": "zhipuai", "name": "GLM-5.1"},
                },
            }
        ],
        "connected": ["zhipuai"],
        "default": {"zhipuai": "glm-5"},
    }
    flat = flatten_provider_catalog(catalog)
    ids = [row["id"] for row in flat]
    assert ids == ["zhipuai/glm-5", "zhipuai/glm-5.1"]
    assert flat[0]["name"] == "GLM-5"
    assert flat[0]["variants"]["high"]["reasoningEffort"] == "high"

    slash = flatten_provider_catalog(
        {
            "all": [
                {
                    "id": "openrouter",
                    "name": "OpenRouter",
                    "models": {
                        "stealth/ox-alpha": {
                            "id": "stealth/ox-alpha",
                            "providerID": "openrouter",
                            "name": "Ox Alpha",
                            "variants": {
                                "high": {"reasoning": {"enabled": True, "effort": "high"}}
                            },
                        }
                    },
                }
            ]
        }
    )
    assert slash[0]["id"] == "openrouter/stealth/ox-alpha"
    assert slash[0]["provider"] == "openrouter"

    from http.server import BaseHTTPRequestHandler

    class _Engine(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A003
            return

        def do_GET(self):  # noqa: N802
            body = json.dumps(catalog).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    engine_httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Engine)
    thread = Thread(target=engine_httpd.serve_forever, daemon=True)
    thread.start()
    host, port = engine_httpd.server_address[:2]
    try:
        payload = list_models(f"http://{host}:{port}")
        assert [row["id"] for row in payload["models"]] == ["zhipuai/glm-5", "zhipuai/glm-5.1"]
        assert payload["connected"] == ["zhipuai"]
        assert payload["all"][0]["id"] == "zhipuai"
        assert payload["error"] is None

        httpd, base = _start_server()
        forge_server.ENGINE_URL = f"http://{host}:{port}"
        try:
            with urlopen(base + "/v1/models", timeout=5) as response:
                live = json.loads(response.read().decode("utf-8"))
            assert live["models"][0]["id"] == "zhipuai/glm-5"
        finally:
            httpd.shutdown()
            httpd.server_close()
    finally:
        engine_httpd.shutdown()
        engine_httpd.server_close()


def test_module_does_not_import_fora():
    from pathlib import Path

    names = set(sys.modules)
    importlib.import_module("agent.forge.forge_server")
    leaked = [
        name
        for name in sys.modules
        if name.startswith("harness.fora") and name not in names
    ]
    assert leaked == []
    text = Path(__file__).with_name("forge_server.py").read_text(encoding="utf-8")
    assert "harness.fora" not in text
    assert "dev.backend" not in text


def test_snapshot_includes_mail():
    store = RunStore()
    store.create("rt_mail", mode="single")
    run = store.live("rt_mail")
    assert run is not None
    run["mail"] = [{"from": "n0", "to": "U0", "text": "hi"}]
    assert store.snapshot("rt_mail")["mail"][0]["text"] == "hi"


def test_human_answered_without_engine_is_done():
    httpd, base = _start_server()
    try:
        first = parse_letter(_post(base, "/v1/letter", _brief(text="one")))
        rid = first["runtime_id"]
        follow = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={"user_id": "u", "project_id": "p", "session_id": "s"},
            underway={"process": "chat_turn", "mode": "single"},
            world={},
            latest={"kind": "human_answered", "body": {"text": "ok", "irb_id": "irb.a"}},
        )
        second = parse_letter(_post(base, "/v1/letter", follow))
        assert second["runtime_id"] == rid
        assert any(item.get("kind") == "done" for item in second["asks"])
        mail = (second.get("runtime") or {}).get("mail") or []
        assert any(item.get("from") == "U0" and "ok" in str(item.get("text")) for item in mail)
    finally:
        httpd.shutdown()
        httpd.server_close()


# --- fix sweep 2026-11-04: errors answer as JSON; a vanished harness stops the run ---


def test_unexpected_error_is_a_json_500_not_a_dropped_connection(monkeypatch):
    from urllib.error import HTTPError

    httpd, base = _start_server()

    def boom(_payload, **_kw):
        raise KeyError("nodes")

    monkeypatch.setattr(forge_server, "handle_letter", boom)
    try:
        _post(base, "/v1/letter", _brief())
    except HTTPError as exc:
        assert exc.code == 500
        body = json.loads(exc.read().decode("utf-8"))
        assert "KeyError" in body["error"]
    else:
        raise AssertionError("expected HTTP 500")
    finally:
        httpd.shutdown()


def test_negative_content_length_is_refused_not_a_hang():
    import socket

    httpd, base = _start_server()
    host, port = httpd.server_address[:2]
    try:
        with socket.create_connection((host, port), timeout=3) as sock:
            sock.sendall(b"POST /v1/letter HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n")
            head = sock.recv(64)
        assert b" 400 " in head
    finally:
        httpd.shutdown()


def test_harness_hangup_stops_the_run_and_engine_retries():
    """The harness closed its request mid-run (Fora died / timed out): Forge
    used to keep calling the model, retry after retry, for nobody."""
    import socket
    import time as _time
    from http.server import BaseHTTPRequestHandler

    calls: list = []

    class _Engine(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            calls.append(_time.time())
            _time.sleep(0.5)
            body = json.dumps({"message": "CLIProxy (cp) returned an empty response."}).encode()
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    engine = ThreadingHTTPServer(("127.0.0.1", 0), _Engine)
    Thread(target=engine.serve_forever, daemon=True).start()
    httpd, _base = _start_server()
    forge_server.ENGINE_URL = "http://%s:%s" % engine.server_address[:2]
    host, port = httpd.server_address[:2]
    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=None,
        who={},
        underway={"process": "chat_turn", "mode": "single"},
        world={"user_text": "go", "model_token": "cp/gemini-3-flash", "dont_stop": True},
        latest={"kind": "user_said", "body": {"text": "go"}},
    )
    raw = json.dumps(brief).encode("utf-8")
    try:
        sock = socket.create_connection((host, port), timeout=3)
        sock.sendall(
            b"POST /v1/letter HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
            + b"Content-Length: %d\r\n\r\n" % len(raw)
            + raw
        )
        _time.sleep(0.3)
        sock.close()  # the harness hangs up while the model call is out
        _time.sleep(4.0)
        assert len(calls) == 1, f"engine called {len(calls)} times after the harness left"
        runs = list(forge_server.STORE._runs.values())
        assert runs and runs[0].get("abort_requested")
    finally:
        httpd.shutdown()
        engine.shutdown()
