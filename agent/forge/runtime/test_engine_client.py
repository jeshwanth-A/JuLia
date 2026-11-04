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


# --- fix sweep 2026-11-04: thinking reaches the engine; bounded empty retries; stop ---


def _ok_response():
    return _FakeResponse(json.dumps({"text": "ok"}).encode("utf-8"))


def test_thinking_goes_out_as_the_engine_variant():
    bodies: list[dict] = []

    def opener(request, timeout):
        bodies.append(json.loads(request.data.decode("utf-8")))
        return _ok_response()

    complete(
        engine_url="http://engine.test",
        messages=[{"role": "user", "content": "hi"}],
        model_token="cp/claude-haiku-5-5",
        thinking="high",
        opener=opener,
    )
    complete(
        engine_url="http://engine.test",
        messages=[{"role": "user", "content": "hi"}],
        model_token="cp/claude-haiku-5-5",
        thinking="default",
        opener=opener,
    )
    assert bodies[0]["variant"] == "high"
    assert "variant" not in bodies[1]


def test_empty_reply_retries_are_bounded_and_short():
    from agent.forge.engine_client import EMPTY_RESPONSE_ATTEMPTS, EMPTY_RETRY_BACKOFF_SECONDS

    attempts: list[int] = []
    sleeps: list[float] = []

    def opener(_request, timeout):
        attempts.append(1)
        raise _http_error("CLIProxy (cp) returned an empty response.")

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=sleeps.append,
        )
    except RuntimeError as exc:
        assert "empty response" in str(exc)
    else:
        raise AssertionError("expected RuntimeError after the empty-reply cap")
    assert len(attempts) == EMPTY_RESPONSE_ATTEMPTS < TRANSIENT_COMPLETE_ATTEMPTS
    assert sleeps == list(EMPTY_RETRY_BACKOFF_SECONDS[: EMPTY_RESPONSE_ATTEMPTS - 1])


def test_stop_during_backoff_ends_retries_without_another_call():
    from agent.forge.engine_client import CompleteStopped

    attempts: list[int] = []
    stopped = {"flag": False}

    def opener(_request, timeout):
        attempts.append(1)
        raise _http_error("Provider returned error", code=429)

    def sleeper(_seconds):
        stopped["flag"] = True  # the human pressed stop while we back off

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=opener,
            sleeper=sleeper,
            should_stop=lambda: stopped["flag"],
        )
    except CompleteStopped:
        pass
    else:
        raise AssertionError("expected CompleteStopped")
    assert len(attempts) == 1


def test_cut_off_body_is_a_runtime_error():
    import http.client

    class _Cut(_FakeResponse):
        def read(self):
            raise http.client.IncompleteRead(b"{", 10)

    try:
        complete(
            engine_url="http://engine.test",
            messages=[{"role": "user", "content": "hi"}],
            opener=lambda _r, timeout: _Cut(b""),
        )
    except RuntimeError as exc:
        assert "engine complete failed" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")
