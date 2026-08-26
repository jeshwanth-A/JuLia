from __future__ import annotations

import pytest

from agents import (
    AgentDefinition,
    AgentInstance,
    enforce_child_capability_inheritance,
)
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager
from system import (
    ActionLogRecord,
    CapabilityEnvelope,
    CapabilityMatrixRecord,
    ConfirmationPolicyRecord,
    ConfirmationRule,
    FileRecord,
    ItemRecord,
    PHASE1_CRUD_MATRIX_V1,
    PHASE1_OWNERSHIP_RULES_V1,
    ProvenanceMetadata,
    RUNTIME_CONTRACT_VOCABULARY_V1,
    RUNTIME_SCHEMA_NAMES_V1,
    SavedViewRecord,
    SystemDefinition,
    VisionRecord,
    WorkItemRecord,
)
from tools import ComputeRequirements, OutputSchema, ParamSchema, ToolDefinition
from views import BaseViewTemplate, RESET_GUARANTEES, ViewDefinition, ViewManager


def test_system_definition_contract_and_provenance_shape() -> None:
    system = SystemDefinition()
    payload = system.to_dict()

    assert payload["system_id"] == "julia.system"
    assert payload["capabilities"]["can_register_tools"] is True
    assert payload["storage_ownership"]["visions"].endswith(
        "user/profiles/local/visions"
    )
    assert payload["storage_ownership"]["files"].endswith("user/profiles/local/files")
    assert payload["storage_ownership"]["views"].endswith(
        "user/profiles/local/state/views"
    )
    assert payload["storage_ownership"]["work_items"].endswith(
        "user/profiles/local/state/artifacts"
    )
    assert "artifacts" not in payload["storage_ownership"]
    assert payload["storage_ownership"]["action_logs"].endswith(
        "user/profiles/local/logs/actions"
    )
    assert payload["provenance"]["created_by"] == "system"
    assert payload["provenance"]["source"] == "local"
    assert payload["provenance"]["version"] == "1.0.0"


def test_runtime_contract_vocabulary_and_schema_names_are_frozen() -> None:
    assert RUNTIME_SCHEMA_NAMES_V1["capability_matrix"] == "capability_matrix_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"] == "confirmation_policy_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["file_record"] == "file_record_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["item_record"] == "item_record_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["work_item_record"] == "work_item_record_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["vision_record"] == "vision_record_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["action_log"] == "action_log_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["saved_view"] == "saved_view_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["crud_matrix"] == "crud_matrix_v1"
    assert RUNTIME_SCHEMA_NAMES_V1["ownership_rules"] == "ownership_rules_v1"
    assert "artifact_record" not in RUNTIME_SCHEMA_NAMES_V1
    assert "asset_record" not in RUNTIME_SCHEMA_NAMES_V1
    assert (
        RUNTIME_CONTRACT_VOCABULARY_V1["vision"] == "primary JuLia content/data object"
    )
    assert "workspace/chat object" in RUNTIME_CONTRACT_VOCABULARY_V1["work_item"]
    assert "presentation/state layer" in RUNTIME_CONTRACT_VOCABULARY_V1["view"]
    assert RUNTIME_CONTRACT_VOCABULARY_V1["file"] == "path-backed object on disk"
    assert "ephemeral runtime object" in RUNTIME_CONTRACT_VOCABULARY_V1["item"]
    assert "promotable to a vision" in RUNTIME_CONTRACT_VOCABULARY_V1["item"]
    assert (
        RUNTIME_CONTRACT_VOCABULARY_V1["tool"]
        == "executable capability or action surface"
    )
    assert "work item" in RUNTIME_CONTRACT_VOCABULARY_V1["response"]
    assert "asset" not in RUNTIME_CONTRACT_VOCABULARY_V1
    assert "artifact" not in RUNTIME_CONTRACT_VOCABULARY_V1


def test_phase1_crud_matrix_and_ownership_rules_are_frozen() -> None:
    assert (
        PHASE1_CRUD_MATRIX_V1["agents"]["user_api"]["update"] == "/api/agent/{agent_id}"
    )
    assert PHASE1_CRUD_MATRIX_V1["tools"]["user_api"]["create"] == "/api/tools"
    assert (
        PHASE1_CRUD_MATRIX_V1["saved_views"]["user_api"]["update"]
        == "/api/runtime/views/{view_id}"
    )
    assert PHASE1_CRUD_MATRIX_V1["visions"]["user_api"]["create"] == "/api/visions"
    assert PHASE1_OWNERSHIP_RULES_V1["platform_authority"] == "JuLia"
    assert (
        "settings_ref"
        in PHASE1_OWNERSHIP_RULES_V1["secret_settings"]["browser_contract"]
    )


