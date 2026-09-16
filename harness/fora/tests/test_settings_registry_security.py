from __future__ import annotations

import pytest

from system.settings.settings_registry import SettingsRegistry


def _payload_with_file_keys() -> dict:
    payload = SettingsRegistry.default_payload()
    SettingsRegistry.set_payload_value(
        payload, "plugin.providers.nvidia_nim.api_key", "file-nvidia-key"
    )
    SettingsRegistry.set_payload_value(
        payload, "plugin.providers.netmind_nim.api_key", "file-netmind-key"
    )
    return payload


def test_to_legacy_prefers_environment_provider_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _payload_with_file_keys()
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "env-nvidia-key")
    monkeypatch.setenv("NETMIND_API_KEY", "env-netmind-key")

    legacy = SettingsRegistry().to_legacy(payload)

    assert legacy["nvidia_api_key"] == "env-nvidia-key"
    assert legacy["netmind_api_key"] == "env-netmind-key"


def test_to_legacy_falls_back_to_settings_provider_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _payload_with_file_keys()
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("JULIA_NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("NETMIND_API_KEY", raising=False)
    monkeypatch.delenv("JULIA_NETMIND_API_KEY", raising=False)

    legacy = SettingsRegistry().to_legacy(payload)

    assert legacy["nvidia_api_key"] == "file-nvidia-key"
    assert legacy["netmind_api_key"] == "file-netmind-key"


def test_removed_legacy_provider_settings_do_not_appear_in_legacy_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = SettingsRegistry.default_payload()
    legacy = SettingsRegistry().to_legacy(payload)

    assert SettingsRegistry.get_payload_value(payload, "plugin.providers.active") == [
        "cliproxyapi",
        "openai",
        "nvidia_nim",
    ]
    assert not any(key.startswith("codex_") for key in legacy)
