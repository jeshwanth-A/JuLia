from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


DEV_PATH = Path(__file__).resolve().parents[1] / "scripts" / "dev.py"


def _load_dev():
    spec = importlib.util.spec_from_file_location("fora_scripts_dev_defaults", DEV_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_dev_api_env_uses_letter_agent():
    dev_mod = _load_dev()
    assert dev_mod.DEFAULT_DEV_API_ENV["FORA_INLINE_AGENT"] == "0"
    assert "7201" in dev_mod.DEFAULT_DEV_API_ENV["FORA_AGENT_URL"]


def test_dev_servers_bind_loopback_by_default(monkeypatch):
    monkeypatch.delenv("JULIA_DEV_BIND_HOST", raising=False)
    dev_mod = _load_dev()
    for spec in (dev_mod._api_command_spec(), dev_mod._web_command_spec()):
        argv = list(spec.command_factory())
        assert "0.0.0.0" not in argv
        assert "127.0.0.1" in argv


def test_dev_bind_host_env_override(monkeypatch):
    monkeypatch.setenv("JULIA_DEV_BIND_HOST", "0.0.0.0")
    dev_mod = _load_dev()
    assert "0.0.0.0" in list(dev_mod._api_command_spec().command_factory())
