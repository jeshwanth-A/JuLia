from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
DEV_WRAPPER_PATH = ROOT / "dev" / "scripts" / "dev.py"


def _load_dev_wrapper():
    spec = importlib.util.spec_from_file_location("dev_wrapper", DEV_WRAPPER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_api_dev_reload_ignores_generated_runtime_and_package_paths() -> None:
    dev_wrapper = _load_dev_wrapper()

    reload_args = dev_wrapper.BACKEND_RELOAD_ARGS

    assert reload_args.count("--reload-dir") == 4
    assert "dev/backend" in reload_args
    assert "agents" in reload_args
    assert "system" in reload_args
    assert "tools" in reload_args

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
        ROOT / "system" / "packages" / "available",
    }.issubset(excluded_paths)

    api_spec = dev_wrapper._command_specs()["api"][0]
    display_command = api_spec.display_command
    actual_command = api_spec.command_factory()

    for pattern in excluded_patterns:
        assert pattern in display_command
        assert pattern in actual_command
