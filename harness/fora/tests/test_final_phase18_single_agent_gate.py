from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.nonstop_service import NonstopRunService
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.tests.test_phase2_turn_orchestrator import (
    _NullLock,
    _TrackingContextStore,
    _build_kernel_bundle,
)


USER_ID = "phase18-user"


class _Phase18ToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()
        self.access_scope_calls: list[dict[str, str]] = []

    def get_tool_schemas(self, include_hidden: bool = False):
        return [
            {
                "name": "read_file",
                "description": "Read a scoped workspace file.",
                "scope_class": "system",
                "category": "files",
            },
            {
                "name": "write_file",
                "description": "Write a scoped workspace file.",
                "scope_class": "system",
                "category": "files",
            },
            {
                "name": "register_tool",
                "description": "Register a generated project tool.",
                "scope_class": "system",
                "category": "tools",
            },
            {
                "name": "test_tool",
                "description": "Run a generated tool test.",
                "scope_class": "system",
                "category": "tools",
            },
            {
                "name": "search_store",
                "description": "Search the Forge capability store.",
                "scope_class": "package",
                "category": "store",
            },
        ]

    def get_route_candidates(self, **_kwargs):
        return [
            {
                "route_id": "phase18.read_file",
                "label": "Read workspace file",
                "tool_names": ["read_file"],
                "allowed": True,
            }
        ]

    def get_capability_matrix(self, **_kwargs):
        return {
            "current_availability": {
                "tools": {"available": True},
                "store": {"available": True},
            }
        }

    @contextmanager
    def access_scope_binding(self, *, access_scope: str | None = None, project_id: str | None = None):
        self.access_scope_calls.append(
            {
                "access_scope": access_scope or "",
                "project_id": project_id or "",
            }
        )
        yield


class _Phase18AgentManager:
    def __init__(self, *, fail_verification: bool = False) -> None:
        self.fail_verification = fail_verification
        self.calls: list[dict[str, Any]] = []

    def respond_bounded(self, query: str, context, **metadata):
        self.calls.append(
            {
                "query": query,
                "context": context,
                "metadata": dict(metadata),
            }
        )

        assert context.taskation_mode == "single_agent"
        assert context.capability_selection == [
            "use_existing_tools",
            "create_tools",
            "use_store",
        ]
        assert context.control_policy == "forge_chooses"
        assert context.continuation_mode == "checkpoint"
        assert context.memory_scope == "workspace"
        assert context.access_scope == "workspace"
        assert context.selected_file_refs == ["files/phase18-brief.md"]
        assert context.selected_tool_ids == ["read_file"]
        assert context.selected_program_refs == ["program.phase18"]
        assert context.session_overrides["selected_model_token"] == "openai/gpt-5.5-test"
        assert context.captured_turn_context["selected_model_token"] == "openai/gpt-5.5-test"
        assert metadata["route_candidates"][0]["tool_names"] == ["read_file"]

        if self.fail_verification:
            return {
                "response": "Verification failed; I am stopping with the failed check visible.",
                "status": "failed",
                "steps": [
                    {
                        "tool_calls": [
                            {
                                "name": "test_tool",
                                "arguments": {"tool_id": "phase18_formatter"},
                            }
                        ],
                        "observations": [
                            {
                                "tool_name": "test_tool",
                                "success": False,
                                "error": "expected formatted output marker",
                                "result": {"tool_id": "phase18_formatter"},
                            }
                        ],
                    }
                ],
                "model_used": "openai/gpt-5.5-test",
            }

        return {
            "response": (
                "Single Agent captured context, used existing tools, created and "
                "tested a project tool, searched store capability, and persisted "
                "verified output."
            ),
            "status": "complete",
            "steps": [
                {
                    "tool_calls": [
                        {
                            "name": "read_file",
                            "arguments": {"path": "files/phase18-brief.md"},
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "read_file",
                            "success": True,
                            "result": {
                                "file_id": "files/phase18-brief.md",
                                "path": "files/phase18-brief.md",
                            },
                        }
                    ],
                },
                {
                    "tool_calls": [
                        {
                            "name": "write_file",
                            "arguments": {
                                "path": "files/phase18-output.md",
                                "content": "phase 18 verified output",
                            },
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "write_file",
                            "success": True,
                            "result": {
                                "file_id": "files/phase18-output.md",
                                "path": "files/phase18-output.md",
                            },
                        }
                    ],
                },
                {
                    "tool_calls": [
                        {
                            "name": "register_tool",
                            "arguments": {"name": "phase18_formatter"},
                        },
                        {
                            "name": "test_tool",
                            "arguments": {"tool_id": "phase18_formatter"},
                        },
                    ],
                    "observations": [
                        {
                            "tool_name": "register_tool",
                            "success": True,
                            "result": {
                                "tool_id": "phase18_formatter",
                                "tool": {
                                    "tool_id": "phase18_formatter",
                                    "source": "project",
                                    "test_status": "registered",
                                    "is_dynamic": True,
                                },
                            },
                        },
                        {
                            "tool_name": "test_tool",
                            "success": True,
                            "result": {
                                "tool_id": "phase18_formatter",
                                "status": "passed",
                            },
                        },
                    ],
                },
                {
                    "tool_calls": [
                        {
                            "name": "search_store",
                            "arguments": {"query": "phase18 audit helper"},
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "search_store",
                            "success": True,
                            "result": {
                                "results": [
                                    {
                                        "package_id": "pkg.phase18.audit",
                                        "name": "Phase 18 audit helper",
                                        "description": "Store capability proof.",
                                    }
                                ]
                            },
                        }
                    ],
                },
            ],
            "model_used": "openai/gpt-5.5-test",
        }


