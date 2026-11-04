"""Dependency container for API service instances."""

from __future__ import annotations

from threading import RLock
from typing import Any, Callable, Dict, cast

from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.auth_service import AuthService
from harness.fora.backend.services.compute_service import ComputeService
from harness.fora.backend.services.connector_service import ConnectorService
from harness.fora.backend.services.contracts import (
    AgentServicePort,
    AuthServicePort,
    ComputeServicePort,
    ConnectorServicePort,
    ItemsServicePort,
    MarketplaceAccountServicePort,
    MemoryServicePort,
    ModelServicePort,
    MultiAgentRunServicePort,
    NonstopRunServicePort,
    PackageServicePort,
    PersonalizationServicePort,
    ProjectServicePort,
    RuntimeBackboneServicePort,
    SettingsServicePort,
    SuperMultiAgentRunServicePort,
    TestServicePort,
    ToolsServicePort,
    VisionsServicePort,
)
from harness.fora.backend.services.items_service import ItemsService
from harness.fora.backend.services.memory_service import MemoryService
from harness.fora.backend.services.multi_agent_service import MultiAgentRunService
from harness.fora.backend.services.model_service import ModelService
from harness.fora.backend.services.nonstop_service import NonstopRunService
from harness.fora.backend.services.personalization_service import PersonalizationService
from harness.fora.backend.services.project_service import ProjectService
from harness.fora.backend.services.runtime_backbone_service import RuntimeBackboneService
from harness.fora.backend.services.settings_service import SettingsService
from harness.fora.backend.services.super_multi_agent_service import SuperMultiAgentRunService
from harness.fora.backend.services.test_service import TestService
from harness.fora.backend.services.tools_service import ToolsService
from harness.fora.backend.services.visions_service import VisionsService


_LOCK = RLock()
_INSTANCES: Dict[str, Any] = {}
_NAME_LOCKS: Dict[str, RLock] = {}
_GENERATION = 0


def _resolve(name: str, factory: Callable[[], Any]) -> Any:
    with _LOCK:
        if name in _INSTANCES:
            return _INSTANCES[name]
        name_lock = _NAME_LOCKS.setdefault(name, RLock())
        generation = _GENERATION

    with name_lock:
        with _LOCK:
            if name in _INSTANCES:
                return _INSTANCES[name]

        instance = factory()
        with _LOCK:
            if generation == _GENERATION:
                _INSTANCES[name] = instance
        return instance


def get_auth_service() -> AuthServicePort:
    return cast(AuthServicePort, _resolve("auth", AuthService))


def get_agent_service() -> AgentServicePort:
    return cast(AgentServicePort, _resolve("agent", AgentService))


def get_connector_service() -> ConnectorServicePort:
    return cast(ConnectorServicePort, _resolve("connector", ConnectorService))


def get_model_service() -> ModelServicePort:
    return cast(ModelServicePort, _resolve("model", ModelService))


def get_project_service() -> ProjectServicePort:
    return cast(ProjectServicePort, _resolve("project", ProjectService))


def get_personalization_service() -> PersonalizationServicePort:
    return cast(
        PersonalizationServicePort,
        _resolve("personalization", PersonalizationService),
    )


def get_settings_service() -> SettingsServicePort:
    return cast(SettingsServicePort, _resolve("settings", SettingsService))


def get_tools_service() -> ToolsServicePort:
    return cast(ToolsServicePort, _resolve("tools", ToolsService))


def get_visions_service() -> VisionsServicePort:
    return cast(VisionsServicePort, _resolve("visions", VisionsService))


def get_items_service() -> ItemsServicePort:
    return cast(ItemsServicePort, _resolve("items", ItemsService))


def get_memory_service() -> MemoryServicePort:
    return cast(MemoryServicePort, _resolve("memory", MemoryService))


def get_nonstop_service() -> NonstopRunServicePort:
    return cast(NonstopRunServicePort, _resolve("nonstop", NonstopRunService))


def get_multi_agent_service() -> MultiAgentRunServicePort:
    return cast(MultiAgentRunServicePort, _resolve("multi_agent", MultiAgentRunService))


def get_super_multi_agent_service() -> SuperMultiAgentRunServicePort:
    return cast(
        SuperMultiAgentRunServicePort,
        _resolve("super_multi_agent", SuperMultiAgentRunService),
    )


def get_runtime_backbone_service() -> RuntimeBackboneServicePort:
    return cast(
        RuntimeBackboneServicePort,
        _resolve("runtime_backbone", RuntimeBackboneService),
    )


def get_test_service() -> TestServicePort:
    return cast(TestServicePort, _resolve("tests", TestService))


def get_compute_service() -> ComputeServicePort:
    return cast(ComputeServicePort, _resolve("compute", ComputeService))


def get_marketplace_account_service() -> MarketplaceAccountServicePort:
    from harness.fora.backend.services.marketplace_account_service import MarketplaceAccountService

    return cast(
        MarketplaceAccountServicePort,
        _resolve("marketplace_account", MarketplaceAccountService),
    )


def get_package_service() -> PackageServicePort:
    from harness.fora.backend.services.plugin_service import PackageService

    return cast(
        PackageServicePort,
        _resolve("package", PackageService),
    )


def clear_service_container() -> None:
    global _GENERATION
    with _LOCK:
        _INSTANCES.clear()
        _GENERATION += 1
