from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
from typing import Any
from urllib import error, parse, request


ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = ROOT / "harness" / "fora" / "frontend"
DEFAULT_REPORT_PATH = ROOT / "extra" / "reports" / "forge-beta-release-gate-latest.md"

FRONTEND_WORKSPACE_TARGETS = [
    "src/components/workspace/WorkspaceShell.test.tsx",
    "src/components/workspace/WorkspaceStateContext.test.tsx",
    "src/components/workspace/QueryBar.test.tsx",
    "src/components/workspace/AgentChatPanel.test.tsx",
    "src/components/workspace/sidebar/ProjectsPanel.test.tsx",
    "src/components/workspace/sidebar/SessionsPanel.test.tsx",
    "src/components/workspace/sidebar/WorkItemsPanel.test.tsx",
    "src/components/workspace/ContextPanel.test.tsx",
    "src/components/workspace/MessageRenderer.test.tsx",
    "src/components/workspace/ProgramsPanel.test.tsx",
    "src/components/workspace/SettingsTab.test.tsx",
    "src/components/workspace/ToolsTab.test.tsx",
    "src/components/workspace/settings/SettingsPanels.test.tsx",
    "src/components/workspace/chat/ProviderSetupDialog.test.tsx",
    "src/hooks/OpenCodeProvider.test.tsx",
    "src/hooks/useOpenCode.test.ts",
    "src/lib/juliaRuntime.test.ts",
    "src/hooks/useAgent.test.tsx",
    "src/lib/projectSessionBindings.test.ts",
]

BACKEND_WORKSPACE_TARGETS = [
    "harness/fora/tests/test_api_contracts.py::test_agent_query_scope_defaults_and_overrides",
    "harness/fora/tests/test_api_contracts.py::test_agent_query_verifies_project_before_runtime",
    "harness/fora/tests/test_api_contracts.py::test_ws_agent_query_scope_defaults_and_overrides",
    "harness/fora/tests/test_api_contracts.py::test_ws_agent_query_verifies_project_before_runtime",
    "harness/fora/tests/test_api_contracts.py::test_ws_agent_preserves_multiline_query_and_attachment_parts",
    "harness/fora/tests/test_agent_adapter_contract.py",
    "harness/fora/tests/test_provider_registry.py",
    "harness/fora/tests/test_react_agent_structure.py",
    "harness/fora/tests/test_project_scoping.py",
    "harness/fora/tests/test_runtime_scope_isolation.py",
    "harness/fora/tests/test_opencode_runtime_isolation.py",
    "harness/fora/tests/test_direct_agent_tool_scoping.py",
]

RUFF_SCOPES = (
    "agent/forge/agents/",
    "harness/fora/backend/",
    "harness/fora/scripts/",
    "harness/fora/tests/",
    "harness/fora/system/",
    "harness/fora/tools/",
)

DEFAULT_FRONTEND_ENV = {
    "NEXT_PUBLIC_API_BASE_URL": "http://127.0.0.1:8000",
    "NEXT_PUBLIC_API_URL": "http://127.0.0.1:8000",
    "NEXT_PUBLIC_WS_URL": "ws://127.0.0.1:8000",
    "NEXT_PUBLIC_OPENCODE_URL": "http://127.0.0.1:8000/api/runtime/opencode",
    "NEXT_PUBLIC_JULIA_DEV_MODE": "true",
}

GATE_VERIFIES = (
    "dirty working-tree warning",
    "secret-like added diff, untracked plaintext files, and sensitive-path changes/deletions",
    "frontend/backend/engine health when local services are already running",
    "frontend typecheck",
    "focused workspace frontend regressions, including project/session state hydration, Files/Programs/Tools surfaces, Settings/Task Routing selectors, runtime proxy routing, provider setup recovery, and model/provider labels",
    "focused backend agent/provider/project/runtime regressions, including REST/WebSocket project-scope preflight checks and direct agent tool scoping",
    "scoped ruff over touched Python runtime files",
    "Playwright /workspace smoke against the local mock backend through the Forge runtime proxy, including project-scoped boot requests for tool/work-item state and browser WebSocket request-correlation ids",
    "live provider response only when the engine reports connected credentials",
)

