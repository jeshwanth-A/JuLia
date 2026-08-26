"use client";

import type { AgentObservation, AgentToolCall } from "@/hooks/useAgent";

interface ToolCallCardProps {
  cardId: string;
  toolCall: AgentToolCall;
  observation?: AgentObservation;
  actionPending?: boolean;
  undoAvailable?: boolean;
  onApply: (cardId: string, call: AgentToolCall) => void;
  onUndo: (cardId: string, call: AgentToolCall) => void;
  onRerun: (cardId: string, call: AgentToolCall) => void;
}

function formatPayload(payload: unknown): string {
  try {
    return JSON.stringify(payload, null, 2);
  } catch {
    return String(payload ?? "");
  }
}

export function ToolCallCard({
  cardId,
  toolCall,
  observation,
  actionPending = false,
  undoAvailable = false,
  onApply,
  onUndo,
  onRerun,
}: ToolCallCardProps) {
  const status = observation ? (observation.success ? "OK" : "ERROR") : "PENDING";
  const statusClass = status === "OK" ? "ui-status ui-status--ok" : status === "ERROR" ? "ui-status ui-status--error" : "ui-status ui-status--pending";

  return (
    <article className="ui-block-card">
      <div className="flex items-center justify-between gap-2">
        <h4 className="ui-block-title">Tool: {toolCall.name || "unknown"}</h4>
        <span className={statusClass}>
          {status}
        </span>
      </div>

      <div className="mt-2 grid gap-2 md:grid-cols-2">
        <div>
          <p className="mb-1 text-[11px] uppercase tracking-wide app-muted">Arguments</p>
          <pre className="ui-code-panel">
            {formatPayload(toolCall.arguments)}
          </pre>
        </div>

        <div>
          <p className="mb-1 text-[11px] uppercase tracking-wide app-muted">Result</p>
          <pre className="ui-code-panel">
            {observation ? (observation.error ? observation.error : formatPayload(observation.result)) : "Awaiting output..."}
          </pre>
        </div>
      </div>

      <div className="ui-actions">
        <button
          className="route-btn route-btn--small route-btn--primary"
          disabled={actionPending}
          onClick={() => onApply(cardId, toolCall)}
          type="button"
        >
          Apply
        </button>
        <button
          className="route-btn route-btn--small route-btn--secondary"
          disabled={actionPending || !undoAvailable}
          onClick={() => onUndo(cardId, toolCall)}
          type="button"
        >
          Undo
        </button>
        <button
          className="route-btn route-btn--small route-btn--secondary"
          disabled={actionPending}
          onClick={() => onRerun(cardId, toolCall)}
          type="button"
        >
          Re-run
        </button>
      </div>
    </article>
  );
}
