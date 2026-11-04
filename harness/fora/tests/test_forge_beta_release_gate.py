from __future__ import annotations

from subprocess import CompletedProcess

from harness.fora.scripts.forge_beta_release_gate import (
    BACKEND_WORKSPACE_TARGETS,
    DEFAULT_FRONTEND_ENV,
    FRONTEND_WORKSPACE_TARGETS,
    ROOT,
    WEB_ROOT,
    StepResult,
    check_git_dirty_status,
    check_secret_diff,
    _health_probe,
    _health_probe_any,
    _provider_model_candidates,
    _untracked_file_secret_findings,
    MAX_PROVIDER_SMOKE_ATTEMPTS,
    provider_respond_smoke,
    scan_diff_for_secrets,
    scan_plaintext_for_secrets,
    _sensitive_path_findings,
    touched_ruff_paths,
    workspace_browser_smoke_step,
)


def test_release_gate_secret_scan_redacts_secret_values() -> None:
    diff = (
        "diff --git a/.env b/.env\n"
        "--- a/.env\n"
        "+++ b/.env\n"
        "@@ -0,0 +1 @@\n"
        '+OPENAI_API_KEY="'
        "sk-"
        'live-do-not-print-this-secret-value"\n'
    )

    findings = scan_diff_for_secrets(diff)

    assert findings
    rendered = "; ".join(finding.render() for finding in findings)
    assert ".env:1" in rendered
    assert "do-not-print-this-secret-value" not in rendered


def test_release_gate_dirty_status_passes_clean_tree(monkeypatch) -> None:
    def fake_run_git(args):
        assert args == ["status", "--short"]
        return CompletedProcess(["git", *args], 0, "", "")

    monkeypatch.setattr("harness.fora.scripts.forge_beta_release_gate._run_git", fake_run_git)

    result = check_git_dirty_status()

    assert result.status == "PASS"
    assert result.detail == "working tree is clean"


def test_release_gate_dirty_status_warns_without_failing(monkeypatch) -> None:
    def fake_run_git(args):
        assert args == ["status", "--short"]
        return CompletedProcess(
            ["git", *args],
            0,
            " M dev/frontend/src/components/workspace/QueryBar.tsx\n"
            "?? dev/tests/test_forge_beta_release_gate.py\n",
            "",
        )

    monkeypatch.setattr("harness.fora.scripts.forge_beta_release_gate._run_git", fake_run_git)

    result = check_git_dirty_status()

    assert result.status == "WARN"
    assert result.detail == "2 changed path(s); review before launch"


def test_release_gate_dirty_status_fails_when_git_status_is_unavailable(
    monkeypatch,
) -> None:
    def fake_run_git(args):
        assert args == ["status", "--short"]
        return CompletedProcess(["git", *args], 128, "", "not a git repository")

    monkeypatch.setattr("harness.fora.scripts.forge_beta_release_gate._run_git", fake_run_git)

    result = check_git_dirty_status()

    assert result.status == "FAIL"
    assert "could not read git status" in result.detail


def test_release_gate_secret_scan_catches_unquoted_secret_assignments() -> None:
    diff = (
        "diff --git a/config.env b/config.env\n"
        "--- a/config.env\n"
        "+++ b/config.env\n"
        "@@ -0,0 +1 @@\n"
        "+CUSTOM_SECRET="
        "abc123def456ghi789jkl012\n"
    )

    findings = scan_diff_for_secrets(diff)

    assert findings
    rendered = "; ".join(finding.render() for finding in findings)
    assert "config.env:1" in rendered
    assert "abc123def456ghi789jkl012" not in rendered


def test_release_gate_secret_scan_does_not_trust_test_prefixed_key_names() -> None:
    diff = (
        "diff --git a/config.env b/config.env\n"
        "--- a/config.env\n"
        "+++ b/config.env\n"
        "@@ -0,0 +1 @@\n"
        "+TEST_OPENAI_API_KEY="
        "abc123def456ghi789jkl012\n"
    )

    findings = scan_diff_for_secrets(diff)

    assert findings
    rendered = "; ".join(finding.render() for finding in findings)
    assert "config.env:1" in rendered
    assert "abc123def456ghi789jkl012" not in rendered


