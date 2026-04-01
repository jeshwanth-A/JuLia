"""Registry and factories for runtime agent adapters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from ..adapter_contract import (
    AgentAdapter,
    AdapterDescription,
    describe_adapter,
    healthcheck,
    is_agent_adapter,
    validate_settings,
)
from ..contracts import AgentAdapterManifest, AgentAdapterReference


AdapterFactory = Callable[..., AgentAdapter]


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _manifest_from_description(
    adapter_id: str,
    description: Optional[AdapterDescription],
) -> AgentAdapterManifest:
    token = str(adapter_id).strip().lower()
    if description is None:
        label = token.title() if token else "Unknown adapter"
        return AgentAdapterManifest(adapter_id=token, label=label)
    metadata = dict(description.metadata)
    if description.display_name is not None:
        metadata.setdefault("display_name", description.display_name)
    if description.supports_streaming is not None:
        metadata.setdefault("supports_streaming", bool(description.supports_streaming))
    if description.supports_tool_calling is not None:
        metadata.setdefault(
            "supports_tool_calling",
            bool(description.supports_tool_calling),
        )
    if description.runtime_binding_key is not None:
        metadata.setdefault("runtime_binding_key", description.runtime_binding_key)
    return AgentAdapterManifest(
        adapter_id=description.adapter or token,
        label=description.label
        or description.display_name
        or description.adapter
        or token.title()
        or "Unknown adapter",
        mode=description.mode or "embedded",
        description=description.description,
        settings_schema=dict(description.settings_schema),
        health_schema=dict(description.health_schema),
        capability_discovery=dict(description.capability_discovery),
        feature_flags=dict(description.feature_flags),
        metadata=metadata,
    )


@dataclass(frozen=True)
class AdapterProvider:
    """Factory-backed adapter provider metadata."""

    adapter_id: str
    factory: AdapterFactory
    label: str = ""
    mode: str = "embedded"
    description: str = ""
    settings_schema: Dict[str, Any] = field(default_factory=dict)
    health_schema: Dict[str, Any] = field(default_factory=dict)
    capability_discovery: Dict[str, Any] = field(default_factory=dict)
    feature_flags: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        token = _optional_text(self.adapter_id)
        if token is None:
            raise ValueError("adapter_id is required")
        object.__setattr__(self, "adapter_id", token.lower())
        if not callable(self.factory):
            raise TypeError("factory must be callable")
        object.__setattr__(self, "label", _optional_text(self.label) or token.title())
        object.__setattr__(self, "mode", _optional_text(self.mode) or "embedded")
        object.__setattr__(self, "description", str(self.description or ""))
        object.__setattr__(
            self, "settings_schema", _mapping_to_dict(self.settings_schema)
        )
        object.__setattr__(self, "health_schema", _mapping_to_dict(self.health_schema))
        object.__setattr__(
            self,
            "capability_discovery",
            _mapping_to_dict(self.capability_discovery),
        )
        object.__setattr__(self, "feature_flags", _mapping_to_dict(self.feature_flags))
        object.__setattr__(self, "metadata", _mapping_to_dict(self.metadata))

    def create(self, **kwargs: Any) -> AgentAdapter:
        adapter = self.factory(**kwargs)
        if not is_agent_adapter(adapter):
            raise TypeError(
                f"Adapter provider '{self.adapter_id}' returned an invalid adapter"
            )
        return adapter

    def manifest(self) -> AgentAdapterManifest:
        return AgentAdapterManifest(
            adapter_id=self.adapter_id,
            label=self.label,
            mode=self.mode,
            description=self.description,
            settings_schema=dict(self.settings_schema),
            health_schema=dict(self.health_schema),
            capability_discovery=dict(self.capability_discovery),
            feature_flags=dict(self.feature_flags),
            metadata=dict(self.metadata),
        )


class AdapterRegistry:
    """Runtime registry for adapter providers and factory resolution."""

    def __init__(self) -> None:
        self._providers: Dict[str, AdapterProvider] = {}

    def register_provider(self, provider: AdapterProvider) -> AdapterProvider:
        token = str(provider.adapter_id).strip().lower()
        if not token:
            raise ValueError("adapter_id is required")
        self._providers[token] = provider
        return provider

    def register(
        self,
        adapter_id: str,
        *,
        factory: AdapterFactory,
        label: str = "",
        mode: str = "embedded",
        description: str = "",
        settings_schema: Optional[Dict[str, Any]] = None,
        health_schema: Optional[Dict[str, Any]] = None,
        capability_discovery: Optional[Dict[str, Any]] = None,
        feature_flags: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AdapterProvider:
        return self.register_provider(
            AdapterProvider(
                adapter_id=adapter_id,
                factory=factory,
                label=label,
                mode=mode,
                description=description,
                settings_schema=dict(settings_schema or {}),
                health_schema=dict(health_schema or {}),
                capability_discovery=dict(capability_discovery or {}),
                feature_flags=dict(feature_flags or {}),
                metadata=dict(metadata or {}),
            )
        )

    def unregister(self, adapter_id: str) -> None:
        token = str(adapter_id).strip().lower()
        if not token:
            return
        self._providers.pop(token, None)

    def clear(self) -> None:
        self._providers.clear()

    def get_provider(self, adapter_id: str) -> Optional[AdapterProvider]:
        token = str(adapter_id).strip().lower()
        if not token:
            return None
        return self._providers.get(token)

    def require_provider(self, adapter_id: str) -> AdapterProvider:
        provider = self.get_provider(adapter_id)
        if provider is None:
            raise KeyError(f"Unknown adapter '{adapter_id}'")
        return provider

    def has(self, adapter_id: str) -> bool:
        return self.get_provider(adapter_id) is not None

    def create_adapter(
        self,
        adapter_id: str,
        *,
        adapter_reference: AgentAdapterReference | None = None,
        settings: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> AgentAdapter:
        provider = self.require_provider(adapter_id)
        return provider.create(
            adapter_reference=adapter_reference,
            settings=dict(settings or {}),
            **kwargs,
        )

    def get_manifest(self, adapter_id: str) -> AgentAdapterManifest:
        provider = self.require_provider(adapter_id)
        return provider.manifest()

    def list_manifests(self) -> Dict[str, AgentAdapterManifest]:
        return {
            adapter_id: provider.manifest()
            for adapter_id, provider in sorted(self._providers.items())
        }

    def get_settings_schema(self, adapter_id: str) -> Dict[str, Any]:
        manifest = self.get_manifest(adapter_id)
        return {
            "adapter_id": manifest.adapter_id,
            "settings_schema": dict(manifest.settings_schema),
            "secret_fields": list(
                manifest.metadata.get("secret_fields", [])
                if isinstance(manifest.metadata.get("secret_fields"), list)
                else []
            ),
        }

    def validate_settings(
        self,
        adapter_id: str,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Any:
        adapter = self.create_adapter(adapter_id, settings=settings)
        return validate_settings(adapter, dict(settings or {}))

    def get_health(
        self,
        adapter_id: str,
        *,
        adapter: AgentAdapter | None = None,
        settings: Optional[Dict[str, Any]] = None,
        adapter_reference: AgentAdapterReference | None = None,
    ) -> Dict[str, Any]:
        target = adapter or self.create_adapter(
            adapter_id,
            adapter_reference=adapter_reference,
            settings=settings,
        )
        status = healthcheck(target)
        if status is None:
            return {"ok": True, "status": "unknown", "details": {}}
        return status.to_dict()

    def manifest_from_adapter(
        self,
        adapter_id: str,
        adapter: AgentAdapter,
    ) -> AgentAdapterManifest:
        provider = self.get_provider(adapter_id)
        description = describe_adapter(adapter)
        if description is not None:
            return _manifest_from_description(adapter_id, description)
        if provider is not None:
            return provider.manifest()
        return AgentAdapterManifest(adapter_id=adapter_id, label=adapter_id.title())


__all__ = [
    "AdapterProvider",
    "AdapterRegistry",
]
