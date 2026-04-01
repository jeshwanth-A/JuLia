from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent


def _read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_phase4_repo_artifacts_exist() -> None:
    assert (ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md").exists()
    assert (ROOT / "dev" / "deploy" / "release-workflow.md").exists()
    assert (ROOT / "dev" / "deploy" / "bootstrap-server.sh").exists()
    assert (ROOT / "dev" / "deploy" / "deploy-main.sh").exists()
    assert (ROOT / "dev" / "deploy" / ".env.server.example").exists()


def test_gitignore_keeps_live_deploy_env_files_out_of_git() -> None:
    text = _read(".gitignore")
    assert ".env.*" in text
    assert "!dev/deploy/.env.production.example" in text
    assert "!dev/deploy/.env.server.example" in text


def test_ci_and_pr_contract_freeze_main_as_only_deploy_branch() -> None:
    workflow = _read(".github/workflows/ci.yml")
    template = _read(".github/PULL_REQUEST_TEMPLATE.md")
    assert "workflow_dispatch:" in workflow
    assert "pull_request:" in workflow
    assert "push:" in workflow
    assert "- main" in workflow
    assert "main" in template
    assert "Deploy manually from the server after merge" in template


def test_phase4_runbooks_define_first_push_and_manual_server_deploy() -> None:
    deploy_readme = _read("dev/deploy/README.md")
    release_workflow = _read("dev/deploy/release-workflow.md")
    readme = _read("README.md")
    assert "git init -b main" in deploy_readme
    assert "git remote add origin git@github.com:<owner>/<repo>.git" in deploy_readme
    assert "git push -u origin main" in deploy_readme
    assert "bash dev/deploy/deploy-main.sh" in deploy_readme
    assert "Work locally first." in release_workflow
    assert "production deploy branch" in release_workflow
    assert "bash dev/deploy/deploy-main.sh" in release_workflow
    assert "git init -b main" in readme
    assert "Keep the repository private" in readme


def test_phase4_scripts_and_prod_artifacts_have_guardrails() -> None:
    bootstrap = _read("dev/deploy/bootstrap-server.sh")
    deploy = _read("dev/deploy/deploy-main.sh")
    compose = _read("docker-compose.prod.yml")
    caddy = _read("Caddyfile")
    assert "SERVER_ENV_FILE" in bootstrap
    assert "git clone --branch" in bootstrap
    assert "Refusing to overwrite an existing checkout." in bootstrap
    assert "SERVER_ENV_FILE" in deploy
    assert "Working tree is dirty." in deploy
    assert "git pull --ff-only origin" in deploy
    assert "docker compose -f docker-compose.prod.yml" in deploy
    assert "condition: service_healthy" in compose
    assert "Strict-Transport-Security" in caddy
