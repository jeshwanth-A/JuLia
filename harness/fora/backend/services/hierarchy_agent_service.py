"""Thin hierarchy runtime: mailroom + right context. No orchestration religion.

Physics only:
- separate node contexts
- one boss, one hop up/down
- self or lower
- CRUD blueprints optional; LLM decides
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from typing import Any, Dict, List
from uuid import uuid4

from harness.fora.backend.services.persistence_service import PersistenceService
from system.contracts.hierarchy_agent_v1 import (
    SCHEMA,
    HierarchyMessage,
    HierarchyNode,
    HierarchyRun,
    can_create_role,
    get_node,
    inbox_up,
    mode_ceiling_role,
    normalize_hierarchy_mode,
    standing_orders,
    tree_children,
)

ChildQueryRunner = Callable[[str, Dict[str, Any]], Dict[str, Any]]

_BLUEPRINT_FENCE = re.compile(
    r"```(?:hierarchy|blueprint|json)?\s*([\s\S]*?)```",
    re.IGNORECASE,
)
_MAX_TURNS = 12
_MAX_NODES = 24


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _list(value: Any) -> List[Any]:
    return list(value) if isinstance(value, (list, tuple, set)) else []


def _short(value: Any, *, limit: int = 400) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _token_list(value: Any) -> List[str]:
    if not isinstance(value, (list, tuple, set)):
        return []
    out: List[str] = []
    seen: set[str] = set()
    for item in value:
        token = _text(item)
        if not token or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def _specialization_map(raw: Any) -> Dict[str, str]:
    """model_token → specialization text."""
    data = _dict(raw)
    out: Dict[str, str] = {}
    for key, value in data.items():
        token = _text(key)
        text = _text(value)
        if token and text:
            out[token] = text
    return out


def _token_list_from_role_bucket(raw: Any) -> List[str]:
    """Allow plain tokens or {model_token, specialization} rows."""
    if not isinstance(raw, (list, tuple, set)):
        return []
    out: List[str] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, Mapping):
            token = _text(
                item.get("model_token") or item.get("model") or item.get("token")
            )
        else:
            token = _text(item)
        if not token or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def _specializations_from_role_bucket(raw: Any) -> Dict[str, str]:
    if not isinstance(raw, (list, tuple, set)):
        return {}
    out: Dict[str, str] = {}
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        token = _text(
            item.get("model_token") or item.get("model") or item.get("token")
        )
        text = _text(
            item.get("specialization")
            or item.get("guidance")
            or item.get("heading")
        )
        if token and text:
            out[token] = text
    return out


def parse_model_availability(context: Mapping[str, Any]) -> Dict[str, Any]:
    """Parent/child model allowlists + specializations.

    Empty list = all models allowed. Specialization text helps hierarchy
    pick the right model_token when allocating.
    """
    raw = _dict(context.get("model_availability"))
    if not raw:
        raw = _dict(_dict(context.get("session_overrides")).get("model_availability"))
    if not raw:
        raw = _dict(_dict(context.get("captured_turn_context")).get("model_availability"))
    parent_tokens = _token_list_from_role_bucket(raw.get("parent"))
    child_tokens = _token_list_from_role_bucket(raw.get("child"))
    # Fallback if older plain string lists were stored (still covered above)
    if not parent_tokens:
        parent_tokens = _token_list(raw.get("parent"))
    if not child_tokens:
        child_tokens = _token_list(raw.get("child"))
    parent_specs = {
        **_specializations_from_role_bucket(raw.get("parent")),
        **_specialization_map(raw.get("parent_specializations")),
    }
    child_specs = {
        **_specializations_from_role_bucket(raw.get("child")),
        **_specialization_map(raw.get("child_specializations")),
    }
    return {
        "parent": parent_tokens,
        "child": child_tokens,
        "parent_specializations": parent_specs,
        "child_specializations": child_specs,
    }


def format_model_availability_help(availability: Mapping[str, Any]) -> str:
    """Human-readable model+specialization guide for hierarchy prompts."""

    def _lines(role: str) -> str:
        tokens = [
            item
            for item in list(availability.get(role) or [])
            if item != "__none__"
        ]
        specs = _dict(availability.get(f"{role}_specializations"))
        raw = list(availability.get(role) or [])
        if raw == ["__none__"]:
            return f"{role.title()} models: (none allowed)"
        if not tokens:
            # Open allowlist — still surface any specialization hints
            if not specs:
                return f"{role.title()} models: (any model)"
            rows = [
                f"  - {token} — specialization: {text}"
                for token, text in sorted(specs.items())
            ]
            return (
                f"{role.title()} models: (any model; prefer these specializations when relevant)\n"
                + "\n".join(rows)
            )
        rows = []
        for token in tokens:
            text = _text(specs.get(token))
            if text:
                rows.append(f"  - {token} — specialization: {text}")
            else:
                rows.append(f"  - {token}")
        return f"{role.title()} models (pick model_token from this list):\n" + "\n".join(
            rows
        )

    return (
        f"{_lines('parent')}\n"
        f"{_lines('child')}\n"
        "When create_node includes model_token, pick only from the matching role list. "
        "Match specialization to the job (e.g. backend vs review). "
        "Prefer heading/goal that reflects the specialization."
    )


def resolve_role_model(
    requested: str,
    role: str,
    availability: Mapping[str, Any],
) -> str:
    """Clamp spawned-node models to role allowlists.

    God root uses the entry model (caller-supplied). Parent nodes use the
    parent allowlist; child nodes use the child allowlist. Empty allowlist
    means unrestricted. Sentinel ``__none__`` means no models allowed for
    that role (falls back to requested only if it was already set on the
    actor; otherwise empty).
    """
    token = _text(requested)
    role_key = _text(role).lower()
    if role_key == "god":
        return token
    bucket = "parent" if role_key == "parent" else "child"
    allowed = [
        item for item in list(availability.get(bucket) or []) if item != "__none__"
    ]
    raw = list(availability.get(bucket) or [])
    if raw == ["__none__"]:
        return token if token else ""
    if not allowed:
        return token
    if token and token in allowed:
        return token
    return allowed[0]


def _strip_blueprint_fences(text: str) -> str:
    """Remove hierarchy/blueprint fenced blocks from user-facing prose."""
    cleaned = _BLUEPRINT_FENCE.sub("", text or "")
    # Collapse leftover blank runs without destroying intentional newlines.
    lines = [line.rstrip() for line in cleaned.splitlines()]
    out: List[str] = []
    blank = False
    for line in lines:
        if not line.strip():
            if not blank and out:
                out.append("")
            blank = True
            continue
        blank = False
        out.append(line)
    return "\n".join(out).strip()


def _extract_payload_tokens(payload: Mapping[str, Any]) -> Dict[str, int]:
    """Pull input/output token counts from a leaf agent payload."""

    def _from_mapping(raw: Any) -> Dict[str, int] | None:
        if not isinstance(raw, Mapping):
            return None
        input_n = raw.get("input")
        if input_n is None:
            input_n = raw.get("input_tokens")
        if input_n is None:
            input_n = raw.get("prompt_tokens")
        if input_n is None:
            input_n = raw.get("prompt")
        output_n = raw.get("output")
        if output_n is None:
            output_n = raw.get("output_tokens")
        if output_n is None:
            output_n = raw.get("completion_tokens")
        if output_n is None:
            output_n = raw.get("completion")
        try:
            input_v = max(0, int(input_n or 0))
        except (TypeError, ValueError):
            input_v = 0
        try:
            output_v = max(0, int(output_n or 0))
        except (TypeError, ValueError):
            output_v = 0
        if input_v or output_v or "input" in raw or "output" in raw or "prompt_tokens" in raw:
            return {"input": input_v, "output": output_v}
        return None

    for key in ("tokens", "usage", "token_usage"):
        found = _from_mapping(payload.get(key))
        if found:
            return found
    annotation = payload.get("annotation")
    if isinstance(annotation, Mapping):
        for key in ("tokens", "usage", "token_usage"):
            found = _from_mapping(annotation.get(key))
            if found:
                return found
    return {"input": 0, "output": 0}


class HierarchyAgentService:
    """Mailroom: build context, run LLM turn, route blueprints."""

    def __init__(self, *, persistence: PersistenceService | None = None) -> None:
        self.persistence = persistence or PersistenceService()
        self._progress_callback: Callable[[Dict[str, Any]], None] | None = None
        self._usage_totals: Dict[str, int] = {"input": 0, "output": 0}

    # ── persistence (reuse multi_agent store as generic run bag) ──────────

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]:
        row = self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        return {"run": HierarchyRun.from_dict(row).to_dict()}

    def list(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        rows = self.persistence.list_multi_agent_runs(
            self._require_user(user_id),
            project_id=project_id,
            session_id=session_id,
            status=status,
            limit=limit,
        )
        runs = [
            HierarchyRun.from_dict(row).to_dict()
            for row in rows
            if _text(_dict(row).get("schema")) in {SCHEMA, "multi_agent_run_graph_v1", ""}
            or "hierarchy_mode" in _dict(row)
            or _text(_dict(row).get("mode")) in {"child", "parent", "god"}
        ]
        return {"count": len(runs), "runs": runs}

    def stop(self, user_id: str, run_id: str) -> Dict[str, Any]:
        run = HierarchyRun.from_dict(
            self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        )
        now = _utc_now()
        nodes = []
        for n in run.nodes:
            if n.status in {"running", "queued", "idle", "waiting"}:
                n = HierarchyNode(
                    **{
                        **n.to_dict(),
                        "status": "stopped",
                        "updated_at": now,
                        "finished_at": now,
                    }
                )
            nodes.append(n)
        run.nodes = nodes
        run.status = "stopped"
        run.updated_at = now
        return {"run": self._save(run).to_dict()}

    # ── main entry ───────────────────────────────────────────────────────

    def run(
        self,
        *,
        user_id: str,
        objective: str,
        parent_context: Mapping[str, Any],
        turn_id: str,
        child_query_runner: ChildQueryRunner,
        mode: str | None = None,
    ) -> Dict[str, Any]:
        user_token = self._require_user(user_id)
        context = _dict(parent_context)
        project_id = _text(context.get("project_id"))
        session_id = _text(context.get("session_id"))
        if not project_id:
            raise ValueError("project_id is required for hierarchy runs.")
        if not session_id:
            raise ValueError("session_id is required for hierarchy runs.")

        hierarchy_mode = normalize_hierarchy_mode(
            mode
            or context.get("hierarchy_mode")
            or context.get("taskation_mode")
        )
        progress_cb = context.get("hierarchy_progress_callback")
        self._progress_callback = progress_cb if callable(progress_cb) else None
        self._usage_totals = {"input": 0, "output": 0}
        try:
            # Child mode: no tree — single direct execution
            if hierarchy_mode == "child":
                return self._run_child_only(
                    user_id=user_token,
                    objective=objective,
                    context=context,
                    turn_id=turn_id,
                    child_query_runner=child_query_runner,
                )

            model_availability = parse_model_availability(context)
            context = {
                **context,
                "model_availability": model_availability,
            }
            self._active_model_availability = model_availability

            root_role = mode_ceiling_role(hierarchy_mode)
            run_id = _text(context.get("hierarchy_run_id")) or f"hr_{uuid4().hex}"
            now = _utc_now()
            # Root entry model is always the user-chosen prompt model (unrestricted).
            # Parent/child *spawned* nodes are clamped by model_availability allowlists.
            model_token = _text(
                context.get("selected_model_token")
                or _dict(context.get("session_overrides")).get("selected_model_token")
            )
            # Readable execution script ids: g1 / p1 / c1 (mode ceiling)
            root_id = {"god": "g1", "parent": "p1", "child": "c1"}.get(
                root_role, "c1"
            )
            root = HierarchyNode(
                node_id=root_id,
                role=root_role,
                boss_id=None,
                heading=root_role.title(),
                model_token=model_token,
                status="queued",
                charter=objective,
                created_at=now,
                updated_at=now,
            )
            run = HierarchyRun(
                run_id=run_id,
                user_id=user_token,
                project_id=project_id,
                session_id=session_id,
                turn_id=turn_id or None,
                mode=hierarchy_mode,
                status="running",
                objective=objective,
                root_id=root.node_id,
                nodes=[root],
                messages=[],
                created_at=now,
                updated_at=now,
            )
            run = self._save(run)

            # Seed: optional explicit child specs from context (tests / UI hints)
            seed_specs = self._seed_specs(context)
            if seed_specs:
                run = self._apply_seed_creates(run, root, seed_specs)
                run = self._save(run)
            else:
                # Root thinks first: create nodes / act lower / create_irb to human
                run = self._run_node_turn(
                    run,
                    root.node_id,
                    context=context,
                    child_query_runner=child_query_runner,
                    kind="plan",
                )

            dont_stop = bool(
                parent_context.get("dont_stop")
                or parent_context.get("no_caps")
                or (parent_context.get("session_overrides") or {}).get("dont_stop")
            )
            max_nodes_limit = None if dont_stop else _MAX_NODES

            # Wave physics:
            # - only queued nodes are eligible to start (workers / unplanned parents)
            # - bosses that allocated kids sit in "waiting" (not re-worked)
            # - when all direct kids settle → boss synthesizes (bottom-up handoff)
            turns = 0
            while True:
                if not dont_stop and turns >= _MAX_TURNS:
                    break
                turns += 1
                if run.status in {"stopped", "failed", "waiting_user"}:
                    break
                if run.pending_irb:
                    run.status = "waiting_user"
                    break
                pending = [
                    n
                    for n in run.nodes
                    if n.node_id != run.root_id
                    and n.status == "queued"
                    and n.status != "deleted"
                ]
                progressed = False
                for node in list(pending):
                    if (
                        max_nodes_limit is not None
                        and len([n for n in run.nodes if n.status != "deleted"])
                        > max_nodes_limit
                    ):
                        break
                    # Parents/gods without kids: plan first; act lower if still no kids
                    if node.role in {"parent", "god"} and not tree_children(
                        run, node.node_id
                    ):
                        run = self._run_node_turn(
                            run,
                            node.node_id,
                            context=context,
                            child_query_runner=child_query_runner,
                            kind="plan",
                        )
                        progressed = True
                        if not tree_children(run, node.node_id):
                            live = get_node(run, node.node_id)
                            if live and live.status not in {
                                "done",
                                "failed",
                                "stopped",
                                "waiting",
                            }:
                                run = self._run_node_turn(
                                    run,
                                    node.node_id,
                                    context=context,
                                    child_query_runner=child_query_runner,
                                    kind="work",
                                )
                    else:
                        # Child (or boss that already has kids but was re-queued): work
                        run = self._run_node_turn(
                            run,
                            node.node_id,
                            context=context,
                            child_query_runner=child_query_runner,
                            kind="work",
                        )
                        progressed = True

                # Bottom-up: bosses synthesize only when all direct kids are terminal
                for boss in list(run.nodes):
                    if boss.status in {"done", "failed", "stopped", "deleted"}:
                        continue
                    if boss.role == "child" and boss.node_id != run.root_id:
                        continue
                    kids = tree_children(run, boss.node_id)
                    if not kids:
                        continue
                    if all(
                        k.status in {"done", "failed", "blocked", "stopped", "deleted"}
                        for k in kids
                    ):
                        if boss.status in {"waiting", "idle", "running", "queued"}:
                            run = self._run_node_turn(
                                run,
                                boss.node_id,
                                context=context,
                                child_query_runner=child_query_runner,
                                kind="synthesize",
                            )
                            progressed = True

                if not pending and not progressed:
                    # No queued work and no boss synth — root may still need final synth
                    root_node = get_node(run, run.root_id)
                    if root_node and root_node.status not in {
                        "done",
                        "failed",
                        "stopped",
                    }:
                        ups = inbox_up(run, run.root_id)
                        kids = tree_children(run, run.root_id)
                        kids_settled = (not kids) or all(
                            k.status
                            in {"done", "failed", "blocked", "stopped", "deleted"}
                            for k in kids
                        )
                        if kids_settled and (
                            ups
                            or kids
                            or root_node.status in {"waiting", "idle", "running"}
                        ):
                            run = self._run_node_turn(
                                run,
                                run.root_id,
                                context=context,
                                child_query_runner=child_query_runner,
                                kind="synthesize",
                            )
                            continue
                    break

            run = self._finalize(run)
            run = self._save(run)
            return self._payload(run)
        finally:
            self._progress_callback = None
            self._active_model_availability = None
            # Leave totals on the instance only until payload is built above.

    # ── child-only (no tree) ─────────────────────────────────────────────

    def _run_child_only(
        self,
        *,
        user_id: str,
        objective: str,
        context: Dict[str, Any],
        turn_id: str,
        child_query_runner: ChildQueryRunner,
    ) -> Dict[str, Any]:
        # Caller should use normal single-agent path; this is a safety net.
        payload = child_query_runner(
            objective,
            {
                **context,
                "taskation_mode": "single_agent",
                "hierarchy_mode": "child",
                "hierarchy_spawn_depth": 0,
            },
        )
        self._accumulate_usage(payload)
        text = _strip_blueprint_fences(
            _text(payload.get("public_text") or payload.get("response"))
        )
        run_id = f"hr_{uuid4().hex}"
        now = _utc_now()
        node = HierarchyNode(
            node_id="c1",
            role="child",
            boss_id=None,
            heading="Child",
            status="done",
            charter=objective,
            summary=_short(text),
            private_notes=text,
            created_at=now,
            updated_at=now,
            finished_at=now,
        )
        run = HierarchyRun(
            run_id=run_id,
            user_id=user_id,
            project_id=_text(context.get("project_id")),
            session_id=_text(context.get("session_id")),
            turn_id=turn_id or None,
            mode="child",
            status="complete",
            objective=objective,
            root_id=node.node_id,
            nodes=[node],
            public_text=text,
            created_at=now,
            updated_at=now,
        )
        run = self._save(run)
        return self._payload(run)

    # ── node turn ────────────────────────────────────────────────────────

    def _run_node_turn(
        self,
        run: HierarchyRun,
        node_id: str,
        *,
        context: Dict[str, Any],
        child_query_runner: ChildQueryRunner,
        kind: str,
    ) -> HierarchyRun:
        node = get_node(run, node_id)
        if node is None or node.status in {"deleted", "stopped"}:
            return run

        now = _utc_now()
        node = HierarchyNode(
            **{**node.to_dict(), "status": "running", "updated_at": now}
        )
        run = self._replace_node(run, node)

        prompt = self._build_prompt(run, node, kind=kind)
        child_ctx = self._node_context(run, node, context)
        # CRITICAL: never pass the hierarchy instruction dump as the user query.
        # Blueprint menus contain words like "delete_node" which false-trigger
        # destructive governance ("approval before destructive change") on
        # innocent requests like "make a simple 3d game".
        user_query = _text(node.charter) or _text(run.objective) or prompt
        child_ctx = {
            **child_ctx,
            "hierarchy_internal_turn": True,
            "hierarchy_turn_kind": kind,
            "hierarchy_instructions": prompt,
        }
        try:
            payload = child_query_runner(user_query, child_ctx)
        except Exception as exc:
            node = HierarchyNode(
                **{
                    **node.to_dict(),
                    "status": "failed",
                    "summary": _short(exc),
                    "updated_at": _utc_now(),
                    "finished_at": _utc_now(),
                }
            )
            return self._replace_node(run, node)

        self._accumulate_usage(payload)
        public = _text(payload.get("public_text") or payload.get("response"))
        user_facing = _strip_blueprint_fences(public)
        blueprints = self._parse_blueprints(public, payload)
        run = self._apply_blueprints(run, node, blueprints, public_fallback=public)

        node = get_node(run, node_id) or node
        # Live lower work still open? Boss must wait (not re-enter as worker).
        kids_pending = [
            k
            for k in tree_children(run, node_id)
            if k.status in {"queued", "idle", "running", "waiting"}
        ]
        if kind in {"work", "synthesize"} and not kids_pending:
            status = "done"
            if any(
                k.status == "failed" for k in tree_children(run, node_id)
            ) and not _text(node.summary):
                status = "failed"
            node = HierarchyNode(
                **{
                    **node.to_dict(),
                    "status": status,
                    "summary": _text(node.summary) or _short(user_facing or public),
                    "private_notes": user_facing or public or node.private_notes,
                    "updated_at": _utc_now(),
                    "finished_at": _utc_now(),
                }
            )
            run = self._replace_node(run, node)
            # Root finished work/synthesis → full answer is user-facing (not _short).
            if not node.boss_id and user_facing and not run.pending_irb:
                run.public_text = user_facing
            # Auto report up at end of turn (handoff packet, not mid-flight mail)
            if node.boss_id and not any(
                m.blueprint == "create_report"
                and m.from_id == node.node_id
                and m.timestamp >= now
                for m in run.messages
            ):
                run = self._append_message(
                    run,
                    HierarchyMessage(
                        message_id=f"hm_{uuid4().hex}",
                        crud="create",
                        blueprint="create_report",
                        direction="up",
                        from_id=node.node_id,
                        to_id=node.boss_id,
                        timestamp=_utc_now(),
                        body={
                            "status": "done" if status == "done" else "failed",
                            "summary": node.summary,
                            "artifacts": node.artifacts,
                        },
                    ),
                )
        elif kind in {"work", "synthesize"} and kids_pending:
            # Spawned more work mid-turn — wait for lower nodes (do not stay "running")
            node = HierarchyNode(
                **{
                    **node.to_dict(),
                    "status": "waiting",
                    "summary": _text(node.summary)
                    or (_short(user_facing or public) if public else node.summary),
                    "private_notes": user_facing or public or node.private_notes,
                    "updated_at": _utc_now(),
                    "finished_at": None,
                }
            )
            run = self._replace_node(run, node)
        elif kind == "plan":
            # After plan with kids → waiting (boss not eligible until kids settle)
            has_new = any(
                k.status in {"queued", "idle", "waiting", "running"}
                for k in tree_children(run, node_id)
            )
            if has_new:
                node = HierarchyNode(
                    **{
                        **node.to_dict(),
                        "status": "waiting",
                        "summary": _short(user_facing or public) if public else node.summary,
                        "private_notes": user_facing or public or node.private_notes,
                        "updated_at": _utc_now(),
                    }
                )
            else:
                # No spawn — treat public text as self-work result
                node = HierarchyNode(
                    **{
                        **node.to_dict(),
                        "status": "done",
                        "summary": _short(user_facing or public),
                        "private_notes": user_facing or public or node.private_notes,
                        "updated_at": _utc_now(),
                        "finished_at": _utc_now(),
                    }
                )
                # Root answered in prose without spawning: keep the FULL answer.
                # Previously only _short(summary) reached the UI (~400 chars + "...").
                if not node.boss_id and user_facing and not run.pending_irb:
                    run.public_text = user_facing
            run = self._replace_node(run, node)

        return self._save(run)

    def _build_prompt(self, run: HierarchyRun, node: HierarchyNode, *, kind: str) -> str:
        orders = standing_orders(run, node.node_id)
        ups = inbox_up(run, node.node_id)
        kids = tree_children(run, node.node_id)
        order_text = "\n".join(
            f"- [{o.timestamp}] {o.blueprint}: {json.dumps(o.body, ensure_ascii=False)[:500]}"
            for o in orders[-8:]
        ) or "(none)"
        report_text = "\n".join(
            f"- [{u.timestamp}] from {u.from_id}: {json.dumps(u.body, ensure_ascii=False)[:500]}"
            for u in ups[-12:]
        ) or "(none)"
        kids_text = "\n".join(
            f"- {k.node_id} role={k.role} status={k.status} heading={k.heading} summary={_short(k.summary, limit=120)}"
            for k in kids
        ) or "(none)"

        can_create = []
        if node.role == "god":
            can_create = ["parent", "child"]
        elif node.role == "parent":
            can_create = ["child"]

        availability = getattr(self, "_active_model_availability", None) or {
            "parent": [],
            "child": [],
            "parent_specializations": {},
            "child_specializations": {},
        }
        model_help = format_model_availability_help(availability)

        is_top = not node.boss_id
        talk_up_help = ""
        if is_top:
            talk_up_help = """
