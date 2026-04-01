"""JuLia core public exports with lazy compatibility loading."""

from __future__ import annotations

from importlib import import_module
from typing import Dict, Tuple


_EXPORTS: Dict[str, Tuple[str, str]] = {
    "Param": (".universal_code", "Param"),
    "Part": (".universal_code", "Part"),
    "Assembly": (".universal_code", "Assembly"),
    "Material": (".primitives", "Material"),
    "MaterialProperties": (".primitives", "MaterialProperties"),
    "get_material_props": (".primitives", "get_material_props"),
    "Constraint": (".primitives", "Constraint"),
    "ConstraintType": (".primitives", "ConstraintType"),
    "UniversalCodeBuilder": (".builder", "UniversalCodeBuilder"),
    "ContextStore": (".context_store", "ContextStore"),
    "QueryTurn": (".context_store", "QueryTurn"),
    "VaguenessItem": (".context_store", "VaguenessItem"),
    "VisionAsset": (".context_store", "VisionAsset"),
    "DEFAULT_PROXY_URL": (".agent", "DEFAULT_PROXY_URL"),
    "DEFAULT_PROXY_MODEL": (".agent", "DEFAULT_PROXY_MODEL"),
    "DEFAULT_PROXY_API_KEY": (".agent", "DEFAULT_PROXY_API_KEY"),
    "DEFAULT_NVIDIA_API_KEY": (".agent", "DEFAULT_NVIDIA_API_KEY"),
    "ANTIGRAVITY_MODELS": (".agent", "ANTIGRAVITY_MODELS"),
    "ALL_MODELS": (".agent", "ALL_MODELS"),
    "UnifiedWorkflowAgent": (".agent", "UnifiedWorkflowAgent"),
    "AgentOutput": (".agent", "AgentOutput"),
    "AgentConfig": (".react_agent", "AgentConfig"),
    "AgentContext": (".react_agent", "AgentContext"),
    "AgentStep": (".react_agent", "AgentStep"),
    "Observation": (".react_agent", "Observation"),
    "ReactAgent": (".react_agent", "ReactAgent"),
    "VisionToolbox": (".media_tools", "VisionToolbox"),
    "ToolManager": (".tool_manager", "ToolManager"),
    "ToolDefinition": (".tool_manager", "ToolDefinition"),
    "ParamSchema": (".tool_manager", "ParamSchema"),
    "OutputSchema": (".tool_manager", "OutputSchema"),
    "ComputeRequirements": (".tool_manager", "ComputeRequirements"),
    "ProjectState": (".project_state", "ProjectState"),
    "SummarizedMemory": (".summarized_memory", "SummarizedMemory"),
    "ModelPreset": (".model_router", "ModelPreset"),
    "ModelRouter": (".model_router", "ModelRouter"),
    "VisionContext": (".vision_context", "VisionContext"),
    "PluginManifest": (".plugin_manifest", "PluginManifest"),
    "PluginMetadata": (".protocols", "PluginMetadata"),
    "PluginProtocol": (".protocols", "PluginProtocol"),
    "PluginManager": (".plugin_manager", "PluginManager"),
    "PluginLoader": (".plugin_loader", "PluginLoader"),
    "SettingsRegistry": (".settings_registry", "SettingsRegistry"),
    "EventBus": (".event_bus", "EventBus"),
    "SandboxManager": (".sandbox", "SandboxManager"),
    "ExecutionResult": (".sandbox", "ExecutionResult"),
    "ScriptForge": (".script_forge", "ScriptForge"),
    "FormatAdapter": (".format_adapter", "FormatAdapter"),
    "CostConfig": (".cost_controller", "CostConfig"),
    "CostEstimate": (".cost_controller", "CostEstimate"),
    "ApprovalDecision": (".cost_controller", "ApprovalDecision"),
    "CostController": (".cost_controller", "CostController"),
    "BaselineComparator": (".verification", "BaselineComparator"),
    "ConvergenceChecker": (".verification", "ConvergenceChecker"),
    "ConfidenceScorer": (".verification", "ConfidenceScorer"),
    "ResultVerifier": (".verification", "ResultVerifier"),
    "VerificationReport": (".verification", "VerificationReport"),
    "BackgroundTaskQueue": (".task_queue", "BackgroundTaskQueue"),
    "TaskRecord": (".task_queue", "TaskRecord"),
    "StoreClient": (".store_client", "StoreClient"),
    "StorePackage": (".store_client", "StorePackage"),
    "Suggestion": (".store_client", "Suggestion"),
    "InstallResult": (".store_client", "InstallResult"),
    "TestManifest": (".test_store", "TestManifest"),
    "TestPackage": (".test_store", "TestPackage"),
    "TestStore": (".test_store", "TestStore"),
    "evaluate_pass_criteria": (".test_store", "evaluate_pass_criteria"),
    "ComputeBridge": (".compute_bridge", "ComputeBridge"),
    "ComputeTarget": (".compute_bridge", "ComputeTarget"),
    "SystemDefinition": ("system", "SystemDefinition"),
    "CapabilityEnvelope": ("system", "CapabilityEnvelope"),
    "ProvenanceMetadata": ("system", "ProvenanceMetadata"),
    "ToolHandler": ("tools", "ToolHandler"),
    "AgentDefinition": ("agents", "AgentDefinition"),
    "AgentInstance": ("agents", "AgentInstance"),
    "AgentManager": ("agents", "AgentManager"),
    "OpenCodeAgentAdapter": ("agents", "OpenCodeAgentAdapter"),
    "enforce_child_capability_inheritance": (
        "agents",
        "enforce_child_capability_inheritance",
    ),
    "ViewDefinition": ("views", "ViewDefinition"),
    "BaseViewTemplate": ("views", "BaseViewTemplate"),
    "ViewResetGuarantees": ("views", "ViewResetGuarantees"),
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name: str):
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
    module_name, symbol = target
    module = (
        import_module(module_name, __name__)
        if module_name.startswith(".")
        else import_module(module_name)
    )
    value = getattr(module, symbol)
    globals()[name] = value
    return value
