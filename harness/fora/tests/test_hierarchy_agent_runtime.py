"""Thin hierarchy runtime: God / Parent / Child + CRUD blueprints."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.hierarchy_agent_service import (
    HierarchyAgentService,
    format_model_availability_help,
    parse_model_availability,
)
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from system.contracts.hierarchy_agent_v1 import (
    can_create_role,
    normalize_hierarchy_mode,
)
from system.contracts.runtime_axes_v1 import normalize_agent_structure_mode


USER_ID = "hierarchy-user"


def _memory_service(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> HierarchyAgentService:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    return HierarchyAgentService(persistence=PersistenceService())


def _ctx(**overrides: Any) -> Dict[str, Any]:
    base = {
        "user_id": USER_ID,
        "project_id": "project.hierarchy",
        "session_id": "session.hierarchy",
        "selected_model_token": "test/model-root",
        "capability_selection": ["use_existing_tools"],
        "control_policy": "forge_chooses",
        "continuation_mode": "reply_once",
        "memory_scope": "project",
        "access_scope": "project",
    }
    base.update(overrides)
    return base


class _Runner:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        self.calls.append({"text": text, "context": dict(context)})
        # Leaf work: if charter/prompt asks to implement, return short result
        if "```hierarchy" in text or "create_node" in text.lower() and "Turn: plan" in text:
            # Root plan without fenced blueprints when seeds used — just ack
            return {
                "status": "complete",
                "public_text": "Planned.",
                "response": "Planned.",
            }
        heading = "work"
        if "Heading:" in text:
            for line in text.splitlines():
                if line.startswith("Heading:"):
                    heading = line.split(":", 1)[1].strip()
        return {
            "status": "complete",
            "public_text": f"{heading} done.",
            "response": f"{heading} done.",
        }


def test_mode_normalization() -> None:
    assert normalize_hierarchy_mode("single_agent") == "child"
    assert normalize_hierarchy_mode("multi_agent") == "parent"
    assert normalize_hierarchy_mode("super_multi_agent") == "god"
    assert normalize_agent_structure_mode("super_multi_agent") == "god"
    assert normalize_agent_structure_mode("parent") == "parent"
    assert can_create_role("god", "parent")
    assert can_create_role("parent", "child")
    assert not can_create_role("child", "parent")
    assert not can_create_role("parent", "god")


def test_model_specializations_parsed_and_prompted() -> None:
    availability = parse_model_availability(
        {
            "model_availability": {
                "parent": ["xai/grok-4.5", "openai/gpt-5"],
                "child": ["xai/grok-4.5"],
                "parent_specializations": {
                    "xai/grok-4.5": "coordination / planning",
                    "openai/gpt-5": "architecture review",
                },
                "child_specializations": {
                    "xai/grok-4.5": "implementation",
                },
            }
        }
    )
    assert availability["parent"] == ["xai/grok-4.5", "openai/gpt-5"]
    assert availability["parent_specializations"]["openai/gpt-5"] == "architecture review"
    help_text = format_model_availability_help(availability)
    assert "coordination / planning" in help_text
    assert "implementation" in help_text
    assert "openai/gpt-5" in help_text


def test_god_uses_specializations_when_allocating(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """God plan prompt must include specialization text so allocation can match models."""
    service = _memory_service(monkeypatch, tmp_path)
    seen_instructions: list[str] = []

    def runner(text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        instructions = str(context.get("hierarchy_instructions") or "")
        seen_instructions.append(instructions)
        kind = str(context.get("hierarchy_turn_kind") or "")
        role = str(context.get("hierarchy_role") or "")
        if kind == "plan" and role == "god":
            return {
                "status": "complete",
                "public_text": """```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "role": "parent", "heading": "Coord",
   "goal": "plan", "model_token": "xai/grok-4.5"}
]}
```""",
            }
        if kind == "plan" and role == "parent":
            return {
                "status": "complete",
                "public_text": """```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "role": "child", "heading": "Impl",
   "goal": "code", "model_token": "xai/grok-4.5"}
]}
```""",
            }
        if kind == "work":
            return {"status": "complete", "public_text": "implemented"}
        if kind == "synthesize":
            return {"status": "complete", "public_text": "Final: specialized tree done."}
        return {"status": "complete", "public_text": "ok"}

    payload = service.run(
        user_id=USER_ID,
        objective="Build with specialized models.",
        parent_context=_ctx(
            selected_model_token="xai/grok-4.5",
            model_availability={
                "parent": ["xai/grok-4.5"],
                "child": ["xai/grok-4.5"],
                "parent_specializations": {"xai/grok-4.5": "domain coordination"},
                "child_specializations": {"xai/grok-4.5": "fast implementation"},
            },
        ),
        turn_id="turn.spec.1",
        child_query_runner=runner,
        mode="god",
    )
    assert payload["status"] == "complete"
    plan_prompts = [p for p in seen_instructions if "Turn: plan" in p or "plan" in p.lower()]
    assert plan_prompts, "expected plan instructions"
    joined = "\n".join(seen_instructions)
    assert "domain coordination" in joined
    assert "fast implementation" in joined
    assert "specialization" in joined.lower()


def test_orchestrator_routes_canonical_parent_and_god_modes() -> None:
    """Regression: UI sends parent/god; normalize must still hit hierarchy runner."""
    hierarchy_route_modes = {
        "parent",
        "god",
        "multi_agent",
        "super_multi_agent",
    }
    for raw in ("god", "parent", "super_multi_agent", "multi_agent"):
        normalized = normalize_agent_structure_mode(raw)
        assert normalized in hierarchy_route_modes, raw
    assert normalize_agent_structure_mode("child") not in hierarchy_route_modes
    assert normalize_agent_structure_mode("single_agent") not in hierarchy_route_modes


def test_parent_seed_children_and_reports(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    runner = _Runner()

    payload = service.run(
        user_id=USER_ID,
        objective="Build a tiny demo.",
        parent_context=_ctx(
            hierarchy_mode="parent",
            multi_agent_child_tasks=[
                {
                    "heading": "Implementer",
                    "bounded_task": "Write the demo file.",
                    "model_token": "test/model-child",
                },
                {
                    "heading": "Checker",
                    "bounded_task": "Sanity check the demo.",
                },
            ],
        ),
        turn_id="turn.parent.1",
        child_query_runner=runner,
        mode="parent",
    )

    run = payload["hierarchy_run"]
    assert payload["status"] == "complete"
    assert run["schema"] == "hierarchy_run_v1"
    assert run["mode"] == "parent"
    roles = {n["role"] for n in run["nodes"]}
    assert "parent" in roles
    assert "child" in roles
    children = [n for n in run["nodes"] if n["role"] == "child"]
    assert len(children) == 2
    assert all(c["status"] == "done" for c in children)
    # Children execute as single-agent leaves
    assert runner.calls
    assert all(c["context"]["taskation_mode"] == "single_agent" for c in runner.calls)
    assert any(c["context"].get("selected_model_token") == "test/model-child" for c in runner.calls)
    # One-hop messages exist (orders and/or reports)
    assert run["messages"]
    assert any(m["direction"] == "down" for m in run["messages"])
    assert any(m["direction"] == "up" for m in run["messages"])
    assert payload["public_text"]


def test_god_can_seed_parents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    runner = _Runner()

    payload = service.run(
        user_id=USER_ID,
        objective="Coordinate two domains.",
        parent_context=_ctx(
            hierarchy_create_nodes=[
                {
                    "role": "parent",
                    "heading": "Domain A",
                    "goal": "Handle domain A.",
                },
                {
                    "role": "parent",
                    "heading": "Domain B",
                    "goal": "Handle domain B.",
                },
            ],
        ),
        turn_id="turn.god.1",
        child_query_runner=runner,
        mode="god",
    )

    run = payload["hierarchy_run"]
    assert run["mode"] == "god"
    parents = [n for n in run["nodes"] if n["role"] == "parent"]
    assert len(parents) == 2
    root = next(n for n in run["nodes"] if n["node_id"] == run["root_id"])
    assert root["role"] == "god"
    assert payload["status"] == "complete"


def test_blueprint_create_from_llm_fence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)

    class BlueprintRunner:
        def __init__(self) -> None:
            self.n = 0

        def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
            self.n += 1
            instructions = str(context.get("hierarchy_instructions") or "")
            is_plan = (
                context.get("hierarchy_turn_kind") == "plan"
                or "Turn: plan" in text
                or "Turn: plan" in instructions
            )
            is_parent = (
                context.get("hierarchy_role") == "parent"
                or "Role: parent" in text
                or "Role: parent" in instructions
            )
            if is_plan and is_parent:
                return {
                    "status": "complete",
                    "public_text": """Spawning one child.
