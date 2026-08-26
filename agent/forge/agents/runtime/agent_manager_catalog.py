"""Public catalog and status mixin for AgentManager."""

from __future__ import annotations

# ruff: noqa: F405 - split mixin intentionally imports shared helper surface.

from .agent_manager_helpers import *  # noqa: F401,F403


class AgentManagerCatalogMixin:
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

    def get_brain_status(self) -> Dict[str, Any]:
        active_id = self.get_active_agent_id()
        if active_id is None:
            return BrainStatusPayload().to_dict()

        definition = self._definitions.get(active_id)
        if definition is None:
            return BrainStatusPayload(brain_id=active_id).to_dict()

        adapter = self._runtime_adapters.get(active_id)
        if adapter is None:
            adapter = self._resolve_runtime_adapter(definition)
            self._runtime_adapters[active_id] = adapter

        manifest = self.get_adapter_manifest(definition.adapter)
        health = self.get_adapter_health(definition.adapter, adapter=adapter)
        health_details = dict(health.get("details", {}) or {})
        fallback_target = (
            _optional_text(health_details.get("fallback_target"))
            or _optional_text(health_details.get("delegates_to"))
            or _optional_text(health_details.get("backing_adapter"))
        )
        if fallback_target is None and manifest is not None:
            fallback_target = _optional_text(manifest.metadata.get("backing_adapter"))
        delegation_active = bool(
            health_details.get("delegation_active")
            or health_details.get("fallback")
            or (manifest is not None and str(manifest.mode).strip().lower() == "fallback")
        )
        label = (
            _optional_text(definition.name)
            or (
                _optional_text(manifest.label)
                if manifest is not None
                else _optional_text(definition.adapter)
            )
            or active_id
        )
        mode = (
            _optional_text(manifest.mode)
            if manifest is not None
            else _optional_text(definition.metadata.get("mode"))
        ) or "embedded"
        return BrainStatusPayload(
            brain_id=active_id,
            label=label,
            mode=mode,
            connection_state=str(health.get("connection_state", "unknown") or "unknown"),
            health_ok=bool(health.get("ok", False)),
            health_details=health_details,
            fallback_target=fallback_target,
            delegation_active=delegation_active,
        ).to_dict()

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