Talking to the human (ONLY you — top of hierarchy):
Use create_irb / ask_user. That becomes the only user-facing form (IRB).
Fixed field types (UI is a simple fill form — keep blocks short):
  - choose → dropdown (options required)
  - toggle → on/off switch
  - configuration → text / number / multiline / choice fields to type or pick
  - text → short note (optional)
You fill recommended_state (Forge recommendations). Leave human state empty.
They press "Fill with Forge Recommendations" to copy recommended_state → form, then edit / submit.

```hierarchy
{"blueprints": [
  {"blueprint": "create_irb", "crud": "create",
   "title": "Design choices",
   "summary": "Pick options so we can continue.",
   "blocks": [
     {"block_type": "choose", "block_id": "genre", "label": "Genre", "state_key": "choices.genre",
      "options": [{"option_id": "a", "label": "A", "value": "a"}, {"option_id": "b", "label": "B", "value": "b"}]},
     {"block_type": "toggle", "block_id": "mobile", "label": "Mobile", "state_key": "toggles.mobile"},
     {"block_type": "configuration", "block_id": "name", "label": "Name",
      "fields": [{"field_id": "title", "label": "Title", "field_type": "string"}]}
   ],
   "recommended_state": {"choices": {"genre": "a"}, "toggles": {"mobile": true}, "configuration": {"title": "Demo"}}
  }
]}
```
If you do not need a decision from the human, answer in normal prose (no IRB).
"""
        else:
            talk_up_help = """