def test_release_gate_secret_scan_still_ignores_placeholder_values() -> None:
    diff = (
        "diff --git a/config.env b/config.env\n"
        "--- a/config.env\n"
        "+++ b/config.env\n"
        "@@ -0,0 +1 @@\n"
        "+OPENAI_API_KEY="
        "placeholder123456789012345\n"
    )

    findings = scan_diff_for_secrets(diff)

    assert findings == []


def test_release_gate_secret_scan_catches_untracked_plaintext_files() -> None:
    findings = scan_plaintext_for_secrets(
        "dev/backend/local_probe.py",
        "FORGE_SERVICE_PASSWORD="
        "abc123def456ghi789jkl012\n",
    )

    assert findings
    rendered = "; ".join(finding.render() for finding in findings)
    assert "dev/backend/local_probe.py:1" in rendered
    assert "abc123def456ghi789jkl012" not in rendered


def test_release_gate_untracked_scan_skips_sensitive_paths(monkeypatch) -> None:
    read_attempted = False

    def fake_reader(path):
        nonlocal read_attempted
        read_attempted = True
        return "OPENAI_API_KEY=" "abc123def456ghi789jkl012\n"

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._read_text_file_for_secret_scan",
        fake_reader,
    )

    findings = _untracked_file_secret_findings(["extra/deploy/operator.env"])

    assert findings == []
    assert read_attempted is False


def test_release_gate_sensitive_untracked_paths_are_path_only_blockers() -> None:
    findings = _sensitive_path_findings(["extra/deploy/operator.env"])

    assert len(findings) == 1
    rendered = findings[0].render()
    assert rendered == "extra/deploy/operator.env (sensitive path changed)"
    assert "OPENAI_API_KEY" not in rendered
    assert "secret" not in rendered.lower()


def test_release_gate_blocks_deleted_sensitive_tracked_paths(monkeypatch) -> None:
    def fake_run_git(args):
        stdout = ""
        if args[:3] == ["diff", "--name-only", "HEAD"]:
            stdout = "extra/deploy/operator.key\n"
        return CompletedProcess(["git", *args], 0, stdout, "")

    monkeypatch.setattr("harness.fora.scripts.forge_beta_release_gate._run_git", fake_run_git)

    result = check_secret_diff()

    assert result.status == "FAIL"
    assert "extra/deploy/operator.key (sensitive path changed)" in result.detail


def test_release_gate_scopes_ruff_to_touched_runtime_python_files() -> None:
    paths = [
        "agent/forge/agents/providers/openai_provider.py",
        "harness/fora/backend/services/project_service.py",
        "harness/fora/frontend/src/lib/api.ts",
        "extra/deploy/private.py",
        "harness/fora/system/kernel/turn_orchestrator.py",
        "harness/fora/tools/runtime/tool_executor.py",
    ]

    selected = touched_ruff_paths(paths)

    assert "harness/fora/frontend/src/lib/api.ts" not in selected
    assert "extra/deploy/private.py" not in selected
    assert selected == [
        "agent/forge/agents/providers/openai_provider.py",
        "harness/fora/backend/services/project_service.py",
        "harness/fora/system/kernel/turn_orchestrator.py",
        "harness/fora/tools/runtime/tool_executor.py",
    ]


def test_release_gate_allows_tracked_env_example_template_changes() -> None:
    # `dev/frontend/` left with the tree move; the tracked template is here.
    template = "harness/fora/frontend/.env.example"
    findings = _sensitive_path_findings([template])
    result = check_secret_diff()

    assert findings == []
    assert f"{template} (sensitive path changed)" not in result.detail
    # An untracked .env.example is still flagged.
    assert _sensitive_path_findings(["dev/frontend/.env.example"]) != []


