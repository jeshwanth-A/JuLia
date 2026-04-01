"""Base router plugin."""

from __future__ import annotations

from system.kernel.model_router import ModelRouter


class ManualRouter(ModelRouter):
    def __init__(self, presets=None, active_model=None):
        super().__init__(presets=presets, routing_mode="manual", active_model=active_model)


class AutoClassifyRouter(ModelRouter):
    def __init__(self, presets=None, active_model=None):
        super().__init__(presets=presets, routing_mode="automatic", active_model=active_model)



def register(router_registry):
    router_registry.register("default", ModelRouter)
    router_registry.register("manual", ManualRouter)
    router_registry.register("automatic", AutoClassifyRouter)


def unregister(router_registry):
    router_registry.unregister("default")
    router_registry.unregister("manual")
    router_registry.unregister("automatic")
