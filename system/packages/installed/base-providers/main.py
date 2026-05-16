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


class OpenAICompatibleProvider:
    name = ""
    models = []

    def call(self, messages, model, tools=None, **kwargs):
        raise NotImplementedError("Provider calls are implemented in ReactAgent")

    def list_models(self):
        return list(self.models)


class GroqProvider(OpenAICompatibleProvider):
    name = "groq"


class MistralProvider(OpenAICompatibleProvider):
    name = "mistral"


class OpenRouterProvider(OpenAICompatibleProvider):
    name = "openrouter"


class XaiProvider(OpenAICompatibleProvider):
    name = "xai"


class TogetherProvider(OpenAICompatibleProvider):
    name = "together"


def register(provider_registry):
    provider_registry.register("openai", OpenAIProvider)
    provider_registry.register("nvidia_nim", NvidiaNimProvider)
    provider_registry.register("groq", GroqProvider)
    provider_registry.register("mistral", MistralProvider)
    provider_registry.register("openrouter", OpenRouterProvider)
    provider_registry.register("xai", XaiProvider)
    provider_registry.register("together", TogetherProvider)


def unregister(provider_registry):
    provider_registry.unregister("openai")
    provider_registry.unregister("nvidia_nim")
    provider_registry.unregister("groq")
    provider_registry.unregister("mistral")
    provider_registry.unregister("openrouter")
    provider_registry.unregister("xai")
    provider_registry.unregister("together")
