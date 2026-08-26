"use client";

import type { WorkItemRecord } from "@/lib/api";
import { sanitizeVisibleText } from "@/lib/publicText";

function statusLabel(status: string): string {
  switch (status) {
    case "completed":
    case "done":
      return "Completed";
    case "in_progress":
    case "running":
      return "In Progress";
    case "failed":
    case "error":
      return "Failed";
    case "pending":
    case "queued":
      return "Pending";
    default:
      return status;
  }
}

function statusModifier(status: string): string {
  switch (status) {
    case "completed":
    case "done":
      return "wi-result-card--success";
    case "in_progress":
    case "running":
      return "wi-result-card--running";
    case "failed":
    case "error":
      return "wi-result-card--error";
    default:
      return "";
  }
}

interface WorkItemCardProps {
  workItem: WorkItemRecord;
}

export function WorkItemCard({ workItem }: WorkItemCardProps) {
  return (
    <div className={`wi-result-card ${statusModifier(workItem.status)}`}>
      <div className="wi-result-card-header">
        <span className="wi-result-card-kind">{workItem.kind}</span>
        <span className={`wi-result-card-status`}>
          {statusLabel(workItem.status)}
        </span>
      </div>
      <h4 className="wi-result-card-title">{sanitizeVisibleText(workItem.title) || "Untitled"}</h4>
      {workItem.summary && (
        <p className="wi-result-card-summary">{sanitizeVisibleText(workItem.summary)}</p>
      )}
      {workItem.tags.length > 0 && (
        <div className="wi-result-card-tags">
          {workItem.tags.map((tag) => (
            <span key={tag} className="wi-result-card-tag">
              {tag}
            </span>
          ))}
        </div>
      )}
      {(workItem.related_context_files.length > 0 ||
        workItem.related_files.length > 0 ||
        workItem.related_tools.length > 0) && (
        <div className="wi-result-card-relations">
          {workItem.related_context_files.length + workItem.related_files.length > 0 && (
            <span className="wi-result-card-rel">
              📁 {workItem.related_context_files.length + workItem.related_files.length} file{workItem.related_context_files.length + workItem.related_files.length === 1 ? "" : "s"}
            </span>
          )}
          {workItem.related_tools.length > 0 && (
            <span className="wi-result-card-rel">
              🔧 {workItem.related_tools.length} tool{workItem.related_tools.length !== 1 ? "s" : ""}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
