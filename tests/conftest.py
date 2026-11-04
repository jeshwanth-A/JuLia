"""JuLia wire tests import Fora's letter path: give them the same throwaway data
roots and Sentry-off env as the Fora suite (harness/fora/tests/hermetic_env.py)."""

from __future__ import annotations

import pytest

from harness.fora.tests.hermetic_env import apply, pin_mode_databases, restore_env, snapshot_env

_ROOT = apply()
pin_mode_databases(_ROOT)


@pytest.fixture(autouse=True)
def _restore_process_env():
    saved = snapshot_env()
    yield
    restore_env(saved)
