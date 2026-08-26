"""Provider registry, fallback sequencing, and model mapping."""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Tuple

import requests

from .base import LLMResponse, ProviderAdapter, ProviderCredentials
from .credential_resolver import (
    normalize_provider_id,
    resolve_provider_key,
    scoped_engine_directory,
)
from .cliproxy_catalog import CLIPROXY_PROVIDER_ID, list_cliproxy_models
from .cliproxy_provider import CliproxyProvider
from .engine_provider import EngineProvider
from .dev_provider import is_dev_execution
from .grok_build_provider import (
    GROK_BUILD_DEFAULT_MODEL,
    GROK_BUILD_PROVIDER_ID,
    GrokBuildProvider,
    list_grok_build_models,
    session_auth_available,
)
from .nvidia_provider import (
    GENERIC_OPENAI_COMPATIBLE_DISPLAY_NAMES,
    GenericOpenAIProvider,
    NVIDIA_MODEL_PREFIXES,
    NVIDIA_MODELS,
    NvidiaProvider,
)
from .openai_provider import OPENAI_MODELS, OpenAIProvider
from .proxy_provider import ProxyProvider
from .tool_capabilities import (
    UNKNOWN,
    ProviderToolCapability,
    capability_from_opencode_metadata,
    native_tools_capability,
    text_only_capability,
    text_tool_protocol_capability,
)

FALLBACK_CHAIN = ["gpt-5", "gpt-5-mini"]
LEGACY_REMOVED_MODELS: set[str] = set()

AVAILABILITY_ERROR_MARKERS = (
    "api key is required",
    "invalid api key",
    "authentication",
    "unauthorized",
    "forbidden",
    "insufficient_quota",
    "rate limit",
    "connection error",
    "connection refused",
    "all connection attempts failed",
    "timed out",
    "timeout",
    "proxy unavailable",
    "service unavailable",
    "temporarily unavailable",
    "could not be reached",
    "name or service not known",
    "nodename nor servname",
    "failed to establish a new connection",
    "proxy api key is required",
    "proxy http error",
)


