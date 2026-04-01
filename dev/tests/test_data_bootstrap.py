from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
SQL_PATH = ROOT / "dev" / "backend" / "sql" / "supabase_phase6_plugin_marketplace.sql"
SEED_SCRIPT_PATH = ROOT / "dev" / "scripts" / "seed_marketplace.py"
OPENAPI_EXPORT_SCRIPT_PATH = ROOT / "dev" / "scripts" / "export_openapi.py"


def test_plugin_marketplace_sql_migration_exists() -> None:
    text = SQL_PATH.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS plugin_marketplace" in text
    assert "signature_sha256" in text


def test_seed_script_targets_marketplace_metadata() -> None:
    text = SEED_SCRIPT_PATH.read_text(encoding="utf-8")
    assert "upsert_plugin_marketplace_item" in text
    assert 'available_root = ROOT / "system" / "packages" / "available"' in text


def test_openapi_export_script_imports_apps_package_from_repo_root() -> None:
    text = OPENAPI_EXPORT_SCRIPT_PATH.read_text(encoding="utf-8")
    assert "from dev.backend.main import app" in text
    assert "sys.path.insert(0, str(ROOT))" in text