def test_release_gate_health_probe_accepts_html_frontend_200(monkeypatch) -> None:
    def fake_fetch_json(url: str, **kwargs):
        return 200, None, "<!doctype html><title>Forge</title>"

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = _health_probe("frontend health when running", "http://127.0.0.1:3000")

    assert result.status == "PASS"
    assert "HTTP 200" in result.detail


def test_release_gate_health_probe_fails_explicit_unhealthy_json(monkeypatch) -> None:
    def fake_fetch_json(url: str, **kwargs):
        return 200, {"healthy": False}, '{"healthy": false}'

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = _health_probe("backend health when running", "http://127.0.0.1:8000/health")

    assert result.status == "FAIL"
    assert "unhealthy response" in result.detail


def test_release_gate_frontend_probe_prefers_later_healthy_candidate(monkeypatch) -> None:
    def fake_fetch_json(url: str, **kwargs):
        if ":3000/" in url:
            return 404, None, "not found"
        if ":3001/" in url:
            return 200, None, "<!doctype html><title>Forge</title>"
        return 0, None, "service is not running"

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = _health_probe_any(
        "frontend health when running",
        (
            "http://127.0.0.1:3000/workspace",
            "http://127.0.0.1:3001/workspace",
            "http://127.0.0.1:3100/workspace",
        ),
    )

    assert result.status == "PASS"
    assert "3001" in result.detail


def test_release_gate_frontend_probe_warns_on_stale_single_port(monkeypatch) -> None:
    def fake_fetch_json(url: str, **kwargs):
        if ":3000/" in url:
            return 404, None, "not found"
        return 0, None, "service is not running"

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = _health_probe_any(
        "frontend health when running",
        (
            "http://127.0.0.1:3000/workspace",
            "http://127.0.0.1:3001/workspace",
            "http://127.0.0.1:3100/workspace",
        ),
    )

    assert result.status == "WARN"
    assert "first failure: HTTP 404" in result.detail


def test_release_gate_frontend_targets_exist_and_track_current_irb_surface() -> None:
    missing = [
        target
        for target in FRONTEND_WORKSPACE_TARGETS
        if not (WEB_ROOT / target).is_file()
    ]

    assert missing == []
    assert (
        "src/components/workspace/ResponseInteractionView.test.tsx"
        not in FRONTEND_WORKSPACE_TARGETS
    )
    assert "src/components/workspace/WorkspaceStateContext.test.tsx" in FRONTEND_WORKSPACE_TARGETS
    assert (
        "src/components/workspace/sidebar/ProjectsPanel.test.tsx"
        in FRONTEND_WORKSPACE_TARGETS
    )
    assert (
        "src/components/workspace/sidebar/SessionsPanel.test.tsx"
        in FRONTEND_WORKSPACE_TARGETS
    )
    assert "src/components/workspace/MessageRenderer.test.tsx" in FRONTEND_WORKSPACE_TARGETS
    assert "src/components/workspace/ProgramsPanel.test.tsx" in FRONTEND_WORKSPACE_TARGETS
    assert "src/components/workspace/SettingsTab.test.tsx" in FRONTEND_WORKSPACE_TARGETS
    assert "src/components/workspace/ToolsTab.test.tsx" in FRONTEND_WORKSPACE_TARGETS
    assert (
        "src/components/workspace/settings/SettingsPanels.test.tsx"
        in FRONTEND_WORKSPACE_TARGETS
    )
    assert (
        "src/components/workspace/chat/ProviderSetupDialog.test.tsx"
        in FRONTEND_WORKSPACE_TARGETS
    )
    assert "src/hooks/OpenCodeProvider.test.tsx" in FRONTEND_WORKSPACE_TARGETS


