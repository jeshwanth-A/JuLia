from __future__ import annotations

# ruff: noqa: E402 - script inserts repo roots before importing app modules.

import json
from pathlib import Path
import sys
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[3]
FORA_ROOT = ROOT / "harness" / "fora"
BACKEND_ROOT = FORA_ROOT / "backend"
for candidate in (str(ROOT), str(FORA_ROOT), str(BACKEND_ROOT)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from harness.fora.backend.services.persistence_service import PersistenceService
from system.packages.plugin_manifest import PluginManifest


def _marketplace_row(manifest_path: Path) -> tuple[str, dict]:
    manifest = PluginManifest.from_file(manifest_path)
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raw = {}
    marketplace = raw.get("marketplace")
    if not isinstance(marketplace, dict):
        marketplace = {}
    price_cents = marketplace.get("price_cents", raw.get("price_cents", 0))
    if not isinstance(price_cents, int) or isinstance(price_cents, bool) or price_cents < 0:
        raise ValueError("price_cents must be a non-negative integer")
    download_url = str(marketplace.get("download_url", raw.get("download_url", "")) or "")
    if download_url:
        parsed_url = urlparse(download_url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise ValueError("download_url must be an https URL")
    payload = {
        "price_cents": price_cents,
        "currency": marketplace.get("currency", raw.get("currency", "usd")),
        "download_url": download_url,
        "uploaded_by": marketplace.get("uploaded_by", raw.get("author", "")),
        "uploaded_at": marketplace.get("uploaded_at", ""),
        "signature_sha256": marketplace.get(
            "signature_sha256", raw.get("signature_sha256", "")
        ),
        "compatibility": marketplace.get("compatibility", raw.get("compatibility", {})),
    }
    return manifest.id, payload


def main() -> int:
    available_root = ROOT / "system" / "packages" / "available"
    persistence = PersistenceService()
    seeded = 0
    failed = 0

    for manifest_path in sorted(available_root.glob("*/plugin.json")):
        try:
            plugin_id, payload = _marketplace_row(manifest_path)
            persistence.upsert_plugin_marketplace_item(plugin_id, payload)
            seeded += 1
        except Exception as exc:
            failed += 1
            print(f"[skip] {manifest_path}: {exc}")

    print(f"Seeded marketplace metadata for {seeded} plugin(s); {failed} failed.")
    return 1 if failed or seeded == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
