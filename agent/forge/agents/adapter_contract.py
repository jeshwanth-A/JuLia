"""Shared contract helpers for pluggable agent adapters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import (
    Any,
    Dict,
    Optional,
    Protocol,
    TypeAlias,
    TypeGuard,
    runtime_checkable,
)

from .contracts import AgentAdapterManifest


AgentResponse: TypeAlias = Any


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _optional_bool(value: Any) -> Optional[bool]:
    if value is None:
        return None
    return bool(value)


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


@dataclass(frozen=True)
class AdapterDescription:
    """Compatibility metadata projection for adapter manifests."""

    adapter: Optional[str] = None
    display_name: Optional[str] = None
    label: Optional[str] = None
    description: str = ""
    mode: Optional[str] = None
    supports_streaming: Optional[bool] = None
    supports_tool_calling: Optional[bool] = None
    runtime_binding_key: Optional[str] = None
    settings_schema: Dict[str, Any] = field(default_factory=dict)
    health_schema: Dict[str, Any] = field(default_factory=dict)
    capability_discovery: Dict[str, Any] = field(default_factory=dict)
    feature_flags: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "description": self.description,
            "metadata": dict(self.metadata),
        }
        if self.adapter is not None:
            payload["adapter"] = self.adapter
        if self.display_name is not None:
            payload["display_name"] = self.display_name
        if self.label is not None:
            payload["label"] = self.label
        if self.mode is not None:
            payload["mode"] = self.mode
        if self.supports_streaming is not None:
            payload["supports_streaming"] = self.supports_streaming
        if self.supports_tool_calling is not None:
            payload["supports_tool_calling"] = self.supports_tool_calling
        if self.runtime_binding_key is not None:
            payload["runtime_binding_key"] = self.runtime_binding_key
        if self.settings_schema:
            payload["settings_schema"] = dict(self.settings_schema)
        if self.health_schema:
            payload["health_schema"] = dict(self.health_schema)
        if self.capability_discovery:
            payload["capability_discovery"] = dict(self.capability_discovery)
        if self.feature_flags:
            payload["feature_flags"] = dict(self.feature_flags)
        return payload


@dataclass(frozen=True)
class AdapterHealth:
    """Canonical health payload returned by runtime adapters."""

    ok: bool
    status: str = "unknown"
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": bool(self.ok),
            "status": str(self.status),
            "details": dict(self.details),
        }


AdapterHealthStatus = AdapterHealth


@runtime_checkable
class AgentAdapter(Protocol):
    """Minimum runtime contract every agent adapter must satisfy."""

    def respond(self, query: str, context: Any) -> AgentResponse: ...

    def get_health(self) -> Any: ...

    def get_manifest(self) -> Any: ...

    def get_settings_schema(self) -> Dict[str, Any]: ...

    def is_native(self) -> bool: ...

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any: ...

    def bind_runtime(self, **kwargs: Any) -> None: ...

    def update_config(self, **kwargs: Any) -> None: ...

    def get_budget_snapshot(self) -> Dict[str, Any]: ...


def is_agent_adapter(candidate: object) -> TypeGuard[AgentAdapter]:
    """Return whether a runtime object satisfies the adapter contract."""

    required_callables = (
        "respond",
        "get_health",
        "get_manifest",
        "get_settings_schema",
        "is_native",
        "run_tool",
        "bind_runtime",
        "update_config",
        "get_budget_snapshot",
    )
    if not all(callable(getattr(candidate, name, None)) for name in required_callables):
        return False
    return True


def _coerce_manifest(payload: Any) -> AgentAdapterManifest:
    if isinstance(payload, AgentAdapterManifest):
        return payload
    if hasattr(payload, "to_dict") and callable(getattr(payload, "to_dict", None)):
        payload = payload.to_dict()
    if isinstance(payload, Mapping):
        metadata = _mapping_to_dict(payload.get("metadata"))
        display_name = _optional_text(payload.get("display_name"))
        if display_name is not None:
            metadata.setdefault("display_name", display_name)
        supports_streaming = _optional_bool(payload.get("supports_streaming"))
        if supports_streaming is not None:
            metadata.setdefault("supports_streaming", supports_streaming)
        supports_tool_calling = _optional_bool(payload.get("supports_tool_calling"))
        if supports_tool_calling is not None:
            metadata.setdefault("supports_tool_calling", supports_tool_calling)
        runtime_binding_key = _optional_text(payload.get("runtime_binding_key"))
        if runtime_binding_key is not None:
            metadata.setdefault("runtime_binding_key", runtime_binding_key)
        native_implementation = _optional_bool(payload.get("native_implementation"))
        if native_implementation is not None:
            metadata.setdefault("native_implementation", native_implementation)
        adapter_id = (
            _optional_text(payload.get("adapter_id"))
            or _optional_text(payload.get("adapter"))
            or "unknown"
        )
        label = (
            _optional_text(payload.get("label")) or display_name or adapter_id.title()
        )
        return AgentAdapterManifest(
            adapter_id=adapter_id,
            label=label,
            mode=_optional_text(payload.get("mode")) or "embedded",
            description=str(payload.get("description") or ""),
            settings_schema=_mapping_to_dict(payload.get("settings_schema")),
            health_schema=_mapping_to_dict(payload.get("health_schema")),
            capability_discovery=_mapping_to_dict(payload.get("capability_discovery")),
            feature_flags=_mapping_to_dict(payload.get("feature_flags")),
            metadata=metadata,
        )
    raise TypeError("get_manifest() must return a mapping or AgentAdapterManifest")


def _coerce_description(payload: Any) -> Optional[AdapterDescription]:
    if payload is None:
        return None
    if isinstance(payload, AdapterDescription):
        return payload
    try:
        manifest = _coerce_manifest(payload)
    except TypeError:
        if isinstance(payload, Mapping):
            return AdapterDescription(
                adapter=_optional_text(payload.get("adapter")),
                display_name=_optional_text(payload.get("display_name")),
                label=_optional_text(payload.get("label")),
                description=str(payload.get("description") or ""),
                mode=_optional_text(payload.get("mode")),
                supports_streaming=_optional_bool(payload.get("supports_streaming")),
                supports_tool_calling=_optional_bool(
                    payload.get("supports_tool_calling")
                ),
                runtime_binding_key=_optional_text(payload.get("runtime_binding_key")),
                settings_schema=_mapping_to_dict(payload.get("settings_schema")),
                health_schema=_mapping_to_dict(payload.get("health_schema")),
                capability_discovery=_mapping_to_dict(
                    payload.get("capability_discovery")
                ),
                feature_flags=_mapping_to_dict(payload.get("feature_flags")),
                metadata=_mapping_to_dict(payload.get("metadata")),
            )
        raise
    metadata = dict(manifest.metadata)
    return AdapterDescription(
        adapter=manifest.adapter_id,
        display_name=_optional_text(metadata.get("display_name")),
        label=manifest.label,
        description=manifest.description,
        mode=manifest.mode,
        supports_streaming=_optional_bool(
            metadata.get("supports_streaming")
            if metadata.get("supports_streaming") is not None
            else manifest.feature_flags.get("supports_streaming")
        ),
        supports_tool_calling=_optional_bool(
            metadata.get("supports_tool_calling")
            if metadata.get("supports_tool_calling") is not None
            else manifest.feature_flags.get("supports_tool_calling")
        ),
        runtime_binding_key=_optional_text(metadata.get("runtime_binding_key")),
        settings_schema=dict(manifest.settings_schema),
        health_schema=dict(manifest.health_schema),
        capability_discovery=dict(manifest.capability_discovery),
        feature_flags=dict(manifest.feature_flags),
        metadata=metadata,
    )


def _coerce_health_status(payload: Any) -> Optional[AdapterHealth]:
    if payload is None:
        return None
    if isinstance(payload, AdapterHealth):
        return payload
    if hasattr(payload, "to_dict") and callable(getattr(payload, "to_dict", None)):
        payload = payload.to_dict()
    if isinstance(payload, Mapping):
        return AdapterHealth(
            ok=bool(payload.get("ok")),
            status=str(payload.get("status") or "unknown"),
            details=_mapping_to_dict(payload.get("details")),
        )
    raise TypeError("get_health() must return a mapping or AdapterHealth")


def get_manifest(adapter: AgentAdapter) -> AgentAdapterManifest:
    """Return manifest metadata for a live adapter."""

    getter = getattr(adapter, "get_manifest", None)
    if callable(getter):
        return _coerce_manifest(getter())
    describer = getattr(adapter, "describe_adapter", None)
    if callable(describer):
        return _coerce_manifest(describer())
    adapter_id = _optional_text(getattr(adapter, "adapter", None)) or "unknown"
    return AgentAdapterManifest(adapter_id=adapter_id, label=adapter_id.title())


def describe_adapter(adapter: AgentAdapter) -> Optional[AdapterDescription]:
    """Return compatibility adapter metadata when available."""

    describer = getattr(adapter, "describe_adapter", None)
    if callable(describer):
        return _coerce_description(describer())
    return _coerce_description(get_manifest(adapter))


def get_settings_schema(adapter: AgentAdapter) -> Dict[str, Any]:
    """Return the adapter-specific JSON schema for settings."""

    getter = getattr(adapter, "get_settings_schema", None)
    if callable(getter):
        payload = getter()
        return _mapping_to_dict(payload)
    manifest = get_manifest(adapter)
    return dict(manifest.settings_schema)


def validate_settings(adapter: AgentAdapter, settings: Dict[str, Any]) -> Any:
    """Validate adapter settings when the adapter exposes a validator."""

    validator = getattr(adapter, "validate_settings", None)
    if not callable(validator):
        return None
    return validator(dict(settings))


def get_health(adapter: AgentAdapter) -> AdapterHealth:
    """Return normalized health information for a live adapter."""

    getter = getattr(adapter, "get_health", None)
    if callable(getter):
        status = _coerce_health_status(getter())
        if status is not None:
            return status
    checker = getattr(adapter, "healthcheck", None)
    if callable(checker):
        status = _coerce_health_status(checker())
        if status is not None:
            return status
    return AdapterHealth(ok=True, status="unknown", details={})


def healthcheck(adapter: AgentAdapter) -> Optional[AdapterHealth]:
    """Compatibility helper for legacy healthcheck call sites."""

    return get_health(adapter)


def adapter_is_native(adapter: AgentAdapter) -> bool:
    """Return whether an adapter runs its own orchestration loop."""

    checker = getattr(adapter, "is_native", None)
    if callable(checker):
        return bool(checker())
    manifest = get_manifest(adapter)
    native = manifest.metadata.get("native_implementation")
    if native is not None:
        return bool(native)
    return str(manifest.mode).strip().lower() != "fallback"


def supports_streaming(adapter: AgentAdapter) -> bool:
    """Return whether an adapter advertises streaming support."""

    explicit = getattr(adapter, "supports_streaming", None)
    if explicit is not None:
        return bool(explicit)
    description = describe_adapter(adapter)
    if description is None or description.supports_streaming is None:
        return False
    return bool(description.supports_streaming)


def supports_tool_calling(adapter: AgentAdapter) -> bool:
    """Return whether an adapter advertises tool-calling support."""

    explicit = getattr(adapter, "supports_tool_calling", None)
    if explicit is not None:
        return bool(explicit)
    description = describe_adapter(adapter)
    if description is None or description.supports_tool_calling is None:
        return False
    return bool(description.supports_tool_calling)


def adapter_runtime_identity(adapter: AgentAdapter) -> int | str:
    """Return a stable identity used to deduplicate shared runtime bindings."""

    description = describe_adapter(adapter)
    if description is not None and description.runtime_binding_key:
        return f"runtime:{description.runtime_binding_key}"

    shared_runtime = getattr(adapter, "fallback_agent", None)
    if shared_runtime is not None:
        return id(shared_runtime)
    return id(adapter)


__all__ = [
    "AdapterDescription",
    "AdapterHealth",
    "AdapterHealthStatus",
    "AgentAdapter",
    "AgentResponse",
    "adapter_is_native",
    "adapter_runtime_identity",
    "describe_adapter",
    "get_health",
    "get_manifest",
    "get_settings_schema",
    "healthcheck",
    "is_agent_adapter",
    "supports_streaming",
    "supports_tool_calling",
    "validate_settings",
]
