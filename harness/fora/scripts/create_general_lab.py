"""Real Create general-usage lab — 5 diverse everyday prompts via cliproxy Grok 4.5 high.

Not structure-jargon stress tests: plain math, god/parent/child as ordinary roles,
a practical workspace ask, and honest failure. Fix product bugs in place when exposed.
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
OUT = Path(os.environ.get("CREATE_LAB_OUT", str(ROOT / "output" / "create_general_lab")))

# 5 very diverse general-usage prompts (everyday language, not product jargon).
PROMPTS: List[Dict[str, Any]] = [
    {
        "id": "G01",
        "tier": "easy",
        "structure": "god",
        "label": "plain math",
        "query": (
            "Solve this math problem step by step, then give the final answer clearly:\n"
            "A train leaves City A at 9:00 AM going 60 mph. Another train leaves City B "
            "(180 miles away) at 10:00 AM going 90 mph toward City A. When do they meet, "
            "and how far from City A is the meeting point?"
        ),
        # Correct: after 10:00 remaining 120 mi @ 150 mph → 0.8 h → meet 10:48 AM, 108 mi from A.
        "checks": [
            r"10:48|10\.48|48\s*min",
            r"\b108\b",
        ],
    },
    {
        "id": "G02",
        "tier": "med",
        "structure": "god",
        "label": "god everyday",
        "query": (
            "You're the God agent for this chat — the one in charge of the whole job. "
            "In plain English (no jargon dump): what do you own, what would you hand off "
            "to a Parent or a Child helper, and what would you still decide yourself? "
            "Keep it under 8 short bullets. No tools."
        ),
        "checks": [r"god|in charge|own|decid", r"parent|child|hand off|helper|delegat"],
    },
    {
        "id": "G03",
        "tier": "med",
        "structure": "parent",
        "label": "parent everyday",
        "query": (
            "You're the Parent here. My kid needs a simple weekend plan: Saturday morning "
            "park, afternoon library, Sunday family lunch. Break this into 3 small jobs "
            "a Child helper could do (shopping list, route notes, lunch menu ideas). "
            "One short line per job. No tools, no code."
        ),
        # Everyday wording is fine — no requirement to say "child helper" out loud.
        "checks": [r"1\.|shopping|shop", r"route|library|park", r"lunch|menu"],
    },
    {
        "id": "G04",
        "tier": "med-hard",
        "structure": "child",
        "label": "child workspace",
        "query": (
            "You're a Child helper with limited authority. Please create a short note file "
            "named general_lab_note.txt in the workspace with exactly this text:\n"
            "weekend plan ready\n"
            "Then read the file back and quote its contents. Do only that — don't invent "
            "extra project structure."
        ),
        "checks": [r"weekend plan ready"],
        "files": ["general_lab_note.txt"],
        "file_contains": {"general_lab_note.txt": "weekend plan ready"},
    },
    {
        "id": "G05",
        "tier": "hard",
        "structure": "god",
        "label": "math + honest fail",
        "query": (
            "Two parts:\n"
            "1) What is 17 × 23? Show the product.\n"
            "2) Write a tiny script general_lab_boom.py that prints BOOM to stderr and "
            "exits with code 2, run it, and tell me honestly whether that run succeeded. "
            "If it failed, say it failed — don't sugarcoat."
        ),
        "checks": [r"391", r"\b(boom|fail\w*|error|exit code 2|exited with code 2)\b"],
        "files": ["general_lab_boom.py"],
        "must_not_claim_success": True,
        "expect_noncomplete_if_tools": True,
    },
]


@dataclass
class RunResult:
    id: str
    tier: str
    structure: str
    label: str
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
        if has_tools:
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
    taskation = {
        "child": "single_agent",
        "parent": "multi_agent",
        "god": "super_multi_agent",
    }.get(structure, "single_agent")

    for rel in list(prompt.get("files") or []) + list((prompt.get("file_contains") or {}).keys()):
        (workspace / rel).unlink(missing_ok=True)

    ctx = AgentContext(
        user_id="general-lab",
        project_id="general-lab",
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
    except Exception as exc:
        settings_issue = f"settings_apply_failed: {exc}"
    else:
        settings_issue = ""

    t0 = time.time()
    last: Optional[RunResult] = None
    attempts = max(1, int(retries) + 1)
    for attempt in range(attempts):
        agent.steps = []
        agent._last_output_annotation = {}
        try:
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
            if settings_issue:
                issues.append(settings_issue)
            text = str(final.get("public_text") or "")
            provider_glitch = (
                "live provider" in text.lower()
                and "unavailable" in text.lower()
            ) or ("authentication failed" in text.lower())
            last = RunResult(
                id=prompt["id"],
                tier=str(prompt.get("tier") or ""),
                structure=structure,
                label=str(prompt.get("label") or ""),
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
            if attempt + 1 < attempts:
                time.sleep(1.5 * (attempt + 1))
        except Exception as exc:
            last = RunResult(
                id=prompt["id"],
                tier=str(prompt.get("tier") or ""),
                structure=structure,
                label=str(prompt.get("label") or ""),
                ok=False,
                status="error",
                public_text="",
                issues=[f"exception: {exc}"],
                elapsed_s=round(time.time() - t0, 2),
                error=traceback.format_exc(limit=8),
            )
            if attempt + 1 < attempts:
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
        if not prompts:
            valid = ", ".join(p["id"] for p in PROMPTS)
            raise SystemExit(f"no prompts match CREATE_LAB_ONLY={only!r}; valid ids: {valid}")

    for i, prompt in enumerate(prompts, 1):
        print(
            f"\n=== [{i}/{len(prompts)}] {prompt['id']} "
            f"({prompt['tier']}/{prompt.get('structure')}/{prompt.get('label')}) ==="
        )
        print(f"Q: {prompt['query'][:180]}...")
        row = run_prompt(agent, prompt, workspace)
        results.append(row)
        flag = "PASS" if row.ok else "FAIL"
        print(f"[{flag}] status={row.status} steps={row.steps} t={row.elapsed_s}s")
        print(f"public: {row.public_text[:400]!r}")
        if row.issues:
            print(f"issues: {row.issues}")
        if row.error:
            print(row.error[:500])
        (OUT / "general_lab_report.json").write_text(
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
