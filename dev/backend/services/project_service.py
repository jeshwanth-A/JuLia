"""Project and conversation persistence service."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from zipfile import ZIP_DEFLATED, ZipFile

from dev.backend.runtime import SUPPORTED_MODELS, get_runtime
from dev.backend.services.marketplace_account_service import MarketplaceAccountService
from dev.backend.services.persistence_service import PersistenceService
from system.kernel.utils import resolve_safe_path


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _builder_parameters(builder: Any) -> Dict[str, float]:
    payload: Dict[str, float] = {}
    for name, param in builder.get_params().items():
        try:
            payload[str(name)] = float(getattr(param, "value", 0.0))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unable to read parameter '{name}'") from exc
    return payload


class ProjectService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()
        self.account_service = MarketplaceAccountService()

    def _runtime_state(
        self,
        runtime: Any,
        model_id: str,
        parameters: Dict[str, Any],
    ) -> Dict[str, Any]:
        state: Dict[str, Any] = {
            "active_model_id": model_id,
            "parameters": dict(parameters),
        }
        project_state = getattr(runtime.agent, "project_state", None)
        if project_state is not None and hasattr(project_state, "to_dict"):
            state["project_state"] = project_state.to_dict()
        view_manager = getattr(runtime, "view_manager", None)
        if view_manager is not None and hasattr(
            view_manager, "capture_active_view_state"
        ):
            state["view_state"] = view_manager.capture_active_view_state(
                include_transient=False
            )
        return state

    def list_projects(
        self, user_id: str, include_archived: bool = False
    ) -> Dict[str, Any]:
        return {
            "projects": self.persistence.list_projects(
                user_id, include_archived=include_archived
            )
        }

    def create_project(
        self,
        user_id: str,
        name: str,
        model_type: str | None = None,
        parameters: Dict[str, Any] | None = None,
        state: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self.account_service.ensure_can_create_project(user_id)
        runtime = get_runtime()
        with runtime.lock:
            model_id = str(model_type or runtime.active_model_id).strip().lower()
            if model_id not in SUPPORTED_MODELS:
                raise ValueError(
                    f"model_type must be one of: {', '.join(SUPPORTED_MODELS)}"
                )

            runtime.activate_model(model_id)
            default_params = _builder_parameters(runtime.current_builder())
            param_payload = (
                dict(parameters)
                if isinstance(parameters, dict) and parameters
                else default_params
            )
            state_payload = (
                dict(state)
                if isinstance(state, dict) and state
                else self._runtime_state(runtime, model_id, param_payload)
            )

        project = self.persistence.create_project(
            user_id=user_id,
            name=name,
            model_type=model_id,
            parameters=param_payload,
            state=state_payload,
        )
        self.persistence.append_usage_metering_event(
            user_id,
            {
                "resource_type": "project",
                "delta_count": 1,
                "project_id": project["id"],
                "event_source": "project_create",
            },
        )
        self.account_service.refresh_quota_snapshot(user_id)
        return project

    def get_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        return self.persistence.get_project(user_id, project_id)

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload = dict(changes or {})
        if "model_type" in payload:
            model_type = str(payload.get("model_type", "")).strip().lower()
            if model_type not in SUPPORTED_MODELS:
                raise ValueError(
                    f"model_type must be one of: {', '.join(SUPPORTED_MODELS)}"
                )
            payload["model_type"] = model_type
        return self.persistence.update_project(user_id, project_id, payload)

    def delete_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        result = self.persistence.delete_project(user_id, project_id)
        self.persistence.append_usage_metering_event(
            user_id,
            {
                "resource_type": "project",
                "delta_count": -1,
                "project_id": project_id,
                "event_source": "project_delete",
            },
        )
        self.account_service.refresh_quota_snapshot(user_id)
        return result

    def archive_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        self.persistence.get_project(user_id, project_id)
        project = self.persistence.update_project(
            user_id, project_id, {"archived_at": _utc_now()}
        )
        self.account_service.refresh_quota_snapshot(user_id)
        return project

    def duplicate_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        source = self.persistence.get_project(user_id, project_id)
        source_name = str(source.get("name", "")).strip() or "Untitled Project"
        source_state = dict(source.get("state") or {})
        source_state.pop("archived_at", None)
        return self.persistence.create_project(
            user_id=user_id,
            name=f"{source_name} (copy)",
            model_type=str(source.get("model_type", "chair")),
            parameters=dict(source.get("parameters") or {}),
            state=source_state,
        )

    def save_runtime_state(
        self,
        user_id: str,
        project_id: str,
        name: str | None = None,
    ) -> Dict[str, Any]:
        runtime = get_runtime()
        with runtime.lock:
            model_id = runtime.active_model_id
            parameters = _builder_parameters(runtime.current_builder())
            changes: Dict[str, Any] = {
                "model_type": model_id,
                "parameters": parameters,
                "state": self._runtime_state(runtime, model_id, parameters),
            }
            if isinstance(name, str) and name.strip():
                changes["name"] = name.strip()
        return self.persistence.update_project(user_id, project_id, changes)

    def load_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        runtime = get_runtime()

        with runtime.lock:
            model_id = str(project.get("model_type", "")).strip().lower()
            if model_id not in SUPPORTED_MODELS:
                raise ValueError(f"Unsupported project model_type '{model_id}'")

            runtime.activate_model(model_id)
            builder = runtime.current_builder()
            available = {str(name) for name in builder.get_params().keys()}
            params = project.get("parameters")
            payload = params if isinstance(params, dict) else {}
            applied: Dict[str, float] = {}

            for name, value in payload.items():
                key = str(name)
                if key not in available:
                    continue
                try:
                    numeric = float(value)
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"Invalid numeric value for parameter '{key}'"
                    ) from exc
                builder.set_param(key, numeric)
                applied[key] = numeric

            project_state = getattr(runtime.agent, "project_state", None)
            if project_state is not None:
                project_state.update_from_builder(builder)
            view_manager = getattr(runtime, "view_manager", None)
            stored_state = project.get("state")
            if (
                view_manager is not None
                and isinstance(stored_state, dict)
                and isinstance(stored_state.get("view_state"), dict)
            ):
                view_state = dict(stored_state["view_state"])
                persistent_state = view_state.get("persistent_state")
                if not isinstance(persistent_state, dict):
                    persistent_state = (
                        view_state.get("view")
                        if isinstance(view_state.get("view"), dict)
                        else view_state
                    )
                state_payload = dict(persistent_state)
                active_view = str(view_state.get("active_view", "")).strip()
                if active_view and "name" not in state_payload:
                    state_payload["name"] = active_view
                if state_payload:
                    view_manager.apply_view_state(
                        state_payload,
                        actor="system",
                        activate=True,
                        commit_template=False,
                    )

        return {
            "project": project,
            "loaded_model": model_id,
            "applied_parameters": applied,
        }

    def list_conversations(self, user_id: str, project_id: str) -> Dict[str, Any]:
        return {
            "conversations": self.persistence.list_conversations(
                user_id=user_id, project_id=project_id
            )
        }

    def create_conversation(
        self,
        user_id: str,
        project_id: str,
        messages: List[Dict[str, Any]] | None = None,
        summary: str = "",
    ) -> Dict[str, Any]:
        return self.persistence.create_conversation(
            user_id=user_id,
            project_id=project_id,
            messages=messages,
            summary=summary,
        )

    def append_conversation_messages(
        self,
        user_id: str,
        project_id: str,
        conversation_id: str,
        messages: List[Dict[str, Any]],
        summary: str | None = None,
    ) -> Dict[str, Any]:
        conversation = self.persistence.get_conversation(user_id, conversation_id)
        if str(conversation.get("project_id", "")) != str(project_id):
            raise ValueError("Conversation does not belong to the requested project.")
        return self.persistence.append_conversation_messages(
            user_id=user_id,
            conversation_id=conversation_id,
            messages=messages,
            summary=summary,
        )

    def record_agent_exchange(
        self,
        user_id: str,
        project_id: str,
        query_text: str,
        response_text: str,
        conversation_id: str | None = None,
    ) -> Dict[str, Any]:
        timestamp = _utc_now()
        messages = [
            {
                "role": "user",
                "content": str(query_text),
                "timestamp": timestamp,
            },
            {
                "role": "assistant",
                "content": str(response_text),
                "timestamp": timestamp,
            },
        ]

        if isinstance(conversation_id, str) and conversation_id.strip():
            return self.append_conversation_messages(
                user_id=user_id,
                project_id=project_id,
                conversation_id=conversation_id.strip(),
                messages=messages,
            )
        return self.create_conversation(
            user_id=user_id,
            project_id=project_id,
            messages=messages,
        )

    def export_project_bundle(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        conversations = self.persistence.list_conversations(
            user_id=user_id, project_id=project["id"]
        )
        runtime = get_runtime()
        with runtime.lock:
            export_dir = runtime.exports_root / "projects"
            export_dir.mkdir(parents=True, exist_ok=True)
            safe_name = "".join(
                char if char.isalnum() or char in {"-", "_"} else "-"
                for char in str(project.get("name", "")).strip().lower()
            ).strip("-")
            if not safe_name:
                safe_name = str(project["id"])
            file_name = (
                f"{str(user_id)[:8]}-{safe_name[:42]}-{str(project['id'])[:8]}.zip"
            )
            target = export_dir / Path(file_name).name
            with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
                archive.writestr(
                    "project.json", json.dumps(project, indent=2, sort_keys=True)
                )
                archive.writestr(
                    "conversations.json",
                    json.dumps(conversations, indent=2, sort_keys=True),
                )
                archive.writestr(
                    "manifest.json",
                    json.dumps(
                        {
                            "project_id": project["id"],
                            "exported_at": _utc_now(),
                            "conversation_count": len(conversations),
                        },
                        indent=2,
                        sort_keys=True,
                    ),
                )
            return {
                "project_id": project["id"],
                "path": str(target),
                "download_url": f"/api/projects/exports/{target.name}",
            }

    def resolve_project_export_file(self, user_id: str, file_name: str) -> Path:
        runtime = get_runtime()
        with runtime.lock:
            export_dir = runtime.exports_root / "projects"
            export_dir.mkdir(parents=True, exist_ok=True)
            candidate = resolve_safe_path(export_dir, file_name)
            if not candidate.exists() or not candidate.is_file():
                raise FileNotFoundError(f"Project export not found: {file_name}")
            expected_prefix = f"{str(user_id)[:8]}-"
            if not candidate.name.startswith(expected_prefix):
                raise PermissionError("Project export is not available for this user.")
            return candidate
