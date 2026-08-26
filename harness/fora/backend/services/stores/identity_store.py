"""Identity store composed from smaller mixins."""

from __future__ import annotations

from harness.fora.backend.services.stores._base import StoreBase
from harness.fora.backend.services.stores._identity_account import IdentityAccountMixin
from harness.fora.backend.services.stores._identity_core import IdentityCoreMixin
from harness.fora.backend.services.stores._identity_profile import IdentityProfileMixin


class IdentityStore(
    IdentityCoreMixin,
    IdentityAccountMixin,
    IdentityProfileMixin,
    StoreBase,
):
    pass
