"""Stripe adapter wrapper to centralize provider initialization."""

from __future__ import annotations

from typing import Any

try:
    import stripe  # type: ignore[import-not-found]
except Exception:  # pragma: no cover - optional dependency.
    stripe = None  # type: ignore[assignment]


def get_stripe_client(secret_key: str) -> Any | None:
    if stripe is None:
        return None
    token = str(secret_key).strip()
    if not token:
        return None
    stripe.api_key = token
    return stripe

