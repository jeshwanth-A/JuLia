"""Runtime manager for agent registration and lifecycle operations."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from types import MethodType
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


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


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


def _is_self_recursive_respond_override(manager: "AgentManager", override: Any) -> bool:
    if not isinstance(override, MethodType):
        return False
    if getattr(override, "__self__", None) is not manager:
        return False
    return getattr(override, "__func__", None) in {
        AgentManager.respond,
        AgentManager.respond_bounded,
    }


class AgentManager:
    """Registers agents and controls active lifecycle state."""

    def __init__(
        self,
        *,
        default_agent_id: str = "agent.react",
        fallback_agent_id: str = "agent.fallback",
        adapter_registry: AdapterRegistry | None = None,
        attachment_store: AgentAttachmentStore | None = None,
        settings_registry: SettingsRegistry | None = None,
    ):
        self._definitions: Dict[str, AgentDefinition] = {}
        self._runtime_adapters: Dict[str, AgentAdapter] = {}
        self._adapters = self._runtime_adapters
        self._adapter_type_cache: Dict[str, AgentAdapter] = {}
        self._default_agent_id = str(default_agent_id).strip()
        self._fallback_agent_id = str(fallback_agent_id).strip()
        self._active_agent_id: Optional[str] = None
        self._adapter_registry = adapter_registry or AdapterRegistry()
        self._attachment_store = attachment_store
        self._settings_registry = settings_registry
        self._runtime_bindings: Dict[str, Any] = {}
        self._config_updates: Dict[str, Any] = {}

    @property
    def adapter_registry(self) -> AdapterRegistry:
        return self._adapter_registry

    @property
    def settings_registry(self) -> SettingsRegistry | None:
        return self._settings_registry

    def _resolve_settings_payload(self, definition: AgentDefinition) -> Dict[str, Any]:
        payload = _settings_payload_from_definition(definition)
        reference = _adapter_reference_from_definition(definition)
        if reference.settings_ref is not None and self._settings_registry is not None:
            stored = self._settings_registry.get_settings_by_ref(
                reference.settings_ref,
                default=None,
            )
            if stored is None:
                # Stale persisted agent definitions should degrade into honest adapter
                # health, not crash runtime bootstrap before the adapter can report it.
                self._settings_registry.put_settings_by_ref(reference.settings_ref, {})
                stored = {}
            if isinstance(stored, dict):
                payload.update(dict(stored))
        inline_settings = _inline_adapter_settings(reference)
        if inline_settings and (
            self._settings_registry is None or reference.settings_ref is None
        ):
            payload.update(inline_settings)
        return payload

    def _ensure_settings_reference(self, definition: AgentDefinition) -> None:
        reference = _adapter_reference_from_definition(definition)
        settings_ref = reference.settings_ref
        inline_settings = _inline_adapter_settings(reference)

        if self._settings_registry is not None and (
            settings_ref is not None or bool(inline_settings)
        ):
            canonical_ref = settings_ref or _canonical_settings_ref(definition)
            existing = self._settings_registry.get_settings_by_ref(
                canonical_ref,
                default=None,
            )
            merged_settings: Dict[str, Any] = {}
            if isinstance(existing, dict):
                merged_settings.update(existing)
            if inline_settings:
                merged_settings.update(inline_settings)
            self._settings_registry.put_settings_by_ref(canonical_ref, merged_settings)
            settings_ref = canonical_ref

        cleaned_reference = AgentAdapterReference(
            adapter=definition.adapter,
            adapter_ref=reference.adapter_ref,
            profile=reference.profile,
            settings_ref=settings_ref,
            metadata=_clean_adapter_reference_metadata(reference),
        )
        definition.adapter_reference = cleaned_reference
        definition.adapter_ref = cleaned_reference.adapter_ref
        definition.profile = cleaned_reference.profile
        definition.settings_ref = cleaned_reference.settings_ref
        definition.adapter_profile = cleaned_reference.profile
        definition.adapter_settings_ref = cleaned_reference.settings_ref

    def register_adapter_provider(self, provider: Any) -> Any:
        return self._adapter_registry.register_provider(provider)

    def register_adapter_type(self, adapter_id: str, **kwargs: Any) -> Any:
        return self._adapter_registry.register(adapter_id, **kwargs)

    def list_adapter_types(self) -> list[str]:
        return sorted(self._adapter_registry.list_manifests().keys())

    def _secret_fields_for_adapter(self, adapter_name: str) -> list[str]:
        token = str(adapter_name).strip().lower()
        if not token:
            return []
        try:
            if self._adapter_registry.has(token):
                manifest = self._adapter_registry.get_manifest(token)
            else:
                manifest = self.get_adapter_manifest(token)
        except Exception:
            manifest = None
        metadata = dict(getattr(manifest, "metadata", {}) or {})
        secret_fields = metadata.get("secret_fields", [])
        if not isinstance(secret_fields, list):
            return []
        return [str(item).strip() for item in secret_fields if str(item).strip()]

    def _health_from_exception(
        self,
        adapter_name: str,
        exc: Exception,
    ) -> Dict[str, Any]:
        message = str(exc).strip() or exc.__class__.__name__
        lowered = message.lower()
        if any(
            token in lowered
            for token in {"401", "403", "forbidden", "permission", "unauthorized"}
        ):
            status = "unauthorized"
        elif any(
            token in lowered
            for token in {
                "api key",
                "config",
                "credential",
                "missing",
                "misconfigured",
                "schema",
                "setting",
            }
        ):
            status = "misconfigured"
        else:
            status = "disconnected"
        return normalize_adapter_health(
            {
                "ok": False,
                "status": status,
                "details": {
                    "adapter": adapter_name,
                    "error": message,
                    "exception_type": exc.__class__.__name__,
                },
            },
            secret_fields=self._secret_fields_for_adapter(adapter_name),
        )

    def _refresh_definition_health(
        self,
        definition: AgentDefinition,
        *,
        adapter: AgentAdapter | None = None,
    ) -> AgentDefinition:
        resolved_adapter = adapter or self._runtime_adapters.get(str(definition.agent_id))
        if not definition.enabled:
            health = normalize_adapter_health(
                {
                    "ok": False,
                    "status": "disabled",
                    "details": {"adapter": definition.adapter},
                },
                secret_fields=self._secret_fields_for_adapter(definition.adapter),
            )
        else:
            health = self.get_adapter_health(
                definition.adapter,
                adapter=resolved_adapter,
            )
        definition.health = dict(health)
        definition.status = str(
            health.get("connection_state") or health.get("status") or definition.status
        )
        return definition

    def _active_capability_envelope(self) -> CapabilityEnvelope:
        active_id = self.get_active_agent_id()
        if active_id is None:
            return CapabilityEnvelope()
        definition = self._definitions.get(active_id)
        if definition is None:
            return CapabilityEnvelope()
        return _clone_capabilities(definition.capabilities)

    def _sync_runtime_boundaries(self) -> None:
        capability_envelope = self._active_capability_envelope()
        tool_manager = self._runtime_bindings.get("tool_manager")
        if tool_manager is not None:
            setter = getattr(tool_manager, "set_capability_envelope", None)
            if callable(setter):
                setter(_clone_capabilities(capability_envelope))
        view_manager = self._runtime_bindings.get("view_manager")
        if view_manager is not None:
            setter = getattr(view_manager, "set_capability_envelope", None)
            if callable(setter):
                setter(_clone_capabilities(capability_envelope))

    def _resolve_audit_actor_id(
        self,
        actor: str,
        *,
        preferred_agent_id: Optional[str] = None,
    ) -> Optional[str]:
        actor_token = str(actor or "user").strip().lower() or "user"
        if actor_token != "agent":
            return None
        explicit = _optional_text(preferred_agent_id)
        if explicit is not None:
            return explicit
        return self.get_active_agent_id()

    def _adapter_capability_envelope(
        self,
        adapter: AgentAdapter | None,
    ) -> CapabilityEnvelope | None:
        if adapter is None:
            return None
        for attribute_name in ("capability_envelope", "capabilities"):
            candidate = getattr(adapter, attribute_name, None)
            if candidate is None:
                continue
            try:
                return CapabilityEnvelope.from_mapping(
                    candidate.to_dict(include_custom=True)
                    if hasattr(candidate, "to_dict")
                    else candidate
                )
            except Exception:
                continue
        getter = getattr(adapter, "get_capability_envelope", None)
        if callable(getter):
            try:
                candidate = getter()
                return CapabilityEnvelope.from_mapping(
                    candidate.to_dict(include_custom=True)
                    if hasattr(candidate, "to_dict")
                    else candidate
                )
            except Exception:
                return None
        return None

    def _enforce_active_runtime_boundary(
        self,
        *,
        adapter: AgentAdapter | None = None,
        operation: str = "respond",
    ) -> tuple[str, AgentDefinition, AgentAdapter]:
        active_id = self.get_active_agent_id()
        if active_id is None:
            raise RuntimeError("No enabled agent is available")
        definition = self._definitions.get(active_id)
        if definition is None:
            raise RuntimeError(f"Agent definition is missing for '{active_id}'")

        self._sync_runtime_boundaries()
        runtime_adapter = adapter or self._runtime_adapters.get(active_id)
        if runtime_adapter is None:
            runtime_adapter = self._resolve_runtime_adapter(definition)
            self._runtime_adapters[active_id] = runtime_adapter

        tool_manager = self._runtime_bindings.get("tool_manager")
        getter = getattr(tool_manager, "get_capability_envelope", None)
        if callable(getter):
            try:
                runtime_envelope = getter()
                if not definition.capabilities.contains(runtime_envelope):
                    self._sync_runtime_boundaries()
                    runtime_envelope = getter()
                if not definition.capabilities.contains(runtime_envelope):
                    raise RuntimeError(
                        f"Active agent '{active_id}' exceeds its capability boundary during {operation}"
                    )
            except RuntimeError:
                raise
            except Exception:
                self._sync_runtime_boundaries()

        adapter_envelope = self._adapter_capability_envelope(runtime_adapter)
        if (
            adapter_envelope is not None
            and not definition.capabilities.contains(adapter_envelope)
        ):
            raise RuntimeError(
                f"Active agent '{active_id}' exceeds its registered capability envelope"
            )
        return active_id, definition, runtime_adapter

    def _masked_settings_value(
        self,
        value: Any,
        *,
        secret_fields: list[str],
        settings_ref: Optional[str],
        path: tuple[str, ...] = (),
    ) -> Any:
        if path and is_sensitive_field(path[-1], secret_fields=secret_fields):
            field_path = ".".join(path)
            reference = settings_ref or "inline"
            return f"<masked:{reference}#{field_path}>"
        if isinstance(value, Mapping):
            return {
                str(raw_key): self._masked_settings_value(
                    raw_value,
                    secret_fields=secret_fields,
                    settings_ref=settings_ref,
                    path=path + (str(raw_key),),
                )
                for raw_key, raw_value in value.items()
            }
        if isinstance(value, list):
            return [
                self._masked_settings_value(
                    item,
                    secret_fields=secret_fields,
                    settings_ref=settings_ref,
                    path=path,
                )
                for item in value
            ]
        return value

    def _resolve_public_settings_payload(
        self,
        definition: AgentDefinition,
    ) -> tuple[Optional[str], Dict[str, Any]]:
        reference = _adapter_reference_from_definition(definition)
        settings_ref = _optional_text(reference.settings_ref) or _optional_text(
            definition.settings_ref
        )
        if settings_ref is not None and self._settings_registry is not None:
            stored = self._settings_registry.get_settings_by_ref(
                settings_ref,
                default=None,
            )
            if isinstance(stored, dict):
                return settings_ref, dict(stored)
        inline_settings = _inline_adapter_settings(reference)
        return settings_ref, inline_settings

    def _public_definition_payload(
        self,
        definition: AgentDefinition,
        *,
        active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        safe_definition = _clone_definition(definition)
        adapter = self._runtime_adapters.get(str(safe_definition.agent_id).strip())
        self._refresh_definition_health(safe_definition, adapter=adapter)
        payload = safe_definition.to_dict()
        secret_fields = self._secret_fields_for_adapter(safe_definition.adapter)
        payload["metadata"] = sanitize_sensitive_data(
            payload.get("metadata", {}),
            secret_fields=secret_fields,
            preserve_keys=("secret_fields",),
        )
        adapter_reference_payload = dict(payload.get("adapter_reference") or {})
        adapter_metadata = dict(adapter_reference_payload.get("metadata") or {})
        adapter_metadata.pop("settings", None)
        adapter_reference_payload["metadata"] = sanitize_sensitive_data(
            adapter_metadata,
            secret_fields=secret_fields,
            preserve_keys=("secret_fields",),
        )
        payload["adapter_reference"] = adapter_reference_payload
        settings_ref, settings_payload = self._resolve_public_settings_payload(
            safe_definition
        )
        payload["settings_ref"] = settings_ref
        payload["settings_projection"] = {
            "settings_ref": settings_ref,
            "values": self._masked_settings_value(
                settings_payload,
                secret_fields=secret_fields,
                settings_ref=settings_ref,
            ),
            "secret_fields": list(secret_fields),
            "has_values": bool(settings_payload),
        }
        payload["connection_state"] = str(
            payload.get("health", {}).get("connection_state", "")
        )
        if active is not None:
            payload["active"] = bool(active)
        return payload

    def _public_manifest_payload(
        self,
        manifest: AgentAdapterManifest,
    ) -> Dict[str, Any]:
        payload = manifest.to_dict()
        secret_fields = [
            str(item).strip()
            for item in (
                manifest.metadata.get("secret_fields", [])
                if isinstance(manifest.metadata.get("secret_fields"), list)
                else []
            )
            if str(item).strip()
        ]
        payload["metadata"] = sanitize_sensitive_data(
            manifest.metadata,
            secret_fields=secret_fields,
            preserve_keys=("secret_fields",),
        )
        payload["settings_schema"] = self._safe_settings_schema(
            manifest.settings_schema,
            secret_fields=secret_fields,
        )
        return payload

    def _safe_settings_schema(
        self,
        schema: Mapping[str, Any] | Dict[str, Any],
        *,
        secret_fields: list[str],
    ) -> Dict[str, Any]:
        payload = dict(schema or {})
        properties = payload.get("properties")
        if not isinstance(properties, Mapping):
            return payload
        safe_properties: Dict[str, Any] = {}
        for raw_key, raw_value in properties.items():
            key = str(raw_key)
            property_payload = dict(raw_value) if isinstance(raw_value, Mapping) else {}
            if is_sensitive_field(key, secret_fields=secret_fields) or str(
                property_payload.get("format", "")
            ).strip().lower() == "password":
                property_payload.pop("default", None)
                property_payload["x-secret"] = True
            safe_properties[key] = property_payload
        payload["properties"] = safe_properties
        return payload

    def _audit_agent_lifecycle(
        self,
        *,
        operation: str,
        before: Dict[str, Any] | None = None,
        after: Dict[str, Any] | None = None,
        actor: str = "user",
        actor_id: Optional[str] = None,
    ) -> None:
        context_store = self._runtime_bindings.get("context_store")
        creator = str(actor or "user").strip().lower() or "user"
        audit_actor_id = self._resolve_audit_actor_id(
            creator,
            preferred_agent_id=actor_id,
        )
        if context_store is None or not hasattr(context_store, "create_action_log"):
            return
        target = dict(after or before or {})
        adapter_name = str(target.get("adapter", "") or "").strip().lower()
        secret_fields = self._secret_fields_for_adapter(adapter_name)
        safe_before = sanitize_sensitive_data(
            before or {},
            secret_fields=secret_fields,
            preserve_keys=("secret_fields",),
        )
        safe_after = sanitize_sensitive_data(
            after or {},
            secret_fields=secret_fields,
            preserve_keys=("secret_fields",),
        )
        resource_id = str(
            target.get("agent_id") or target.get("id") or target.get("name") or ""
        ).strip()
        context_store.create_action_log(
            action_type="agent_lifecycle",
            status="succeeded",
            tool_name=f"agents.{operation}",
            input_summary={
                "resource": "agents",
                "operation": operation,
                "resource_id": resource_id,
                "actor": creator,
                "actor_id": audit_actor_id,
            },
            input_payload={
                "before": summarize_for_audit(safe_before),
                "after": summarize_for_audit(safe_after),
            },
            output={
                "resource": "agents",
                "operation": operation,
                "resource_id": resource_id,
                "actor": creator,
                "actor_id": audit_actor_id,
                "before": summarize_for_audit(safe_before),
                "after": summarize_for_audit(safe_after),
            },
            provenance=ProvenanceMetadata(
                created_by="agents.runtime",
                parent_id=audit_actor_id,
                source=creator,
            ),
        )

    def _supported_adapter_ids(self) -> list[str]:
        supported = set(self._adapter_registry.list_manifests().keys())
        supported.update(
            str(definition.adapter).strip().lower()
            for definition in self._definitions.values()
            if str(definition.adapter).strip()
        )
        return sorted(supported)

    def _unsupported_adapter_error(self, adapter_name: str) -> ValueError:
        token = str(adapter_name).strip()
        supported = self._supported_adapter_ids()
        if supported:
            return ValueError(
                f"Unsupported agent adapter '{token}'. Supported adapters: "
                f"{', '.join(supported)}."
            )
        return ValueError(
            f"Unsupported agent adapter '{token}'. No adapters are registered."
        )

    def _iter_all_runtime_adapters(self) -> Iterator[AgentAdapter]:
        seen_object_ids: set[int] = set()
        for adapter in list(self._runtime_adapters.values()) + list(
            self._adapter_type_cache.values()
        ):
            marker = id(adapter)
            if marker in seen_object_ids:
                continue
            seen_object_ids.add(marker)
            yield adapter

    def _iter_unique_adapters(self) -> Iterator[AgentAdapter]:
        seen_targets = set()
        for adapter in self._iter_all_runtime_adapters():
            marker = adapter_runtime_identity(adapter)
            if marker in seen_targets:
                continue
            seen_targets.add(marker)
            yield adapter

    def _persist_state(self) -> None:
        if self._attachment_store is None:
            return
        definitions = [
            self._definitions[agent_id] for agent_id in sorted(self._definitions.keys())
        ]
        self._attachment_store.save(
            definitions=definitions,
            active_agent_id=self._active_agent_id,
        )

    def _prime_runtime_adapter(self, adapter: AgentAdapter) -> None:
        if self._runtime_bindings:
            _call_adapter_method(adapter, "bind_runtime", **self._runtime_bindings)
        if self._config_updates:
            _call_adapter_method(adapter, "update_config", **self._config_updates)

    def _runtime_binding_key_for_type(
        self,
        adapter_name: str,
        *,
        adapter: AgentAdapter | None = None,
    ) -> Optional[str]:
        token = str(adapter_name).strip().lower()
        if not token:
            return None
        if adapter is not None:
            runtime_identity = adapter_runtime_identity(adapter)
            if isinstance(runtime_identity, str) and runtime_identity.startswith(
                "runtime:"
            ):
                binding_key = runtime_identity.removeprefix("runtime:").strip()
                return binding_key or None
        if self._adapter_registry.has(token):
            manifest = self._adapter_registry.get_manifest(token)
            binding_key = _optional_text(manifest.metadata.get("runtime_binding_key"))
            if binding_key is not None:
                return binding_key
        cached = self._adapter_type_cache.get(token)
        if cached is not None and adapter is not cached:
            return self._runtime_binding_key_for_type(token, adapter=cached)
        return None

    def _adapter_type_is_shareable(
        self,
        adapter_name: str,
        *,
        adapter: AgentAdapter | None = None,
    ) -> bool:
        return self._runtime_binding_key_for_type(
            adapter_name,
            adapter=adapter,
        ) is not None

    def _shared_runtime_adapter_for_type(
        self, adapter_name: str
    ) -> Optional[AgentAdapter]:
        token = str(adapter_name).strip().lower()
        if not token:
            return None
        if not self._adapter_type_is_shareable(token):
            return None
        cached = self._adapter_type_cache.get(token)
        if cached is not None:
            return cached
        for agent_id in sorted(self._definitions.keys()):
            definition = self._definitions[agent_id]
            if str(definition.adapter).strip().lower() != token:
                continue
            adapter = self._runtime_adapters.get(agent_id)
            if adapter is not None:
                if self._adapter_type_is_shareable(token, adapter=adapter):
                    self._adapter_type_cache[token] = adapter
                return adapter
        return None

    def _resolve_runtime_adapter(
        self,
        definition: AgentDefinition,
        *,
        adapter: AgentAdapter | None = None,
    ) -> AgentAdapter:
        token = str(definition.adapter).strip().lower()
        if not token:
            raise ValueError("Agent adapter is required")
        if adapter is not None:
            if not is_agent_adapter(adapter):
                raise TypeError("Agent adapter does not satisfy the adapter contract")
            if self._adapter_type_is_shareable(token, adapter=adapter):
                self._adapter_type_cache[token] = adapter
            else:
                self._adapter_type_cache.pop(token, None)
            self._prime_runtime_adapter(adapter)
            return adapter

        shared = self._shared_runtime_adapter_for_type(token)
        if shared is not None:
            return shared

        if not self._adapter_registry.has(token):
            raise self._unsupported_adapter_error(token)

        created = self._adapter_registry.create_adapter(
            token,
            adapter_reference=_adapter_reference_from_definition(definition),
            settings=self._resolve_settings_payload(definition),
        )
        if self._adapter_type_is_shareable(token, adapter=created):
            self._adapter_type_cache[token] = created
        else:
            self._adapter_type_cache.pop(token, None)
        self._prime_runtime_adapter(created)
        return created

    def _resolve_preferred_active_id(self) -> Optional[str]:
        def _is_candidate_available(agent_id: str) -> bool:
            definition = self._definitions.get(str(agent_id).strip())
            if definition is None or not definition.enabled:
                return False
            health = self._refresh_definition_health(definition).health
            return str(health.get("connection_state", "")).strip().lower() not in {
                "disconnected",
                "misconfigured",
                "unauthorized",
            }

        if self._default_agent_id and _is_candidate_available(self._default_agent_id):
            return self._default_agent_id
        if self._fallback_agent_id and _is_candidate_available(self._fallback_agent_id):
            return self._fallback_agent_id
        for agent_id in sorted(self._definitions.keys()):
            if _is_candidate_available(agent_id):
                return agent_id
        if self._default_agent_id and self._is_enabled(self._default_agent_id):
            return self._default_agent_id
        if self._fallback_agent_id and self._is_enabled(self._fallback_agent_id):
            return self._fallback_agent_id
        for agent_id in sorted(self._definitions.keys()):
            if self._is_enabled(agent_id):
                return agent_id
        return None

    def _is_enabled(self, agent_id: str) -> bool:
        definition = self._definitions.get(str(agent_id).strip())
        return bool(definition is not None and definition.enabled)

    def _refresh_seeded_definition(
        self,
        current: AgentDefinition,
        seeded: AgentDefinition,
    ) -> AgentDefinition:
        current.name = str(seeded.name)
        current.adapter = str(seeded.adapter)
        current.description = str(seeded.description)
        current.capabilities = _clone_capabilities(seeded.capabilities)
        merged_metadata = dict(seeded.metadata)
        merged_metadata.update(dict(current.metadata))
        current.metadata = merged_metadata
        self._ensure_settings_reference(current)
        adapter = self._runtime_adapters.get(str(current.agent_id).strip())
        return self._refresh_definition_health(current, adapter=adapter)

    def load_persisted_agents(
        self,
        *,
        seed_definitions: list[AgentDefinition] | None = None,
        restore_active: bool = False,
    ) -> list[AgentDefinition]:
        self._definitions.clear()
        self._runtime_adapters.clear()
        self._adapter_type_cache.clear()
        self._active_agent_id = None

        stored_active_id: Optional[str] = None
        pruned_persisted_agents = False
        if self._attachment_store is not None:
            payload = self._attachment_store.load()
            stored_active_id = _optional_text(payload.get("active_agent_id"))
            for definition in self._attachment_store.load_definitions():
                adapter_token = str(definition.adapter).strip().lower()
                if adapter_token and not self._adapter_registry.has(adapter_token):
                    pruned_persisted_agents = True
                    continue
                self.register_agent(definition, persist=False)

        for definition in list(seed_definitions or []):
            token = str(definition.agent_id).strip()
            if token in self._definitions:
                self._refresh_seeded_definition(self._definitions[token], definition)
                continue
            self.register_agent(definition, persist=False)

        restored_active_id: Optional[str] = None
        if restore_active and stored_active_id and self._is_enabled(stored_active_id):
            stored_definition = self._definitions.get(stored_active_id)
            if stored_definition is not None:
                health = self._refresh_definition_health(stored_definition).health
                connection_state = (
                    str(health.get("connection_state", "")).strip().lower()
                )
                if connection_state not in {
                    "disconnected",
                    "misconfigured",
                    "unauthorized",
                }:
                    restored_active_id = stored_active_id
        self._active_agent_id = restored_active_id or self._resolve_preferred_active_id()

        if self._definitions or pruned_persisted_agents:
            self._persist_state()
        return [
            _clone_definition(self._definitions[agent_id])
            for agent_id in sorted(self._definitions.keys())
        ]

    def register_agent(
        self,
        definition: AgentDefinition,
        *,
        adapter: AgentAdapter | None = None,
        creator_capabilities: Optional[CapabilityEnvelope] = None,
        creator_agent_id: Optional[str] = None,
        persist: bool = True,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> AgentDefinition:
        agent_id = str(definition.agent_id).strip()
        if not agent_id:
            raise ValueError("Agent ID cannot be empty")

        if creator_agent_id is not None and str(creator_agent_id).strip():
            creator = self.get_definition(str(creator_agent_id).strip())
            if creator is None:
                raise KeyError(f"Unknown creator agent '{creator_agent_id}'")
            enforce_child_capability_inheritance(
                creator.capabilities,
                definition.capabilities,
            )

        if creator_capabilities is not None:
            enforce_child_capability_inheritance(
                creator_capabilities,
                definition.capabilities,
            )

        registered = _clone_definition(definition)
        self._ensure_settings_reference(registered)
        runtime_adapter = self._resolve_runtime_adapter(registered, adapter=adapter)
        self._refresh_definition_health(registered, adapter=runtime_adapter)
        self._definitions[agent_id] = registered
        self._runtime_adapters[agent_id] = runtime_adapter

        if registered.enabled and agent_id == self._default_agent_id:
            self._active_agent_id = agent_id
        elif self._active_agent_id is None or not self._is_enabled(
            self._active_agent_id
        ):
            self._active_agent_id = self._resolve_preferred_active_id()

        self._sync_runtime_boundaries()
        if persist:
            self._persist_state()
            self._audit_agent_lifecycle(
                operation="create",
                after=registered.to_dict(),
                actor=audit_actor,
                actor_id=audit_actor_id,
            )
        return _clone_definition(registered)

    def get_definition(self, agent_id: str) -> Optional[AgentDefinition]:
        token = str(agent_id).strip()
        if not token:
            return None
        definition = self._definitions.get(token)
        if definition is None:
            return None
        return _clone_definition(definition)

    def get_public_definition_payload(self, agent_id: str) -> Optional[Dict[str, Any]]:
        token = str(agent_id).strip()
        if not token:
            return None
        definition = self._definitions.get(token)
        if definition is None:
            return None
        return self._public_definition_payload(
            definition,
            active=token == self.get_active_agent_id(),
        )

    def serialize_definition(self, definition: AgentDefinition) -> Dict[str, Any]:
        token = str(definition.agent_id).strip()
        active_id = self.get_active_agent_id()
        if token and token in self._definitions:
            public_payload = self.get_public_definition_payload(token)
            if public_payload is not None:
                return public_payload
        return self._public_definition_payload(definition, active=token == active_id)

    def list_agents(self) -> Dict[str, Any]:
        active_id = self.get_active_agent_id()
        items = []
        for agent_id in sorted(self._definitions.keys()):
            definition = self._definitions[agent_id]
            payload = self._public_definition_payload(
                definition,
                active=agent_id == active_id,
            )
            items.append(payload)
        return {"active_agent_id": active_id, "agents": items}

    def get_active_agent_id(self) -> Optional[str]:
        if self._active_agent_id and self._is_enabled(self._active_agent_id):
            return self._active_agent_id
        self._active_agent_id = self._resolve_preferred_active_id()
        return self._active_agent_id

    def get_active_agent(self) -> AgentAdapter:
        active_id, definition, adapter = self._enforce_active_runtime_boundary(
            operation="activate"
        )
        health = self._refresh_definition_health(definition, adapter=adapter).health
        if str(health.get("connection_state", "")).strip().lower() in {
            "disconnected",
            "misconfigured",
            "unauthorized",
        }:
            raise RuntimeError(
                f"Active agent '{active_id}' is {health.get('connection_state')}"
            )
        return adapter

    def find_adapter(self, adapter_name: str) -> Optional[AgentAdapter]:
        token = str(adapter_name).strip().lower()
        if not token:
            return None
        known_type = self._adapter_registry.has(token) or any(
            str(definition.adapter).strip().lower() == token
            for definition in self._definitions.values()
        )
        for agent_id in sorted(self._definitions.keys()):
            definition = self._definitions[agent_id]
            if str(definition.adapter).strip().lower() != token:
                continue
            adapter = self._runtime_adapters.get(agent_id)
            if adapter is not None:
                return adapter
        cached = self._adapter_type_cache.get(token)
        if (
            cached is not None
            and known_type
            and self._adapter_type_is_shareable(token, adapter=cached)
        ):
            return cached
        self._adapter_type_cache.pop(token, None)
        if not self._adapter_registry.has(token):
            return None
        definition = AgentDefinition(
            agent_id=f"runtime.{token}",
            name=token,
            adapter=token,
            enabled=False,
        )
        adapter = self._resolve_runtime_adapter(definition)
        if self._adapter_type_is_shareable(token, adapter=adapter):
            self._adapter_type_cache[token] = adapter
        return adapter

    def get_adapter_manifest(self, adapter_name: str) -> Optional[AgentAdapterManifest]:
        token = str(adapter_name).strip().lower()
        if not token:
            return None
        try:
            adapter = self.find_adapter(token)
        except Exception:
            adapter = None
        if adapter is not None:
            return self._adapter_registry.manifest_from_adapter(token, adapter)
        if self._adapter_registry.has(token):
            return self._adapter_registry.get_manifest(token)
        return None

    def list_adapter_manifests(self) -> Dict[str, Any]:
        manifests: Dict[str, AgentAdapterManifest] = {}
        for token in self._supported_adapter_ids():
            manifest = self.get_adapter_manifest(token)
            if manifest is not None:
                manifests[token] = manifest
        items = []
        for token, manifest in sorted(manifests.items()):
            payload = self._public_manifest_payload(manifest)
            payload["health"] = self.get_adapter_health(token)
            payload["connection_state"] = str(
                payload["health"].get("connection_state", "")
            )
            items.append(payload)
        return {"count": len(items), "adapters": items}

    def get_adapter_settings_schema(self, adapter_name: str) -> Dict[str, Any]:
        token = str(adapter_name).strip().lower()
        manifest = self.get_adapter_manifest(token)
        if manifest is None:
            raise KeyError(f"Unknown adapter '{adapter_name}'")
        secret_fields = list(
            manifest.metadata.get("secret_fields", [])
            if isinstance(manifest.metadata.get("secret_fields"), list)
            else []
        )
        return {
            "adapter_id": manifest.adapter_id,
            "settings_schema": self._safe_settings_schema(
                manifest.settings_schema,
                secret_fields=secret_fields,
            ),
            "secret_fields": secret_fields,
        }

    def validate_adapter_settings(
        self,
        adapter_name: str,
        settings: Dict[str, Any] | None = None,
    ) -> Any:
        token = str(adapter_name).strip().lower()
        payload = settings if isinstance(settings, dict) else {}
        if self._adapter_registry.has(token):
            return self._adapter_registry.validate_settings(token, payload)
        adapter = self.find_adapter(token)
        if adapter is None:
            raise KeyError(f"Unknown adapter '{adapter_name}'")
        return validate_settings(adapter, payload)

    def get_adapter_health(
        self,
        adapter_name: str,
        *,
        adapter: AgentAdapter | None = None,
    ) -> Dict[str, Any]:
        token = str(adapter_name).strip().lower()
        if not token:
            raise KeyError(f"Unknown adapter '{adapter_name}'")
        secret_fields = self._secret_fields_for_adapter(token)
        resolved = adapter
        if resolved is None:
            try:
                resolved = self.find_adapter(token)
            except Exception as exc:
                if self._adapter_registry.has(token):
                    return self._health_from_exception(token, exc)
                raise KeyError(f"Unknown adapter '{adapter_name}'") from exc
        if resolved is None:
            if self._adapter_registry.has(token):
                return normalize_adapter_health(
                    {
                        "ok": False,
                        "status": "disconnected",
                        "details": {"adapter": token},
                    },
                    secret_fields=secret_fields,
                )
            raise KeyError(f"Unknown adapter '{adapter_name}'")
        try:
            if self._adapter_registry.has(token):
                payload = self._adapter_registry.get_health(token, adapter=resolved)
            else:
                status = healthcheck(resolved)
                payload = (
                    {"ok": True, "status": "unknown", "details": {}}
                    if status is None
                    else status.to_dict()
                )
        except Exception as exc:
            return self._health_from_exception(token, exc)
        return normalize_adapter_health(payload, secret_fields=secret_fields)

    def update_agent(
        self,
        agent_id: str,
        updates: Dict[str, Any],
        *,
        creator_capabilities: Optional[CapabilityEnvelope] = None,
        creator_agent_id: Optional[str] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> AgentDefinition:
        token = str(agent_id).strip()
        definition = self._definitions.get(token)
        if definition is None:
            raise KeyError(f"Unknown agent '{agent_id}'")
        before_payload = definition.to_dict()
        payload = dict(updates or {})
        if "agent_id" in payload and str(payload.get("agent_id", "")).strip() != token:
            raise ValueError("agent_id cannot be changed")

        name = str(payload.get("name", definition.name)).strip() or definition.name
        description = str(payload.get("description", definition.description) or "")
        metadata_raw = payload.get("metadata", definition.metadata)
        if not isinstance(metadata_raw, dict):
            raise ValueError("metadata must be an object")

        capabilities_payload = payload.get("capabilities")
        if capabilities_payload is None:
            capabilities = _clone_capabilities(definition.capabilities)
        elif isinstance(capabilities_payload, dict):
            capabilities = CapabilityEnvelope.from_mapping(capabilities_payload)
        else:
            raise ValueError("capabilities must be an object")

        if creator_agent_id is not None and str(creator_agent_id).strip():
            creator = self.get_definition(str(creator_agent_id).strip())
            if creator is None:
                raise KeyError(f"Unknown creator agent '{creator_agent_id}'")
            enforce_child_capability_inheritance(creator.capabilities, capabilities)

        if creator_capabilities is not None:
            enforce_child_capability_inheritance(creator_capabilities, capabilities)

        enabled = (
            bool(payload.get("enabled"))
            if "enabled" in payload
            else bool(definition.enabled)
        )
        adapter_name = str(payload.get("adapter", definition.adapter)).strip().lower()
        if not adapter_name:
            raise ValueError("adapter is required")
        if (
            not self._adapter_registry.has(adapter_name)
            and self.find_adapter(adapter_name) is None
        ):
            raise self._unsupported_adapter_error(adapter_name)

        previous_adapter = self._runtime_adapters.get(token)
        adapter_reference_payload = payload.get(
            "adapter_reference", definition.adapter_reference
        )
        status = str(payload.get("status", definition.status) or definition.status)
        if "status" not in payload and status in {"", "enabled", "disabled"}:
            status = "enabled" if enabled else "disabled"
        health = dict(payload.get("health", definition.health) or definition.health)
        if "health" not in payload and health.get("status") in {
            None,
            "",
            "enabled",
            "disabled",
        }:
            health["status"] = status
            health["ok"] = enabled

        updated = AgentDefinition(
            agent_id=token,
            name=name,
            adapter=adapter_name,
            description=description,
            capabilities=capabilities,
            enabled=enabled,
            metadata=dict(metadata_raw),
            provenance=definition.provenance,
            adapter_reference=adapter_reference_payload,
            adapter_ref=payload.get("adapter_ref", definition.adapter_ref),
            profile=payload.get("profile", definition.profile),
            settings_ref=payload.get("settings_ref", definition.settings_ref),
            status=status,
            health=health,
        )
        self._ensure_settings_reference(updated)

        if (
            previous_adapter is not None
            and adapter_name == str(definition.adapter).strip().lower()
            and self._adapter_type_is_shareable(
                adapter_name,
                adapter=previous_adapter,
            )
        ):
            runtime_adapter = previous_adapter
        else:
            runtime_adapter = self._resolve_runtime_adapter(updated)
        self._refresh_definition_health(updated, adapter=runtime_adapter)

        self._definitions[token] = updated
        self._runtime_adapters[token] = runtime_adapter
        if self._active_agent_id == token and not updated.enabled:
            next_active = self._resolve_preferred_active_id()
            if next_active is None:
                self._definitions[token] = definition
                if previous_adapter is not None:
                    self._runtime_adapters[token] = previous_adapter
                raise RuntimeError("Cannot disable the last enabled agent")
            self._active_agent_id = next_active
        elif self._active_agent_id is None and updated.enabled:
            self._active_agent_id = self._resolve_preferred_active_id()
        self._sync_runtime_boundaries()
        self._persist_state()
        self._audit_agent_lifecycle(
            operation="update",
            before=before_payload,
            after=updated.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return _clone_definition(updated)

    def enable_agent(
        self,
        agent_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> AgentDefinition:
        token = str(agent_id).strip()
        definition = self._definitions.get(token)
        if definition is None:
            raise KeyError(f"Unknown agent '{agent_id}'")
        before_payload = definition.to_dict()
        updated = _clone_definition(definition, enabled=True)
        self._refresh_definition_health(updated)
        self._definitions[token] = updated
        if self.get_active_agent_id() is None:
            self._active_agent_id = token
        self._sync_runtime_boundaries()
        self._persist_state()
        self._audit_agent_lifecycle(
            operation="enable",
            before=before_payload,
            after=updated.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return _clone_definition(updated)

    def disable_agent(
        self,
        agent_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> AgentDefinition:
        token = str(agent_id).strip()
        definition = self._definitions.get(token)
        if definition is None:
            raise KeyError(f"Unknown agent '{agent_id}'")
        before_payload = definition.to_dict()
        updated = _clone_definition(definition, enabled=False)
        self._refresh_definition_health(updated)
        self._definitions[token] = updated

        if self._active_agent_id == token:
            next_active = self._resolve_preferred_active_id()
            if next_active is None:
                self._definitions[token] = definition
                raise RuntimeError("Cannot disable the last enabled agent")
            self._active_agent_id = next_active
        self._sync_runtime_boundaries()
        self._persist_state()
        self._audit_agent_lifecycle(
            operation="disable",
            before=before_payload,
            after=updated.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return _clone_definition(updated)

    def delete_agent(
        self,
        agent_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> AgentDefinition:
        token = str(agent_id).strip()
        definition = self._definitions.get(token)
        if definition is None:
            raise KeyError(f"Unknown agent '{agent_id}'")
        enabled_count = sum(1 for item in self._definitions.values() if item.enabled)
        if definition.enabled and enabled_count <= 1:
            raise RuntimeError("Cannot delete the last enabled agent")

        removed = _clone_definition(definition)
        self._definitions.pop(token, None)
        self._runtime_adapters.pop(token, None)
        if self._active_agent_id == token:
            self._active_agent_id = self._resolve_preferred_active_id()
        self._sync_runtime_boundaries()
        self._persist_state()
        self._audit_agent_lifecycle(
            operation="delete",
            before=removed.to_dict(),
            after={"agent_id": token, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return removed

    def switch_agent(
        self,
        agent_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> AgentDefinition:
        token = str(agent_id).strip()
        definition = self._definitions.get(token)
        if definition is None:
            raise KeyError(f"Unknown agent '{agent_id}'")
        if not definition.enabled:
            raise RuntimeError(f"Agent '{agent_id}' is disabled")
        health = self._refresh_definition_health(definition).health
        if str(health.get("connection_state", "")).strip().lower() in {
            "disconnected",
            "misconfigured",
            "unauthorized",
        }:
            raise RuntimeError(
                f"Agent '{agent_id}' is {health.get('connection_state')}"
            )
        self._active_agent_id = token
        self._sync_runtime_boundaries()
        self._persist_state()
        self._audit_agent_lifecycle(
            operation="switch",
            before=definition.to_dict(),
            after=definition.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return _clone_definition(definition)

    def bind_runtime(self, **kwargs: Any) -> None:
        self._runtime_bindings.update(dict(kwargs))
        self._sync_runtime_boundaries()
        for adapter in self._iter_unique_adapters():
            _call_adapter_method(adapter, "bind_runtime", **self._runtime_bindings)

    def update_config(self, **kwargs: Any) -> None:
        self._config_updates.update(dict(kwargs))
        for adapter in self._iter_unique_adapters():
            _call_adapter_method(adapter, "update_config", **kwargs)
        self._sync_runtime_boundaries()

    def _inject_personalization_payload(
        self,
        active_agent_id: str,
        context: Any,
    ) -> Any:
        resolver = self._runtime_bindings.get("personalization_resolver")
        if not callable(resolver):
            return context

        user_id = _optional_text(_context_value(context, "user_id")) or ""
        project_id = _optional_text(_context_value(context, "project_id")) or ""
        session_id = _optional_text(_context_value(context, "session_id")) or ""
        turn_id = _optional_text(_context_value(context, "turn_id")) or (
            f"turn.{uuid4().hex[:12]}"
        )
        context_type = _optional_text(_context_value(context, "context_type")) or "coding"

        raw_overrides = _context_value(context, "session_overrides", {})
        session_overrides = (
            dict(raw_overrides) if isinstance(raw_overrides, Mapping) else {}
        )
        session_overrides.setdefault("active_brain_id", active_agent_id)

        payload = resolver(
            user_id=user_id,
            project_id=project_id,
            context_type=context_type,
            session_id=session_id,
            turn_id=turn_id,
            session_overrides=session_overrides,
        )
        personalization = dict(payload) if isinstance(payload, Mapping) else payload
        return _context_with_updates(
            context,
            session_id=session_id,
            turn_id=turn_id,
            context_type=context_type,
            session_overrides=session_overrides,
            personalization=personalization,
        )

    def _inject_memory_context_payload(
        self,
        query: str,
        context: Any,
    ) -> Any:
        resolver = self._runtime_bindings.get("memory_context_resolver")
        if not callable(resolver):
            return context

        user_id = _optional_text(_context_value(context, "user_id")) or ""
        project_id = _optional_text(_context_value(context, "project_id")) or ""
        session_id = _optional_text(_context_value(context, "session_id")) or ""
        turn_id = _optional_text(_context_value(context, "turn_id")) or (
            f"turn.{uuid4().hex[:12]}"
        )
        if not (user_id and project_id and session_id):
            return context

        session_overrides = _mapping_to_dict(
            _context_value(context, "session_overrides", {})
        )
        personalization = _mapping_to_dict(_context_value(context, "personalization", {}))
        user_profile = _mapping_to_dict(personalization.get("user_profile_slice"))
        project_profile = _mapping_to_dict(personalization.get("project_profile_slice"))
        coding_style = _mapping_to_dict(user_profile.get("coding_style"))
        project_conventions = _mapping_to_dict(
            project_profile.get("project_conventions")
        )
        selected_memory_scope = (
            _optional_text(_context_value(context, "memory_scope"))
            or _optional_text(session_overrides.get("memory_scope"))
            or "conversation"
        )
        project_instructions = (
            _optional_text(project_conventions.get("description")) or ""
        )
        # Creator-home projects get on-disk continuity pack bootstrap in instructions.
        try:
            from system.kernel.creator_home import (
                creator_bootstrap_prompt_block,
                is_creator_home_project,
            )

            project_title = _optional_text(
                _context_value(context, "project_title")
                or _context_value(context, "project_name")
            )
            project_state = _mapping_to_dict(_context_value(context, "project_state", {}))
            if is_creator_home_project(
                title=project_title,
                project_instructions=project_instructions,
                state=project_state,
            ):
                bootstrap = creator_bootstrap_prompt_block()
                if bootstrap:
                    project_instructions = (
                        f"{project_instructions.rstrip()}\n\n{bootstrap}"
                        if project_instructions
                        else bootstrap
                    )
        except Exception:
            pass
        request = {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": turn_id,
            "current_user_message": query,
            "selected_memory_scope": selected_memory_scope,
            "response_policy": _mapping_to_dict(
                personalization.get("collaboration_policy")
            ),
            "workspace_instructions": _optional_text(
                coding_style.get("extra_notes")
            )
            or "",
            "project_instructions": project_instructions,
            "access_scope": _optional_text(_context_value(context, "access_scope"))
            or _optional_text(session_overrides.get("access_scope"))
            or "project",
            "continuation": _mapping_to_dict(_context_value(context, "continuation")),
            "response_interaction": _mapping_to_dict(
                _context_value(context, "response_interaction")
            ),
            "response_interaction_state": _mapping_to_dict(
                _context_value(context, "response_interaction_state")
            ),
        }
        max_context_tokens = session_overrides.get("max_context_tokens")
        if max_context_tokens is not None:
            request["max_context_tokens"] = max_context_tokens

        try:
            bundle = resolver(user_id, request)
        except Exception as exc:
            return _context_with_updates(
                context,
                session_id=session_id,
                turn_id=turn_id,
                memory_context_error={
                    "type": type(exc).__name__,
                    "message": str(exc),
                },
            )
        return _context_with_updates(
            context,
            session_id=session_id,
            turn_id=turn_id,
            memory_context_bundle=(
                dict(bundle) if isinstance(bundle, Mapping) else {}
            ),
        )

    def _inject_turn_metadata(
        self,
        context: Any,
        *,
        action_class: str = "",
        capability_snapshot: Mapping[str, Any] | None = None,
        turn_intent: Mapping[str, Any] | None = None,
        route_candidates: list[Mapping[str, Any]] | None = None,
        serious_mission: Mapping[str, Any] | None = None,
    ) -> Any:
        updates: Dict[str, Any] = {}
        action_token = _optional_text(action_class)
        if action_token:
            updates["action_class"] = action_token
        if isinstance(capability_snapshot, Mapping):
            updates["capability_snapshot"] = dict(capability_snapshot)
        if isinstance(turn_intent, Mapping):
            updates["turn_intent"] = dict(turn_intent)
        if isinstance(route_candidates, list):
            updates["route_candidates"] = [
                dict(item) for item in route_candidates if isinstance(item, Mapping)
            ]
        if isinstance(serious_mission, Mapping):
            updates["serious_mission"] = dict(serious_mission)
        if not updates:
            return context
        return _context_with_updates(context, **updates)

    def respond_bounded(
        self,
        query: str,
        context: Any,
        *,
        action_class: str = "",
        capability_snapshot: Mapping[str, Any] | None = None,
        turn_intent: Mapping[str, Any] | None = None,
        route_candidates: list[Mapping[str, Any]] | None = None,
        serious_mission: Mapping[str, Any] | None = None,
    ) -> Any:
        active_id, _definition, adapter = self._enforce_active_runtime_boundary(
            operation="respond"
        )
        injected_context = self._inject_personalization_payload(active_id, context)
        memory_context = self._inject_memory_context_payload(query, injected_context)
        bounded_context = self._inject_turn_metadata(
            memory_context,
            action_class=action_class,
            capability_snapshot=capability_snapshot,
            turn_intent=turn_intent,
            route_candidates=route_candidates,
            serious_mission=serious_mission,
        )
        override = self.__dict__.get("respond")
        if callable(override) and not _is_self_recursive_respond_override(
            self, override
        ):
            # Preserve the legacy instance-level interception seam used by tests
            # and shims while still feeding the bounded context through.
            return override(query, bounded_context)
        brain_bridge = self._runtime_bindings.get("brain_bridge")
        if callable(getattr(brain_bridge, "respond", None)):
            return brain_bridge.respond(
                query,
                bounded_context,
                agent_id=active_id,
                adapter=adapter,
                definition=_definition,
            )
        return adapter.respond(query, bounded_context)

    def respond(self, query: str, context: Any) -> Any:
        return self.respond_bounded(query, context)

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        self._enforce_active_runtime_boundary(operation="run_tool")
        executor = self._runtime_bindings.get("tool_executor")
        if callable(executor):
            return executor(name, dict(arguments or {}))
        return self.get_active_agent().run_tool(name, arguments)

    def reset(self) -> None:
        resetter = getattr(self.get_active_agent(), "reset", None)
        if not callable(resetter):
            raise RuntimeError("Active agent does not support reset")
        resetter()

    def get_budget_snapshot(self) -> Dict[str, Any]:
        return self.get_active_agent().get_budget_snapshot()

    # ------------------------------------------------------------------
    # Phase 3 — Collaboration policy engine
    # ------------------------------------------------------------------

    def create_policy_engine(
        self,
        payload: Optional[TurnInjectionPayload] = None,
    ) -> CollaborationPolicyEngine:
        """Create a turn-scoped collaboration policy engine.

        Args:
            payload: The merged TurnInjectionPayload for this turn.
                If None, a default CollaborationPolicy is used.

        Returns:
            A CollaborationPolicyEngine configured with the active
            collaboration policy and merge provenance.
        """
        if payload is not None:
            policy = payload.collaboration_policy
            provenance = dict(payload.merge_provenance)
        else:
            policy = CollaborationPolicy()
            provenance = {}
        return CollaborationPolicyEngine(policy, merge_provenance=provenance)

    def get_collaboration_prompt_block(
        self,
        payload: Optional[TurnInjectionPayload] = None,
    ) -> str:
        """Build a system prompt block from the active collaboration policy.

        Agents inject this block into the system prompt so the LLM
        respects the user's personalization preferences.

        Args:
            payload: The merged TurnInjectionPayload for this turn.

        Returns:
            A text block suitable for prompt injection.
        """
        engine = self.create_policy_engine(payload)
        return engine.format_policy_prompt_block()


__all__ = ["AgentManager"]

from .agent_manager_support import AgentManagerSupportMixin as _AgentManagerSupportMixin  # noqa: E402
from .agent_manager_catalog import AgentManagerCatalogMixin as _AgentManagerCatalogMixin  # noqa: E402
from .agent_manager_lifecycle import AgentManagerLifecycleMixin as _AgentManagerLifecycleMixin  # noqa: E402

# Keep the extracted runtime-support module as the canonical method source.
AgentManager._resolve_runtime_adapter = _AgentManagerSupportMixin.__dict__[
    "_resolve_runtime_adapter"
]
AgentManager.get_brain_status = _AgentManagerCatalogMixin.__dict__["get_brain_status"]
AgentManager.update_agent = _AgentManagerLifecycleMixin.__dict__["update_agent"]
