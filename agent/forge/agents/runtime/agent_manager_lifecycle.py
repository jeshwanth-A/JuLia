"""Lifecycle, persistence, and dispatch mixin for AgentManager."""

from __future__ import annotations

# ruff: noqa: F405 - split mixin intentionally imports shared helper surface.

from .agent_manager_helpers import *  # noqa: F401,F403


class AgentManagerLifecycleMixin:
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

        raw_name = payload.get("name")
        name = (str(raw_name).strip() if raw_name is not None else definition.name) or definition.name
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

        enabled = bool(definition.enabled)
        if "enabled" in payload:
            raw_enabled = payload.get("enabled")
            if isinstance(raw_enabled, str):
                token_enabled = raw_enabled.strip().lower()
                if token_enabled in {"true", "1", "yes", "on"}:
                    enabled = True
                elif token_enabled in {"false", "0", "no", "off", ""}:
                    enabled = False
                else:
                    raise ValueError("enabled must be a boolean")
            else:
                enabled = bool(raw_enabled)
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

    def respond(self, query: str, context: Any) -> Any:
        active_id, _definition, adapter = self._enforce_active_runtime_boundary(
            operation="respond"
        )
        injected_context = self._inject_personalization_payload(active_id, context)
        brain_bridge = self._runtime_bindings.get("brain_bridge")
        if callable(getattr(brain_bridge, "respond", None)):
            return brain_bridge.respond(
                query,
                injected_context,
                agent_id=active_id,
                adapter=adapter,
                definition=_definition,
            )
        return adapter.respond(query, injected_context)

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
