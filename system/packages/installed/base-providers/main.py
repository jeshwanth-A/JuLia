"""Base provider plugin."""

from __future__ import annotations


class NvidiaNimProvider:
    name = "nvidia_nim"
    models = ["deepseek-ai/deepseek-v3.2"]

    def call(self, messages, model, tools=None, **kwargs):
        raise NotImplementedError("Provider calls are implemented in ReactAgent")

    def list_models(self):
        return list(self.models)


class CodexLbProvider:
    name = "codex_lb"
    models = [
        "gpt-5.4",
        "gpt-5.3-codex",
        "gpt-5.3-codex-spark",
    ]

    def call(self, messages, model, tools=None, **kwargs):
        raise NotImplementedError("Provider calls are implemented in ReactAgent")

    def list_models(self):
        return list(self.models)


def register(provider_registry):
    provider_registry.register("codex_lb", CodexLbProvider)
    provider_registry.register("nvidia_nim", NvidiaNimProvider)


def unregister(provider_registry):
    provider_registry.unregister("codex_lb")
    provider_registry.unregister("nvidia_nim")
