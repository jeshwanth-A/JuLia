from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
PLUGIN_SERVICE_PATH = ROOT / "dev" / "backend" / "services" / "plugin_service.py"
PLUGIN_ROUTER_PATH = ROOT / "dev" / "backend" / "routers" / "plugins.py"


def test_plugin_service_has_trust_and_rollback_controls() -> None:
    text = PLUGIN_SERVICE_PATH.read_text(encoding="utf-8")
    assert "JULIA_PLUGIN_ALLOWLIST" in text
    assert "JULIA_PLUGIN_TRUSTED_AUTHORS" in text
    assert "JULIA_PLUGIN_ENFORCE_SIGNATURES" in text
    assert "def rollback_plugin(" in text
    assert "signature_sha256" in text
    assert "upsert_plugin_marketplace_item" in text


def test_plugin_router_exposes_rollback_endpoint() -> None:
    text = PLUGIN_ROUTER_PATH.read_text(encoding="utf-8")
    assert '"/{plugin_id}/rollback"' in text

