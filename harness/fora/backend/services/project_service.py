"""Project and conversation persistence service."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from harness.fora.backend.runtime import SUPPORTED_MODELS, get_runtime
from harness.fora.backend.services.marketplace_account_service import MarketplaceAccountService
from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.project_workspace import (
    WORKSPACE_PATH_STATE_KEYS,
    ensure_workspace_path_in_state,
    extract_workspace_path_raw,
    is_locked_project,
    normalize_workspace_path,
    workspace_path_from_project,
)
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
LEGACY_PROJECT_MODEL_ALIASES = {"workspace": "chair"}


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

    def _project_state(self, project: Dict[str, Any] | None) -> Dict[str, Any]:
        payload = dict(project or {})
        state = payload.get("state") or payload.get("state_json")
        if isinstance(state, dict):
            return dict(state)
        if isinstance(state, str) and state.strip():
            try:
                parsed = json.loads(state)
            except (TypeError, ValueError):
                return {}
            return dict(parsed) if isinstance(parsed, dict) else {}
        return {}

    def _is_default_space(self, project: Dict[str, Any] | None) -> bool:
        state = self._project_state(project)
        return (
            str(state.get(DEFAULT_SPACE_STATE_KEY, "") or "").strip().lower()
            == DEFAULT_SPACE_STATE_VALUE
        )

    def _dedupe_default_space_projects(
        self,
        user_id: str,
    ) -> Dict[str, Any] | None:
        projects = self.persistence.list_projects(user_id, include_archived=True)
        default_projects = [
            project for project in projects if self._is_default_space(project)
        ]

        if not default_projects:
            return None

        primary = min(
            default_projects,
            key=lambda project: (
                str(project.get("created_at", "") or ""),
                str(project.get("id", "") or ""),
            ),
        )
        for project in default_projects:
            project_id = str(project.get("id") or "").strip()
            primary_id = str(primary.get("id") or "").strip()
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
        return primary

    def _migrate_project_runtime_config(
        self,
        user_id: str,
        project: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload = self._migrate_project_model_type(user_id, project)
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

    def _migrate_project_model_type(
        self,
        user_id: str,
        project: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Repair the old workspace project kind before runtime activation."""
        payload = dict(project or {})
        model_id = str(payload.get("model_type", "")).strip().lower()
        replacement = LEGACY_PROJECT_MODEL_ALIASES.get(model_id)
        if replacement is None:
            return payload

        project_id = str(payload.get("id") or "").strip()
        if project_id:
            return self.persistence.update_project(
                user_id, project_id, {"model_type": replacement}
            )
        payload["model_type"] = replacement
        return payload

    def _ensure_active_project(self, user_id: str) -> Dict[str, Any] | None:
        self._dedupe_default_space_projects(user_id)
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
        return None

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
            state_payload = self._normalize_workspace_state(state_payload)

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
        return self._with_workspace_fields(project)

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload = dict(changes or {})
        existing_state = self._project_state(
            self.persistence.get_project(user_id, project_id)
        )
        if "model_type" in payload:
            model_type = str(payload.get("model_type", "")).strip().lower()
            if model_type not in SUPPORTED_MODELS:
                raise ValueError(
                    f"model_type must be one of: {', '.join(SUPPORTED_MODELS)}"
                )
            payload["model_type"] = model_type
        if "state" in payload:
            if not isinstance(payload.get("state"), dict):
                raise ValueError("state must be an object.")
            payload["state"] = self._normalize_workspace_state(
                {**existing_state, **dict(payload["state"])}
            )
        if "workspace_path" in payload:
            # Allow top-level workspace_path convenience field.
            raw_workspace_path = payload.pop("workspace_path")
            state = {**existing_state, **dict(payload.get("state") or {})}
            if str(raw_workspace_path or "").strip():
                path = normalize_workspace_path(raw_workspace_path)
                if path is None:
                    raise ValueError(
                        "workspace_path must be an existing directory "
                        f"(got '{raw_workspace_path}')."
                    )
                state["workspace_path"] = str(path)
            else:
                # An empty path is the explicit "detach" action. Remove all
                # compatibility aliases so an older directory value cannot
                # silently reattach the project on the next read.
                payload["workspace_path"] = ""
                for key in WORKSPACE_PATH_STATE_KEYS:
                    state.pop(key, None)
            payload["state"] = self._normalize_workspace_state(state)
        project = self.persistence.update_project(user_id, project_id, payload)
        return self._with_workspace_fields(project)

    def delete_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        self._assert_project_not_locked(project, action="delete")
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
        self._assert_project_not_locked(project, action="archive")
        project = self.persistence.update_project(
            user_id, project_id, {"archived_at": _utc_now()}
        )
        self.account_service.refresh_quota_snapshot(user_id)
        self._ensure_active_project(user_id)
        return project

    @staticmethod
    def _normalize_workspace_state(state: Dict[str, Any]) -> Dict[str, Any]:
        payload = ensure_workspace_path_in_state(state)
        raw = extract_workspace_path_raw(payload)
        if not raw:
            for key in WORKSPACE_PATH_STATE_KEYS:
                payload.pop(key, None)
            return payload
        if raw and normalize_workspace_path(raw) is None:
            raise ValueError(
                f"workspace_path must be an existing directory (got '{raw}')."
            )
        return payload

    @staticmethod
    def _assert_project_not_locked(project: Dict[str, Any], *, action: str) -> None:
        if is_locked_project(project):
            raise ValueError(
                f"Project '{project.get('title') or project.get('name') or project.get('id')}' "
                f"is locked and cannot be {action}d."
            )

    def get_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        project = self._migrate_project_runtime_config(user_id, project)
        return self._with_workspace_fields(project)

    def list_projects(
        self, user_id: str, include_archived: bool = False
    ) -> Dict[str, Any]:
        self._dedupe_default_space_projects(user_id)
        projects = self.persistence.list_projects(
            user_id, include_archived=include_archived
        )
        projects = [
            self._with_workspace_fields(self._migrate_project_runtime_config(user_id, p))
            for p in projects
        ]
        projects.sort(
            key=lambda project: str(project.get("updated_at", "")), reverse=True
        )
        projects.sort(
            key=lambda project: bool(str(project.get("archived_at") or "").strip())
        )
        projects.sort(key=lambda project: 0 if self._is_default_space(project) else 1)
        return {"projects": projects}

    def _with_workspace_fields(self, project: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(project or {})
        old_state = dict(payload.get("state") or {})
        old_raw = extract_workspace_path_raw(old_state)
        path = workspace_path_from_project(payload)
        if path is not None:
            new_raw = str(path)
            payload["workspace_path"] = new_raw
            state = dict(old_state)
            state["workspace_path"] = new_raw
            payload["state"] = state
            # Auto-heal: if the resolved path differs from what was stored
            # (e.g. creator-home fallback after OS change), persist the fix.
            if old_raw and old_raw != new_raw:
                project_id = str(payload.get("id") or "").strip()
                user_id = str(payload.get("owner_user_id") or "").strip()
                if project_id and user_id:
                    try:
                        self.persistence.update_project(
                            user_id, project_id, {"state": state}
                        )
                    except Exception:
                        pass  # best-effort; path is already correct in memory
        payload["locked"] = is_locked_project(payload)
        return payload

    def duplicate_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        source = self.persistence.get_project(user_id, project_id)
        source = self._migrate_project_model_type(user_id, source)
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
        project = self.persistence.get_project(user_id, project_id)
        existing_state = self._project_state(project)
        runtime = self._runtime(user_id)
        with runtime.lock:
            model_id = runtime.active_model_id
            parameters = _builder_parameters(runtime.current_builder())
            runtime_state = self._runtime_state(runtime, model_id, parameters)
            changes: Dict[str, Any] = {
                "model_type": model_id,
                "parameters": parameters,
                "state": self._normalize_workspace_state(
                    {**existing_state, **runtime_state}
                ),
            }
            if isinstance(name, str) and name.strip():
                changes["name"] = name.strip()
        return self.persistence.update_project(user_id, project_id, changes)

    def load_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        project = self.persistence.get_project(user_id, project_id)
        project = self._migrate_project_model_type(user_id, project)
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

    def _enrich_conversation_messages(
        self,
        user_id: str,
        conversation: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Reattach hierarchy / multi-agent run details dropped from older message rows."""
        messages = list(conversation.get("messages") or [])
        if not messages:
            return conversation
        session_id = str(conversation.get("id") or "").strip()
        project_id = str(conversation.get("project_id") or "").strip()
        if not session_id:
            return conversation

        runs_by_id: Dict[str, Dict[str, Any]] = {}
        runs_by_turn: Dict[str, Dict[str, Any]] = {}
        list_runs = getattr(self.persistence, "list_multi_agent_runs", None)
        if callable(list_runs):
            try:
                for run in list_runs(
                    user_id,
                    project_id=project_id or None,
                    session_id=session_id,
                    limit=100,
                ):
                    if not isinstance(run, dict):
                        continue
                    run_id = str(run.get("run_id") or "").strip()
                    turn_id = str(run.get("turn_id") or "").strip()
                    if run_id:
                        runs_by_id[run_id] = run
                    if turn_id:
                        runs_by_turn[turn_id] = run
            except Exception:
                runs_by_id = {}
                runs_by_turn = {}

        enriched: list[Dict[str, Any]] = []
        for raw in messages:
            if not isinstance(raw, dict):
                continue
            message = dict(raw)
            content = str(message.get("content") or message.get("text") or "")
            message["content"] = content
            if not str(message.get("text") or "").strip():
                message["text"] = content

            annotations = message.get("annotations")
            if not isinstance(annotations, list):
                annotations = []
            annotations = [item for item in annotations if isinstance(item, dict)]

            for key in (
                "hierarchy_run",
                "multi_agent_run_graph",
                "super_multi_agent_run_graph",
                "irb",
                "response_interaction",
            ):
                value = message.get(key)
                if isinstance(value, dict) and value and value not in annotations:
                    annotations.append(value)

            has_hierarchy = any(
                str(item.get("schema") or "") == "hierarchy_run_v1"
                or "hierarchy_mode" in item
                or (isinstance(item.get("nodes"), list) and item.get("root_id"))
                for item in annotations
            )
            if not has_hierarchy and str(message.get("role") or "") == "assistant":
                run = None
                run_id = str(
                    message.get("hierarchy_run_id")
                    or message.get("multi_agent_run_id")
                    or message.get("super_multi_agent_run_id")
                    or ""
                ).strip()
                if run_id:
                    run = runs_by_id.get(run_id)
                if run is None:
                    turn_id = str(message.get("turn_id") or "").strip()
                    if not turn_id:
                        msg_id = str(message.get("id") or "")
                        if msg_id.endswith(".assistant"):
                            turn_id = msg_id[: -len(".assistant")]
                    if turn_id:
                        run = runs_by_turn.get(turn_id)
                if isinstance(run, dict) and run:
                    message["hierarchy_run"] = run
                    message.setdefault(
                        "hierarchy_run_id",
                        str(run.get("run_id") or run_id or ""),
                    )
                    message.setdefault(
                        "hierarchy_mode",
                        run.get("hierarchy_mode") or run.get("mode"),
                    )
                    annotations.append(run)

            if annotations:
                message["annotations"] = annotations
            enriched.append(message)

        out = dict(conversation)
        out["messages"] = enriched
        return out

    def list_conversations(self, user_id: str, project_id: str) -> Dict[str, Any]:
        rows = self.persistence.list_conversations(
            user_id=user_id, project_id=project_id
        )
        return {
            "conversations": [
                self._enrich_conversation_messages(user_id, row)
                for row in rows
                if isinstance(row, dict)
            ]
        }

    def get_conversation(
        self, user_id: str, project_id: str, conversation_id: str
    ) -> Dict[str, Any]:
        conversation = self.persistence.get_conversation(user_id, conversation_id)
        if str(conversation.get("project_id", "")) != str(project_id):
            raise ValueError("Conversation does not belong to the requested project.")
        return self._enrich_conversation_messages(user_id, conversation)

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
