"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { deleteWorkItem, listWorkItems, type WorkItemRecord } from "@/lib/api";
import { sanitizeVisibleText } from "@/lib/publicText";
import { toast } from "@/lib/toast";
import { filterWorkItemsForProject } from "@/lib/workItemScope";
import { WORK_ITEMS_CHANGED_EVENT, type WorkItemsChangedDetail } from "../WorkspaceEventContexts";
import { OverviewOverlay } from "../OverviewOverlay";
import { useWorkspaceHelpDetails } from "../useWorkspaceHelpDetails";
import { useWorkspaceState } from "../WorkspaceStateContext";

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

function statusDot(status: string): string {
  switch (status) {
    case "completed":
    case "done":
      return "#22c55e";
    case "in_progress":
    case "running":
      return "#64748b";
    case "failed":
    case "error":
      return "#ef4444";
    case "pending":
    case "queued":
      return "#f59e0b";
    default:
      return "#6b7280";
  }
}

function formatKindLabel(kind: string): string {
  const normalized = kind.replace(/_/g, " ").trim();
  if (!normalized) {
    return "Item";
  }
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function formatStatusLabel(status: string): string {
  const normalized = status.replace(/_/g, " ").trim();
  if (!normalized) {
    return "Unknown";
  }
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function relationCount(item: WorkItemRecord): number {
  return item.related_context_files.length + item.related_files.length;
}

function primaryWorkItemText(item: WorkItemRecord): string {
  return item.query_text?.trim() || item.title?.trim() || "Untitled";
}

function secondaryWorkItemText(item: WorkItemRecord, primary: string): string {
  const candidates = [item.summary, item.title, item.content];
  const normalizedPrimary = primary.trim().toLowerCase();

  for (const candidate of candidates) {
    const text = candidate?.trim();
    if (!text) {
      continue;
    }
    if (text.toLowerCase() === normalizedPrimary) {
      continue;
    }
    return text;
  }

  return "";
}

function readRecordString(source: Record<string, unknown>, key: string): string {
  const value = source[key];
  return typeof value === "string" ? value.trim() : "";
}

function formatCapabilitySelection(value: unknown): string {
  if (Array.isArray(value)) {
    const labels = value
      .map((item) => String(item ?? "").trim().toLowerCase())
      .filter(Boolean)
      .map((token) => {
        if (token === "use_existing_tools") return "Use Existing Tools";
        if (token === "create_tools") return "Create Tools";
        if (token === "use_store") return "Use Store";
        return "";
      })
      .filter(Boolean);
    return labels.length > 0 ? labels.join(", ") : "No tool capabilities";
  }
  const legacy = String(value ?? "").trim().toLowerCase();
  if (legacy === "local_files") return "Use Existing Tools";
  if (legacy === "dynamic_both" || legacy === "local_live" || legacy === "ai_tool_live_creation") {
    return "Use Existing Tools, Create Tools";
  }
  return "";
}

function formatModelLabel(modelToken: string): string {
  const normalized = modelToken.trim();
  if (!normalized) {
    return "Not recorded";
  }
  const parts = normalized.split("/").filter(Boolean);
  if (parts.length <= 1) {
    return normalized;
  }
  return `${parts.slice(1).join(" /")} (${parts[0]})`;
}

function TrashIcon() {
  return (
    <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="3 6 5 6 21 6" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
    </svg>
  );
}

function CheckBoxIcon() {
  return (
    <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="9 11 12 14 22 4" />
      <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
    </svg>
  );
}

function UncheckedIcon() {
  return (
    <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
    </svg>
  );
}

function RefreshIcon() {
  return (
    <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="23 4 23 10 17 10" />
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
    </svg>
  );
}

function WorkItemKindIcon({ kind }: { kind: string }) {
  switch (kind) {
    case "response":
      return (
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <path d="M7 18.5c-1.7 0-3-1.3-3-3V7.5c0-1.7 1.3-3 3-3h10c1.7 0 3 1.3 3 3v8c0 1.7-1.3 3-3 3H11l-4 3v-3H7z" />
        </svg>
      );
    case "analysis":
      return (
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="11" cy="11" r="6" />
          <path d="m20 20-3.5-3.5" />
        </svg>
      );
    case "code":
      return (
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <path d="m8 9-4 3 4 3" />
          <path d="m16 9 4 3-4 3" />
          <path d="m13 6-2 12" />
        </svg>
      );
    case "plan":
      return (
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <rect x="5" y="4" width="14" height="16" rx="2" />
          <path d="M9 8h6" />
          <path d="M9 12h6" />
          <path d="M9 16h4" />
        </svg>
      );
    case "report":
      return (
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 19V9" />
          <path d="M12 19V5" />
          <path d="M19 19v-7" />
        </svg>
      );
    default:
      return (
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <path d="M7 3h7l5 5v13H7z" />
          <path d="M14 3v5h5" />
        </svg>
      );
  }
}

interface DeleteDialogState {
  ids: string[];
  count: number;
}

export function WorkItemsPanel() {
  const helpDetails = useWorkspaceHelpDetails();
  const {
    state: { currentProjectId },
  } = useWorkspaceState();
  const [workItems, setWorkItems] = useState<WorkItemRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectMode, setSelectMode] = useState(false);
  const [deleteDialog, setDeleteDialog] = useState<DeleteDialogState | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [selectedWorkItem, setSelectedWorkItem] = useState<WorkItemRecord | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  const loadWorkItems = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setIsLoading(true);
    setError(null);
    try {
      const response = await listWorkItems(
        { limit: 200, projectId: currentProjectId },
        controller.signal,
      );
      if (!controller.signal.aborted) {
        setWorkItems(response.work_items);
      }
    } catch (cause) {
      if (controller.signal.aborted) {
        return;
      }
      setError(cause instanceof Error ? cause.message : "Failed to load work items");
    } finally {
      if (!controller.signal.aborted) {
        setIsLoading(false);
      }
    }
  }, [currentProjectId]);

  useEffect(() => {
    void loadWorkItems();
    return () => controllerRef.current?.abort();
  }, [loadWorkItems]);

  useLayoutEffect(() => {
    setExpandedId(null);
    setSelectedIds(new Set());
    setSelectMode(false);
    setDeleteDialog(null);
    setSelectedWorkItem(null);
  }, [currentProjectId]);

  useEffect(() => {
    const handleWorkItemsChanged = (event: Event) => {
      const detail = (event as CustomEvent<WorkItemsChangedDetail>).detail;
      const eventProjectId = detail?.projectId ?? null;
      if (eventProjectId && currentProjectId && eventProjectId !== currentProjectId) {
        return;
      }
      void loadWorkItems();
    };
    window.addEventListener(WORK_ITEMS_CHANGED_EVENT, handleWorkItemsChanged);
    return () => window.removeEventListener(WORK_ITEMS_CHANGED_EVENT, handleWorkItemsChanged);
  }, [currentProjectId, loadWorkItems]);

  const filtered = useMemo(() => {
    const scopedItems = filterWorkItemsForProject(workItems, currentProjectId);
    if (!filter.trim()) {
      return scopedItems;
    }
    const term = filter.trim().toLowerCase();
    return scopedItems.filter((item) => {
      const title = (item.title || "").toLowerCase();
      const kind = item.kind.toLowerCase();
      const summary = (item.summary || "").toLowerCase();
      return title.includes(term) || kind.includes(term) || summary.includes(term);
    });
  }, [currentProjectId, filter, workItems]);

  const toggleSelection = useCallback((id: string) => {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }, []);

  const handleSelectAll = useCallback(() => {
    if (selectedIds.size === filtered.length && filtered.length > 0) {
      setSelectedIds(new Set());
      return;
    }
    setSelectedIds(new Set(filtered.map((item) => item.work_item_id)));
  }, [filtered, selectedIds.size]);

  const handleDeleteSelected = useCallback(() => {
    if (selectedIds.size === 0 || isDeleting) {
      return;
    }
    setDeleteDialog({ ids: Array.from(selectedIds), count: selectedIds.size });
  }, [isDeleting, selectedIds]);

  const confirmDelete = useCallback(async () => {
    if (!deleteDialog || deleteDialog.ids.length === 0 || isDeleting) {
      return;
    }
    setIsDeleting(true);
    try {
      const results = await Promise.allSettled(
        deleteDialog.ids.map((id) => deleteWorkItem(id, { projectId: currentProjectId })),
      );
      const deletedIds = deleteDialog.ids.filter((_, index) => results[index]?.status === "fulfilled");
      const failedCount = deleteDialog.ids.length - deletedIds.length;

      if (deletedIds.length > 0) {
        const deletedSet = new Set(deletedIds);
        setWorkItems((current) => current.filter((item) => !deletedSet.has(item.work_item_id)));
        setExpandedId((current) => (current && deletedSet.has(current) ? null : current));
      }

      setSelectedIds(new Set());
      setSelectMode(false);
      setDeleteDialog(null);

      if (failedCount === 0) {
        toast.success(
          deletedIds.length === 1 ? "Work item deleted." : `${deletedIds.length} work items deleted.`,
        );
      } else if (deletedIds.length > 0) {
        toast.error(
          `Deleted ${deletedIds.length} work item${deletedIds.length === 1 ? "" : "s"}, but ${failedCount} failed.`,
        );
      } else {
        toast.error("Failed to delete the selected work items.");
      }
    } finally {
      setIsDeleting(false);
    }
  }, [currentProjectId, deleteDialog, isDeleting]);

  const allSelected = filtered.length > 0 && selectedIds.size === filtered.length;
  const selectedWorkItemDetails = selectedWorkItem
    ? [
        { label: "Kind", value: formatKindLabel(selectedWorkItem.kind) },
        { label: "Status", value: selectedWorkItem.status || "-" },
        { label: "Created", value: formatTime(selectedWorkItem.created_at) },
        { label: "Updated", value: formatTime(selectedWorkItem.updated_at) },
        { label: "Storage", value: selectedWorkItem.storage_ref || "-" },
      ]
    : [];
  const selectedWorkItemHelp = (() => {
    if (!selectedWorkItem) {
      return null;
    }
    const provenance = selectedWorkItem.provenance ?? {};
    const recordedModel = readRecordString(provenance, "selected_model_token") || readRecordString(provenance, "agent_active_model");
    const recordedQueryMode = readRecordString(provenance, "control_policy") || readRecordString(provenance, "query_mode");
    const recordedExecutionMode =
      formatCapabilitySelection(provenance.capability_selection) ||
      formatCapabilitySelection(provenance.execution_mode);
    const recordedThinking = readRecordString(provenance, "thinking_display");
    const recordedShowThinking = provenance.show_thinking;

    return {
      model: formatModelLabel(recordedModel || helpDetails.model),
      queryMode: recordedQueryMode || helpDetails.queryMode,
      executionMode: recordedExecutionMode || helpDetails.executionMode,
      thinking: typeof recordedShowThinking === "boolean"
        ? recordedShowThinking
          ? `Shown as ${recordedThinking || helpDetails.thinkingDisplay}`
          : "Hidden"
        : helpDetails.showThinking
          ? `Shown as ${recordedThinking || helpDetails.thinkingDisplay}`
          : "Hidden",
      source: recordedModel || recordedQueryMode || recordedExecutionMode || recordedThinking || typeof recordedShowThinking === "boolean"
        ? "Recorded on this item"
        : "Current workspace defaults",
    };
  })();

  return (
    <div className="sidebar-panel">
      <div className="sidebar-panel-header sidebar-panel-header--with-summary">
        <div className="sidebar-panel-heading">
          <h3 className="sidebar-panel-title">Work items</h3>
          <p className="sidebar-panel-summary">Open an item for details.</p>
        </div>
        <div className="sidebar-header-actions">
          <button
            aria-label={selectMode ? "Cancel selection" : "Select work items"}
            aria-pressed={selectMode}
            className={`sidebar-icon-btn${selectMode ? " sidebar-icon-btn--active" : ""}`}
            onClick={() => {
              if (selectMode) {
                setSelectedIds(new Set());
              }
              setSelectMode(!selectMode);
            }}
            title={selectMode ? "Cancel selection" : "Select work items"}
            type="button"
          >
            <CheckBoxIcon />
          </button>
          <button aria-label="Refresh work items" className="sidebar-icon-btn" onClick={() => void loadWorkItems()} title="Refresh work items" type="button">
            <RefreshIcon />
          </button>
        </div>
      </div>

      {selectMode && (
        <div className="sidebar-bulk-bar">
          <button className="sidebar-bulk-btn" onClick={handleSelectAll} type="button">
            {allSelected ? "Deselect all" : "Select all"}
          </button>
          <button
            className="sidebar-bulk-btn sidebar-bulk-btn--danger ml-auto tabular-nums disabled:cursor-not-allowed disabled:opacity-50"
            disabled={selectedIds.size === 0 || isDeleting}
            onClick={handleDeleteSelected}
            type="button"
          >
            <TrashIcon />
            {isDeleting ? "Deleting..." : `Delete${selectedIds.size > 0 ? ` (${selectedIds.size})` : ""}`}
          </button>
        </div>
      )}

      <div className="sidebar-filter">
        <input
          className="sidebar-filter-input"
          onChange={(event) => setFilter(event.target.value)}
          placeholder="Search work items…"
          type="text"
          value={filter}
        />
      </div>

      <div className="sidebar-list">
        {isLoading && workItems.length === 0 ? (
          <div className="sidebar-empty">Loading…</div>
        ) : error ? (
          <div className="sidebar-empty sidebar-empty--error">{error}</div>
        ) : filtered.length === 0 ? (
          <div className="sidebar-empty">
            {filter ? "No matching work items" : currentProjectId ? "No work items for this project yet" : "No work items yet"}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3">
            {filtered.map((item) => {
              const isExpanded = expandedId === item.work_item_id;
              const isSelected = selectedIds.has(item.work_item_id);
              const primaryText = primaryWorkItemText(item);
              const secondaryText = secondaryWorkItemText(item, primaryText);
              const totalRelations = relationCount(item);
              const statusLabel = formatStatusLabel(item.status);
              const timeLabel = formatTime(item.updated_at || item.created_at);

              return (
                <div
                  key={item.work_item_id}
                  className={`work-item-card${isExpanded ? " work-item-card--expanded" : ""}${isSelected ? " work-item-card--selected" : ""}`}
                  style={{ minHeight: 0 }}
                >
                  <div className="work-item-card-row" style={{ alignItems: "flex-start" }}>
                    {selectMode && (
                      <button
                        className="sidebar-checkbox-btn"
                        onClick={() => toggleSelection(item.work_item_id)}
                        type="button"
                        aria-label={isSelected ? "Deselect" : "Select"}
                        aria-pressed={isSelected}
                        title={isSelected ? "Deselect" : "Select"}
                      >
                        {isSelected ? <CheckBoxIcon /> : <UncheckedIcon />}
                      </button>
                    )}
                    <button
                      aria-label={`Work item ${primaryText}`}
                      className="work-item-card-header"
                      onClick={() => setSelectedWorkItem(item)}
                      onDoubleClick={() => setSelectedWorkItem(item)}
                      type="button"
                    >
                      <span aria-hidden="true" className="work-item-kind-icon">
                        <WorkItemKindIcon kind={item.kind} />
                      </span>
                      <div className="work-item-card-info" style={{ alignSelf: "stretch" }}>
                        <div className="work-item-card-lead">
                           <span className="work-item-card-title min-w-0 truncate" title={primaryText}>{primaryText}</span>
                           <span className="work-item-card-time shrink-0 tabular-nums">{timeLabel}</span>
                        </div>
                        <span className="work-item-card-meta tabular-nums">
                          <span aria-hidden="true" className="work-item-status-dot" style={{ background: statusDot(item.status) }} />
                          <span>{statusLabel}</span>
                          {totalRelations > 0 ? <span>· {totalRelations} file{totalRelations === 1 ? "" : "s"}</span> : null}
                          {item.tags.length > 0 ? <span>· {item.tags.length} tag{item.tags.length === 1 ? "" : "s"}</span> : null}
                        </span>
                        {secondaryText ? <span className="work-item-card-preview">{secondaryText}</span> : null}
                      </div>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <OverviewOverlay
        onClose={() => setSelectedWorkItem(null)}
        open={selectedWorkItem !== null}
        subtitle={selectedWorkItem ? `${formatKindLabel(selectedWorkItem.kind)} · ${selectedWorkItem.status}` : undefined}
        title={selectedWorkItem?.title || "Work item overview"}
      >
        {selectedWorkItem ? (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,0.95fr)_minmax(280px,0.75fr)]">
            <section className="space-y-4">
              {selectedWorkItem.query_text ? (
                <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                  <div className="mb-2 text-xs font-semibold text-[var(--app-text-dim)]">Query</div>
                  <div className="text-sm leading-6 text-[var(--app-text)]">{sanitizeVisibleText(selectedWorkItem.query_text)}</div>
                </div>
              ) : null}

              {selectedWorkItem.content ? (
                <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                  <div className="mb-2 text-xs font-semibold text-[var(--app-text-dim)]">Content</div>
                  <pre className="max-h-[340px] overflow-auto whitespace-pre-wrap rounded-md border border-[var(--app-border-subtle)] bg-black/20 p-3 text-[12px] leading-6 text-[var(--app-text)]">
                    {sanitizeVisibleText(selectedWorkItem.content)}
                  </pre>
                </div>
              ) : null}

              <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-2 text-xs font-semibold text-[var(--app-text-dim)]">Summary</div>
                <div className="text-sm leading-6 text-[var(--app-text)]">
                  {sanitizeVisibleText(selectedWorkItem.summary) || "No summary is available for this work item."}
                </div>
              </div>
            </section>

            <aside className="space-y-4">
              {selectedWorkItemHelp ? (
                <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                  <div className="mb-3 text-xs font-semibold text-[var(--app-text-dim)]">Help Setup</div>
                  <div className="mb-3 text-xs text-[var(--app-text-dim)]">{selectedWorkItemHelp.source}</div>
                  <div className="space-y-3">
                    <div>
                      <div className="text-[11px] font-semibold text-[var(--app-text-dim)]">Model</div>
                      <div className="mt-1 break-words text-sm text-[var(--app-text)]">{selectedWorkItemHelp.model}</div>
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold text-[var(--app-text-dim)]">Thinking</div>
                      <div className="mt-1 break-words text-sm text-[var(--app-text)]">{selectedWorkItemHelp.thinking}</div>
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold text-[var(--app-text-dim)]">Decision policy</div>
                      <div className="mt-1 break-words text-sm text-[var(--app-text)]">{selectedWorkItemHelp.queryMode}</div>
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold text-[var(--app-text-dim)]">Permitted capabilities</div>
                      <div className="mt-1 break-words text-sm text-[var(--app-text)]">{selectedWorkItemHelp.executionMode}</div>
                    </div>
                  </div>
                </div>
              ) : null}

              <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-3 text-xs font-semibold text-[var(--app-text-dim)]">Details</div>
                <div className="space-y-3">
                  {selectedWorkItemDetails.map((detail) => (
                    <div key={detail.label}>
                      <div className="text-[11px] font-semibold text-[var(--app-text-dim)]">{detail.label}</div>
                      <div className="mt-1 break-words text-sm text-[var(--app-text)]">{detail.value}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-3 text-xs font-semibold text-[var(--app-text-dim)]">Links</div>
                <div className="space-y-2 text-sm text-[var(--app-text)]">
                  <div>{selectedWorkItem.related_context_files.length} context file(s)</div>
                  <div>{selectedWorkItem.related_files.length} related file(s)</div>
                  <div>{selectedWorkItem.related_tools.length} related tool(s)</div>
                  <div>{selectedWorkItem.related_action_ids?.length ?? 0} action log(s)</div>
                </div>
              </div>

              <div className="rounded-lg border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-3 text-xs font-semibold text-[var(--app-text-dim)]">Tags</div>
                {selectedWorkItem.tags.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {selectedWorkItem.tags.map((tag) => (
                      <span key={tag} className="work-item-tag">
                        {tag}
                      </span>
                    ))}
                  </div>
                ) : (
                  <div className="text-sm text-[var(--app-text-dim)]">No tags attached.</div>
                )}
              </div>
            </aside>
          </div>
        ) : null}
      </OverviewOverlay>

      <ConfirmDialog
        cancelLabel="Keep work items"
        confirmLabel={isDeleting ? "Deleting..." : deleteDialog?.count === 1 ? "Delete work item" : `Delete ${deleteDialog?.count ?? 0} work items`}
        description={
          deleteDialog?.count === 1
            ? "This permanently deletes the selected work item."
            : `This permanently deletes ${deleteDialog?.count ?? 0} selected work items.`
        }
        isPending={isDeleting}
        onCancel={() => setDeleteDialog(null)}
        onConfirm={() => void confirmDelete()}
        open={deleteDialog !== null}
        title={deleteDialog?.count === 1 ? "Delete this work item?" : `Delete ${deleteDialog?.count ?? 0} work items?`}
        tone="danger"
      />
    </div>
  );
}
