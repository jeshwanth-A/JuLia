from __future__ import annotations

import inspect
from pathlib import Path

from agents.runtime.agent_manager import AgentManager
from system.settings.settings_registry import SettingsRegistry
from system.storage.context_store import ContextStore, VisionAsset


def _source_name(target: object) -> str:
    source = inspect.getsourcefile(target)
    assert source is not None
    return Path(source).name


def test_phase7_settings_registry_keeps_public_facade_and_extracted_mixins() -> None:
    assert _source_name(SettingsRegistry) == "settings_registry.py"
    assert _source_name(SettingsRegistry.model_preset_defaults) == (
        "settings_registry_defaults.py"
    )
    assert _source_name(SettingsRegistry.load) == "settings_registry_storage.py"
    assert _source_name(SettingsRegistry._normalize) == "settings_registry_transform.py"


def test_phase7_agent_manager_keeps_public_facade_and_extracted_mixins() -> None:
    assert _source_name(AgentManager) == "agent_manager.py"
    assert _source_name(AgentManager._resolve_runtime_adapter) == (
        "agent_manager_support.py"
    )
    assert _source_name(AgentManager.get_brain_status) == "agent_manager_catalog.py"
    assert _source_name(AgentManager.update_agent) == "agent_manager_lifecycle.py"


def test_phase7_context_store_keeps_public_facade_and_extracted_mixins() -> None:
    assert _source_name(ContextStore) == "context_store.py"
    assert _source_name(VisionAsset) == "context_store_models.py"
    assert _source_name(ContextStore._configure_paths) == "context_store_core.py"
    assert _source_name(ContextStore.create_item) == "context_store_records.py"
    assert _source_name(ContextStore.register_file) == "context_store_assets.py"
