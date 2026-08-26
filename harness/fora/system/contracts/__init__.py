"""System-level contracts for capabilities, policy, storage, and runtime records.

This package re-exports the domain-scoped contract modules so legacy imports such
as ``from system.contracts import FileRecord`` keep working while each domain
lives in a smaller file.
"""

from __future__ import annotations

from .core import (
    DEFAULT_STORAGE_OWNERSHIP,
    ProvenanceMetadata,
    RUNTIME_CONTRACT_VOCABULARY_V1,
    RUNTIME_SCHEMA_NAMES_V1,
    resolve_storage_ownership,
)
from .files import FileRecord
from .marketplace import (
    BUYER_ACCOUNT_SHELL_NOUNS_V1,
    MARKETPLACE_API_BOUNDARIES_V1,
    MARKETPLACE_APP_SHELL_V1,
    MARKETPLACE_DATA_OWNERSHIP_TIERS_V1,
    MARKETPLACE_ENTITY_STATES_V1,
    MARKETPLACE_MIGRATION_PATH_V1,
    MARKETPLACE_PHASE2_SCHEMA_NAMES_V1,
    MARKETPLACE_PRODUCT_NOUNS_V1,
    MARKETPLACE_QUOTA_MODEL_V1,
    MARKETPLACE_REVIEW_RULES_V1,
    MARKETPLACE_SCHEMA_NAMES_V1,
    MARKETPLACE_SELLER_WORKFLOW_STATES_V1,
    MARKETPLACE_SPEND_VISIBILITY_V1,
    MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1,
    MARKETPLACE_TAX_POSTURE_V1,
    MARKETPLACE_TRUTH_SPLIT_V1,
    MARKETPLACE_VISIBILITY_MODEL_V1,
)
from .personalization import (
    PERSONALIZATION_SCHEMA_NAMES_V1,
    SYSTEM_PERSONALIZATION_DEFAULTS,
    AutonomyPreferences,
    BrainDefaultPreferences,
    ClarificationPreferences,
    CodingStylePreferences,
    CollaborationPolicy,
    CommunicationPreferences,
    ExplanationPreferences,
    ProjectConventions,
    ProjectPlanningStyle,
    ProjectProfile,
    ProjectVerificationFlow,
    RiskTolerancePreferences,
    TurnInjectionPayload,
    UserProfile,
    ValidationPreferences,
    merge_personalization_context,
)
from .tools import (
    DEFAULT_SYSTEM_POLICY,
    PHASE1_CRUD_MATRIX_V1,
    PHASE1_OWNERSHIP_RULES_V1,
    CapabilityEnvelope,
    CapabilityMatrixRecord,
    ConfirmationPolicyRecord,
    ConfirmationRule,
    RouteCandidateRecord,
    SystemDefinition,
    enforce_capability_inheritance,
)
from .visions import VisionRecord
from .work_items import ActionLogRecord, ItemRecord, RunRecord, SavedViewRecord, WorkItemRecord
from .visibility import (
    FORBIDDEN_USER_KEYS,
    FORBIDDEN_USER_PATTERNS,
    VisibilityTier,
    validate_user_visible,
)
from .turn_state_v1 import TurnState, TurnStatus
from .observation_record_v1 import Completeness, ObservationRecord
from .inventory_page_v1 import InventoryPage
from .inventory_aggregate_v1 import InventoryAggregate
from .proposal_selection_v1 import ProposalSelection, ProposalState
from .execution_scope_v1 import ExecutionScope
from .task_graph_v1 import (
    SchedulingPolicy,
    TaskGraph,
    TaskNode,
    TaskNodeStatus,
    TaskNodeType,
)
from .response_envelope_v1 import ResponseEnvelope
from .response_interaction_v1 import (
    InteractionAction,
    InteractionBlock,
    InteractionField,
    InteractionOption,
    ResponseBarView,
    ResponseInteractionCanvas,
    normalize_response_interaction_payload,
)
from .forge_irb_v2 import (
    forge_irb_envelope,
    normalize_forge_irb_payload,
    normalize_forge_irb_state,
)
from .public_step_summary_v1 import PublicStepSummary, StepResultType
from .action_truth_v1 import (
    ACTION_TRUTH_STATES,
    ActionTruthEntry,
    ActionTruthRecord,
    build_action_truth_from_steps,
    merge_action_truth_records,
    normalize_action_truth_entry,
    normalize_action_truth_record,
)
from .nonstop_state_v1 import (
    NONSTOP_STATUSES,
    NONSTOP_STOP_REASONS,
    NonstopBudget,
    NonstopCheckpoint,
    NonstopFailureState,
    NonstopNextIntent,
    NonstopRunState,
    normalize_nonstop_status,
    normalize_nonstop_stop_reason,
)
from .runtime_axes_v1 import (
    RUN_GRAPH_STATUSES,
)
from .multi_agent_run_graph_v1 import (
    MULTI_AGENT_NODE_ROLES,
    MULTI_AGENT_NODE_STATUSES,
    MULTI_AGENT_RUN_STATUSES,
    ChildBudgetSlice,
    ChildExpectedOutput,
    ChildResult,
    ChildTaskEnvelope,
    GuildPreset,
    MultiAgentBudget,
    MultiAgentNode,
    MultiAgentRunGraph,
    MultiAgentRuntimeLimits,
    ParentSynthesis,
    normalize_multi_agent_run_graph,
)
from .super_multi_agent_run_graph_v1 import (
    SUPER_COMMAND_KINDS,
    SUPER_COMMAND_STATUSES,
    SUPER_CONFLICT_KINDS,
    SUPER_NODE_STATUSES,
    SUPER_REJECTION_CODES,
    SUPER_RUN_STATUSES,
    SUPER_WORKER_ROLES,
    SuperAuthorityScope,
    SuperBudget,
    SuperBudgetSlice,
    SuperCommand,
    SuperCommandConflict,
    SuperCommandLease,
    SuperCommandOverride,
    SuperCommandRejection,
    SuperMultiAgentRunGraph,
    SuperOwnerNode,
    SuperResourceLock,
    SuperRuntimeLimits,
    SuperSynthesis,
    SuperVerificationSummary,
    SuperWorkerNode,
    normalize_super_multi_agent_run_graph,
)


