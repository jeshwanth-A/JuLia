"""Identity store composed from smaller mixins."""

from __future__ import annotations

from dev.backend.services.stores._base import StoreBase
from dev.backend.services.stores._identity_account import IdentityAccountMixin
from dev.backend.services.stores._identity_core import IdentityCoreMixin
from dev.backend.services.stores._identity_profile import IdentityProfileMixin


class IdentityStore(
    IdentityCoreMixin,
    IdentityAccountMixin,
    IdentityProfileMixin,
    StoreBase,
):
    pass
