from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
DEV_WRAPPER_PATH = ROOT / "harness" / "fora" / "scripts" / "dev.py"


def _load_dev_wrapper():
    spec = importlib.util.spec_from_file_location("dev_wrapper", DEV_WRAPPER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_api_dev_reload_ignores_generated_runtime_and_package_paths(monkeypatch) -> None:
    # Reload is off by default (an agent editing the backend would kill its own
    # run); this test checks the flags used when it is turned on.
    monkeypatch.setenv("FORGE_API_RELOAD", "1")
    dev_wrapper = _load_dev_wrapper()

    reload_args = dev_wrapper.BACKEND_RELOAD_ARGS

    assert reload_args.count("--reload-dir") == 4
    assert "harness/fora/backend" in reload_args
    assert "agent/forge/agents" in reload_args
    assert "harness/fora/system" in reload_args
    assert "harness/fora/tools" in reload_args

    excluded_patterns = {
        reload_args[index + 1]
        for index, arg in enumerate(reload_args)
        if arg == "--reload-exclude"
    }
    assert not any("*" in pattern for pattern in excluded_patterns)

    excluded_paths = {Path(pattern).resolve() for pattern in excluded_patterns}
    assert {
        ROOT / "user",
        ROOT / "dynamic_tools",
        ROOT / "temp_scripts",
        ROOT / "harness" / "fora" / "system" / "packages" / "available",
    }.issubset(excluded_paths)

    api_spec = dev_wrapper._command_specs()["api"][0]
    display_command = api_spec.display_command
    actual_command = api_spec.command_factory()

    for pattern in excluded_patterns:
        assert pattern in display_command
        assert pattern in actual_command


def test_dev_wrapper_exposes_dev_publish_stacks_and_legacy_aliases() -> None:
    dev_wrapper = _load_dev_wrapper()

    specs = dev_wrapper._command_specs()

    for task in ("dev", "publish", "forge", "production", "desktop"):
        assert task in specs
        assert len(specs[task]) == 2

    dev_api, dev_web = specs["dev"]
    assert dev_api.extra_env["JULIA_ENV"] == "dev"
    assert dev_api.extra_env["JULIA_PERSISTENCE_MODE"] == "sqlite"
    assert dev_api.extra_env["JULIA_SQLITE_DB_PATH"].endswith("forge-dev.db")
    assert dev_web.extra_env["NEXT_PUBLIC_FORGE_RUNTIME_MODE"] == "dev"
    assert dev_web.extra_env["NEXT_PUBLIC_FORGE_MODE_SWITCHER"] == "true"
    assert dev_web.extra_env["NEXT_PUBLIC_JULIA_DEV_MODE"] == "true"
    assert dev_web.extra_env["NEXT_PUBLIC_JULIA_DESKTOP_MODE"] == "false"
    assert dev_web.extra_env["NEXT_PUBLIC_FORGEFORA_SELF_DEV"] == "false"

    publish_api, publish_web = specs["publish"]
    assert publish_api.extra_env["JULIA_ENV"] == "desktop"
    assert publish_api.extra_env["JULIA_AUTH_MODE"] == "none"
    assert publish_api.extra_env["JULIA_PERSISTENCE_MODE"] == "sqlite"
    assert publish_api.extra_env["JULIA_SQLITE_DB_PATH"].endswith("forge-publish.db")
    assert (
        publish_api.extra_env["JULIA_SQLITE_DB_PATH"]
        != dev_api.extra_env["JULIA_SQLITE_DB_PATH"]
    )
    assert publish_web.extra_env["NEXT_PUBLIC_FORGE_RUNTIME_MODE"] == "publish"
    assert publish_web.extra_env["NEXT_PUBLIC_JULIA_DESKTOP_MODE"] == "true"
    assert publish_web.extra_env["NEXT_PUBLIC_FORGEFORA_SELF_DEV"] == "false"

    forge_api, forge_web = specs["forge"]
    assert forge_api.extra_env["JULIA_ENV"] == "dev"
    assert forge_api.extra_env["JULIA_FORGE_SELF_DEV_MODE"] == "1"
    assert forge_web.extra_env["NEXT_PUBLIC_FORGE_RUNTIME_MODE"] == "dev"
    assert forge_web.extra_env["NEXT_PUBLIC_FORGEFORA_SELF_DEV"] == "true"


def test_dev_wrapper_fora_for_fora_uses_workshop_db(monkeypatch) -> None:
    monkeypatch.setenv("JULIA_FORA_FOR_FORA", "1")
    dev_wrapper = _load_dev_wrapper()
    specs = dev_wrapper._command_specs()
    forge_api, _forge_web = specs["forge"]
    assert forge_api.extra_env["JULIA_SQLITE_DB_PATH"].endswith("forge-foraoffora.db")

    production_api, production_web = specs["production"]
    assert production_api.extra_env["JULIA_ENV"] == "desktop"
    assert production_web.extra_env["NEXT_PUBLIC_FORGE_RUNTIME_MODE"] == "publish"
    assert production_web.extra_env["NEXT_PUBLIC_JULIA_DEV_MODE"] == "false"

    desktop_api, desktop_web = specs["desktop"]
    assert desktop_api.extra_env["JULIA_ENV"] == "desktop"
    assert desktop_api.extra_env["JULIA_AUTH_MODE"] == "none"
    assert desktop_api.extra_env["JULIA_PERSISTENCE_MODE"] == "sqlite"
    assert desktop_web.extra_env["NEXT_PUBLIC_FORGE_RUNTIME_MODE"] == "publish"
    assert desktop_web.extra_env["NEXT_PUBLIC_JULIA_DESKTOP_MODE"] == "true"


def test_api_and_web_specs_have_listener_preflight() -> None:
    dev_wrapper = _load_dev_wrapper()
    api_spec = dev_wrapper._api_command_spec()
    web_spec = dev_wrapper._web_command_spec()
    assert callable(api_spec.preflight)
    assert callable(web_spec.preflight)
    assert api_spec.preflight == dev_wrapper._prepare_api_dev
    assert web_spec.preflight == dev_wrapper._prepare_web_dev


def test_clean_api_task_dry_run_and_execution(monkeypatch, capsys) -> None:
    dev_wrapper = _load_dev_wrapper()
    code = dev_wrapper.main(["clean-api", "--dry-run"])
    assert code == 0
    captured = capsys.readouterr()
    assert "Would stop backend listeners on port" in captured.out

    stopped: list[tuple[int, str]] = []
    monkeypatch.setattr(
        dev_wrapper,
        "_stop_port_listeners",
        lambda port, label: stopped.append((port, label)),
    )
    code = dev_wrapper.main(["clean-api"])
    assert code == 0
    assert stopped == [(dev_wrapper.BACKEND_PORT, "backend")]


def test_port_listener_pids_ss_parsing(monkeypatch) -> None:
    dev_wrapper = _load_dev_wrapper()
    monkeypatch.setattr(dev_wrapper.os, "name", "posix")
    monkeypatch.setattr(dev_wrapper.shutil, "which", lambda cmd: "/usr/bin/ss" if cmd == "ss" else None)

    class DummyCompleted:
        stdout = 'LISTEN 0 2048 0.0.0.0:8000 0.0.0.0:* users:(("python",pid=12345,fd=13))\n'

    monkeypatch.setattr(dev_wrapper.subprocess, "run", lambda *args, **kwargs: DummyCompleted())
    pids = dev_wrapper._port_listener_pids(8000)
    assert pids == [12345]


def test_port_listener_pids_fuser_fallback_ignores_port_token(monkeypatch) -> None:
    dev_wrapper = _load_dev_wrapper()
    monkeypatch.setattr(dev_wrapper.os, "name", "posix")

    def mock_which(cmd: str):
        if cmd == "fuser":
            return "/usr/bin/fuser"
        return None

    monkeypatch.setattr(dev_wrapper.shutil, "which", mock_which)

    class DummyCompleted:
        stdout = " 99881\n"
        stderr = "8000/tcp:\n"

    monkeypatch.setattr(dev_wrapper.subprocess, "run", lambda *args, **kwargs: DummyCompleted())
    pids = dev_wrapper._port_listener_pids(8000)
    assert pids == [99881]

