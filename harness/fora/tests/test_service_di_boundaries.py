from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROUTERS = [
    ROOT / "backend" / "routers" / "agent.py",
    ROOT / "backend" / "routers" / "auth.py",
    ROOT / "backend" / "routers" / "models.py",
    ROOT / "backend" / "routers" / "plugins.py",
    ROOT / "backend" / "routers" / "projects.py",
]


def test_domain_routers_use_di_container_dependencies() -> None:
    for router_path in ROUTERS:
        text = router_path.read_text(encoding="utf-8")
        assert "Depends(get_" in text, f"Missing DI dependency in {router_path.name}"


def test_service_container_exists() -> None:
    container_path = ROOT / "backend" / "services" / "container.py"
    text = container_path.read_text(encoding="utf-8")
    assert "def get_agent_service" in text
    assert "def get_auth_service" in text
    assert "def get_model_service" in text
    assert "def get_plugin_service" in text
    assert "def get_project_service" in text

