"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { listActionLogs, type ActionLogRecord } from "@/lib/api";
import { sanitizeVisibleText } from "@/lib/publicText";

function formatTime(dateStr: string): string {
  try {
    const date = new Date(dateStr);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMin = Math.floor(diffMs / 60000);
    if (diffMin < 1) return "now";
    if (diffMin < 60) return `${diffMin}m`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr}h`;
    const diffDays = Math.floor(diffHr / 24);
    if (diffDays < 7) return `${diffDays}d`;
    return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  } catch {
    return "";
  }
}

function formatDuration(ms: number | null): string {
  if (ms === null) return "";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function statusColor(status: string): { bg: string; text: string } {
  switch (status) {
    case "approved":
    case "completed":
    case "success":
    case "succeeded":
      return { bg: "#22c55e22", text: "#22c55e" };
    case "blocked":
    case "failed":
    case "error":
      return { bg: "#ef444422", text: "#ef4444" };
    case "running":
    case "in_progress":
      return { bg: "#a3a3a322", text: "#a3a3a3" };
    case "skipped":
      return { bg: "#6b728022", text: "#6b7280" };
    case "pending":
      return { bg: "#f59e0b22", text: "#f59e0b" };
    default:
      return { bg: "#6b728022", text: "#6b7280" };
  }
}

function statusSymbol(status: string): string {
  switch (status) {
    case "approved":
    case "completed":
    case "success":
    case "succeeded":
      return "✓";
    case "blocked":
    case "failed":
    case "error":
      return "✗";
    case "running":
    case "in_progress":
      return "⟳";
    case "skipped":
      return "○";
    case "pending":
      return "!";
    default:
      return "•";
  }
}

function RefreshIcon() {
  return (
    <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="23 4 23 10 17 10" />
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
    </svg>
  );
}

function ChevronDownIcon() {
  return (
    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="6 9 12 15 18 9" />
    </svg>
  );
}

export function ActivityPanel() {
  const [actions, setActions] = useState<ActionLogRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const controllerRef = useRef<AbortController | null>(null);

  const loadActions = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setIsLoading(true);
    setError(null);
    try {
      const response = await listActionLogs({ limit: 100 }, controller.signal);
      if (!controller.signal.aborted) {
        setActions(response.actions);
      }
    } catch (cause) {
      if (controller.signal.aborted) {
        return;
      }
      setError(cause instanceof Error ? cause.message : "Failed to load activity");
    } finally {
      if (!controller.signal.aborted) {
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadActions();
    return () => controllerRef.current?.abort();
  }, [loadActions]);

  const filtered = useMemo(() => {
    if (!filter.trim()) {
      return actions;
    }
    const term = filter.trim().toLowerCase();
    return actions.filter(
      (action) =>
        action.tool_name.toLowerCase().includes(term) ||
        action.action_type.toLowerCase().includes(term) ||
        action.status.toLowerCase().includes(term) ||
        action.output_summary_text?.toLowerCase().includes(term) ||
        action.object_type?.toLowerCase().includes(term),
    );
  }, [actions, filter]);

  return (
    <div className="sidebar-panel">
      <div className="sidebar-panel-header">
        <h3 className="sidebar-panel-title">Activity</h3>
        <div className="sidebar-header-actions">
          <button aria-label="Refresh activity" className="sidebar-icon-btn" onClick={() => void loadActions()} title="Refresh activity" type="button">
            <RefreshIcon />
          </button>
        </div>
      </div>

      <div className="sidebar-filter">
        <input
          aria-label="Search activity"
          className="sidebar-filter-input"
          onChange={(event) => setFilter(event.target.value)}
          placeholder="Search activity…"
          type="search"
          value={filter}
        />
      </div>

      <div className="sidebar-list activity-timeline">
        {isLoading && actions.length === 0 ? (
          <div className="sidebar-empty">Loading…</div>
        ) : error ? (
          <div className="sidebar-empty sidebar-empty--error" role="alert">{error}</div>
        ) : filtered.length === 0 ? (
          <div className="sidebar-empty">{filter ? "No matching activity. Clear the search to see all." : "No activity yet. Tool runs will appear here."}</div>
        ) : (
          filtered.map((action) => {
            const isExpanded = expandedId === action.action_id;
            const { bg, text } = statusColor(action.status);

            return (
              <div key={action.action_id} className="activity-item">
                <div aria-hidden="true" className="activity-timeline-line" />
                <button
                  aria-expanded={isExpanded}
                  className="activity-item-header"
                  onClick={() => setExpandedId(isExpanded ? null : action.action_id)}
                  type="button"
                >
                  <span className="activity-status-icon" style={{ background: bg, color: text }} title={action.status}>
                    {statusSymbol(action.status)}
                  </span>
                  <div className="activity-item-info">
                    <span className="activity-item-tool truncate" title={action.tool_name}>{action.tool_name}</span>
                    <span className="activity-item-meta tabular-nums">
                      {action.action_type}
                      {action.output_type ? ` · ${action.output_type}` : ""}
                      {action.duration_ms !== null ? ` · ${formatDuration(action.duration_ms)}` : ""}
                      {" · "}
                      {formatTime(action.created_at)}
                    </span>
                  </div>
                  <span
                    aria-hidden="true"
                    className="activity-item-chevron"
                    style={{ transform: isExpanded ? "rotate(180deg)" : "none" }}
                  >
                    <ChevronDownIcon />
                  </span>
                </button>
                {isExpanded && (
                  <div className="activity-item-body">
                    {action.input_summary_text && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Input</span>
                        <span className="activity-detail-value">{sanitizeVisibleText(action.input_summary_text)}</span>
                      </div>
                    )}
                    {action.output_summary_text && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Output</span>
                        <span className="activity-detail-value">{sanitizeVisibleText(action.output_summary_text)}</span>
                      </div>
                    )}
                    {action.output_type && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Type</span>
                        <span className="activity-detail-value">{action.output_type}</span>
                      </div>
                    )}
                    {action.object_type && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Object</span>
                        <span className="activity-detail-value">{action.object_type}</span>
                      </div>
                    )}
                    {(action.durable_write || action.durable_metadata_mutation) && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Truth</span>
                        <span className="activity-detail-value">
                          {action.durable_write ? "Durable write" : "Metadata mutation"}
                          {action.durable_write && action.durable_metadata_mutation ? " + metadata mutation" : ""}
                        </span>
                      </div>
                    )}
                    {action.truth?.storage_ref && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Location</span>
                        <span className="activity-detail-value">{String(action.truth.storage_ref)}</span>
                      </div>
                    )}
                    {(action.record_refs?.length ?? 0) > 0 && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Records</span>
                        <span className="activity-detail-value">{action.record_refs?.join(", ")}</span>
                      </div>
                    )}
                    {action.actor_id && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Actor</span>
                        <span className="activity-detail-value">{action.actor_id}</span>
                      </div>
                    )}
                    {action.cost_usd !== null && action.cost_usd > 0 && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Cost</span>
                        <span className="activity-detail-value">${action.cost_usd.toFixed(4)}</span>
                      </div>
                    )}
                    {action.error && (
                      <div className="activity-detail">
                        <span className="activity-detail-label">Error</span>
                        <span className="activity-detail-value">{action.error}</span>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
