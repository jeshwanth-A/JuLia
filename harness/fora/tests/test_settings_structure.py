from __future__ import annotations

from system.settings.settings_registry import SettingsRegistry


def test_get_set_with_defaults(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")

    defaults = registry.load()
    assert (
        defaults["core"]["font_family"] == SettingsRegistry.CORE_DEFAULTS["font_family"]
    )
    assert (
        defaults["core"]["font_family_content"]
        == SettingsRegistry.CORE_DEFAULTS["font_family_content"]
    )
    assert (
        defaults["core"]["font_family_code"]
        == SettingsRegistry.CORE_DEFAULTS["font_family_code"]
    )
    assert defaults["core"]["font_size"] == 18
    assert defaults["core"]["font_size_query"] == 18
    assert defaults["core"]["font_size_response"] == 18
    assert defaults["security"]["email_otp_on_login"] is False
    assert defaults["security"]["signup_email_otp_required"] is True
    assert defaults["plugin"]["tools"]["max_iterations"] == 5
    assert defaults["plugin"]["tools"]["capability_selection"] == [
        "use_existing_tools",
        "create_tools",
    ]
    assert defaults["plugin"]["router"]["active_model"] == "gpt-5"
    assert defaults["plugin"]["router"]["presets"]["reasoning"] == "gpt-5"
    assert defaults["plugin"]["loop"]["control_policy"] == "forge_chooses"
    assert defaults["plugin"]["loop"]["continuation_mode"] == "reply_once"
    assert defaults["plugin"]["loop"]["complete_timeout_seconds"] == 300

    registry.set("plugin.tools.max_iterations", 7)
    assert registry.get("plugin.tools.max_iterations") == 7


def test_normalization_clamps_out_of_range_values(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "core.font_size": 999,
            "core.font_size_query": 999,
            "core.font_size_response": 1,
            "plugin.tools.max_iterations": 0,
            "plugin.tools.execution_mode": "local_files",
            "plugin.router.mode": "unexpected",
            "plugin.loop.query_mode": "user_choose",
            "plugin.loop.complete_timeout_seconds": 12,
        },
    )

    assert normalized["core"]["font_size"] == 30
    assert normalized["core"]["font_size_query"] == 30
    assert normalized["core"]["font_size_response"] == 8
    assert normalized["plugin"]["tools"]["max_iterations"] == 1
    assert normalized["plugin"]["tools"]["capability_selection"] == [
        "use_existing_tools"
    ]
    assert "execution_mode" not in normalized["plugin"]["tools"]
    assert normalized["plugin"]["router"]["mode"] == "manual"
    assert normalized["plugin"]["loop"]["control_policy"] == "i_choose"
    assert normalized["plugin"]["loop"]["complete_timeout_seconds"] == 60
    assert "query_mode" not in normalized["plugin"]["loop"]


def test_empty_capability_selection_is_valid_text_only_mode(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "plugin.tools.capability_selection": [],
        },
    )

    assert normalized["plugin"]["tools"]["capability_selection"] == []


def test_compaction_options_drive_agent_memory_legacy_settings(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "plugin.tools.compaction.auto": False,
            "plugin.tools.summarize_memory": True,
            "plugin.memory.window_size": 12,
        },
    )

    assert normalized["plugin"]["tools"]["summarize_memory"] is False
    assert normalized["plugin"]["memory"]["strategy"] == "sliding_window"

    legacy = registry.to_legacy(normalized)
    assert legacy["agent_summarize_memory"] is False
    assert legacy["max_history_messages"] == 12

    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "plugin.tools.compaction.auto": True,
            "plugin.tools.summarize_memory": True,
            "plugin.memory.window_size": 18,
        },
    )

    legacy = registry.to_legacy(normalized)
    assert legacy["agent_summarize_memory"] is True
    assert legacy["max_history_messages"] == 18


