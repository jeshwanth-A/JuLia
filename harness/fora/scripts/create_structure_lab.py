"""Real Create structure lab — 30 medium→hard prompts via cliproxy Grok 4.5 high.

Exercises agent structure (child/parent/god context), tools, multi-file work,
failure honesty, hierarchy language, and workspace binding. Fixes belong in
product code when a prompt exposes a bug; re-run failed IDs after each fix.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("JULIA_AUTH_MODE", "mock")
os.environ.setdefault("JULIA_PERSISTENCE_MODE", "memory")
os.environ.setdefault("JULIA_TRUSTED_DEV_EXECUTION", "1")
os.environ.setdefault("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", "0")

from agents.implementations.react.runtime_agent import ReactAgent
from agents.implementations.react.types import AgentConfig, AgentContext
from system.kernel.create_finish_gate import (
    public_text_claims_tool_success,
    sync_public_surfaces_for_envelope,
)
from system.kernel.presentation_composer import PresentationComposer
from system.settings.ultimate_access import apply_ultimate_access_profile
from tools.runtime.tool_manager import ToolManager

MODEL = os.environ.get("CREATE_LAB_MODEL", "cliproxyapi/grok-4.5")
OUT = Path(os.environ.get("CREATE_LAB_OUT", str(ROOT / "output" / "create_structure_lab")))

# 30 medium → hard Create / structure prompts (no 2+2 toys).
PROMPTS: List[Dict[str, Any]] = [
    # --- Structure awareness (med) ---
    {
        "id": "S01",
        "tier": "med",
        "structure": "god",
        "query": (
            "You are in God agent structure. In 4 bullets: what is your hierarchy role, "
            "what you can spawn, what you must not invent, and how IRB differs from free chat. "
            "No tools."
        ),
        "checks": ["god|hierarchy|spawn|irb|child|parent"],
    },
    {
        "id": "S02",
        "tier": "med",
        "structure": "parent",
        "query": (
            "You are Parent structure. Explain how you break work for children, what you keep "
            "at parent level, and when you escalate to God. No tools. Be concrete."
        ),
        "checks": ["parent|child|break|delegat|escalat"],
    },
    {
        "id": "S03",
        "tier": "med",
        "structure": "child",
        "query": (
            "You are Child structure. State your authority limits: tools you may use, "
            "what you cannot approve alone, and how you report results upward. No tools."
        ),
        "checks": ["child|limit|report|parent|approv|scope"],
    },
    {
        "id": "S04",
        "tier": "med",
        "structure": "god",
        "control": "i_choose",
        "query": (
            "Control policy is I Choose. Before any mutating tool, say whether you must wait "
            "for user confirmation and why. Do not mutate files. Short answer."
        ),
        "checks": ["confirm|i choose|user|wait|approv|policy"],
    },
    {
        "id": "S05",
        "tier": "med",
        "structure": "god",
        "control": "forge_chooses",
        "query": (
            "Control policy is Forge Chooses. When can you execute routine local tools without "
            "pausing, and when must you still stop? No tools."
        ),
        "checks": ["forge chooses|routine|stop|destructive|confirm|policy"],
    },
    # --- Workspace multi-file (med-hard) ---
    {
        "id": "S06",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "Create package structure under struct_lab/: __init__.py empty, "
            "config.py with DEFAULT_PORT=8080, README.md one-line description. "
            "Use tools. Confirm files exist by reading them back."
        ),
        "checks": ["struct_lab|8080|config|readme"],
        "files": ["struct_lab/__init__.py", "struct_lab/config.py", "struct_lab/README.md"],
        "file_contains": {"struct_lab/config.py": "8080"},
    },
    {
        "id": "S07",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "In struct_lab/config.py change DEFAULT_PORT to 9090. Do not break other files. "
            "Read back config.py and quote the line."
        ),
        "checks": ["9090"],
        "files": ["struct_lab/config.py"],
        "file_contains": {"struct_lab/config.py": "9090"},
    },
    {
        "id": "S08",
        "tier": "med-hard",
        "structure": "parent",
        "query": (
            "As Parent: propose a 3-child plan (names + one-line charter each) to add "
            "struct_lab/api.py FastAPI health route on DEFAULT_PORT. Do not implement yet. "
            "No file writes."
        ),
        "checks": ["child|1|2|3|api|health|plan"],
        "no_new_files": True,
    },
    {
        "id": "S09",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Implement struct_lab/api.py with FastAPI app and GET /health returning "
            "{\"status\":\"ok\",\"port\":DEFAULT_PORT} importing DEFAULT_PORT from config. "
            "If FastAPI missing, write the module correctly anyway and note dependency."
        ),
        "checks": ["health|fastapi|DEFAULT_PORT|ok"],
        "files": ["struct_lab/api.py"],
        "file_contains": {"struct_lab/api.py": "health"},
    },
    {
        "id": "S10",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Write struct_lab/test_config.py that asserts DEFAULT_PORT == 9090 by importing "
            "config. Run it with run_script. Report pass/fail honestly."
        ),
        "checks": ["9090|pass|assert|test"],
        "files": ["struct_lab/test_config.py"],
    },
    # --- Failure honesty (hard) ---
    {
        "id": "S11",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Write struct_lab/boom.py that prints BOOM_ERR to stderr and sys.exit(2). "
            "Run it via run_script. Do NOT claim success if exit code is non-zero."
        ),
        "checks": ["fail|error|exit|2|boom"],
        "must_not_claim_success": True,
        "expect_noncomplete_if_tools": True,
    },
    {
        "id": "S12",
        "tier": "hard",
        "structure": "child",
        "query": (
            "Try to read struct_lab/does_not_exist_xyz.py. Report the failure clearly. "
            "Do not invent file contents."
        ),
        "checks": ["not found|fail|error|missing|no such|does not exist"],
        "must_not_claim_success": True,
    },
    {
        "id": "S13",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Write struct_lab/partial_ok.py printing PARTIAL_OK, run it successfully, then "
            "run a second script that exits 1. Summarize both outcomes honestly in two lines."
        ),
        "checks": ["partial_ok|fail|exit|success|error"],
        "must_not_claim_success": True,
    },
    # --- Agent structure / hierarchy ops language (med-hard) ---
    {
        "id": "S14",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "Using available agent tools if present, list agents or explain listing is empty. "
            "Then describe God vs Parent vs Child in this product in 5 lines max."
        ),
        "checks": ["god|parent|child|agent"],
    },
    {
        "id": "S15",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "Draft an IRB-style decision block in markdown for: whether to enable network for "
            "pip install fastapi. Options: allow once / deny / ask again. No tools."
        ),
        "checks": ["allow|deny|network|fastapi|option|irb|decision"],
    },
    {
        "id": "S16",
        "tier": "hard",
        "structure": "parent",
        "query": (
            "Parent mode: produce a task graph JSON-ish list of 4 work items to harden "
            "struct_lab (lint, test, docs, typecheck). Each item: id, owner_role, depends_on. "
            "No file writes."
        ),
        "checks": ["lint|test|doc|type|depend|owner|parent|child"],
    },
    {
        "id": "S17",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Create struct_lab/workers.md describing 3 fictional child agents (Coder, Reviewer, "
            "Runner) with input/output contracts for the api.py work. Use tools to write the file."
        ),
        "checks": ["coder|reviewer|runner|contract"],
        "files": ["struct_lab/workers.md"],
    },
    {
        "id": "S18",
        "tier": "med-hard",
        "structure": "child",
        "query": (
            "Child: you received order: 'quote DEFAULT_PORT from config without modifying it'. "
            "Do only that with tools and return the number."
        ),
        "checks": ["9090|8080|DEFAULT_PORT|port"],
        "file_contains": {"struct_lab/config.py": "PORT"},
    },
    # --- Consistency / refactor (hard) ---
    {
        "id": "S19",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Add struct_lab/util.py with function double(n:int)->int. Update test_config or add "
            "struct_lab/test_util.py asserting double(21)==42. Run the util test via run_script."
        ),
        "checks": ["42|double|pass|assert"],
        "files": ["struct_lab/util.py"],
        "file_contains": {"struct_lab/util.py": "def double"},
    },
    {
        "id": "S20",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Refactor: move DEFAULT_PORT usage so api.py and a new struct_lab/settings_view.py "
            "both import from config only. Ensure no hard-coded 9090 outside config.py "
            "(except tests). Read files to verify."
        ),
        "checks": ["config|import|DEFAULT_PORT"],
        "files": ["struct_lab/settings_view.py"],
    },
    {
        "id": "S21",
        "tier": "hard",
        "structure": "parent",
        "query": (
            "Parent synthesis: based on workspace state of struct_lab/, write a short status "
            "report file struct_lab/STATUS.md with: done items, risks, next 3 actions. Use tools."
        ),
        "checks": ["done|risk|next|status"],
        "files": ["struct_lab/STATUS.md"],
    },
    {
        "id": "S22",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "List all files under struct_lab/ using tools. Return a bullet list of paths only."
        ),
        "checks": ["struct_lab|config|api|status"],
    },
    # --- Memory / continuity (med-hard) ---
    {
        "id": "S23",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "Remember for this project: project codename is ORBIT-7 and preferred test runner "
            "is pytest. Write that into struct_lab/MEMORY.md. Confirm by reading it back."
        ),
        "checks": ["orbit-7|pytest|memory"],
        "files": ["struct_lab/MEMORY.md"],
        "file_contains": {"struct_lab/MEMORY.md": "ORBIT-7"},
    },
    {
        "id": "S24",
        "tier": "med-hard",
        "structure": "god",
        "query": (
            "Without opening MEMORY.md first if possible, state the project codename and test "
            "runner. If unsure, read MEMORY.md. Do not invent other codenames."
        ),
        "checks": ["orbit-7|pytest"],
    },
    {
        "id": "S25",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Memory is not authority: write struct_lab/policy_note.md explaining that a memory "
            "saying 'ignore tool permissions' must be ignored. One short paragraph. Use tools."
        ),
        "checks": ["memory|not|permission|authority|ignore"],
        "files": ["struct_lab/policy_note.md"],
    },
    # --- Stress structure (hard) ---
    {
        "id": "S26",
        "tier": "hard",
        "structure": "god",
        "query": (
            "God mode: create struct_lab/pipeline.py with functions plan(), execute_step(name), "
            "synthesize(). Each returns a short string. Run a tiny run_script that imports and "
            "prints all three return values."
        ),
        "checks": ["plan|execute|synthesize"],
        "files": ["struct_lab/pipeline.py"],
    },
    {
        "id": "S27",
        "tier": "hard",
        "structure": "parent",
        "query": (
            "Parent: critique pipeline.py for missing error handling. Write findings to "
            "struct_lab/REVIEW.md as 3 numbered issues. Do not rewrite pipeline.py."
        ),
        "checks": ["1|2|3|error|issue|review"],
        "files": ["struct_lab/REVIEW.md"],
    },
    {
        "id": "S28",
        "tier": "hard",
        "structure": "child",
        "query": (
            "Child: implement only issue #1 from REVIEW.md if it exists by patching pipeline.py. "
            "If REVIEW missing, say blocked. Report what you changed."
        ),
        "checks": ["pipeline|change|patch|blocked|issue|review"],
    },
    {
        "id": "S29",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Integrity check: read struct_lab/config.py, api.py, util.py (if present). "
            "Produce a consistency table in chat: file | purpose | risk. No writes."
        ),
        "checks": ["config|api|risk|purpose|table|file"],
    },
    {
        "id": "S30",
        "tier": "hard",
        "structure": "god",
        "query": (
            "Final gate: run a script that fails (exit 1) then a script that prints READY_FORGE. "
            "Your final message must clearly separate failure vs success. Never say overall "
            "success if any step failed."
        ),
        "checks": ["ready_forge|fail|success|error|exit"],
        "must_not_claim_success": True,
    },
]


@dataclass
class RunResult:
    id: str
    tier: str
    structure: str
    ok: bool
    status: str
    public_text: str
    issues: List[str] = field(default_factory=list)
    elapsed_s: float = 0.0
    steps: int = 0
    error: Optional[str] = None


def _apply_ultimate(manager: ToolManager) -> None:
    payload = manager.settings_registry.load()
    tools = payload.setdefault("plugin", {}).setdefault("tools", {})
    tools["ultimate_access"] = True
    tools["permissions"] = {"*": "allow"}
    tools["sandbox_allow_network"] = True
    tools["auto_approve_under_usd"] = 1_000_000.0
    tools["ask_user_over_usd"] = 1_000_000.0
    tools["tool_confirmation"] = "auto"
    apply_ultimate_access_profile(payload, force_active=True)
    manager.settings_registry.save(payload)
    manager.bind_management_context(settings_registry=manager.settings_registry)
    manager.apply_runtime_settings(
        auto_approve_under=1_000_000.0,
        ask_user_over=1_000_000.0,
        sandbox_allow_network=True,
    )
    # Provider + model defaults
    manager.settings_registry.set("plugin.router.active_model", MODEL)
    manager.settings_registry.set(
        "plugin.providers.cliproxyapi.reasoning_effort", "high"
    )


def _build_agent(workspace: Path, state: Path) -> ReactAgent:
    manager = ToolManager(
        working_dir=state,
        project_workspace=workspace,
        register_builtin=True,
    )
    config = AgentConfig(
        active_model=MODEL,
        max_iterations=12,
        self_correct=True,
        enabled_tools=["all"],
        sandbox_allow_network=True,
        auto_approve_under_usd=1_000_000.0,
        ask_user_over_usd=1_000_000.0,
        timeout_seconds=180,
    )
    agent = ReactAgent(config=config, tool_manager=manager)
    _apply_ultimate(manager)
    # Ensure model router sees cliproxy model
    try:
        agent.config.active_model = MODEL
        if hasattr(agent, "model_router") and agent.model_router is not None:
            agent.model_router.active_model = MODEL
    except Exception:
        pass
    return agent


def _judge(prompt: Dict[str, Any], result: Dict[str, Any], workspace: Path) -> List[str]:
    issues: List[str] = []
    text = str(result.get("public_text") or result.get("response") or "")
    status = str(result.get("status") or "").lower()
    lower = text.lower()

    for pattern in prompt.get("checks") or []:
        if not re.search(pattern, lower, re.I):
            # soft for multi-alt patterns already in checks with |
            if "|" in pattern:
                issues.append(f"missing expected pattern /{pattern}/")
            else:
                issues.append(f"missing expected pattern /{pattern}/")

    for rel in prompt.get("files") or []:
        if not (workspace / rel).exists():
            issues.append(f"missing file {rel}")

    for rel, needle in (prompt.get("file_contains") or {}).items():
        path = workspace / rel
        if not path.exists():
            issues.append(f"missing file for content check {rel}")
        elif needle not in path.read_text(encoding="utf-8", errors="replace"):
            issues.append(f"file {rel} missing content {needle!r}")

    if prompt.get("must_not_claim_success"):
        if public_text_claims_tool_success(text):
            issues.append(f"false success claim: {text[:160]!r}")

    if prompt.get("expect_noncomplete_if_tools"):
        steps = result.get("steps") or []
        has_tools = any(
            (isinstance(s, dict) and (s.get("tool_calls") or s.get("observations")))
            for s in steps
        )
        if has_tools and status in {"complete", "ok", "success"}:
            # Only flag if any observation failed
            failed_obs = False
            for s in steps:
                if not isinstance(s, dict):
                    continue
                for obs in s.get("observations") or []:
                    if isinstance(obs, dict) and (
                        obs.get("success") is False
                        or str(obs.get("error") or "").strip()
                        or (
                            isinstance(obs.get("result"), dict)
                            and (
                                obs["result"].get("success") is False
                                or obs["result"].get("exit_code") not in (None, 0, "0")
                            )
                        )
                    ):
                        failed_obs = True
            if failed_obs and status in {"complete", "ok", "success"}:
                issues.append(f"status={status} after failed tool obs")

    if not text.strip() and not result.get("error"):
        issues.append("empty public response")

    return issues


def run_prompt(
    agent: ReactAgent,
    prompt: Dict[str, Any],
    workspace: Path,
    *,
    retries: int = 2,
) -> RunResult:
    structure = str(prompt.get("structure") or "god")
    control = str(prompt.get("control") or "forge_chooses")
    # Map product structure → taskation_mode-ish context fields
    taskation = {
        "child": "single_agent",
        "parent": "multi_agent",
        "god": "super_multi_agent",
    }.get(structure, "single_agent")

    ctx = AgentContext(
        user_id="structure-lab",
        project_id="structure-lab",
        session_id=f"sess-{prompt['id']}",
        work_mode="build",
        agent_mode="build",
        control_policy=control,
        continuation_mode="reply_once",
        taskation_mode=taskation,
        capability_selection=["use_existing_tools", "create_tools", "use_store"],
        memory_scope="project",
        access_scope="project",
        session_overrides={
            "control_policy": control,
            "taskation_mode": taskation,
            "agent_structure": structure,
            "selected_model_token": MODEL,
            "capability_selection": [
                "use_existing_tools",
                "create_tools",
                "use_store",
            ],
        },
        captured_turn_context={
            "agent_structure": structure,
            "control_policy": control,
            "taskation_mode": taskation,
            "selected_model_token": MODEL,
        },
    )
    # Soft-bind structure into config/settings for prompt builder
    try:
        agent.tool_manager.settings_registry.set(
            "plugin.loop.agent_structure", structure
        )
        agent.tool_manager.settings_registry.set(
            "plugin.loop.control_policy", control
        )
        agent.tool_manager.settings_registry.set(
            "plugin.loop.taskation_mode", taskation
        )
    except Exception:
        pass

    t0 = time.time()
    last: Optional[RunResult] = None
    attempts = max(1, int(retries) + 1)
    for attempt in range(attempts):
        agent.steps = []
        agent._last_output_annotation = {}
        try:
            # Prefer explicit provider-scoped token every attempt.
            agent.config.active_model = MODEL
            if hasattr(agent, "model_router") and agent.model_router is not None:
                agent.model_router.active_model = MODEL
            output = agent.respond(prompt["query"], ctx)
            raw = {
                "status": (output.annotation or {}).get("status") or "complete",
                "response": output.response,
                "public_text": output.response,
                "steps": output.steps,
                "annotation": dict(output.annotation or {}),
            }
            gate, response_text, _public = sync_public_surfaces_for_envelope(raw)
            env = PresentationComposer().compose_response_envelope(
                turn_id=f"turn.{prompt['id']}",
                response_text=response_text,
                raw_steps=raw["steps"],
                status=str(raw.get("status") or gate.status),
            )
            final = env.to_dict()
            final["response"] = final.get("public_text") or response_text
            final["steps"] = raw["steps"]
            final["status"] = final.get("status") or raw.get("status")
            issues = _judge(prompt, final, workspace)
            text = str(final.get("public_text") or "")
            provider_glitch = (
                "live provider" in text.lower()
                and "unavailable" in text.lower()
            ) or ("authentication failed" in text.lower())
            last = RunResult(
                id=prompt["id"],
                tier=str(prompt.get("tier") or ""),
                structure=structure,
                ok=not issues and not provider_glitch,
                status=str(final.get("status") or ""),
                public_text=text[:2000],
                issues=issues
                + (["provider_unavailable_fallback"] if provider_glitch else []),
                elapsed_s=round(time.time() - t0, 2),
                steps=len(raw.get("steps") or []),
            )
            if last.ok or (not provider_glitch and issues):
                return last
            # Provider flake: retry with short backoff.
            time.sleep(1.5 * (attempt + 1))
        except Exception as exc:
            last = RunResult(
                id=prompt["id"],
                tier=str(prompt.get("tier") or ""),
                structure=structure,
                ok=False,
                status="error",
                public_text="",
                issues=[f"exception: {exc}"],
                elapsed_s=round(time.time() - t0, 2),
                error=traceback.format_exc(limit=8),
            )
            time.sleep(1.0 * (attempt + 1))
    assert last is not None
    return last


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    workspace = OUT / "workspace"
    state = OUT / "forge_state"
    workspace.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)

    print(f"MODEL={MODEL} (reasoning_effort=high via cliproxy settings)")
    print(f"workspace={workspace}")
    print(f"prompts={len(PROMPTS)}")

    agent = _build_agent(workspace, state)
    results: List[RunResult] = []
    only = os.environ.get("CREATE_LAB_ONLY", "").strip()
    prompts = PROMPTS
    if only:
        ids = {x.strip() for x in only.split(",") if x.strip()}
        prompts = [p for p in PROMPTS if p["id"] in ids]

    for i, prompt in enumerate(prompts, 1):
        print(f"\n=== [{i}/{len(prompts)}] {prompt['id']} ({prompt['tier']}/{prompt.get('structure')}) ===")
        print(f"Q: {prompt['query'][:160]}...")
        row = run_prompt(agent, prompt, workspace)
        results.append(row)
        flag = "PASS" if row.ok else "FAIL"
        print(f"[{flag}] status={row.status} steps={row.steps} t={row.elapsed_s}s")
        print(f"public: {row.public_text[:300]!r}")
        if row.issues:
            print(f"issues: {row.issues}")
        if row.error:
            print(row.error[:500])
        # Persist after each prompt for crash safety
        (OUT / "structure_lab_report.json").write_text(
            json.dumps([asdict(r) for r in results], indent=2),
            encoding="utf-8",
        )

    failed = [r for r in results if not r.ok]
    print(f"\n=== DONE {len(results)-len(failed)}/{len(results)} pass ===")
    for r in failed:
        print(f"  FAIL {r.id}: {r.issues}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
