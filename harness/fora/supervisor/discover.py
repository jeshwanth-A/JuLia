"""Discover harness / agent / engine instances from MANIFEST.json files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


_KINDS = ("harness", "agent", "engine")


def _load_manifest(path: Path) -> Dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return None
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    ident = str(raw.get("id") or "").strip()
    if kind not in _KINDS or not ident:
        return None
    raw["kind"] = kind
    raw["id"] = ident
    raw["path"] = str(path.parent)
    if kind == "agent":
        needs_engine = raw.get("needs_engine", False)
        if isinstance(needs_engine, str):
            needs_engine = needs_engine.strip().lower() in ("1", "true", "yes", "on")
        raw["needs_engine"] = needs_engine is True
    return raw


def discover_stack(root: Path | str) -> Dict[str, List[Dict[str, Any]]]:
    """Walk JuLia/{harness,agent,engine}/*/MANIFEST.json."""
    base = Path(root)
    found: Dict[str, List[Dict[str, Any]]] = {
        "harnesses": [],
        "agents": [],
        "engines": [],
    }
    bucket = {"harness": "harnesses", "agent": "agents", "engine": "engines"}
    for kind in _KINDS:
        kind_dir = base / kind
        if not kind_dir.is_dir():
            continue
        try:
            children = sorted(kind_dir.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir() or child.is_symlink():
                continue
            manifest = _load_manifest(child / "MANIFEST.json")
            if manifest is None:
                continue
            if manifest["kind"] != kind:
                continue
            found[bucket[kind]].append(manifest)
    return found
