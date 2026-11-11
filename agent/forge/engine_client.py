"""Forge → engine complete client. Fora never uses this."""

from __future__ import annotations

import http.client
import json
import time
from typing import Any, Callable, Dict, List
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# Providers sometimes answer a good prompt with zero text and zero tool calls
# (reasoning models burning the budget), and OpenRouter surfaces upstream
# shared-pool saturation as 429 "Provider returned error" ("temporarily
# rate-limited upstream"). The pool clears in seconds, so retry with real
# backoff. Hard failures (timeouts, schema errors) still raise immediately.
#
# Auth failures must NEVER retry: TokenHarbor answers repeated bad-key
# attempts with 429 "Too many failed authentication attempts", and each
# retry extends the lockout.
_TRANSIENT_COMPLETE_PATTERNS = (
    "returned an empty response",
    "provider returned error",
    "temporarily rate-limited",
    "rate limit exceeded",
    "temporarily unavailable",
    "overloaded",
    "failed http 500",
    "failed http 502",
    "failed http 503",
    "failed http 504",
    "failed http 529",
)
_HARD_AUTH_PATTERNS = (
    "failed authentication",
    "invalid or revoked",
    "invalid api key",
    "invalid_api_key",
    "authentication failed",
    "unauthorized",
)
TRANSIENT_COMPLETE_ATTEMPTS = 5
TRANSIENT_RETRY_BACKOFF_SECONDS = (2.0, 6.0, 15.0, 30.0)
# An empty reply is the model's own answer (nothing to say, or the budget
# went to reasoning), not an overloaded pool: re-asking the identical prompt
# five times over 53 s rarely helps. Fewer, shorter tries; the pulse loop
# then re-asks with a nudge, and gives up with a clear message.
EMPTY_RESPONSE_ATTEMPTS = 3
EMPTY_RETRY_BACKOFF_SECONDS = (2.0, 5.0)
_EMPTY_RESPONSE_PATTERN = "returned an empty response"
# Variant keys that mean "no explicit thinking level" (provider default).
_NO_VARIANT_TOKENS = {"", "default", "auto", "__none__", "__self__"}
STOP_POLL_SECONDS = 0.25


# Server-side failures that usually pass: an engine restart, an overloaded
# upstream. Retried like a 429 (a long Don't Stop run must survive them).
_TRANSIENT_HTTP_CODES = {500, 502, 503, 504, 529}
_CONTEXT_OVERFLOW_PATTERNS = (
    "context length",
    "context_length",
    "maximum context",
    "prompt is too long",
    "too many tokens",
    "input is too long",
    "exceeds the context window",
    "request too large",
)


def is_context_overflow_error(message: str) -> bool:
    lowered = str(message or "").lower()
    return any(pattern in lowered for pattern in _CONTEXT_OVERFLOW_PATTERNS)


class CompleteStopped(RuntimeError):
    """The run was stopped (or its harness went away) before a retry."""


def is_hard_auth_error(message: str) -> bool:
    lowered = str(message or "").lower()
    return any(pattern in lowered for pattern in _HARD_AUTH_PATTERNS)


def is_transient_complete_error(message: str) -> bool:
    lowered = str(message or "").lower()
    if any(pattern in lowered for pattern in _HARD_AUTH_PATTERNS):
        return False
    return any(pattern in lowered for pattern in _TRANSIENT_COMPLETE_PATTERNS)


def is_empty_response_error(message: str) -> bool:
    return _EMPTY_RESPONSE_PATTERN in str(message or "").lower()


def variant_for_thinking(thinking: Any) -> str:
    """Engine `variant` key for a harness thinking level ('' = provider default)."""
    token = str(thinking or "").strip()
    return "" if token.lower() in _NO_VARIANT_TOKENS else token


def _stop_aware_sleep(
    seconds: float,
    sleep_fn: Callable[[float], None],
    should_stop: Callable[[], bool] | None,
) -> None:
    """Back off, but wake within STOP_POLL_SECONDS of a stop."""
    if should_stop is None:
        sleep_fn(seconds)
        return
    left = float(seconds)
    while left > 0:
        if should_stop():
            raise CompleteStopped("engine complete stopped: run aborted during retry backoff")
        step = min(STOP_POLL_SECONDS, left)
        sleep_fn(step)
        left -= step
    if should_stop():
        raise CompleteStopped("engine complete stopped: run aborted during retry backoff")


