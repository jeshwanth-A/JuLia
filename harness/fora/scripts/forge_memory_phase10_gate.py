from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = ROOT / "harness" / "fora" / "frontend"
REPORT_PATH = ROOT / "extra" / "reports" / "forge-memory-phase10-gate-latest.md"

PYTEST_FILES = [
    "harness/fora/tests/test_memory_service_phase1.py",
    "harness/fora/tests/test_memory_context_builder_phase2.py",
    "harness/fora/tests/test_memory_service_phase3.py",
    "harness/fora/tests/test_memory_compaction_phase5.py",
    "harness/fora/tests/test_memory_extraction_phase6.py",
    "harness/fora/tests/test_memory_phase10_gate.py",
]

PYTHON_SCOPE = [
    "dev/backend/services/memory_service.py",
    "dev/backend/services/memory_context_builder.py",
    "dev/backend/services/memory_compaction.py",
    "dev/backend/services/memory_extraction.py",
    "dev/backend/routers/memory.py",
    "harness/fora/tests/test_memory_phase10_gate.py",
    "harness/fora/scripts/forge_memory_phase10_gate.py",
]

FRONTEND_TEST_FILES = [
    "src/components/workspace/MemoryManager.test.tsx",
    "src/components/workspace/AgentChatPanel.test.tsx",
    "src/components/workspace/QueryBar.test.tsx",
]


@dataclass(frozen=True)
class GateStep:
    name: str
    command: list[str]
    cwd: Path


@dataclass(frozen=True)
class GateResult:
    step: GateStep
    code: int
    output: str


def _npm() -> str:
    candidates = ["npm.cmd", "npm"] if os.name == "nt" else ["npm"]
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError("npm executable was not found on PATH.")


def _steps() -> list[GateStep]:
    npm = _npm()
    return [
        GateStep(
            "Backend memory phase pack",
            [sys.executable, "-m", "pytest", *PYTEST_FILES, "-q"],
            ROOT,
        ),
        GateStep(
            "Scoped memory ruff",
            [sys.executable, "-m", "ruff", "check", *PYTHON_SCOPE],
            ROOT,
        ),
        GateStep(
            "Scoped memory py_compile",
            [sys.executable, "-m", "py_compile", *PYTHON_SCOPE],
            ROOT,
        ),
        GateStep(
            "Frontend Memory Manager pack",
            [npm, "run", "test", "--", *FRONTEND_TEST_FILES],
            WEB_ROOT,
        ),
        GateStep("Frontend typecheck", [npm, "run", "typecheck"], WEB_ROOT),
    ]


def _run_step(step: GateStep) -> GateResult:
    env = dict(os.environ)
    if step.command[:3] == [sys.executable, "-m", "pytest"]:
        env.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    print(f"\n==> {step.name}")
    print(f"    {' '.join(step.command)} (cwd={step.cwd})")
    completed = subprocess.run(
        step.command,
        cwd=str(step.cwd),
        env=env,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = _plain_output((completed.stdout or "") + (completed.stderr or ""))
    if output:
        sys.stdout.write(output)
        if not output.endswith("\n"):
            sys.stdout.write("\n")
    status = "passed" if completed.returncode == 0 else "failed"
    print(f"{step.name}: {status}")
    return GateResult(step=step, code=completed.returncode, output=output)


def _clip(value: str, *, limit: int = 4000) -> str:
    text = value.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n... clipped ..."


def _plain_output(value: str) -> str:
    normalized = (
        value.replace("\u2713", "PASS")
        .replace("\u2717", "FAIL")
        .replace("\u00d7", "x")
    )
    return normalized.encode("ascii", errors="replace").decode("ascii")


def _write_report(results: list[GateResult]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    status = "PASS" if all(result.code == 0 for result in results) else "FAIL"
    lines = [
        "# Forge Memory Phase 10 Gate",
        "",
        f"- Generated: `{datetime.now(timezone.utc).replace(microsecond=0).isoformat()}`",
        f"- Status: `{status}`",
        "",
        "## Steps",
        "",
    ]
    for result in results:
        step_status = "PASS" if result.code == 0 else "FAIL"
        command = " ".join(result.step.command)
        lines.extend(
            [
                f"### {result.step.name}",
                "",
                f"- Status: `{step_status}`",
                f"- Command: `{command}`",
                f"- CWD: `{result.step.cwd}`",
                "",
            ]
        )
        output = _clip(result.output)
        if output:
            lines.extend(["```text", output, "```", ""])
    REPORT_PATH.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"\nWrote {REPORT_PATH.relative_to(ROOT)}")


def main() -> int:
    results: list[GateResult] = []
    for step in _steps():
        result = _run_step(step)
        results.append(result)
        if result.code != 0:
            break
    _write_report(results)
    if all(result.code == 0 for result in results):
        print("\nForge memory Phase 10 gate passed.")
        return 0
    print("\nForge memory Phase 10 gate failed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
