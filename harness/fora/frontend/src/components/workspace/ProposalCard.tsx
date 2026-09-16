"use client";

import { useState } from "react";
import { lockSelectionProposal } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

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
  
  if (!proposal && !scope) return null;

  const proposalState = String(proposal?.state || "").toLowerCase();
  const isPropose = proposalState === "propose";
  const isLocked = proposalState === "user_locked" || proposalState === "executing" || proposalState === "complete" || scope;

  const sessionId = String(state.session_id || "");
  const turnId = String(state.turn_id || proposal?.turn_id || "");
  const proposalId = String(proposal?.proposal_id || "");
  const proposedToolIds = (proposal?.proposed_tool_ids as string[]) || [];
  const proposedAgentIds = (proposal?.proposed_agent_ids as string[]) || [];
  
  const handleApprove = async () => {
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
  const progressPct = totalNodes > 0 ? Math.round((completedNodes / totalNodes) * 100) : 0;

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
              {proposedToolIds.map(id => (
                <span key={id} className="proposal-card__chip">
                  <span style={{ fontSize: "0.8rem", opacity: 0.8 }}>🔧</span> {id}
                </span>
              ))}
            </div>
          </div>
        )}
        
        {proposedAgentIds.length > 0 && (
          <div>
            <div className="proposal-card__label">Agents</div>
            <div className="proposal-card__chips">
              {proposedAgentIds.map(id => (
                <span key={id} className="proposal-card__chip">
                  <span style={{ color: "var(--app-accent)" }}>@</span>{id}
                </span>
              ))}
            </div>
          </div>
        )}

        {error && <div className="proposal-card__error">{error}</div>}

        <div className="proposal-card__actions">
          <button
            className="proposal-card__approve-btn"
            disabled={approving}
            onClick={handleApprove}
          >
            {approving ? (
              <>
                <span className="spinner" style={{
                  width: "14px", height: "14px",
                  border: "2px solid rgba(0,0,0,0.1)", borderTopColor: "#000",
                  borderRadius: "50%", animation: "spin 1s linear infinite",
                  display: "inline-block",
                }} /> Approving...
              </>
            ) : "Approve & Continue"}
          </button>
        </div>
      </div>
    );
  }

  if (isLocked) {
    const scopeAllowedTools = (scope?.allowed_tool_ids as string[]) || (proposal?.approved_tool_ids as string[]) || [];
    const scopeAllowedAgents = (scope?.allowed_agent_ids as string[]) || (proposal?.approved_agent_ids as string[]) || [];
    
    // If there's no graph progress to show, hide the locked card entirely — 
    // it's pure noise when tools are already approved
    if (!graphId || totalNodes === 0) return null;

    if (scopeAllowedTools.length === 0 && scopeAllowedAgents.length === 0 && !graphId) return null;

    return (
      <div className="proposal-card proposal-card--locked" style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div className="proposal-card__scope-label">Scope Locked</div>
        <div className="proposal-card__chips">
          {scopeAllowedTools.map(id => (
            <span key={`tool-${id}`} className="proposal-card__chip proposal-card__chip--locked">
              {id}
            </span>
          ))}
          {scopeAllowedAgents.map(id => (
            <span key={`agent-${id}`} className="proposal-card__chip proposal-card__chip--locked">
              <span style={{opacity: 0.7}}>@</span>{id}
            </span>
          ))}
        </div>

        {/* Governed progress from execution_scope */}
        {showGovernedProgress && graphId && totalNodes > 0 && (
          <div className="governed-progress" style={{ width: "100%", margin: "8px 0 0" }}>
            <div className="governed-progress__header">
              ⚡ Task Graph: {graphId}
            </div>
            <div className="governed-progress__bar-track">
              <div className="governed-progress__bar-fill" style={{ width: `${progressPct}%` }} />
            </div>
          </div>
        )}
      </div>
    );
  }

  return null;
}
