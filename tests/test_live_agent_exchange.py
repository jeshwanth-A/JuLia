"""Harness letter over HTTP to a live Forge process (no engine).

JuLia-level wire test. Fora does not import Forge's letter codec.
"""

from __future__ import annotations

import json
from http.server import ThreadingHTTPServer
from threading import Thread

import agent.forge.forge_server as forge_server
from agent.forge.forge_server import ForgeHandler
from agent.forge.runtime.run_store import RunStore
from harness.fora.host_adapter import exchange
from harness.fora.host_letter import make_brief, parse_letter


def test_exchange_with_live_forge_server():
    forge_server.STORE = RunStore()
    forge_server.ENGINE_URL = ""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ForgeHandler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    url = f"http://{host}:{port}"
    try:
        brief = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u"},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        )
        ask = exchange(
            agent_url=url,
            brief=brief,
            run_tool=lambda *_a, **_k: "should-not-run",
        )
        parsed = parse_letter(ask)
        assert parsed["runtime_id"].startswith("rt_")
        kinds = {item["kind"] for item in parsed["asks"]}
        assert kinds & {"done", "public_text"}
        assert json.dumps(parsed)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_exchange_passes_project_instructions_and_creator_block_wire():
    forge_server.STORE = RunStore()
    forge_server.ENGINE_URL = ""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), ForgeHandler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    url = f"http://{host}:{port}"
    try:
        brief = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=None,
            who={"user_id": "u", "project_id": "p"},
            underway={"process": "chat_turn", "mode": "god"},
            world={
                "user_text": "hi fora",
                "project_title": "JuLia",
                "workspace_path": "/mnt/data/JuLia",
                "creator_name": "Jashu",
                "creator_note": "The project instructions identify Jashu as the creator.",
                "creator_block": "CREATOR_HOME_BLOCK:\nThis is the JuLia creator-home project.",
                "project_instructions": "CREATOR_HOME=1\nLOCKED_HOME=1\n# JuLia instructions",
            },
            latest={"kind": "user_said", "body": {"text": "hi fora"}},
        )
        ask = exchange(
            agent_url=url,
            brief=brief,
            run_tool=lambda *_a, **_k: "should-not-run",
        )
        parsed = parse_letter(ask)
        rid = parsed["runtime_id"]
        run = forge_server.STORE.live(rid)
        assert run["project_title"] == "JuLia"
        assert run["workspace_path"] == "/mnt/data/JuLia"
        assert run["creator_name"] == "Jashu"
        assert run["creator_block"] == "CREATOR_HOME_BLOCK:\nThis is the JuLia creator-home project."
        assert run["project_instructions"] == "CREATOR_HOME=1\nLOCKED_HOME=1\n# JuLia instructions"
    finally:
        httpd.shutdown()
        httpd.server_close()