class ProviderRegistry:
    """Manages provider instances and executes provider fallback."""

    def __init__(
        self,
        *,
        settings_getter: Callable[[str, Any], Any],
        proxy_base_url: str = "http://localhost:8080",
        proxy_api_key: str = "",
        legacy_nvidia_api_key: str = "",
    ):
        self._settings_getter = settings_getter
        self.proxy_base_url = proxy_base_url
        self.proxy_api_key = proxy_api_key
        self.legacy_nvidia_api_key = legacy_nvidia_api_key
        self._providers: Dict[str, ProviderAdapter] = {}
        self._engine_provider_catalog: Dict[str, Any] | None = None

    def update_runtime_config(
        self,
        *,
        proxy_base_url: str = "",
        proxy_api_key: str = "",
        legacy_nvidia_api_key: str = "",
    ) -> None:
        if proxy_base_url:
            self.proxy_base_url = proxy_base_url
        self.proxy_api_key = proxy_api_key
        self.legacy_nvidia_api_key = legacy_nvidia_api_key
        self._providers.pop("proxy", None)
        self._providers.pop("nvidia_nim", None)
        self._providers.pop(CLIPROXY_PROVIDER_ID, None)
        self._providers.pop(GROK_BUILD_PROVIDER_ID, None)

    def call_with_fallback(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_overrides: Dict[str, Any] | None = None,
        session_id: str = "",
    ) -> LLMResponse:
        requested_model = (
            str((session_overrides or {}).get("selected_model_token") or model).strip()
            or str(model).strip()
        )
        hinted_provider, _resolved_model = self.split_provider_scoped_model(
            requested_model
        )
        strict_provider_scope = bool(hinted_provider)
        chain = (
            [requested_model]
            if strict_provider_scope
            else [requested_model]
            + [candidate for candidate in FALLBACK_CHAIN if candidate != requested_model]
        )
        last_error: Exception | None = None
        for candidate in chain:
            try:
                response = self.call_single(
                    messages=messages,
                    model=candidate,
                    tools=tools,
                    timeout_seconds=timeout_seconds,
                    session_id=session_id,
                )
                response.model = response.model or candidate
                return response
            except Exception as exc:
                last_error = exc
                if strict_provider_scope:
                    raise
                if self.is_availability_error(exc):
                    continue
                raise
        if last_error is not None:
            raise last_error
        raise RuntimeError("No compatible model provider is configured.")

    def call_single(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_id: str = "",
    ) -> LLMResponse:
        hinted_provider, resolved_model = self.split_provider_scoped_model(model)
        strict_provider_scope = bool(hinted_provider)
        last_error: Exception | None = None
        provider_sequence = (
            [hinted_provider]
            if strict_provider_scope
            else self.provider_sequence_for_model(model)
        )
        for provider_id in provider_sequence:
            try:
                provider = self.get_provider(provider_id)
                provider_model = self.model_for_request(
                    provider_id,
                    resolved_model,
                    strict_provider_scope=strict_provider_scope,
                )
                capability = self.resolve_provider_tool_capability(
                    provider_id,
                    model=provider_model,
                    provider=provider,
                )
                provider_tools = (
                    tools
                    if (
                        capability.receives_native_schemas
                        or capability.text_tool_protocol
                    )
                    else []
                )
                return provider.call(
                    messages=messages,
                    model=provider_model,
                    tools=provider_tools,
                    timeout_seconds=timeout_seconds,
                    session_id=session_id,
                )
            except Exception as exc:
                last_error = exc
                if strict_provider_scope:
                    raise
                if self.is_availability_error(exc):
                    continue
                continue
        if last_error is not None:
            raise last_error
        raise RuntimeError("No compatible model provider is configured.")

    def get_provider(self, provider_id: str) -> ProviderAdapter:
        normalized = normalize_provider_id(provider_id)
        existing = self._providers.get(normalized)
        if existing is not None:
            return existing
        if normalized == "openai":
            provider = OpenAIProvider(settings_getter=self._settings_getter)
        elif normalized == "nvidia_nim":
            provider = NvidiaProvider(
                settings_getter=self._settings_getter,
                legacy_api_key=self.legacy_nvidia_api_key,
            )
        elif normalized == "netmind_nim":
            provider = NvidiaProvider(
                settings_getter=self._settings_getter,
                provider_id="netmind_nim",
                display_name="NetMind",
                default_base_url="",
            )
        elif normalized == "proxy":
            provider = ProxyProvider(
                base_url=self.proxy_base_url,
                api_key=self.proxy_api_key,
                settings_getter=self._settings_getter,
            )
        elif normalized == CLIPROXY_PROVIDER_ID:
            provider = CliproxyProvider(settings_getter=self._settings_getter)
        elif normalized == GROK_BUILD_PROVIDER_ID:
            provider = GrokBuildProvider(settings_getter=self._settings_getter)
        elif normalized == "dev":
            from .dev_provider import DevProvider

            provider = DevProvider(settings_getter=self._settings_getter)
        elif normalized in GenericOpenAIProvider.KNOWN_BASE_URLS:
            provider = GenericOpenAIProvider(
                provider_id=normalized,
                display_name=GENERIC_OPENAI_COMPATIBLE_DISPLAY_NAMES.get(
                    normalized, normalized.capitalize()
                ),
                base_url=GenericOpenAIProvider.KNOWN_BASE_URLS[normalized],
                settings_getter=self._settings_getter,
            )
        else:
            provider = EngineProvider(
                provider_id=normalized,
                display_name=self._display_name_for_provider(normalized),
                settings_getter=self._settings_getter,
            )
        self._providers[normalized] = provider
        return provider

    def resolve_active_provider_ids(self) -> Tuple[List[str], bool]:
        sentinel = object()
        raw = self._settings_getter("plugin.providers.active", sentinel)
        explicit = raw is not sentinel
        if raw is sentinel:
            raw = ["openai", "nvidia_nim"]
        raw_items = raw if isinstance(raw, list) else [raw]
        tokens: List[str] = []
        for item in raw_items:
            normalized = normalize_provider_id(item)
            if normalized and normalized not in tokens:
                tokens.append(normalized)
        return (tokens or ["openai", "nvidia_nim"], explicit)

    def provider_sequence_for_model(self, model: str) -> List[str]:
        providers: List[str] = []

        hinted_provider, resolved_model = self.split_provider_scoped_model(model)
        if hinted_provider and hinted_provider != "proxy":
            self._append_provider_once(providers, hinted_provider)

        model_token = resolved_model or str(model).strip()
        # Pin clear Grok model ids to the SuperGrok subscription path (and
        # CLIProxy fallback) before generic active providers. Otherwise OpenAI
        # remaps unknown ids like grok-4.5 onto gpt-5.
        is_grok_token = model_token.startswith("grok-")
        if is_grok_token and not hinted_provider:
            if session_auth_available():
                self._append_provider_once(providers, GROK_BUILD_PROVIDER_ID)
            self._append_provider_once(providers, CLIPROXY_PROVIDER_ID)

        active_provider_ids, has_explicit_active_providers = (
            self.resolve_active_provider_ids()
        )
        for provider_id in active_provider_ids:
            if provider_id != "proxy":
                self._append_provider_once(providers, provider_id)

        if model_token in NVIDIA_MODELS or model_token.startswith(
            NVIDIA_MODEL_PREFIXES
        ):
            self._append_provider_once(providers, "nvidia_nim")
        if (
            not is_grok_token
            and model_token in set(list_cliproxy_models(prefer_live=False))
        ):
            self._append_provider_once(providers, CLIPROXY_PROVIDER_ID)

        discovery_map = {
            "openai": lambda: bool(
                resolve_provider_key(
                    "openai",
                    os.getenv("OPENAI_API_KEY"),
                    legacy_key=self._settings_getter(
                        "plugin.providers.openai.api_key", ""
                    ),
                )
            ),
            "nvidia_nim": lambda: bool(
                resolve_provider_key(
                    "nvidia_nim",
                    os.getenv("NVIDIA_NIM_API_KEY"),
                    os.getenv("NVIDIA_API_KEY"),
                    os.getenv("JULIA_NVIDIA_API_KEY"),
                    legacy_key=self.legacy_nvidia_api_key
                    or self._settings_getter(
                        "plugin.providers.nvidia_nim.api_key", ""
                    ),
                )
            ),
            "netmind_nim": lambda: bool(
                resolve_provider_key(
                    "netmind_nim",
                    os.getenv("NETMIND_API_KEY"),
                    os.getenv("JULIA_NETMIND_API_KEY"),
                    legacy_key=self._settings_getter(
                        "plugin.providers.netmind_nim.api_key", ""
                    ),
                )
            ),
        }
        for auto_prov in GenericOpenAIProvider.KNOWN_BASE_URLS:
            discovery_map.setdefault(
                auto_prov,
                lambda p=auto_prov: bool(
                    resolve_provider_key(
                        p,
                        os.getenv(f"{p.upper()}_API_KEY"),
                        legacy_key=self._settings_getter(
                            f"plugin.providers.{p}.api_key", ""
                        ),
                    )
                ),
            )

        if not has_explicit_active_providers:
            for candidate_id, has_key_fn in discovery_map.items():
                if candidate_id in providers:
                    continue
                try:
                    if has_key_fn():
                        self._append_provider_once(providers, candidate_id)
                except Exception:
                    pass

        # Prefer official Grok Build SuperGrok session when present, then
        # CLIProxyAPI for other OAuth-backed models (Claude/Gemini/etc.).
        if session_auth_available():
            self._append_provider_once(providers, GROK_BUILD_PROVIDER_ID)
        if is_dev_execution():
            self._append_provider_once(providers, CLIPROXY_PROVIDER_ID)
            self._append_provider_once(providers, "dev")
        else:
            try:
                if list_cliproxy_models(prefer_live=True):
                    self._append_provider_once(providers, CLIPROXY_PROVIDER_ID)
            except Exception:
                pass

        self._append_provider_once(providers, "proxy")
        return providers

    def resolve_model_tool_capability(self, model: str) -> ProviderToolCapability:
        hinted_provider, resolved_model = self.split_provider_scoped_model(model)
        provider_id = hinted_provider
        if not provider_id:
            sequence = self.provider_sequence_for_model(model)
            provider_id = sequence[0] if sequence else ""
        if not provider_id:
            return text_only_capability(
                provider_id="",
                model=resolved_model or str(model or "").strip(),
                protocol=UNKNOWN,
                verified=False,
            )
        provider_model = self.model_for_request(
            provider_id,
            resolved_model,
            strict_provider_scope=bool(hinted_provider),
        )
        return self.resolve_provider_tool_capability(
            provider_id,
            model=provider_model,
        )

    def resolve_provider_tool_capability(
        self,
        provider_id: str,
        *,
        model: str = "",
        provider: ProviderAdapter | None = None,
    ) -> ProviderToolCapability:
        normalized = normalize_provider_id(provider_id)
        if not normalized:
            return text_only_capability(
                provider_id="",
                model=model,
                protocol=UNKNOWN,
                verified=False,
            )
        adapter = provider
        credentials: ProviderCredentials | None = None
        try:
            adapter = adapter or self.get_provider(normalized)
            credentials = adapter.resolve_credentials()
        except Exception:
            credentials = None

        metadata = self._opencode_model_metadata_for(normalized, model)
        metadata_capability = capability_from_opencode_metadata(
            provider_id=normalized,
            model=model,
            model_metadata=metadata,
            available=bool(
                credentials
                and (credentials.is_connected or credentials.api_key or credentials.access_token)
            ),
            native_schema_eligible=self._native_schema_eligible_for_adapter(
                normalized, credentials
            ),
            text_protocol_eligible=self._text_tool_protocol_eligible_for_adapter(
                normalized, adapter, credentials
            ),
            native_reason=(
                "OpenCode/model metadata marks this model as tool-call capable, "
                "and this Forge adapter can pass native tool schemas."
            ),
            text_reason=(
                "OpenCode/model metadata marks this model as tool-call capable, "
                "but this Forge adapter uses strict TOOL_CALLS JSON so all "
                "workspace effects still execute through Forge."
            ),
        )
        if metadata_capability is not None:
            return metadata_capability

        if normalized == "openai":
            if (
                credentials is not None
                and credentials.auth_type == "oauth"
                and credentials.access_token
                and not credentials.api_key
            ):
                return text_tool_protocol_capability(
                    provider_id=normalized,
                    model=model,
                    available=bool(credentials.is_connected),
                    reason=(
                        "OpenAI OAuth uses the ChatGPT/Codex endpoint; Forge requests strict "
                        "TOOL_CALLS JSON instead of pretending native schemas are attached."
                    ),
                )
            return native_tools_capability(
                provider_id=normalized,
                model=model,
                available=bool(credentials and credentials.api_key),
                reason="OpenAI API-key chat completions accept native tool schemas.",
            )

        if normalized in GenericOpenAIProvider.KNOWN_BASE_URLS:
            return native_tools_capability(
                provider_id=normalized,
                model=model,
                available=bool(credentials and credentials.api_key),
                reason=(
                    "This verified OpenAI-compatible provider receives native "
                    "chat-completions tool schemas."
                ),
            )

        if normalized == CLIPROXY_PROVIDER_ID:
            return native_tools_capability(
                provider_id=normalized,
                model=model,
                available=bool(credentials and credentials.is_connected),
                reason=(
                    "CLIProxyAPI is OpenAI-compatible; Forge passes native tool "
                    "schemas and routes through the local subscription proxy."
                ),
            )

        if normalized == GROK_BUILD_PROVIDER_ID:
            return native_tools_capability(
                provider_id=normalized,
                model=model,
                available=bool(
                    credentials
                    and (credentials.is_connected or credentials.access_token)
                ),
                reason=(
                    "Grok Build subscription proxy accepts OpenAI-compatible native "
                    "tool schemas using the SuperGrok/X Premium session from `grok login`."
                ),
            )

        if normalized in {"nvidia_nim", "netmind_nim"}:
            return text_tool_protocol_capability(
                provider_id=normalized,
                model=model,
                available=bool(credentials and credentials.api_key),
                reason=(
                    "NVIDIA-compatible endpoints are kept schema-free because native "
                    "tool schemas can stall; Forge uses strict TOOL_CALLS JSON only."
                ),
            )

        if normalized == "proxy":
            return native_tools_capability(
                provider_id=normalized,
                model=model,
                available=True,
                reason="The configured proxy accepts Forge tool payloads and returns normalized tool calls.",
                verified=False,
            )

        return text_only_capability(
            provider_id=normalized,
            model=model,
            available=bool(credentials and credentials.is_connected),
            reason=(
                "Embedded-engine provider bridges are chat-only until native or text "
                "tool execution has been verified for that provider."
            ),
            verified=False,
            protocol=UNKNOWN,
        )

    def _native_schema_eligible_for_adapter(
        self,
        provider_id: str,
        credentials: ProviderCredentials | None,
    ) -> bool:
        if provider_id == "openai":
            return bool(
                credentials
                and credentials.api_key
                and not (
                    credentials.auth_type == "oauth"
                    and credentials.access_token
                    and not credentials.api_key
                )
            )
        if provider_id in GenericOpenAIProvider.KNOWN_BASE_URLS:
            return bool(credentials and credentials.api_key)
        if provider_id in {CLIPROXY_PROVIDER_ID, "proxy"}:
            return True
        return False

    def _text_tool_protocol_eligible_for_adapter(
        self,
        provider_id: str,
        adapter: ProviderAdapter | None,
        credentials: ProviderCredentials | None,
    ) -> bool:
        if provider_id in {"nvidia_nim", "netmind_nim"}:
            return True
        if provider_id == "openai":
            return bool(
                credentials
                and credentials.auth_type == "oauth"
                and credentials.access_token
                and not credentials.api_key
            )
        return isinstance(adapter, EngineProvider)

    def _opencode_model_metadata_for(
        self,
        provider_id: str,
        model: str,
    ) -> Dict[str, Any] | None:
        provider_keys = self._engine_provider_keys(provider_id)
        model_token = str(model or "").strip()
        if not provider_keys or not model_token:
            return None

        for catalog in self._engine_catalog_candidates():
            metadata = self._find_model_metadata_in_catalog(
                catalog,
                provider_keys=provider_keys,
                model=model_token,
            )
            if metadata is not None:
                return metadata
        return None

    def _engine_catalog_candidates(self) -> List[Any]:
        candidates: List[Any] = []
        for key in (
            "plugin.providers.engine.catalog",
            "plugin.providers.model_catalog",
            "plugin.providers.catalog",
        ):
            try:
                raw = self._settings_getter(key, None)
            except Exception:
                raw = None
            if raw:
                candidates.append(raw)
        if candidates:
            return candidates
        catalog = self._load_engine_provider_catalog()
        if catalog:
            candidates.append(catalog)
        return candidates

    def _load_engine_provider_catalog(self) -> Dict[str, Any]:
        if self._engine_provider_catalog is not None:
            return self._engine_provider_catalog
        self._engine_provider_catalog = {}
        try:
            engine = EngineProvider(
                provider_id="opencode",
                display_name="OpenCode",
                settings_getter=self._settings_getter,
            )
            credentials = engine.resolve_credentials()
            if not credentials.base_url:
                return self._engine_provider_catalog
            params = {}
            directory = scoped_engine_directory()
            if directory:
                params["directory"] = directory
            response = requests.get(
                f"{credentials.base_url.rstrip('/')}/provider",
                params=params or None,
                timeout=(2, 5),
            )
            if response.status_code >= 400:
                return self._engine_provider_catalog
            payload = response.json() if response.content else {}
            if isinstance(payload, dict):
                self._engine_provider_catalog = payload
        except Exception:
            self._engine_provider_catalog = {}
        return self._engine_provider_catalog

    @staticmethod
    def _engine_provider_keys(provider_id: str) -> List[str]:
        normalized = normalize_provider_id(provider_id)
        aliases = {
            "nvidia_nim": ["nvidia_nim", "nvidia"],
            "netmind_nim": ["netmind_nim", "netmind"],
            "togetherai": ["togetherai", "together"],
            "cliproxyapi": ["cliproxyapi", "cliproxy", "cli-proxy-api", "cp"],
            "grok_build": ["grok_build", "grokbuild", "grok-build", "gb"],
        }
        keys = aliases.get(normalized, [normalized])
        return [key for key in keys if key]

    @staticmethod
    def _find_model_metadata_in_catalog(
        catalog: Any,
        *,
        provider_keys: List[str],
        model: str,
    ) -> Dict[str, Any] | None:
        providers: List[Any] = []
        if isinstance(catalog, dict):
            raw_all = catalog.get("all")
            if isinstance(raw_all, list):
                providers.extend(raw_all)
            elif isinstance(raw_all, dict):
                providers.extend(raw_all.values())
            raw_providers = catalog.get("providers")
            if isinstance(raw_providers, list):
                providers.extend(raw_providers)
            elif isinstance(raw_providers, dict):
                providers.extend(raw_providers.values())
            for provider_key in provider_keys:
                direct = catalog.get(provider_key)
                if direct is not None:
                    providers.append(direct)
        elif isinstance(catalog, list):
            providers.extend(catalog)

        for provider in providers:
            if not isinstance(provider, dict):
                continue
            provider_id = str(provider.get("id") or provider.get("providerID") or "").strip()
            if provider_id and provider_id not in provider_keys:
                continue
            models = provider.get("models")
            if not isinstance(models, dict):
                continue
            direct = models.get(model)
            if isinstance(direct, dict):
                return direct
            for model_id, metadata in models.items():
                if not isinstance(metadata, dict):
                    continue
                if str(model_id).strip() == model:
                    return metadata
                if str(metadata.get("id") or "").strip() == model:
                    return metadata
                api = metadata.get("api")
                if isinstance(api, dict) and str(api.get("id") or "").strip() == model:
                    return metadata
        return None

    @staticmethod
    def _append_provider_once(providers: List[str], provider_id: str) -> None:
        token = str(provider_id).strip().lower()
        if token and token not in providers:
            providers.append(token)

    @staticmethod
    def _display_name_for_provider(provider_id: str) -> str:
        labels = {
            "anthropic": "Anthropic",
            "amazon-bedrock": "Amazon Bedrock",
            "azure": "Azure OpenAI",
            "azure-cognitive-services": "Azure Cognitive Services",
            "cerebras": "Cerebras",
            "cohere": "Cohere",
            "deepinfra": "DeepInfra",
            "google": "Google",
            "google-vertex": "Google Vertex AI",
            "google-vertex-anthropic": "Google Vertex Anthropic",
            "perplexity": "Perplexity",
            "togetherai": "Together AI",
            "v0": "v0",
            "vercel": "Vercel AI Gateway",
        }
        if provider_id in labels:
            return labels[provider_id]
        return " ".join(
            part.upper() if len(part) <= 3 else part.capitalize()
            for part in provider_id.replace("_", "-").split("-")
            if part
        )

    @staticmethod
    def model_for_request(
        provider_id: str,
        base_model: str,
        *,
        strict_provider_scope: bool = False,
    ) -> str:
        if strict_provider_scope and str(base_model or "").strip():
            return str(base_model).strip()
        return ProviderRegistry.model_for_provider(provider_id, base_model)

    @staticmethod
    def model_for_provider(provider_id: str, base_model: str) -> str:
        normalized = normalize_provider_id(provider_id)
        openai_fallback = OPENAI_MODELS[0] if OPENAI_MODELS else "gpt-5"
        nvidia_fallback = (
            NVIDIA_MODELS[0] if NVIDIA_MODELS else "deepseek-ai/deepseek-v3.2"
        )
        if normalized == "openai":
            if not base_model:
                return openai_fallback
            if base_model in OPENAI_MODELS:
                return base_model
            return openai_fallback
        if normalized in {"nvidia_nim", "netmind_nim"}:
            if (
                not base_model
                or base_model in LEGACY_REMOVED_MODELS
                or base_model in OPENAI_MODELS
            ):
                return nvidia_fallback
            return base_model
        if normalized == "proxy" and (
            not base_model or base_model in LEGACY_REMOVED_MODELS
        ):
            return openai_fallback
        if normalized == CLIPROXY_PROVIDER_ID and (
            not base_model or base_model in LEGACY_REMOVED_MODELS
        ):
            try:
                models = list_cliproxy_models(prefer_live=False)
            except Exception:
                models = []
            return models[0] if models else "grok-4.5"
        if normalized == GROK_BUILD_PROVIDER_ID and (
            not base_model or base_model in LEGACY_REMOVED_MODELS
        ):
            try:
                models = list_grok_build_models(prefer_live=False)
            except Exception:
                models = []
            return models[0] if models else GROK_BUILD_DEFAULT_MODEL
        return base_model

    @staticmethod
    def is_availability_error(exc: Exception) -> bool:
        message = str(exc).strip().lower()
        return bool(message) and any(
            marker in message for marker in AVAILABILITY_ERROR_MARKERS
        )

    @staticmethod
    def availability_hint(exc: Exception) -> str:
        message = str(exc or "").strip().lower()
        if not message:
            return "Live provider is currently unavailable."
        if any(
            token in message
            for token in (
                "api key",
                "authentication",
                "unauthorized",
                "forbidden",
                "invalid api key",
                "401",
            )
        ):
            return "Live provider authentication failed. Check provider API key and connection settings."
        if any(token in message for token in ("rate limit", "quota", "429")):
            return "Live provider is rate limited or out of quota right now."
        return "Live provider could not be reached from this runtime."

    @staticmethod
    def split_provider_scoped_model(model: str) -> Tuple[str, str]:
        token = str(model or "").strip()
        if "/" not in token:
            return "", token

        provider_candidate, model_candidate = token.split("/", 1)
        provider_id = normalize_provider_id(provider_candidate)
        if model_candidate.strip():
            return provider_id, model_candidate.strip()
        return "", token
