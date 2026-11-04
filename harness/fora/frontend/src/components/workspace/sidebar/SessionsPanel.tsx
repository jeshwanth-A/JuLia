"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type DragEvent as ReactDragEvent, type MouseEvent as ReactMouseEvent } from "react";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import {
  assignSessionToFocus,
  createFocus,
  deleteFocus,
  listFocuses,
  setFocusAutoUpdate,
  unassignSessionFromFocus,
  updateFocus,
  type FocusRecord,
} from "@/lib/api";
import {
  bindSessionToProject,
  getLastSessionForProject,
  getProjectForSession,
  getSessionIdsForProject,
  PROJECT_SESSION_BINDINGS_EVENT,
  setLastSessionForProject,
  unbindSession,
} from "@/lib/projectSessionBindings";
import { toast } from "@/lib/toast";
import { compareSessionsByUpdated, sessionUpdatedTime } from "@/lib/sessionOrder";
import { getErrorMessage } from "@/lib/utils";

import { useWorkspaceState } from "../WorkspaceStateContext";
import {
  dropPlacementFromPoint,
  hasSessionDrag,
  readSessionDrag,
  writeSessionDrag,
} from "./sessionDrag";

const COLLAPSED_FOCUSES_KEY = "julia.sidebar.collapsedFocuses.v1";
const UNGROUPED_DROP = "__ungrouped__";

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
const ChevronIcon = ({ open }: { open: boolean }) => (
  <svg
    viewBox="0 0 24 24"
    width="12"
    height="12"
    fill="none"
    stroke="currentColor"
    strokeWidth="2.2"
    strokeLinecap="round"
    strokeLinejoin="round"
    style={{ transform: open ? "rotate(90deg)" : "rotate(0deg)", transition: "transform 120ms ease" }}
  >
    <polyline points="9 18 15 12 9 6" />
  </svg>
);
const GearIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9c.3.6.9 1 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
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
  const renameHandledRef = useRef(false);
  const activeProjectIdRef = useRef(currentProjectId);
  const isRefreshingRef = useRef(false);
  const [loadedCollapsedFocusProjectId, setLoadedCollapsedFocusProjectId] = useState<string | null>(null);

  const [focuses, setFocuses] = useState<FocusRecord[]>([]);
  const [creatingFocus, setCreatingFocus] = useState(false);
  const [newFocusName, setNewFocusName] = useState("");
  const [savingFocus, setSavingFocus] = useState(false);
  const [settingsFocusId, setSettingsFocusId] = useState<string | null>(null);
  const [settingsName, setSettingsName] = useState("");
  const [settingsInstructions, setSettingsInstructions] = useState("");
  const [collapsedFocusIds, setCollapsedFocusIds] = useState<Set<string>>(new Set());
  const [moveMenuOpen, setMoveMenuOpen] = useState(false);
  const [draggingSessionId, setDraggingSessionId] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<{ key: string; placement?: "before" | "after" } | null>(null);
  const didDragRef = useRef(false);
  const draggingSessionIdRef = useRef<string | null>(null);
  const newFocusInputRef = useRef<HTMLInputElement | null>(null);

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
    if (!currentProjectId) {
      setCollapsedFocusIds(new Set());
      setLoadedCollapsedFocusProjectId(null);
      return;
    }
    try {
      const raw = window.localStorage.getItem(COLLAPSED_FOCUSES_KEY);
      const parsed = raw ? JSON.parse(raw) as Record<string, string[]> : {};
      const ids = Array.isArray(parsed[currentProjectId]) ? parsed[currentProjectId] : [];
      setCollapsedFocusIds(new Set(ids.filter((item): item is string => typeof item === "string")));
    } catch {
      setCollapsedFocusIds(new Set());
    } finally {
      setLoadedCollapsedFocusProjectId(currentProjectId);
    }
  }, [currentProjectId]);

  useEffect(() => {
    if (!currentProjectId || loadedCollapsedFocusProjectId !== currentProjectId) return;
    try {
      const raw = window.localStorage.getItem(COLLAPSED_FOCUSES_KEY);
      const parsed = raw ? JSON.parse(raw) as Record<string, string[]> : {};
      parsed[currentProjectId] = Array.from(collapsedFocusIds);
      window.localStorage.setItem(COLLAPSED_FOCUSES_KEY, JSON.stringify(parsed));
    } catch { /* ignore */ }
  }, [collapsedFocusIds, currentProjectId, loadedCollapsedFocusProjectId]);

  useLayoutEffect(() => {
    activeProjectIdRef.current = currentProjectId;
  }, [currentProjectId]);

  useEffect(() => {
    const handleBindingsChanged = () => setBindingsVersion((current) => current + 1);
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
    return () => window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
  }, []);

  const reloadFocuses = useCallback(async () => {
    if (!currentProjectId) {
      setFocuses([]);
      return;
    }
    try {
      const payload = await listFocuses(currentProjectId);
      if (activeProjectIdRef.current !== currentProjectId) return;
      setFocuses(payload.focuses ?? []);
    } catch {
      if (activeProjectIdRef.current !== currentProjectId) return;
      setFocuses([]);
    }
  }, [currentProjectId]);

  useEffect(() => {
    void reloadFocuses();
  }, [reloadFocuses]);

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
  }, [bindingsVersion, currentProjectId, opencode.session?.id]);

  useLayoutEffect(() => {
    setEditingSessionId(null);
    setEditingTitle("");
    setContextMenu(null);
    setSelectedIds(new Set());
    setSelectMode(false);
    setDeleteDialog(null);
    setCreatingFocus(false);
    setNewFocusName("");
    setSettingsFocusId(null);
    setMoveMenuOpen(false);
    setDraggingSessionId(null);
    setDropTarget(null);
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

  useEffect(() => {
    const handleClick = () => {
      setContextMenu(null);
      setMoveMenuOpen(false);
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setContextMenu(null);
        setMoveMenuOpen(false);
        setCreatingFocus(false);
      }
    };
    window.addEventListener("click", handleClick);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("click", handleClick);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  useEffect(() => {
    if (!editingSessionId) return;
    const frame = window.requestAnimationFrame(() => {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [editingSessionId]);

  useEffect(() => {
    if (!creatingFocus) return;
    const frame = window.requestAnimationFrame(() => {
      newFocusInputRef.current?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [creatingFocus]);

  const sortedSessions = useMemo(() => {
    void bindingsVersion;
    const projectSessionIds = currentProjectId ? new Set(getSessionIdsForProject(currentProjectId)) : null;
    const sessions = projectSessionIds
      ? opencode.sessions.filter((session) => projectSessionIds.has(session.id))
      : [...opencode.sessions];
    sessions.sort(compareSessionsByUpdated);
    if (!filter.trim()) return sessions;
    const term = filter.trim().toLowerCase();
    return sessions.filter(
      (s) => (s.title ?? "").toLowerCase().includes(term) || (s.id ?? "").toLowerCase().includes(term),
    );
  }, [bindingsVersion, currentProjectId, filter, opencode.sessions]);

  const sessionFocusId = useMemo(() => {
    const map = new Map<string, string>();
    for (const focus of focuses) {
      for (const sessionId of focus.session_ids ?? []) {
        if (sessionId && !map.has(sessionId)) {
          map.set(sessionId, focus.id);
        }
      }
    }
    return map;
  }, [focuses]);

  const groupedSessions = useMemo(() => {
    const groups = focuses.map((focus) => ({
      focus,
      sessions: sortedSessions.filter((session) => sessionFocusId.get(session.id) === focus.id),
    }));
    const ungrouped = sortedSessions.filter((session) => !sessionFocusId.has(session.id));
    return { groups, ungrouped };
  }, [focuses, sessionFocusId, sortedSessions]);

  const handleCreate = useCallback(async (focusId?: string | null) => {
    try {
      const created = await createSession();
      if (currentProjectId) {
        bindSessionToProject(currentProjectId, created.id);
        setLastSessionForProject(currentProjectId, created.id);
        if (focusId) {
          try {
            const assigned = await assignSessionToFocus(currentProjectId, focusId, created.id);
            if (assigned.focus) {
              setFocuses((current) =>
                current.map((item) => (item.id === assigned.focus?.id ? assigned.focus : {
                  ...item,
                  session_ids: (item.session_ids ?? []).filter((id) => id !== created.id),
                })),
              );
            } else {
              await reloadFocuses();
            }
          } catch (cause) {
            toast.error(getErrorMessage(cause, "Session created, but it was not added to the focus."));
          }
        }
      }
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not create session."));
    }
  }, [createSession, currentProjectId, reloadFocuses]);

  const handleRefresh = useCallback(async () => {
    if (isRefreshingRef.current) return;
    isRefreshingRef.current = true;
    setIsRefreshing(true);
    try {
      await refreshSessions();
      await reloadFocuses();
    } catch {
      // Keep the sidebar usable when the runtime is temporarily unavailable.
    } finally {
      isRefreshingRef.current = false;
      setIsRefreshing(false);
    }
  }, [refreshSessions, reloadFocuses]);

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
    if (renameHandledRef.current || !editingSessionId) return;
    renameHandledRef.current = true;
    const next = editingTitle.trim();
    const current = opencode.sessions.find((s) => s.id === editingSessionId)?.title ?? "";
    setEditingSessionId(null);
    if (!next || next === current) return;
    try { await updateSessionTitle(editingSessionId, next); } catch { /* ignore */ }
  }, [editingSessionId, editingTitle, opencode.sessions, updateSessionTitle]);

  const beginRename = useCallback((sessionId: string, title: string) => {
    setContextMenu(null);
    renameHandledRef.current = false;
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
    const visibleIds = new Set(sortedSessions.map((session) => session.id));
    const ids = Array.from(selectedIds).filter((id) => visibleIds.has(id));
    if (ids.length === 0) return;
    setDeleteDialog({ ids, count: ids.length });
  }, [selectedIds, isDeleting, sortedSessions]);

  const confirmDeleteSessions = useCallback(async () => {
    if (!deleteDialog || deleteDialog.ids.length === 0 || isDeleting) return;
    setIsDeleting(true);
    const failedIds: string[] = [];
    let firstFailure: unknown;
    try {
      for (const id of deleteDialog.ids) {
        try {
          await deleteSession(id);
          unbindSession(id);
        } catch (cause) {
          failedIds.push(id);
          firstFailure ??= cause;
        }
      }
      if (failedIds.length !== deleteDialog.ids.length) {
        const deletedIds = new Set(deleteDialog.ids.filter((id) => !failedIds.includes(id)));
        setPinnedSessionIds((current) => {
          const next = new Set(current);
          deletedIds.forEach((id) => next.delete(id));
          return next;
        });
      }
      await reloadFocuses();
      if (failedIds.length > 0) {
        toast.error(`${failedIds.length} session${failedIds.length === 1 ? "" : "s"} could not be deleted. ${getErrorMessage(firstFailure, "Please try again.")}`);
        setDeleteDialog({ ...deleteDialog, ids: failedIds, count: failedIds.length });
        setSelectedIds(new Set(failedIds));
      } else {
        setDeleteDialog(null);
        setSelectedIds(new Set());
        setSelectMode(false);
      }
    } finally {
      setIsDeleting(false);
    }
  }, [deleteDialog, isDeleting, deleteSession, reloadFocuses]);

  const handleDeleteSingle = useCallback((sessionId: string, title: string) => {
    setContextMenu(null);
    setDeleteDialog({ ids: [sessionId], title: title || "Untitled session", count: 1 });
  }, []);

  const handleOpenContextMenu = useCallback((event: ReactMouseEvent<HTMLElement>, sessionId: string) => {
    event.preventDefault();
    setMoveMenuOpen(false);
    setContextMenu({ sessionId, x: event.clientX, y: event.clientY });
  }, []);

  const handleCreateFocus = useCallback(async (name?: string, sessionId?: string) => {
    if (!currentProjectId) return;
    const trimmed = (name ?? newFocusName).trim();
    if (!trimmed) {
      toast.error("Give the focus a name first.");
      return;
    }
    setSavingFocus(true);
    try {
      const payload = await createFocus(currentProjectId, { name: trimmed });
      let nextFocus = payload.focus;
      setFocuses((current) => [payload.focus, ...current.filter((item) => item.id !== payload.focus.id)]);
      setCreatingFocus(false);
      setNewFocusName("");
      if (sessionId) {
        try {
          const assigned = await assignSessionToFocus(currentProjectId, nextFocus.id, sessionId);
          if (assigned.focus) {
            nextFocus = assigned.focus;
          } else {
            await reloadFocuses();
            return;
          }
        } catch (cause) {
          await reloadFocuses();
          toast.error(getErrorMessage(cause, "Focus created, but the session was not added."));
          return;
        }
      }
      setFocuses((current) => current.map((item) => item.id === nextFocus.id ? nextFocus : ({
          ...item,
          session_ids: sessionId
            ? (item.session_ids ?? []).filter((id) => id !== sessionId)
            : item.session_ids,
        })));
      toast.success(`Focus "${nextFocus.name}" created.`);
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not create focus."));
    } finally {
      setSavingFocus(false);
    }
  }, [currentProjectId, newFocusName, reloadFocuses]);

  const handleAssignSession = useCallback(async (sessionId: string, focusId: string | null) => {
    if (!currentProjectId) return;
    const currentFocusId = sessionFocusId.get(sessionId) ?? null;
    if (currentFocusId === focusId) return;
    setContextMenu(null);
    setMoveMenuOpen(false);
    try {
      if (focusId) {
        const assigned = await assignSessionToFocus(currentProjectId, focusId, sessionId);
        if (assigned.focus) {
          setFocuses((current) =>
            current.map((item) => item.id === assigned.focus?.id
              ? assigned.focus!
              : { ...item, session_ids: (item.session_ids ?? []).filter((id) => id !== sessionId) }),
          );
        } else {
          await reloadFocuses();
        }
      } else if (currentFocusId) {
        await unassignSessionFromFocus(currentProjectId, currentFocusId, sessionId);
        setFocuses((current) =>
          current.map((item) =>
            item.id === currentFocusId
              ? { ...item, session_ids: (item.session_ids ?? []).filter((id) => id !== sessionId) }
              : item,
          ),
        );
      }
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not move session."));
      await reloadFocuses();
    }
  }, [currentProjectId, reloadFocuses, sessionFocusId]);

  const canDragSessions = Boolean(currentProjectId) && !selectMode && !filter.trim() && !editingSessionId;

  const handleSessionDragStart = useCallback((sessionId: string, title: string, event: ReactDragEvent<HTMLElement>) => {
    if (!canDragSessions) {
      event.preventDefault();
      return;
    }
    didDragRef.current = true;
    draggingSessionIdRef.current = sessionId;
    writeSessionDrag(event.dataTransfer, { sessionId, title });
    event.dataTransfer.effectAllowed = "move";
    setDraggingSessionId(sessionId);
    setContextMenu(null);
  }, [canDragSessions]);

  const handleSessionDragEnd = useCallback(() => {
    draggingSessionIdRef.current = null;
    setDraggingSessionId(null);
    setDropTarget(null);
    window.setTimeout(() => {
      didDragRef.current = false;
    }, 0);
  }, []);

  const handleDragOverTarget = useCallback((
    event: ReactDragEvent<HTMLElement>,
    key: string,
    placement?: "before" | "after",
  ) => {
    if (!draggingSessionIdRef.current && !hasSessionDrag(event.dataTransfer)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = "move";
    setDropTarget((current) => (
      current?.key === key && current.placement === placement ? current : { key, placement }
    ));
    if (key.startsWith("focus:") && collapsedFocusIds.has(key.slice("focus:".length))) {
      setCollapsedFocusIds((current) => {
        const next = new Set(current);
        next.delete(key.slice("focus:".length));
        return next;
      });
    }
  }, [collapsedFocusIds]);

  const handleDropSession = useCallback(async (
    event: ReactDragEvent<HTMLElement>,
    target: { focusId: string | null } | { sessionId: string },
  ) => {
    event.preventDefault();
    event.stopPropagation();
    const payload = readSessionDrag(event.dataTransfer);
    const sessionId = payload?.sessionId ?? draggingSessionIdRef.current ?? draggingSessionId;
    draggingSessionIdRef.current = null;
    setDraggingSessionId(null);
    setDropTarget(null);
    if (!sessionId || !currentProjectId) {
      return;
    }

    let nextFocusId: string | null;

    if ("sessionId" in target) {
      if (target.sessionId === sessionId) {
        return;
      }
      nextFocusId = sessionFocusId.get(target.sessionId) ?? null;
    } else {
      nextFocusId = target.focusId;
    }

    const currentFocusId = sessionFocusId.get(sessionId) ?? null;
    if (currentFocusId !== nextFocusId) {
      await handleAssignSession(sessionId, nextFocusId);
    }

    // Dragging changes focus membership, never the last-updated ordering.
  }, [currentProjectId, draggingSessionId, handleAssignSession, sessionFocusId]);

  const openFocusSettings = useCallback((focus: FocusRecord) => {
    setSettingsFocusId(focus.id);
    setSettingsName(focus.name);
    setSettingsInstructions(focus.instructions);
  }, []);

  const handleSaveFocusSettings = useCallback(async () => {
    if (!currentProjectId || !settingsFocusId) return;
    const name = settingsName.trim();
    if (!name) {
      toast.error("Focus needs a name.");
      return;
    }
    setSavingFocus(true);
    try {
      const payload = await updateFocus(currentProjectId, settingsFocusId, {
        name,
        instructions: settingsInstructions,
      });
      setFocuses((current) => current.map((item) => (item.id === payload.focus.id ? payload.focus : item)));
      setSettingsFocusId(null);
      toast.success("Focus updated.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not update focus."));
    } finally {
      setSavingFocus(false);
    }
  }, [currentProjectId, settingsFocusId, settingsInstructions, settingsName]);

  const handleToggleAutoUpdate = useCallback(async (focus: FocusRecord, enabled: boolean) => {
    if (!currentProjectId) return;
    try {
      await setFocusAutoUpdate(currentProjectId, enabled, focus.id);
      setFocuses((current) =>
        current.map((item) => (item.id === focus.id ? { ...item, auto_update_instructions: enabled } : item)),
      );
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not update auto-update."));
    }
  }, [currentProjectId]);

  const handleDeleteFocus = useCallback(async (focus: FocusRecord) => {
    if (!currentProjectId) return;
    if (!window.confirm(`Delete focus "${focus.name}"? Sessions stay; they just become ungrouped.`)) {
      return;
    }
    try {
      await deleteFocus(currentProjectId, focus.id);
      setFocuses((current) => current.filter((item) => item.id !== focus.id));
      if (settingsFocusId === focus.id) {
        setSettingsFocusId(null);
      }
      toast.success(`Focus "${focus.name}" deleted.`);
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not delete focus."));
    }
  }, [currentProjectId, settingsFocusId]);

  const toggleCollapsed = useCallback((focusId: string) => {
    setCollapsedFocusIds((current) => {
      const next = new Set(current);
      if (next.has(focusId)) next.delete(focusId); else next.add(focusId);
      return next;
    });
  }, []);

  const allSelected = sortedSessions.length > 0 && selectedIds.size === sortedSessions.length;
  const hasGroups = groupedSessions.groups.length > 0;
  const filterActive = Boolean(filter.trim());
  const showEmptyState = sortedSessions.length === 0 && (!hasGroups || filterActive);
  // The provider clears its list while it loads the project's runtime scope and
  // flips `connected` once sessions are listed; say so instead of "No sessions".
  const sessionsLoading = showEmptyState && !filterActive && opencode.connected === false && !opencode.error;

  const renderSessionRow = (session: (typeof sortedSessions)[number]) => {
    const isActive = session.id === opencode.session?.id;
    const isSelected = selectedIds.has(session.id);
    const isPinned = pinnedSessionIds.has(session.id);
    const timestamp = sessionUpdatedTime(session);
    const dateStr = timestamp ? new Date(timestamp).toISOString() : "";
    const sessionTitle = session.title || "Untitled session";
    const isDragging = draggingSessionId === session.id;
    const isDropTarget = dropTarget?.key === `session:${session.id}`;
    const rowDraggable = canDragSessions && editingSessionId !== session.id;

    return (
      <div
        key={session.id}
        className={`sidebar-list-item${isActive && !selectMode ? " sidebar-list-item--active" : ""}${isSelected ? " sidebar-list-item--selected" : ""}${isDragging ? " sidebar-list-item--dragging" : ""}${isDropTarget && dropTarget?.placement === "before" ? " sidebar-list-item--drop-before" : ""}${isDropTarget && dropTarget?.placement === "after" ? " sidebar-list-item--drop-after" : ""}`}
        draggable={rowDraggable}
        onDragEnd={handleSessionDragEnd}
        onDragOver={(event) => {
          if (!rowDraggable || draggingSessionId === session.id) {
            return;
          }
          event.stopPropagation();
          handleDragOverTarget(event, `session:${session.id}`, dropPlacementFromPoint(event.clientY, event.currentTarget));
        }}
        onDragStart={(event) => handleSessionDragStart(session.id, sessionTitle, event)}
        onDrop={(event) => {
          void handleDropSession(event, { sessionId: session.id });
        }}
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
        <div
          className="sidebar-list-item-btn"
          aria-label={`Session ${sessionTitle}`}
          aria-current={isActive && !selectMode ? "true" : undefined}
          draggable={rowDraggable}
          onClick={() => {
            if (didDragRef.current) {
              didDragRef.current = false;
              return;
            }
            if (selectMode) { toggleSelection(session.id); }
            else { void handleSelect(session.id); }
          }}
        onContextMenu={(e) => handleOpenContextMenu(e, session.id)}
          onDoubleClick={() => { if (!selectMode && editingSessionId !== session.id) beginRename(session.id, session.title || ""); }}
          onDragEnd={handleSessionDragEnd}
          onDragStart={(event) => {
            event.stopPropagation();
            handleSessionDragStart(session.id, sessionTitle, event);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              if (selectMode) toggleSelection(session.id);
              else void handleSelect(session.id);
            }
          }}
          role="button"
          tabIndex={0}
          title={selectMode ? "Click to select" : rowDraggable ? "Drag to a focus or project. Double-click to rename." : "Double-click to rename"}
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
                  e.stopPropagation();
                  if (e.key === "Enter") { e.preventDefault(); void commitRename(); }
                  else if (e.key === "Escape") { e.preventDefault(); renameHandledRef.current = true; setEditingSessionId(null); }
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
        </div>
      </div>
    );
  };

  return (
      <div
        className="sidebar-panel"
        onDragLeave={(event) => {
          const relatedTarget = event.relatedTarget;
          if (!(relatedTarget instanceof Node) || !event.currentTarget.contains(relatedTarget)) {
            setDropTarget(null);
          }
        }}
      >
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

      <div className="sidebar-filter">
        <input
          className="sidebar-filter-input"
          placeholder="Search sessions…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          type="text"
        />
      </div>

      {currentProjectId ? (
        <div className="session-focus-toolbar">
          {creatingFocus ? (
            <div className="session-focus-create" onClick={(event) => event.stopPropagation()}>
              <input
                ref={newFocusInputRef}
                className="sidebar-rename-input"
                onChange={(event) => setNewFocusName(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    void handleCreateFocus();
                  }
                }}
                placeholder="Focus name"
                value={newFocusName}
              />
              <button
                className="sidebar-icon-btn"
                disabled={savingFocus || !newFocusName.trim()}
                onClick={() => void handleCreateFocus()}
                type="button"
              >
                Add
              </button>
            </div>
          ) : (
            <button
              className="session-focus-add"
              onClick={(event) => {
                event.stopPropagation();
                setCreatingFocus(true);
              }}
              type="button"
            >
              <PlusIcon />
              New focus
            </button>
          )}
        </div>
      ) : null}

      <div className="sidebar-list">
        {sessionsLoading ? (
          <div aria-live="polite" className="sidebar-empty" role="status">
            <p className="sidebar-empty__copy">Loading sessions…</p>
          </div>
        ) : showEmptyState ? (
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
        ) : !hasGroups ? (
          sortedSessions.map(renderSessionRow)
        ) : (
          <>
            {groupedSessions.groups.map(({ focus, sessions }) => {
              const open = !collapsedFocusIds.has(focus.id);
              const settingsOpen = settingsFocusId === focus.id;
              return (
                <div
                  className={`session-focus-group${dropTarget?.key === `focus:${focus.id}` ? " session-focus-group--drop" : ""}`}
                  data-session-focus-drop={focus.id}
                  key={focus.id}
                  onDragEnter={(event) => handleDragOverTarget(event, `focus:${focus.id}`)}
                  onDragOver={(event) => handleDragOverTarget(event, `focus:${focus.id}`)}
                  onDrop={(event) => {
                    void handleDropSession(event, { focusId: focus.id });
                  }}
                >
                  <div
                    className="session-focus-heading"
                    onDragOver={(event) => handleDragOverTarget(event, `focus:${focus.id}`)}
                    onDrop={(event) => {
                      void handleDropSession(event, { focusId: focus.id });
                    }}
                  >
                    <button
                      aria-expanded={open}
                      className="session-focus-heading__toggle"
                      onClick={() => toggleCollapsed(focus.id)}
                      onDragOver={(event) => handleDragOverTarget(event, `focus:${focus.id}`)}
                      type="button"
                    >
                      <ChevronIcon open={open} />
                      <span className="session-focus-heading__name">{focus.name}</span>
                      <span className="session-focus-heading__count">{sessions.length}</span>
                    </button>
                    <div className="session-focus-heading__actions">
                      <button
                        aria-label={`New session in ${focus.name}`}
                        className="sidebar-icon-btn"
                        onClick={() => void handleCreate(focus.id)}
                        title={`New session in ${focus.name}`}
                        type="button"
                      >
                        <PlusIcon />
                      </button>
                      <button
                        aria-label={`Focus settings for ${focus.name}`}
                        className={`sidebar-icon-btn${settingsOpen ? " sidebar-icon-btn--active" : ""}`}
                        onClick={(event) => {
                          event.stopPropagation();
                          if (settingsOpen) {
                            setSettingsFocusId(null);
                          } else {
                            openFocusSettings(focus);
                          }
                        }}
                        title="Focus settings"
                        type="button"
                      >
                        <GearIcon />
                      </button>
                    </div>
                  </div>
                  {settingsOpen ? (
                    <div className="session-focus-settings" onClick={(event) => event.stopPropagation()}>
                      <label className="session-focus-settings__field">
                        <span>Name</span>
                        <input
                          className="sidebar-rename-input"
                          onChange={(event) => setSettingsName(event.target.value)}
                          value={settingsName}
                        />
                      </label>
                      <label className="session-focus-settings__field">
                        <span>Instructions</span>
                        <textarea
                          className="session-focus-settings__textarea"
                          onChange={(event) => setSettingsInstructions(event.target.value)}
                          placeholder="Shared notes for every session under this heading."
                          rows={3}
                          value={settingsInstructions}
                        />
                      </label>
                      <label className="session-focus-settings__toggle">
                        <input
                          checked={focus.auto_update_instructions}
                          onChange={(event) => {
                            void handleToggleAutoUpdate(focus, event.target.checked);
                          }}
                          type="checkbox"
                        />
                        <span>Auto-update instructions</span>
                      </label>
                      <div className="session-focus-settings__actions">
                        <button
                          className="sidebar-bulk-btn"
                          disabled={savingFocus}
                          onClick={() => void handleSaveFocusSettings()}
                          type="button"
                        >
                          Save
                        </button>
                        <button
                          className="sidebar-bulk-btn sidebar-bulk-btn--danger"
                          onClick={() => void handleDeleteFocus(focus)}
                          type="button"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ) : null}
                  {open ? sessions.map(renderSessionRow) : null}
                </div>
              );
            })}
            {groupedSessions.ungrouped.length > 0 || draggingSessionId ? (
              <div
                className={`session-focus-group${dropTarget?.key === `focus:${UNGROUPED_DROP}` ? " session-focus-group--drop" : ""}`}
                data-session-focus-drop={UNGROUPED_DROP}
                onDragEnter={(event) => handleDragOverTarget(event, `focus:${UNGROUPED_DROP}`)}
                onDragOver={(event) => handleDragOverTarget(event, `focus:${UNGROUPED_DROP}`)}
                onDrop={(event) => {
                  void handleDropSession(event, { focusId: null });
                }}
              >
                <div className="session-focus-heading session-focus-heading--loose">
                  <span className="session-focus-heading__name">Ungrouped</span>
                  <span className="session-focus-heading__count">{groupedSessions.ungrouped.length}</span>
                </div>
                {groupedSessions.ungrouped.map(renderSessionRow)}
              </div>
            ) : null}
          </>
        )}
      </div>

      {contextMenu && (() => {
        const session = opencode.sessions.find((s) => s.id === contextMenu.sessionId);
        if (!session) return null;
        const currentFocusId = sessionFocusId.get(session.id) ?? null;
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
              {pinnedSessionIds.has(session.id) ? "Unpin" : "Pin"}
            </button>
            {currentProjectId ? (
              <>
                <button
                  className="context-menu-item"
                  onClick={(event) => {
                    event.stopPropagation();
                    setMoveMenuOpen((current) => !current);
                  }}
                  type="button"
                >
                  Move to focus
                </button>
                {moveMenuOpen ? (
                  <div className="session-focus-submenu">
                    {focuses.map((focus) => (
                      <button
                        className={`context-menu-item${currentFocusId === focus.id ? " context-menu-item--current" : ""}`}
                        key={focus.id}
                        onClick={() => void handleAssignSession(session.id, focus.id)}
                        type="button"
                      >
                        {focus.name}
                      </button>
                    ))}
                    <button
                      className="context-menu-item"
                      onClick={() => {
                        const title = (session.title || "Untitled").trim() || "Untitled";
                        void handleCreateFocus(title, session.id);
                        setContextMenu(null);
                      }}
                      type="button"
                    >
                      New focus from this
                    </button>
                    {currentFocusId ? (
                      <button
                        className="context-menu-item"
                        onClick={() => void handleAssignSession(session.id, null)}
                        type="button"
                      >
                        Remove from focus
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </>
            ) : null}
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
