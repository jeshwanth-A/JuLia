"""Base models plugin."""

from __future__ import annotations

from models import Chair, Shelf, Table


def register(model_registry):
    model_registry.register("chair", Chair)
    model_registry.register("table", Table)
    model_registry.register("shelf", Shelf)


def unregister(model_registry):
    model_registry.unregister("chair")
    model_registry.unregister("table")
    model_registry.unregister("shelf")