You are NOT the top. You cannot talk to the human directly.
To need a user decision: create_report up to your boss with ask_up / blockers.
Boss (and eventually top) may open an IRB for the human.
"""

        blueprint_help = f"""
Optional blueprints (CRUD). Emit a fenced block if you want clear routing:

```hierarchy
{{"blueprints": [
  {{"blueprint": "create_node", "crud": "create", "role": "child", "heading": "Name", "goal": "...", "model_token": ""}},
  {{"blueprint": "create_order", "crud": "create", "to": "<node_id or heading>", "goal": "...", "scope": "...", "constraints": "...", "done_when": "..."}},
  {{"blueprint": "create_report", "crud": "create", "status": "done", "summary": "...", "artifacts": [], "ask_up": ""}},
  {{"blueprint": "update_order", "crud": "update", "target_order_id": "...", "change": "..."}},
  {{"blueprint": "retire_node", "crud": "delete", "target_node_id": "..."}},
  {{"blueprint": "cancel_order", "crud": "delete", "target_order_id": "..."}}
]}}
```

You may create roles: {", ".join(can_create) if can_create else "(none — execute only)"}.
You may act lower yourself instead of spawning.
One hop only: command direct reports; report only to your boss.
{model_help}
{talk_up_help}
"""

        kind_line = {
            "plan": "Decide: create lower nodes/orders, act yourself, or (if top) create_irb for the human.",
            "work": "Execute your charter. Produce the result. Report up when done.",
            "synthesize": "Read reports from below. Compress. Report up, finish for the user, or (if top) create_irb if you need a human decision.",
        }.get(kind, "Act.")

        return f"""You are a hierarchy agent.