GATE_DOES_NOT_VERIFY = (
    "production deployment or production data",
    "production-only secrets or private deployment files",
    "full repository lint/type/test/build coverage",
    "marketplace/admin flows outside the workspace launch path",
    "paid provider quota, latency, or model quality beyond a tiny smoke response",
)

SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b("
    r"[a-z0-9_-]*(?:api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"auth[_-]?token|client[_-]?secret|private[_-]?key|"
    r"secret|password)[a-z0-9_-]*"
    r")\b\s*[:=]\s*(['\"])(?P<value>(?=[^'\"]*\d)[^'\"]{12,})\2"
)
SECRET_UNQUOTED_ASSIGNMENT_RE = re.compile(
    r"(?i)\b("
    r"[a-z0-9_-]*(?:api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"auth[_-]?token|client[_-]?secret|private[_-]?key|"
    r"secret|password)[a-z0-9_-]*"
    r")\b\s*[:=]\s*(?P<value>(?=[A-Za-z0-9_./+=-]*\d)[A-Za-z0-9_./+=-]{20,})"
)
SECRET_PREFIX_RE = re.compile(
    r"(?i)("
    r"sk-[A-Za-z0-9_-]{20,}|"
    r"gh[pousr]_[A-Za-z0-9_]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{20,}|"
    r"whsec_[A-Za-z0-9_]{16,}|"
    r"-----BEGIN (RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----"
    r")"
)
PLACEHOLDER_WORDS = (
    "changeme",
    "dummy",
    "example",
    "fake",
    "mock",
    "placeholder",
    "sample",
    "test",
)
SENSITIVE_PATH_MARKERS = (
    ".env",
    ".pem",
    ".pfx",
    ".p12",
    ".key",
    "auth.json",
    "extra/deploy/",
    "id_rsa",
    "id_ed25519",
)
SAFE_ENV_TEMPLATE_NAMES = frozenset({".env.example"})


@dataclass(frozen=True)
class StepResult:
    name: str
    status: str
    detail: str
    command: tuple[str, ...] = ()
    cwd: Path = ROOT
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class SecretFinding:
    path: str
    line: int | None
    rule: str

    def render(self) -> str:
        location = self.path
        if self.line is not None:
            location = f"{location}:{self.line}"
        return f"{location} ({self.rule})"


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def _resolve_executable(*candidates: str) -> str:
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError(
        "None of the expected executables were found on PATH: "
        + ", ".join(candidates)
    )


def _npm() -> str:
    return _resolve_executable("npm.cmd", "npm") if os.name == "nt" else _resolve_executable("npm")


def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", *args],
        cwd=str(ROOT),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _output_tail(text: str, *, max_lines: int = 80) -> str:
    lines = str(text or "").splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines)
    return "\n".join(["... output truncated ...", *lines[-max_lines:]])


RUFF_FOUND_RE = re.compile(r"Found\s+(?P<count>\d+)\s+errors?\.")
RUFF_FILE_RE = re.compile(r"^(?P<path>[^:\n]+\.py):\d+:\d+:\s+[A-Z]\d{3}\b")


def _ruff_issue_count(output: str) -> int | None:
    matches = list(RUFF_FOUND_RE.finditer(str(output or "")))
    if not matches:
        return None
    return int(matches[-1].group("count"))


def _ruff_error_files(output: str) -> list[str]:
    files: set[str] = set()
    for line in str(output or "").splitlines():
        match = RUFF_FILE_RE.match(line.strip())
        if match:
            files.add(match.group("path").replace("\\", "/"))
    return sorted(files)


def _ruff_failure_detail(result: StepResult, *, target_count: int) -> str:
    output = "\n".join(part for part in (result.stdout, result.stderr) if part)
    issue_count = _ruff_issue_count(output)
    files = _ruff_error_files(output)
    issue_text = (
        f"{issue_count} issue(s)"
        if issue_count is not None
        else "ruff issue(s)"
    )
    file_text = f" across {len(files)} file(s)" if files else ""
    return (
        f"exit code {result.returncode}; {issue_text}{file_text} in "
        f"{target_count} touched Python target(s); dirty-tree scoped lint remains "
        "a beta blocker"
    )