```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "crud": "create", "role": "child",
   "heading": "Worker", "goal": "Do the thing."}
]}
```
""",
                }
            return {
                "status": "complete",
                "public_text": "Worker finished the thing.",
            }

    payload = service.run(
        user_id=USER_ID,
        objective="Do the thing via blueprint.",
        parent_context=_ctx(),
        turn_id="turn.bp.1",
        child_query_runner=BlueprintRunner(),
        mode="parent",
    )
    run = payload["hierarchy_run"]
    children = [n for n in run["nodes"] if n["role"] == "child"]
    assert len(children) == 1
    assert children[0]["heading"] == "Worker"
    assert children[0]["status"] == "done"
    assert "Worker finished" in (children[0]["summary"] or payload["public_text"])


def test_parent_mode_cannot_create_parent_role(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)

    def runner(text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        if "Turn: plan" in text:
            return {
                "status": "complete",
                "public_text": """```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "role": "parent", "heading": "Nope", "goal": "x"}
]}
```""",
            }
        return {"status": "complete", "public_text": "self work"}

    payload = service.run(
        user_id=USER_ID,
        objective="Should not create parent under parent mode.",
        parent_context=_ctx(),
        turn_id="turn.illegal.1",
        child_query_runner=runner,
        mode="parent",
    )
    run = payload["hierarchy_run"]
    assert not any(n["role"] == "parent" and n["node_id"] != run["root_id"] for n in run["nodes"])


def test_resolve_role_model_allowlists() -> None:
    from harness.fora.backend.services.hierarchy_agent_service import resolve_role_model

    availability = {
        "parent": ["provider/parent-a", "provider/parent-b"],
        "child": ["provider/child-a"],
    }
    assert resolve_role_model("provider/parent-b", "parent", availability) == "provider/parent-b"
    assert resolve_role_model("provider/other", "parent", availability) == "provider/parent-a"
    assert resolve_role_model("provider/other", "child", availability) == "provider/child-a"
    # Empty allowlist = unrestricted
    assert resolve_role_model("any/model", "child", {"parent": [], "child": []}) == "any/model"
    # God keeps requested entry model
    assert resolve_role_model("entry/model", "god", availability) == "entry/model"


def test_god_root_prose_keeps_full_public_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """God/parent root that answers without spawning must not clip to _short(...)."""
    service = _memory_service(monkeypatch, tmp_path)
    long_answer = (
        "**GTA V 3D info site — plan first** (this is 3+ steps, so reviewing before build). "
        "### Inferred defaults - **Theme:** Los Santos night — neon, asphalt, rain sheen, "
        "GTA Online energy - **Stack:** Vite + vanilla Three.js (fast, cool, no heavy "
        "framework lock-in) - **Experience:** Immersive 3D hub (city-ish scene + orbit/pan) "
        "with floating info panels for characters, vehicles, locations, heists. "
        "Phase 1 scaffolds the Vite app. Phase 2 builds the night city scene. "
        "Phase 3 wires the floating info panels and navigation. "
        "Phase 4 adds polish, rain sheen, and performance passes. "
        + ("detail " * 80)
    )
    assert len(long_answer) > 400

    def runner(text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "status": "complete",
            "public_text": long_answer,
            "response": long_answer,
            "tokens": {"input": 1200, "output": 450},
        }

    payload = service.run(
        user_id=USER_ID,
        objective="Build a GTA V 3D info site",
        parent_context=_ctx(),
        turn_id="turn.god.long",
        child_query_runner=runner,
        mode="god",
    )

    public = payload["public_text"]
    assert public == long_answer.strip()
    assert not public.endswith("...")
    assert len(public) > 400
    assert "Phase 4 adds polish" in public
    # Aggregated leaf usage must surface (UI previously estimated 0 in / ~100 out).
    assert payload["tokens"]["input"] == 1200
    assert payload["tokens"]["output"] == 450
    assert payload["usage"]["input"] == 1200
    assert payload["usage"]["output"] == 450


def test_god_blueprint_fence_stripped_from_public_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    prose = "Here is the plan for the demo site with neon night theme."

    def runner(text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "status": "complete",
            "public_text": (
                f"{prose}\n"
                "```hierarchy\n"
                '{"blueprints": [{"blueprint": "create_report", "summary": "done"}]}\n'
                "```\n"
            ),
            "tokens": {"input": 10, "output": 20},
        }

    payload = service.run(
        user_id=USER_ID,
        objective="Plan a demo",
        parent_context=_ctx(),
        turn_id="turn.god.fence",
        child_query_runner=runner,
        mode="god",
    )
    assert prose in payload["public_text"]
    assert "```hierarchy" not in payload["public_text"]
    assert "create_report" not in payload["public_text"]
    assert payload["tokens"]["input"] == 10
    assert payload["tokens"]["output"] == 20


def test_child_model_clamped_to_availability(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    runner = _Runner()

    payload = service.run(
        user_id=USER_ID,
        objective="Clamp models.",
        parent_context=_ctx(
            model_availability={
                "parent": ["allowed/parent"],
                "child": ["allowed/child"],
            },
            multi_agent_child_tasks=[
                {
                    "heading": "Worker",
                    "bounded_task": "Do work.",
                    "model_token": "blocked/child",
                }
            ],
        ),
        turn_id="turn.model.1",
        child_query_runner=runner,
        mode="parent",
    )
    run = payload["hierarchy_run"]
    children = [n for n in run["nodes"] if n["role"] == "child"]
    assert len(children) == 1
    assert children[0]["model_token"] == "allowed/child"
    assert any(
        c["context"].get("selected_model_token") == "allowed/child" for c in runner.calls
    )


def test_hierarchy_progress_callback_fires(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)
    snapshots: list[dict[str, Any]] = []

    payload = service.run(
        user_id=USER_ID,
        objective="Progress stream.",
        parent_context=_ctx(
            hierarchy_progress_callback=lambda snap: snapshots.append(dict(snap)),
            multi_agent_child_tasks=[
                {"heading": "A", "bounded_task": "one"},
            ],
        ),
        turn_id="turn.progress.1",
        child_query_runner=_Runner(),
        mode="parent",
    )
    assert payload["status"] == "complete"
    assert snapshots, "progress callback should receive run snapshots"
    assert all(snap.get("schema") == "hierarchy_run_v1" for snap in snapshots)
    assert any(len(snap.get("nodes") or []) >= 2 for snap in snapshots)


def test_god_parent_child_simple_mode_full_tree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """God → parent → child for a generic task (simple prose, no IRB).

    Uses grok-4.5 as the entry model token. Asserts:
    - readable script ids (g1, g1.p1, g1.p1.c1)
    - bottom-up reports
    - bosses wait (no premature parent work while kids live)
    - final public answer from god, no IRB
    """
    service = _memory_service(monkeypatch, tmp_path)
    turn_log: list[dict[str, Any]] = []

    class ScriptedRunner:
        def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
            role = str(context.get("hierarchy_role") or "")
            kind = str(context.get("hierarchy_turn_kind") or "")
            node_id = str(context.get("hierarchy_node_id") or "")
            instructions = str(context.get("hierarchy_instructions") or "")
            # Infer from prompt when context thin
            if not kind:
                if "Turn: plan" in text or "Turn: plan" in instructions:
                    kind = "plan"
                elif "Turn: synthesize" in text or "Turn: synthesize" in instructions:
                    kind = "synthesize"
                else:
                    kind = "work"
            if not role:
                for line in (instructions or text).splitlines():
                    if line.startswith("Role:"):
                        role = line.split(":", 1)[1].strip()
                        break
            if not node_id:
                for line in (instructions or text).splitlines():
                    if line.startswith("Node:"):
                        node_id = line.split(":", 1)[1].strip()
                        break

            turn_log.append(
                {
                    "role": role,
                    "kind": kind,
                    "node_id": node_id,
                    "model": context.get("selected_model_token"),
                }
            )

            if kind == "plan" and role == "god":
                return {
                    "status": "complete",
                    "public_text": """Delegating to a domain parent.