Role: {node.role}
Node: {node.node_id}
Heading: {node.heading}
Boss: {node.boss_id or "(root — user is above)"}
Mode ceiling for this run: {run.mode}
Turn: {kind} — {kind_line}

User objective:
{run.objective}

Your charter:
{node.charter or run.objective}

Standing orders (down):
{order_text}

Inbox from below (up):
{report_text}

Direct reports:
{kids_text}

{blueprint_help}

Reply with useful work product and/or blueprints. Prefer short summaries when reporting up.
"""

    def _node_context(
        self,
        run: HierarchyRun,
        node: HierarchyNode,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Lower nodes always execute as single-agent leaves (no nested hierarchy loops)."""
        depth = 0
        cursor = node
        while cursor and cursor.boss_id:
            depth += 1
            parent = get_node(run, cursor.boss_id)
            if parent is None:
                break
            cursor = parent

        child_ctx = {
            **context,
            "taskation_mode": "single_agent",
            "hierarchy_mode": "child",
            "hierarchy_run_id": run.run_id,
            "hierarchy_node_id": node.node_id,
            "hierarchy_role": node.role,
            "hierarchy_boss_id": node.boss_id,
            "hierarchy_spawn_depth": depth,
            "multi_agent_spawn_depth": depth,
            "multi_agent_parent_run_id": run.run_id,
            "multi_agent_child_task_id": node.node_id,
            "multi_agent_child_role": "child",
            "super_multi_agent_child_task_id": node.node_id,
        }
        if node.model_token:
            child_ctx["selected_model_token"] = node.model_token
            captured = _dict(child_ctx.get("captured_turn_context"))
            captured["selected_model_token"] = node.model_token
            captured["taskation_mode"] = "single_agent"
            child_ctx["captured_turn_context"] = captured
            overrides = _dict(child_ctx.get("session_overrides"))
            overrides["selected_model_token"] = node.model_token
            overrides["taskation_mode"] = "single_agent"
            child_ctx["session_overrides"] = overrides
        else:
            captured = _dict(child_ctx.get("captured_turn_context"))
            captured["taskation_mode"] = "single_agent"
            child_ctx["captured_turn_context"] = captured
            overrides = _dict(child_ctx.get("session_overrides"))
            overrides["taskation_mode"] = "single_agent"
            child_ctx["session_overrides"] = overrides
        return child_ctx

    # ── blueprints ───────────────────────────────────────────────────────

    def _parse_blueprints(
        self, public: str, payload: Mapping[str, Any]
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        # Explicit structured field
        for key in ("hierarchy_blueprints", "blueprints"):
            raw = payload.get(key)
            if isinstance(raw, list):
                rows.extend(_dict(item) for item in raw if isinstance(item, Mapping))
            elif isinstance(raw, Mapping) and isinstance(raw.get("blueprints"), list):
                rows.extend(
                    _dict(item)
                    for item in raw["blueprints"]
                    if isinstance(item, Mapping)
                )

        for match in _BLUEPRINT_FENCE.finditer(public or ""):
            blob = match.group(1).strip()
            try:
                data = json.loads(blob)
            except json.JSONDecodeError:
                continue
            if isinstance(data, list):
                rows.extend(_dict(item) for item in data if isinstance(item, Mapping))
            elif isinstance(data, Mapping):
                if isinstance(data.get("blueprints"), list):
                    rows.extend(
                        _dict(item)
                        for item in data["blueprints"]
                        if isinstance(item, Mapping)
                    )
                elif _text(data.get("blueprint")):
                    rows.append(dict(data))
        return rows

    def _apply_blueprints(
        self,
        run: HierarchyRun,
        actor: HierarchyNode,
        blueprints: List[Dict[str, Any]],
        *,
        public_fallback: str,
    ) -> HierarchyRun:
        if not blueprints:
            if public_fallback and not actor.summary:
                actor = HierarchyNode(
                    **{
                        **actor.to_dict(),
                        "summary": _short(public_fallback),
                        "updated_at": _utc_now(),
                    }
                )
                run = self._replace_node(run, actor)
            return run

        for raw in blueprints:
            bp = _text(raw.get("blueprint") or raw.get("type") or raw.get("kind")).lower()
            crud = _text(raw.get("crud"), "create").lower()
            if bp == "create_node" or (crud == "create" and _text(raw.get("role"))):
                run = self._bp_create_node(run, actor, raw)
            elif bp == "create_order":
                run = self._bp_create_order(run, actor, raw)
            elif bp == "create_report":
                run = self._bp_create_report(run, actor, raw)
            elif bp in {"create_irb", "ask_user"}:
                run = self._bp_create_irb(run, actor, raw)
            elif bp == "update_order":
                run = self._bp_update_order(run, actor, raw)
            elif bp == "update_node":
                run = self._bp_update_node(run, actor, raw)
            elif bp in {"delete_node", "retire_node"}:
                run = self._bp_delete_node(run, actor, raw)
            elif bp in {"delete_order", "cancel_order"}:
                run = self._bp_delete_order(run, actor, raw)
            elif _text(raw.get("summary")) and actor.boss_id:
                run = self._bp_create_report(run, actor, raw)

        if public_fallback:
            actor_live = get_node(run, actor.node_id) or actor
            if not actor_live.summary:
                actor_live = HierarchyNode(
                    **{
                        **actor_live.to_dict(),
                        "summary": _short(public_fallback),
                        "updated_at": _utc_now(),
                    }
                )
                run = self._replace_node(run, actor_live)
        return run

    def _bp_create_node(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        role = _text(raw.get("role"), "child").lower()
        if role not in {"parent", "child"}:
            role = "child"
        if not can_create_role(actor.role, role):
            return run  # illegal hop / ceiling — drop, no drama
        if len([n for n in run.nodes if n.status != "deleted"]) >= _MAX_NODES:
            return run
        # Parent mode cannot create parents
        if run.mode == "parent" and role == "parent":
            return run
        now = _utc_now()
        node_id = _text(raw.get("node_id")) or self._allocate_script_node_id(
            run, actor, role
        )
        # Guard against accidental collisions
        if get_node(run, node_id) is not None:
            node_id = self._allocate_script_node_id(run, actor, role, force_unique=True)
        heading = _text(raw.get("heading") or raw.get("name")) or role.title()
        goal = _text(raw.get("goal") or raw.get("charter") or raw.get("task"))
        model = _text(raw.get("model_token") or raw.get("model")) or _text(
            actor.model_token
        )
        availability = getattr(self, "_active_model_availability", None) or {
            "parent": [],
            "child": [],
        }
        model = resolve_role_model(model, role, availability)
        child = HierarchyNode(
            node_id=node_id,
            role=role,
            boss_id=actor.node_id,
            heading=heading,
            model_token=model,
            status="queued",
            charter=goal or run.objective,
            created_at=now,
            updated_at=now,
        )
        run.nodes = [*run.nodes, child]
        # Standing order = charter
        if goal:
            run = self._append_message(
                run,
                HierarchyMessage(
                    message_id=f"hm_{uuid4().hex}",
                    crud="create",
                    blueprint="create_order",
                    direction="down",
                    from_id=actor.node_id,
                    to_id=node_id,
                    timestamp=now,
                    body={
                        "goal": goal,
                        "scope": _text(raw.get("scope")),
                        "constraints": _text(raw.get("constraints")),
                        "done_when": _text(raw.get("done_when")),
                    },
                ),
            )
        run.updated_at = now
        return run

    def _bp_create_order(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        to_token = _text(raw.get("to") or raw.get("to_id") or raw.get("target"))
        target = self._resolve_direct_report(run, actor, to_token)
        if target is None:
            return run
        now = _utc_now()
        body = {
            "goal": _text(raw.get("goal") or raw.get("task") or raw.get("charter")),
            "scope": _text(raw.get("scope")),
            "constraints": _text(raw.get("constraints")),
            "done_when": _text(raw.get("done_when")),
            "authority": _text(raw.get("authority")),
        }
        if body["goal"] and not target.charter:
            target = HierarchyNode(
                **{
                    **target.to_dict(),
                    "charter": body["goal"],
                    "updated_at": now,
                    "status": "queued" if target.status == "idle" else target.status,
                }
            )
            run = self._replace_node(run, target)
        return self._append_message(
            run,
            HierarchyMessage(
                message_id=f"hm_{uuid4().hex}",
                crud="create",
                blueprint="create_order",
                direction="down",
                from_id=actor.node_id,
                to_id=target.node_id,
                timestamp=now,
                body=body,
                supersedes=_text(raw.get("supersedes")) or None,
            ),
        )

    def _bp_create_irb(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        """Top talks to human via IRB. Non-top → report ask_up instead."""
        if actor.boss_id:
            return self._bp_create_report(
                run,
                actor,
                {
                    "status": "blocked",
                    "summary": _text(raw.get("summary") or raw.get("title"))
                    or "Need a user decision from hierarchy top.",
                    "ask_up": _text(raw.get("ask_up") or raw.get("title"))
                    or "user_decision",
                    "artifacts": [
                        {
                            "kind": "irb_request",
                            "title": _text(raw.get("title")),
                            "blocks": _list(raw.get("blocks")),
                            "recommended_state": _dict(raw.get("recommended_state")),
                        }
                    ],
                },
            )

        blocks_in = [
            dict(item)
            for item in _list(raw.get("blocks") or raw.get("fields"))
            if isinstance(item, Mapping)
        ]
        # Model supplies recommendations when creating the IRB (not auto-applied to state).
        recommended = _dict(raw.get("recommended_state"))
        rec_choices = _dict(recommended.get("choices"))
        rec_toggles = {
            str(k): bool(v) for k, v in _dict(recommended.get("toggles")).items()
        }
        rec_config = _dict(recommended.get("configuration"))

        # Normalize minimal field types only; harvest recs from raw blocks.
        blocks: List[Dict[str, Any]] = []
        for index, item in enumerate(blocks_in, start=1):
            btype = _text(item.get("block_type") or item.get("type"), "choose").lower()
            if btype not in {"choose", "configuration", "toggle", "text"}:
                btype = "choose"
            block_id = _text(item.get("block_id")) or f"field_{index}"
            state_key = _text(item.get("state_key")) or (
                f"choices.{block_id}"
                if btype == "choose"
                else f"toggles.{block_id}"
                if btype == "toggle"
                else "configuration"
            )
            leaf = state_key.split(".", 1)[-1] if "." in state_key else (
                block_id if btype != "configuration" else ""
            )
            block: Dict[str, Any] = {
                "block_id": block_id,
                "block_type": btype,
                "label": _text(item.get("label")) or block_id,
                "description": _text(item.get("description")),
                "state_key": state_key,
                "required": bool(item.get("required", btype == "choose")),
            }
            if btype == "choose":
                block["selection"] = _text(item.get("selection"), "single")
                block["options"] = [
                    dict(opt)
                    for opt in _list(item.get("options"))
                    if isinstance(opt, Mapping)
                ]
                if "recommendation" in item:
                    block["recommendation"] = item.get("recommendation")
                    if leaf and leaf not in rec_choices:
                        rec_choices[leaf] = item.get("recommendation")
            elif btype == "toggle":
                block["default_value"] = bool(item.get("default_value", False))
                if "recommendation" in item:
                    block["recommendation"] = bool(item.get("recommendation"))
                    if leaf and leaf not in rec_toggles:
                        rec_toggles[leaf] = bool(item.get("recommendation"))
                elif leaf and leaf not in rec_toggles and "default_value" in item:
                    rec_toggles[leaf] = bool(item.get("default_value"))
            elif btype == "configuration":
                fields = [
                    dict(field)
                    for field in _list(item.get("fields"))
                    if isinstance(field, Mapping)
                ]
                block["fields"] = fields
                for field in fields:
                    fid = _text(field.get("field_id"))
                    if fid and fid not in rec_config and "recommendation" in field:
                        rec_config[fid] = field.get("recommendation")
            elif btype == "text":
                block["text"] = _text(item.get("text") or item.get("description"))
            blocks.append(block)

        if not blocks:
            # Empty IRB is not a real ask — ignore
            return run

        title = _text(raw.get("title"), "Decision")
        summary = _text(raw.get("summary")) or "Pick what you want, then submit."
        irb_id = _text(raw.get("irb_id")) or f"irb.{run.run_id}.top"
        now = _utc_now()
        # I choose: empty state until user picks or applies Forge's recommendations.
        empty_state = {
            "choices": {},
            "toggles": {},
            "configuration": {},
            "selected_file_refs": [],
            "selected_tool_ids": [],
            "selected_runnable_file_refs": [],
            "selected_resource_ids": [],
            "tool_approvals": {},
        }
        recommended_state = {
            "choices": rec_choices,
            "toggles": rec_toggles,
            "configuration": rec_config,
            "selected_file_refs": [],
            "selected_tool_ids": [],
            "selected_runnable_file_refs": [],
            "selected_resource_ids": [],
            "tool_approvals": {},
        }
        irb = {
            "schema": "forge_irb_v2",
            "irb_id": irb_id,
            "project_id": run.project_id,
            "session_id": run.session_id,
            "turn_id": run.turn_id,
            "sequence": 1,
            "session_index": 1,
            "revision": 0,
            "target": "hierarchy_top",
            "mode": "i_choose",
            "status": "waiting",
            "title": title,
            "summary": summary,
            "blocks": blocks,
            "actions": [
                {
                    "action_id": "action.fill_recommendations",
                    "action_type": "fill_with_recommendations",
                    "label": "Fill with Forge Recommendations",
                    "primary": False,
                    "disabled": not bool(rec_choices or rec_toggles or rec_config),
                },
                {
                    "action_id": "action.submit_continue",
                    "action_type": "submit_and_continue",
                    "label": "submit",
                    "primary": True,
                },
            ],
            "state": dict(empty_state),
            "recommended_state": recommended_state,
            "resources": [],
            "continuity": {
                "project_id": run.project_id,
                "session_id": run.session_id,
                "turn_id": run.turn_id,
                "hierarchy_run_id": run.run_id,
                "hierarchy_root_id": run.root_id,
                "target": "hierarchy_top",
                "source": "hierarchy_top_create_irb",
            },
            "source": {
                "kind": "hierarchy_top",
                "source_id": actor.node_id,
            },
            "metadata": {
                "artifact_kind": "irb",
                "editable": True,
                "target": "hierarchy_top",
                "from_hierarchy": True,
                "hierarchy_run_id": run.run_id,
            },
            "created_at": now,
            "updated_at": now,
        }
        run.pending_irb = irb
        run.status = "waiting_user"
        run.public_text = summary
        actor = HierarchyNode(
            **{
                **actor.to_dict(),
                "status": "idle",
                "summary": summary,
                "updated_at": now,
            }
        )
        run = self._replace_node(run, actor)
        run = self._append_message(
            run,
            HierarchyMessage(
                message_id=f"hm_{uuid4().hex}",
                crud="create",
                blueprint="create_irb",
                direction="up",
                from_id=actor.node_id,
                to_id="user",
                timestamp=now,
                body={"irb_id": irb_id, "title": title, "summary": summary},
            ),
        )
        return run

    def _bp_create_report(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        if not actor.boss_id:
            # Root report becomes public text
            summary = _text(raw.get("summary") or raw.get("result"))
            if summary:
                run.public_text = summary
                actor = HierarchyNode(
                    **{
                        **actor.to_dict(),
                        "summary": summary,
                        "updated_at": _utc_now(),
                    }
                )
                run = self._replace_node(run, actor)
            return run
        artifacts = [
            dict(a)
            for a in _list(raw.get("artifacts"))
            if isinstance(a, Mapping)
        ]
        summary = _text(raw.get("summary") or raw.get("result"))
        status = _text(raw.get("status"), "done").lower()
        actor = HierarchyNode(
            **{
                **actor.to_dict(),
                "summary": summary or actor.summary,
                "artifacts": artifacts or actor.artifacts,
                "updated_at": _utc_now(),
            }
        )
        run = self._replace_node(run, actor)
        return self._append_message(
            run,
            HierarchyMessage(
                message_id=f"hm_{uuid4().hex}",
                crud="create",
                blueprint="create_report",
                direction="up",
                from_id=actor.node_id,
                to_id=actor.boss_id,
                timestamp=_utc_now(),
                body={
                    "status": status,
                    "summary": summary,
                    "artifacts": artifacts,
                    "blockers": _text(raw.get("blockers")),
                    "ask_up": _text(raw.get("ask_up")),
                },
                in_reply_to=_text(raw.get("in_reply_to")) or None,
            ),
        )

    def _bp_update_order(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        to_token = _text(raw.get("to") or raw.get("to_id"))
        target = self._resolve_direct_report(run, actor, to_token)
        target_id = target.node_id if target else _text(raw.get("to_id"))
        if not target_id:
            return run
        # Must be direct report
        if target is None:
            node = get_node(run, target_id)
            if not node or node.boss_id != actor.node_id:
                return run
        return self._append_message(
            run,
            HierarchyMessage(
                message_id=f"hm_{uuid4().hex}",
                crud="update",
                blueprint="update_order",
                direction="down",
                from_id=actor.node_id,
                to_id=target_id,
                timestamp=_utc_now(),
                body={
                    "target_order_id": _text(raw.get("target_order_id")),
                    "change": _text(raw.get("change") or raw.get("goal")),
                    "reason": _text(raw.get("reason")),
                },
                supersedes=_text(raw.get("target_order_id") or raw.get("supersedes"))
                or None,
            ),
        )

    def _bp_update_node(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        target = self._resolve_direct_report(
            run, actor, _text(raw.get("target_node_id") or raw.get("to"))
        )
        if target is None:
            return run
        charter = _text(raw.get("charter") or raw.get("goal"))
        heading = _text(raw.get("heading"))
        updates = {**target.to_dict(), "updated_at": _utc_now()}
        if charter:
            updates["charter"] = charter
        if heading:
            updates["heading"] = heading
        return self._replace_node(run, HierarchyNode(**updates))

    def _bp_delete_node(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        target = self._resolve_direct_report(
            run, actor, _text(raw.get("target_node_id") or raw.get("to"))
        )
        if target is None:
            return run
        # Top hierarchy order: retire cascades to the whole subtree
        return self._cascade_retire(run, target.node_id)

    def _cascade_retire(self, run: HierarchyRun, root_node_id: str) -> HierarchyRun:
        """Mark node and all descendants deleted (top-down cancel)."""
        now = _utc_now()
        to_kill = {root_node_id}
        changed = True
        while changed:
            changed = False
            for n in run.nodes:
                if n.status == "deleted":
                    continue
                if n.boss_id in to_kill and n.node_id not in to_kill:
                    to_kill.add(n.node_id)
                    changed = True
        nodes: List[HierarchyNode] = []
        for n in run.nodes:
            if n.node_id in to_kill and n.status != "deleted":
                nodes.append(
                    HierarchyNode(
                        **{
                            **n.to_dict(),
                            "status": "deleted",
                            "updated_at": now,
                            "finished_at": now,
                        }
                    )
                )
            else:
                nodes.append(n)
        run.nodes = nodes
        run.updated_at = now
        return run

    def _allocate_script_node_id(
        self,
        run: HierarchyRun,
        actor: HierarchyNode,
        role: str,
        *,
        force_unique: bool = False,
    ) -> str:
        """Readable execution ids: g1.p1, g1.p1.c1, g1.c1, …"""
        letter = "p" if role == "parent" else "c" if role == "child" else "n"
        boss = _text(actor.node_id) or "n0"
        # Count existing same-role direct reports (including deleted for stable numbers)
        same_role = [
            n
            for n in run.nodes
            if n.boss_id == actor.node_id and n.role == role
        ]
        seq = len(same_role) + 1
        if force_unique:
            seq = max(seq, 1)
            while True:
                candidate = f"{boss}.{letter}{seq}"
                if get_node(run, candidate) is None:
                    return candidate
                seq += 1
        return f"{boss}.{letter}{seq}"

    def _bp_delete_order(
        self, run: HierarchyRun, actor: HierarchyNode, raw: Mapping[str, Any]
    ) -> HierarchyRun:
        to_token = _text(raw.get("to") or raw.get("to_id"))
        target = self._resolve_direct_report(run, actor, to_token)
        target_id = target.node_id if target else ""
        if not target_id:
            return run
        return self._append_message(
            run,
            HierarchyMessage(
                message_id=f"hm_{uuid4().hex}",
                crud="delete",
                blueprint="delete_order",
                direction="down",
                from_id=actor.node_id,
                to_id=target_id,
                timestamp=_utc_now(),
                body={"target_order_id": _text(raw.get("target_order_id"))},
                supersedes=_text(raw.get("target_order_id")) or None,
            ),
        )

    def _resolve_direct_report(
        self, run: HierarchyRun, actor: HierarchyNode, token: str
    ) -> HierarchyNode | None:
        token = _text(token)
        kids = tree_children(run, actor.node_id)
        if not token and len(kids) == 1:
            return kids[0]
        for k in kids:
            if k.node_id == token or k.heading.lower() == token.lower():
                return k
        return None

    # ── seed from context (optional hints, not phase machines) ───────────

    def _seed_specs(self, context: Mapping[str, Any]) -> List[Dict[str, Any]]:
        for key in (
            "hierarchy_create_nodes",
            "hierarchy_nodes",
            "multi_agent_child_tasks",
            "super_multi_agent_commands",
        ):
            raw = context.get(key)
            if isinstance(raw, list) and raw:
                return [_dict(item) for item in raw if isinstance(item, Mapping)]
        return []

    def _apply_seed_creates(
        self,
        run: HierarchyRun,
        root: HierarchyNode,
        specs: List[Dict[str, Any]],
    ) -> HierarchyRun:
        for spec in specs:
            role = _text(spec.get("role"), "child").lower()
            if role in {"owner", "worker", "reviewer", "implementation"}:
                # Map old BS roles → child (or parent if spawn_owner)
                if role in {"owner"} or _text(spec.get("kind")) == "spawn_owner":
                    role = "parent" if run.mode == "god" else "child"
                else:
                    role = "child"
            if run.mode == "parent":
                role = "child"
            if run.mode == "god" and _text(spec.get("kind")) in {
                "spawn_owner",
                "create_parent",
            }:
                role = "parent"
            payload = {
                "role": role,
                "heading": _text(
                    spec.get("heading") or spec.get("name") or spec.get("title")
                )
                or role.title(),
                "goal": _text(
                    spec.get("goal")
                    or spec.get("bounded_task")
                    or spec.get("task")
                    or spec.get("charter")
                ),
                "model_token": _text(spec.get("model_token") or spec.get("model")),
                "scope": _text(spec.get("scope")),
                "constraints": _text(spec.get("constraints")),
                "done_when": _text(spec.get("done_when") or spec.get("acceptance_check")),
            }
            run = self._bp_create_node(run, root, payload)
        return run

    # ── finalize / payload ───────────────────────────────────────────────

    def _finalize(self, run: HierarchyRun) -> HierarchyRun:
        root = get_node(run, run.root_id)
        now = _utc_now()
        if run.pending_irb:
            run.status = "waiting_user"
            run.public_text = _text(run.pending_irb.get("summary")) or (
                (root.private_notes if root else "")
                or (root.summary if root else "")
            ) or "Waiting on your choices."
            run.updated_at = now
            return run
        if not run.public_text and root:
            # Prefer full private notes over truncated summary.
            run.public_text = _text(root.private_notes) or root.summary
        if not run.public_text:
            # compress leaf summaries
            parts = [
                f"**{n.heading}:** {n.summary}"
                for n in run.nodes
                if n.summary and n.node_id != run.root_id and n.status != "deleted"
            ]
            run.public_text = "\n\n".join(parts) or "Hierarchy run finished."
        if root and root.status not in {"done", "failed", "stopped"}:
            root = HierarchyNode(
                **{
                    **root.to_dict(),
                    "status": "done",
                    "summary": root.summary or _short(run.public_text),
                    "private_notes": root.private_notes or run.public_text,
                    "updated_at": now,
                    "finished_at": now,
                }
            )
            run = self._replace_node(run, root)
        failed = any(n.status == "failed" for n in run.nodes if n.status != "deleted")
        run.status = "failed" if failed and not run.public_text else "complete"
        run.updated_at = now
        return run

    def _payload(self, run: HierarchyRun) -> Dict[str, Any]:
        graph = run.to_dict()
        public = run.public_text or "Done."
        status = run.status
        if status == "waiting_user":
            status = "waiting"
        elif status == "complete":
            status = "complete"
        elif status == "failed":
            status = "failed"
        else:
            status = status if status in {"blocked", "stopped"} else "complete"
        pending = dict(run.pending_irb or {})
        usage = {
            "input": max(0, int(self._usage_totals.get("input") or 0)),
            "output": max(0, int(self._usage_totals.get("output") or 0)),
        }
        payload: Dict[str, Any] = {
            "response": public,
            "public_text": public,
            "status": status,
            "hierarchy_run_id": run.run_id,
            "hierarchy_run": graph,
            "hierarchy_mode": run.mode,
            # Compat keys so old UI slots can detect something until cut over
            "multi_agent_run_id": run.run_id if run.mode == "parent" else None,
            "super_multi_agent_run_id": run.run_id if run.mode == "god" else None,
            "multi_agent_run_graph": graph if run.mode == "parent" else None,
            "super_multi_agent_run_graph": graph if run.mode == "god" else None,
            "model_used": (get_node(run, run.root_id) or HierarchyNode(
                node_id="", role="child", boss_id=None, heading=""
            )).model_token,
            # Real aggregated usage from leaf LLM turns (not UI text estimates).
            "tokens": dict(usage),
            "usage": dict(usage),
            "annotation": {
                "hierarchy_run_id": run.run_id,
                "hierarchy_mode": run.mode,
                "nodes": len([n for n in run.nodes if n.status != "deleted"]),
                "tokens": dict(usage),
            },
            "steps": [
                {
                    "thought": f"{run.mode.title()} hierarchy: context in, agent decides, messages out.",
                    "tool_calls": [
                        {
                            "name": "hierarchy_run",
                            "arguments": {"run_id": run.run_id, "mode": run.mode},
                        }
                    ],
                    "annotation": {"tokens": dict(usage)} if (usage["input"] or usage["output"]) else {},
                }
            ],
        }
        # Only top talks to the human — and only via IRB when it chose create_irb.
        if pending and pending.get("blocks"):
            payload["irb"] = pending
            payload["proposed_irb"] = pending
            payload["response_interaction"] = pending
            payload["status"] = "waiting"
        return payload

    def _accumulate_usage(self, payload: Mapping[str, Any]) -> None:
        found = _extract_payload_tokens(payload)
        self._usage_totals["input"] = max(
            0, int(self._usage_totals.get("input") or 0)
        ) + found["input"]
        self._usage_totals["output"] = max(
            0, int(self._usage_totals.get("output") or 0)
        ) + found["output"]


    # ── helpers ──────────────────────────────────────────────────────────

    def _replace_node(self, run: HierarchyRun, node: HierarchyNode) -> HierarchyRun:
        run.nodes = [node if n.node_id == node.node_id else n for n in run.nodes]
        run.updated_at = _utc_now()
        return run

    def _append_message(self, run: HierarchyRun, message: HierarchyMessage) -> HierarchyRun:
        run.messages = [*run.messages, message]
        run.updated_at = _utc_now()
        return run

    def _save(self, run: HierarchyRun) -> HierarchyRun:
        payload = run.to_dict()
        saved = self.persistence.upsert_multi_agent_run(run.user_id, payload)
        result = HierarchyRun.from_dict(saved)
        self._emit_progress(result)
        return result

    def _emit_progress(self, run: HierarchyRun) -> None:
        cb = self._progress_callback
        if not callable(cb):
            return
        try:
            cb(run.to_dict())
        except Exception:
            # Progress is best-effort — never fail the hierarchy run for UI stream errors.
            pass

    def _require_user(self, user_id: str) -> str:
        token = _text(user_id)
        if not token:
            raise ValueError("user_id is required.")
        return token