ORCHESTRATION_SCHEMA_NAMES_V1 = {
    "turn_state": "turn_state_v1",
    "observation_record": "observation_record_v1",
    "inventory_page": "inventory_page_v1",
    "inventory_aggregate": "inventory_aggregate_v1",
    "proposal_selection": "proposal_selection_v1",
    "execution_scope": "execution_scope_v1",
    "task_graph": "task_graph_v1",
    "response_envelope": "response_envelope_v1",
    "forge_irb": "forge_irb_v2",
    "public_step_summary": "public_step_summary_v1",
    "action_truth": "action_truth_v1",
    "nonstop_run_state": "nonstop_run_state_v1",
    "multi_agent_run_graph": "multi_agent_run_graph_v1",
    "super_multi_agent_run_graph": "super_multi_agent_run_graph_v1",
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
    "forge_irb_envelope",
    "normalize_forge_irb_payload",
    "normalize_forge_irb_state",
    "normalize_response_interaction_payload",
    "StepResultType",
    # Core/runtime records
    "ActionLogRecord",
    "CapabilityEnvelope",
    "CapabilityMatrixRecord",
    "ConfirmationPolicyRecord",
    "ConfirmationRule",
    "DEFAULT_STORAGE_OWNERSHIP",
    "DEFAULT_SYSTEM_POLICY",
    "FileRecord",
    "ItemRecord",
    "PHASE1_CRUD_MATRIX_V1",
    "PHASE1_OWNERSHIP_RULES_V1",
    "ProvenanceMetadata",
    "RUNTIME_CONTRACT_VOCABULARY_V1",
    "RUNTIME_SCHEMA_NAMES_V1",
    "RunRecord",
    "SavedViewRecord",
    "SystemDefinition",
    "VisionRecord",
    "WorkItemRecord",
    "enforce_capability_inheritance",
    "resolve_storage_ownership",
    # Marketplace
    "BUYER_ACCOUNT_SHELL_NOUNS_V1",
    "MARKETPLACE_API_BOUNDARIES_V1",
    "MARKETPLACE_APP_SHELL_V1",
    "MARKETPLACE_DATA_OWNERSHIP_TIERS_V1",
    "MARKETPLACE_ENTITY_STATES_V1",
    "MARKETPLACE_MIGRATION_PATH_V1",
    "MARKETPLACE_PHASE2_SCHEMA_NAMES_V1",
    "MARKETPLACE_PRODUCT_NOUNS_V1",
    "MARKETPLACE_QUOTA_MODEL_V1",
    "MARKETPLACE_REVIEW_RULES_V1",
    "MARKETPLACE_SCHEMA_NAMES_V1",
    "MARKETPLACE_SELLER_WORKFLOW_STATES_V1",
    "MARKETPLACE_SPEND_VISIBILITY_V1",
    "MARKETPLACE_STRIPE_CONNECT_CONTRACT_V1",
    "MARKETPLACE_TAX_POSTURE_V1",
    "MARKETPLACE_TRUTH_SPLIT_V1",
    "MARKETPLACE_VISIBILITY_MODEL_V1",
    # Personalization
    "AutonomyPreferences",
    "BrainDefaultPreferences",
    "ClarificationPreferences",
    "CodingStylePreferences",
    "CollaborationPolicy",
    "CommunicationPreferences",
    "ExplanationPreferences",
    "PERSONALIZATION_SCHEMA_NAMES_V1",
    "ProjectConventions",
    "ProjectPlanningStyle",
    "ProjectProfile",
    "ProjectVerificationFlow",
    "RiskTolerancePreferences",
    "SYSTEM_PERSONALIZATION_DEFAULTS",
    "TurnInjectionPayload",
    "UserProfile",
    "ValidationPreferences",
    "merge_personalization_context",
    # Schema registry
    "ORCHESTRATION_SCHEMA_NAMES_V1",
    # Action truth (Phase 7)
    "ACTION_TRUTH_STATES",
    "ActionTruthEntry",
    "ActionTruthRecord",
    "build_action_truth_from_steps",
    "merge_action_truth_records",
    "normalize_action_truth_entry",
    "normalize_action_truth_record",
    # Nonstop state (Phase 7)
    "NONSTOP_STATUSES",
    "NONSTOP_STOP_REASONS",
    "NonstopBudget",
    "NonstopCheckpoint",
    "NonstopFailureState",
    "NonstopNextIntent",
    "NonstopRunState",
    "normalize_nonstop_status",
    "normalize_nonstop_stop_reason",
    # Run graph (Phase 7)
    "RUN_GRAPH_STATUSES",
    "MULTI_AGENT_NODE_ROLES",
    "MULTI_AGENT_NODE_STATUSES",
    "MULTI_AGENT_RUN_STATUSES",
    "ChildBudgetSlice",
    "ChildExpectedOutput",
    "ChildResult",
    "ChildTaskEnvelope",
    "GuildPreset",
    "MultiAgentBudget",
    "MultiAgentNode",
    "MultiAgentRunGraph",
    "MultiAgentRuntimeLimits",
    "ParentSynthesis",
    "normalize_multi_agent_run_graph",
    "SUPER_COMMAND_KINDS",
    "SUPER_COMMAND_STATUSES",
    "SUPER_CONFLICT_KINDS",
    "SUPER_NODE_STATUSES",
    "SUPER_REJECTION_CODES",
    "SUPER_RUN_STATUSES",
    "SUPER_WORKER_ROLES",
    "SuperAuthorityScope",
    "SuperBudget",
    "SuperBudgetSlice",
    "SuperCommand",
    "SuperCommandConflict",
    "SuperCommandLease",
    "SuperCommandOverride",
    "SuperCommandRejection",
    "SuperMultiAgentRunGraph",
    "SuperOwnerNode",
    "SuperResourceLock",
    "SuperRuntimeLimits",
    "SuperSynthesis",
    "SuperVerificationSummary",
    "SuperWorkerNode",
    "normalize_super_multi_agent_run_graph",
]
