"""Orchestration kernel contracts — Phase 0 frozen definitions.

This package contains the canonical contract dataclasses that every
later phase of the orchestration kernel rebuild must obey.  All
contracts are frozen (immutable) and versioned via their schema names.

Contracts to freeze first (from agentfix.md):
  - turn_state_v1
  - observation_record_v1
  - inventory_page_v1
  - inventory_aggregate_v1
  - proposal_selection_v1
  - execution_scope_v1
  - task_graph_v1
  - response_envelope_v1
  - public_step_summary_v1

Flexible for later refinement:
  - planner prompt text
  - internal trace schema details
  - merge heuristics
  - scheduler heuristics
  - adapter-specific prompting
"""

from dataclasses import dataclass, field
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from typing import Any, Dict

from system.contracts.visibility import (
    FORBIDDEN_USER_KEYS,
    FORBIDDEN_USER_PATTERNS,
    VisibilityTier,
    validate_user_visible,
)
from system.contracts.turn_state_v1 import TurnState, TurnStatus
from system.contracts.observation_record_v1 import Completeness, ObservationRecord
from system.contracts.inventory_page_v1 import InventoryPage
from system.contracts.inventory_aggregate_v1 import InventoryAggregate
from system.contracts.proposal_selection_v1 import ProposalSelection, ProposalState
from system.contracts.execution_scope_v1 import ExecutionScope
from system.contracts.task_graph_v1 import (
    SchedulingPolicy,
    TaskGraph,
    TaskNode,
    TaskNodeStatus,
    TaskNodeType,
)
from system.contracts.response_envelope_v1 import ResponseEnvelope
from system.contracts.response_interaction_v1 import (
    InteractionAction,
    InteractionBlock,
    InteractionField,
    InteractionOption,
    ResponseBarView,
    ResponseInteractionCanvas,
    normalize_response_interaction_payload,
)
from system.contracts.public_step_summary_v1 import PublicStepSummary, StepResultType


@dataclass(frozen=True)
class RouteCandidateRecord:
    route_id: str
    label: str = ""
    allowed: bool = True
    configured: bool = True
    locality: str = "local"
    is_external: bool = False
    cost_hint: str = ""
    privacy_hint: str = ""
    tool_names: list[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "route_id": str(self.route_id or "").strip(),
            "label": str(self.label or "").strip(),
            "allowed": bool(self.allowed),
            "configured": bool(self.configured),
            "locality": str(self.locality or "local"),
            "is_external": bool(self.is_external),
            "cost_hint": str(self.cost_hint or ""),
            "privacy_hint": str(self.privacy_hint or ""),
            "tool_names": [str(item).strip() for item in self.tool_names if str(item).strip()],
            "metadata": dict(self.metadata),
        }


def _load_legacy_runtime_contracts():
    module_path = Path(__file__).resolve().parents[1] / "contracts.py"
    module_name = "system._legacy_runtime_contracts"
    spec = spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load legacy contracts module from {module_path}")
    module = module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_LEGACY_RUNTIME_CONTRACTS = _load_legacy_runtime_contracts()
_LEGACY_EXPORT_NAMES = set(getattr(_LEGACY_RUNTIME_CONTRACTS, "__all__", []))
_LEGACY_EXPORT_NAMES.update(
    {
        "PHASE1_CRUD_MATRIX_V1",
        "PHASE1_OWNERSHIP_RULES_V1",
        "MARKETPLACE_SCHEMA_NAMES_V1",
        "MARKETPLACE_PRODUCT_NOUNS_V1",
        "BUYER_ACCOUNT_SHELL_NOUNS_V1",
        "MARKETPLACE_DATA_OWNERSHIP_TIERS_V1",
        "MARKETPLACE_VISIBILITY_MODEL_V1",
        "MARKETPLACE_TRUTH_SPLIT_V1",
        "MARKETPLACE_PHASE2_SCHEMA_NAMES_V1",
        "MARKETPLACE_ENTITY_STATES_V1",
        "MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1",
        "MARKETPLACE_QUOTA_MODEL_V1",
        "MARKETPLACE_TAX_POSTURE_V1",
        "MARKETPLACE_SELLER_WORKFLOW_STATES_V1",
        "MARKETPLACE_REVIEW_RULES_V1",
        "MARKETPLACE_API_BOUNDARIES_V1",
        "MARKETPLACE_APP_SHELL_V1",
        "MARKETPLACE_SPEND_VISIBILITY_V1",
        "MARKETPLACE_MIGRATION_PATH_V1",
    }
)
_AVAILABLE_LEGACY_EXPORT_NAMES = {
    _legacy_name
    for _legacy_name in _LEGACY_EXPORT_NAMES
    if hasattr(_LEGACY_RUNTIME_CONTRACTS, _legacy_name)
}
for _legacy_name in sorted(_AVAILABLE_LEGACY_EXPORT_NAMES):
    if _legacy_name not in globals():
        globals()[_legacy_name] = getattr(_LEGACY_RUNTIME_CONTRACTS, _legacy_name)


# Canonical schema name registry for orchestration kernel contracts
ORCHESTRATION_SCHEMA_NAMES_V1 = {
    "turn_state": "turn_state_v1",
    "observation_record": "observation_record_v1",
    "inventory_page": "inventory_page_v1",
    "inventory_aggregate": "inventory_aggregate_v1",
    "proposal_selection": "proposal_selection_v1",
    "execution_scope": "execution_scope_v1",
    "task_graph": "task_graph_v1",
    "response_envelope": "response_envelope_v1",
    "response_interaction": "response_interaction_v1",
    "response_bar_view": "response_bar_view_v1",
    "public_step_summary": "public_step_summary_v1",
}


__all__ = [
    # Visibility
    "FORBIDDEN_USER_KEYS",
    "FORBIDDEN_USER_PATTERNS",
    "VisibilityTier",
    "validate_user_visible",
    # Turn state
    "TurnState",
    "TurnStatus",
    # Observation
    "Completeness",
    "ObservationRecord",
    # Inventory
    "InventoryAggregate",
    "InventoryPage",
    # Proposal
    "ProposalSelection",
    "ProposalState",
    # Execution scope
    "ExecutionScope",
    # Task graph
    "SchedulingPolicy",
    "TaskGraph",
    "TaskNode",
    "TaskNodeStatus",
    "TaskNodeType",
    # Response
    "PublicStepSummary",
    "ResponseEnvelope",
    "RouteCandidateRecord",
    "InteractionAction",
    "InteractionBlock",
    "InteractionField",
    "InteractionOption",
    "ResponseBarView",
    "ResponseInteractionCanvas",
    "normalize_response_interaction_payload",
    "StepResultType",
    # Schema registry
    "ORCHESTRATION_SCHEMA_NAMES_V1",
]

for _legacy_name in sorted(_AVAILABLE_LEGACY_EXPORT_NAMES):
    if _legacy_name not in __all__:
        __all__.append(_legacy_name)
