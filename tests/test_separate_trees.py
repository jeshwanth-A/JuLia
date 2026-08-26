"""The three products do not share Python packages."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_fora_letter_path_does_not_import_forge():
    adapter = (ROOT / "harness" / "fora" / "host_adapter.py").read_text(encoding="utf-8")
    service = (ROOT / "harness" / "fora" / "backend" / "services" / "agent_service.py").read_text(
        encoding="utf-8"
    )
    assert "agent.forge" not in adapter
    assert "from agent.forge" not in service
    assert "from harness.fora.host_letter import" in adapter
    assert "from harness.fora.host_letter import" in service


def test_forge_server_does_not_put_fora_on_sys_path():
    text = (ROOT / "agent" / "forge" / "forge_server.py").read_text(encoding="utf-8")
    assert 'harness" / "fora' not in text
    assert "harness/fora" not in text


def test_kind_homes_exist_and_dev_shim_is_gone():
    assert (ROOT / "harness" / "fora" / "scripts" / "dev.py").is_file()
    assert (ROOT / "harness" / "foracli" / "package.json").is_file()
    assert (ROOT / "agent" / "forge" / "forge_server.py").is_file()
    assert (ROOT / "engine" / "opencode" / "serve.ts").is_file()
    assert not (ROOT / "dev").exists()
    assert not (ROOT / "agents").exists()
    assert not (ROOT / "tools").exists()
    assert not (ROOT / "system").exists()
