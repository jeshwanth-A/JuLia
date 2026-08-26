"""Agent contracts for definitions, adapter manifests, and runtime instances."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

try:
    from system import (
        CapabilityEnvelope,
        ProvenanceMetadata,
        enforce_capability_inheritance,
    )
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from JuLia.system import (
        CapabilityEnvelope,
        ProvenanceMetadata,
        enforce_capability_inheritance,
    )


_ADAPTER_MODES = {"embedded", "external", "fallback"}


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _normalize_adapter_mode(value: Any) -> str:
    mode = _optional_text(value) or "embedded"
    if mode == "pass_through":
        return "fallback"
    return mode


def _coerce_provenance(
    value: Any,
    *,
    default_created_by: str,
) -> ProvenanceMetadata:
    if isinstance(value, ProvenanceMetadata):
        return value
    if hasattr(value, "to_dict") and callable(getattr(value, "to_dict", None)):
        payload = value.to_dict()
        if isinstance(payload, Mapping):
            return ProvenanceMetadata(
                created_by=_optional_text(payload.get("created_by"))
                or default_created_by,
                parent_id=_optional_text(payload.get("parent_id")),
                source=_optional_text(payload.get("source")) or "local",
                version=_optional_text(payload.get("version")) or "1.0.0",
            )
    if isinstance(value, Mapping):
        return ProvenanceMetadata(
            created_by=_optional_text(value.get("created_by")) or default_created_by,
            parent_id=_optional_text(value.get("parent_id")),
            source=_optional_text(value.get("source")) or "local",
            version=_optional_text(value.get("version")) or "1.0.0",
        )
    if value is None:
        return ProvenanceMetadata(created_by=default_created_by)
    raise TypeError("provenance must be a ProvenanceMetadata, mapping, or None")


def _coerce_capability_envelope(value: Any) -> CapabilityEnvelope:
    if isinstance(value, CapabilityEnvelope):
        return CapabilityEnvelope.from_mapping(value.to_dict(include_custom=True))
    if hasattr(value, "to_dict") and callable(getattr(value, "to_dict", None)):
        try:
            payload = value.to_dict(include_custom=True)
        except TypeError:
            payload = value.to_dict()
        if isinstance(payload, Mapping):
            return CapabilityEnvelope.from_mapping(payload)
    if isinstance(value, Mapping):
        return CapabilityEnvelope.from_mapping(value)
    if value is None:
        return CapabilityEnvelope()
    raise TypeError(
        "capability_envelope must be a CapabilityEnvelope, mapping, or None"
    )


def _coerce_health(value: Any, *, default_status: str) -> Dict[str, Any]:
    payload = _mapping_to_dict(value)
    status = _optional_text(payload.get("status")) or default_status
    result: Dict[str, Any] = {
        "status": status,
        "ok": bool(
            payload.get(
                "ok",
                status
                not in {
                    "disconnected",
                    "disabled",
                    "misconfigured",
                    "unauthorized",
                    "unavailable",
                },
            )
        ),
        "details": _mapping_to_dict(payload.get("details")),
    }
    for key, raw_value in payload.items():
        token = str(key).strip()
        if not token or token in {"status", "ok", "details"}:
            continue
        result[token] = raw_value
    return result


@dataclass(frozen=True)
class AgentAdapterReference:
    """Canonical reference to an adapter type and externalized settings."""

    adapter: str
    adapter_ref: Optional[str] = None
    profile: Optional[str] = None
    settings_ref: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        adapter = _optional_text(self.adapter)
        if adapter is None:
            raise ValueError("Agent adapter cannot be empty")
        object.__setattr__(self, "adapter", adapter)
        object.__setattr__(self, "adapter_ref", _optional_text(self.adapter_ref))
        object.__setattr__(self, "profile", _optional_text(self.profile))
        object.__setattr__(self, "settings_ref", _optional_text(self.settings_ref))
        object.__setattr__(self, "metadata", _mapping_to_dict(self.metadata))

    @property
    def adapter_id(self) -> str:
        return self.adapter

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"adapter": self.adapter}
        if self.adapter_ref is not None:
            payload["adapter_ref"] = self.adapter_ref
        if self.profile is not None:
            payload["profile"] = self.profile
        if self.settings_ref is not None:
            payload["settings_ref"] = self.settings_ref
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        return payload


def _coerce_adapter_reference(
    value: Any,
    *,
    adapter: str,
    adapter_ref: Any = None,
    profile: Any = None,
    settings_ref: Any = None,
) -> AgentAdapterReference:
    if value is None:
        reference = AgentAdapterReference(adapter=adapter)
    elif isinstance(value, AgentAdapterReference):
        reference = value
    elif hasattr(value, "to_dict") and callable(getattr(value, "to_dict", None)):
        payload = value.to_dict()
        if not isinstance(payload, Mapping):
            raise TypeError(
                "adapter_reference must be an AgentAdapterReference, mapping, or None"
            )
        reference = AgentAdapterReference(
            adapter=payload.get("adapter") or payload.get("adapter_id") or adapter,
            adapter_ref=payload.get("adapter_ref"),
            profile=payload.get("profile"),
            settings_ref=payload.get("settings_ref"),
            metadata=_mapping_to_dict(payload.get("metadata")),
        )
    elif isinstance(value, Mapping):
        reference = AgentAdapterReference(
            adapter=value.get("adapter") or value.get("adapter_id") or adapter,
            adapter_ref=value.get("adapter_ref"),
            profile=value.get("profile"),
            settings_ref=value.get("settings_ref"),
            metadata=_mapping_to_dict(value.get("metadata")),
        )
    else:
        raise TypeError(
            "adapter_reference must be an AgentAdapterReference, mapping, or None"
        )

    return AgentAdapterReference(
        adapter=adapter,
        adapter_ref=_optional_text(adapter_ref) or reference.adapter_ref,
        profile=_optional_text(profile) or reference.profile,
        settings_ref=_optional_text(settings_ref) or reference.settings_ref,
        metadata=reference.metadata,
    )


@dataclass(frozen=True)
class AgentAdapterManifest:
    """Canonical manifest metadata exposed to backend and frontend consumers."""

    adapter_id: str
    label: str
    mode: str = "embedded"
    description: str = ""
    settings_schema: Dict[str, Any] = field(default_factory=dict)
    health_schema: Dict[str, Any] = field(default_factory=dict)
    capability_discovery: Dict[str, Any] = field(default_factory=dict)
    feature_flags: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        adapter_id = _optional_text(self.adapter_id)
        if adapter_id is None:
            raise ValueError("adapter_id is required")
        label = _optional_text(self.label)
        if label is None:
            raise ValueError("label is required")
        mode = _normalize_adapter_mode(self.mode)
        if mode not in _ADAPTER_MODES:
            raise ValueError("mode must be one of: embedded, external, fallback")
        object.__setattr__(self, "adapter_id", adapter_id)
        object.__setattr__(self, "label", label)
        object.__setattr__(self, "mode", mode)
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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "adapter": self.adapter_id,
            "adapter_id": self.adapter_id,
            "label": self.label,
            "mode": self.mode,
            "description": self.description,
            "settings_schema": dict(self.settings_schema),
            "health_schema": dict(self.health_schema),
            "capability_discovery": dict(self.capability_discovery),
            "feature_flags": dict(self.feature_flags),
            "metadata": dict(self.metadata),
        }


@dataclass
class AgentDefinition:
    """Canonical definition contract for registered agents."""

    agent_id: str
    name: str
    adapter: str
    description: str = ""
    capabilities: CapabilityEnvelope = field(default_factory=CapabilityEnvelope)
    enabled: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="agents.runtime")
    )
    adapter_reference: AgentAdapterReference | Mapping[str, Any] | None = field(
        default=None,
        kw_only=True,
    )
    adapter_id: Optional[str] = field(default=None, kw_only=True)
    adapter_ref: Optional[str] = field(default=None, kw_only=True)
    profile: Optional[str] = field(default=None, kw_only=True)
    settings_ref: Optional[str] = field(default=None, kw_only=True)
    adapter_profile: Optional[str] = field(default=None, kw_only=True)
    adapter_settings_ref: Optional[str] = field(default=None, kw_only=True)
    capability_envelope: CapabilityEnvelope | Mapping[str, Any] | None = field(
        default=None,
        kw_only=True,
    )
    status: str = field(default="", kw_only=True)
    health: Dict[str, Any] = field(default_factory=dict, kw_only=True)

    def __post_init__(self) -> None:
        agent_id = _optional_text(self.agent_id)
        if agent_id is None:
            raise ValueError("agent_id cannot be empty")
        adapter_id = _optional_text(self.adapter_id or self.adapter)
        if adapter_id is None:
            raise ValueError("Agent adapter cannot be empty")
        self.agent_id = agent_id
        self.name = _optional_text(self.name) or agent_id
        self.adapter = adapter_id
        self.adapter_id = adapter_id
        self.description = str(self.description or "")
        self.provenance = _coerce_provenance(
            self.provenance,
            default_created_by="agents.runtime",
        )
        if not isinstance(self.metadata, Mapping):
            raise ValueError("metadata must be an object")
        self.metadata = dict(self.metadata)
        normalized_capabilities = _coerce_capability_envelope(
            self.capability_envelope
            if self.capability_envelope is not None
            else self.capabilities
        )
        self.capabilities = normalized_capabilities
        self.capability_envelope = normalized_capabilities
        self.adapter_reference = _coerce_adapter_reference(
            self.adapter_reference,
            adapter=adapter_id,
            adapter_ref=self.adapter_ref,
            profile=self.profile or self.adapter_profile,
            settings_ref=self.settings_ref or self.adapter_settings_ref,
        )
        self.adapter_ref = self.adapter_reference.adapter_ref
        self.profile = self.adapter_reference.profile
        self.settings_ref = self.adapter_reference.settings_ref
        self.adapter_profile = self.adapter_reference.profile
        self.adapter_settings_ref = self.adapter_reference.settings_ref
        fallback_status = "enabled" if self.enabled else "disabled"
        existing_health_status = _optional_text(
            _mapping_to_dict(self.health).get("status")
        )
        self.status = (
            _optional_text(self.status) or existing_health_status or fallback_status
        )
        self.health = _coerce_health(self.health, default_status=self.status)

    def to_dict(self) -> Dict[str, Any]:
        capabilities_payload = self.capabilities.to_dict(include_custom=True)
        adapter_reference_payload = self.adapter_reference
        if not isinstance(adapter_reference_payload, AgentAdapterReference):
            adapter_reference_payload = _coerce_adapter_reference(
                adapter_reference_payload,
                adapter=self.adapter,
                adapter_ref=self.adapter_ref,
                profile=self.profile,
                settings_ref=self.settings_ref,
            )
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "adapter": self.adapter,
            "adapter_id": self.adapter_id,
            "adapter_ref": self.adapter_ref,
            "adapter_reference": adapter_reference_payload.to_dict(),
            "profile": self.profile,
            "settings_ref": self.settings_ref,
            "description": self.description,
            "capabilities": capabilities_payload,
            "capability_envelope": dict(capabilities_payload),
            "enabled": bool(self.enabled),
            "status": self.status,
            "health": dict(self.health),
            "metadata": dict(self.metadata),
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class AgentInstance:
    """Runtime shape for an instantiated agent session."""

    instance_id: str
    definition_id: str
    capabilities: CapabilityEnvelope
    creator_id: Optional[str] = None
    parent_instance_id: Optional[str] = None
    status: str = "active"
    runtime_state: Dict[str, Any] = field(default_factory=dict)
    checkpoints: list[Dict[str, Any]] = field(default_factory=list)
    pause_state: Dict[str, Any] = field(default_factory=dict)
    budget_spent_usd: float = 0.0
    approval_history: list[Dict[str, Any]] = field(default_factory=list)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="agents.runtime")
    )

    def __post_init__(self) -> None:
        self.provenance = _coerce_provenance(
            self.provenance,
            default_created_by="agents.runtime",
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "definition_id": self.definition_id,
            "capabilities": self.capabilities.to_dict(include_custom=True),
            "creator_id": self.creator_id,
            "parent_instance_id": self.parent_instance_id,
            "status": self.status,
            "runtime_state": dict(self.runtime_state),
            "checkpoints": list(self.checkpoints),
            "pause_state": dict(self.pause_state),
            "budget_spent_usd": float(self.budget_spent_usd),
            "approval_history": list(self.approval_history),
            "provenance": self.provenance.to_dict(),
        }


def enforce_child_capability_inheritance(
    creator: CapabilityEnvelope,
    child: CapabilityEnvelope,
) -> None:
    """Enforce that a child agent cannot exceed creator permissions."""

    enforce_capability_inheritance(creator, child)


__all__ = [
    "AgentAdapterManifest",
    "AgentAdapterReference",
    "AgentDefinition",
    "AgentInstance",
    "enforce_child_capability_inheritance",
]
