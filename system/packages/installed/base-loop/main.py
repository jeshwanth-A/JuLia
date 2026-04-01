"""Base loop plugin."""

from __future__ import annotations


class ReactLoop:
    """Default Reason -> Act -> Observe loop marker."""

    def run(self, query, context, tool_manager, llm_caller, max_iterations):
        raise NotImplementedError("ReactLoop execution is orchestrated by ReactAgent")



def register(loop_registry):
    loop_registry.register("react", ReactLoop)


def unregister(loop_registry):
    loop_registry.unregister("react")
