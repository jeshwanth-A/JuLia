import pytest

from agent.forge.runtime import activate


@pytest.fixture(autouse=True)
def _no_repulse_backoff(monkeypatch):
    """Don't Stop re-pulse backoff is minutes long; tests don't wait it out."""
    monkeypatch.setattr(activate, "TOP_REPULSE_BACKOFF_SECONDS", (0,))
