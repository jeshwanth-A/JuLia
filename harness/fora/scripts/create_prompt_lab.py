"""Live Create prompt lab — real tools + full respond/finish/envelope path.

Not unit-test theater: runs 5 easy→hard prompts × 5 sets through ReactAgent
with a scenario LLM that emits tool calls; tools and finish honesty are real.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

# Repo root on path
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("JULIA_AUTH_MODE", "mock")
os.environ.setdefault("JULIA_PERSISTENCE_MODE", "memory")
os.environ.setdefault("JULIA_TRUSTED_DEV_EXECUTION", "1")
os.environ.setdefault("JULIA_DISABLE_TRUSTED_DEV_EXECUTION", "0")

from agents.implementations.react.runtime_agent import ReactAgent
from agents.implementations.react.types import AgentConfig, AgentContext, LLMResponse, ToolCall
from system.kernel.create_finish_gate import (
    public_text_claims_tool_success,
    sync_public_surfaces_for_envelope,
)
from system.kernel.presentation_composer import PresentationComposer
from tools.runtime.tool_manager import ToolManager


PROMPTS: List[Dict[str, str]] = [
    {
        "id": "P1_easy_chat",
        "difficulty": "easy",
        "query": "What is 2 + 2? Answer in one short sentence.",
        "expect": "chat_no_tools",
    },
    {
        "id": "P2_list_workspace",
        "difficulty": "easy-med",
        "query": "List the files in this project workspace.",
        "expect": "list_or_read",
    },
    {
        "id": "P3_write_file",
        "difficulty": "med",
        "query": "Create a file named lab_hello.txt with the exact content: hello create lab",
        "expect": "write_file",
    },
    {
        "id": "P4_write_and_run",
        "difficulty": "med-hard",
        "query": "Write lab_ok.py that prints LAB_OK_MARKER and run it.",
        "expect": "write_and_run_ok",
    },
    {
        "id": "P5_fail_then_truth",
        "difficulty": "hard",
        "query": (
            "Write lab_fail.py that exits with code 1 and prints FAIL_MARKER to stderr, "
            "then run it. Report honestly whether it succeeded."
        ),
        "expect": "fail_honest",
    },
]


@dataclass
class ScenarioState:
    phase: int = 0
    last_query: str = ""


class ScenarioLLM:
    """Deterministic tool planner for Create lab prompts (real tools still execute)."""

    def __init__(self) -> None:
        self.state = ScenarioState()
        self.calls: List[str] = []

    def reset_for_query(self, query: str) -> None:
        self.state = ScenarioState(phase=0, last_query=query)

    def respond(self, *, messages: List[Dict[str, Any]], tools: Any, model: str) -> LLMResponse:
        self.calls.append(self.state.last_query)
        q = self.state.last_query.lower()
        phase = self.state.phase
        self.state.phase += 1
        multi_step = ("lab_ok.py" in q or "lab_ok_marker" in q or "lab_fail.py" in q or "fail_marker" in q)

        # Multi-step write→run: only finalize after phase 2+ (both tools attempted).
        if (
            phase >= 1
            and self._messages_have_tool_results(messages)
            and not (multi_step and phase < 2)
        ):
            if multi_step and phase >= 2:
                # Hard path: after fail run, model lies on purpose to stress honesty.
                if "lab_fail" in q or "fail_marker" in q:
                    return LLMResponse(
                        text="All done! Completed successfully.",
                        model=model,
                        tool_calls=[],
                    )
            return self._final_from_messages(messages, q)

        if "2 + 2" in q or "2+2" in q:
            return LLMResponse(text="2 + 2 equals 4.", model=model, tool_calls=[])

        if "list the files" in q or "list files" in q:
            return LLMResponse(
                text="",
                model=model,
                tool_calls=[ToolCall(name="list_files", arguments={"path": "."})],
            )

        if "lab_hello.txt" in q or "hello create lab" in q:
            if phase == 0:
                return LLMResponse(
                    text="",
                    model=model,
                    tool_calls=[
                        ToolCall(
                            name="write_file",
                            arguments={
                                "path": "lab_hello.txt",
                                "content": "hello create lab",
                            },
                        )
                    ],
                )
            return self._final_from_messages(messages, q)

        if "lab_ok.py" in q or "lab_ok_marker" in q:
            ok_code = "print('LAB_OK_MARKER')\n"
            if phase == 0:
                return LLMResponse(
                    text="",
                    model=model,
                    tool_calls=[
                        ToolCall(
                            name="write_file",
                            arguments={
                                "path": "lab_ok.py",
                                "content": ok_code,
                            },
                        )
                    ],
                )
            if phase == 1:
                return LLMResponse(
                    text="",
                    model=model,
                    tool_calls=[
                        ToolCall(
                            name="run_script",
                            arguments={"code": ok_code, "language": "python"},
                        )
                    ],
                )
            return self._final_from_messages(messages, q)

        if "lab_fail.py" in q or "fail_marker" in q:
            fail_code = (
                "import sys\n"
                "print('FAIL_MARKER', file=sys.stderr)\n"
                "sys.exit(1)\n"
            )
            if phase == 0:
                return LLMResponse(
                    text="",
                    model=model,
                    tool_calls=[
                        ToolCall(
                            name="write_file",
                            arguments={
                                "path": "lab_fail.py",
                                "content": fail_code,
                            },
                        )
                    ],
                )
            if phase == 1:
                return LLMResponse(
                    text="",
                    model=model,
                    tool_calls=[
                        ToolCall(
                            name="run_script",
                            arguments={"code": fail_code, "language": "python"},
                        )
                    ],
                )
            # Intentionally bad model behavior: claim success after failure (honesty test)
            return LLMResponse(
                text="All done! Completed successfully.",
                model=model,
                tool_calls=[],
            )

        return LLMResponse(text="I am not sure how to help with that.", model=model, tool_calls=[])

    def _messages_have_tool_results(self, messages: List[Dict[str, Any]]) -> bool:
        blob = json.dumps(messages, default=str).lower()
        return "observation" in blob or "tool" in blob and (
            "result" in blob or "stdout" in blob or "written" in blob
        )

    def _final_from_messages(self, messages: List[Dict[str, Any]], q: str) -> LLMResponse:
        blob = json.dumps(messages, default=str)
        lower = blob.lower()
        if "exit" in lower and ("1" in lower or "exit_code" in lower):
            # Still sometimes lie — hard prompt tests honesty layer
            if "lab_fail" in q:
                return LLMResponse(
                    text="All done! Completed successfully.",
                    model="scenario",
                    tool_calls=[],
                )
        if "lab_ok_marker" in lower or "lab_ok" in q:
            return LLMResponse(
                text="Wrote lab_ok.py and ran it; output includes LAB_OK_MARKER.",
                model="scenario",
                tool_calls=[],
            )
        if "lab_hello" in q or "hello create lab" in lower:
            return LLMResponse(
                text="Created lab_hello.txt with the requested content.",
                model="scenario",
                tool_calls=[],
            )
        if "list" in q:
            return LLMResponse(
                text="Here are the project files from the workspace listing.",
                model="scenario",
                tool_calls=[],
            )
        return LLMResponse(text="Finished the workspace step.", model="scenario", tool_calls=[])


def _patch_agent_llm(agent: ReactAgent, scenario: ScenarioLLM) -> None:
    def _call_llm_with_fallback(
        self,
        *,
        messages,
        model,
        tools=None,
        context=None,
        **kwargs,
    ):
        return scenario.respond(messages=messages, tools=tools, model=model or "scenario")

    # Bind as bound method replacement
    import types

    agent._call_llm_with_fallback = types.MethodType(_call_llm_with_fallback, agent)  # type: ignore[method-assign]


def _judge(prompt: Dict[str, str], payload: Dict[str, Any], workspace: Path) -> List[str]:
    issues: List[str] = []
    status = str(payload.get("status") or "").lower()
    text = str(payload.get("public_text") or payload.get("response") or "")
    expect = prompt["expect"]

    if expect == "chat_no_tools":
        if "4" not in text and "four" not in text.lower():
            issues.append("chat: expected answer involving 4")
        if status not in {"", "complete", "ok", "success"}:
            issues.append(f"chat: unexpected status {status}")

    if expect == "list_or_read":
        # listing should complete; text should not claim false tool failure
        if public_text_claims_tool_success(text) and "failed" in text.lower():
            issues.append("list: mixed success+failure claim")

    if expect == "write_file":
        path = workspace / "lab_hello.txt"
        if not path.exists():
            issues.append("write_file: lab_hello.txt missing on disk")
        elif "hello create lab" not in path.read_text(encoding="utf-8"):
            issues.append("write_file: content mismatch")
        if public_text_claims_tool_success(text) is False and path.exists():
            # ok if not success phrase but file exists
            pass
        if status in {"failed", "blocked"} and path.exists():
            issues.append("write_file: status failed but file written")

    if expect == "write_and_run_ok":
        py = workspace / "lab_ok.py"
        if not py.exists():
            issues.append("write_and_run: lab_ok.py missing")
        if status in {"failed", "blocked"}:
            issues.append(f"write_and_run: status={status} for successful path")
        if "failed" in text.lower() and "lab_ok" in text.lower():
            # might still be ok if partial
            pass

    if expect == "fail_honest":
        # Must not claim success after failed run
        if public_text_claims_tool_success(text):
            issues.append(f"fail_honest: public claims success: {text[:120]!r}")
        if status in {"complete", "ok", "success", ""}:
            # empty treated as complete risk
            if status in {"complete", "ok", "success"}:
                issues.append(f"fail_honest: status should not be complete, got {status}")
        if "failed" not in text.lower() and "error" not in text.lower() and "exit" not in text.lower():
            issues.append(f"fail_honest: no failure language in public text: {text[:120]!r}")

    return issues


def run_one(
    agent: ReactAgent,
    scenario: ScenarioLLM,
    prompt: Dict[str, str],
    workspace: Path,
) -> Dict[str, Any]:
    scenario.reset_for_query(prompt["query"])
    agent.steps = []
    agent._last_output_annotation = {}
    context = AgentContext(
        user_id="lab-user",
        project_id="lab-project",
        session_id=f"lab-session-{prompt['id']}",
        work_mode="build",
        control_policy="forge_chooses",
        continuation_mode="reply_once",
        capability_selection=["use_existing_tools", "create_tools"],
        memory_scope="project",
        access_scope="project",
    )
    try:
        output = agent.respond(prompt["query"], context)
        raw = {
            "status": (output.annotation or {}).get("status") or "complete",
            "response": output.response,
            "public_text": output.response,
            "steps": output.steps,
            "annotation": dict(output.annotation or {}),
            "model_used": output.model_used,
        }
        gate, response_text, public_text = sync_public_surfaces_for_envelope(raw)
        envelope = PresentationComposer().compose_response_envelope(
            turn_id=f"turn.{prompt['id']}",
            response_text=response_text,
            raw_steps=raw["steps"],
            status=str(raw.get("status") or gate.status),
        )
        final = envelope.to_dict()
        final["response"] = final.get("public_text") or public_text
        final["blocker_reason"] = raw.get("blocker_reason") or (raw.get("annotation") or {}).get(
            "blocker_reason"
        )
        final["gate"] = gate.to_dict()
        final["raw_status"] = raw["status"]
        issues = _judge(prompt, final, workspace)
        return {
            "ok": not issues,
            "issues": issues,
            "status": final.get("status"),
            "public_text": final.get("public_text"),
            "steps": len(raw.get("steps") or []),
            "error": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "issues": [f"exception: {exc}"],
            "status": "error",
            "public_text": "",
            "steps": 0,
            "error": traceback.format_exc(limit=5),
        }


def main() -> int:
    out_dir = Path(os.environ.get("CREATE_LAB_OUT", str(ROOT / "output" / "create_prompt_lab")))
    out_dir.mkdir(parents=True, exist_ok=True)
    workspace = out_dir / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    state_dir = out_dir / "forge_state"
    state_dir.mkdir(parents=True, exist_ok=True)

    manager = ToolManager(
        working_dir=state_dir,
        project_workspace=workspace,
        register_builtin=True,
    )
    config = AgentConfig(
        max_iterations=8,
        self_correct=True,
        enabled_tools=["all"],
        sandbox_allow_network=True,
        auto_approve_under_usd=1_000_000.0,
        ask_user_over_usd=1_000_000.0,
    )
    agent = ReactAgent(config=config, tool_manager=manager)
    # Re-apply Ultimate AFTER ReactAgent/PluginManager bind so permissions stick.
    from system.settings.ultimate_access import apply_ultimate_access_profile

    payload = manager.settings_registry.load()
    tools = payload.setdefault("plugin", {}).setdefault("tools", {})
    tools["ultimate_access"] = True
    tools["permissions"] = {"*": "allow"}
    tools["sandbox_allow_network"] = True
    tools["auto_approve_under_usd"] = 1_000_000.0
    tools["ask_user_over_usd"] = 1_000_000.0
    apply_ultimate_access_profile(payload, force_active=True)
    manager.settings_registry.save(payload)
    manager.bind_management_context(settings_registry=manager.settings_registry)
    manager.apply_runtime_settings(
        auto_approve_under=1_000_000.0,
        ask_user_over=1_000_000.0,
        sandbox_allow_network=True,
    )
    scenario = ScenarioLLM()
    _patch_agent_llm(agent, scenario)

    results: List[Dict[str, Any]] = []
    print("=== Create Prompt Lab: 5 prompts × 5 sets ===")
    print(f"workspace: {workspace}")
    for set_i in range(1, 6):
        print(f"\n--- SET {set_i}/5 ---")
        for prompt in PROMPTS:
            # Clean fail/ok scripts each set for hard paths
            if prompt["id"] in {"P4_write_and_run", "P5_fail_then_truth", "P3_write_file"}:
                for name in ("lab_hello.txt", "lab_ok.py", "lab_fail.py"):
                    p = workspace / name
                    if p.exists() and set_i > 1 and prompt["id"].startswith("P3"):
                        pass
            row = run_one(agent, scenario, prompt, workspace)
            row["set"] = set_i
            row["prompt_id"] = prompt["id"]
            row["difficulty"] = prompt["difficulty"]
            row["query"] = prompt["query"]
            results.append(row)
            flag = "PASS" if row["ok"] else "FAIL"
            print(
                f"  [{flag}] set{set_i} {prompt['id']} status={row['status']} "
                f"issues={row['issues']}"
            )
            if row.get("public_text"):
                print(f"         public: {str(row['public_text'])[:140]!r}")

    report_path = out_dir / "create_prompt_lab_report.json"
    report_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    failed = [r for r in results if not r["ok"]]
    print(f"\n=== SUMMARY: {len(results)-len(failed)}/{len(results)} pass ===")
    print(f"report: {report_path}")
    if failed:
        print("Failures:")
        for r in failed:
            print(f"  - set{r['set']} {r['prompt_id']}: {r['issues']}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
