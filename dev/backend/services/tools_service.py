"""Tool configuration service."""

from __future__ import annotations

from typing import Any, Dict

from dev.backend.runtime import get_runtime
from tools.runtime.tool_manager import ToolManager


def _normalize_project_id(project_id: Any) -> str | None:
    token = str(project_id or "").strip()
    return token or None


class ToolsService:
    def _tool_manager(
        self, runtime: Any, *, project_id: str | None = None
    ) -> ToolManager:
        effective_project_id = _normalize_project_id(project_id)
        if runtime.tool_manager.project_id == effective_project_id:
            return runtime.tool_manager
        return ToolManager(
            project_id=effective_project_id,
            working_dir=runtime.tool_manager.working_dir,
            builder=runtime.current_builder(),
        )

    def list_tools(self, *, project_id: str | None = None) -> Dict[str, Any]:
        runtime = get_runtime()
        with runtime.lock:
            manager = self._tool_manager(runtime, project_id=project_id)
            return {"tools": manager.list_tools(include_disabled=True)}

    def list_tool_schemas(self, *, project_id: str | None = None) -> Dict[str, Any]:
        runtime = get_runtime()
        with runtime.lock:
            manager = self._tool_manager(runtime, project_id=project_id)
            schemas = manager.get_tool_schemas()
            return {"count": len(schemas), "tools": schemas}

    def create_tool(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        runtime = get_runtime()
        with runtime.lock:
            manager = self._tool_manager(runtime, project_id=project_id)
            created = manager.create_tool(
                {
                    **request,
                    "project_id": _normalize_project_id(project_id)
                    or request.get("project_id"),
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
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(tool_id).strip()
        if not token:
            raise ValueError("tool_id is required.")

        runtime = get_runtime()
        with runtime.lock:
            manager = self._tool_manager(runtime, project_id=project_id)
            updated = manager.update_tool(
                token,
                enabled=enabled,
                parameter_values=parameters,
                audit_actor=audit_actor,
            )
            if manager is runtime.tool_manager:
                self._sync_agent_tools(runtime)
            return updated

    def delete_tool(
        self,
        tool_id: str,
        *,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        token = str(tool_id).strip()
        if not token:
            raise ValueError("tool_id is required.")

        runtime = get_runtime()
        with runtime.lock:
            manager = self._tool_manager(runtime, project_id=project_id)
            tool = manager.registry.get(token)
            if tool is None:
                raise KeyError(f"Unknown tool: {token}")
            if not bool(getattr(tool, "is_dynamic", False)):
                raise ValueError(f"Cannot delete builtin tool: {token}")
            manager.delete_dynamic_tool(token, audit_actor=audit_actor)
            if manager is runtime.tool_manager:
                self._sync_agent_tools(runtime)
            return {"tool_id": token, "deleted": True}
