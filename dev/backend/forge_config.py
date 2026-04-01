"""
Forge Beta 0.1 — Frozen Product Configuration (Backend)

This file is the canonical backend import point for all frozen Forge
product and deployment decisions established in Phase 0 and Phase 1 of the
launch plan.

Source of truth:
- extra/docs/adr/forge-beta-0.1-identity-doctrine-v1.md
- extra/docs/adr/forge-beta-0.1-production-topology-doctrine-v1.md
- extra/docs/adr/forge-beta-0.1-hosted-infrastructure-doctrine-v1.md

Rules:
- This file declares frozen decisions. It does not implement features.
- Later phases import from this file to enforce the frozen rules.
- Do not modify without updating the doctrine ADR.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet


# ---------------------------------------------------------------------------
# Public Identity
# ---------------------------------------------------------------------------

FORGE_PRODUCT_NAME: str = "Forge"
FORGE_DOMAIN: str = "forgefora.com"
FORGE_PUBLIC_URL: str = "https://forgefora.com"
FORGE_ASSISTANT_NAME: str = "Forge"


# ---------------------------------------------------------------------------
# Beta Scope
# ---------------------------------------------------------------------------

FORGE_BETA_INCLUDED_ROUTES: FrozenSet[str] = frozenset({
    "landing",
    "auth",
    "projects",
    "workspace",
    "settings",
    "account",
})

FORGE_BETA_EXCLUDED_ROUTES: FrozenSet[str] = frozenset({
    "store",
    "plugins",
    "packages",
    "seller",
    "admin",
})


def is_in_beta_scope(route_group: str) -> bool:
    """Check if a route group is within beta 0.1 scope."""
    return route_group in FORGE_BETA_INCLUDED_ROUTES


def is_excluded_from_beta(route_group: str) -> bool:
    """Check if a route group is excluded from beta 0.1."""
    return route_group in FORGE_BETA_EXCLUDED_ROUTES


# ---------------------------------------------------------------------------
# Founding Members and Reserved Accounts
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FoundingMemberReservation:
    """A frozen founding member reservation."""
    email: str | None
    username: str
    member_number: int
    role: str
    notes: str


FORGE_ADMIN_EMAIL: str = "aiearngrok@gmail.com"

FORGE_FOUNDING_MEMBERS: tuple[FoundingMemberReservation, ...] = (
    FoundingMemberReservation(
        email="aiearngrok@gmail.com",
        username="j",
        member_number=0,
        role="admin",
        notes="Founder. Claimed on first real account creation or first verified login.",
    ),
    FoundingMemberReservation(
        email=None,  # Aishwarya's email is private; matched at claim time.
        username="a",
        member_number=1,
        role="user",
        notes="Reserved for Aishwarya until claimed by her real account.",
    ),
)

FORGE_RESERVED_USERNAMES: FrozenSet[str] = frozenset(
    m.username for m in FORGE_FOUNDING_MEMBERS
)


# ---------------------------------------------------------------------------
# Username Rules
# ---------------------------------------------------------------------------

FORGE_USERNAME_CASE_INSENSITIVE: bool = True
FORGE_USERNAME_CHANGE_COOLDOWN_DAYS: int = 30


# ---------------------------------------------------------------------------
# Member Numbering
# ---------------------------------------------------------------------------

FORGE_MEMBER_NUMBER_ZERO_PADDED: bool = False


def format_member_number(member_number: int) -> str:
    """Format a member number for display. Simple integer, no padding."""
    return str(member_number)


# ---------------------------------------------------------------------------
# Account Card Rules
# ---------------------------------------------------------------------------

def format_card_title(username: str) -> str:
    """Format the account card title. Example: 'Forge for j'"""
    return f"{FORGE_PRODUCT_NAME} for {username}"


FORGE_DISPLAY_NAME_LABEL: str = "My name"


# ---------------------------------------------------------------------------
# Auth Floor
# ---------------------------------------------------------------------------

FORGE_AUTH_PROVIDER: str = "supabase"
FORGE_AUTH_REQUIRED_METHODS: tuple[str, ...] = (
    "email_password",
    "forgot_password",
    "reset_password",
)

# Google OAuth ships in beta 0.1 ONLY if credentials are ready before
# Phase 2 implementation gate closes. Otherwise deferred to beta 0.2.
FORGE_GOOGLE_OAUTH_CONDITIONAL: bool = True


# ---------------------------------------------------------------------------
# Production Topology and Release Contract
# ---------------------------------------------------------------------------

FORGE_PUBLIC_ORIGIN: str = FORGE_PUBLIC_URL
FORGE_API_PREFIX: str = "/api"
FORGE_WS_PREFIX: str = "/ws"
FORGE_ENGINE_PROXY_PREFIX: str = "/opencode"

FORGE_RELEASE_WORKFLOW: str = "manual_from_main"
FORGE_RELEASE_BRANCH: str = "main"
FORGE_REPOSITORY_VISIBILITY: str = "private_github"

FORGE_PRODUCTION_HOST: str = "digitalocean"
FORGE_PRODUCTION_OS: str = "ubuntu-24.04"
FORGE_PRODUCTION_STACK: tuple[str, ...] = ("docker", "docker_compose", "caddy")
FORGE_REMOTE_ACCESS_METHOD: str = "ssh_key"

FORGE_SECRET_SYSTEMS: tuple[str, ...] = (
    "github",
    "supabase",
    "google_cloud",
    "digitalocean",
    "dns",
    "shared_ai_keys",
)

FORGE_SUPABASE_SMTP_REQUIRED: bool = True
FORGE_RUNTIME_ACCOUNT_DATA_AUTHORITY: str = "supabase"
FORGE_RUNTIME_FILE_STORAGE_AUTHORITY: str = "server_managed_runtime"


# ---------------------------------------------------------------------------
# Hosted Infrastructure and Provisioning Contract
# ---------------------------------------------------------------------------

FORGE_DOMAIN_REGISTRAR: str = "godaddy"
FORGE_DNS_PROVIDER: str = "godaddy"
FORGE_DNS_CONTROL_PLANE: str = "provider_panel"

FORGE_DROPLET_PROVIDER: str = "digitalocean"
FORGE_DROPLET_VCPU: int = 2
FORGE_DROPLET_MEMORY_GB: int = 4

FORGE_ALLOWED_TCP_PORTS: tuple[int, ...] = (22, 80, 443)
FORGE_TLS_PROVIDER: str = "lets_encrypt"
FORGE_TLS_TERMINATOR: str = "caddy"

FORGE_SERVER_ROOT: str = "/srv/forge"
FORGE_SERVER_APP_DIR: str = f"{FORGE_SERVER_ROOT}/app"
FORGE_SERVER_CONFIG_DIR: str = f"{FORGE_SERVER_ROOT}/config"
FORGE_SERVER_BACKUP_DIR: str = f"{FORGE_SERVER_ROOT}/backups"

FORGE_DOCKER_VOLUMES: tuple[str, ...] = (
    "caddy_data",
    "caddy_config",
    "forge_user_data",
    "forge_engine_home",
)

FORGE_RUNTIME_DOCKER_VOLUMES: tuple[str, ...] = (
    "forge_user_data",
    "forge_engine_home",
)

FORGE_SMTP_DELIVERY_REQUIRED: bool = True
FORGE_BRANDED_INBOX_REQUIRED: bool = False


# ---------------------------------------------------------------------------
# Storage and Quota
# ---------------------------------------------------------------------------

FORGE_FREE_STORAGE_CAP_BYTES: int = 500 * 1024 * 1024  # 500 MB
FORGE_FREE_STORAGE_CAP_DISPLAY: str = "500 MB"


# ---------------------------------------------------------------------------
# AI Usage
# ---------------------------------------------------------------------------

FORGE_BYOK_ONLY: bool = True


# ---------------------------------------------------------------------------
# Beta 0.2 Deferrals
# ---------------------------------------------------------------------------

FORGE_BETA_02_DEFERRALS: tuple[str, ...] = (
    "subscriptions",
    "payments",
    "store_commerce",
    "seller_flows",
    "admin_public",
    "plugin_marketplace",
    "package_marketplace",
    "premium_card_cosmetics",
)
