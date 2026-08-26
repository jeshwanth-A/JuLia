from __future__ import annotations

from pathlib import Path

from harness.fora.backend import forge_config


ROOT = Path(__file__).resolve().parents[1]


def _read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_founder_email_override_is_frozen() -> None:
    assert forge_config.FORGE_ADMIN_EMAIL == "aiearngrok@gmail.com"


def test_phase1_topology_constants_are_importable() -> None:
    assert forge_config.FORGE_PUBLIC_ORIGIN == "https://forgefora.com"
    assert forge_config.FORGE_API_PREFIX == "/api"
    assert forge_config.FORGE_WS_PREFIX == "/ws"
    assert forge_config.FORGE_ENGINE_PROXY_PREFIX == "/opencode"
    assert forge_config.FORGE_RELEASE_WORKFLOW == "tagged_release_bundle"
    assert forge_config.FORGE_RELEASE_BRANCH == "main"
    assert forge_config.FORGE_REPOSITORY_VISIBILITY == "private_github"
    assert forge_config.FORGE_PRODUCTION_HOST == "digitalocean"
    assert forge_config.FORGE_PRODUCTION_OS == "ubuntu-24.04"
    assert forge_config.FORGE_REMOTE_ACCESS_METHOD == "ssh_key"
    assert forge_config.FORGE_SUPABASE_SMTP_REQUIRED is True
    assert forge_config.FORGE_RUNTIME_ACCOUNT_DATA_AUTHORITY == "supabase"
    assert forge_config.FORGE_RUNTIME_FILE_STORAGE_AUTHORITY == "server_managed_runtime"


def test_phase1_artifacts_exist() -> None:
    julia = ROOT.parents[1]
    assert (ROOT / "docker-compose.prod.yml").exists()
    assert (ROOT / "Caddyfile").exists()
    assert (ROOT / "deploy" / "README.md").exists()
    assert (ROOT / "deploy" / ".env.production.example").exists()
    assert (julia / "docs" / "forge-production-runbook.md").exists()
    assert (julia / "docs" / "extra-docs" / "forge-final-dev-doctrine.md").exists()
    assert (
        julia / "docs" / "reports" / "reports" / "forge-final-phase-01-doctrine-latest.md"
    ).exists()


def test_prod_compose_freezes_single_origin_contract() -> None:
    text = _read("docker-compose.prod.yml")
    assert "caddy:" in text
    assert "web:" in text
    assert "api:" in text
    assert "engine:" in text
    assert "JULIA_INTERNAL_API_BASE_URL: http://api:8000" in text
    assert (
        "NEXT_PUBLIC_OPENCODE_URL: https://${FORGE_DOMAIN:-forgefora.com}/api/runtime/opencode"
        in text
    )
    assert 'JULIA_AUTOSTART_OPENCODE: "false"' in text
    assert "JULIA_OPENCODE_HOST: engine" in text
    assert 'JULIA_OPENCODE_PORT: "4096"' in text
    assert "CORS_ALLOW_ORIGINS: https://${FORGE_DOMAIN:-forgefora.com}" in text
    assert "forge_user_data:/app/user" in text
    assert "forge_engine_home:/home/julia/.local/share/opencode" in text
    assert "read_only: true" in text
    assert "no-new-privileges:true" in text


def test_caddyfile_routes_backend_and_engine_under_one_origin() -> None:
    text = _read("Caddyfile")
    assert "{$FORGE_DOMAIN:forgefora.com}" in text
    assert "handle_path /opencode/*" not in text
    assert "reverse_proxy engine:4096" not in text
    assert "@backend path /api* /ws* /health /ready" in text
    assert "reverse_proxy api:8000" in text
    assert "reverse_proxy web:3000" in text


def test_deploy_runbook_freezes_manual_main_release_and_secrets_matrix() -> None:
    text = _read("deploy/README.md")
    assert "Deploy branch: `main`" in text
    assert "Release flow: tag the vetted `main` commit" in text
    assert "private GitHub" in text
    assert "DigitalOcean droplet" in text
    assert "SSH keys only" in text
    assert "Supabase SMTP" in text
    assert "Google OAuth" in text


def test_final_dev_plan_marks_phase1_complete() -> None:
    julia = ROOT.parents[1]
    plan = (julia / "docs" / "extra-docs" / "theplan.md").read_text(encoding="utf-8")
    report = (
        julia / "docs" / "reports" / "reports" / "forge-final-phase-01-doctrine-latest.md"
    ).read_text(encoding="utf-8")
    assert "### Phase 1 — Final doctrine and naming contract" in plan
    assert "`extra/docs/forge-final-dev-doctrine.md`" in plan
    assert "Status: **Complete**" in report
    assert "*Phase 1 complete. Doctrine frozen.*" in report