class _Phase18Runtime:
    def __init__(self, *, tool_manager, agent_manager, turn_kernel, proposal_manager, task_graph_service):
        self.tool_manager = tool_manager
        self.agent_manager = agent_manager
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.agent_lock = _NullLock()
        self.memory_service = None
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


def _service(tmp_path: Path, *, fail_verification: bool = False):
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _Phase18ToolManager()
    agent_manager = _Phase18AgentManager(fail_verification=fail_verification)
    runtime = _Phase18Runtime(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    service = AgentService(
        runtime_provider=lambda **_kwargs: runtime,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    return service, runtime, turn_kernel, agent_manager


def _single_agent_context() -> Dict[str, Any]:
    return {
        "user_id": USER_ID,
        "project_id": "project.phase18",
        "session_id": "session.phase18",
        "context_type": "coding",
        "selected_file_refs": ["files/phase18-brief.md"],
        "selected_tool_ids": ["read_file"],
        "selected_program_refs": ["program.phase18"],
        "capability_selection": [
            "use_existing_tools",
            "create_tools",
            "use_store",
        ],
        "control_policy": "forge_chooses",
        "continuation_mode": "checkpoint",
        "taskation_mode": "single_agent",
        "memory_scope": "workspace",
        "access_scope": "workspace",
        "session_overrides": {
            "selected_model_token": "openai/gpt-5.5-test",
            "capability_selection": [
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
            "control_policy": "forge_chooses",
            "continuation_mode": "checkpoint",
            "taskation_mode": "single_agent",
            "memory_scope": "workspace",
            "access_scope": "workspace",
        },
        "captured_turn_context": {
            "schema": "forge_captured_turn_context_v1",
            "project_id": "project.phase18",
            "session_id": "session.phase18",
            "selected_model_token": "openai/gpt-5.5-test",
            "taskation_mode": "single_agent",
            "capability_selection": [
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
            "continuation_mode": "checkpoint",
            "control_policy": "forge_chooses",
            "memory_scope": "workspace",
            "access_scope": "workspace",
            "selected_file_refs": ["files/phase18-brief.md"],
            "selected_tool_ids": ["read_file"],
            "selected_program_refs": ["program.phase18"],
        },
    }


def _block_types(payload: Dict[str, Any]) -> set[str]:
    irb = payload.get("irb") or payload.get("response_interaction") or {}
    return {
        str(block.get("block_type"))
        for block in list(irb.get("blocks") or [])
        if isinstance(block, dict)
    }


def _action_types(payload: Dict[str, Any]) -> set[str]:
    irb = payload.get("irb") or payload.get("response_interaction") or {}
    return {
        str(action.get("action_type"))
        for action in list(irb.get("actions") or [])
        if isinstance(action, dict)
    }


def _resource_kinds(payload: Dict[str, Any]) -> set[str]:
    irb = payload.get("irb") or payload.get("response_interaction") or {}
    return {
        str(resource.get("kind"))
        for resource in list(irb.get("resources") or [])
        if isinstance(resource, dict)
    }


def test_phase18_single_agent_captures_cultivates_verifies_persists_and_surfaces_controls(
    tmp_path: Path,
) -> None:
    service, runtime, turn_kernel, agent_manager = _service(tmp_path)

    payload = service.query(
        "Use read_file, create and test a formatter tool, search store capability, then save verified output.",
        _single_agent_context(),
    )

    assert agent_manager.calls
    assert payload["schema"] == "response_envelope_v1"
    assert payload["status"] == "complete"
    assert payload["action_truth"]["schema"] == "action_truth_v1"
    truth_states = {row["state"] for row in payload["action_truth"]["states"]}
    assert {"attempted", "changed", "verified"}.issubset(truth_states)
    assert {"action_truth", "continuation", "resource", "capability_resolution"}.issubset(
        _block_types(payload)
    )
    assert "start_nonstop" in _action_types(payload)
    assert {"file", "tool"}.issubset(_resource_kinds(payload))

    latest_turn = turn_kernel.get_latest_turn("session.phase18")
    assert latest_turn is not None
    request = latest_turn.intent_frame["request"]
    assert request["taskation_mode"] == "single_agent"
    assert request["capability_selection"] == [
        "use_existing_tools",
        "create_tools",
        "use_store",
    ]
    assert request["memory_scope"] == "workspace"
    assert request["access_scope"] == "workspace"
    outcome = latest_turn.intent_frame["turn_outcome"]
    assert outcome["taskation_mode"] == "single_agent"
    assert outcome["action_truth"]["schema"] == "action_truth_v1"
    assert outcome["response_interaction"]["schema"] == "forge_irb_v2"
    assert outcome["work_item_ref"]
    assert runtime.tool_manager.context_store.updated
    assert runtime.tool_manager.access_scope_calls[-1] == {
        "access_scope": "workspace",
        "project_id": "project.phase18",
    }


def test_phase18_failed_verification_stops_honestly_with_recovery_controls(
    tmp_path: Path,
) -> None:
    service, _runtime, turn_kernel, _agent_manager = _service(
        tmp_path,
        fail_verification=True,
    )

    payload = service.query(
        "Use read_file and test the generated formatter, but report failed verification honestly.",
        _single_agent_context(),
    )

    assert payload["status"] == "failed"
    assert "failed" in payload["public_text"].lower()
    truth_states = {row["state"] for row in payload["action_truth"]["states"]}
    assert "failed" in truth_states
    assert "retry" in _action_types(payload)
    assert "switch_agent_mode" in _action_types(payload)
    latest_turn = turn_kernel.get_latest_turn("session.phase18")
    assert latest_turn.intent_frame["turn_outcome"]["status"] == "failed"
    assert latest_turn.intent_frame["turn_outcome"]["action_truth"]["schema"] == "action_truth_v1"


class _Phase18NonstopAgentService:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def query(self, text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        context_payload = dict(context or {})
        self.calls.append({"text": text, "context": context_payload})
        return {
            "turn_id": "turn.phase18.nonstop.1",
            "status": "complete",
            "public_text": "Nonstop made one verified Single Agent step.",
            "response": "Nonstop made one verified Single Agent step.",
            "action_truth": {
                "schema": "action_truth_v1",
                "turn_id": "turn.phase18.nonstop.1",
                "session_id": context_payload["session_id"],
                "project_id": context_payload["project_id"],
                "summary": "Nonstop verified one step.",
                "states": [
                    {
                        "state": "planned",
                        "description": "Continue the Single Agent objective.",
                    },
                    {
                        "state": "attempted",
                        "description": "Ran one governed iteration.",
                    },
                    {
                        "state": "changed",
                        "description": "Persisted phase18-nonstop.md.",
                        "file_ref": "files/phase18-nonstop.md",
                    },
                    {
                        "state": "verified",
                        "description": "Verified phase18-nonstop.md.",
                    },
                    {
                        "state": "next",
                        "description": "Pause at the checkpoint for inspection.",
                    },
                ],
            },
            "irb": {
                "schema": "forge_irb_v2",
                "resources": [
                    {
                        "resource_id": "file.files/phase18-nonstop.md",
                        "kind": "file",
                        "label": "phase18-nonstop.md",
                    }
                ],
            },
            "usage": {"total_tokens": 24, "cost_usd": 0.01},
        }


def test_phase18_nonstop_uses_single_agent_context_memory_scope_and_checkpoint_persistence(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    persistence = PersistenceService()
    project = persistence.create_project(USER_ID, "Phase 18", "chair", {}, {})
    conversation = persistence.create_conversation(USER_ID, project["id"], messages=[])
    agent_service = _Phase18NonstopAgentService()
    nonstop = NonstopRunService(persistence=persistence, agent_service=agent_service)

    run_id = nonstop.start(
        USER_ID,
        {
            "project_id": project["id"],
            "session_id": conversation["id"],
            "objective": "Prove Single Agent Nonstop gate.",
            "selected_model_token": "openai/gpt-5.5-test",
            "agent_structure": "single_agent",
            "capability_selection": [
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
            "control_policy": "forge_chooses",
            "memory_scope": "all_projects",
            "access_scope": "workspace",
            "budget": {"max_iterations": 1, "max_no_progress_iterations": 5},
        },
    )["run"]["run_id"]

    result = nonstop.run_one_iteration(USER_ID, run_id)["run"]

    assert result["status"] == "budget_exhausted"
    assert result["agent_structure"] == "single_agent"
    assert result["continuation_mode"] == "nonstop"
    assert result["memory_scope"] == "workspace"
    assert result["access_scope"] == "workspace"
    assert result["capability_selection"] == [
        "use_existing_tools",
        "create_tools",
        "use_store",
    ]
    assert result["last_action_truth"]["schema"] == "action_truth_v1"
    assert len(result["checkpoints"]) == 1
    call_context = agent_service.calls[0]["context"]
    assert call_context["taskation_mode"] == "single_agent"
    assert call_context["continuation_mode"] == "nonstop"
    assert call_context["memory_scope"] == "workspace"
    assert call_context["captured_turn_context"]["nonstop_run_id"] == run_id
    assert call_context["session_overrides"]["selected_model_token"] == "openai/gpt-5.5-test"