```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "crud": "create", "role": "parent",
   "heading": "Domain Parent", "goal": "Coordinate the write-up."}
]}
```
""",
                    "tokens": {"input": 100, "output": 40},
                }
            if kind == "plan" and role == "parent":
                return {
                    "status": "complete",
                    "public_text": """Spawning a worker child.
```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "crud": "create", "role": "child",
   "heading": "Writer", "goal": "Write a short summary of the task."}
]}
```
""",
                    "tokens": {"input": 80, "output": 30},
                }
            if kind == "work" and role == "child":
                return {
                    "status": "complete",
                    "public_text": "Writer: The task is a simple hello-world note.",
                    "tokens": {"input": 50, "output": 20},
                }
            if kind == "synthesize" and role == "parent":
                return {
                    "status": "complete",
                    "public_text": "Parent merge: child produced a hello-world note.",
                    "tokens": {"input": 60, "output": 25},
                }
            if kind == "synthesize" and role == "god":
                return {
                    "status": "complete",
                    "public_text": (
                        "Final answer: done. The hierarchy produced a short "
                        "hello-world note via parent → child."
                    ),
                    "tokens": {"input": 70, "output": 35},
                }
            return {
                "status": "complete",
                "public_text": f"Unexpected turn role={role} kind={kind}",
            }

    payload = service.run(
        user_id=USER_ID,
        objective="Write a simple hello-world note using the full hierarchy.",
        parent_context=_ctx(
            selected_model_token="xai/grok-4.5",
            response_surface_mode="simple",
            continuation_mode="reply_once",
            model_availability={
                "parent": ["xai/grok-4.5"],
                "child": ["xai/grok-4.5"],
            },
        ),
        turn_id="turn.god.tree.simple",
        child_query_runner=ScriptedRunner(),
        mode="god",
    )

    assert payload["status"] == "complete"
    assert payload.get("irb") in (None, {}, []) or not (
        isinstance(payload.get("irb"), dict) and payload["irb"].get("blocks")
    )
    public = payload["public_text"]
    assert "Final answer" in public
    assert "```hierarchy" not in public

    run = payload["hierarchy_run"]
    assert run["mode"] == "god"
    assert run["root_id"] == "g1"
    by_id = {n["node_id"]: n for n in run["nodes"]}
    assert "g1" in by_id
    assert by_id["g1"]["role"] == "god"
    assert by_id["g1"]["status"] == "done"
    assert "g1.p1" in by_id
    assert by_id["g1.p1"]["role"] == "parent"
    assert by_id["g1.p1"]["status"] == "done"
    assert by_id["g1.p1"]["boss_id"] == "g1"
    assert "g1.p1.c1" in by_id
    assert by_id["g1.p1.c1"]["role"] == "child"
    assert by_id["g1.p1.c1"]["status"] == "done"
    assert by_id["g1.p1.c1"]["boss_id"] == "g1.p1"

    # Bottom-up handoff messages
    ups = [m for m in run["messages"] if m["direction"] == "up"]
    downs = [m for m in run["messages"] if m["direction"] == "down"]
    assert downs, "orders down to created nodes"
    assert any(m["from_id"] == "g1.p1.c1" and m["to_id"] == "g1.p1" for m in ups)
    assert any(m["from_id"] == "g1.p1" and m["to_id"] == "g1" for m in ups)

    # Turn sequence: god plan → parent plan → child work → parent synth → god synth
    kinds = [(t["role"], t["kind"], t["node_id"]) for t in turn_log]
    assert kinds[0][0] == "god" and kinds[0][1] == "plan"
    assert any(r == "parent" and k == "plan" for r, k, _ in kinds)
    assert any(r == "child" and k == "work" for r, k, _ in kinds)
    assert any(r == "parent" and k == "synthesize" for r, k, _ in kinds)
    assert any(r == "god" and k == "synthesize" for r, k, _ in kinds)

    # No premature parent/god *work* while hierarchy is allocating (act-lower only if no kids)
    parent_work = [t for t in turn_log if t["role"] == "parent" and t["kind"] == "work"]
    assert parent_work == [], f"parent should wait, not work: {parent_work}"

    # Child work must happen before parent/god synthesize
    child_work_i = next(
        i for i, t in enumerate(turn_log) if t["role"] == "child" and t["kind"] == "work"
    )
    parent_synth_i = next(
        i
        for i, t in enumerate(turn_log)
        if t["role"] == "parent" and t["kind"] == "synthesize"
    )
    god_synth_i = next(
        i for i, t in enumerate(turn_log) if t["role"] == "god" and t["kind"] == "synthesize"
    )
    assert child_work_i < parent_synth_i < god_synth_i

    # Entry model on root path
    assert any(t.get("model") == "xai/grok-4.5" for t in turn_log)
    assert payload["tokens"]["input"] > 0
    assert payload["tokens"]["output"] > 0


def test_retire_node_cascades_subtree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = _memory_service(monkeypatch, tmp_path)

    class Runner:
        def __init__(self) -> None:
            self.n = 0

        def __call__(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
            self.n += 1
            kind = str(context.get("hierarchy_turn_kind") or "")
            role = str(context.get("hierarchy_role") or "")
            if kind == "plan" and role == "god":
                return {
                    "status": "complete",
                    "public_text": """```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "role": "parent", "heading": "Keep", "goal": "stay"},
  {"blueprint": "create_node", "role": "parent", "heading": "Drop", "goal": "remove"}
]}
```""",
                }
            if kind == "plan" and role == "parent":
                heading = ""
                for line in str(context.get("hierarchy_instructions") or text).splitlines():
                    if line.startswith("Heading:"):
                        heading = line.split(":", 1)[1].strip()
                if heading == "Drop":
                    return {
                        "status": "complete",
                        "public_text": """```hierarchy
{"blueprints": [
  {"blueprint": "create_node", "role": "child", "heading": "Doomed", "goal": "will cancel"}
]}
```""",
                    }
                # Keep parent: no kids, act lower on next work path — return empty spawn
                return {"status": "complete", "public_text": "Keep parent self-handles."}
            if kind == "work":
                return {"status": "complete", "public_text": "worked"}
            if kind == "synthesize" and role == "god":
                # After first wave, retire Drop branch then finish
                return {
                    "status": "complete",
                    "public_text": """Cleaning up.
```hierarchy
{"blueprints": [
  {"blueprint": "retire_node", "target_node_id": "g1.p2"}
]}
```
Done with Keep only.""",
                }
            return {"status": "complete", "public_text": "ok"}

    payload = service.run(
        user_id=USER_ID,
        objective="Cascade retire test",
        parent_context=_ctx(selected_model_token="xai/grok-4.5"),
        turn_id="turn.retire.1",
        child_query_runner=Runner(),
        mode="god",
    )
    run = payload["hierarchy_run"]
    by_id = {n["node_id"]: n for n in run["nodes"]}
    # g1.p2 and its child must be deleted if they existed
    if "g1.p2" in by_id:
        assert by_id["g1.p2"]["status"] == "deleted"
    doomed = [n for n in run["nodes"] if n.get("heading") == "Doomed"]
    assert all(n["status"] == "deleted" for n in doomed)