def test_runtime_backbone_record_shapes_are_stable() -> None:
    capability = CapabilityMatrixRecord(
        permissions={
            "agent_capabilities": {"can_manage_visions": True},
            "tool_permission_defaults": {"*": "ask"},
        },
        tool_exposure={"enabled_tools": ["write_file"]},
        backend_api_exposure={"action_logs": "/api/runtime/action-logs"},
        ui_exposure={"right_resource_groups": ["visions", "tools"]},
        current_availability={"tools": {"available": True, "blocked_reason": ""}},
    ).to_dict()
    policy = ConfirmationPolicyRecord(
        mode="tiered",
        auto_approve_under_usd=0.05,
        ask_user_over_usd=5.0,
        rules=[
            ConfirmationRule(
                surface="local_tools",
                scope="estimated_cost_usd <= 0.05",
                confirmation_rule="auto_approve",
            )
        ],
    ).to_dict()
    file_record = FileRecord(
        file_id="file_demo",
        title="Demo file",
        location="files/demo.txt",
        source_tool_name="write_file",
        project_id="project_demo",
    ).to_dict()
    item = ItemRecord(
        item_id="item_demo",
        kind="response",
        title="Demo item",
        content="Done.",
        session_id="session_demo",
    ).to_dict()
    work_item = WorkItemRecord(
        work_item_id="work_item_demo",
        kind="assistant_response",
        title="Demo work item",
        content="Done.",
    ).to_dict()
    vision = VisionRecord(
        vision_id="vision_demo",
        kind="image",
        title="Demo vision",
        source="upload",
        location="visions/demo.png",
        project_id="project_demo",
    ).to_dict()
    action = ActionLogRecord(
        action_id="action_demo",
        tool_name="write_file",
        output={"output_type": "file", "durable_write": True},
        input_payload={"path": "notes.txt"},
        job_id="job_demo",
        checkpoint_id="checkpoint_demo",
        budget_snapshot={"remaining_usd": 5.0},
        risk={"estimated_usd": 1.25},
        approval_request={"required": True, "approval_state": "pending"},
        related_action_id="action_parent",
    ).to_dict()
    saved_view = SavedViewRecord(view_id="view_demo", name="Front").to_dict()

    assert capability["schema"] == RUNTIME_SCHEMA_NAMES_V1["capability_matrix"]
    assert capability["permissions"]["agent_capabilities"]["can_manage_visions"] is True
    assert capability["tool_exposure"]["enabled_tools"] == ["write_file"]
    assert (
        capability["backend_api_exposure"]["action_logs"] == "/api/runtime/action-logs"
    )
    assert (
        capability["contract_metadata"]["crud_matrix"]["tools"]["user_api"]["create"]
        == "/api/tools"
    )
    assert (
        capability["contract_metadata"]["ownership_rules"]["platform_authority"]
        == "JuLia"
    )
    assert policy["schema"] == RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"]
    assert policy["rules"][0]["confirmation_rule"] == "auto_approve"
    assert file_record["schema"] == RUNTIME_SCHEMA_NAMES_V1["file_record"]
    assert file_record["project_id"] == "project_demo"
    assert item["schema"] == RUNTIME_SCHEMA_NAMES_V1["item_record"]
    assert item["session_id"] == "session_demo"
    assert work_item["schema"] == RUNTIME_SCHEMA_NAMES_V1["work_item_record"]
    assert vision["schema"] == RUNTIME_SCHEMA_NAMES_V1["vision_record"]
    assert vision["project_id"] == "project_demo"
    assert action["schema"] == RUNTIME_SCHEMA_NAMES_V1["action_log"]
    assert action["job_id"] == "job_demo"
    assert action["checkpoint_id"] == "checkpoint_demo"
    assert action["approval_request"]["approval_state"] == "pending"
    assert saved_view["schema"] == RUNTIME_SCHEMA_NAMES_V1["saved_view"]
    assert saved_view["view_type"] == "PERSPECTIVE"
    assert saved_view["settings_snapshot"] == {}
    assert saved_view["persistence_scope"] == {}


def test_capability_envelope_inheritance_contract() -> None:
    parent = CapabilityEnvelope(can_manage_plugins=False, can_manage_visions=True)
    child_ok = parent.derive_child({"can_manage_visions": True})
    assert child_ok.can_manage_visions is True

    with pytest.raises(ValueError, match="cannot exceed creator envelope"):
        parent.derive_child({"can_manage_plugins": True})

    child = CapabilityEnvelope(can_manage_plugins=False, can_manage_visions=True)
    enforce_child_capability_inheritance(parent, child)


