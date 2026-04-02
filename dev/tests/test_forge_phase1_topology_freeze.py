from __future__ import annotations

from pathlib import Path

from dev.backend import forge_config


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent


def _read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_founder_email_override_is_frozen() -> None:
    assert forge_config.FORGE_ADMIN_EMAIL == "aiearngrok@gmail.com"
    founder = forge_config.FORGE_FOUNDING_MEMBERS[0]
    assert founder.email == "aiearngrok@gmail.com"
    assert founder.username == "j"
    assert founder.member_number == 0


def test_phase1_topology_constants_are_importable() -> None:
    assert forge_config.FORGE_PUBLIC_ORIGIN == "https://forgefora.com"
    assert forge_config.FORGE_API_PREFIX == "/api"
    assert forge_config.FORGE_WS_PREFIX == "/ws"
    assert forge_config.FORGE_ENGINE_PROXY_PREFIX == "/opencode"
    assert forge_config.FORGE_RELEASE_WORKFLOW == "manual_from_main"
    assert forge_config.FORGE_RELEASE_BRANCH == "main"
    assert forge_config.FORGE_REPOSITORY_VISIBILITY == "private_github"
    assert forge_config.FORGE_PRODUCTION_HOST == "digitalocean"
    assert forge_config.FORGE_PRODUCTION_OS == "ubuntu-24.04"
    assert forge_config.FORGE_REMOTE_ACCESS_METHOD == "ssh_key"
    assert forge_config.FORGE_SUPABASE_SMTP_REQUIRED is True
    assert forge_config.FORGE_RUNTIME_ACCOUNT_DATA_AUTHORITY == "supabase"
    assert forge_config.FORGE_RUNTIME_FILE_STORAGE_AUTHORITY == "server_managed_runtime"


def test_phase1_artifacts_exist() -> None:
    assert (ROOT / "docker-compose.prod.yml").exists()
    assert (ROOT / "Caddyfile").exists()
    assert (ROOT / "dev" / "deploy" / "README.md").exists()
    assert (ROOT / "dev" / "deploy" / ".env.production.example").exists()
    assert (
        ROOT
        / "extra"
        / "docs"
        / "adr"
        / "forge-beta-0.1-production-topology-doctrine-v1.md"
    ).exists()


def test_prod_compose_freezes_single_origin_contract() -> None:
    text = _read("docker-compose.prod.yml")
    assert "caddy:" in text
    assert "web:" in text
    assert "api:" in text
    assert "engine:" in text
    assert "JULIA_INTERNAL_API_BASE_URL: http://api:8000" in text
    assert (
        "NEXT_PUBLIC_OPENCODE_URL: https://${FORGE_DOMAIN:-forgefora.com}/opencode"
        in text
    )
    assert "CORS_ALLOW_ORIGINS: https://${FORGE_DOMAIN:-forgefora.com}" in text
    assert "forge_user_data:/app/user" in text
    assert "forge_engine_home:/root/.local/share/opencode" in text


def test_caddyfile_routes_backend_and_engine_under_one_origin() -> None:
    text = _read("Caddyfile")
    assert "{$FORGE_DOMAIN:forgefora.com}" in text
    assert "handle_path /opencode/*" in text
    assert "reverse_proxy engine:4096" in text
    assert "@backend path /api* /ws* /health" in text
    assert "reverse_proxy api:8000" in text
    assert "reverse_proxy web:3000" in text


def test_deploy_runbook_freezes_manual_main_release_and_secrets_matrix() -> None:
    text = _read("dev/deploy/README.md")
    assert "Deploy branch: `main`" in text
    assert "Release flow: manual operator deploy" in text
    assert "private GitHub" in text
    assert "DigitalOcean droplet" in text
    assert "SSH keys only" in text
    assert "Supabase SMTP" in text
    assert "Google OAuth" in text


def test_launch_plan_marks_phase1_complete() -> None:
    text = _read("extra/jplan/forge-beta-0.1-launch-plan.md")
    assert "- `2/9 phases complete`" in text
    assert "- Current score: `40/100`" in text
    assert "Completion checkbox: `[x]`" in text
    assert "`aiearngrok@gmail.com`" in text
