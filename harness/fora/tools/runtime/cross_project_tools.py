"""read_project: read-only access to other attached projects.

Registered as a builtin but only offered when the session's
creator-context option is on (``host_context.resolve_creator_context``
+ ``gate_creator_context_schemas``; refused at run_tool by
``ensure_creator_context_allowed``). Read-only by construction:
writes happen by talking inside that project, never through this tool.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

from tools.contracts import ParamSchema, ToolDefinition
from tools.runtime.cross_project_reader import CrossProjectReader


def attached_project_roots(user_id: str = "") -> dict[str, str]:
    """Projects explicitly attached by the user (workspace bindings).

    A project title alone does not grant access — only explicit
    directory attachments appear here (state.workspace_path family,
    resolved by the kernel's own workspace helper).
    """
    token = str(user_id or "").strip()
    if not token:
        return {}
    roots: dict[str, str] = {}
    try:
        from harness.fora.backend.services.persistence_service import (
            PersistenceService,
        )
        from system.kernel.project_workspace import workspace_path_from_project

        persistence = PersistenceService()
        for project in persistence.list_projects(token) or []:
            if not isinstance(project, dict):
                continue
            title = str(project.get("title") or project.get("name") or "").strip()
            resolved = workspace_path_from_project(project)
            if title and resolved is not None:
                roots[title] = str(resolved)
    except Exception:
        return {}
    return roots


def register_cross_project_tools(manager: Any) -> None:
    def handle_read_project(args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args if isinstance(args, Mapping) else {}
        reader = CrossProjectReader(
            allowed=attached_project_roots(str(payload.get("_user_id") or ""))
        )
        result = reader.read(
            str(payload.get("project") or ""),
            str(payload.get("path") or ""),
        )
        if not result.get("ok"):
            return {"status": "error", "error": result.get("error")}
        out: Dict[str, Any] = {"status": "ok", "path": result["path"]}
        if "listing" in result:
            out["listing"] = result["listing"]
        else:
            out["content"] = result.get("content", "")
            out["truncated"] = result.get("truncated", False)
        return out

    manager.register(
        ToolDefinition(
            name="read_project",
            description=(
                "Read files from another project you are allowed to see "
                "(read-only; to change a project, talk about it there). "
                "Start with 'AGENTS.md' at the project root - every folder "
                "keeps an AGENTS.md contract plus a glance.md context. "
                "Secret files (.env*, keys, credentials) are refused."
            ),
            parameters={
                "project": ParamSchema(
                    type="string",
                    required=True,
                    description="Project title as shown in the sidebar.",
                ),
                "path": ParamSchema(
                    type="string",
                    required=True,
                    description=(
                        "Project-relative file path (e.g. 'AGENTS.md', "
                        "'creator/ourmemory.md'). Directories return a listing."
                    ),
                ),
            },
            handler=handle_read_project,
            category="system",
            tool_type="system",
            interaction_type="toggle",
        )
    )
