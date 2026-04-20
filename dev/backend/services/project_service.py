"""Project and conversation persistence service."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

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


DEFAULT_SPACE_STATE_KEY = "workspace_role"
DEFAULT_SPACE_STATE_VALUE = "default_space"


class ProjectService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()
        self.account_service = MarketplaceAccountService()

    def _runtime(self, user_id: str) -> Any:
        token = str(user_id).strip()
        try:
            return get_runtime(user_id=token or None)
        except TypeError as exc:
            detail = str(exc)
            if (
                "unexpected keyword" not in detail
                and "positional argument" not in detail
            ):
                raise
            return get_runtime()

    def _default_project_name(self, user_id: str) -> str:
        profile = self.account_service.get_profile(user_id)
        forge_name = str(profile.get("forge_name", "") or "").strip()
        if forge_name:
            return f"{forge_name}'s Space"
        return "My Space"

    def _project_state(self, project: Dict[str, Any] | None) -> Dict[str, Any]:
        payload = dict(project or {})
        state = payload.get("state")
        return dict(state) if isinstance(state, dict) else {}

    def _is_default_space(self, project: Dict[str, Any] | None) -> bool:
        state = self._project_state(project)
        return (
            str(state.get(DEFAULT_SPACE_STATE_KEY, "") or "").strip().lower()
            == DEFAULT_SPACE_STATE_VALUE
        )

    def _normalize_default_space_project(
        self,
        user_id: str,
        project: Dict[str, Any],
        *,
        default_name: str,
    ) -> Dict[str, Any]:
        payload = dict(project or {})
        project_id = str(payload.get("id") or "").strip()
        if not project_id:
            return payload
        state = self._project_state(payload)
        changes: Dict[str, Any] = {}
        if (
            str(state.get(DEFAULT_SPACE_STATE_KEY, "") or "").strip().lower()
            != DEFAULT_SPACE_STATE_VALUE
        ):
            state[DEFAULT_SPACE_STATE_KEY] = DEFAULT_SPACE_STATE_VALUE
            changes["state"] = state
        if str(payload.get("name", "") or "").strip() != default_name:
            changes["name"] = default_name
        if str(payload.get("archived_at", "") or "").strip():
            changes["archived_at"] = None
        if changes:
            payload = self.persistence.update_project(user_id, project_id, changes)
        return payload

    def _ensure_default_space(self, user_id: str) -> Dict[str, Any]:
        projects = self.persistence.list_projects(user_id, include_archived=True)
        default_name = self._default_project_name(user_id)
        default_projects = [
            project for project in projects if self._is_default_space(project)
        ]

        if default_projects:
            primary = min(
                default_projects,
                key=lambda project: (
                    str(project.get("created_at", "") or ""),
                    str(project.get("id", "") or ""),
                ),
            )
            normalized = self._normalize_default_space_project(
                user_id,
                primary,
                default_name=default_name,
            )
            for project in default_projects:
                project_id = str(project.get("id") or "").strip()
                primary_id = str(normalized.get("id") or "").strip()
                if not project_id or project_id == primary_id:
                    continue
                state = self._project_state(project)
                if DEFAULT_SPACE_STATE_KEY in state:
                    state.pop(DEFAULT_SPACE_STATE_KEY, None)
                    self.persistence.update_project(
                        user_id,
                        project_id,
                        {"state": state},
                    )
            return normalized

        named_candidate = next(
            (
                project
                for project in projects
                if str(project.get("name", "") or "").strip() == default_name
            ),
            None,
        )
        if named_candidate is not None:
            return self._normalize_default_space_project(
                user_id,
                named_candidate,
                default_name=default_name,
            )

        created = self.create_project(
            user_id,
            default_name,
            skip_quota_check=True,
            usage_event_source=None,
        )
        return self._normalize_default_space_project(
            user_id,
            created,
            default_name=default_name,
        )

    def _migrate_project_runtime_config(
        self,
        user_id: str,
        project: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload = dict(project or {})
        project_id = str(payload.get("id") or "").strip()
        if not project_id:
            return payload
        state = dict(payload.get("state") or {})
        settings = self.account_service.get_project_settings(user_id, project_id)
        budget_policy = self.account_service.get_budget_policy(user_id, project_id)

        active_packages = state.pop("active_packages", None)
        if (
            isinstance(active_packages, list)
            and active_packages
            and not list(settings.get("package_activation") or [])
        ):
            self.account_service.update_project_settings(
                user_id,
                project_id,
                {
                    "package_activation": [
                        str(item).strip()
                        for item in active_packages
                        if str(item).strip()
                    ]
                },
            )

        budget_threshold = state.pop("budget_threshold", None)
        if budget_threshold not in (None, "", 0):
            try:
                warning_cents = max(0, int(round(float(budget_threshold) * 100)))
            except (TypeError, ValueError):
                warning_cents = 0
            if (
                warning_cents > 0
                and int(budget_policy.get("spend_warning_cents", 0) or 0) <= 0
            ):
                self.account_service.update_budget_policy(
                    user_id,
                    project_id,
                    {"spend_warning_cents": warning_cents},
                )

        if state != dict(payload.get("state") or {}):
            payload = self.persistence.update_project(
                user_id, project_id, {"state": state}
            )
        return payload

    def _ensure_active_project(self, user_id: str) -> Dict[str, Any]:
        default_space = self._ensure_default_space(user_id)
        projects = self.persistence.list_projects(user_id, include_archived=True)
        active_projects = [
            project
            for project in projects
            if not str(project.get("archived_at") or "").strip()
        ]
        if active_projects:
            latest = max(
                active_projects,
                key=lambda project: str(project.get("updated_at", "")),
            )
            return self._migrate_project_runtime_config(user_id, latest)
        return self._migrate_project_runtime_config(user_id, default_space)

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
        self._ensure_active_project(user_id)
        projects = [
            self._migrate_project_runtime_config(user_id, project)
            for project in self.persistence.list_projects(
                user_id, include_archived=include_archived
            )
        ]
        projects.sort(
            key=lambda project: str(project.get("updated_at", "")), reverse=True
        )
        projects.sort(
            key=lambda project: bool(str(project.get("archived_at") or "").strip())
        )
        projects.sort(key=lambda project: 0 if self._is_default_space(project) else 1)
        return {"projects": projects}

    def create_project(
        self,
        user_id: str,
        name: str,
        model_type: str | None = None,
        parameters: Dict[str, Any] | None = None,
        state: Dict[str, Any] | None = None,
        *,
        skip_quota_check: bool = False,
        usage_event_source: str | None = "project_create",
    ) -> Dict[str, Any]:
        if not skip_quota_check:
            self.account_service.ensure_can_create_project(user_id)
        runtime = self._runtime(user_id)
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
        if usage_event_source:
            self.persistence.append_usage_metering_event(
                user_id,
                {
                    "resource_type": "project",
                    "delta_count": 1,
                    "project_id": project["id"],
                    "event_source": usage_event_source,
                },
            )
        self.account_service.refresh_quota_snapshot(user_id)
        return project

    def get_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        return self._migrate_project_runtime_config(user_id, project)

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload = dict(changes or {})
        existing = self.persistence.get_project(user_id, project_id)
        if self._is_default_space(existing) and "name" in payload:
            requested_name = str(payload.get("name", "") or "").strip()
            if requested_name and requested_name != self._default_project_name(user_id):
                raise ValueError("Forge manages the name of My Space.")
        if "model_type" in payload:
            model_type = str(payload.get("model_type", "")).strip().lower()
            if model_type not in SUPPORTED_MODELS:
                raise ValueError(
                    f"model_type must be one of: {', '.join(SUPPORTED_MODELS)}"
                )
            payload["model_type"] = model_type
        return self.persistence.update_project(user_id, project_id, payload)

    def delete_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        if self._is_default_space(project):
            raise ValueError("My Space is fixed and cannot be deleted.")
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
        self._ensure_active_project(user_id)
        return result

    def archive_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        if self._is_default_space(project):
            raise ValueError("My Space is fixed and cannot be archived.")
        project = self.persistence.update_project(
            user_id, project_id, {"archived_at": _utc_now()}
        )
        self.account_service.refresh_quota_snapshot(user_id)
        self._ensure_active_project(user_id)
        return project

    def duplicate_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        source = self.persistence.get_project(user_id, project_id)
        source_name = str(source.get("name", "")).strip() or "Untitled Project"
        source_state = dict(source.get("state") or {})
        source_state.pop("archived_at", None)
        source_state.pop(DEFAULT_SPACE_STATE_KEY, None)
        self.account_service.ensure_can_create_project(user_id)
        project = self.persistence.create_project(
            user_id=user_id,
            name=f"{source_name} (copy)",
            model_type=str(source.get("model_type", "chair")),
            parameters=dict(source.get("parameters") or {}),
            state=source_state,
        )
        self.persistence.append_usage_metering_event(
            user_id,
            {
                "resource_type": "project",
                "delta_count": 1,
                "project_id": project["id"],
                "event_source": "project_duplicate",
            },
        )
        self.account_service.refresh_quota_snapshot(user_id)
        return project

    def save_runtime_state(
        self,
        user_id: str,
        project_id: str,
        name: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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
        runtime = self._runtime(user_id)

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
        runtime = self._runtime(user_id)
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

    def _resolve_export_project_id(self, archive_path: Path) -> str:
        try:
            with ZipFile(archive_path) as archive:
                for member_name, field_name in (
                    ("manifest.json", "project_id"),
                    ("project.json", "id"),
                ):
                    try:
                        payload = json.loads(archive.read(member_name).decode("utf-8"))
                    except KeyError:
                        continue
                    if not isinstance(payload, dict):
                        continue
                    project_id = str(payload.get(field_name, "")).strip()
                    if project_id:
                        return project_id
        except (BadZipFile, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PermissionError(
                "Project export could not be verified. Re-export the project."
            ) from exc
        raise PermissionError(
            "Project export could not be verified. Re-export the project."
        )

    def resolve_project_export_file(self, user_id: str, file_name: str) -> Path:
        runtime = self._runtime(user_id)
        with runtime.lock:
            export_dir = runtime.exports_root / "projects"
            export_dir.mkdir(parents=True, exist_ok=True)
            candidate = resolve_safe_path(export_dir, file_name)
            if not candidate.exists() or not candidate.is_file():
                raise FileNotFoundError(f"Project export not found: {file_name}")
            project_id = self._resolve_export_project_id(candidate)
            try:
                self.persistence.get_project(user_id, project_id)
            except KeyError:
                raise PermissionError("Project export is not available for this user.")
            return candidate
