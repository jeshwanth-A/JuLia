"""Quick live WS probe for agent generation."""
from __future__ import annotations

import asyncio
import json
import sys
from urllib.request import urlopen

print("health", urlopen("http://127.0.0.1:8000/health", timeout=5).read().decode()[:200])

try:
    import websockets
except Exception as exc:  # pragma: no cover
    print("websockets missing:", exc)
    sys.exit(1)


async def main() -> None:
    uri = "ws://127.0.0.1:8000/ws/agent?protocol=1.1&dev_bypass=1"
    async with websockets.connect(uri, open_timeout=10) as ws:
        await ws.send(json.dumps({"type": "ping", "timestamp": "t1"}))
        print("pong", await asyncio.wait_for(ws.recv(), timeout=5))
        req = {
            "type": "query",
            "request_id": "agent-request-test-1",
            "text": "Hi ba",
            "project_id": "63d60f63-a1e1-4998-bb0e-324ab8a921a1",
            "session_id": "session-test-hi",
            "context": {
                "user_id": "dev-local-user",
                "project_id": "63d60f63-a1e1-4998-bb0e-324ab8a921a1",
                "session_id": "session-test-hi",
                "taskation_mode": "child",
                "selected_model_token": "openai/gpt-4o-mini",
                "session_overrides": {
                    "taskation_mode": "child",
                    "selected_model_token": "openai/gpt-4o-mini",
                },
            },
        }
        await ws.send(json.dumps(req))
        for i in range(30):
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=45)
            except Exception as ex:
                print("recv fail", i, type(ex).__name__, ex)
                break
            data = json.loads(msg)
            t = data.get("type")
            if t == "response":
                out = data.get("output") or {}
                print("RESPONSE status=", out.get("status"), "text=", str(out.get("public_text") or out.get("response") or "")[:400])
                break
            if t == "error":
                print("ERROR", data.get("message"))
                break
            print("event", t, str(data)[:240])


asyncio.run(main())
