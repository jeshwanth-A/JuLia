from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JULIA = ROOT.parents[1]


def _read(relative_path: str) -> str:
    path = ROOT / relative_path
    if not path.exists():
        path = JULIA / relative_path
    return path.read_text(encoding="utf-8")


def test_phase4_repo_artifacts_exist() -> None:
    assert (JULIA / ".github" / "PULL_REQUEST_TEMPLATE.md").exists()
    assert (JULIA / ".github" / "workflows" / "release.yml").exists()
    assert (ROOT / "deploy" / "release-workflow.md").exists()
    assert (ROOT / "deploy" / "bootstrap-server.sh").exists()
    assert (ROOT / "deploy" / "deploy-main.sh").exists()
    assert (ROOT / "deploy" / "deploy-release.sh").exists()
    assert (ROOT / "deploy" / "rollback-release.sh").exists()
    assert (ROOT / "deploy" / "smoke-check.sh").exists()
    assert (ROOT / "deploy" / "current-stack.sh").exists()
    assert (ROOT / "deploy" / "package-release.sh").exists()
    assert (ROOT / "deploy" / ".env.server.example").exists()


def test_gitignore_keeps_live_deploy_env_files_out_of_git() -> None:
    text = _read(".gitignore")
    assert ".env.*" in text
    assert "!dev/deploy/.env.production.example" in text
    assert "!dev/deploy/.env.server.example" in text


def test_ci_and_pr_contract_freeze_main_as_only_deploy_branch() -> None:
    workflow = _read(".github/workflows/ci.yml")
    release_workflow = _read(".github/workflows/release.yml")
    template = _read(".github/PULL_REQUEST_TEMPLATE.md")
    assert "workflow_dispatch:" in workflow
    assert "pull_request:" in workflow
    assert "push:" in workflow
    assert "- main" in workflow
    assert 'tags:' in release_workflow
    assert 'forge-*' in release_workflow
    assert "main" in template
    assert "immutable tagged release" in template


def test_phase4_runbooks_define_first_push_and_manual_server_deploy() -> None:
    deploy_readme = _read("deploy/README.md")
    release_workflow = _read("deploy/release-workflow.md")
    readme = _read("README.md")
    assert "git init -b main" in deploy_readme
    assert "git remote add origin git@github.com:<owner>/<repo>.git" in deploy_readme
    assert "git push -u origin main" in deploy_readme
    assert "/srv/forge/bin/deploy-release.sh <release-tag>" in deploy_readme
    assert "/srv/forge/bin/rollback-release.sh [release-tag]" in deploy_readme
    assert "Work locally first." in release_workflow
    assert "production deploy branch" in release_workflow
    assert "/srv/forge/bin/deploy-release.sh <tag>" in release_workflow
    assert "git init -b main" in deploy_readme


def test_phase4_scripts_and_prod_artifacts_have_guardrails() -> None:
    bootstrap = _read("deploy/bootstrap-server.sh")
    deploy = _read("deploy/deploy-release.sh")
    deploy_main = _read("deploy/deploy-main.sh")
    compose = _read("docker-compose.prod.yml")
    caddy = _read("Caddyfile")
    assert "FORGE_SERVER_RELEASES_DIR" in bootstrap
    assert "deploy-release.sh" in bootstrap
    assert "rollback-release.sh" in bootstrap
    assert "smoke-check.sh" in bootstrap
    assert "current-stack.sh" in bootstrap
    assert "forge_download_release_bundle" in deploy
    assert "smoke-check.sh" in deploy
    assert "deploy-main.sh is deprecated." in deploy_main
    assert "condition: service_healthy" in compose
    assert "pull_policy: always" in compose
    assert "Strict-Transport-Security" in caddy
