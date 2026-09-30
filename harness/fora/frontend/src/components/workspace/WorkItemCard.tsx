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
  const title = sanitizeVisibleText(workItem.title) || "Untitled";
  const fileCount = workItem.related_context_files.length + workItem.related_files.length;
  const toolCount = workItem.related_tools.length;
  return (
    <div className={`wi-result-card rounded-lg ${statusModifier(workItem.status)}`}>
      <div className="wi-result-card-header">
        <span className="wi-result-card-kind">{workItem.kind}</span>
        <span className="wi-result-card-status">
          {statusLabel(workItem.status)}
        </span>
      </div>
      <h4 className="wi-result-card-title truncate font-semibold" title={title}>{title}</h4>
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
      {(fileCount > 0 || toolCount > 0) && (
        <div className="wi-result-card-relations text-[var(--app-text-muted)] tabular-nums">
          {fileCount > 0 && (
            <span className="wi-result-card-rel">
              {fileCount} file{fileCount === 1 ? "" : "s"}
            </span>
          )}
          {toolCount > 0 && (
            <span className="wi-result-card-rel">
              {toolCount} tool{toolCount === 1 ? "" : "s"}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
