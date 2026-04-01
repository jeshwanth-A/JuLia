"""Base tools plugin."""

from __future__ import annotations

_ADDED = []


def register(tool_registry):
    manager = getattr(tool_registry, "manager", tool_registry)
    before = set(getattr(manager, "registry", {}).keys())
    manager.register_builtin_tools()
    after = set(getattr(manager, "registry", {}).keys())

    global _ADDED
    _ADDED = sorted(after - before)


def unregister(tool_registry):
    global _ADDED
    manager = getattr(tool_registry, "manager", tool_registry)
    for name in list(_ADDED):
        manager.unregister(name)
    _ADDED = []
