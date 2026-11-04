"""Phase 4 proposal and execution-scope orchestration."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Sequence
from uuid import uuid4

from system.contracts.execution_scope_v1 import ExecutionScope
from system.contracts.proposal_selection_v1 import ProposalSelection, ProposalState
from system.kernel.turn_kernel import TurnKernel
from system.storage.execution_scope_store import ExecutionScopeStore
from system.storage.proposal_store import ProposalStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _dedupe_strings(values: Sequence[Any]) -> list[str]:
    seen: set[str] = set()
    rows: list[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _normalize_session_id(session_id: Any) -> str:
    token = str(session_id or "").strip()
    return token or "session.anonymous"


@dataclass(frozen=True)
class GovernanceRequirement:
    """Describe whether governed execution needs a proposal/scope gate."""

    requires_proposal: bool = False
    scope_satisfied: bool = False
    reason: str = ""
    destructive: bool = False
    external: bool = False
    child_delegation: bool = False
    governed: bool = False
    branch_count: int = 0
    mutable_target_count: int = 0
    proposed_tool_ids: list[str] = field(default_factory=list)
    proposed_agent_ids: list[str] = field(default_factory=list)
    out_of_scope_tool_ids: list[str] = field(default_factory=list)
    out_of_scope_agent_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "requires_proposal": bool(self.requires_proposal),
            "scope_satisfied": bool(self.scope_satisfied),
            "reason": str(self.reason),
            "destructive": bool(self.destructive),
            "external": bool(self.external),
            "child_delegation": bool(self.child_delegation),
            "governed": bool(self.governed),
            "branch_count": int(self.branch_count),
            "mutable_target_count": int(self.mutable_target_count),
            "proposed_tool_ids": list(self.proposed_tool_ids),
            "proposed_agent_ids": list(self.proposed_agent_ids),
            "out_of_scope_tool_ids": list(self.out_of_scope_tool_ids),
            "out_of_scope_agent_ids": list(self.out_of_scope_agent_ids),
        }


class ProposalManager:
    """Persist and reuse user-approved tool and agent scope."""

    def __init__(
        self,
        *,
        proposal_store: ProposalStore | None = None,
        execution_scope_store: ExecutionScopeStore | None = None,
        turn_kernel: TurnKernel | None = None,
    ) -> None:
        self.proposal_store = proposal_store or ProposalStore()
        self.execution_scope_store = execution_scope_store or ExecutionScopeStore()
        self.turn_kernel = turn_kernel or TurnKernel()

    def create_proposal(
        self,
        *,
        session_id: str,
        turn_id: str,
        proposed_tool_ids: Sequence[Any] | None = None,
        proposed_agent_ids: Sequence[Any] | None = None,
        proposal_id: str | None = None,
    ) -> ProposalSelection | None:
        tool_ids = _dedupe_strings(list(proposed_tool_ids or []))
        agent_ids = _dedupe_strings(list(proposed_agent_ids or []))
        if not tool_ids and not agent_ids:
            return None
        turn_token = str(turn_id or "").strip()
        if not turn_token:
            raise ValueError("turn_id required")
        session_token = _normalize_session_id(session_id)
        record = ProposalSelection(
            proposal_id=str(proposal_id or "").strip() or f"proposal.{uuid4().hex[:12]}",
            turn_id=turn_token,
            state=ProposalState.PROPOSE,
            proposed_tool_ids=tool_ids,
            proposed_agent_ids=agent_ids,
        )
        self.proposal_store.save(record, session_id=session_token)
        self.turn_kernel.update_turn(
            turn_token,
            session_token,
            proposal_ref=record.proposal_id,
        )
        return record

    def lock_selection(
        self,
        *,
        session_id: str,
        turn_id: str,
        approved_tool_ids: Sequence[Any] | None = None,
        approved_agent_ids: Sequence[Any] | None = None,
        proposal_id: str | None = None,
        approved_by: str = "user",
    ) -> tuple[ProposalSelection | None, ExecutionScope | None]:
        tool_ids = _dedupe_strings(list(approved_tool_ids or []))
        agent_ids = _dedupe_strings(list(approved_agent_ids or []))
        if not tool_ids and not agent_ids:
            return None, None
        turn_token = str(turn_id or "").strip()
        if not turn_token:
            raise ValueError("turn_id required")

        session_token = _normalize_session_id(session_id)
        current = None
        proposal_token = str(proposal_id or "").strip()
        if proposal_token:
            current = self.proposal_store.get(session_token, proposal_token)
        if current is not None:
            if current.turn_id != turn_token:
                raise ValueError("proposal belongs to another turn")
            if current.state in (ProposalState.EXECUTING, ProposalState.COMPLETE):
                raise ValueError("proposal can no longer be locked")
        if current is None:
            current_turn = self.turn_kernel.get_turn(session_token, turn_token)
            existing_ref = str(
                getattr(current_turn, "proposal_ref", "") or ""
            ).strip()
            if existing_ref:
                current = self.proposal_store.get(session_token, existing_ref)
                if current is not None:
                    if current.turn_id != turn_token:
                        raise ValueError("proposal belongs to another turn")
                    if current.state in (ProposalState.EXECUTING, ProposalState.COMPLETE):
                        raise ValueError("proposal can no longer be locked")

        proposed_tool_ids = tool_ids
        proposed_agent_ids = agent_ids
        if current is not None:
            proposed_tool_ids = _dedupe_strings(
                [*current.proposed_tool_ids, *tool_ids]
            ) or tool_ids
            proposed_agent_ids = _dedupe_strings(
                [*current.proposed_agent_ids, *agent_ids]
            ) or agent_ids

        proposal = ProposalSelection(
            proposal_id=(
                str(getattr(current, "proposal_id", "") or "").strip()
                or f"proposal.{uuid4().hex[:12]}"
            ),
            turn_id=turn_token,
            state=ProposalState.USER_LOCKED,
            proposed_tool_ids=proposed_tool_ids,
            proposed_agent_ids=proposed_agent_ids,
            approved_tool_ids=tool_ids,
            approved_agent_ids=agent_ids,
            locked_at=_utc_now(),
            approved_by=str(approved_by or "").strip() or "user",
        )
        scope = ExecutionScope(
            scope_id=f"scope.{uuid4().hex[:12]}",
            turn_id=turn_token,
            allowed_tool_ids=tool_ids,
            allowed_agent_ids=agent_ids,
            source_proposal_id=proposal.proposal_id,
            enforced=True,
        )
        self.proposal_store.save(proposal, session_id=session_token)
        self.execution_scope_store.save(scope, session_id=session_token)
        self.turn_kernel.update_turn(
            turn_token,
            session_token,
            proposal_ref=proposal.proposal_id,
            execution_scope_ref=scope.scope_id,
        )
        return proposal, scope

    def ensure_scope_for_turn(
        self,
        *,
        session_id: str,
        turn_id: str,
        selected_tool_ids: Sequence[Any] | None = None,
        selected_agent_ids: Sequence[Any] | None = None,
        approved_by: str = "user",
    ) -> Dict[str, Any]:
        tool_ids = _dedupe_strings(list(selected_tool_ids or []))
        agent_ids = _dedupe_strings(list(selected_agent_ids or []))
        session_token = _normalize_session_id(session_id)
        proposal: ProposalSelection | None = None
        scope: ExecutionScope | None = None
        source = "none"

        if tool_ids or agent_ids:
            proposal, scope = self.lock_selection(
                session_id=session_token,
                turn_id=turn_id,
                approved_tool_ids=tool_ids,
                approved_agent_ids=agent_ids,
                approved_by=approved_by,
            )
            source = "selection"
        else:
            inherited_scope = self._inherit_scope_for_turn(
                session_id=session_token,
                turn_id=turn_id,
            )
            if inherited_scope is not None:
                scope = inherited_scope
                source = "inherited"
            proposal = self.get_current_proposal(session_token, turn_id=turn_id)

        return self.describe_selection_state(
            session_token,
            turn_id=turn_id,
            proposal=proposal,
            scope=scope,
            source=source,
        )

    def evaluate_governance_requirement(
        self,
        *,
        action_class: str,
        turn_intent: Mapping[str, Any] | Any | None = None,
        current_scope: ExecutionScope | None = None,
        selected_tool_ids: Sequence[Any] | None = None,
        selected_agent_ids: Sequence[Any] | None = None,
        proposed_tool_ids: Sequence[Any] | None = None,
        proposed_agent_ids: Sequence[Any] | None = None,
        branch_count: int = 0,
        mutable_target_count: int = 0,
    ) -> GovernanceRequirement:
        action_token = str(action_class or "").strip()
        approved_tool_ids = _dedupe_strings(list(selected_tool_ids or []))
        approved_agent_ids = _dedupe_strings(list(selected_agent_ids or []))
        candidate_tool_ids = _dedupe_strings(
            [*list(proposed_tool_ids or []), *approved_tool_ids]
        )
        candidate_agent_ids = _dedupe_strings(
            [*list(proposed_agent_ids or []), *approved_agent_ids]
        )

        if isinstance(turn_intent, Mapping):
            primary_class = str(turn_intent.get("primary_class", "") or "").strip()
        else:
            primary_class = str(getattr(turn_intent, "primary_class", "") or "").strip()

        # Destructive is only true for destructive intent. Do NOT treat every
        # needs_confirmation (e.g. external) as destructive — that double-labeled
        # local work like "create a website" as a destructive_boundary gate.
        destructive = primary_class == "destructive"
        external = primary_class == "external"
        child_delegation = bool(candidate_agent_ids) or action_token == "child_agent_task"

        out_of_scope_tool_ids: list[str] = []
        out_of_scope_agent_ids: list[str] = []
        if isinstance(current_scope, ExecutionScope):
            if current_scope.enforced:
                out_of_scope_tool_ids = [
                    tool_id
                    for tool_id in candidate_tool_ids
                    if not current_scope.is_tool_allowed(tool_id)
                ]
                out_of_scope_agent_ids = [
                    agent_id
                    for agent_id in candidate_agent_ids
                    if not current_scope.is_agent_allowed(agent_id)
                ]
            else:
                out_of_scope_tool_ids = list(candidate_tool_ids)
                out_of_scope_agent_ids = list(candidate_agent_ids)

        governed = any(
            (
                destructive,
                external,
                child_delegation,
                bool(out_of_scope_tool_ids),
                bool(out_of_scope_agent_ids),
            )
        )
        requires_proposal = any(
            (
                destructive,
                external,
                child_delegation,
                governed,
                bool(out_of_scope_tool_ids),
                bool(out_of_scope_agent_ids),
            )
        )
        scope_satisfied = bool(
            requires_proposal
            and isinstance(current_scope, ExecutionScope)
            and current_scope.enforced
            and not out_of_scope_tool_ids
            and not out_of_scope_agent_ids
        )

        reasons: list[str] = []
        if destructive:
            reasons.append("destructive_boundary")
        if external:
            reasons.append("external_boundary")
        if child_delegation:
            reasons.append("child_agent_delegation")
        if out_of_scope_tool_ids:
            reasons.append("tool_scope_widening")
        if out_of_scope_agent_ids:
            reasons.append("agent_scope_widening")

        return GovernanceRequirement(
            requires_proposal=requires_proposal,
            scope_satisfied=scope_satisfied,
            reason=", ".join(reasons),
            destructive=destructive,
            external=external,
            child_delegation=child_delegation,
            governed=governed,
            branch_count=max(0, int(branch_count)),
            mutable_target_count=max(0, int(mutable_target_count)),
            proposed_tool_ids=candidate_tool_ids,
            proposed_agent_ids=candidate_agent_ids,
            out_of_scope_tool_ids=out_of_scope_tool_ids,
            out_of_scope_agent_ids=out_of_scope_agent_ids,
        )

    def ensure_proposal_for_requirement(
        self,
        *,
        session_id: str,
        turn_id: str,
        requirement: GovernanceRequirement,
    ) -> ProposalSelection | None:
        if not requirement.requires_proposal or requirement.scope_satisfied:
            return None
        current = self.get_current_proposal(session_id, turn_id=turn_id)
        current_proposed_tool_ids = (
            list(current.proposed_tool_ids) if current is not None else []
        )
        current_proposed_agent_ids = (
            list(current.proposed_agent_ids) if current is not None else []
        )
        if current is not None and current.state == ProposalState.PROPOSE and (
            _dedupe_strings(
                [*current_proposed_tool_ids, *requirement.proposed_tool_ids]
            )
            == list(current_proposed_tool_ids)
            and _dedupe_strings(
                [*current_proposed_agent_ids, *requirement.proposed_agent_ids]
            )
            == list(current_proposed_agent_ids)
        ):
            return current
        return self.create_proposal(
            session_id=session_id,
            turn_id=turn_id,
            proposed_tool_ids=requirement.proposed_tool_ids,
            proposed_agent_ids=requirement.proposed_agent_ids,
        )

    def mark_turn_executing(self, session_id: str, turn_id: str) -> ProposalSelection | None:
        proposal = self.get_current_proposal(session_id, turn_id=turn_id)
        if proposal is None or proposal.state == ProposalState.EXECUTING:
            return proposal
        updated = replace(proposal, state=ProposalState.EXECUTING)
        self.proposal_store.save(updated, session_id=_normalize_session_id(session_id))
        return updated

    def mark_turn_complete(self, session_id: str, turn_id: str) -> ProposalSelection | None:
        proposal = self.get_current_proposal(session_id, turn_id=turn_id)
        if proposal is None or proposal.state == ProposalState.COMPLETE:
            return proposal
        updated = replace(proposal, state=ProposalState.COMPLETE)
        self.proposal_store.save(updated, session_id=_normalize_session_id(session_id))
        return updated

    def get_current_proposal(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
    ) -> ProposalSelection | None:
        session_token = _normalize_session_id(session_id)
        if turn_id:
            turn = self.turn_kernel.get_turn(session_token, turn_id)
            proposal_ref = str(getattr(turn, "proposal_ref", "") or "").strip()
            if proposal_ref:
                record = self.proposal_store.get(session_token, proposal_ref)
                if record is not None:
                    return record
            rows = self.proposal_store.list_for_turn(session_token, turn_id, limit=1)
            if rows:
                return rows[0]
            return None
        for turn in self.turn_kernel.turn_state_store.list_for_session(session_token):
            proposal_ref = str(getattr(turn, "proposal_ref", "") or "").strip()
            if not proposal_ref:
                continue
            record = self.proposal_store.get(session_token, proposal_ref)
            if record is not None:
                return record
        return self.proposal_store.get_latest(session_token)

    def get_current_execution_scope(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        scope_id: str | None = None,
    ) -> ExecutionScope | None:
        session_token = _normalize_session_id(session_id)
        explicit_scope_id = str(scope_id or "").strip()
        if explicit_scope_id:
            return self.execution_scope_store.get(session_token, explicit_scope_id)
        if turn_id:
            turn = self.turn_kernel.get_turn(session_token, turn_id)
            scope_ref = str(getattr(turn, "execution_scope_ref", "") or "").strip()
            if scope_ref:
                record = self.execution_scope_store.get(session_token, scope_ref)
                if record is not None:
                    return record
            rows = self.execution_scope_store.list_for_turn(session_token, turn_id, limit=1)
            if rows:
                return rows[0]
            return None
        for turn in self.turn_kernel.turn_state_store.list_for_session(session_token):
            scope_ref = str(getattr(turn, "execution_scope_ref", "") or "").strip()
            if not scope_ref:
                continue
            record = self.execution_scope_store.get(session_token, scope_ref)
            if record is not None:
                return record
        return self.execution_scope_store.get_latest(session_token)

    def describe_selection_state(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        proposal: ProposalSelection | None = None,
        scope: ExecutionScope | None = None,
        source: str = "none",
    ) -> Dict[str, Any]:
        session_token = _normalize_session_id(session_id)
        resolved_proposal = proposal or self.get_current_proposal(session_token, turn_id=turn_id)
        resolved_scope = scope or self.get_current_execution_scope(session_token, turn_id=turn_id)
        current_turn_id = str(turn_id or "").strip()
        if not current_turn_id:
            if resolved_scope is not None:
                current_turn_id = resolved_scope.turn_id
            elif resolved_proposal is not None:
                current_turn_id = resolved_proposal.turn_id
        return {
            "session_id": session_token,
            "turn_id": current_turn_id or None,
            "source": str(source or "none"),
            "proposal_selection": (
                resolved_proposal.to_dict() if resolved_proposal is not None else None
            ),
            "execution_scope": (
                resolved_scope.to_dict() if resolved_scope is not None else None
            ),
        }

    def _inherit_scope_for_turn(
        self,
        *,
        session_id: str,
        turn_id: str,
    ) -> ExecutionScope | None:
        session_token = _normalize_session_id(session_id)
        turn = self.turn_kernel.get_turn(session_token, turn_id)
        existing_ref = str(getattr(turn, "execution_scope_ref", "") or "").strip()
        if existing_ref:
            scope = self.execution_scope_store.get(session_token, existing_ref)
            if scope is not None:
                return scope
        for prior_turn in self.turn_kernel.turn_state_store.list_for_session(session_token):
            if prior_turn.turn_id == str(turn_id or "").strip():
                continue
            scope_ref = str(getattr(prior_turn, "execution_scope_ref", "") or "").strip()
            if not scope_ref:
                continue
            scope = self.execution_scope_store.get(session_token, scope_ref)
            if scope is None:
                continue
            self.turn_kernel.update_turn(
                turn_id,
                session_token,
                proposal_ref=prior_turn.proposal_ref,
                execution_scope_ref=scope.scope_id,
            )
            return scope
        return None


__all__ = ["GovernanceRequirement", "ProposalManager"]
