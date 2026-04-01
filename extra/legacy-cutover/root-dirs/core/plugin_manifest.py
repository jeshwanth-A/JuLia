"""Compatibility wrapper for PluginManifest system move."""

from __future__ import annotations

from system.packages.plugin_manifest import (
    PLUGIN_ID_PATTERN,
    PLUGIN_TYPES,
    SETTING_TYPES,
    PluginManifest,
)

__all__ = ["PluginManifest", "PLUGIN_TYPES", "SETTING_TYPES", "PLUGIN_ID_PATTERN"]
