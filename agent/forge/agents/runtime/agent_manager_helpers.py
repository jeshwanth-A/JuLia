"""Runtime manager for agent registration and lifecycle operations."""

from __future__ import annotations

# ruff: noqa: F401 - split helper module re-exports names for mixin star imports.

from collections.abc import Iterator, Mapping
from inspect import Parameter, signature
from typing import Any, Dict, Optional
from uuid import uuid4

from ..adapter_contract import (
    AgentAdapter,
    adapter_runtime_identity,
    healthcheck,
    is_agent_adapter,
    validate_settings,
)
from ..contracts import (
    AgentAdapterReference,
    AgentAdapterManifest,
    AgentDefinition,
    enforce_child_capability_inheritance,
)
from .adapter_registry import AdapterRegistry
from .attachment_store import AgentAttachmentStore

try:
    from system import CapabilityEnvelope, ProvenanceMetadata
    from system.collaboration.policy_engine import CollaborationPolicyEngine
    from system.contracts import (
        CollaborationPolicy,
        TurnInjectionPayload,
        merge_personalization_context,
    )
    from system.kernel.audit import (
        is_sensitive_field,
        normalize_adapter_health,
        sanitize_sensitive_data,
        summarize_for_audit,
    )
    from system.settings.settings_registry import SettingsRegistry
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from JuLia.system import CapabilityEnvelope, ProvenanceMetadata
    from JuLia.system.collaboration.policy_engine import CollaborationPolicyEngine
    from JuLia.system.contracts import (
        CollaborationPolicy,
        TurnInjectionPayload,
        merge_personalization_context,
    )
    from JuLia.system.kernel.audit import (
        is_sensitive_field,
        normalize_adapter_health,
        sanitize_sensitive_data,
        summarize_for_audit,
    )
    from JuLia.system.settings.settings_registry import SettingsRegistry


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _clone_capabilities(capabilities: CapabilityEnvelope) -> CapabilityEnvelope:
    return CapabilityEnvelope.from_mapping(capabilities.to_dict(include_custom=True))


def _adapter_reference_from_definition(
    definition: AgentDefinition,
) -> AgentAdapterReference:
    reference = definition.adapter_reference
    if isinstance(reference, AgentAdapterReference):
        return reference
    if isinstance(reference, Mapping):
        metadata = reference.get("metadata")
        return AgentAdapterReference(
            adapter=reference.get("adapter")
            or reference.get("adapter_id")
            or definition.adapter,
            adapter_ref=reference.get("adapter_ref"),
            profile=reference.get("profile"),
            settings_ref=reference.get("settings_ref"),
            metadata=dict(metadata) if isinstance(metadata, dict) else {},
        )
    return AgentAdapterReference(
        adapter=definition.adapter,
        adapter_ref=definition.adapter_ref,
        profile=definition.profile,
        settings_ref=definition.settings_ref,
    )


def _clone_definition(
    definition: AgentDefinition, *, enabled: Optional[bool] = None
) -> AgentDefinition:
    effective_enabled = bool(definition.enabled if enabled is None else enabled)
    status = str(definition.status)
    if status in {"", "enabled", "disabled"}:
        status = "enabled" if effective_enabled else "disabled"
    health = dict(definition.health)
    if health.get("status") in {None, "", "enabled", "disabled"}:
        health["status"] = status
        health["ok"] = effective_enabled
    return AgentDefinition(
        agent_id=str(definition.agent_id),
        name=str(definition.name),
        adapter=str(definition.adapter),
        description=str(definition.description),
        capabilities=_clone_capabilities(definition.capabilities),
        enabled=effective_enabled,
        metadata=dict(definition.metadata),
        provenance=definition.provenance,
        adapter_reference=definition.adapter_reference,
        status=status,
        health=health,
    )


def _settings_payload_from_definition(definition: AgentDefinition) -> Dict[str, Any]:
    payload: Dict[str, Any] = {}
    reference = _adapter_reference_from_definition(definition)
    if reference.adapter_ref is not None:
        payload["adapter_ref"] = reference.adapter_ref
    if reference.profile is not None:
        payload["profile"] = reference.profile
    if reference.settings_ref is not None:
        payload["settings_ref"] = reference.settings_ref
    return payload


def _canonical_settings_ref(definition: AgentDefinition) -> str:
    existing = _optional_text(definition.settings_ref)
    if existing is not None:
        return existing
    return f"settings://agents/{definition.adapter}/{definition.agent_id}"


def _inline_adapter_settings(reference: AgentAdapterReference) -> Dict[str, Any]:
    settings = reference.metadata.get("settings")
    if isinstance(settings, dict):
        return dict(settings)
    return {}


def _clean_adapter_reference_metadata(reference: AgentAdapterReference) -> Dict[str, Any]:
    metadata = dict(reference.metadata)
    metadata.pop("settings", None)
    return metadata


def _context_value(context: Any, key: str, default: Any = None) -> Any:
    if context is None:
        return default
    if isinstance(context, Mapping):
        return context.get(key, default)
    return getattr(context, key, default)


def _context_with_updates(context: Any, **updates: Any) -> Any:
    if context is None:
        return dict(updates)
    if isinstance(context, Mapping):
        merged = dict(context)
        merged.update(updates)
        return merged
    for key, value in updates.items():
        setattr(context, key, value)
    return context


def _call_adapter_method(
    adapter: AgentAdapter, method_name: str, **kwargs: Any
) -> None:
    method = getattr(adapter, method_name)
    try:
        parameters = signature(method).parameters.values()
    except (TypeError, ValueError):
        method(**kwargs)
        return

    if any(parameter.kind == Parameter.VAR_KEYWORD for parameter in parameters):
        method(**kwargs)
        return

    allowed = {
        parameter.name
        for parameter in parameters
        if parameter.kind in {Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY}
    }
    filtered = {key: value for key, value in kwargs.items() if key in allowed}
    method(**filtered)


__all__ = [
    name
    for name in globals()
    if name
    not in {
        "__annotations__",
        "__builtins__",
        "__cached__",
        "__doc__",
        "__file__",
        "__loader__",
        "__name__",
        "__package__",
        "__spec__",
    }
]

