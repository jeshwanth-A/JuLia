"""Dependency container for API service instances."""

from __future__ import annotations

from threading import RLock
from typing import Any, Callable, Dict, cast

from dev.backend.services.agent_service import AgentService
from dev.backend.services.auth_service import AuthService
from dev.backend.services.billing_service import BillingService
from dev.backend.services.compute_service import ComputeService
from dev.backend.services.connector_service import ConnectorService
from dev.backend.services.contracts import (
    AdminBackofficeServicePort,
    AgentServicePort,
    AuthServicePort,
    BillingServicePort,
    ComputeServicePort,
    ConnectorServicePort,
    ItemsServicePort,
    MarketplaceAccountServicePort,
    MemoryServicePort,
    ModelServicePort,
    MultiAgentRunServicePort,
    NonstopRunServicePort,
    PersonalizationServicePort,
    PackageServicePort,
    PluginServicePort,
    ProjectServicePort,
    RuntimeBackboneServicePort,
    SellerConsoleServicePort,
    SettingsServicePort,
    SuperMultiAgentRunServicePort,
    TestServicePort,
    ToolsServicePort,
    VisionsServicePort,
)
from dev.backend.services.items_service import ItemsService
from dev.backend.services.memory_service import MemoryService
from dev.backend.services.multi_agent_service import MultiAgentRunService
from dev.backend.services.model_service import ModelService
from dev.backend.services.nonstop_service import NonstopRunService
from dev.backend.services.personalization_service import PersonalizationService
from dev.backend.services.plugin_service import PackageService
from dev.backend.services.project_service import ProjectService
from dev.backend.services.runtime_backbone_service import RuntimeBackboneService
from dev.backend.services.settings_service import SettingsService
from dev.backend.services.super_multi_agent_service import SuperMultiAgentRunService
from dev.backend.services.test_service import TestService
from dev.backend.services.tools_service import ToolsService
from dev.backend.services.visions_service import VisionsService


_LOCK = RLock()
_INSTANCES: Dict[str, Any] = {}


def _resolve(name: str, factory: Callable[[], Any]) -> Any:
    with _LOCK:
        instance = _INSTANCES.get(name)
        if instance is None:
            instance = factory()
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


def get_package_service() -> PackageServicePort:
    return cast(PackageServicePort, _resolve("package", PackageService))


def get_plugin_service() -> PluginServicePort:
    return cast(PluginServicePort, get_package_service())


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


def get_billing_service() -> BillingServicePort:
    return cast(BillingServicePort, _resolve("billing", BillingService))


def get_marketplace_account_service() -> MarketplaceAccountServicePort:
    from dev.backend.services.marketplace_account_service import MarketplaceAccountService

    return cast(
        MarketplaceAccountServicePort,
        _resolve("marketplace_account", MarketplaceAccountService),
    )


def get_seller_console_service() -> SellerConsoleServicePort:
    from dev.backend.services.marketplace_operations_service import (
        SellerConsoleService,
    )

    return cast(
        SellerConsoleServicePort,
        _resolve("seller_console", SellerConsoleService),
    )


def get_admin_backoffice_service() -> AdminBackofficeServicePort:
    from dev.backend.services.marketplace_operations_service import (
        AdminBackofficeService,
    )

    return cast(
        AdminBackofficeServicePort,
        _resolve("admin_backoffice", AdminBackofficeService),
    )


def clear_service_container() -> None:
    with _LOCK:
        _INSTANCES.clear()

