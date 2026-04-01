"""Base card plugin.

Desktop card widgets were removed with the GUI layer. Keep the plugin
loadable as a no-op for compatibility with existing settings.
"""

from __future__ import annotations


def register(card_registry):
    return None


def unregister(card_registry):
    return None