def test_tool_definition_contract_carries_execution_and_provenance_fields() -> None:
    tool = ToolDefinition(
        name="demo",
        description="demo tool",
        parameters={
            "value": ParamSchema(type="string", required=True),
        },
        handler=lambda args: args,
        output_schema=OutputSchema(type="object", description="demo output"),
        compute=ComputeRequirements(memory_mb=256, timeout_seconds=10),
        provenance=ProvenanceMetadata(
            created_by="test",
            parent_id="parent-tool",
            source="dynamic",
            version="1.2.3",
        ),
    )

    assert tool.parameters["value"].required is True
    assert tool.output_schema is not None
    assert tool.output_schema.to_json_schema()["type"] == "object"
    assert tool.compute is not None
    assert tool.compute.to_dict()["memory_mb"] == 256
    assert tool.provenance.to_dict()["created_by"] == "test"
    assert tool.provenance.to_dict()["parent_id"] == "parent-tool"


def test_tool_manager_schema_includes_provenance_metadata(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="echo",
            description="echo",
            parameters={"value": ParamSchema(type="string")},
            handler=lambda args: {"value": args.get("value")},
            provenance=ProvenanceMetadata(
                created_by="tests",
                source="local",
                version="9.9.9",
            ),
        )
    )

    listed = manager.list_tools()
    assert listed[0]["provenance"]["created_by"] == "tests"
    schemas = manager.get_tool_schemas()
    assert schemas[0]["provenance"]["version"] == "9.9.9"


