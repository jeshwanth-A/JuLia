"use client";

import { useState } from "react";
import { useActionLogs } from "@/hooks/useActionLogs";
import type { ActionTruthRecord } from "@/lib/api";
import { getActionTruth } from "@/lib/api";
import { sanitizeVisibleText, sanitizeVisibleValue } from "@/lib/publicText";

export function ActionLogsTab() {
  const { logs, loading, error, refetch, approveLog } = useActionLogs({ limit: 100 });
  const [selectedActionId, setSelectedActionId] = useState<string | null>(null);
  const [truthCache, setTruthCache] = useState<Record<string, ActionTruthRecord>>({});
  const [truthLoading, setTruthLoading] = useState<Record<string, boolean>>({});

  const handleSelect = async (actionId: string) => {
    setSelectedActionId(actionId);
    if (!truthCache[actionId] && !truthLoading[actionId]) {
      setTruthLoading((prev) => ({ ...prev, [actionId]: true }));
      try {
        const truth = await getActionTruth(actionId);
        setTruthCache((prev) => ({ ...prev, [actionId]: truth }));
      } catch (err) {
        console.error("Failed to load truth", err);
      } finally {
        setTruthLoading((prev) => ({ ...prev, [actionId]: false }));
      }
    }
  };

  const selectedLog = logs.find((l) => l.action_id === selectedActionId) || null;
  const selectedTruth = selectedActionId ? truthCache[selectedActionId] : null;

  return (
    <div className="flex h-full w-full">
      <div className="w-1/3 border-r border-[var(--border-subtle)] overflow-y-auto flex flex-col bg-[var(--bg-subtle)]">
        <div className="p-3 border-b border-[var(--border-subtle)] flex justify-between items-center bg-[var(--bg-panel)] sticky top-0 z-10">
          <h3 className="font-medium text-sm">Recent Actions</h3>
          <button type="button" onClick={() => refetch()} title="Refresh recent actions" aria-busy={loading} className="text-xs px-2 py-1 rounded-[6px] border border-[var(--border-subtle)] text-[var(--fg-muted)] hover:text-[var(--fg-base)] hover:bg-[var(--bg-subtle)] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent)] disabled:opacity-50 disabled:cursor-not-allowed" disabled={loading}>
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
        
        {error && (
          <div role="alert" className="p-3 text-sm text-[var(--app-error)] m-2 rounded-[8px] border border-[var(--border-subtle)]">
            {error.message}
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-2 space-y-2">
          {logs.length === 0 && !loading && !error && (
            <div className="p-4 text-center text-sm text-[var(--fg-muted)]">
              No recent actions found.
            </div>
          )}
          {logs.map((log) => (
            <button
              key={log.action_id}
              type="button"
              aria-pressed={selectedActionId === log.action_id}
              onClick={() => handleSelect(log.action_id)}
              className={`w-full text-left p-3 rounded-[8px] border transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent)] ${
                selectedActionId === log.action_id
                  ? "bg-[var(--bg-panel)] border-[var(--app-accent)]"
                  : "bg-[var(--bg-panel)] border-[var(--border-subtle)] hover:border-[var(--fg-muted)]"
              }`}
            >
              <div className="flex justify-between items-start mb-1 gap-2">
                <span className="font-medium text-sm truncate flex-1">{log.tool_name || log.action_type || "Unknown action"}</span>
                <span className={`inline-flex items-center gap-1.5 text-[11px] font-medium whitespace-nowrap shrink-0 ${
                  log.status === "completed" ? "text-[var(--app-success)]" :
                  log.status === "failed" || log.status === "error" ? "text-[var(--app-error)]" :
                  log.status === "pending_confirmation" ? "text-[var(--app-warning)]" :
                  "text-[var(--fg-muted)]"
                }`}>
                  <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-current" />
                  {log.status === "pending_confirmation" ? "Awaiting Auth" : log.status}
                </span>
              </div>
              <p className="text-xs text-[var(--fg-muted)] line-clamp-2 leading-relaxed">
                {sanitizeVisibleText(log.input_summary_text || JSON.stringify(log.input_summary || {}))}
              </p>
              <div className="mt-2 text-[10px] text-[var(--fg-muted)] opacity-70 flex justify-between">
                <span className="font-mono">{log.action_id.split("-").pop() || log.action_id}</span>
                <span className="tabular-nums">{new Date(log.created_at).toLocaleTimeString()}</span>
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="w-2/3 h-full overflow-y-auto bg-[var(--bg-panel)] flex flex-col">
        {selectedLog ? (
          <div className="p-6 space-y-6 max-w-4xl mx-auto w-full">
            <header className="border-b pb-4">
              <div className="flex justify-between items-start mb-2">
                <h2 className="text-xl font-semibold">{selectedLog.tool_name || "Action Details"}</h2>
                {selectedLog.status === "pending_confirmation" && (
                  <div className="flex gap-2">
                    <button type="button" onClick={() => approveLog(selectedLog.action_id, false)} className="px-3 py-1.5 text-xs font-medium text-[var(--app-error)] rounded-[6px] border border-[var(--border-subtle)] hover:bg-[var(--bg-subtle)] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent)]">
                      Reject
                    </button>
                    <button type="button" onClick={() => approveLog(selectedLog.action_id, true)} className="px-3 py-1.5 text-xs font-medium bg-green-600 text-white rounded-[6px] hover:bg-green-700 transition-colors border border-green-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--app-accent)]">
                      Approve Action
                    </button>
                  </div>
                )}
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--fg-muted)] font-mono print-color-adjust-exact">
                <span>ID: {selectedLog.action_id}</span>
                <span>Type: {selectedLog.action_type}</span>
                <span>Actor: {selectedLog.actor_id ?? "unknown"}</span>
              </div>
            </header>

            <section>
              <h4 className="text-xs font-medium text-[var(--fg-muted)] mb-2 flex items-center gap-2">
                Input Payload
                <span className="h-px flex-1 bg-[var(--border-subtle)]"></span>
              </h4>
              <div className="bg-[var(--bg-subtle)] border border-[var(--border-subtle)] rounded-[8px] p-4 overflow-x-auto">
                <pre className="text-xs font-mono leading-relaxed text-[var(--fg-base)]">
                  {JSON.stringify(selectedLog.input_payload, null, 2)}
                </pre>
              </div>
            </section>

            <section>
              <h4 className="text-xs font-medium text-[var(--fg-muted)] mb-2 flex items-center gap-2">
                Output Payload
                <span className="h-px flex-1 bg-[var(--border-subtle)]"></span>
              </h4>
              {selectedLog.error ? (
                <div className="bg-red-50 dark:bg-red-950/20 text-red-600 dark:text-red-400 border border-red-200 dark:border-red-900/30 rounded-md p-4">
                  <pre className="text-xs font-mono leading-relaxed whitespace-pre-wrap">{sanitizeVisibleText(selectedLog.error)}</pre>
                </div>
              ) : (
                <div className="bg-[var(--bg-subtle)] border border-[var(--border-subtle)] rounded-[8px] p-4 overflow-x-auto">
                  <pre className="text-xs font-mono leading-relaxed text-[var(--fg-base)]">
                    {JSON.stringify(sanitizeVisibleValue(selectedLog.output), null, 2) || "{}"}
                  </pre>
                </div>
              )}
            </section>

            <section>
              <h4 className="text-xs font-medium text-[var(--fg-muted)] mb-2 flex items-center gap-2">
                Backend Truth Metadata
                <span className="h-px flex-1 bg-[var(--border-subtle)]"></span>
              </h4>
              {truthLoading[selectedLog.action_id] ? (
                <div className="text-sm text-[var(--fg-muted)] italic p-4 text-center border rounded-md bg-[var(--bg-subtle)]">Loading truth record...</div>
              ) : selectedTruth ? (
                <div className="bg-[var(--bg-subtle)] border border-[var(--border-subtle)] rounded-[8px] p-4 overflow-x-auto">
                  <pre className="text-xs font-mono leading-relaxed text-[var(--fg-base)]">
                    {JSON.stringify(sanitizeVisibleValue(selectedTruth), null, 2)}
                  </pre>
                </div>
              ) : (
                <div className="text-sm text-[var(--fg-muted)] italic p-4 text-center border rounded-md bg-[var(--bg-subtle)]">Truth record not available.</div>
              )}
            </section>
          </div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-[var(--fg-muted)] space-y-4">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1" className="w-16 h-16 opacity-20">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
            <p>Select an action to view its inspectable payload</p>
          </div>
        )}
      </div>
    </div>
  );
}
