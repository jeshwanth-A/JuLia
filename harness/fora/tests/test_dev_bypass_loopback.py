"""The dev auth bypass must only work for loopback clients, never from the LAN."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from harness.fora.backend.routers.deps import resolve_request_dev_bypass_user
from harness.fora.backend.services.auth_service import DEV_BYPASS_HEADER_NAME
from harness.fora.backend.ws import agent_ws, connector_ws


def _request(host: str | None):
    return SimpleNamespace(
        headers={DEV_BYPASS_HEADER_NAME: "1"},
        client=SimpleNamespace(host=host, port=5000) if host is not None else None,
    )


def _websocket(host: str | None):
    return SimpleNamespace(
        headers={DEV_BYPASS_HEADER_NAME: "1"},
        query_params={},
        client=SimpleNamespace(host=host, port=5000) if host is not None else None,
    )


@pytest.fixture(autouse=True)
def _mock_dev_env(monkeypatch):
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.delenv("PYTHON_ENV", raising=False)
    monkeypatch.delenv("JULIA_DEV_BYPASS_ALLOW_REMOTE", raising=False)


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.5", "::1", "localhost", "testclient"])
def test_bypass_allowed_from_loopback(host):
    assert resolve_request_dev_bypass_user(_request(host)) is not None
    assert agent_ws._resolve_dev_bypass(_websocket(host)) is not None
    assert connector_ws._resolve_dev_bypass(_websocket(host)) is not None


@pytest.mark.parametrize("host", ["192.168.1.50", "172.23.174.108", "8.8.8.8", "2001:db8::1", "", None])
def test_bypass_refused_from_non_loopback(host):
    assert resolve_request_dev_bypass_user(_request(host)) is None
    assert agent_ws._resolve_dev_bypass(_websocket(host)) is None
    assert connector_ws._resolve_dev_bypass(_websocket(host)) is None


def test_explicit_remote_opt_in(monkeypatch):
    monkeypatch.setenv("JULIA_DEV_BYPASS_ALLOW_REMOTE", "1")
    assert resolve_request_dev_bypass_user(_request("192.168.1.50")) is not None


def test_still_off_in_production(monkeypatch):
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_BYPASS_ALLOW_REMOTE", "1")
    assert resolve_request_dev_bypass_user(_request("127.0.0.1")) is None
