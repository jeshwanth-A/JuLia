from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from harness.fora.backend.services import persistence_service


@dataclass
class _FakeResponse:
    data: list[dict[str, Any]]


class _FakeTable:
    def __init__(self, name: str, store: dict[str, dict[str, dict[str, Any]]]) -> None:
        self.name = name
        self._store = store
        self._operation = "select"
        self._payload: dict[str, Any] | None = None
        self._filters: dict[str, str] = {}

    def select(self, *_args: Any, **_kwargs: Any) -> "_FakeTable":
        self._operation = "select"
        self._payload = None
        self._filters = {}
        return self

    def eq(self, field: str, value: str) -> "_FakeTable":
        self._filters[field] = value
        return self

    def limit(self, *_args: Any, **_kwargs: Any) -> "_FakeTable":
        return self

    def upsert(self, payload: dict[str, Any], **_kwargs: Any) -> "_FakeTable":
        self._operation = "upsert"
        self._payload = dict(payload)
        return self

    def execute(self) -> _FakeResponse:
        rows = self._store.setdefault(self.name, {})
        if self._operation == "upsert":
            assert self._payload is not None
            rows[str(self._payload["user_id"])] = dict(self._payload)
            return _FakeResponse([dict(self._payload)])
        token = str(self._filters.get("user_id", "")).strip()
        row = rows.get(token)
        return _FakeResponse([dict(row)] if isinstance(row, dict) else [])


class _FakeClient:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}

    def table(self, name: str) -> _FakeTable:
        return _FakeTable(name, self.store)


@pytest.fixture
def supabase_persistence(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[persistence_service.PersistenceService, _FakeClient]:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "auto")
    fake_client = _FakeClient()
    monkeypatch.setattr(
        persistence_service,
        "_get_supabase_client",
        lambda: fake_client,
    )
    service = persistence_service.PersistenceService()
    return service, fake_client


def test_missing_quota_snapshot_initializes_without_recursion(
    supabase_persistence: tuple[persistence_service.PersistenceService, _FakeClient],
) -> None:
    service, fake_client = supabase_persistence

    snapshot = service.get_quota_snapshot("user-123")

    assert snapshot["user_id"] == "user-123"
    assert snapshot["daily_upload_bytes"] == 0
    assert fake_client.store["quota_snapshot"]["user-123"]["user_id"] == "user-123"


def test_missing_abuse_state_initializes_without_recursion(
    supabase_persistence: tuple[persistence_service.PersistenceService, _FakeClient],
) -> None:
    service, fake_client = supabase_persistence

    state = service.get_abuse_enforcement_state("user-123")

    assert state["user_id"] == "user-123"
    assert state["state"] == "normal"
    assert (
        fake_client.store["abuse_enforcement_state"]["user-123"]["user_id"]
        == "user-123"
    )
