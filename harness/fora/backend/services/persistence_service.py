"""Persistence facade backed by extracted domain stores."""

from __future__ import annotations

import sys
from pathlib import Path
from threading import RLock
from types import ModuleType
from typing import Any, Dict, List

from harness.fora.backend.services.stores import (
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
    SkillStore,
    SQLitePersistenceStore,
    SuperMultiAgentStore,
)
from harness.fora.backend.services.stores import _base
from harness.fora.backend.services.stores.sqlite_store import sqlite_default_db_path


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


# Path-keyed SQLite primaries so Dev/Publish mode switches never share a writer.
_SQLITE_PRIMARY_BY_PATH: Dict[Path, SQLitePersistenceStore] = {}
_SQLITE_PRIMARY_LOCK = RLock()


def clear_sqlite_primary_registry() -> None:
    """Drop cached SQLite primaries (tests / DB reset)."""
    with _SQLITE_PRIMARY_LOCK:
        _SQLITE_PRIMARY_BY_PATH.clear()


def _sqlite_primary_for_current_path() -> SQLitePersistenceStore:
    path = sqlite_default_db_path()
    with _SQLITE_PRIMARY_LOCK:
        primary = _SQLITE_PRIMARY_BY_PATH.get(path)
        if primary is None or primary.db_path != path:
            _base._ensure_local_state_loaded()
            _base._ensure_local_account_defaults()
            primary = SQLitePersistenceStore(None)
            _SQLITE_PRIMARY_BY_PATH[path] = primary
        return primary


class PersistenceService:
    """Thin delegator over extracted persistence stores."""

    _store_classes = (
        ProjectStore,
        SettingsStore,
        PersonalizationStore,
        IdentityStore,
        MemoryStore,
        MultiAgentStore,
        SuperMultiAgentStore,
        NonstopStore,
        SkillStore,
        MarketplaceListingsStore,
        MarketplaceSellerStore,
        MarketplaceOrdersStore,
        MarketplaceOpsStore,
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
        # Aux domain stores (non-sqlite clients / unused memory shells). SQLite
        # primary is resolved per-call so mode-switch DB path changes apply even
        # when ProjectService is a process singleton.
        self._aux_stores: List[Any] = []
        self._fixed_stores: List[Any] | None = None
        if mode == "sqlite":
            self._aux_stores = [
                store_class(None) for store_class in self._store_classes
            ]
            for store in self._aux_stores:
                store.bind_service(self)
            return

        if mode == "memory":
            _base._ensure_local_state_loaded()
            _base._ensure_local_account_defaults()

        self._fixed_stores = [
            store_class(self._client) for store_class in self._store_classes
        ]
        for store in self._fixed_stores:
            store.bind_service(self)

    def _resolve_stores(self) -> List[Any]:
        if self.mode == "sqlite":
            primary = _sqlite_primary_for_current_path()
            primary.bind_service(self)
            return [primary, *self._aux_stores]
        return list(self._fixed_stores or [])

    @property
    def using_supabase(self) -> bool:
        return self._client is not None

    def __getattr__(self, name: str) -> Any:
        for store in self._resolve_stores():
            if hasattr(store, name):
                return getattr(store, name)
        raise AttributeError(f"{type(self).__name__!s} has no attribute {name!r}")


__all__ = [
    "DesktopFeatureDisabled",
    "PersistenceService",
    "clear_sqlite_primary_registry",
    *_COMPAT_MUTABLE_NAMES,
    *_PersistenceModule._forwarded_names,
]
