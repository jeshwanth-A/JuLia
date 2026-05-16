"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import {
  bindSessionToProject,
  getLastSessionForProject,
  getProjectForSession,
  getSessionIdsForProject,
  PROJECT_SESSION_BINDINGS_EVENT,
  setLastSessionForProject,
  unbindSession,
} from "@/lib/projectSessionBindings";

import { useWorkspaceState } from "../WorkspaceStateContext";

function formatSessionDate(dateStr: string): string {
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

interface CtxMenuState { sessionId: string; x: number; y: number; }

interface DeleteDialogState {
  ids: string[];
  title?: string;
  count: number;
}

const PlusIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);
const TrashIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
  </svg>
);
const CheckBoxIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="9 11 12 14 22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
  </svg>
);
const UncheckedIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
  </svg>
);
const PinIcon = () => (
  <svg viewBox="0 0 24 24" width="11" height="11" fill="currentColor" stroke="none">
    <path d="M12 2l.5 8.5h4.5L15 14l1 7-4-2-4 2 1-7-2-3.5h4.5z" />
  </svg>
);
const RefreshIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="23 4 23 10 17 10" /><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
  </svg>
);

export function SessionsPanel() {
  const {
    state: opencode,
    selectSession,
    createSession,
    deleteSession,
    updateSessionTitle,
    refreshSessions,
  } = useOpenCodeContext();
  const {
    state: { currentProjectId },
  } = useWorkspaceState();

  const [filter, setFilter] = useState("");
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [pinnedSessionIds, setPinnedSessionIds] = useState<Set<string>>(new Set());
  const [contextMenu, setContextMenu] = useState<CtxMenuState | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectMode, setSelectMode] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [deleteDialog, setDeleteDialog] = useState<DeleteDialogState | null>(null);
  const [bindingsVersion, setBindingsVersion] = useState(0);
  const renameInputRef = useRef<HTMLInputElement | null>(null);

  // Persist pinned sessions
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem("julia.sidebar.pinnedSessions");
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        setPinnedSessionIds(new Set(parsed.filter((item): item is string => typeof item === "string")));
      }
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem("julia.sidebar.pinnedSessions", JSON.stringify(Array.from(pinnedSessionIds)));
    } catch { /* ignore */ }
  }, [pinnedSessionIds]);

  useEffect(() => {
    const handleBindingsChanged = () => setBindingsVersion((current) => current + 1);
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
    return () => window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
  }, []);

  useEffect(() => {
    if (!currentProjectId || !opencode.session?.id) {
      return;
    }
    const activeSessionId = opencode.session.id;
    const activeProjectId = getProjectForSession(activeSessionId);
    if (activeProjectId === currentProjectId) {
      const lastSessionId = getLastSessionForProject(currentProjectId);
      if (lastSessionId !== activeSessionId) {
        setLastSessionForProject(currentProjectId, activeSessionId);
      }
      return;
    }
    // Empty projects must stay empty until the user explicitly creates/selects
    // a session or sends the first prompt from that project.
  }, [bindingsVersion, currentProjectId, opencode.session?.id]);

  useLayoutEffect(() => {
    setEditingSessionId(null);
    setEditingTitle("");
    setContextMenu(null);
    setSelectedIds(new Set());
    setSelectMode(false);
    setDeleteDialog(null);
  }, [currentProjectId]);

  useEffect(() => {
    if (!currentProjectId) {
      return;
    }
    const projectSessionIds = getSessionIdsForProject(currentProjectId);
    if (projectSessionIds.length === 0) {
      return;
    }
    if (opencode.session?.id && projectSessionIds.includes(opencode.session.id)) {
      return;
    }
    const preferredSessionId = getLastSessionForProject(currentProjectId) ?? projectSessionIds[0];
    if (!preferredSessionId || !opencode.sessions.some((session) => session.id === preferredSessionId)) {
      return;
    }
    void selectSession(preferredSessionId);
  }, [bindingsVersion, currentProjectId, opencode.session?.id, opencode.sessions, selectSession]);

  // Close context menu
  useEffect(() => {
    const handleClick = () => setContextMenu(null);
    const handleKeyDown = (e: KeyboardEvent) => { if (e.key === "Escape") setContextMenu(null); };
    window.addEventListener("click", handleClick);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("click", handleClick);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  // Auto-focus rename input
  useEffect(() => {
    if (!editingSessionId) return;
    const frame = window.requestAnimationFrame(() => {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [editingSessionId]);

  const sortedSessions = useMemo(() => {
    void bindingsVersion;
    const projectSessionIds = currentProjectId ? new Set(getSessionIdsForProject(currentProjectId)) : null;
    const sessions = projectSessionIds
      ? opencode.sessions.filter((session) => projectSessionIds.has(session.id))
      : [...opencode.sessions];
    sessions.sort((a, b) => {
      const aPinned = pinnedSessionIds.has(a.id) ? 1 : 0;
      const bPinned = pinnedSessionIds.has(b.id) ? 1 : 0;
      if (aPinned !== bPinned) return bPinned - aPinned;
      const dateA = (a as Record<string, unknown>).updatedAt ?? (a as Record<string, unknown>).createdAt ?? "";
      const dateB = (b as Record<string, unknown>).updatedAt ?? (b as Record<string, unknown>).createdAt ?? "";
      return String(dateB).localeCompare(String(dateA));
    });
    if (!filter.trim()) return sessions;
    const term = filter.trim().toLowerCase();
    return sessions.filter(
      (s) => (s.title ?? "").toLowerCase().includes(term) || (s.id ?? "").toLowerCase().includes(term),
    );
  }, [bindingsVersion, currentProjectId, opencode.sessions, filter, pinnedSessionIds]);

  const handleCreate = useCallback(async () => {
    try {
      const created = await createSession();
      if (currentProjectId) {
        bindSessionToProject(currentProjectId, created.id);
        setLastSessionForProject(currentProjectId, created.id);
      }
    } catch { /* ignore */ }
  }, [createSession, currentProjectId]);

  const handleRefresh = useCallback(async () => {
    if (isRefreshing) return;
    setIsRefreshing(true);
    try {
      await refreshSessions();
    } catch {
      // Keep the sidebar usable when the runtime is temporarily unavailable.
    } finally {
      setIsRefreshing(false);
    }
  }, [isRefreshing, refreshSessions]);

  const handleSelect = useCallback(async (sessionId: string) => {
    if (sessionId === opencode.session?.id) return;
    try {
      await selectSession(sessionId);
      if (currentProjectId) {
        bindSessionToProject(currentProjectId, sessionId);
        setLastSessionForProject(currentProjectId, sessionId);
      }
    } catch { /* ignore */ }
  }, [currentProjectId, opencode.session?.id, selectSession]);

  const commitRename = useCallback(async () => {
    if (!editingSessionId) return;
    const next = editingTitle.trim();
    const current = opencode.sessions.find((s) => s.id === editingSessionId)?.title ?? "";
    setEditingSessionId(null);
    if (!next || next === current) return;
    try { await updateSessionTitle(editingSessionId, next); } catch { /* ignore */ }
  }, [editingSessionId, editingTitle, opencode.sessions, updateSessionTitle]);

  const beginRename = useCallback((sessionId: string, title: string) => {
    setContextMenu(null);
    setEditingSessionId(sessionId);
    setEditingTitle(title);
  }, []);

  const togglePin = useCallback((sessionId: string) => {
    setPinnedSessionIds((cur) => {
      const next = new Set(cur);
      if (next.has(sessionId)) next.delete(sessionId); else next.add(sessionId);
      return next;
    });
  }, []);

  const toggleSelection = useCallback((sessionId: string) => {
    setSelectedIds((cur) => {
      const next = new Set(cur);
      if (next.has(sessionId)) next.delete(sessionId); else next.add(sessionId);
      return next;
    });
  }, []);

  const handleSelectAll = useCallback(() => {
    if (selectedIds.size === sortedSessions.length && sortedSessions.length > 0) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(sortedSessions.map((s) => s.id)));
    }
  }, [selectedIds.size, sortedSessions]);

  const handleDeleteSelected = useCallback(async () => {
    if (selectedIds.size === 0 || isDeleting) return;
    setContextMenu(null);
    setDeleteDialog({ ids: Array.from(selectedIds), count: selectedIds.size });
  }, [selectedIds, isDeleting]);

  const confirmDeleteSessions = useCallback(async () => {
    if (!deleteDialog || deleteDialog.ids.length === 0 || isDeleting) return;
    setIsDeleting(true);
    try {
      for (const id of deleteDialog.ids) {
        try {
          await deleteSession(id);
          unbindSession(id);
        } catch { /* ignore individual */ }
      }
    } finally {
      setDeleteDialog(null);
      setSelectedIds(new Set());
      setSelectMode(false);
      setIsDeleting(false);
    }
  }, [deleteDialog, isDeleting, deleteSession]);

  const handleDeleteSingle = useCallback((sessionId: string, title: string) => {
    setContextMenu(null);
    setDeleteDialog({ ids: [sessionId], title: title || "Untitled session", count: 1 });
  }, []);

  const handleOpenContextMenu = useCallback((event: ReactMouseEvent<HTMLButtonElement>, sessionId: string) => {
    event.preventDefault();
    setContextMenu({ sessionId, x: event.clientX, y: event.clientY });
  }, []);

  const allSelected = sortedSessions.length > 0 && selectedIds.size === sortedSessions.length;

  return (
    <div className="sidebar-panel">
      {/* Header */}
      <div className="sidebar-panel-header">
        <h3 className="sidebar-panel-title">Sessions</h3>
        <div className="sidebar-header-actions">
          <button
            className={`sidebar-icon-btn${selectMode ? " sidebar-icon-btn--active" : ""}`}
            onClick={() => { setSelectMode(!selectMode); if (selectMode) setSelectedIds(new Set()); }}
            title={selectMode ? "Cancel selection" : "Select sessions"}
            type="button"
          >
            <CheckBoxIcon />
          </button>
          <button
            className="sidebar-icon-btn"
            onClick={() => void handleCreate()}
            title="New session"
            type="button"
          >
            <PlusIcon />
          </button>
          <button
            aria-label="Refresh sessions"
            className="sidebar-icon-btn"
            disabled={isRefreshing}
            onClick={() => void handleRefresh()}
            title="Refresh sessions"
            type="button"
          >
            <RefreshIcon />
          </button>
        </div>
      </div>

      {/* Bulk action bar */}
      {selectMode && (
        <div className="sidebar-bulk-bar">
          <button
            className="sidebar-bulk-btn"
            onClick={handleSelectAll}
            type="button"
          >
            {allSelected ? "Deselect all" : "Select all"}
          </button>
            <button
              className="sidebar-bulk-btn sidebar-bulk-btn--danger"
              onClick={() => void handleDeleteSelected()}
              disabled={selectedIds.size === 0 || isDeleting}
              type="button"
            >
              <TrashIcon />
              {isDeleting ? "Deleting..." : `Delete ${selectedIds.size > 0 ? `(${selectedIds.size})` : ""}`}
            </button>
        </div>
      )}

      {/* Filter */}
      <div className="sidebar-filter">
        <input
          className="sidebar-filter-input"
          placeholder="Search sessions…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          type="text"
        />
      </div>

      {/* List */}
      <div className="sidebar-list">
        {sortedSessions.length === 0 ? (
          <div className="sidebar-empty sidebar-empty--actionable">
            <span className="sidebar-empty__title">
              {filter ? "No matching sessions" : currentProjectId ? "No sessions for this project yet" : "No sessions yet"}
            </span>
            <p className="sidebar-empty__copy">
              {filter
                ? "Clear the search to see older project sessions."
                : currentProjectId
                  ? "Start one when you want a fresh transcript tied to this project."
                  : "Start one from a project to keep transcripts and follow-ups together."}
            </p>
            <button
              className="sidebar-empty__action"
              onClick={filter ? () => setFilter("") : () => void handleCreate()}
              type="button"
            >
              {filter ? "Clear search" : (
                <>
                  <PlusIcon />
                  {currentProjectId ? "Start project session" : "Start session"}
                </>
              )}
            </button>
          </div>
        ) : (
          sortedSessions.map((session) => {
            const isActive = session.id === opencode.session?.id;
            const isSelected = selectedIds.has(session.id);
            const isPinned = pinnedSessionIds.has(session.id);
            const raw = (session as Record<string, unknown>).updatedAt ?? (session as Record<string, unknown>).createdAt;
            const dateStr = typeof raw === "string" ? raw : "";
            const sessionTitle = session.title || "Untitled session";

            return (
              <div
                key={session.id}
                className={`sidebar-list-item${isActive && !selectMode ? " sidebar-list-item--active" : ""}${isSelected ? " sidebar-list-item--selected" : ""}`}
              >
                {selectMode && (
                  <button
                    className="sidebar-checkbox-btn"
                    onClick={() => toggleSelection(session.id)}
                    type="button"
                    aria-label={isSelected ? "Deselect" : "Select"}
                  >
                    {isSelected ? <CheckBoxIcon /> : <UncheckedIcon />}
                  </button>
                )}
                <button
                  className="sidebar-list-item-btn"
                  aria-label={`Session ${sessionTitle}`}
                  aria-current={isActive && !selectMode ? "true" : undefined}
                  onClick={() => {
                    if (selectMode) { toggleSelection(session.id); }
                    else { void handleSelect(session.id); }
                  }}
                  onDoubleClick={() => { if (!selectMode) beginRename(session.id, session.title || ""); }}
                  onContextMenu={(e) => handleOpenContextMenu(e, session.id)}
                  title={selectMode ? "Click to select" : "Double-click to rename"}
                  type="button"
                >
                  <div className="sidebar-list-item-main">
                    {editingSessionId === session.id ? (
                      <input
                        ref={renameInputRef}
                        className="sidebar-rename-input"
                        value={editingTitle}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onClick={(e) => e.stopPropagation()}
                        onBlur={() => void commitRename()}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") { e.preventDefault(); void commitRename(); }
                          else if (e.key === "Escape") { e.preventDefault(); setEditingSessionId(null); }
                        }}
                      />
                    ) : (
                      <span className="sidebar-list-item-title">
                        {isPinned && <span className="sidebar-list-item-pin" aria-hidden="true"><PinIcon /></span>}
                        <span className="sidebar-list-item-title-text">{sessionTitle}</span>
                        {isActive ? <span className="sidebar-list-item-current-badge">Current</span> : null}
                      </span>
                    )}
                    {dateStr && <span className="sidebar-list-item-meta">{formatSessionDate(dateStr)}</span>}
                  </div>
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Context Menu */}
      {contextMenu && (() => {
        const session = opencode.sessions.find((s) => s.id === contextMenu.sessionId);
        if (!session) return null;
        return (
          <div
            className="context-menu"
            style={{ left: contextMenu.x, top: contextMenu.y }}
            onClick={(e) => e.stopPropagation()}
          >
            <button className="context-menu-item" onClick={() => beginRename(session.id, session.title || "")} type="button">
              Rename
            </button>
            <button
              aria-label={pinnedSessionIds.has(session.id) ? "Unpin session" : "Pin session"}
              className="context-menu-item"
              onClick={() => { togglePin(session.id); setContextMenu(null); }}
              type="button"
            >
              {pinnedSessionIds.has(session.id) ? "Unpin" : "Pin to top"}
            </button>
            <button
              aria-label="Delete session"
              className="context-menu-item context-menu-item--danger"
              onClick={() => handleDeleteSingle(session.id, session.title || "")}
              type="button"
            >
              Delete
            </button>
          </div>
        );
      })()}
      <ConfirmDialog
        cancelLabel="Keep session"
        confirmLabel={isDeleting ? "Deleting..." : deleteDialog?.count === 1 ? "Delete session" : `Delete ${deleteDialog?.count ?? 0} sessions`}
        description={deleteDialog?.count === 1
          ? `This permanently deletes \"${deleteDialog.title || "Untitled session"}\" and cannot be undone.`
          : `This permanently deletes ${deleteDialog?.count ?? 0} selected sessions and cannot be undone.`}
        isPending={isDeleting}
        onCancel={() => setDeleteDialog(null)}
        onConfirm={() => void confirmDeleteSessions()}
        open={deleteDialog !== null}
        title={deleteDialog?.count === 1 ? "Delete this session?" : `Delete ${deleteDialog?.count ?? 0} sessions?`}
        tone="danger"
      />
    </div>
  );
}
