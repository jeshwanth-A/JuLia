"""Every Fora test: temp data roots, Sentry off, env restored after each test.

See ``tests/hermetic_env.py``. This file must stay free of Fora imports above
the ``apply()`` call.
"""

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
