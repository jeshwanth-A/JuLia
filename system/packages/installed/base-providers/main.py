"""Base provider plugin."""

from __future__ import annotations


class NvidiaNimProvider:
    name = "nvidia_nim"
    models = [
        "deepseek-ai/deepseek-v3.2",
        "deepseek-ai/deepseek-v3.1",
        "deepseek-ai/deepseek-r1-distill-llama-8b",
        "deepseek-ai/deepseek-r1-distill-qwen-32b",
        "google/gemma-3-27b-it",
        "google/gemma-4-31b-it",
    ]

    def call(self, messages, model, tools=None, **kwargs):
        raise NotImplementedError("Provider calls are implemented in ReactAgent")

    def list_models(self):
        return list(self.models)


class OpenAIProvider:
    name = "openai"
    models = [
        "gpt-5",
        "gpt-5-mini",
        "gpt-4o",
    ]

    def call(self, messages, model, tools=None, **kwargs):
        raise NotImplementedError("Provider calls are implemented in ReactAgent")

    def list_models(self):
        return list(self.models)


def register(provider_registry):
    provider_registry.register("openai", OpenAIProvider)
    provider_registry.register("nvidia_nim", NvidiaNimProvider)


def unregister(provider_registry):
    provider_registry.unregister("openai")
    provider_registry.unregister("nvidia_nim")
