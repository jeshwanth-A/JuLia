"""Private runtime and adapter support mixin for AgentManager."""

from __future__ import annotations

# ruff: noqa: F405 - split mixin intentionally imports shared helper surface.

from .agent_manager_helpers import *  # noqa: F401,F403


class AgentManagerSupportMixin:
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
        scope_getter = getattr(tool_manager, "get_execution_scope", None)
        if callable(scope_getter):
            try:
                execution_scope = scope_getter()
            except Exception:
                execution_scope = None
            if execution_scope is not None and not execution_scope.is_agent_allowed(active_id):
                raise RuntimeError(
                    f"Active agent '{active_id}' is outside the approved execution scope during {operation}"
                )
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

