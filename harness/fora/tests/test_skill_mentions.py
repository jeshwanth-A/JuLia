"""@mention resolution and skill-block injection."""

from __future__ import annotations

from harness.fora.backend.services.skill_mention_service import (
    extract_mentions,
    resolve_mentions,
)


def test_extract_mentions_basic_and_dedupe() -> None:
    msg = "use #whatif and also @whatif again, mail me@a.com but not @Bad_Name"
    assert extract_mentions(msg) == ["whatif"]


def test_extract_mentions_hash_prefix() -> None:
    assert extract_mentions("#glancing then #whatif") == ["glancing", "whatif"]


def test_extract_mentions_multiple_ordered() -> None:
    assert extract_mentions("@glancing then @whatif") == ["glancing", "whatif"]


def test_extract_mentions_empty_and_none_safe() -> None:
    assert extract_mentions("") == []
    assert extract_mentions("no mentions here") == []


def test_resolve_mentions_filters_unknown_and_disabled() -> None:
    catalog = {
        "whatif": {"name": "whatif", "enabled": True, "body": "RULES"},
        "dead": {"name": "dead", "enabled": False, "body": "OLD"},
    }
    resolved = resolve_mentions(catalog.get, "try @whatif @dead @missing")
    assert [name for name, _ in resolved] == ["whatif"]
    assert resolved[0][1]["body"] == "RULES"


def test_resolve_mentions_lookup_errors_swallowed() -> None:
    def boom(_name: str):
        raise RuntimeError("db down")

    assert resolve_mentions(boom, "@whatif") == []