def test_dynamic_tool_registration_sets_dynamic_provenance(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    result = manager.execute(
        "register_tool",
        {
            "name": "phase1_dynamic",
            "description": "Phase 1 dynamic contract",
            "parameters": {"mode": {"type": "string", "required": True}},
            "defaults": {"mode": "safe"},
            "_cost_approved": True,
        },
    )

    assert result["registered"] is True
    tool_payload = result["tool"]
    assert tool_payload["source"] == "dynamic"
    assert tool_payload["provenance"]["created_by"] == "tool.register"
    assert tool_payload["provenance"]["source"] == "dynamic"


def test_agent_contract_shapes_and_child_permission_rule() -> None:
    definition = AgentDefinition(
        agent_id="agent.opencodex",
        name="OpenCode",
        adapter="fallback",
        capabilities=CapabilityEnvelope(can_register_tools=False),
    )
    instance = AgentInstance(
        instance_id="inst-1",
        definition_id=definition.agent_id,
        capabilities=definition.capabilities,
        creator_id="system",
        checkpoints=[{"checkpoint_id": "checkpoint_demo"}],
        pause_state={"status": "paused"},
        budget_spent_usd=1.5,
        approval_history=[{"action_id": "action_demo", "approved": True}],
    )

    assert definition.to_dict()["agent_id"] == "agent.opencodex"
    assert definition.to_dict()["adapter_id"] == "fallback"
    assert definition.to_dict()["capability_envelope"]["can_register_tools"] is False
    assert instance.to_dict()["definition_id"] == "agent.opencodex"
    assert instance.to_dict()["checkpoints"] == [{"checkpoint_id": "checkpoint_demo"}]
    assert instance.to_dict()["pause_state"]["status"] == "paused"

    creator_caps = CapabilityEnvelope(can_register_tools=False)
    child_caps = CapabilityEnvelope(can_register_tools=False)
    enforce_child_capability_inheritance(creator_caps, child_caps)

    with pytest.raises(ValueError, match="cannot exceed creator permissions"):
        enforce_child_capability_inheritance(
            creator_caps,
            CapabilityEnvelope(can_register_tools=True),
        )


def test_view_contracts_and_reset_guarantees() -> None:
    definition = ViewDefinition(
        view_id="front",
        name="Front",
        view_type="FRONT",
        state={"name": "Front"},
    )
    base = BaseViewTemplate(state={"name": "Isometric", "view_type": "ISOMETRIC"})

    payload = definition.to_dict()
    assert payload["view_id"] == "front"
    assert base.to_dict()["protected"] is True
    assert "reset_view" in RESET_GUARANTEES.to_dict()
    assert "reset_to_base" in RESET_GUARANTEES.to_dict()


def test_view_manager_reset_view_and_reset_to_base() -> None:
    manager = ViewManager()

    front = manager.get_view("Front")
    assert front is not None
    original_position = tuple(front.camera.position)

    front.camera.position = (123.0, 456.0, 789.0)
    reset_ok = manager.reset_view("Front")
    assert reset_ok is True
    reset_front = manager.get_view("Front")
    assert reset_front is not None
    assert tuple(reset_front.camera.position) == original_position

    manager.set_active_view("Top")
    top = manager.get_view("Top")
    assert top is not None
    top.camera.position = (1.0, 2.0, 3.0)

    base_reset_ok = manager.reset_to_base()
    assert base_reset_ok is True
    top_after = manager.get_view("Top")
    assert top_after is not None
    assert tuple(top_after.camera.position) != (1.0, 2.0, 3.0)


def test_context_store_vision_has_provenance_metadata(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    vision = store.create_vision(
        kind="image",
        title="sample",
        source="upload",
        location="visions/sample.png",
        parent_vision_id="parent-vision",
    )
    assert vision.provenance.created_by == "user.upload"
    assert vision.provenance.parent_id == "parent-vision"
    assert vision.provenance.source == "upload"

    reloaded = ContextStore(root=tmp_path)
    loaded_vision = reloaded.get_vision(vision.id)
    assert loaded_vision is not None
    assert loaded_vision.provenance.created_by == "user.upload"
    assert loaded_vision.provenance.parent_id == "parent-vision"


def test_context_store_persists_runtime_backbone_records(tmp_path) -> None:
    store = ContextStore(root=tmp_path)
    file_path = tmp_path / "notes.txt"
    file_path.write_text("runtime notes", encoding="utf-8")
    file_record = store.register_file(
        file_path,
        title="Runtime notes",
        source="write_file",
        source_tool_name="write_file",
    )
    vision = store.create_vision(
        kind="image",
        title="runtime vision",
        source="generate",
        location="visions/runtime.png",
    )
    promoted = store.promote_file_to_vision(
        file_record.file_id,
        title="Runtime note vision",
    )
    work_item = store.create_work_item(
        title="Runtime work item",
        kind="assistant_response",
        content="Completed a bounded local action.",
        related_vision_ids=[vision.id],
        related_file_ids=[file_record.file_id],
        related_tool_ids=["write_file"],
    )
    action = store.create_action_log(
        tool_name="write_file",
        input_payload={"path": "runtime_note.txt"},
        output={"output_type": "file", "durable_write": True},
        job_id="job_demo",
        checkpoint_id="checkpoint_demo",
        budget_snapshot={"remaining_usd": 3.0},
        risk={"estimated_usd": 0.5},
        approval_request={"required": False, "approval_state": "not_required"},
        related_action_id="action_parent",
    )
    checkpoint = store.create_job_checkpoint(
        job_id="job_demo",
        state={"request": {"tool": "write_file"}},
        view_state={"name": "Simulation View", "view_type": "SIMULATION"},
        metadata={"reason": "Paused for review"},
    )
    saved_view = store.save_view(
        name="Front",
        state={
            "name": "Front",
            "camera": {"mode": "front"},
            "layout": {"split_ratio": 0.42},
            "panels": {"context": {"visible": False}},
        },
        view_type="FRONT",
        settings_snapshot={"loop": {"show_thinking": False}},
        persistence_scope={
            "persistent": ["camera", "layout", "panels"],
            "transient": ["transient"],
        },
    )

    reloaded = ContextStore(root=tmp_path)
    reloaded_file = reloaded.get_file_record(file_record.file_id)
    vision_record = reloaded.get_vision_record(vision.id)
    promoted_record = reloaded.get_vision_record(promoted.id)
    reloaded_work_item = reloaded.get_work_item(work_item.work_item_id)
    reloaded_action = reloaded.get_action_log(action.action_id)
    reloaded_view = reloaded.get_saved_view(saved_view.view_id)

    assert reloaded_file is not None
    assert reloaded_file.related_vision_ids == [promoted.id]
    assert vision_record is not None
    assert vision_record.storage_ref.endswith(".record.json")
    assert promoted_record is not None
    assert promoted_record.source_file_id == file_record.file_id
    assert reloaded_work_item is not None
    assert reloaded_work_item.related_vision_ids == [vision.id]
    assert reloaded_work_item.related_file_ids == [file_record.file_id]
    assert reloaded_work_item.related_tool_ids == ["write_file"]
    assert reloaded_action is not None
    assert reloaded_action.tool_name == "write_file"
    assert reloaded_action.job_id == "job_demo"
    assert reloaded_action.checkpoint_id == "checkpoint_demo"
    assert reloaded_action.budget_snapshot["remaining_usd"] == 3.0
    assert reloaded_action.related_action_id == "action_parent"
    assert reloaded_view is not None
    assert reloaded_view.state["camera"]["mode"] == "front"
    assert reloaded_view.view_type == "FRONT"
    assert reloaded_view.settings_snapshot["loop"]["show_thinking"] is False
    assert reloaded_view.persistence_scope["persistent"] == [
        "camera",
        "layout",
        "panels",
    ]
    assert reloaded.get_job_checkpoint(checkpoint["checkpoint_id"]) is not None