def test_release_gate_workspace_env_uses_backend_runtime_proxy() -> None:
    assert (
        DEFAULT_FRONTEND_ENV["NEXT_PUBLIC_OPENCODE_URL"]
        == "http://127.0.0.1:8000/api/runtime/opencode"
    )
    assert ":4096" not in DEFAULT_FRONTEND_ENV["NEXT_PUBLIC_OPENCODE_URL"]
    assert DEFAULT_FRONTEND_ENV["NEXT_PUBLIC_API_BASE_URL"] == "http://127.0.0.1:8000"
    assert DEFAULT_FRONTEND_ENV["NEXT_PUBLIC_WS_URL"] == "ws://127.0.0.1:8000"


def test_release_gate_workspace_smoke_disables_playwright_server_reuse(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_command_step(name, command, cwd, *, extra_env=None):
        captured["name"] = name
        captured["command"] = command
        captured["cwd"] = cwd
        captured["extra_env"] = extra_env
        return StepResult(name=name, status="PASS", detail="ok")

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate.run_command_step",
        fake_run_command_step,
    )

    result = workspace_browser_smoke_step("npm")

    assert result.status == "PASS"
    assert captured["name"] == "workspace browser smoke"
    assert captured["extra_env"]["CI"] == "1"
    assert captured["extra_env"]["NEXT_PUBLIC_API_BASE_URL"] == "http://127.0.0.1:8000"
    assert (
        captured["extra_env"]["NEXT_PUBLIC_OPENCODE_URL"]
        == "http://127.0.0.1:8000/api/runtime/opencode"
    )
    assert ":4096" not in captured["extra_env"]["NEXT_PUBLIC_OPENCODE_URL"]


def test_release_gate_backend_targets_exist_and_track_workspace_runtime_surface() -> None:
    missing = [
        target
        for target in BACKEND_WORKSPACE_TARGETS
        if not (ROOT / target.split("::", 1)[0]).is_file()
    ]

    assert missing == []
    assert (
        "harness/fora/tests/test_api_contracts.py::test_agent_query_verifies_project_before_runtime"
        in BACKEND_WORKSPACE_TARGETS
    )
    assert (
        "harness/fora/tests/test_api_contracts.py::test_ws_agent_query_verifies_project_before_runtime"
        in BACKEND_WORKSPACE_TARGETS
    )
    assert "harness/fora/tests/test_provider_registry.py" in BACKEND_WORKSPACE_TARGETS
    assert "harness/fora/tests/test_project_scoping.py" in BACKEND_WORKSPACE_TARGETS
    assert "harness/fora/tests/test_runtime_scope_isolation.py" in BACKEND_WORKSPACE_TARGETS
    assert "harness/fora/tests/test_direct_agent_tool_scoping.py" in BACKEND_WORKSPACE_TARGETS


def test_release_gate_frontend_targets_cover_runtime_proxy_and_model_contracts() -> None:
    assert "src/hooks/useOpenCode.test.ts" in FRONTEND_WORKSPACE_TARGETS
    assert "src/lib/juliaRuntime.test.ts" in FRONTEND_WORKSPACE_TARGETS


def test_release_gate_provider_smoke_falls_back_from_stale_preferred_model(
    monkeypatch,
) -> None:
    calls: list[str] = []

    def fake_fetch_json(url: str, **kwargs):
        if url.startswith("http://127.0.0.1:4096/provider?"):
            return (
                200,
                {
                    "connected": ["openai"],
                    "all": [
                        {
                            "id": "openai",
                            "models": {
                                "gpt-5.5": {"id": "gpt-5.5"},
                                "gpt-4o-mini": {"id": "gpt-4o-mini"},
                            },
                        }
                    ],
                },
                "{}",
            )

        payload = kwargs.get("payload") or {}
        model_id = str(payload.get("modelID") or "")
        calls.append(model_id)
        if model_id == "gpt-5.5":
            return 400, {"message": "Bad Request"}, '{"message":"Bad Request"}'
        return 200, {"text": "pong"}, '{"text":"pong"}'

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = provider_respond_smoke()

    assert result.status == "PASS"
    assert "openai/gpt-4o-mini" in result.detail
    assert calls == ["gpt-5.5", "gpt-4o-mini"]