def run_command_step(
    name: str,
    command: tuple[str, ...],
    cwd: Path,
    *,
    extra_env: dict[str, str] | None = None,
) -> StepResult:
    env = dict(os.environ)
    env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    for key, value in dict(extra_env or {}).items():
        env[key] = value

    completed = subprocess.run(
        command,
        cwd=str(cwd),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if completed.returncode == 0:
        return StepResult(
            name=name,
            status="PASS",
            detail="completed successfully",
            command=command,
            cwd=cwd,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
    return StepResult(
        name=name,
        status="FAIL",
        detail=f"exit code {completed.returncode}",
        command=command,
        cwd=cwd,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def check_git_dirty_status() -> StepResult:
    completed = _run_git(["status", "--short"])
    if completed.returncode != 0:
        return StepResult(
            name="git dirty status",
            status="FAIL",
            detail="could not read git status",
            command=("git", "status", "--short"),
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
    changed = [line for line in completed.stdout.splitlines() if line.strip()]
    if not changed:
        return StepResult(
            name="git dirty status",
            status="PASS",
            detail="working tree is clean",
            command=("git", "status", "--short"),
            stdout=completed.stdout,
        )
    return StepResult(
        name="git dirty status",
        status="WARN",
        detail=f"{len(changed)} changed path(s); review before launch",
        command=("git", "status", "--short"),
        stdout=completed.stdout,
    )


def _line_is_placeholder(line: str) -> bool:
    _, separator, raw_value = line.partition("=")
    if not separator:
        _, separator, raw_value = line.partition(":")
    candidate = raw_value if separator else line
    candidate = candidate.strip()
    if candidate.startswith(("'", '"')):
        quote = candidate[0]
        candidate = candidate[1:].split(quote, 1)[0]
    else:
        tokens = candidate.split("#", 1)[0].strip().split(maxsplit=1)
        candidate = tokens[0] if tokens else ""
    tokens = re.findall(r"[a-z0-9]+", candidate.lower())
    for token in tokens:
        for word in PLACEHOLDER_WORDS:
            if token == word or (word != "test" and token.startswith(word)):
                return True
    return False


def _extract_diff_path(line: str) -> str:
    if line.startswith("+++ b/"):
        return line[6:].strip()
    if line.startswith("diff --git "):
        parts = line.split()
        if len(parts) >= 4 and parts[3].startswith("b/"):
            return parts[3][2:]
    return ""


def scan_diff_for_secrets(diff_text: str) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    current_path = ""
    current_line: int | None = None

    for line in diff_text.splitlines():
        extracted_path = _extract_diff_path(line)
        if extracted_path:
            current_path = extracted_path
            current_line = None
            continue

        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            current_line = int(match.group(1)) if match else None
            continue

        if line.startswith("+") and not line.startswith("+++"):
            added = line[1:]
            if not _line_is_placeholder(added):
                if SECRET_ASSIGNMENT_RE.search(
                    added
                ) or SECRET_UNQUOTED_ASSIGNMENT_RE.search(added):
                    findings.append(
                        SecretFinding(
                            path=current_path or "(unknown)",
                            line=current_line,
                            rule="secret-like assignment",
                        )
                    )
                if SECRET_PREFIX_RE.search(added):
                    findings.append(
                        SecretFinding(
                            path=current_path or "(unknown)",
                            line=current_line,
                            rule="known secret prefix",
                        )
                    )
            if current_line is not None:
                current_line += 1
            continue

        if line.startswith("-") and not line.startswith("---"):
            continue

        if current_line is not None:
            current_line += 1

    deduped: dict[tuple[str, int | None, str], SecretFinding] = {}
    for finding in findings:
        deduped[(finding.path, finding.line, finding.rule)] = finding
    return list(deduped.values())


def scan_plaintext_for_secrets(path: str, text: str) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    for index, line in enumerate(text.splitlines(), start=1):
        if _line_is_placeholder(line):
            continue
        if SECRET_ASSIGNMENT_RE.search(line) or SECRET_UNQUOTED_ASSIGNMENT_RE.search(line):
            findings.append(
                SecretFinding(
                    path=path,
                    line=index,
                    rule="secret-like assignment in untracked file",
                )
            )
        if SECRET_PREFIX_RE.search(line):
            findings.append(
                SecretFinding(
                    path=path,
                    line=index,
                    rule="known secret prefix in untracked file",
                )
            )

    deduped: dict[tuple[str, int | None, str], SecretFinding] = {}
    for finding in findings:
        deduped[(finding.path, finding.line, finding.rule)] = finding
    return list(deduped.values())


def _changed_paths() -> list[str]:
    paths: set[str] = set()
    for args in (
        ["diff", "--name-only", "HEAD", "--"],
        ["ls-files", "--others", "--exclude-standard", "--"],
    ):
        completed = _run_git(args)
        if completed.returncode != 0:
            continue
        for line in completed.stdout.splitlines():
            path = line.strip().replace("\\", "/")
            if path:
                paths.add(path)
    return sorted(paths)


def _is_tracked_path(path: str) -> bool:
    completed = _run_git(["ls-files", "--error-unmatch", "--", path])
    return completed.returncode == 0


def _is_safe_env_template_path(path: str) -> bool:
    normalized = path.replace("\\", "/").lower()
    return PurePosixPath(normalized).name in SAFE_ENV_TEMPLATE_NAMES


def _untracked_paths() -> list[str]:
    completed = _run_git(["ls-files", "--others", "--exclude-standard", "--"])
    if completed.returncode != 0:
        return []
    return sorted(
        path.strip().replace("\\", "/")
        for path in completed.stdout.splitlines()
        if path.strip()
    )


def _read_text_file_for_secret_scan(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        if path.stat().st_size > 1_000_000:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def _untracked_file_secret_findings(paths: list[str] | None = None) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    candidates = paths if paths is not None else _untracked_paths()
    for path in candidates:
        normalized = path.replace("\\", "/")
        lowered = normalized.lower()
        if any(marker in lowered for marker in SENSITIVE_PATH_MARKERS):
            continue
        text = _read_text_file_for_secret_scan(ROOT / normalized)
        if text is None:
            continue
        findings.extend(scan_plaintext_for_secrets(normalized, text))
    return findings


def _sensitive_path_findings(paths: list[str]) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    for path in paths:
        lowered = path.lower().replace("\\", "/")
        if any(marker in lowered for marker in SENSITIVE_PATH_MARKERS):
            if _is_safe_env_template_path(path) and _is_tracked_path(path):
                continue
            findings.append(
                SecretFinding(path=path, line=None, rule="sensitive path changed")
            )
    return findings


def check_secret_diff() -> StepResult:
    diff_parts: list[str] = []
    for args in (
        ["diff", "--unified=0", "--no-ext-diff", "--"],
        ["diff", "--cached", "--unified=0", "--no-ext-diff", "--"],
    ):
        completed = _run_git(args)
        if completed.returncode != 0:
            return StepResult(
                name="secret diff scan",
                status="FAIL",
                detail="could not read git diff",
                command=("git", *args),
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=completed.stderr,
            )
        diff_parts.append(completed.stdout)

    findings = [
        *scan_diff_for_secrets("\n".join(diff_parts)),
        *_untracked_file_secret_findings(),
        *_sensitive_path_findings(_changed_paths()),
    ]
    if findings:
        rendered = "; ".join(finding.render() for finding in findings[:8])
        if len(findings) > 8:
            rendered += f"; +{len(findings) - 8} more"
        return StepResult(
            name="secret diff scan",
            status="FAIL",
            detail=f"blocked secret/sensitive diff finding(s): {rendered}",
            command=("git", "diff", "--unified=0", "--no-ext-diff"),
        )
    return StepResult(
        name="secret diff scan",
        status="PASS",
        detail="no secret-like added lines or sensitive-path changes/deletions detected",
        command=("git", "diff", "--unified=0", "--no-ext-diff"),
    )


def touched_ruff_paths(paths: list[str] | None = None) -> list[str]:
    candidates = paths if paths is not None else _changed_paths()
    selected: list[str] = []
    for raw_path in candidates:
        normalized = raw_path.replace("\\", "/")
        if not normalized.endswith(".py"):
            continue
        if not normalized.startswith(RUFF_SCOPES):
            continue
        path = ROOT / normalized
        if path.exists() and path.is_file():
            selected.append(normalized)
    return sorted(dict.fromkeys(selected))


def build_ruff_step() -> StepResult:
    paths = touched_ruff_paths()
    if not paths:
        return StepResult(
            name="scoped ruff",
            status="SKIP",
            detail="no touched Python files under backend/agents/system/tools/dev scripts",
        )
    result = run_command_step(
        "scoped ruff",
        (sys.executable, "-m", "ruff", "check", *paths),
        ROOT,
    )
    if result.status != "FAIL":
        return result
    return StepResult(
        name=result.name,
        status=result.status,
        detail=_ruff_failure_detail(result, target_count=len(paths)),
        command=result.command,
        cwd=result.cwd,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )


def _fetch_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 2.0,
) -> tuple[int, dict[str, Any] | None, str]:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            parsed = None
            try:
                parsed = json.loads(raw) if raw.strip() else None
            except json.JSONDecodeError:
                parsed = None
            return int(response.status), parsed, raw
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        parsed = None
        try:
            parsed = json.loads(raw) if raw.strip() else None
        except json.JSONDecodeError:
            parsed = None
        return int(exc.code), parsed, raw
    except (error.URLError, TimeoutError, OSError) as exc:
        return 0, None, str(exc)


def _health_probe(name: str, url: str) -> StepResult:
    status, payload, raw = _fetch_json(url, timeout=1.5)
    if status == 0:
        return StepResult(name=name, status="SKIP", detail="service is not running")
    if 200 <= status < 300:
        if isinstance(payload, dict) and payload.get("healthy") is False:
            return StepResult(name=name, status="FAIL", detail=f"unhealthy response from {url}")
        return StepResult(name=name, status="PASS", detail=f"HTTP {status} from {url}")
    return StepResult(
        name=name,
        status="FAIL",
        detail=f"HTTP {status} from {url}: {_output_tail(raw, max_lines=5)}",
    )


def _health_probe_any(name: str, urls: tuple[str, ...]) -> StepResult:
    skipped: list[str] = []
    failures: list[StepResult] = []
    for url in urls:
        result = _health_probe(name, url)
        if result.status == "PASS":
            return result
        if result.status == "FAIL":
            failures.append(result)
            continue
        skipped.append(url)
    if failures and skipped:
        first_failure = failures[0]
        return StepResult(
            name=name,
            status="WARN",
            detail=(
                "no healthy frontend candidate found; "
                f"{len(failures)} candidate(s) returned HTTP errors while "
                f"{len(skipped)} candidate(s) were not running; "
                f"first failure: {first_failure.detail}"
            ),
        )
    if failures:
        return failures[0]
    return StepResult(
        name=name,
        status="SKIP",
        detail="service is not running on " + ", ".join(skipped),
    )


def health_probe_steps() -> list[StepResult]:
    return [
        _health_probe_any(
            "frontend health when running",
            (
                "http://127.0.0.1:3000/workspace",
                "http://127.0.0.1:3001/workspace",
                "http://127.0.0.1:3100/workspace",
            ),
        ),
        _health_probe("backend health when running", "http://127.0.0.1:8000/health"),
        _health_probe(
            "engine health when running",
            "http://127.0.0.1:4096/global/health",
        ),
    ]


def _models_for_provider(provider: dict[str, Any]) -> list[str]:
    models = provider.get("models") or {}
    if isinstance(models, dict):
        return sorted(str(model.get("id") or key) for key, model in models.items())
    if isinstance(models, list):
        return sorted(
            str(model.get("id"))
            for model in models
            if isinstance(model, dict) and model.get("id")
        )
    return []


MAX_PROVIDER_SMOKE_ATTEMPTS = 4
PREFERRED_PROVIDER_ORDER = (
    "openai",
    "groq",
    "google",
    "nvidia",
    "mistral",
    "openrouter",
    "xai",
    "together",
)


def _preferred_models_for_provider(
    provider_id: str,
    models: list[str],
    *,
    default_model: str = "",
) -> list[str]:
    preferred_by_provider = {
        "openai": ("gpt-5.5", "gpt-4o-mini", "gpt-5.4", "gpt-5", "gpt-4.1"),
        "nvidia": ("deepseek-ai/deepseek-v3.2", "minimaxai/minimax-m2.7"),
        "groq": ("llama-3.3-70b-versatile", "openai/gpt-oss-120b"),
        "google": ("gemini-3-pro-preview", "gemini-2.5-pro", "gemini-2.5-flash"),
        "mistral": ("mistral-large-latest", "ministral-8b-latest"),
        "openrouter": ("openai/gpt-5", "anthropic/claude-sonnet-4.5"),
        "xai": ("grok-4", "grok-3"),
        "together": ("meta-llama/Llama-3.3-70B-Instruct-Turbo",),
    }
    ordered: list[str] = []
    for preferred in preferred_by_provider.get(provider_id, ()):
        if preferred in models:
            ordered.append(preferred)
    cleaned_default = str(default_model or "").strip()
    if cleaned_default and cleaned_default not in ordered:
        if not models or cleaned_default in models:
            ordered.append(cleaned_default)
    for model in models:
        if model not in ordered:
            ordered.append(model)
    return ordered


def _catalog_default_model(catalog: dict[str, Any], provider_id: str) -> str:
    defaults = catalog.get("default")
    if not isinstance(defaults, dict):
        return ""
    value = defaults.get(provider_id)
    return str(value or "").strip()


def _ordered_connected_provider_ids(
    connected_ids: list[str],
    provider_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    ordered: list[str] = []
    for preferred in PREFERRED_PROVIDER_ORDER:
        if preferred in connected_ids and preferred in provider_by_id:
            ordered.append(preferred)
    for provider_id in connected_ids:
        if provider_id in provider_by_id and provider_id not in ordered:
            ordered.append(provider_id)
    return ordered


def _interleave_provider_candidates(
    per_provider: list[list[tuple[str, str]]],
) -> list[tuple[str, str]]:
    if not per_provider:
        return []
    interleaved: list[tuple[str, str]] = []
    max_depth = max((len(items) for items in per_provider), default=0)
    for index in range(max_depth):
        for items in per_provider:
            if index < len(items):
                interleaved.append(items[index])
    return interleaved


def _provider_model_candidates(
    catalog: dict[str, Any],
    requested: str | None,
) -> list[tuple[str, str]]:
    providers = catalog.get("all")
    connected = catalog.get("connected")
    if not isinstance(providers, list) or not isinstance(connected, list):
        return []

    provider_by_id: dict[str, dict[str, Any]] = {}
    for provider in providers:
        if not isinstance(provider, dict):
            continue
        provider_id = str(provider.get("id") or provider.get("providerID") or "").strip()
        if provider_id:
            provider_by_id[provider_id] = provider

    connected_ids = [str(provider_id) for provider_id in connected]
    if requested:
        provider_id, _, model_id = requested.partition("/")
        if (
            provider_id
            and model_id
            and provider_id in provider_by_id
            and provider_id in connected_ids
        ):
            return [(provider_id, model_id)]
        return []

    per_provider: list[list[tuple[str, str]]] = []
    for provider_id in _ordered_connected_provider_ids(connected_ids, provider_by_id):
        provider = provider_by_id.get(provider_id)
        if provider is None:
            continue
        models = _models_for_provider(provider)
        ordered_models = _preferred_models_for_provider(
            provider_id,
            models,
            default_model=_catalog_default_model(catalog, provider_id),
        )
        if ordered_models:
            per_provider.append([(provider_id, model_id) for model_id in ordered_models])

    deduped: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for candidate in _interleave_provider_candidates(per_provider):
        if candidate in seen:
            continue
        seen.add(candidate)
        deduped.append(candidate)
    return deduped


def provider_respond_smoke(requested_model: str | None = None) -> StepResult:
    query = parse.urlencode({"directory": str(ROOT)})
    status, catalog, raw = _fetch_json(
        f"http://127.0.0.1:4096/provider?{query}",
        timeout=2.0,
    )
    if status == 0:
        return StepResult(
            name="provider respond smoke",
            status="SKIP",
            detail="engine is not running",
        )
    if not (200 <= status < 300) or not isinstance(catalog, dict):
        return StepResult(
            name="provider respond smoke",
            status="FAIL",
            detail=f"provider catalog failed with HTTP {status}: {_output_tail(raw, max_lines=5)}",
        )

    candidates = _provider_model_candidates(catalog, requested_model)
    if not candidates:
        return StepResult(
            name="provider respond smoke",
            status="SKIP",
            detail="no connected provider credentials reported by the engine",
        )

    failures: list[str] = []
    for attempt, (provider_id, model_id) in enumerate(
        candidates[:MAX_PROVIDER_SMOKE_ATTEMPTS],
        start=1,
    ):
        chat_status, payload, chat_raw = _fetch_json(
            "http://127.0.0.1:4096/provider/chat",
            method="POST",
            payload={
                "providerID": provider_id,
                "modelID": model_id,
                "messages": [{"role": "user", "content": "Reply with exactly: pong"}],
                "maxOutputTokens": 16,
                "temperature": 0,
                "timeoutSeconds": 30,
                "sessionID": "forge-beta-release-gate",
            },
            timeout=35.0,
        )
        if (
            200 <= chat_status < 300
            and isinstance(payload, dict)
            and str(payload.get("text", "")).strip()
        ):
            detail = f"{provider_id}/{model_id} returned non-empty text"
            if attempt > 1:
                detail += f" after {attempt} attempts"
            return StepResult(
                name="provider respond smoke",
                status="PASS",
                detail=detail,
            )
        failures.append(
            f"{provider_id}/{model_id} HTTP {chat_status}: "
            f"{_output_tail(chat_raw, max_lines=3)}"
        )

    rendered_failures = "; ".join(failures[:3])
    if len(failures) > 3:
        rendered_failures += f"; +{len(failures) - 3} more"
    return StepResult(
        name="provider respond smoke",
        status="FAIL",
        detail=(
            "all provider smoke candidate(s) failed: "
            + (rendered_failures or "no chat response attempted")
        ),
    )


def workspace_browser_smoke_step(npm_bin: str) -> StepResult:
    config = WEB_ROOT / "playwright.config.ts"
    spec = WEB_ROOT / "e2e" / "workspace.spec.ts"
    if not config.exists() or not spec.exists():
        return StepResult(
            name="workspace browser smoke",
            status="SKIP",
            detail="Playwright workspace setup is not present",
        )
    return run_command_step(
        "workspace browser smoke",
        (npm_bin, "run", "e2e", "--", "workspace.spec.ts"),
        WEB_ROOT,
        extra_env={**DEFAULT_FRONTEND_ENV, "CI": "1"},
    )


def required_command_steps(
    *,
    skip_browser_smoke: bool,
) -> list[StepResult]:
    npm_bin = _npm()
    steps = [
        run_command_step(
            "frontend typecheck",
            (npm_bin, "run", "typecheck"),
            WEB_ROOT,
            extra_env=DEFAULT_FRONTEND_ENV,
        ),
        run_command_step(
            "focused workspace frontend tests",
            (npm_bin, "run", "test", "--", *FRONTEND_WORKSPACE_TARGETS),
            WEB_ROOT,
            extra_env=DEFAULT_FRONTEND_ENV,
        ),
        run_command_step(
            "focused backend workspace/provider/runtime tests",
            (sys.executable, "-m", "pytest", "-q", *BACKEND_WORKSPACE_TARGETS),
            ROOT,
        ),
        build_ruff_step(),
    ]
    if skip_browser_smoke:
        steps.append(
            StepResult(
                name="workspace browser smoke",
                status="SKIP",
                detail="skipped by --skip-browser-smoke",
            )
        )
    else:
        steps.append(workspace_browser_smoke_step(npm_bin))
    return steps


def build_report(results: list[StepResult], command: str) -> str:
    failed = [result for result in results if result.status == "FAIL"]
    status = "failed" if failed else "passed"
    lines = [
        "# Forge Beta Release Gate",
        "",
        f"- Generated: `{_utc_now()}`",
        f"- Status: `{status}`",
        f"- Command: `{command}`",
        "",
        "## Checks",
        "",
        "| Step | Status | Detail |",
        "| --- | --- | --- |",
    ]
    for result in results:
        detail = result.detail.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {result.name} | `{result.status}` | {detail} |")

    lines.extend(["", "## Verifies", ""])
    lines.extend(f"- {item}" for item in GATE_VERIFIES)

    lines.extend(["", "## Does Not Verify", ""])
    lines.extend(f"- {item}" for item in GATE_DOES_NOT_VERIFY)

    ruff_result = next((result for result in results if result.name == "scoped ruff"), None)
    if ruff_result is not None and ruff_result.status == "FAIL":
        output = "\n".join(
            part for part in (ruff_result.stdout, ruff_result.stderr) if part
        )
        files = _ruff_error_files(output)
        lines.extend(
            [
                "",
                "## Ruff Failure Scope",
                "",
                "- Scoped Ruff runs only over changed or untracked Python files under the release-gate runtime scopes.",
                "- A failure here is still a beta blocker, but it is dirty-tree scoped and does not prove every issue was introduced by this run.",
            ]
        )
        if files:
            preview = ", ".join(files[:12])
            if len(files) > 12:
                preview += f", +{len(files) - 12} more"
            lines.append(f"- Ruff reported files: {preview}")

    lines.extend(["", "## Commands", ""])
    for result in results:
        if not result.command:
            continue
        lines.extend(
            [
                f"### {result.name}",
                "",
                f"- Cwd: `{_relative(result.cwd)}`",
                f"- Exit code: `{result.returncode}`",
                f"- Command: `{' '.join(result.command)}`",
                "",
            ]
        )
        if result.status == "FAIL":
            output = "\n".join(
                part
                for part in (
                    _output_tail(result.stdout),
                    _output_tail(result.stderr),
                )
                if part.strip()
            ).strip()
            lines.extend(
                [
                    "```text",
                    output or "(no output)",
                    "```",
                    "",
                ]
            )
    return "\n".join(lines).rstrip() + "\n"


def print_summary(results: list[StepResult], report_path: Path | None) -> None:
    def safe_print(text: str = "") -> None:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        printable = str(text).encode(encoding, errors="replace").decode(
            encoding,
            errors="replace",
        )
        print(printable)

    safe_print("\nForge beta release gate")
    for result in results:
        safe_print(f"{result.status:>4}  {result.name}: {result.detail}")
        if result.status == "FAIL":
            output = "\n".join(
                part
                for part in (
                    _output_tail(result.stdout, max_lines=25),
                    _output_tail(result.stderr, max_lines=25),
                )
                if part.strip()
            ).strip()
            if output:
                safe_print(output)
    failed = [result for result in results if result.status == "FAIL"]
    safe_print(f"\nStatus: {'FAILED' if failed else 'PASSED'}")
    if report_path is not None:
        safe_print(f"Report: {_relative(report_path)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the local Forge beta release gate for workspace launch readiness."
    )
    parser.add_argument(
        "--skip-browser-smoke",
        action="store_true",
        help="Skip the Playwright /workspace smoke check.",
    )
    parser.add_argument(
        "--skip-provider-smoke",
        action="store_true",
        help="Skip the live provider respond smoke check.",
    )
    parser.add_argument(
        "--provider-smoke-model",
        help="Optional provider/model token to use for the provider smoke, e.g. openai/gpt-5.5.",
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_REPORT_PATH),
        help="Where to write the markdown release-gate report.",
    )
    parser.add_argument(
        "--no-write-report",
        action="store_true",
        help="Run the gate without writing the markdown report.",
    )
    args = parser.parse_args(argv)

    results: list[StepResult] = [
        check_git_dirty_status(),
        check_secret_diff(),
        *health_probe_steps(),
        *required_command_steps(skip_browser_smoke=bool(args.skip_browser_smoke)),
    ]
    if args.skip_provider_smoke:
        results.append(
            StepResult(
                name="provider respond smoke",
                status="SKIP",
                detail="skipped by --skip-provider-smoke",
            )
        )
    else:
        results.append(provider_respond_smoke(args.provider_smoke_model))

    report_path = None
    if not args.no_write_report:
        report_path = Path(args.report_path).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        command = "python harness/fora/scripts/verify.py --only-forge-beta-release-gate"
        report_path.write_text(build_report(results, command), encoding="utf-8")

    print_summary(results, report_path)
    return 1 if any(result.status == "FAIL" for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
