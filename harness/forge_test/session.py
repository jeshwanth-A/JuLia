"""Chat session: first brief has null runtime_id; later briefs echo rt_."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List
from uuid import uuid4

from graph import layout_graph
from letter import apply_ask, make_brief, parse_letter
from stack import DEFAULT_AGENT_ID, HARNESS_ID
from views import default_view_after_turn

PostLetter = Callable[[dict], dict]


class ChatSession:
    def __init__(self, *, agent_id: str = DEFAULT_AGENT_ID, harness_id: str = HARNESS_ID) -> None:
        self.agent_id = agent_id
        self.harness_id = harness_id
        self.runtime_id: str | None = None
        self.session_id = f"sess_{uuid4().hex[:12]}"
        self.messages: List[Dict[str, Any]] = []
        self.asks: List[Dict[str, Any]] = []
        self.nodes: List[Dict[str, Any]] = []
        self.mode = "god"
        self.activations: List[Dict[str, Any]] = []
        self.status = ""
        self.view = "response"
        self.last_ask: Dict[str, Any] | None = None
        self.last_applied: Dict[str, Any] | None = None
        self.last_layout: Dict[str, Any] | None = None

    def make_user_brief(
        self,
        text: str,
        *,
        model_token: str = "",
        thinking: str = "",
    ) -> dict:
        token = str(text or "").strip()
        effort = str(thinking or "").strip() or "high"
        model = str(model_token or "").strip() or "cp/gemini-3.7-flash-high"
        return make_brief(
            harness_id=self.harness_id,
            agent_id=self.agent_id,
            runtime_id=self.runtime_id,
            who={
                "user_id": "local-owner",
                "project_id": "forge_test",
                "session_id": self.session_id,
            },
            underway={"process": "chat_turn", "mode": self.mode or "god"},
            world={
                "user_text": token,
                "model_token": model,
                "thinking": effort,
                "reasoning_effort": effort,
                "tool_schemas": [],
                "capability_selection": [],
                "memory": "",
                "files": [],
                "attachments": [],
            },
            latest={"kind": "user_said", "body": {"text": token}},
        )

    def remember_ask(self, ask: dict, *, pane_width: int = 960, pane_height: int = 640) -> dict:
        parsed = parse_letter(ask)
        applied = apply_ask(parsed)
        self.runtime_id = applied["runtime_id"]
        self.asks = list(applied["asks"])
        self.nodes = list(applied["nodes"])
        self.activations = list(applied.get("activations") or [])
        self.mode = applied["mode"]
        self.status = applied["status"]
        self.last_ask = parsed
        self.last_applied = applied
        self.last_layout = layout_graph(applied["nodes"], width=pane_width, height=pane_height)
        if applied["done"]:
            self.view = default_view_after_turn(applied["asks"])
        if applied["response_text"]:
            self.messages.append(
                {"role": "assistant", "text": applied["response_text"], "runtime_id": self.runtime_id}
            )
        return {
            "applied": applied,
            "layout": self.last_layout,
            "view": self.view,
            "runtime_id": self.runtime_id,
        }

    def send(
        self,
        text: str,
        post_letter: PostLetter,
        *,
        model_token: str = "",
        mode: str = "",
        thinking: str = "",
    ) -> dict:
        token = str(text or "").strip()
        if not token:
            raise ValueError("empty text")
        if mode:
            self.mode = str(mode).strip() or self.mode
        self.messages.append({"role": "user", "text": token})
        brief = self.make_user_brief(token, model_token=model_token, thinking=thinking)
        ask = post_letter(brief)
        remembered = self.remember_ask(ask)
        return {
            "brief": brief,
            "ask": ask,
            "applied": remembered["applied"],
            "layout": remembered["layout"],
            "view": remembered["view"],
            "runtime_id": remembered["runtime_id"],
        }

    def snapshot(self) -> Dict[str, Any]:
        return {
            "runtime_id": self.runtime_id,
            "agent_id": self.agent_id,
            "session_id": self.session_id,
            "messages": list(self.messages),
            "asks": list(self.asks),
            "nodes": list(self.nodes),
            "activations": list(self.activations),
            "mode": self.mode,
            "status": self.status,
            "view": self.view,
            "layout": self.last_layout,
            "applied": self.last_applied,
        }


def post_letter_http(agent_base: str, letter: dict, timeout: float = 180) -> dict:
    url = agent_base.rstrip("/") + "/v1/letter"
    raw = json.dumps(letter).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=raw,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"agent letter failed: {exc.code} {detail}") from exc
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        # OSError covers a read timeout and a connection reset mid-reply.
        raise RuntimeError(f"agent letter failed: {exc}") from exc
    except ValueError as exc:  # JSONDecodeError / UnicodeDecodeError
        raise RuntimeError(f"agent letter was not JSON: {exc}") from exc
    if not isinstance(body, dict):
        raise RuntimeError("agent letter did not return an object")
    return body


def flatten_model_catalog(payload: Any) -> list[dict]:
    """Accept a flat [{id}] list or the engine {all: [providers]} blob."""
    rows: list[dict] = []
    seen: set[str] = set()

    def add(token: str, name: str = "", provider: str = "") -> None:
        ident = str(token or "").strip()
        if not ident or ident in seen:
            return
        seen.add(ident)
        rows.append({"id": ident, "name": str(name or ident), "provider": str(provider or "")})

    def from_provider(provider: dict) -> None:
        provider_id = str(provider.get("id") or provider.get("providerID") or "")
        nested = provider.get("models")
        if isinstance(nested, dict):
            for key, meta in nested.items():
                meta_d = meta if isinstance(meta, dict) else {}
                mid = str(meta_d.get("id") or key)
                provider_token = str(meta_d.get("providerID") or provider_id)
                token = f"{provider_token}/{mid}" if provider_token and "/" not in mid else mid
                add(token, str(meta_d.get("name") or mid), provider_token)
            return
        if isinstance(nested, list):
            for item in nested:
                walk_item(item, provider_id)
            return
        walk_item(provider, provider_id)

    def walk_item(node: Any, provider_id: str = "") -> None:
        if isinstance(node, str):
            token = node.strip()
            if token:
                add(token if "/" in token or not provider_id else f"{provider_id}/{token}", token, provider_id)
            return
        if not isinstance(node, dict):
            return
        if isinstance(node.get("models"), dict):
            from_provider(node)
            return
        mid = node.get("id") or node.get("modelID")
        if not mid:
            return
        provider = str(node.get("provider") or node.get("providerID") or provider_id)
        token = str(mid)
        if provider and "/" not in token:
            token = f"{provider}/{token}"
        add(token, str(node.get("name") or mid), provider)

    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and isinstance(item.get("models"), dict):
                from_provider(item)
            else:
                walk_item(item)
        return rows
    if not isinstance(payload, dict):
        return rows
    inner = payload.get("models")
    if isinstance(payload.get("all"), list):
        for item in payload["all"]:
            if isinstance(item, dict):
                from_provider(item)
        return rows
    if isinstance(payload.get("providers"), list):
        for item in payload["providers"]:
            if isinstance(item, dict):
                from_provider(item)
        return rows
    if isinstance(inner, dict) and (
        "all" in inner or "providers" in inner or "connected" in inner
    ):
        return flatten_model_catalog(inner)
    if isinstance(inner, list):
        return flatten_model_catalog(inner)
    if isinstance(inner, dict):
        from_provider({"id": "", "models": inner})
    return rows


def get_models_http(agent_base: str, timeout: float = 8) -> dict:
    url = str(agent_base or "").rstrip("/") + "/v1/models"
    if not str(agent_base or "").strip():
        return {"models": [], "error": "agent_unavailable"}
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8") or "{}")
    except (urllib.error.URLError, http.client.HTTPException, ValueError, OSError):
        return {"models": [], "error": "agent_unavailable"}
    if not isinstance(body, dict):
        return {"models": flatten_model_catalog(body)}
    out = dict(body)
    flat = flatten_model_catalog(body)
    connected = [str(item) for item in (body.get("connected") or [])]
    inner = body.get("models")
    if not connected and isinstance(inner, dict):
        connected = [str(item) for item in (inner.get("connected") or [])]
    if connected:
        allow = set(connected)
        preferred = [row for row in flat if row.get("provider") in allow]
        if preferred:
            flat = preferred
    out["models"] = flat
    return out
