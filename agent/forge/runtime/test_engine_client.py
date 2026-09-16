"""Retry-on-transient tests for the engine complete client."""

from __future__ import annotations

import io
import json
import time
from urllib.error import HTTPError
from urllib.request import Request

from agent.forge.engine_client import (
    TRANSIENT_COMPLETE_ATTEMPTS,
    TRANSIENT_RETRY_BACKOFF_SECONDS,
    complete,
    is_hard_auth_error,
    is_transient_complete_error,
)


class _FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(detail: str, code: int = 400) -> HTTPError:
    return HTTPError(
        url="http://engine.test/provider/chat",
        code=code,
        msg="Bad Request",
        hdrs=None,
        fp=io.BytesIO(json.dumps({"message": detail}).encode("utf-8")),
    )


def test_transient_detector_matches_provider_errors():
    assert is_transient_complete_error(
        'engine complete failed HTTP 400: {"message":"OpenRouter returned an empty response."}'
    )
    assert is_transient_complete_error('engine complete failed HTTP 429: {"message":"Provider returned error"}')
    assert not is_transient_complete_error("engine complete failed: timed out")
    assert not is_transient_complete_error("")
    assert not is_transient_complete_error("Requests ending with a model turn are not supported.")


def test_hard_auth_error_429_never_retries():
    """Token Harbor 429 'Too many failed authentication attempts' must raise on attempt 1."""
    attempts: list[int] = []

    def opener(_request, timeout):
        attempts.append(1)
        raise _http_error("Too many failed authentication attempts. Try again later.", code=429)

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=lambda _seconds: None,
        )
    except RuntimeError as exc:
        assert "failed authentication" in str(exc).lower()
    else:
        raise AssertionError("expected RuntimeError on hard auth error")
    assert len(attempts) == 1


def test_complete_retries_after_empty_response_and_recovers():
    calls: list[Request] = []

    def opener(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise _http_error("Provider returned an empty response.")
        return _FakeResponse(json.dumps({"text": "ok"}).encode("utf-8"))

    result = complete(
        engine_url="http://engine.test",
        messages=[{"role": "user", "content": "hi"}],
        opener=opener,
        sleeper=lambda _seconds: None,
    )
    assert result == {"text": "ok"}
    assert len(calls) == 2


def test_complete_retries_429_with_backoff_and_recovers():
    calls: list[Request] = []
    sleeps: list[float] = []

    def opener(_request, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise _http_error("Provider returned error", code=429)
        return _FakeResponse(json.dumps({"text": "ok"}).encode("utf-8"))

    result = complete(
        engine_url="http://engine.test",
        messages=[{"role": "user", "content": "hi"}],
        opener=opener,
        sleeper=sleeps.append,
    )
    assert result == {"text": "ok"}
    assert len(calls) == 3
    assert sleeps == list(TRANSIENT_RETRY_BACKOFF_SECONDS[:2])


def test_complete_gives_up_after_final_transient_failure():
    attempts: list[int] = []
    sleeps: list[float] = []

    def opener(_request, timeout):
        attempts.append(1)
        raise _http_error("Provider returned error", code=429)

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=sleeps.append,
        )
    except RuntimeError as exc:
        assert "Provider returned error" in str(exc)
    else:
        raise AssertionError("expected RuntimeError after final transient failure")
    assert len(attempts) == TRANSIENT_COMPLETE_ATTEMPTS
    assert sleeps == list(TRANSIENT_RETRY_BACKOFF_SECONDS)


def test_complete_does_not_retry_hard_http_failures():
    attempts: list[int] = []

    def opener(_request, timeout):
        attempts.append(1)
        raise _http_error("At least one chat message is required.")

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=lambda _seconds: None,
        )
    except RuntimeError as exc:
        assert "chat message" in str(exc)
    else:
        raise AssertionError("expected RuntimeError on hard failure")
    assert len(attempts) == 1


def test_complete_does_not_retry_timeouts():
    attempts: list[int] = []

    def opener(_request, timeout):
        attempts.append(1)
        raise TimeoutError("timed out")

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=lambda _seconds: None,
        )
    except RuntimeError as exc:
        assert "timed out" in str(exc)
    else:
        raise AssertionError("expected RuntimeError on hard failure")
    assert len(attempts) == 1


def test_retry_backoff_is_bounded():
    start = time.monotonic()

    def opener(_request, timeout):
        raise _http_error("Provider returned an empty response.")

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=lambda _seconds: None,
        )
    except RuntimeError:
        pass
    elapsed = time.monotonic() - start
    assert elapsed < sum(TRANSIENT_RETRY_BACKOFF_SECONDS)
