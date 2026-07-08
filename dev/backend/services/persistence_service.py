"""Persistence facade backed by extracted domain stores."""

from __future__ import annotations

import sys
from types import ModuleType
from typing import Any

from dev.backend.services.stores import (
    DesktopFeatureDisabled,
    IdentityStore,
    MarketplaceListingsStore,
    MarketplaceOpsStore,
    MarketplaceOrdersStore,
    MarketplaceSellerStore,
    MemoryStore,
    MultiAgentStore,
    NonstopStore,
    PersonalizationStore,
    ProjectStore,
    SettingsStore,
    SQLitePersistenceStore,
    SuperMultiAgentStore,
)
from dev.backend.services.stores import _base


_COMPAT_MUTABLE_NAMES = [
    "_LOCAL_LOCK",
    "_LOCAL_PROJECTS",
    "_LOCAL_CONVERSATIONS",
    "_LOCAL_SETTINGS",
    "_LOCAL_USER_PROFILES",
    "_LOCAL_PROJECT_PROFILES",
    "_LOCAL_PERSONALIZATION_CORRECTIONS",
    "_LOCAL_PERSONALIZATION_PROPOSALS",
    "_LOCAL_PERSONALIZATION_EVENTS",
    "_LOCAL_PLUGIN_MARKETPLACE",
    "_LOCAL_FORGE_IDENTITIES",
    "_LOCAL_MARKETPLACE_USER_PROFILES",
    "_LOCAL_ACCOUNT_PLANS",
    "_LOCAL_PLAN_BILLING_STATES",
    "_LOCAL_QUOTA_POLICIES",
    "_LOCAL_UPLOAD_POLICIES",
    "_LOCAL_QUOTA_SNAPSHOTS",
    "_LOCAL_USAGE_METERING_EVENTS",
    "_LOCAL_ABUSE_ENFORCEMENT_STATES",
    "_LOCAL_PROJECT_SETTINGS",
    "_LOCAL_PROJECT_BUDGET_POLICIES",
    "_LOCAL_SCOPED_MEMORY_RECORDS",
    "_LOCAL_NONSTOP_RUNS",
    "_LOCAL_MULTI_AGENT_RUNS",
    "_LOCAL_SUPER_MULTI_AGENT_RUNS",
    "_LOCAL_PROVIDER_USAGE_ESTIMATES",
    "_LOCAL_ENTITLEMENTS",
    "_LOCAL_SELLER_PROFILES",
    "_LOCAL_SELLER_STRIPE_ACCOUNTS",
    "_LOCAL_PACKAGE_SUBMISSIONS",
    "_LOCAL_MARKETPLACE_ORDERS",
    "_LOCAL_MARKETPLACE_REVIEWS",
    "_LOCAL_PAYOUT_LEDGER_ENTRIES",
    "_LOCAL_PAYMENT_EVENTS",
    "_LOCAL_REFUND_CASES",
    "_LOCAL_DISPUTE_CASES",
    "_LOCAL_REVIEW_REPORTS",
    "_LOCAL_FINANCE_RECONCILIATION_RUNS",
    "_LOCAL_MARKETPLACE_AUDIT_EVENTS",
    "_LOCAL_MARKETPLACE_NOTIFICATION_EVENTS",
    "clear_local_persistence_state",
    "_persistence_mode",
    "_shadow_listing_id",
]

globals().update({name: getattr(_base, name) for name in _COMPAT_MUTABLE_NAMES})


class _PersistenceModule(ModuleType):
    _forwarded_names = {
        "_LOCAL_STATE_PATH",
        "_LOCAL_STATE_LOADED",
        "_get_supabase_client",
    }

    def __getattr__(self, name: str) -> Any:
        if name in self._forwarded_names:
            return getattr(_base, name)
        raise AttributeError(name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in self._forwarded_names:
            setattr(_base, name, value)
            return
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _PersistenceModule


class PersistenceService:
    """Thin delegator over extracted persistence stores."""

    _store_classes = (
        ProjectStore,
        SettingsStore,
        PersonalizationStore,
        IdentityStore,
        MarketplaceListingsStore,
        MarketplaceOrdersStore,
        MarketplaceSellerStore,
        MarketplaceOpsStore,
        MemoryStore,
        MultiAgentStore,
        SuperMultiAgentStore,
        NonstopStore,
    )

    def __init__(self) -> None:
        requested_mode = _base._persistence_mode()
        client = _base._get_supabase_client()

        if requested_mode == "memory":
            client = None
            mode = "memory"
        elif requested_mode == "sqlite":
            client = None
            mode = "sqlite"
        elif requested_mode == "supabase":
            mode = "supabase"
        elif client is not None:
            mode = "supabase"
        else:
            mode = "sqlite"

        if requested_mode == "supabase" and client is None:
            raise RuntimeError(
                "JULIA_PERSISTENCE_MODE=supabase requires SUPABASE_URL and key configuration."
            )

        if _base._is_production_mode() and mode != "supabase":
            raise RuntimeError(
                "Supabase persistence is required in production. Configure SUPABASE_URL and keys."
            )

        self.mode = mode
        self._client = client
        if mode == "sqlite":
            _base._ensure_local_state_loaded()
            _base._ensure_local_account_defaults()
            self._stores = [
                SQLitePersistenceStore(None),
                *[store_class(None) for store_class in self._store_classes],
            ]
            for store in self._stores:
                store.bind_service(self)
            return

        if mode == "memory":
            _base._ensure_local_state_loaded()
            _base._ensure_local_account_defaults()

        self._stores = [store_class(self._client) for store_class in self._store_classes]
        for store in self._stores:
            store.bind_service(self)

    @property
    def using_supabase(self) -> bool:
        return self._client is not None

    def __getattr__(self, name: str) -> Any:
        for store in self._stores:
            if hasattr(store, name):
                return getattr(store, name)
        raise AttributeError(f"{type(self).__name__!s} has no attribute {name!r}")


__all__ = [
    "DesktopFeatureDisabled",
    "PersistenceService",
    *_COMPAT_MUTABLE_NAMES,
    *_PersistenceModule._forwarded_names,
]
