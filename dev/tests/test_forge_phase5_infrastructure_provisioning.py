from __future__ import annotations

from pathlib import Path

from dev.backend import forge_config


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent


def _read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_phase5_infrastructure_constants_are_importable() -> None:
    assert forge_config.FORGE_DOMAIN_REGISTRAR == "spaceship"
    assert forge_config.FORGE_DNS_PROVIDER == "spaceship"
    assert forge_config.FORGE_DROPLET_PROVIDER == "digitalocean"
    assert forge_config.FORGE_DROPLET_VCPU == 2
    assert forge_config.FORGE_DROPLET_MEMORY_GB == 4
    assert forge_config.FORGE_ALLOWED_TCP_PORTS == (22, 80, 443)
    assert forge_config.FORGE_TLS_PROVIDER == "lets_encrypt"
    assert forge_config.FORGE_TLS_TERMINATOR == "caddy"
    assert forge_config.FORGE_SERVER_ROOT == "/srv/forge"
    assert forge_config.FORGE_SERVER_RELEASES_DIR == "/srv/forge/releases"
    assert forge_config.FORGE_SERVER_CURRENT_DIR == "/srv/forge/current"
    assert forge_config.FORGE_SERVER_CONFIG_DIR == "/srv/forge/config"
    assert forge_config.FORGE_SERVER_BACKUP_DIR == "/srv/forge/backups"
    assert forge_config.FORGE_SERVER_STATE_DIR == "/srv/forge/state"
    assert forge_config.FORGE_SERVER_BIN_DIR == "/srv/forge/bin"
    assert forge_config.FORGE_RUNTIME_DOCKER_VOLUMES == (
        "forge_user_data",
        "forge_engine_home",
    )
    assert forge_config.FORGE_SMTP_DELIVERY_REQUIRED is True
    assert forge_config.FORGE_BRANDED_INBOX_REQUIRED is False


def test_phase5_artifacts_exist() -> None:
    assert (ROOT / "dev" / "deploy" / "phase5" / "README.md").exists()
    assert (ROOT / "dev" / "deploy" / "phase5" / "bootstrap_host.sh").exists()
    assert (ROOT / "dev" / "deploy" / "phase5" / "verify_host.sh").exists()
    assert (
        ROOT
        / "extra"
        / "docs"
        / "adr"
        / "forge-beta-0.1-hosted-infrastructure-doctrine-v1.md"
    ).exists()


def test_phase5_runbook_freezes_host_provider_dns_and_smtp_path() -> None:
    text = _read("dev/deploy/phase5/README.md")
    assert "Spaceship" in text
    assert "DigitalOcean" in text
    assert "Ubuntu 24.04" in text
    assert "`2 vCPU`, `4 GB RAM`" in text
    assert "`22`, `80`, `443`" in text
    assert "Let's Encrypt" in text
    assert "forge_user_data" in text
    assert "forge_engine_home" in text
    assert "Supabase" in text
    assert "SMTP" in text


def test_phase5_bootstrap_script_installs_runtime_prerequisites_and_opens_only_expected_ports() -> (
    None
):
    text = _read("dev/deploy/phase5/bootstrap_host.sh")
    assert "Expected Ubuntu 24.04" in text
    assert "docker-ce" in text
    assert "docker-compose-plugin" in text
    assert "caddy" in text
    assert "docker volume create forge_user_data" in text
    assert "docker volume create forge_engine_home" in text
    assert "ufw allow 22/tcp" in text
    assert "ufw allow 80/tcp" in text
    assert "ufw allow 443/tcp" in text
    assert "/srv/forge/releases" in text
    assert "/srv/forge/config" in text
    assert "/srv/forge/backups" in text
    assert "/srv/forge/state" in text
    assert "/srv/forge/bin" in text


def test_phase5_verification_script_checks_services_volumes_and_dns() -> None:
    text = _read("dev/deploy/phase5/verify_host.sh")
    assert "docker compose version" in text
    assert "systemctl is-active --quiet" in text
    assert "check_service_inactive caddy" in text
    assert "ufw status" in text
    assert "docker volume inspect" in text
    assert "getent hosts" in text


def test_phase5_deploy_contract_points_to_hosted_infrastructure_kit() -> None:
    text = _read("dev/deploy/README.md")
    assert "dev/deploy/phase5/" in text
    assert "bootstrap_host.sh" in text
    assert "verify_host.sh" in text
