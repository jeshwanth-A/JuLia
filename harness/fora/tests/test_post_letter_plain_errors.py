"""post_letter turns agent failures into plain sentences; detail goes to the log."""
from __future__ import annotations

import io
import logging
from urllib.error import HTTPError, URLError

import pytest

from harness.fora import host_adapter
from harness.fora.host_adapter import post_letter

RAW_MARKERS = ("agent letter failed", "urlopen", "Errno", "127.0.0.1", "http://", "Traceback")


def _raise(exc):
    def fake(*_a, **_k):
        raise exc

    return fake


def _assert_plain(message: str) -> None:
    for marker in RAW_MARKERS:
        assert marker not in message
    assert message.endswith(".")


def test_agent_down_gives_plain_sentence_and_logs_detail(monkeypatch, caplog):
    monkeypatch.setattr(
        host_adapter,
        "urlopen",
        _raise(URLError(ConnectionRefusedError(111, "Connection refused"))),
    )
    with caplog.at_level(logging.WARNING, logger=host_adapter.logger.name):
        with pytest.raises(RuntimeError) as info:
            post_letter("http://127.0.0.1:9", {"kind": "brief"})
    message = str(info.value)
    _assert_plain(message)
    assert "isn't reachable" in message
    assert "Connection refused" in caplog.text
    assert "127.0.0.1" in caplog.text


def test_agent_http_error_hides_body(monkeypatch):
    err = HTTPError(
        "http://127.0.0.1:9/v1/letter", 500, "boom", {}, io.BytesIO(b"Traceback secret-detail")
    )
    monkeypatch.setattr(host_adapter, "urlopen", _raise(err))
    with pytest.raises(RuntimeError) as info:
        post_letter("http://127.0.0.1:9", {})
    _assert_plain(str(info.value))
    assert "secret-detail" not in str(info.value)


def test_agent_timeout_gives_plain_sentence(monkeypatch):
    monkeypatch.setattr(host_adapter, "urlopen", _raise(TimeoutError("timed out")))
    with pytest.raises(RuntimeError) as info:
        post_letter("http://127.0.0.1:9", {})
    _assert_plain(str(info.value))
