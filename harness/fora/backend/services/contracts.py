"""Service contracts used by API dependency injection boundaries."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Literal, Protocol


class AuthServicePort(Protocol):
    def login(self, email: str, password: str) -> Dict[str, Any]: ...

    def signup(
        self,
        email: str,
        password: str,
        name: str = "",
        username: str = "",
    ) -> Dict[str, Any]: ...

    def verify_signup_email_code(
        self,
        challenge_id: str,
        code: str,
        email: str,
        password: str,
        name: str = "",
        username: str = "",
    ) -> Dict[str, Any]: ...

    def verify_login_email_code(
        self,
        challenge_id: str,
        code: str,
    ) -> Dict[str, Any]: ...

    def resend_email_code(
        self,
        challenge_id: str,
    ) -> Dict[str, Any]: ...

    def oauth(self, provider: str) -> Dict[str, Any]: ...

    def exchange_oauth_session(
        self,
        access_token: str,
        refresh_token: str,
    ) -> Dict[str, Any]: ...

    def me(self, authorization: str | None) -> Dict[str, Any]: ...

    def current_user(self, authorization: str | None) -> Dict[str, Any]: ...

    def refresh(
        self,
        refresh_token: str | None,
        authorization: str | None = None,
    ) -> Dict[str, Any]: ...

    def logout(
        self,
        authorization: str | None,
        refresh_token: str | None = None,
    ) -> Dict[str, bool]: ...

    def request_password_reset(self, email: str) -> Dict[str, Any]: ...

    def reset_password(self, token: str, password: str) -> Dict[str, Any]: ...


class MemoryServicePort(Protocol):
    def create_saved_context_note(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def update_saved_context_note(
        self, user_id: str, note_id: str, patch: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def delete_saved_context_note(
        self, user_id: str, note_id: str, *, reason: str = "user_forget"
    ) -> Dict[str, Any]: ...

    def list_saved_context_notes(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str = "active",
    ) -> Dict[str, Any]: ...

    def remember_explicit_memory(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def forget_explicit_memory(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def create_durable_memory(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def update_durable_memory(
        self, user_id: str, memory_id: str, patch: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def delete_durable_memory(
        self, user_id: str, memory_id: str, *, reason: str = "user_forget"
    ) -> Dict[str, Any]: ...

    def list_durable_memories(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        scope: str | None = None,
        status: str = "active",
    ) -> Dict[str, Any]: ...

    def create_summary(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def delete_summary(
        self, user_id: str, summary_id: str, *, reason: str = "user_forget"
    ) -> Dict[str, Any]: ...

    def list_summaries(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        scope: str | None = None,
        status: str = "active",
    ) -> Dict[str, Any]: ...

    def compact(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]: ...

    def record_assembly_trace(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def list_assembly_traces(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        turn_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_tombstones(
        self, user_id: str, *, project_id: str | None = None
    ) -> Dict[str, Any]: ...

    def create_candidate(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def extract_candidates(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def list_candidates(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        status: str | None = None,
    ) -> Dict[str, Any]: ...

    def accept_candidate(self, user_id: str, candidate_id: str) -> Dict[str, Any]: ...

    def reject_candidate(
        self, user_id: str, candidate_id: str, *, reason: str = ""
    ) -> Dict[str, Any]: ...

    def resolve(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]: ...


class AgentServicePort(Protocol):
    def list_agents(self) -> Dict[str, Any]: ...

    def list_adapter_manifests(self) -> Dict[str, Any]: ...

    def get_adapter_settings_schema(self, adapter_id: str) -> Dict[str, Any]: ...

    def register_agent(
        self,
        payload: Dict[str, Any],
        *,
        creator_agent_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def update_agent(
        self,
        agent_id: str,
        payload: Dict[str, Any],
        *,
        creator_agent_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def enable_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]: ...

    def disable_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]: ...

    def delete_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]: ...

    def switch_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]: ...

    def query(
        self, text: str, context: Dict[str, Any] | None = None
    ) -> Dict[str, Any]: ...

    def get_selection_state(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_selection_proposal(self, payload: Dict[str, Any]) -> Dict[str, Any]: ...

    def lock_selection_proposal(self, payload: Dict[str, Any]) -> Dict[str, Any]: ...

    def get_response_interaction(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        work_item_id: str | None = None,
        user_id: Any = None,
        project_id: Any = None,
    ) -> Dict[str, Any]: ...

    def apply_response_interaction(self, payload: Dict[str, Any]) -> Dict[str, Any]: ...

    def get_irb(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        work_item_id: str | None = None,
        user_id: Any = None,
        project_id: Any = None,
    ) -> Dict[str, Any]: ...

    def apply_irb_action(self, payload: Dict[str, Any]) -> Dict[str, Any]: ...

    def continue_response_interaction(
        self,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def run_tool(
        self,
        name: str,
        args: Dict[str, Any] | None = None,
        *,
        user_id: Any = None,
        project_id: Any = None,
        access_scope: Any = None,
    ) -> Any: ...

    def reset(self) -> Dict[str, bool]: ...

    def budget(self) -> Dict[str, Any]: ...


class ConnectorServicePort(Protocol):
    def get_manifest(self) -> Dict[str, Any]: ...

    def invoke(
        self,
        operation: str,
        payload: Dict[str, Any] | None = None,
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]: ...


class ModelServicePort(Protocol):
    def list_models(self, *, user_id: str | None = None) -> Dict[str, Any]: ...

    def get_model(
        self, model_id: str, *, user_id: str | None = None
    ) -> Dict[str, Any]: ...

    def get_mesh(
        self,
        model_id: str,
        tolerance: float = 0.1,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def update_params(
        self,
        model_id: str,
        params: Dict[str, Any],
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def export_model(
        self,
        model_id: str,
        export_format: str,
        filename: str | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def resolve_export_file(
        self,
        model_id: str,
        file_name: str,
        *,
        user_id: str | None = None,
    ) -> Path: ...

    def snapshot(
        self, model_id: str, *, user_id: str | None = None
    ) -> Dict[str, Any]: ...


class NonstopRunServicePort(Protocol):
    def start(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]: ...

    def list(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> Dict[str, Any]: ...

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]: ...

    def pause(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def resume(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
        max_iterations: int = 1,
    ) -> Dict[str, Any]: ...

    def stop(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
        reason: str = "user_stopped",
    ) -> Dict[str, Any]: ...

    def retry(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
        max_iterations: int = 1,
    ) -> Dict[str, Any]: ...

    def recover(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def run_until_idle(
        self,
        user_id: str,
        run_id: str,
        *,
        max_iterations: int = 1,
    ) -> Dict[str, Any]: ...

    def run_one_iteration(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
    ) -> Dict[str, Any]: ...


class MultiAgentRunServicePort(Protocol):
    def list(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> Dict[str, Any]: ...

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]: ...

    def pause_graph(self, user_id: str, run_id: str) -> Dict[str, Any]: ...

    def stop_graph(self, user_id: str, run_id: str) -> Dict[str, Any]: ...

    def retry_child(
        self, user_id: str, run_id: str, child_task_id: str
    ) -> Dict[str, Any]: ...

    def recover_graph(self, user_id: str, run_id: str) -> Dict[str, Any]: ...


class SuperMultiAgentRunServicePort(Protocol):
    def get(self, user_id: str, run_id: str) -> Dict[str, Any]: ...

    def pause_graph(
        self,
        user_id: str,
        run_id: str,
        *,
        actor_id: str = "user",
        reason: str = "User paused the Super graph.",
    ) -> Dict[str, Any]: ...

    def stop_graph(
        self,
        user_id: str,
        run_id: str,
        *,
        actor_id: str = "user",
        reason: str = "User stopped the Super graph.",
    ) -> Dict[str, Any]: ...

    def retry_command(
        self,
        user_id: str,
        run_id: str,
        command_id: str,
    ) -> Dict[str, Any]: ...

    def recover_graph(self, user_id: str, run_id: str) -> Dict[str, Any]: ...


class PluginServicePort(Protocol):
    def list_plugins(self, *, user_id: str | None = None) -> Dict[str, Any]: ...

    def get_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def install_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def uninstall_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def enable_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def disable_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def rollback_plugin(
        self,
        plugin_id: str,
        version: str | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def marketplace(
        self,
        page: int = 1,
        per_page: int = 20,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def upload_plugin(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def apply_preset(
        self,
        preset_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...


class PackageServicePort(PluginServicePort, Protocol):
    """Canonical package-management contract (plugin-compatible transition alias)."""


class ProjectServicePort(Protocol):
    def list_projects(
        self, user_id: str, include_archived: bool = False
    ) -> Dict[str, Any]: ...

    def create_project(
        self,
        user_id: str,
        name: str,
        model_type: str | None = None,
        parameters: Dict[str, Any] | None = None,
        state: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]: ...

    def get_project(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def update_project(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def delete_project(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def archive_project(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def duplicate_project(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def save_runtime_state(
        self,
        user_id: str,
        project_id: str,
        name: str | None = None,
    ) -> Dict[str, Any]: ...

    def load_project(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def list_conversations(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def get_conversation(
        self, user_id: str, project_id: str, conversation_id: str
    ) -> Dict[str, Any]: ...

    def create_conversation(
        self,
        user_id: str,
        project_id: str,
        messages: List[Dict[str, Any]] | None = None,
        summary: str = "",
    ) -> Dict[str, Any]: ...

    def append_conversation_messages(
        self,
        user_id: str,
        project_id: str,
        conversation_id: str,
        messages: List[Dict[str, Any]],
        summary: str | None = None,
    ) -> Dict[str, Any]: ...

    def record_agent_exchange(
        self,
        user_id: str,
        project_id: str,
        query_text: str,
        response_text: str,
        conversation_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def export_project_bundle(
        self, user_id: str, project_id: str
    ) -> Dict[str, Any]: ...

    def resolve_project_export_file(self, user_id: str, file_name: str) -> Path: ...


class SettingsServicePort(Protocol):
    def get_settings(self, user_id: str) -> Dict[str, Any]: ...

    def get_schema(self) -> Dict[str, Any]: ...

    def update_settings(
        self, user_id: str, changes: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def reset_settings(self, user_id: str) -> Dict[str, Any]: ...


class ToolsServicePort(Protocol):
    def list_tools(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_tool_schemas(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        capability_selection: Any = None,
        execution_mode: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_tool(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def update_tool(
        self,
        tool_id: str,
        *,
        enabled: bool | None = None,
        parameters: Dict[str, Any] | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def test_tool(
        self,
        tool_id: str,
        *,
        arguments: Dict[str, Any] | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def delete_tool(
        self,
        tool_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...


class VisionsServicePort(Protocol):
    def list_visions(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        favorite: bool | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_vision(
        self,
        vision_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_vision(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def update_vision(
        self,
        vision_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def delete_vision(
        self,
        vision_id: str,
        *,
        delete_file: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def promote_item(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...


class ItemsServicePort(Protocol):
    def list_items(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_item(
        self,
        item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_item(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def delete_item(
        self,
        item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...


class RuntimeBackboneServicePort(Protocol):
    def get_capability_matrix(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_confirmation_policy(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_view_state(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def update_view_state(
        self,
        payload: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_saved_views(
        self,
        *,
        limit: int = 50,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_saved_view(
        self,
        view_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def save_view(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def update_saved_view(
        self,
        view_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def delete_saved_view(
        self,
        view_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]: ...

    def apply_saved_view(
        self,
        view_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_files(
        self,
        *,
        limit: int = 50,
        role: str | None = None,
        favorite: bool | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_file(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_file(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_file_content(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def resolve_file_download(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> tuple[Path, str, str]: ...

    def update_file_content(
        self,
        file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_file_preview(
        self,
        file_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def update_file(
        self,
        file_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def delete_file(
        self,
        file_id: str,
        *,
        delete_file: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def transfer_file(
        self,
        file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_runnable_files(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def run_runnable_file(
        self,
        runnable_file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_runs(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_run(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def update_run(
        self,
        run_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def delete_run(
        self,
        run_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def execute_run(
        self,
        run_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def stop_run(
        self,
        run_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_run_status(
        self,
        run_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def promote_file_to_vision(
        self,
        file_id: str,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_action_logs(
        self,
        *,
        limit: int = 50,
        tool_name: str | None = None,
        status: str | None = None,
        job_id: str | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_action_log(
        self,
        action_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def approve_action_log(
        self,
        action_id: str,
        *,
        approved: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_job_checkpoints(
        self,
        job_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_job_checkpoint(
        self,
        checkpoint_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_work_items(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        kind: str | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_work_item(
        self,
        work_item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def update_work_item(
        self,
        work_item_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def delete_work_item(
        self,
        work_item_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_visions(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        favorite: bool | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_vision(
        self,
        vision_id: str,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def create_vision(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def update_vision(
        self,
        vision_id: str,
        updates: Dict[str, Any],
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def delete_vision(
        self,
        vision_id: str,
        *,
        delete_file: bool = True,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...


class TestServicePort(Protocol):
    def list_tests(self) -> Dict[str, Any]: ...

    def run_test(
        self,
        test_id: str,
        parameters: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def run_custom_test(
        self,
        code: str,
        name: str = "Custom Test",
        parameters: Dict[str, Any] | None = None,
        model_data: str = "bbox",
        compute: str | None = None,
        model_id: str | None = None,
        user_id: str | None = None,
        trusted_execution: bool = False,
    ) -> Dict[str, Any]: ...

    def list_results(
        self,
        limit: int = 50,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...


class ComputeServicePort(Protocol):
    def provider_status(self) -> Dict[str, Any]: ...

    def run_test(
        self,
        *,
        test_id: str,
        parameters: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
        user_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def run_custom_test(
        self,
        *,
        code: str,
        name: str = "Custom Test",
        parameters: Dict[str, Any] | None = None,
        model_data: str = "bbox",
        compute: str | None = None,
        model_id: str | None = None,
        user_id: str | None = None,
        trusted_execution: bool = False,
    ) -> Dict[str, Any]: ...

    def submit_test_job(
        self,
        *,
        user_id: str,
        test_id: str,
        parameters: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def submit_custom_test_job(
        self,
        *,
        user_id: str,
        code: str,
        name: str = "Custom Test",
        parameters: Dict[str, Any] | None = None,
        model_data: str = "bbox",
        compute: str | None = None,
        model_id: str | None = None,
        current_user: Dict[str, Any] | None = None,
        trusted_execution: bool = False,
    ) -> Dict[str, Any]: ...

    def submit_simulation_job(
        self,
        *,
        user_id: str,
        name: str,
        content: str,
        view_state: Dict[str, Any] | None = None,
        environment: Dict[str, Any] | None = None,
        compute: str | None = None,
        model_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def list_jobs(
        self,
        limit: int = 50,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def list_history(
        self,
        limit: int = 100,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def list_checkpoints(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def cancel_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def pause_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def resume_job(
        self,
        job_id: str,
        checkpoint_id: str | None = None,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def restore_checkpoint(
        self,
        job_id: str,
        checkpoint_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...

    def retry_job(
        self,
        job_id: str,
        *,
        user_id: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]: ...


class BillingServicePort(Protocol):
    def get_subscription(self, user_id: str) -> Dict[str, Any]: ...

    def start_subscription(self, user_id: str, plan_id: str) -> Dict[str, Any]: ...

    def cancel_subscription(self, user_id: str) -> Dict[str, Any]: ...

    def get_seller_onboarding(self, user_id: str) -> Dict[str, Any]: ...

    def create_seller_onboarding(self, user_id: str) -> Dict[str, Any]: ...

    def process_webhook(
        self, *, payload: bytes, signature: str | None
    ) -> Dict[str, Any]: ...

    def create_plugin_checkout(
        self,
        *,
        user_id: str,
        plugin_id: str,
        plugin_name: str,
        amount_cents: int,
        currency: str = "usd",
    ) -> Dict[str, Any]: ...


class MarketplaceStoreServicePort(Protocol):
    def list_packages(
        self,
        *,
        page: int = 1,
        per_page: int = 20,
        query: str | None = None,
        category: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_package(self, package_id: str) -> Dict[str, Any]: ...

    def get_user_entitlements(self, user_id: str) -> Dict[str, Any]: ...

    def submit_review(
        self,
        user_id: str,
        package_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def report_review(
        self,
        user_id: str,
        review_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]: ...


class SellerConsoleServicePort(Protocol):
    def get_seller_profile(self, user_id: str) -> Dict[str, Any]: ...

    def update_seller_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def create_listing(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]: ...

    def update_listing(
        self,
        user_id: str,
        listing_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def create_version(
        self,
        user_id: str,
        listing_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def submit_for_review(self, user_id: str, listing_id: str) -> Dict[str, Any]: ...

    def list_seller_listings(
        self,
        user_id: str,
        *,
        status: str | None = None,
    ) -> Dict[str, Any]: ...

    def get_moderation_feedback(
        self,
        user_id: str,
        listing_id: str,
    ) -> Dict[str, Any]: ...

    def get_seller_finance_summary(self, user_id: str) -> Dict[str, Any]: ...

    def get_payout_status(
        self,
        user_id: str,
        *,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]: ...

    def get_seller_analytics(self, user_id: str) -> Dict[str, Any]: ...

    def get_tax_readiness(self, user_id: str) -> Dict[str, Any]: ...

    def list_notifications(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> Dict[str, Any]: ...


class AdminBackofficeServicePort(Protocol):
    def list_pending_submissions(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]: ...

    def review_submission(
        self,
        submission_id: str,
        decision: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def manage_seller(
        self,
        seller_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def list_refunds(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]: ...

    def process_refund(
        self,
        refund_case_id: str,
        decision: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def list_disputes(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]: ...

    def manage_dispute(
        self,
        dispute_case_id: str,
        *,
        user_id: str,
        is_admin: bool,
        action: str,
        evidence: Dict[str, Any] | None = None,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def list_review_reports(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]: ...

    def moderate_review(
        self,
        review_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def get_finance_reconciliation(
        self,
        *,
        user_id: str,
        is_admin: bool,
        run_id: str | None = None,
    ) -> Dict[str, Any]: ...

    def run_finance_reconciliation(
        self,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]: ...

    def lookup_order(
        self,
        order_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]: ...

    def repair_entitlement(
        self,
        buyer_user_id: str,
        listing_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def emergency_listing_action(
        self,
        plugin_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]: ...

    def get_platform_health(
        self,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]: ...

    def export_audit(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 100,
        actor_id: str | None = None,
        action_type: str | None = None,
    ) -> Dict[str, Any]: ...

    def list_notifications(
        self,
        *,
        user_id: str,
        is_admin: bool,
        limit: int = 50,
    ) -> Dict[str, Any]: ...

    def list_abuse_queue(
        self,
        *,
        user_id: str,
        is_admin: bool,
        state: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]: ...

    def get_account_operations(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]: ...

    def update_account_operations(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def cleanup_storage(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]: ...

    def repair_usage(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...


class MarketplaceAccountServicePort(Protocol):
    def get_profile(
        self,
        user_id: str,
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]: ...

    def update_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]: ...

    def set_forge_name(
        self,
        user_id: str,
        forge_name: str,
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]: ...

    def upload_avatar(
        self,
        user_id: str,
        *,
        file_name: str,
        content_type: str,
        size_bytes: int,
    ) -> Dict[str, Any]: ...

    def list_sessions(self, user_id: str) -> Dict[str, Any]: ...

    def revoke_session(self, user_id: str, session_id: str) -> Dict[str, Any]: ...

    def get_billing_state(self, user_id: str) -> Dict[str, Any]: ...

    def get_receipts(
        self,
        user_id: str,
        *,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]: ...

    def get_billing_portal_url(self, user_id: str) -> Dict[str, Any]: ...

    def get_usage_summary(self, user_id: str) -> Dict[str, Any]: ...

    def get_limits(self, user_id: str) -> Dict[str, Any]: ...

    def get_spend_summary(self, user_id: str) -> Dict[str, Any]: ...

    def list_entitlements(self, user_id: str) -> Dict[str, Any]: ...

    def get_project_settings(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def update_project_settings(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def get_budget_policy(self, user_id: str, project_id: str) -> Dict[str, Any]: ...

    def update_budget_policy(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    def check_upload(
        self,
        user_id: str,
        *,
        file_name: str,
        content_type: str,
        size_bytes: int,
        project_id: str | None = None,
    ) -> Dict[str, Any]: ...


class PersonalizationServicePort(Protocol):
    """Service boundary for Forge-owned personalization state.

    Phase 1 contract.  Agent brains are consumers of the turn injection
    payload produced by this service.  Brains must never call write
    methods directly; all writes go through Forge-owned service routes.
    """

    # ------------------------------------------------------------------
    # User profile
    # ------------------------------------------------------------------

    def get_user_profile(self, user_id: str) -> Dict[str, Any]:
        """Return the durable user preference profile, or system defaults."""
        ...

    def update_user_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        """Persist explicit changes to the user profile.

        Only fields present in `changes` are updated.  Fields not
        present retain their current values.  Caller must be authorised
        by Forge service layer before invoking this method.
        """
        ...

    def reset_user_profile(self, user_id: str) -> Dict[str, Any]:
        """Reset the user profile to system defaults."""
        ...

    # ------------------------------------------------------------------
    # Project profile
    # ------------------------------------------------------------------

    def get_project_profile(self, user_id: str, project_id: str) -> Dict[str, Any]:
        """Return the durable project preference profile, or system defaults."""
        ...

    def update_project_profile(
        self,
        user_id: str,
        project_id: str,
        changes: Dict[str, Any],
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        """Persist explicit changes to the project profile."""
        ...

    def reset_project_profile(self, user_id: str, project_id: str) -> Dict[str, Any]:
        """Reset the project profile to system defaults."""
        ...

    # ------------------------------------------------------------------
    # Turn injection payload (ephemeral, not persisted)
    # ------------------------------------------------------------------

    def get_turn_injection_payload(
        self,
        user_id: str,
        project_id: str,
        *,
        context_type: str = "coding",
        session_id: str = "",
        turn_id: str = "",
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Compute and return the per-turn personalization snapshot.

        Merges system defaults → user profile → project profile →
        session_overrides and returns the serialised TurnInjectionPayload.
        The return value is ephemeral and must not be stored.
        """
        ...

    def list_scoped_memory(
        self,
        user_id: str,
        *,
        scope: str = "conversation",
        project_id: str = "",
        session_id: str = "",
        include_inherited: bool = False,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """List durable scoped memory records."""
        ...

    def create_scoped_memory(
        self,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Create one durable scoped memory record."""
        ...

    def delete_scoped_memory(self, user_id: str, memory_id: str) -> Dict[str, Any]:
        """Delete one durable scoped memory record."""
        ...

    # ------------------------------------------------------------------
    # Proposed preference updates (review flow — Phase 6 prep)
    # ------------------------------------------------------------------

    def list_proposed_updates(self, user_id: str) -> Dict[str, Any]:
        """Return all pending proposed preference updates for this user."""
        ...

    def accept_proposed_update(
        self,
        user_id: str,
        proposal_id: str,
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        """Accept a proposed preference update, promoting it to the profile."""
        ...

    def reject_proposed_update(
        self,
        user_id: str,
        proposal_id: str,
    ) -> Dict[str, Any]:
        """Discard a proposed preference update without applying it."""
        ...

    def revert_preference(
        self,
        user_id: str,
        profile_tier: str,
        category: str,
        *,
        project_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        """Revert a specific preference category back to system defaults.

        profile_tier must be \"user\" or \"project\".
        If profile_tier is \"project\", project_id is required.
        """
        ...

    def list_learning_events(
        self,
        user_id: str,
        *,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """Return recent preference-learning events for this user."""
        ...

    def revert_learning_event(
        self,
        user_id: str,
        event_id: str,
        *,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        """Revert an accepted learned preference update."""
        ...

    # ------------------------------------------------------------------
    # Phase 3 — Collaboration policy engine
    # ------------------------------------------------------------------

    def evaluate_policy(
        self,
        user_id: str,
        project_id: str,
        action_context: Dict[str, Any],
        *,
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Evaluate an action context against the active collaboration policy.

        Returns a serialised PolicyDecision with classification, reason,
        confidence, and annotation.
        """
        ...

    def list_policy_presets(self) -> Dict[str, Any]:
        """Return all available collaboration policy presets."""
        ...

    def get_personalization_transparency(
        self,
        user_id: str,
        project_id: str | None = None,
    ) -> Dict[str, Any]:
        """Return a frontend-safe explanation of active personalization sources."""
        ...

    def get_policy_preset(self, preset_id: str) -> Dict[str, Any]:
        """Return a single policy preset by ID."""
        ...

    def apply_policy_preset(
        self,
        user_id: str,
        project_id: str,
        preset_id: str,
    ) -> Dict[str, Any]:
        """Apply a named policy preset as session overrides.

        Returns the resulting effective policy preview.
        """
        ...

    def record_correction(
        self,
        user_id: str,
        project_id: str,
        original_decision: Dict[str, Any],
        corrected_to: str,
        action_context: Dict[str, Any] | None = None,
        *,
        session_id: str = "",
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Record a user correction of a policy decision.

        Returns the serialised CorrectionRecord with proposed preference
        update for future review.
        """
        ...

    def get_collaboration_prompt_block(
        self,
        user_id: str,
        project_id: str,
        *,
        session_overrides: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Build the collaboration policy prompt block for agent injection.

        Returns the prompt text and metadata about the active policy.
        """
        ...

    def get_convergence_report(
        self,
        user_id: str,
        project_id: str = "",
        *,
        context_type: str = "coding",
    ) -> Dict[str, Any]:
        """Return the Phase 7 personalization evaluation and convergence report.

        Runs the benchmark scenarios defined for low-question, high-explanation,
        speed-first, safety-first, project-convention, and brain-switching
        behavior, then returns aggregate metrics plus the current policy preview.
        """
        ...


class ToolCallPayloadPort(Protocol):
    name: str
    args: Dict[str, Any]


class TestJobKind(Protocol):
    type: Literal["stored_test", "custom_test"]