def test_generic_provider_settings_are_preserved_and_normalized(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "plugin.providers.active": ["groq", "google"],
            "plugin.providers.groq.api_key": " groq-key ",
            "plugin.providers.groq.base_url": " https://example.invalid/openai/v1 ",
            "plugin.providers.google.api_key": "google-key",
        },
    )

    providers = normalized["plugin"]["providers"]
    assert providers["active"] == ["groq"]
    assert providers["groq"]["api_key"] == "groq-key"
    assert providers["groq"]["base_url"] == "https://example.invalid/openai/v1"
    assert "google" not in providers
    for provider_id in ("mistral", "openrouter", "xai", "together"):
        assert providers[provider_id] == {"api_key": "", "base_url": ""}

    legacy = registry.to_legacy(normalized)
    assert legacy["groq_api_key"] == "groq-key"
    assert legacy["groq_base_url"] == "https://example.invalid/openai/v1"


def test_task_routing_headings_default_and_normalize(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")

    defaults = registry.load()
    headings = defaults["plugin"]["loop"]["routing_headings"]

    assert headings == SettingsRegistry.DEFAULT_TASK_ROUTING_HEADINGS

    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "plugin.loop.routing_headings": [
                {
                    "name": "Frontend",
                    "default_model": "openai/gpt-5",
                    "guidance": "Focus on workspace UX.",
                },
                {"name": "frontend", "default_model": "openai/gpt-5-mini"},
                {"name": "Backend", "default_model": ""},
                {"name": "", "default_model": "openai/gpt-5"},
            ]
        },
    )

    assert normalized["plugin"]["loop"]["routing_headings"] == [
        {
            "name": "Frontend",
            "default_model": "openai/gpt-5",
            "guidance": "Focus on workspace UX.",
        },
        {"name": "Backend", "default_model": "openai/gpt-5"},
    ]


def test_secret_masking_redacts_sensitive_values() -> None:
    payload = {
        "plugin": {
            "providers": {
                "nvidia_nim": {"api_key": "nvidia-secret"},
                "netmind_nim": {"api_key": "netmind-secret"},
            }
        },
        "safe_value": "visible",
    }

    redacted = SettingsRegistry.redact_for_logging(payload)

    assert redacted["plugin"]["providers"]["nvidia_nim"]["api_key"] == "***REDACTED***"
    assert redacted["plugin"]["providers"]["netmind_nim"]["api_key"] == "***REDACTED***"
    assert redacted["safe_value"] == "visible"


def test_view_settings_snapshot_uses_canonical_setting_paths(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    payload = registry.apply_overrides(
        registry.default_payload(),
        {
            "core.theme": "night",
            "plugin.loop.show_thinking": False,
            "plugin.loop.thinking_display": "expanded",
            "plugin.tools.include_viewport": False,
        },
    )

    snapshot = SettingsRegistry.view_settings_snapshot(payload)

    assert snapshot == {
        "core": {"theme": "night"},
        "loop": {"show_thinking": False, "thinking_display": "expanded"},
        "tools": {"include_viewport": False},
    }


def test_agent_settings_refs_roundtrip_by_uri_segments(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")

    registry.put_settings_by_ref(
        "settings://agents/react/agent.react",
        {"api_key": "alpha"},
    )
    registry.put_settings_by_ref(
        "settings://agents/react/agent/react",
        {"api_key": "beta"},
    )

    assert (
        registry.get_settings_by_ref("settings://agents/react/agent.react")["api_key"]
        == "alpha"
    )
    assert (
        registry.get_settings_by_ref("settings://agents/react/agent/react")["api_key"]
        == "beta"
    )


def test_load_migrates_legacy_agent_attachments_settings(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    registry.path.write_text(
        """
{
  "core": {"font_family": "Cascadia Mono", "font_size": 15, "accent_color": "#4e9ec7", "theme": "julia"},
  "plugins": {"enabled": [], "disabled": [], "active_preset": "preset-default"},
  "plugin": {"tools": {}, "memory": {}, "router": {}, "loop": {}, "providers": {}},
  "agent_attachments": {"settings": {"agents": {"react": {"local": {"api_key": "legacy"}}}}}
}
""".strip(),
        encoding="utf-8",
    )

    payload = registry.load()

    assert payload["agent_settings"]["entries"]["agents"]["react"]["local"] == {
        "api_key": "legacy"
    }
