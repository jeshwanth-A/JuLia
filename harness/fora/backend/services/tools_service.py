"""Tool configuration service."""

from __future__ import annotations

from typing import Any, Dict

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.marketplace_account_service import get_scoped_tool_manager
from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.sandbox import local_execution_profile_status
from system.kernel.scope_tokens import normalize_project_scope_token
from tools.runtime.tool_manager import ToolManager


def _normalize_project_id(project_id: Any) -> str | None:
    return normalize_project_scope_token(project_id)


def _normalize_user_id(user_id: Any) -> str | None:
    token = str(user_id or "").strip()
    return token or None


class ToolsService:
    def __init__(self) -> None:
        self._persistence = PersistenceService()

    def _runtime(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Any:
        normalized_user_id = _normalize_user_id(user_id)
        normalized_project_id = _normalize_project_id(project_id)
        try:
            return get_runtime(
                user_id=normalized_user_id,
                project_id=normalized_project_id,
            )
        except TypeError as exc:
            detail = str(exc)
            if "unexpected keyword" not in detail and "positional argument" not in detail:
                raise
            return get_runtime()

    def _ensure_project_access(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> None:
        effective_user_id = _normalize_user_id(user_id)
        effective_project_id = _normalize_project_id(project_id)
        if effective_user_id is None or effective_project_id is None:
            return
        owner_id = self._persistence.find_project_owner(effective_project_id)
        if owner_id is None or owner_id != effective_user_id:
            raise KeyError(f"Unknown project '{effective_project_id}'")

    def _tool_manager(
        self,
        runtime: Any,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> ToolManager:
        effective_user_id = _normalize_user_id(user_id)
        effective_project_id = _normalize_project_id(project_id)
        if effective_user_id is not None:
            if (
                getattr(runtime, "user_id", None) == effective_user_id
                and getattr(runtime, "project_id", None) == effective_project_id
            ):
                manager = runtime.tool_manager
            else:
                manager = get_scoped_tool_manager(
                    effective_user_id,
                    project_id=effective_project_id,
                )
            manager.bind_management_context(
                plugin_manager=getattr(runtime, "plugin_manager", None),
                settings_registry=getattr(runtime, "settings_registry", None),
                agent_controller=getattr(runtime, "agent_manager", None),
            )
            manager.bind_view_manager(getattr(runtime, "view_manager", None))
            return manager
        if runtime.tool_manager.project_id == effective_project_id:
            return runtime.tool_manager
        return ToolManager(
            project_id=effective_project_id,
            working_dir=runtime.tool_manager.working_dir,
            builder=runtime.current_builder(),
        )

    def list_tools(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_project_access(user_id=user_id, project_id=project_id)
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            return {"tools": manager.list_tools(include_disabled=True)}

    def list_tool_schemas(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        capability_selection: Any = None,
        execution_mode: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_project_access(user_id=user_id, project_id=project_id)
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            schemas = manager.get_tool_schemas(
                capability_selection=capability_selection,
                execution_mode=execution_mode,
            )
            return {"count": len(schemas), "tools": schemas}

    def create_tool(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        effective_project_id = _normalize_project_id(project_id) or _normalize_project_id(
            request.get("project_id")
        )
        self._ensure_project_access(user_id=user_id, project_id=effective_project_id)
        runtime = self._runtime(
            user_id=user_id,
            project_id=effective_project_id,
        )
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=effective_project_id,
            )
            created = manager.create_tool(
                {
                    **request,
                    "project_id": effective_project_id,
                },
                audit_actor=audit_actor,
            )
            if manager is runtime.tool_manager:
                self._sync_agent_tools(runtime)
            return created

    def _enabled_tool_names(self, runtime: Any) -> list[str]:
        return sorted(
            [
                tool.name
                for tool in runtime.tool_manager.get_enabled_tools()
                if str(getattr(tool, "name", "")).strip()
            ]
        )

    def _sync_agent_tools(self, runtime: Any) -> None:
        enabled_names = self._enabled_tool_names(runtime)
        if enabled_names:
            runtime.agent_manager.update_config(enabled_tools=enabled_names)
            return
        runtime.agent_manager.update_config(enabled_tools=["__none__"])

    def update_tool(
        self,
        tool_id: str,
        *,
        enabled: bool | None = None,
        parameters: Dict[str, Any] | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(tool_id).strip()
        if not token:
            raise ValueError("tool_id is required.")

        self._ensure_project_access(user_id=user_id, project_id=project_id)
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            updated = manager.update_tool(
                token,
                enabled=enabled,
                parameter_values=parameters,
                audit_actor=audit_actor,
            )
            if manager is runtime.tool_manager:
                self._sync_agent_tools(runtime)
            return updated

    def test_tool(
        self,
        tool_id: str,
        *,
        arguments: Dict[str, Any] | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(tool_id).strip()
        if not token:
            raise ValueError("tool_id is required.")

        self._ensure_project_access(user_id=user_id, project_id=project_id)
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            tested = manager.test_tool(
                token,
                dict(arguments or {}),
                approved_for_execution=local_execution_profile_status()["enabled"],
                audit_actor=audit_actor,
            )
            if manager is runtime.tool_manager:
                self._sync_agent_tools(runtime)
            return tested

    def delete_tool(
        self,
        tool_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(tool_id).strip()
        if not token:
            raise ValueError("tool_id is required.")

        self._ensure_project_access(user_id=user_id, project_id=project_id)
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        with runtime.lock:
            manager = self._tool_manager(
                runtime,
                user_id=user_id,
                project_id=project_id,
            )
            tool = manager.registry.get(token)
            if tool is None:
                raise KeyError(f"Unknown tool: {token}")
            if not bool(getattr(tool, "is_dynamic", False)):
                raise ValueError(f"Cannot delete builtin tool: {token}")
            manager.delete_dynamic_tool(token, audit_actor=audit_actor)
            if manager is runtime.tool_manager:
                self._sync_agent_tools(runtime)
            return {"tool_id": token, "deleted": True}