def test_release_gate_provider_candidates_interleave_connected_providers() -> None:
    catalog = {
        "connected": ["openai", "groq"],
        "all": [
            {
                "id": "openai",
                "models": {
                    "gpt-5.5": {"id": "gpt-5.5"},
                    "gpt-4o-mini": {"id": "gpt-4o-mini"},
                    "gpt-5.4": {"id": "gpt-5.4"},
                    "gpt-5": {"id": "gpt-5"},
                },
            },
            {
                "id": "groq",
                "models": {
                    "llama-3.3-70b-versatile": {
                        "id": "llama-3.3-70b-versatile"
                    },
                },
            },
        ],
    }

    candidates = _provider_model_candidates(catalog, requested=None)

    assert candidates[:MAX_PROVIDER_SMOKE_ATTEMPTS] == [
        ("openai", "gpt-5.5"),
        ("groq", "llama-3.3-70b-versatile"),
        ("openai", "gpt-4o-mini"),
        ("openai", "gpt-5.4"),
    ]


def test_release_gate_provider_smoke_reaches_other_connected_provider(
    monkeypatch,
) -> None:
    calls: list[str] = []

    def fake_fetch_json(url: str, **kwargs):
        if url.startswith("http://127.0.0.1:4096/provider?"):
            return (
                200,
                {
                    "connected": ["openai", "groq"],
                    "all": [
                        {
                            "id": "openai",
                            "models": {
                                "gpt-5.5": {"id": "gpt-5.5"},
                                "gpt-4o-mini": {"id": "gpt-4o-mini"},
                                "gpt-5.4": {"id": "gpt-5.4"},
                                "gpt-5": {"id": "gpt-5"},
                            },
                        },
                        {
                            "id": "groq",
                            "models": {
                                "llama-3.3-70b-versatile": {
                                    "id": "llama-3.3-70b-versatile"
                                },
                            },
                        },
                    ],
                },
                "{}",
            )

        payload = kwargs.get("payload") or {}
        provider_id = str(payload.get("providerID") or "")
        model_id = str(payload.get("modelID") or "")
        calls.append(f"{provider_id}/{model_id}")
        if provider_id == "openai":
            return 400, {"message": "Bad Request"}, '{"message":"Bad Request"}'
        return 200, {"text": "pong"}, '{"text":"pong"}'

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = provider_respond_smoke()

    assert result.status == "PASS"
    assert "groq/llama-3.3-70b-versatile" in result.detail
    assert calls == ["openai/gpt-5.5", "groq/llama-3.3-70b-versatile"]


def test_release_gate_provider_smoke_keeps_requested_model_strict(
    monkeypatch,
) -> None:
    calls: list[str] = []

    def fake_fetch_json(url: str, **kwargs):
        if url.startswith("http://127.0.0.1:4096/provider?"):
            return (
                200,
                {
                    "connected": ["openai", "groq"],
                    "all": [
                        {"id": "openai", "models": {"gpt-5.5": {"id": "gpt-5.5"}}},
                        {
                            "id": "groq",
                            "models": {
                                "llama-3.3-70b-versatile": {
                                    "id": "llama-3.3-70b-versatile"
                                },
                            },
                        },
                    ],
                },
                "{}",
            )

        payload = kwargs.get("payload") or {}
        provider_id = str(payload.get("providerID") or "")
        model_id = str(payload.get("modelID") or "")
        calls.append(f"{provider_id}/{model_id}")
        return 400, {"message": "Bad Request"}, '{"message":"Bad Request"}'

    monkeypatch.setattr(
        "harness.fora.scripts.forge_beta_release_gate._fetch_json",
        fake_fetch_json,
    )

    result = provider_respond_smoke("openai/gpt-5.5")

    assert result.status == "FAIL"
    assert calls == ["openai/gpt-5.5"]