def default_engine_url() -> str:
    import os

    return (os.environ.get("FORGE_ENGINE_URL") or "http://127.0.0.1:4096").rstrip("/")


DEFAULT_COMPLETE_TIMEOUT_SECONDS = 300
MIN_COMPLETE_TIMEOUT_SECONDS = 60
MAX_COMPLETE_TIMEOUT_SECONDS = 600


def clamp_complete_timeout(value: Any, default: int = DEFAULT_COMPLETE_TIMEOUT_SECONDS) -> int:
    """Seconds for one engine generate. Floor 60, cap 600 (engine schema max)."""
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        seconds = int(default)
    return max(MIN_COMPLETE_TIMEOUT_SECONDS, min(MAX_COMPLETE_TIMEOUT_SECONDS, seconds))


def probe_engine(engine_url: str, timeout_seconds: float = 2.0) -> bool:
    url = (engine_url or "").rstrip("/")
    if not url:
        return False
    for path in ("/global/health", "/health"):
        try:
            with urlopen(url + path, timeout=timeout_seconds) as response:
                if 200 <= int(response.status) < 300:
                    return True
        except (URLError, TimeoutError, OSError, ValueError):
            continue
    return False


def complete(
    *,
    engine_url: str,
    messages: List[Dict[str, Any]],
    model_token: str = "openai/gpt-5",
    timeout_seconds: int = DEFAULT_COMPLETE_TIMEOUT_SECONDS,
    tools: List[Dict[str, Any]] | None = None,
    thinking: str = "",
    opener: Callable[..., Any] | None = None,
    sleeper: Callable[[float], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> Dict[str, Any]:
    """POST {engine}/provider/chat. opener is injectible for tests.

    ``thinking`` is the harness thinking level; it goes out as the engine's
    ``variant`` (the model's variants map turns it into provider options).
    ``should_stop`` is polled before every retry and during backoff so a
    stopped run never calls the model again.
    """
    base = (engine_url or "").rstrip("/")
    if not base:
        raise RuntimeError("FORGE_ENGINE_URL is empty")
    provider_id, _, model_id = model_token.partition("/")
    if not model_id:
        provider_id, model_id = "openai", provider_id or "gpt-5"
    seconds = clamp_complete_timeout(timeout_seconds)
    payload = {
        "providerID": provider_id,
        "modelID": model_id,
        "messages": messages,
        "timeoutSeconds": seconds,
    }
    if tools:
        payload["tools"] = list(tools)
    variant = variant_for_thinking(thinking)
    if variant:
        payload["variant"] = variant
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        base + "/provider/chat",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    open_fn = opener or urlopen
    sleep_fn = sleeper or time.sleep
    last_error: RuntimeError | None = None
    empty_failures = 0
    for attempt in range(1, TRANSIENT_COMPLETE_ATTEMPTS + 1):
        if attempt > 1:
            if empty_failures and last_error is not None and is_empty_response_error(str(last_error)):
                index = min(empty_failures - 1, len(EMPTY_RETRY_BACKOFF_SECONDS) - 1)
                delay = EMPTY_RETRY_BACKOFF_SECONDS[index]
            else:
                index = min(attempt - 2, len(TRANSIENT_RETRY_BACKOFF_SECONDS) - 1)
                delay = TRANSIENT_RETRY_BACKOFF_SECONDS[index]
            _stop_aware_sleep(delay, sleep_fn, should_stop)
        if should_stop is not None and should_stop():
            raise CompleteStopped("engine complete stopped: run aborted before the call")
        try:
            with open_fn(request, timeout=seconds + 5) as response:
                raw = response.read()
                data = json.loads(raw.decode("utf-8") or "{}")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            last_error = RuntimeError(f"engine complete failed HTTP {exc.code}: {detail}")
            if is_hard_auth_error(str(last_error)) or is_context_overflow_error(str(last_error)):
                raise last_error from exc
            if (
                exc.code != 429
                and exc.code not in _TRANSIENT_HTTP_CODES
                and not is_transient_complete_error(str(last_error))
            ):
                raise last_error from exc
            if is_empty_response_error(str(last_error)):
                empty_failures += 1
                if empty_failures >= EMPTY_RESPONSE_ATTEMPTS:
                    raise last_error from exc
            continue
        except (URLError, ConnectionError) as exc:
            # Engine restarting / not up yet: retry with backoff (the
            # transient wording below lets the pulse loop re-pulse too).
            last_error = RuntimeError(f"engine complete failed: engine unreachable ({exc}); temporarily unavailable")
            continue
        except (TimeoutError, OSError, ValueError, http.client.HTTPException) as exc:
            # ValueError covers JSONDecodeError and UnicodeDecodeError;
            # HTTPException covers a body cut off mid-read (IncompleteRead).
            raise RuntimeError(f"engine complete failed: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeError("engine returned a non-object")
        return data
    raise last_error or RuntimeError("engine complete failed")


def flatten_provider_catalog(payload: Any) -> List[Dict[str, Any]]:
    """Turn engine /provider JSON into [{id, name, provider}] for any harness."""
    rows: List[Dict[str, Any]] = []
    seen: set[str] = set()

    def add(
        *,
        provider: str,
        model_id: str,
        name: str = "",
        variants: Any = None,
        context_window: Any = None,
    ) -> None:
        provider_id = str(provider or "").strip()
        mid = str(model_id or "").strip()
        if not mid:
            return
        if provider_id:
            token = mid if mid.startswith(f"{provider_id}/") else f"{provider_id}/{mid}"
        else:
            token = mid
            if "/" in mid:
                provider_id = mid.split("/", 1)[0]
        if token in seen:
            return
        seen.add(token)
        row = {
            "id": token,
            "name": str(name or mid),
            "provider": provider_id,
        }
        if isinstance(variants, dict) and variants:
            row["variants"] = variants
        try:
            window = int(context_window)
        except (TypeError, ValueError):
            window = 0
        if window >= 1000:
            row["context_window"] = window
        rows.append(row)

    def walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if isinstance(node, str):
            token = node.strip()
            if token:
                add(provider="", model_id=token, name=token)
            return
        if not isinstance(node, dict):
            return
        if isinstance(node.get("all"), list):
            walk(node["all"])
            return
        if "providers" in node:
            walk(node["providers"])
            return
        nested = node.get("models")
        provider_id = str(node.get("id") or node.get("providerID") or "")
        if isinstance(nested, dict):
            for key, meta in nested.items():
                meta_d = meta if isinstance(meta, dict) else {}
                limit = meta_d.get("limit") if isinstance(meta_d.get("limit"), dict) else {}
                add(
                    provider=str(meta_d.get("providerID") or provider_id),
                    model_id=str(meta_d.get("id") or key),
                    name=str(meta_d.get("name") or key),
                    variants=meta_d.get("variants"),
                    context_window=limit.get("context") or meta_d.get("context_window"),
                )
            return
        if isinstance(nested, list):
            walk(nested)
            return
        mid = node.get("id") or node.get("modelID")
        if mid and (node.get("providerID") or node.get("provider") or node.get("name")):
            limit = node.get("limit") if isinstance(node.get("limit"), dict) else {}
            add(
                provider=str(node.get("providerID") or node.get("provider") or provider_id),
                model_id=str(mid),
                name=str(node.get("name") or mid),
                variants=node.get("variants"),
                context_window=limit.get("context") or node.get("context_window"),
            )

    walk(payload)
    return rows


def list_models(engine_url: str, timeout_seconds: float = 10.0) -> Dict[str, Any]:
    empty = {
        "models": [],
        "all": [],
        "connected": [],
        "default": {},
        "error": "engine_unavailable",
    }
    base = (engine_url or "").rstrip("/")
    if not base:
        return empty
    for path in ("/provider", "/config/providers"):
        try:
            with urlopen(base + path, timeout=timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8") or "{}")
        except (URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
            continue
        all_providers: List[Any] = []
        connected: List[Any] = []
        default: Any = {}
        if isinstance(data, dict):
            raw_all = data.get("all")
            raw_providers = data.get("providers")
            if isinstance(raw_all, list):
                all_providers = raw_all
            elif isinstance(raw_providers, list):
                all_providers = raw_providers
            connected = list(data.get("connected") or [])
            default = data.get("default") if isinstance(data.get("default"), dict) else {}
        return {
            "models": flatten_provider_catalog(data),
            "all": all_providers,
            "connected": connected,
            "default": default,
            "error": None,
        }
    return empty
