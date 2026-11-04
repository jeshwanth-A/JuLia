"use client";

import { useRef, useState } from "react";
import { lockSelectionProposal } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

export interface ProposalCardProps {
  state: Record<string, unknown>;
  onApprove?: () => void;
  showGovernedProgress?: boolean;
}

export function ProposalCard({
  state,
  onApprove,
  showGovernedProgress = false,
}: ProposalCardProps) {
  const proposal = state.proposal_selection as Record<string, unknown> | undefined;
  const scope = state.execution_scope as Record<string, unknown> | undefined;
  
  const [approving, setApproving] = useState(false);
  const [error, setError] = useState("");
  const approvalInFlight = useRef(false);
  
  if (!proposal && !scope) return null;

  const proposalState = String(proposal?.state || "").toLowerCase();
  const isPropose = proposalState === "propose";
  const isLocked = proposalState === "user_locked" || proposalState === "executing" || proposalState === "complete" || scope;

  const sessionId = String(state.session_id || "");
  const turnId = String(state.turn_id || proposal?.turn_id || "");
  const proposalId = String(proposal?.proposal_id || "");
  const canApprove = Boolean(sessionId && turnId && proposalId);
  const proposedToolIds = asStringArray(proposal?.proposed_tool_ids);
  const proposedAgentIds = asStringArray(proposal?.proposed_agent_ids);
  
  const handleApprove = async () => {
    if (!canApprove) {
      setError("Cannot approve proposal without session, turn, and proposal IDs");
      return;
    }
    if (approvalInFlight.current) return;
    approvalInFlight.current = true;
    setApproving(true);
    setError("");
    try {
      await lockSelectionProposal({
        session_id: sessionId,
        turn_id: turnId,
        proposal_id: proposalId,
        approved_tool_ids: proposedToolIds,
        approved_agent_ids: proposedAgentIds,
        approved_by: "user"
      });
      if (onApprove) {
        onApprove();
      }
    } catch (err: unknown) {
      setError(getErrorMessage(err, "Failed to lock proposal"));
    } finally {
      approvalInFlight.current = false;
      setApproving(false);
    }
  };

  /* ─ Governed progress from execution_scope ─ */
  const graphId = typeof scope?.graph_id === "string" ? scope.graph_id : "";
  const scopeProgress = typeof scope?.progress === "object" && scope.progress !== null
    ? (scope.progress as Record<string, unknown>)
    : null;
  const totalNodes = typeof scopeProgress?.total === "number" ? scopeProgress.total : 0;
  const completedNodes = typeof scopeProgress?.completed === "number" ? scopeProgress.completed : 0;
  const progressPct = totalNodes > 0 ? Math.min(100, Math.max(0, Math.round((completedNodes / totalNodes) * 100))) : 0;

  if (isPropose) {
    return (
      <div className="proposal-card proposal-card--propose">
        <div className="proposal-card__header">
          <span className="proposal-card__header-icon">🛡️</span> Action Proposal
        </div>
        <div className="proposal-card__desc">
          Forge is requesting permission to use the following capabilities for this task:
        </div>
        
        {proposedToolIds.length > 0 && (
          <div>
            <div className="proposal-card__label">Tools</div>
            <div className="proposal-card__chips">
              {proposedToolIds.map((id, index) => (
                <span key={`${index}-${id}`} className="proposal-card__chip">
                  <span className="proposal-card__chip-icon">🔧</span> {id}
                </span>
              ))}
            </div>
          </div>
        )}
        
        {proposedAgentIds.length > 0 && (
          <div>
            <div className="proposal-card__label">Agents</div>
            <div className="proposal-card__chips">
              {proposedAgentIds.map((id, index) => (
                <span key={`${index}-${id}`} className="proposal-card__chip">
                  <span className="proposal-card__chip-at">@</span>{id}
                </span>
              ))}
            </div>
          </div>
        )}

        {error && <div className="proposal-card__error">{error}</div>}

        <div className="proposal-card__actions">
          <button
            className="proposal-card__approve-btn"
            disabled={approving || !canApprove}
            onClick={handleApprove}
          >
            {approving ? (
              <>
                <span className="spinner proposal-card__spinner" /> Approving...
              </>
            ) : "Approve & Continue"}
          </button>
        </div>
      </div>
    );
  }

  if (isLocked) {
    const scopeAllowedTools = asStringArray(scope?.allowed_tool_ids).length > 0
      ? asStringArray(scope?.allowed_tool_ids)
      : asStringArray(proposal?.approved_tool_ids);
    const scopeAllowedAgents = asStringArray(scope?.allowed_agent_ids).length > 0
      ? asStringArray(scope?.allowed_agent_ids)
      : asStringArray(proposal?.approved_agent_ids);
    
    // If there's no graph progress to show, hide the locked card entirely — 
    // it's pure noise when tools are already approved
    if (!graphId || totalNodes === 0) return null;

    return (
      <div className="proposal-card proposal-card--locked">
        <div className="proposal-card__scope-label">Scope Locked</div>
        <div className="proposal-card__chips">
          {scopeAllowedTools.map((id, index) => (
            <span key={`tool-${index}-${id}`} className="proposal-card__chip proposal-card__chip--locked">
              {id}
            </span>
          ))}
          {scopeAllowedAgents.map((id, index) => (
            <span key={`agent-${index}-${id}`} className="proposal-card__chip proposal-card__chip--locked">
              <span className="proposal-card__chip-at proposal-card__chip-at--locked">@</span>{id}
            </span>
          ))}
        </div>

        {/* Governed progress from execution_scope */}
        {showGovernedProgress && (
          <div className="governed-progress proposal-card__progress">
            <div className="governed-progress__header">
              ⚡ Task Graph: {graphId}
            </div>
              <div
                aria-label={`Task graph progress for ${graphId}`}
                aria-valuemax={100}
                aria-valuemin={0}
                aria-valuenow={progressPct}
                className="governed-progress__bar-track"
                role="progressbar"
              >
              <div className="governed-progress__bar-fill" style={{ width: `${progressPct}%` }} />
            </div>
          </div>
        )}
      </div>
    );
  }

  return null;
}
