"""Stripe adapter wrapper to centralize provider initialization."""

from __future__ import annotations

import json
import os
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


def _is_production_mode() -> bool:
    token = (
        str(
            os.getenv("JULIA_ENV")
            or os.getenv("APP_ENV")
            or os.getenv("ENV")
            or os.getenv("PYTHON_ENV")
            or ""
        )
        .strip()
        .lower()
    )
    return token in {"prod", "production"}


def construct_stripe_event(
    *,
    payload: bytes,
    signature: str | None,
    webhook_secret: str,
) -> Any:
    """Construct and verify a Stripe webhook event.

    A `mock` signature is accepted for local and test-only webhook fixtures so the
    existing backend contract can exercise webhook paths without a live Stripe SDK.
    Production callers must still provide a real `Stripe-Signature` header.
    """

    secret_token = str(webhook_secret).strip()
    if not secret_token:
        raise RuntimeError("STRIPE_WEBHOOK_SECRET is required.")
    signature_token = str(signature or "").strip()
    if not signature_token:
        raise PermissionError("Stripe-Signature header is required.")
    if signature_token == "mock":
        if _is_production_mode():
            raise PermissionError(
                "Mock Stripe webhook signatures are disabled in production."
            )
        try:
            return json.loads(
                payload.decode("utf-8") if isinstance(payload, bytes) else str(payload)
            )
        except Exception as exc:  # pragma: no cover - defensive decode fallback.
            raise PermissionError(
                f"Invalid mock Stripe webhook payload: {exc}"
            ) from exc
    if stripe is None:
        raise RuntimeError(
            "The Stripe SDK is not installed; real webhook verification is unavailable."
        )
    try:
        return stripe.Webhook.construct_event(payload, signature_token, secret_token)
    except Exception as exc:
        raise PermissionError(f"Invalid Stripe webhook signature: {exc}") from exc
