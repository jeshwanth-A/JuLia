"""Governed Nonstop runtime service.

Phase 16 implements a bounded Single Agent + Nonstop backend loop. The service
owns run state, checkpoints, lifecycle controls, and the one-iteration dispatch
path into the existing Forge agent service. It deliberately does not spawn
Multi/Super agents or bypass Forge-owned tools, memory, or response controls.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from threading import RLock
from time import perf_counter
from typing import Any, Dict, List
from uuid import uuid4

from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.persistence_service import PersistenceService
from system.contracts.action_truth_v1 import (
    ACTION_TRUTH_STATES,
    ActionTruthEntry,
    ActionTruthRecord,
    normalize_action_truth_record,
)
from system.contracts.nonstop_state_v1 import (
    NonstopBudget,
    NonstopCheckpoint,
    NonstopFailureState,
    NonstopNextIntent,
    NonstopRunState,
)
from system.contracts.runtime_axes_v1 import (
    normalize_agent_structure_mode,
    normalize_capability_selection,
    normalize_control_policy,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope


_TERMINAL_STATUSES = {"stopped", "completed", "failed", "budget_exhausted"}
_ACTIVE_STATUSES = {"active", "recovering"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _safe_error_message(exc: BaseException) -> str:
    message = " ".join(str(exc).split())
    if not message:
        return type(exc).__name__
    return message[:500]


def _memory_scope_alias(value: Any) -> str:
    token = str(value or "").strip().lower()
    aliases = {
        "current_session": "conversation",
        "session": "conversation",
        "current_project": "project",
        "all_projects": "workspace",
    }
    return normalize_memory_scope(aliases.get(token, token))


def _budget_from_payload(payload: Any, *, dont_stop: bool = False) -> NonstopBudget:
    source = _mapping_to_dict(payload)
    if dont_stop or source.get("dont_stop") or source.get("no_caps"):
        defaults = {
            "max_iterations": None,
            "max_consecutive_failures": 100,
            "max_no_progress_iterations": 100,
            **source,
        }
    else:
        defaults = {
            "max_iterations": 3,
            "max_consecutive_failures": 2,
            "max_no_progress_iterations": 2,
            **source,
        }
    return NonstopBudget.from_dict(defaults)


def _short_summary(value: Any, *, limit: int = 220) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


class NonstopRunService:
    """Service boundary for Phase 16 Nonstop runs."""

    def __init__(
        self,
        *,
        persistence: PersistenceService | None = None,
        agent_service: AgentService | None = None,
    ) -> None:
        self.persistence = persistence or PersistenceService()
        self.agent_service = agent_service or AgentService()
        self._lock = RLock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        user_token = self._require_user(user_id)
        project_id = _optional_text(payload.get("project_id"))
        session_id = _optional_text(payload.get("session_id"))
        objective = _optional_text(payload.get("objective"))
        if not objective:
            objective = _optional_text(payload.get("text"))
        if not objective:
            raise ValueError("objective is required.")

        project, conversation = self._ensure_project_session(
            user_token,
            project_id=project_id,
            session_id=session_id,
        )
        agent_structure = normalize_agent_structure_mode(
            payload.get("agent_structure") or payload.get("taskation_mode")
        )
        if agent_structure != "single":
            raise ValueError("Phase 16 supports Single Agent Nonstop only.")

        capability_selection = normalize_capability_selection(
            payload.get("capability_selection"),
            legacy_execution_mode=payload.get("execution_mode"),
        )
        control_policy = normalize_control_policy(payload.get("control_policy"))
        run_id = _optional_text(payload.get("nonstop_run_id")) or f"nsr_{uuid4().hex}"
        now = _utc_now()
        next_intent = self._next_intent(
            kind="inspect",
            summary="Start the first governed Nonstop iteration.",
            rationale="The run has just been created and needs an initial scoped pass.",
            required_capabilities=capability_selection,
        )
        dont_stop = bool(payload.get("dont_stop") or payload.get("no_caps"))
        state = NonstopRunState(
            run_id=run_id,
            user_id=user_token,
            project_id=str(project["id"]),
            session_id=str(conversation["id"]),
            status="active",
            objective=objective,
            current_state={
                "objective_summary": _short_summary(objective),
                "latest_user_request": _short_summary(
                    payload.get("latest_user_request") or objective
                ),
                "known_context": list(payload.get("known_context") or []),
                "active_files": list(payload.get("active_files") or []),
                "active_tools": list(payload.get("active_tools") or []),
                "active_programs": list(payload.get("active_programs") or []),
                "capability_resolution": None,
                "open_questions": list(payload.get("open_questions") or []),
                "known_risks": list(payload.get("known_risks") or []),
                "last_checkpoint_summary": None,
                "last_verified_result": None,
                "last_blocker": None,
            },
            budget=_budget_from_payload(payload.get("budget"), dont_stop=dont_stop),
            next_intent=next_intent,
            continuation_state=_mapping_to_dict(payload.get("continuation_state")),
            selected_model_token=_optional_text(payload.get("selected_model_token")),
            agent_structure=agent_structure,
            capability_selection=capability_selection,
            control_policy=control_policy,
            memory_scope=_memory_scope_alias(payload.get("memory_scope")),
            access_scope=normalize_access_scope(payload.get("access_scope")),
            created_by_turn_id=_optional_text(payload.get("created_by_turn_id"))
            or None,
            started_at=now,
            updated_at=now,
        )
        state = self._save_state(state)
        if bool(payload.get("run_immediately") or payload.get("auto_start")):
            return self.run_until_idle(
                user_token,
                state.run_id,
                max_iterations=int(payload.get("max_auto_iterations") or 1),
            )
        return self._response(state)

    def list(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        rows = self.persistence.list_nonstop_runs(
            self._require_user(user_id),
            project_id=project_id,
            session_id=session_id,
            status=status,
            limit=limit,
        )
        runs = [NonstopRunState.from_dict(row).to_dict() for row in rows]
        return {"count": len(runs), "runs": runs}

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]:
        return self._response(self._load_state(user_id, run_id))

    def pause(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._load_state(user_id, run_id)
            if self._is_duplicate_control(state, "pause", client_action_id):
                return self._response(state)
            state = self._with_control_key(state, "pause", client_action_id)
            if state.status in _TERMINAL_STATUSES:
                return self._response(state)
            now = _utc_now()
            truth = self._control_truth(
                state,
                action="pause",
                state_name="blocked",
                summary="Pause requested; no new Nonstop iteration will start.",
            )
            checkpoint = self._checkpoint(
                state,
                summary="Pause requested.",
                action_truth=truth,
                stop_reason="user_paused",
            )
            state = replace(
                state,
                status="paused",
                paused=True,
                pause_requested=True,
                stop_reason="user_paused",
                paused_at=now,
                updated_at=now,
                last_action_truth=truth,
                checkpoints=[*state.checkpoints, checkpoint],
            )
            return self._response(self._save_state(state))

    def resume(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
        max_iterations: int = 1,
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._load_state(user_id, run_id)
            if self._is_duplicate_control(state, "resume", client_action_id):
                return self._response(state)
            state = self._with_control_key(state, "resume", client_action_id)
            if state.status in _TERMINAL_STATUSES:
                return self._response(state)
            state = replace(
                state,
                status="active",
                paused=False,
                pause_requested=False,
                stop_reason=None,
                paused_at=None,
                updated_at=_utc_now(),
            )
            self._save_state(state)
        return self.run_until_idle(user_id, run_id, max_iterations=max_iterations)

    def stop(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
        reason: str = "user_stopped",
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._load_state(user_id, run_id)
            if self._is_duplicate_control(state, "stop", client_action_id):
                return self._response(state)
            state = self._with_control_key(state, "stop", client_action_id)
            now = _utc_now()
            truth = self._control_truth(
                state,
                action="stop",
                state_name="blocked",
                summary="Stop persisted; this Nonstop run will not do more work.",
            )
            checkpoint = self._checkpoint(
                state,
                summary="Run stopped.",
                action_truth=truth,
                stop_reason=reason,
            )
            state = replace(
                state,
                status="stopped",
                stopped=True,
                paused=False,
                pause_requested=False,
                stop_reason=reason,
                stopped_at=now,
                updated_at=now,
                active_turn_id=None,
                last_action_truth=truth,
                checkpoints=[*state.checkpoints, checkpoint],
            )
            return self._response(self._save_state(state))

    def retry(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
        max_iterations: int = 1,
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._load_state(user_id, run_id)
            if self._is_duplicate_control(state, "retry", client_action_id):
                return self._response(state)
            if not (state.failure_state or state.status in {"blocked", "failed"}):
                raise ValueError("retry requires a failed or blocked Nonstop run.")
            failure = state.failure_state
            if failure is not None and failure.retry_count >= state.budget.max_consecutive_failures:
                raise ValueError("retry limit exceeded for this Nonstop run.")
            retry_failure = (
                replace(
                    failure,
                    retry_count=failure.retry_count + 1,
                    last_retry_at=_utc_now(),
                )
                if failure is not None
                else None
            )
            state = self._with_control_key(state, "retry", client_action_id)
            state = replace(
                state,
                status="active",
                paused=False,
                pause_requested=False,
                stopped=False,
                stop_reason=None,
                failure_state=retry_failure,
                updated_at=_utc_now(),
            )
            self._save_state(state)
        return self.run_until_idle(user_id, run_id, max_iterations=max_iterations)

    def recover(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._load_state(user_id, run_id)
            if self._is_duplicate_control(state, "recover", client_action_id):
                return self._response(state)
            if state.status in {"stopped", "completed", "budget_exhausted"}:
                return self._response(state)
            state = self._with_control_key(state, "recover", client_action_id)
            latest = state.checkpoints[-1] if state.checkpoints else None
            current_state = dict(state.current_state)
            if latest is not None:
                current_state["last_checkpoint_summary"] = latest.summary
                current_state["last_verified_result"] = self._latest_verified(
                    latest.action_truth
                )
            truth = self._control_truth(
                state,
                action="recover",
                state_name="attempted",
                summary="Recovered persisted Nonstop state from latest checkpoint.",
            )
            checkpoint = self._checkpoint(
                state,
                summary="Run state recovered and paused for confirmation.",
                action_truth=truth,
                stop_reason="checkpoint_reached",
            )
            state = replace(
                state,
                status="paused",
                paused=True,
                pause_requested=True,
                current_state=current_state,
                active_turn_id=None,
                last_action_truth=truth,
                checkpoints=[*state.checkpoints, checkpoint],
                updated_at=_utc_now(),
            )
            return self._response(self._save_state(state))

    def run_until_idle(
        self,
        user_id: str,
        run_id: str,
        *,
        max_iterations: int = 1,
    ) -> Dict[str, Any]:
        state = self._load_state(user_id, run_id)
        is_dont_stop = state.budget.max_iterations is None
        # Leftover Nonstop panel is one HTTP batch. Don't Stop only drops the
        # 10/1000 clamp; the letter path is the uncapped loop (user abort).
        if is_dont_stop:
            count = max(1, int(max_iterations or 1))
        else:
            count = max(1, min(int(max_iterations or 1), 10))
        iterations: List[Dict[str, Any]] = []
        for _ in range(count):
            if state.status not in _ACTIVE_STATUSES:
                break
            if state.paused or state.pause_requested or state.stopped:
                break
            result = self.run_one_iteration(user_id, run_id)
            iteration_result = _mapping_to_dict(result.get("iteration_result"))
            if iteration_result:
                iterations.append(iteration_result)
            state = NonstopRunState.from_dict(result["run"])
            if state.control_policy == "i_choose" or state.status not in _ACTIVE_STATUSES:
                break
        return self._response(state, extra={"iterations": iterations})

    def run_one_iteration(
        self,
        user_id: str,
        run_id: str,
        *,
        client_action_id: str | None = None,
    ) -> Dict[str, Any]:
        with self._lock:
            state = self._load_state(user_id, run_id)
            self._ensure_project_session(
                state.user_id,
                project_id=state.project_id,
                session_id=state.session_id,
            )
            if self._is_duplicate_iteration(state, client_action_id):
                return self._response(state)
            if state.stopped or state.status in _TERMINAL_STATUSES:
                return self._response(state)
            if state.pause_requested or state.paused:
                paused = replace(
                    state,
                    status="paused",
                    paused=True,
                    pause_requested=True,
                    paused_at=state.paused_at or _utc_now(),
                    updated_at=_utc_now(),
                )
                return self._response(self._save_state(paused))
            if state.budget.is_exhausted():
                exhausted = self._finish_for_budget(state)
                return self._response(exhausted)
            if state.agent_structure != "single":
                blocked = self._block_state(
                    state,
                    reason="policy_blocked",
                    summary="Phase 16 Nonstop supports Single Agent runs only.",
                )
                return self._response(blocked)

            iteration = state.iteration + 1
            started = perf_counter()
            state = self._with_iteration_key(
                state,
                client_action_id,
                iteration=iteration,
            )
            inflight_state = replace(
                state,
                status="active",
                active_turn_id=f"pending:{iteration}",
                continuation_state={
                    **state.continuation_state,
                    "inflight_iteration": iteration,
                },
                updated_at=_utc_now(),
            )
            self._save_state(inflight_state)

        try:
            query_text = self._iteration_query(inflight_state, iteration)
            payload = self.agent_service.query(
                query_text,
                self._iteration_context(inflight_state, iteration),
            )
        except Exception as exc:  # keep failures inside the run state
            with self._lock:
                failed = self._record_iteration_failure(
                    self._load_state(user_id, run_id),
                    iteration=iteration,
                    exc=exc,
                    elapsed_seconds=max(0.0, perf_counter() - started),
                )
                return self._response(failed)

        with self._lock:
            latest = self._load_state(user_id, run_id)
            completed = self._record_iteration_success(
                latest,
                iteration=iteration,
                payload=payload,
                elapsed_seconds=max(0.0, perf_counter() - started),
            )
            return self._response(
                completed,
                extra={
                    "iteration_result": {
                        "iteration": iteration,
                        "turn_id": _optional_text(payload.get("turn_id")) or None,
                        "status": completed.status,
                        "public_text": payload.get("public_text")
                        or payload.get("response"),
                        "action_truth": completed.last_action_truth,
                    }
                },
            )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _require_user(self, user_id: str) -> str:
        token = _optional_text(user_id)
        if not token:
            raise ValueError("user_id is required.")
        return token

    def _load_state(self, user_id: str, run_id: str) -> NonstopRunState:
        row = self.persistence.get_nonstop_run(self._require_user(user_id), run_id)
        return NonstopRunState.from_dict(row)

    def _save_state(self, state: NonstopRunState) -> NonstopRunState:
        saved = self.persistence.upsert_nonstop_run(state.user_id, state.to_dict())
        return NonstopRunState.from_dict(saved)

    def _ensure_project_session(
        self,
        user_id: str,
        *,
        project_id: str,
        session_id: str,
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        if not project_id:
            raise ValueError("project_id is required.")
        if not session_id:
            raise ValueError("session_id is required.")
        project = self.persistence.get_project(user_id, project_id)
        ensure_conversation = getattr(self.persistence, "ensure_conversation", None)
        if callable(ensure_conversation):
            conversation = ensure_conversation(
                user_id,
                str(project["id"]),
                session_id,
                messages=[],
            )
        else:
            conversation = self.persistence.get_conversation(user_id, session_id)
        if str(conversation.get("project_id") or "") != str(project.get("id") or ""):
            raise PermissionError("session_id does not belong to project_id.")
        return project, conversation

    def _response(
        self,
        state: NonstopRunState,
        *,
        extra: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        payload = {
            "run": state.to_dict(),
            "controls": self._controls(state),
        }
        if extra:
            payload.update(extra)
        return payload

    def _controls(self, state: NonstopRunState) -> List[Dict[str, Any]]:
        base = f"/api/nonstop/runs/{state.run_id}"

        def action(action_type: str, label: str, suffix: str) -> Dict[str, Any]:
            return {
                "action_id": f"nonstop.{action_type}",
                "action_type": action_type,
                "label": label,
                "method": "POST",
                "href": f"{base}/{suffix}" if suffix else base,
                "metadata": {
                    "nonstop_run_id": state.run_id,
                    "project_id": state.project_id,
                    "session_id": state.session_id,
                    "status": state.status,
                },
            }

        controls: List[Dict[str, Any]] = []
        if state.status in _ACTIVE_STATUSES:
            controls.extend(
                [
                    action("pause", "Pause", "pause"),
                    action("stop", "Stop", "stop"),
                    action("recover", "Recover", "recover"),
                ]
            )
        elif state.status == "paused":
            controls.extend(
                [
                    action("resume", "Resume", "resume"),
                    action("stop", "Stop", "stop"),
                    action("recover", "Recover", "recover"),
                ]
            )
        elif state.status in {"blocked", "failed"}:
            controls.extend(
                [
                    action("retry", "Retry", "retry"),
                    action("recover", "Recover", "recover"),
                    action("stop", "Stop", "stop"),
                ]
            )
        return controls

    def _is_duplicate_control(
        self,
        state: NonstopRunState,
        action_kind: str,
        client_action_id: str | None,
    ) -> bool:
        token = _optional_text(client_action_id)
        if not token:
            return False
        key = f"{state.run_id}:{state.iteration}:{action_kind}:{token}"
        seen = set(state.continuation_state.get("idempotency_keys") or [])
        return key in seen

    def _with_control_key(
        self,
        state: NonstopRunState,
        action_kind: str,
        client_action_id: str | None,
    ) -> NonstopRunState:
        token = _optional_text(client_action_id)
        if not token:
            return state
        key = f"{state.run_id}:{state.iteration}:{action_kind}:{token}"
        seen = list(state.continuation_state.get("idempotency_keys") or [])
        if key not in seen:
            seen.append(key)
        return replace(
            state,
            continuation_state={
                **state.continuation_state,
                "idempotency_keys": seen[-100:],
            },
        )

    def _is_duplicate_iteration(
        self,
        state: NonstopRunState,
        client_action_id: str | None,
    ) -> bool:
        token = _optional_text(client_action_id)
        if not token:
            return False
        keys = set(state.continuation_state.get("idempotency_keys") or [])
        candidates = {
            self._iteration_key(state, token, iteration=state.iteration),
            self._iteration_key(state, token, iteration=state.iteration + 1),
        }
        inflight = state.continuation_state.get("inflight_iteration")
        try:
            if inflight is not None:
                candidates.add(
                    self._iteration_key(state, token, iteration=int(inflight))
                )
        except (TypeError, ValueError):
            pass
        return any(key in keys for key in candidates)

    def _with_iteration_key(
        self,
        state: NonstopRunState,
        client_action_id: str | None,
        *,
        iteration: int,
    ) -> NonstopRunState:
        token = _optional_text(client_action_id)
        if not token:
            return state
        key = self._iteration_key(state, token, iteration=iteration)
        seen = list(state.continuation_state.get("idempotency_keys") or [])
        if key not in seen:
            seen.append(key)
        return replace(
            state,
            continuation_state={
                **state.continuation_state,
                "idempotency_keys": seen[-100:],
            },
        )

    def _iteration_key(
        self,
        state: NonstopRunState,
        client_action_id: str,
        *,
        iteration: int,
    ) -> str:
        return f"{state.run_id}:{iteration}:iteration:{client_action_id}"

    def _next_intent(
        self,
        *,
        kind: str,
        summary: str,
        rationale: str,
        required_capabilities: List[str] | None = None,
        expected_verification: str | None = None,
        requires_approval: bool = False,
    ) -> NonstopNextIntent:
        return NonstopNextIntent(
            intent_id=f"nsi_{uuid4().hex}",
            kind=kind,
            summary=summary,
            rationale=rationale,
            requires_approval=requires_approval,
            required_capabilities=list(required_capabilities or []),
            expected_verification=expected_verification,
        )

    def _iteration_query(self, state: NonstopRunState, iteration: int) -> str:
        next_intent = state.next_intent.to_dict() if state.next_intent else {}
        current = {
            key: value
            for key, value in state.current_state.items()
            if value not in (None, "", [], {})
        }
        return (
            f"Nonstop iteration {iteration} for objective: {state.objective}\n"
            f"Current state: {current}\n"
            f"Next intent: {next_intent}\n"
            "Use the normal Forge governed turn path. Make one useful bounded "
            "step, verify what you can, and stop or ask if approval, credentials, "
            "scope, or user input is required."
        )

    def _iteration_context(
        self,
        state: NonstopRunState,
        iteration: int,
    ) -> Dict[str, Any]:
        captured = {
            "nonstop_run_id": state.run_id,
            "nonstop_iteration": iteration,
            "selected_model_token": state.selected_model_token,
            "agent_structure": state.agent_structure,
            "taskation_mode": state.agent_structure,
            "capability_selection": list(state.capability_selection),
            "continuation_mode": "nonstop",
            "control_policy": state.control_policy,
            "memory_scope": state.memory_scope,
            "access_scope": state.access_scope,
        }
        session_overrides = {
            "selected_model_token": state.selected_model_token,
            "capability_selection": list(state.capability_selection),
            "continuation_mode": "nonstop",
            "control_policy": state.control_policy,
            "taskation_mode": state.agent_structure,
            "memory_scope": state.memory_scope,
            "access_scope": state.access_scope,
        }
        return {
            "user_id": state.user_id,
            "project_id": state.project_id,
            "session_id": state.session_id,
            "context_type": "coding",
            "selected_model_token": state.selected_model_token,
            "capability_selection": list(state.capability_selection),
            "continuation_mode": "nonstop",
            "control_policy": state.control_policy,
            "taskation_mode": state.agent_structure,
            "memory_scope": state.memory_scope,
            "access_scope": state.access_scope,
            "persist_session_exchange": True,
            "nonstop_run_id": state.run_id,
            "captured_turn_context": captured,
            "session_overrides": session_overrides,
            "continuation": {
                "source": "nonstop",
                "nonstop_run_id": state.run_id,
                "iteration": iteration,
                "action_id": "nonstop.iteration",
            },
        }

    def _record_iteration_success(
        self,
        state: NonstopRunState,
        *,
        iteration: int,
        payload: Dict[str, Any],
        elapsed_seconds: float,
    ) -> NonstopRunState:
        turn_id = _optional_text(payload.get("turn_id")) or f"{state.run_id}.{iteration}"
        status = _optional_text(payload.get("status")) or "complete"
        action_truth = self._iteration_truth(
            state,
            payload=payload,
            turn_id=turn_id,
            iteration=iteration,
        )
        has_progress = self._truth_has_progress(action_truth)
        failed = status in {"failed", "error"}
        blocked = status == "blocked" or self._truth_has_state(action_truth, "blocked")
        usage = _mapping_to_dict(payload.get("usage") or payload.get("usage_estimate"))
        tokens_used = self._usage_int(usage, "total_tokens", "tokens")
        cost_used = self._usage_float(usage, "cost_usd", "estimated_cost_usd")
        budget = replace(
            state.budget,
            iterations_used=state.budget.iterations_used + 1,
            tokens_used=state.budget.tokens_used + tokens_used,
            cost_used_usd=state.budget.cost_used_usd + cost_used,
            wall_clock_seconds_used=state.budget.wall_clock_seconds_used
            + int(round(elapsed_seconds)),
            consecutive_failures=state.budget.consecutive_failures + 1 if failed else 0,
            no_progress_iterations=(
                0 if has_progress else state.budget.no_progress_iterations + 1
            ),
        )
        public_text = payload.get("public_text") or payload.get("response") or ""
        next_intent = self._next_intent(
            kind="wait" if blocked else "inspect",
            summary=(
                "Wait for approval, capability, provider, or user input."
                if blocked
                else "Continue from the latest checkpoint."
            ),
            rationale=(
                "The last iteration reached a governed blocker."
                if blocked
                else "The run remains active and has persisted the last iteration."
            ),
            required_capabilities=list(state.capability_selection),
            expected_verification="Record action truth for the next iteration.",
            requires_approval=blocked,
        )
        checkpoint = self._checkpoint(
            state,
            iteration=iteration,
            summary=_short_summary(public_text)
            or _short_summary(action_truth.get("summary"))
            or f"Iteration {iteration} completed.",
            action_truth=action_truth,
            next_intent=next_intent,
            resources_changed=self._resources_from_payload(payload),
            verification=self._verification_from_truth(action_truth),
            stop_reason="confirmation_required" if blocked else None,
        )
        current_state = self._current_state_after_iteration(
            state,
            payload=payload,
            checkpoint=checkpoint,
            action_truth=action_truth,
        )
        next_status = "blocked" if blocked else "active"
        stop_reason = "confirmation_required" if blocked else None
        paused = False
        paused_at = state.paused_at
        completed_at = state.completed_at
        if failed and budget.consecutive_failures >= budget.max_consecutive_failures:
            next_status = "failed"
            stop_reason = "repeated_failure"
        elif budget.iterations_used >= (budget.max_iterations or budget.iterations_used + 1):
            next_status = "budget_exhausted"
            stop_reason = "budget_exhausted"
        elif budget.no_progress_iterations >= budget.max_no_progress_iterations:
            next_status = "paused"
            stop_reason = "no_useful_next_step"
            paused = True
            paused_at = _utc_now()
        elif state.control_policy == "i_choose":
            next_status = "paused"
            stop_reason = "checkpoint_reached"
            paused = True
            paused_at = _utc_now()

        if next_status == "completed":
            completed_at = _utc_now()
        failure_state = None
        if failed:
            next_status = "failed" if next_status == "failed" else "blocked"
            stop_reason = (
                "repeated_failure"
                if next_status == "failed"
                else "protocol_failed"
            )
            failure_state = NonstopFailureState(
                failure_id=f"nsf_{uuid4().hex}",
                kind="protocol",
                message=_short_summary(public_text or "Iteration failed."),
                recoverable=True,
            )
        if state.stopped:
            next_status = "stopped"
            stop_reason = state.stop_reason
            paused = False
        elif state.pause_requested or state.paused:
            if next_status == "active":
                next_status = "paused"
            paused = True
            paused_at = paused_at or _utc_now()
        updated = replace(
            state,
            status=next_status,
            iteration=iteration,
            budget=budget,
            paused=paused,
            pause_requested=paused,
            stop_reason=stop_reason,
            last_action_truth=action_truth,
            next_intent=next_intent,
            current_state=current_state,
            checkpoints=[*state.checkpoints, checkpoint][-50:],
            failure_state=failure_state,
            active_turn_id=None,
            updated_at=_utc_now(),
            paused_at=paused_at,
            completed_at=completed_at,
        )
        return self._save_state(updated)

    def _record_iteration_failure(
        self,
        state: NonstopRunState,
        *,
        iteration: int,
        exc: BaseException,
        elapsed_seconds: float,
    ) -> NonstopRunState:
        message = _safe_error_message(exc)
        failure = NonstopFailureState(
            failure_id=f"nsf_{uuid4().hex}",
            kind="provider",
            message=message,
            recoverable=True,
            retry_count=(
                state.failure_state.retry_count if state.failure_state else 0
            ),
            recovery_intent=self._next_intent(
                kind="recover",
                summary="Recover or retry the failed Nonstop iteration.",
                rationale="The agent turn failed before a terminal response.",
            ),
        )
        budget = replace(
            state.budget,
            wall_clock_seconds_used=state.budget.wall_clock_seconds_used
            + int(round(elapsed_seconds)),
            consecutive_failures=state.budget.consecutive_failures + 1,
        )
        status = (
            "failed"
            if budget.consecutive_failures >= budget.max_consecutive_failures
            else "blocked"
        )
        stop_reason = "repeated_failure" if status == "failed" else "provider_unavailable"
        if state.stopped:
            status = "stopped"
            stop_reason = state.stop_reason
        truth = self._control_truth(
            state,
            action="iteration_failed",
            state_name="failed",
            summary=message,
            turn_id=f"{state.run_id}.{iteration}",
        )
        checkpoint = self._checkpoint(
            state,
            iteration=iteration,
            summary=f"Iteration {iteration} failed.",
            action_truth=truth,
            stop_reason=stop_reason,
        )
        updated = replace(
            state,
            status=status,
            iteration=iteration,
            budget=budget,
            failure_state=failure,
            stop_reason=stop_reason,
            last_action_truth=truth,
            checkpoints=[*state.checkpoints, checkpoint][-50:],
            active_turn_id=None,
            updated_at=_utc_now(),
        )
        return self._save_state(updated)

    def _finish_for_budget(self, state: NonstopRunState) -> NonstopRunState:
        truth = self._control_truth(
            state,
            action="budget_guard",
            state_name="blocked",
            summary="Budget guard stopped the Nonstop run before another iteration.",
        )
        checkpoint = self._checkpoint(
            state,
            summary="Budget exhausted.",
            action_truth=truth,
            stop_reason="budget_exhausted",
        )
        return self._save_state(
            replace(
                state,
                status="budget_exhausted",
                stop_reason="budget_exhausted",
                last_action_truth=truth,
                checkpoints=[*state.checkpoints, checkpoint][-50:],
                active_turn_id=None,
                updated_at=_utc_now(),
            )
        )

    def _block_state(
        self,
        state: NonstopRunState,
        *,
        reason: str,
        summary: str,
    ) -> NonstopRunState:
        truth = self._control_truth(
            state,
            action="blocked",
            state_name="blocked",
            summary=summary,
        )
        checkpoint = self._checkpoint(
            state,
            summary=summary,
            action_truth=truth,
            stop_reason=reason,
        )
        return self._save_state(
            replace(
                state,
                status="blocked",
                stop_reason=reason,
                last_action_truth=truth,
                checkpoints=[*state.checkpoints, checkpoint][-50:],
                active_turn_id=None,
                updated_at=_utc_now(),
            )
        )

    def _checkpoint(
        self,
        state: NonstopRunState,
        *,
        summary: str,
        action_truth: Dict[str, Any],
        iteration: int | None = None,
        next_intent: NonstopNextIntent | None = None,
        resources_created: List[Dict[str, Any]] | None = None,
        resources_changed: List[Dict[str, Any]] | None = None,
        verification: List[Dict[str, Any]] | None = None,
        stop_reason: str | None = None,
    ) -> NonstopCheckpoint:
        return NonstopCheckpoint(
            checkpoint_id=f"nscp_{uuid4().hex}",
            run_id=state.run_id,
            iteration=state.iteration if iteration is None else iteration,
            summary=summary,
            action_truth=action_truth,
            resources_created=list(resources_created or []),
            resources_changed=list(resources_changed or []),
            verification=list(verification or []),
            next_intent=next_intent.to_dict() if next_intent else None,
            stop_reason=stop_reason,
        )

    def _control_truth(
        self,
        state: NonstopRunState,
        *,
        action: str,
        state_name: str,
        summary: str,
        turn_id: str | None = None,
    ) -> Dict[str, Any]:
        if state_name not in ACTION_TRUTH_STATES:
            state_name = "attempted"
        record = ActionTruthRecord(
            turn_id=turn_id or f"{state.run_id}.{action}.{state.iteration}",
            session_id=state.session_id,
            project_id=state.project_id,
            states=[
                ActionTruthEntry(
                    state="planned",
                    description=f"Nonstop control action: {action}.",
                    metadata={"nonstop_run_id": state.run_id},
                ),
                ActionTruthEntry(
                    state=state_name,
                    description=summary,
                    metadata={"nonstop_run_id": state.run_id},
                ),
                ActionTruthEntry(
                    state="next",
                    description="Await the next governed lifecycle action.",
                    metadata={"nonstop_run_id": state.run_id},
                ),
            ],
            summary=summary,
        )
        return record.to_dict()

    def _iteration_truth(
        self,
        state: NonstopRunState,
        *,
        payload: Dict[str, Any],
        turn_id: str,
        iteration: int,
    ) -> Dict[str, Any]:
        truth = normalize_action_truth_record(payload.get("action_truth"))
        states = [
            dict(item)
            for item in list(truth.get("states") or [])
            if isinstance(item, Mapping)
        ]
        if not any(row.get("state") == "planned" for row in states):
            states.insert(
                0,
                ActionTruthEntry(
                    state="planned",
                    description=f"Run Nonstop iteration {iteration}.",
                    metadata={"nonstop_run_id": state.run_id},
                ).to_dict(),
            )
        if not any(row.get("state") == "attempted" for row in states):
            states.append(
                ActionTruthEntry(
                    state="attempted",
                    description="Dispatched one governed Forge turn.",
                    metadata={"nonstop_run_id": state.run_id},
                ).to_dict()
            )
        if not any(row.get("state") == "next" for row in states):
            states.append(
                ActionTruthEntry(
                    state="next",
                    description="Persist checkpoint and decide whether to continue.",
                    metadata={"nonstop_run_id": state.run_id},
                ).to_dict()
            )
        record = {
            "schema": "action_truth_v1",
            "turn_id": turn_id,
            "session_id": state.session_id,
            "project_id": state.project_id,
            "timestamp": _utc_now(),
            "states": states,
            "summary": truth.get("summary")
            or f"Nonstop iteration {iteration} completed.",
            "detail": truth.get("detail"),
        }
        return normalize_action_truth_record(record)

    def _truth_has_state(self, truth: Dict[str, Any], state_name: str) -> bool:
        return any(
            str(item.get("state") or "") == state_name
            for item in list(truth.get("states") or [])
            if isinstance(item, Mapping)
        )

    def _truth_has_progress(self, truth: Dict[str, Any]) -> bool:
        return any(
            str(item.get("state") or "") in {"changed", "verified"}
            for item in list(truth.get("states") or [])
            if isinstance(item, Mapping)
        )

    def _verification_from_truth(self, truth: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows = []
        for item in list(truth.get("states") or []):
            if not isinstance(item, Mapping) or item.get("state") != "verified":
                continue
            rows.append(
                {
                    "kind": "action_truth",
                    "description": str(item.get("description") or ""),
                    "metadata": _mapping_to_dict(item.get("metadata")),
                }
            )
        return rows

    def _latest_verified(self, truth: Dict[str, Any] | None) -> str | None:
        for item in reversed(list((truth or {}).get("states") or [])):
            if isinstance(item, Mapping) and item.get("state") == "verified":
                return _short_summary(item.get("description")) or None
        return None

    def _resources_from_payload(self, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        irb = _mapping_to_dict(payload.get("irb") or payload.get("response_interaction"))
        resources = [
            dict(item)
            for item in list(irb.get("resources") or [])
            if isinstance(item, Mapping)
        ]
        return resources

    def _current_state_after_iteration(
        self,
        state: NonstopRunState,
        *,
        payload: Dict[str, Any],
        checkpoint: NonstopCheckpoint,
        action_truth: Dict[str, Any],
    ) -> Dict[str, Any]:
        current = deepcopy(state.current_state)
        current["latest_user_request"] = _short_summary(state.objective)
        current["last_checkpoint_summary"] = checkpoint.summary
        current["last_verified_result"] = self._latest_verified(action_truth)
        blocked = [
            _short_summary(item.get("description"))
            for item in list(action_truth.get("states") or [])
            if isinstance(item, Mapping) and item.get("state") == "blocked"
        ]
        current["last_blocker"] = blocked[-1] if blocked else None
        public_text = _short_summary(payload.get("public_text") or payload.get("response"))
        if public_text:
            known = list(current.get("known_context") or [])
            known.append(public_text)
            current["known_context"] = known[-6:]
        return current

    def _usage_int(self, usage: Dict[str, Any], *keys: str) -> int:
        for key in keys:
            try:
                return max(0, int(usage.get(key) or 0))
            except (TypeError, ValueError):
                continue
        return 0

    def _usage_float(self, usage: Dict[str, Any], *keys: str) -> float:
        for key in keys:
            try:
                return max(0.0, float(usage.get(key) or 0.0))
            except (TypeError, ValueError):
                continue
        return 0.0
