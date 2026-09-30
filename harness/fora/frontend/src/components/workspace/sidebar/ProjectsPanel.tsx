"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent as ReactDragEvent, type MouseEvent as ReactMouseEvent } from "react";

import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";

import {
  archiveProject,
  createProject,
  deleteProject,
  duplicateProject,
  listFocuses,
  listProjects,
  unassignSessionFromFocus,
  updateProject,
  type ProjectRecord,
} from "@/lib/api";
import {
  bindSessionToProject,
  getLastSessionForProject,
  getProjectForSession,
  getSessionIdsForProject,
  PROJECT_SESSION_BINDINGS_EVENT,
  removeProjectSessionBindings,
  setLastSessionForProject,
} from "@/lib/projectSessionBindings";
import { toast } from "@/lib/toast";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";

import { useWorkspaceState } from "../WorkspaceStateContext";
import { PROJECTS_CHANGED_EVENT } from "../WorkspaceEventContexts";
import { ProjectSettingsDialog } from "./ProjectSettingsDialog";
import { getProjectWorkspacePath, isProjectLocked } from "@/lib/projectLock";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";
import { getRuntimeScopedStorageKey } from "@/lib/forgeRuntimeMode";
import { hasSessionDrag, readSessionDrag } from "./sessionDrag";

const PlusIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);
const LockIcon = () => (
  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="5" y="11" width="14" height="10" rx="2" />
    <path d="M8 11V8a4 4 0 0 1 8 0v3" />
  </svg>
);
const FolderIcon = () => (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 7h5l2 2h11v9H3V7z" />
  </svg>
);
const GearIcon = () => (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.04.04a2 2 0 1 1-2.83 2.83l-.04-.04a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1.03 1.56V21a2 2 0 1 1-4 0v-.07A1.7 1.7 0 0 0 8.97 19.4a1.7 1.7 0 0 0-1.88.34l-.04.04a2 2 0 1 1-2.83-2.83l.04-.04A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.56-1.03H3a2 2 0 1 1 0-4h.07A1.7 1.7 0 0 0 4.6 8.97a1.7 1.7 0 0 0-.34-1.88l-.04-.04a2 2 0 1 1 2.83-2.83l.04.04A1.7 1.7 0 0 0 8.97 4.6 1.7 1.7 0 0 0 10 3.07V3a2 2 0 1 1 4 0v.07a1.7 1.7 0 0 0 1.03 1.53 1.7 1.7 0 0 0 1.88-.34l.04-.04a2 2 0 1 1 2.83 2.83l-.04.04A1.7 1.7 0 0 0 19.4 8.97 1.7 1.7 0 0 0 20.93 10H21a2 2 0 1 1 0 4h-.07A1.7 1.7 0 0 0 19.4 15Z" />
  </svg>
);
const ChevronDownIcon = () => (
  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <polyline points="6 9 12 15 18 9" />
  </svg>
);
const TrashIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
  </svg>
);
const CheckBoxIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <polyline points="9 11 12 14 22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
  </svg>
);
const UncheckedIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
  </svg>
);

function formatTimestamp(value: string): string {
  if (!value.trim()) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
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
}

function formatProjectSessionLabel(count: number): string {
  if (count <= 0) {
    return "No sessions";
  }
  return count === 1 ? "1 session" : `${count} sessions`;
}

interface CtxMenuState { projectId: string; x: number; y: number; }
interface DeleteDialogState {
  ids: string[];
  name?: string;
  count: number;
  mode: "archive" | "delete";
}

function clearPersistedProjectSelection(projectId: string) {
  if (typeof window === "undefined") {
    return;
  }
  const activeKeys = [
    getRuntimeScopedStorageKey("julia-active-project-id"),
    "julia-active-project-id",
  ];
  for (const key of activeKeys) {
    if (window.localStorage.getItem(key) === projectId) {
      window.localStorage.removeItem(key);
    }
  }
  const stateKeys = [
    getRuntimeScopedStorageKey("julia-workspace-state-v1"),
    "julia-workspace-state-v1",
  ];
  for (const stateKey of stateKeys) {
    const rawWorkspaceState = window.localStorage.getItem(stateKey);
    if (!rawWorkspaceState) {
      continue;
    }
    try {
      const parsed = JSON.parse(rawWorkspaceState) as {
        currentProjectId?: string | null;
      } & Record<string, unknown>;
      if (parsed.currentProjectId !== projectId) {
        continue;
      }
      const { currentProjectId: _, ...nextState } = parsed;
      window.localStorage.setItem(stateKey, JSON.stringify(nextState));
    } catch {
      window.localStorage.removeItem(stateKey);
    }
  }
}

export function ProjectsPanel() {
  const searchParams = useSearchParams();
  const handledProjectSettingsQueryRef = useRef<string | null>(null);
  const handledNewProjectQueryRef = useRef(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const renameInputRef = useRef<HTMLInputElement | null>(null);

  const {
    state: { currentProjectId },
    setCurrentProjectId,
    setSidebarTab,
  } = useWorkspaceState();
  const {
    state: opencode,
    selectSession,
  } = useOpenCodeContext();

  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyProjectId, setBusyProjectId] = useState<string | null>(null);
  const [bindingsVersion, setBindingsVersion] = useState(0);

  // Dropdown state
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);

  // Inline rename state
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");

  // Context menu
  const [contextMenu, setContextMenu] = useState<CtxMenuState | null>(null);
  const [deleteDialog, setDeleteDialog] = useState<DeleteDialogState | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectMode, setSelectMode] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState("New Project");
  const [settingsProjectId, setSettingsProjectId] = useState<string | null>(null);
  const [sessionDropProjectId, setSessionDropProjectId] = useState<string | null>(null);

  const notifyProjectsChanged = useCallback(() => {
    if (typeof window === "undefined") {
      return;
    }
    window.dispatchEvent(new CustomEvent(PROJECTS_CHANGED_EVENT));
  }, []);

  const refreshProjects = useCallback(async (signal?: AbortSignal) => {
    try {
      setLoading(true);
      const response = await listProjects(signal);
      setProjects(response.projects ?? []);
      setError(null);
      notifyProjectsChanged();
    } catch (cause) {
      if (cause instanceof Error && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "Failed to load projects.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [notifyProjectsChanged]);

  const runtimeMode = useForgeRuntimeMode();

  useEffect(() => {
    setProjects([]);
    setLoading(true);
    const controller = new AbortController();
    void refreshProjects(controller.signal);
    return () => controller.abort();
  }, [refreshProjects, runtimeMode]);

  useEffect(() => {
    if (loading) {
      return;
    }
    if (projects.length === 0) {
      if (currentProjectId) {
        clearPersistedProjectSelection(currentProjectId);
        setCurrentProjectId(null);
        setSidebarTab("projects");
      }
      return;
    }
    if (currentProjectId && !projects.some((project) => project.id === currentProjectId)) {
      clearPersistedProjectSelection(currentProjectId);
      if (runtimeMode === "dev") {
        setCurrentProjectId(projects[0].id);
      } else {
        setCurrentProjectId(null);
        setSidebarTab("projects");
      }
    }
  }, [currentProjectId, loading, projects, runtimeMode, setCurrentProjectId, setSidebarTab]);

  useEffect(() => {
    if (searchParams?.get("projectSettings") !== "1") {
      return;
    }
    const projectId = searchParams.get("projectId")?.trim();
    if (!projectId || handledProjectSettingsQueryRef.current === projectId) {
      return;
    }
    if (!projects.some((project) => project.id === projectId)) {
      return;
    }
    handledProjectSettingsQueryRef.current = projectId;
    setSettingsProjectId(projectId);
  }, [projects, searchParams]);

  useEffect(() => {
    if (searchParams?.get("new") !== "1" || handledNewProjectQueryRef.current) {
      return;
    }
    handledNewProjectQueryRef.current = true;
    setNewProjectName("New Project");
    setCreateDialogOpen(true);
  }, [searchParams]);

  useEffect(() => {
    const handleBindingsChanged = () => setBindingsVersion((current) => current + 1);
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
    return () => window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
  }, []);

  useEffect(() => {
    setSelectedIds((cur) => {
      const valid = new Set(Array.from(cur).filter((id) => projects.some((p) => p.id === id)));
      return valid.size === cur.size ? cur : valid;
    });
  }, [projects]);

  // Close context menu and dropdown on outside click or escape
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      setContextMenu(null);
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setIsDropdownOpen(false);
        setSelectMode(false);
        setSelectedIds(new Set());
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setContextMenu(null);
        setIsDropdownOpen(false);
        setSelectMode(false);
        setSelectedIds(new Set());
      }
    };
    window.addEventListener("click", handleClick);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("click", handleClick);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  // Auto-focus rename input
  useEffect(() => {
    if (!editingProjectId) return;
    const frame = window.requestAnimationFrame(() => {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [editingProjectId]);

  const visibleProjects = useMemo(() => {
    return [...projects].sort((left, right) => right.updated_at.localeCompare(left.updated_at));
  }, [projects]);

  const selectableProjects = useMemo(() => {
    return visibleProjects.filter((p) => !isProjectLocked(p));
  }, [visibleProjects]);

  const allSelected = selectableProjects.length > 0 && selectedIds.size === selectableProjects.length;

  const sessionCountByProject = useMemo(() => {
    void bindingsVersion;
    const counts = new Map<string, number>();
    for (const project of projects) {
      const sessionIds = new Set(getSessionIdsForProject(project.id));
      const total = opencode.sessions.filter((session) => sessionIds.has(session.id)).length;
      counts.set(project.id, total);
    }
    return counts;
  }, [bindingsVersion, opencode.sessions, projects]);

  const currentProject = useMemo(() => {
    return projects.find((p) => p.id === currentProjectId) ?? null;
  }, [currentProjectId, projects]);

  const currentProjectTitle = currentProject ? (currentProject.name || "Untitled project") : "Select Project";

  const selectBoundProjectSession = useCallback(async (project: ProjectRecord) => {
    const knownSessionIds = getSessionIdsForProject(project.id);
    const preferredSessionId = getLastSessionForProject(project.id) ?? knownSessionIds[0] ?? "";
    const preferredSession = (preferredSessionId
      ? opencode.sessions.find((session) => session.id === preferredSessionId)
      : undefined) ?? opencode.sessions.find((session) => knownSessionIds.includes(session.id));

    if (!preferredSession) {
      return;
    }

    setLastSessionForProject(project.id, preferredSession.id);
    if (preferredSession.id !== opencode.session?.id) {
      await selectSession(preferredSession.id);
    }
  }, [opencode.session?.id, opencode.sessions, selectSession]);

  const handleSelectProject = useCallback(async (project: ProjectRecord) => {
    setBusyProjectId(project.id);
    try {
      setCurrentProjectId(project.id);
      await selectBoundProjectSession(project);
      setSidebarTab("sessions");
      setIsDropdownOpen(false);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to switch project.");
    } finally {
      setBusyProjectId(null);
    }
  }, [selectBoundProjectSession, setCurrentProjectId, setSidebarTab]);

  const handleCreate = useCallback(() => {
    setNewProjectName("New Project");
    setCreateDialogOpen(true);
  }, []);

  const confirmCreate = useCallback(async () => {
    if (isCreating) return;
    const name = newProjectName.trim() || "New Project";
    setIsCreating(true);
    try {
      const response = await createProject({ name });
      const newProject = response.project;
      setProjects((current) => [newProject, ...current]);
      setCurrentProjectId(newProject.id);
      setCreateDialogOpen(false);
      setNewProjectName("New Project");
      notifyProjectsChanged();
      toast.success("Project created.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to create project.");
    } finally {
      setIsCreating(false);
    }
  }, [isCreating, newProjectName, notifyProjectsChanged, setCurrentProjectId]);

  // Rename
  const commitRename = useCallback(async () => {
    if (!editingProjectId) return;
    const next = editingTitle.trim();
    const current = projects.find((p) => p.id === editingProjectId)?.name ?? "";
    setEditingProjectId(null);
    if (!next || next === current) return;
    try {
      await updateProject(editingProjectId, { name: next });
      setProjects((list) =>
        list.map((p) => (p.id === editingProjectId ? { ...p, name: next } : p)),
      );
      notifyProjectsChanged();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to rename project.");
    }
  }, [editingProjectId, editingTitle, notifyProjectsChanged, projects]);

  const beginRename = useCallback((projectId: string, name: string) => {
    setContextMenu(null);
    setEditingProjectId(projectId);
    setEditingTitle(name);
  }, []);

  // Duplicate
  const handleDuplicate = useCallback(async (projectId: string) => {
    setContextMenu(null);
    try {
      const response = await duplicateProject(projectId);
      setProjects((current) => [response.project, ...current]);
      notifyProjectsChanged();
      toast.success("Project duplicated.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to duplicate project.");
    }
  }, [notifyProjectsChanged]);

  // Selection
  const toggleSelection = useCallback((projectId: string) => {
    const target = projects.find((p) => p.id === projectId);
    if (isProjectLocked(target)) return;
    setSelectedIds((cur) => {
      const next = new Set(cur);
      if (next.has(projectId)) next.delete(projectId); else next.add(projectId);
      return next;
    });
  }, [projects]);

  const handleSelectAll = useCallback(() => {
    if (selectedIds.size === selectableProjects.length && selectableProjects.length > 0) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(selectableProjects.map((p) => p.id)));
    }
  }, [selectedIds.size, selectableProjects]);

  const handleDeleteSelected = useCallback(async () => {
    const validIds = Array.from(selectedIds).filter((id) => {
      const p = projects.find((proj) => proj.id === id);
      return !isProjectLocked(p);
    });
    if (validIds.length === 0 || isDeleting) return;
    setContextMenu(null);
    setDeleteDialog({
      ids: validIds,
      count: validIds.length,
      mode: "delete",
      name: validIds.length === 1 ? projects.find((p) => p.id === validIds[0])?.name || "Untitled project" : undefined,
    });
  }, [selectedIds, isDeleting, projects]);

  // Archive
  const handleArchive = useCallback((projectId: string, name: string) => {
    setContextMenu(null);
    const target = projects.find((row) => row.id === projectId);
    if (isProjectLocked(target)) {
      toast.error(`${target?.name || "This project"} is locked and cannot be archived.`);
      return;
    }
    setDeleteDialog({ ids: [projectId], name, count: 1, mode: "archive" });
  }, [projects]);

  const handleDelete = useCallback((projectId: string, name: string) => {
    setContextMenu(null);
    const target = projects.find((row) => row.id === projectId);
    if (isProjectLocked(target)) {
      toast.error(`${target?.name || "This project"} is locked and cannot be deleted.`);
      return;
    }
    setDeleteDialog({ ids: [projectId], name, count: 1, mode: "delete" });
  }, [projects]);

  const confirmDeleteDialog = useCallback(async () => {
    if (!deleteDialog || deleteDialog.ids.length === 0 || isDeleting) return;
    setIsDeleting(true);
    const deletedIdSet = new Set<string>();
    try {
      for (const id of deleteDialog.ids) {
        const target = projects.find((row) => row.id === id);
        if (isProjectLocked(target)) {
          continue;
        }
        try {
          if (deleteDialog.mode === "delete") {
            await deleteProject(id);
            removeProjectSessionBindings(id);
          } else {
            await archiveProject(id);
          }
          clearPersistedProjectSelection(id);
          deletedIdSet.add(id);
        } catch {
          // ignore individual error and continue
        }
      }

      const remaining = projects.filter((project) => !deletedIdSet.has(project.id));
      setProjects(remaining);
      if (currentProjectId && deletedIdSet.has(currentProjectId)) {
        if (remaining.length > 0) {
          setCurrentProjectId(remaining[0].id);
        } else {
          setCurrentProjectId(null);
          await refreshProjects();
        }
      }
      notifyProjectsChanged();
      if (deletedIdSet.size > 0) {
        toast.success(
          deleteDialog.mode === "delete"
            ? deletedIdSet.size === 1
              ? "Project deleted."
              : `${deletedIdSet.size} projects deleted.`
            : deletedIdSet.size === 1
              ? "Project archived."
              : `${deletedIdSet.size} projects archived.`,
        );
      }
    } catch (cause) {
      toast.error(
        cause instanceof Error
          ? cause.message
          : deleteDialog.mode === "delete"
            ? "Failed to delete projects."
            : "Failed to archive projects.",
      );
    } finally {
      setDeleteDialog(null);
      setSelectedIds(new Set());
      setSelectMode(false);
      setIsDeleting(false);
    }
  }, [currentProjectId, deleteDialog, isDeleting, notifyProjectsChanged, projects, refreshProjects, setCurrentProjectId]);

  const handleOpenContextMenu = useCallback((event: ReactMouseEvent<HTMLElement>, projectId: string) => {
    event.preventDefault();
    event.stopPropagation();
    setContextMenu({ projectId, x: event.clientX, y: event.clientY });
  }, []);

  const handleSessionDragOverProject = useCallback((event: ReactDragEvent<HTMLElement>, projectId: string) => {
    if (!hasSessionDrag(event.dataTransfer)) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    setSessionDropProjectId(projectId);
  }, []);

  const handleDropSessionOnProject = useCallback(async (event: ReactDragEvent<HTMLElement>, project: ProjectRecord) => {
    event.preventDefault();
    event.stopPropagation();
    setSessionDropProjectId(null);
    const payload = readSessionDrag(event.dataTransfer);
    const sessionId = payload?.sessionId;
    if (!sessionId) {
      return;
    }
    const fromProjectId = getProjectForSession(sessionId);
    if (fromProjectId === project.id) {
      return;
    }
    bindSessionToProject(project.id, sessionId);
    setLastSessionForProject(project.id, sessionId);
    if (fromProjectId) {
      try {
        const listed = await listFocuses(fromProjectId);
        const focus = (listed.focuses ?? []).find((item) => (item.session_ids ?? []).includes(sessionId));
        if (focus) {
          await unassignSessionFromFocus(fromProjectId, focus.id, sessionId);
        }
      } catch {
        // Binding still moved; focus membership can be cleaned up later.
      }
    }
    if (opencode.session?.id === sessionId && currentProjectId && currentProjectId !== project.id) {
      const remaining = getSessionIdsForProject(currentProjectId);
      const nextSessionId = remaining[0];
      if (nextSessionId) {
        void selectSession(nextSessionId);
      }
    }
    toast.success(`Moved session to ${project.name || "Untitled project"}.`);
  }, [currentProjectId, opencode.session?.id, selectSession]);

  const settingsProject = settingsProjectId
    ? projects.find((project) => project.id === settingsProjectId) ?? null
    : null;

  return (
    <div className="sidebar-project-container" ref={containerRef}>
      {/* Top Project Bar */}
      <div className="sidebar-project-bar">
        <span className="sidebar-project-label">Project</span>
        <button
          aria-expanded={isDropdownOpen}
          aria-haspopup="listbox"
          aria-label={`Project ${currentProjectTitle}`}
          className={`sidebar-project-trigger${isDropdownOpen ? " sidebar-project-trigger--open" : ""}${currentProject ? " sidebar-project-trigger--has-project" : ""}`}
          onClick={() => setIsDropdownOpen((current) => !current)}
          onContextMenu={(e) => {
            if (currentProject) {
              handleOpenContextMenu(e, currentProject.id);
            }
          }}
          onDragEnter={() => currentProject && setSessionDropProjectId(currentProject.id)}
          onDragLeave={() => setSessionDropProjectId((curr) => (curr === currentProject?.id ? null : curr))}
          onDragOver={(e) => currentProject && handleSessionDragOverProject(e, currentProject.id)}
          onDrop={(e) => {
            if (currentProject) {
              void handleDropSessionOnProject(e, currentProject);
            }
          }}
          title={currentProject ? `${currentProjectTitle} (Click to view projects, right-click for menu)` : "Select a project"}
          type="button"
        >
          <span className="sidebar-project-trigger-title">
            {currentProject && isProjectLocked(currentProject) ? (
              <span className="sidebar-project-lock" title="Locked: protected project, cannot be deleted">
                <LockIcon />
              </span>
            ) : null}
            <span>{currentProjectTitle}</span>
          </span>
          <span className="sidebar-project-trigger-chevron">
            <ChevronDownIcon />
          </span>
        </button>

        <div className="sidebar-project-bar-actions">
          <button
            aria-label={selectMode ? "Cancel selection" : "Select projects"}
            className={`sidebar-icon-btn${selectMode ? " sidebar-icon-btn--active" : ""}`}
            onClick={() => {
              const next = !selectMode;
              setSelectMode(next);
              if (next) {
                setIsDropdownOpen(true);
              } else {
                setSelectedIds(new Set());
              }
            }}
            title={selectMode ? "Cancel selection" : "Select projects"}
            type="button"
          >
            <CheckBoxIcon />
          </button>
          <button
            aria-label={currentProject ? `Open settings for ${currentProjectTitle}` : "Project settings"}
            className="sidebar-icon-btn"
            disabled={!currentProject && projects.length === 0}
            onClick={() => setSettingsProjectId(currentProjectId || (projects[0]?.id ?? null))}
            title="Project settings"
            type="button"
          >
            <GearIcon />
          </button>
        </div>
      </div>

      {/* Project Dropdown Popover */}
      {isDropdownOpen ? (
        <div className="sidebar-project-dropdown" ref={dropdownRef}>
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
                className="sidebar-bulk-btn sidebar-bulk-btn--danger ml-auto tabular-nums disabled:cursor-not-allowed disabled:opacity-50"
                onClick={() => void handleDeleteSelected()}
                disabled={selectedIds.size === 0 || isDeleting}
                type="button"
              >
                <TrashIcon />
                {isDeleting ? "Deleting..." : `Delete ${selectedIds.size > 0 ? `(${selectedIds.size})` : ""}`}
              </button>
            </div>
          )}

          {/* Dropdown Project List directly clickable */}
          <div className="sidebar-project-dropdown-list">
            {loading && projects.length === 0 ? (
              <div className="sidebar-empty">Loading projects...</div>
            ) : error ? (
              <div className="sidebar-empty sidebar-empty--error" role="alert">{error}</div>
            ) : visibleProjects.length === 0 ? (
              <div className="sidebar-empty">No projects yet</div>
            ) : (
              visibleProjects.map((project) => {
                const isActive = currentProjectId === project.id;
                const isSelected = selectedIds.has(project.id);
                const sessionCount = sessionCountByProject.get(project.id) ?? 0;
                const projectTitle = project.name || "Untitled project";
                const isLocked = isProjectLocked(project);
                const workspacePath = getProjectWorkspacePath(project);
                const metaParts = [formatProjectSessionLabel(sessionCount)];
                if (workspacePath) {
                  metaParts.push(workspacePath);
                }
                const updatedLabel = formatTimestamp(project.updated_at);
                if (updatedLabel) {
                  metaParts.push(`updated ${updatedLabel}`);
                }
                if (busyProjectId === project.id) {
                  metaParts.push("opening");
                }

                return (
                  <div
                    key={project.id}
                    className={`sidebar-list-item${isActive && !selectMode ? " sidebar-list-item--active" : ""}${isSelected ? " sidebar-list-item--selected" : ""}${sessionDropProjectId === project.id ? " sidebar-list-item--session-drop" : ""}`}
                    onDragEnter={() => setSessionDropProjectId(project.id)}
                    onDragLeave={() => setSessionDropProjectId((current) => (current === project.id ? null : current))}
                    onDragOver={(event) => handleSessionDragOverProject(event, project.id)}
                    onDrop={(event) => {
                      void handleDropSessionOnProject(event, project);
                    }}
                  >
                    {selectMode && (
                      isLocked ? (
                        <span
                          aria-label="Locked project cannot be selected"
                          className="sidebar-checkbox-btn sidebar-checkbox-btn--disabled"
                          title="Locked project cannot be selected"
                        >
                          <LockIcon />
                        </span>
                      ) : (
                        <button
                          aria-label={isSelected ? "Deselect" : "Select"}
                          className="sidebar-checkbox-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleSelection(project.id);
                          }}
                          type="button"
                        >
                          {isSelected ? <CheckBoxIcon /> : <UncheckedIcon />}
                        </button>
                      )
                    )}
                    <button
                      className="sidebar-list-item-btn"
                      aria-label={`Project ${projectTitle}`}
                      aria-busy={busyProjectId === project.id}
                      aria-current={isActive && !selectMode ? "true" : undefined}
                      onClick={() => {
                        if (selectMode) {
                          if (!isLocked) {
                            toggleSelection(project.id);
                          }
                        } else {
                          void handleSelectProject(project);
                        }
                      }}
                      onDoubleClick={() => {
                        if (!selectMode && !isLocked) {
                          beginRename(project.id, project.name || "");
                        }
                      }}
                      onContextMenu={(e) => handleOpenContextMenu(e, project.id)}
                      title={
                        selectMode
                          ? isLocked
                            ? "Locked project cannot be selected"
                            : isSelected
                              ? "Click to deselect"
                              : "Click to select"
                          : isLocked
                            ? "Locked project"
                            : "Click to select, double-click to rename, right-click for options"
                      }
                      type="button"
                    >
                      <div className="sidebar-list-item-main">
                        {editingProjectId === project.id ? (
                          <input
                            ref={renameInputRef}
                            className="sidebar-rename-input"
                            value={editingTitle}
                            onChange={(e) => setEditingTitle(e.target.value)}
                            onClick={(e) => e.stopPropagation()}
                            onBlur={() => void commitRename()}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") {
                                e.preventDefault();
                                void commitRename();
                              } else if (e.key === "Escape") {
                                e.preventDefault();
                                setEditingProjectId(null);
                              }
                            }}
                          />
                        ) : (
                          <span className="sidebar-list-item-title">
                            {isLocked ? (
                              <span aria-label="Locked" className="sidebar-list-item-icon sidebar-list-item-icon--locked" title="Locked: protected project, cannot be deleted">
                                <LockIcon />
                              </span>
                            ) : (
                              <span aria-hidden="true" className="sidebar-list-item-icon">
                                <FolderIcon />
                              </span>
                            )}
                            <span className="sidebar-list-item-title-text">{projectTitle}</span>
                            {isActive ? <span className="sidebar-list-item-current-badge">Current</span> : null}
                          </span>
                        )}
                        <span
                          className="sidebar-list-item-meta"
                          title={[...(isLocked ? ["creator home"] : []), ...metaParts].join(" · ")}
                        >
                          {[...(isLocked ? ["creator home"] : []), ...metaParts].join(" · ")}
                        </span>
                      </div>
                    </button>
                    {!selectMode && (
                      <button
                        aria-label={`Open settings for ${projectTitle}`}
                        className="sidebar-icon-btn sidebar-list-item-settings"
                        onClick={(event) => {
                          event.stopPropagation();
                          setIsDropdownOpen(false);
                          setSettingsProjectId(project.id);
                        }}
                        title="Project settings"
                        type="button"
                      >
                        <GearIcon />
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {/* Dropdown Footer with + Create Project */}
          <div className="sidebar-project-dropdown-footer">
            <button
              className="route-btn route-btn--secondary route-btn--small"
              style={{ width: "100%", justifyContent: "center", gap: 6 }}
              disabled={isCreating}
              onClick={() => {
                setIsDropdownOpen(false);
                setSelectMode(false);
                setSelectedIds(new Set());
                handleCreate();
              }}
              type="button"
            >
              <PlusIcon />
              <span>Create Project</span>
            </button>
          </div>
        </div>
      ) : null}

      {/* Context Menu */}
      {contextMenu && (() => {
        const project = projects.find((p) => p.id === contextMenu.projectId);
        if (!project) return null;
        const locked = isProjectLocked(project);
        return (
          <div
            className="context-menu"
            style={{ left: contextMenu.x, top: contextMenu.y }}
            onClick={(e) => e.stopPropagation()}
          >
            {!locked ? (
              <button className="context-menu-item" onClick={() => beginRename(project.id, project.name || "")} type="button">
                Rename
              </button>
            ) : (
              <button className="context-menu-item" disabled type="button" title="Locked creator home">
                Locked ({project.name || "System"})
              </button>
            )}
            <button className="context-menu-item" onClick={() => void handleDuplicate(project.id)} type="button">
              Duplicate
            </button>
            <button
              className="context-menu-item"
              onClick={() => {
                setContextMenu(null);
                setIsDropdownOpen(false);
                setSettingsProjectId(project.id);
              }}
              type="button"
            >
              Settings
            </button>
            {!locked ? (
              <>
                <button
                  aria-label="Delete project"
                  className="context-menu-item context-menu-item--danger"
                  onClick={() => handleDelete(project.id, project.name || "Untitled project")}
                  type="button"
                >
                  Delete
                </button>
                <button
                  aria-label="Archive project"
                  className="context-menu-item"
                  onClick={() => handleArchive(project.id, project.name || "Untitled project")}
                  type="button"
                >
                  Archive
                </button>
              </>
            ) : null}
          </div>
        );
      })()}

      <ConfirmDialog
        cancelLabel={deleteDialog?.count === 1 ? "Keep project" : "Keep projects"}
        confirmLabel={
          deleteDialog?.mode === "delete"
            ? (isDeleting
                ? "Deleting..."
                : deleteDialog?.count === 1
                  ? "Delete project"
                  : `Delete ${deleteDialog?.count ?? 0} projects`)
            : (isDeleting ? "Archiving..." : "Archive project")
        }
        description={
          deleteDialog?.mode === "delete"
            ? (deleteDialog?.count === 1
                ? `This permanently deletes "${deleteDialog?.name || "Untitled project"}" and clears its sidebar bindings.`
                : `This permanently deletes ${deleteDialog?.count ?? 0} selected projects and clears their sidebar bindings. This cannot be undone.`)
            : `This archives "${deleteDialog?.name || "Untitled project"}" and removes it from the active list.`
        }
        isPending={isDeleting}
        onCancel={() => setDeleteDialog(null)}
        onConfirm={() => void confirmDeleteDialog()}
        open={deleteDialog !== null}
        title={
          deleteDialog?.mode === "delete"
            ? (deleteDialog?.count === 1
                ? "Delete this project?"
                : `Delete ${deleteDialog?.count ?? 0} projects?`)
            : "Archive this project?"
        }
        tone="danger"
      />

      {createDialogOpen ? (
        <div className="overlay-backdrop" onClick={() => !isCreating && setCreateDialogOpen(false)} data-overlay-backdrop="true">
          <aside
            aria-label="Create project"
            aria-labelledby="project-create-dialog-title"
            aria-modal="true"
            className="project-create-dialog route-card route-stack rounded-[10px]"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="route-stack" style={{ gap: 6 }}>
              <span className="route-label">New project</span>
              <h2 className="route-card-title" id="project-create-dialog-title" style={{ marginBottom: 0 }}>Create project</h2>
              <p className="route-copy" style={{ margin: 0 }}>
                Name the workspace before Forge creates and selects it.
              </p>
            </div>
            <label className="route-field">
              <span className="route-label">Project name</span>
              <input
                autoFocus
                className="route-input"
                disabled={isCreating}
                onChange={(event) => setNewProjectName(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    void confirmCreate();
                  }
                  if (event.key === "Escape" && !isCreating) {
                    event.preventDefault();
                    setCreateDialogOpen(false);
                  }
                }}
                placeholder="Project name"
                type="text"
                value={newProjectName}
              />
            </label>
            <div className="route-inline" style={{ justifyContent: "flex-end", gap: 8 }}>
              <button
                className="route-btn route-btn--secondary"
                disabled={isCreating}
                onClick={() => setCreateDialogOpen(false)}
                type="button"
              >
                Cancel
              </button>
              <button
                className="route-btn route-btn--primary"
                disabled={isCreating || !newProjectName.trim()}
                onClick={() => void confirmCreate()}
                type="button"
              >
                {isCreating ? "Creating..." : "Create project"}
              </button>
            </div>
          </aside>
        </div>
      ) : null}

      <ProjectSettingsDialog
        project={settingsProject}
        onClose={() => setSettingsProjectId(null)}
        onProjectUpdated={(updatedProject) => {
          setProjects((current) =>
            current.map((project) => (project.id === updatedProject.id ? updatedProject : project)),
          );
          notifyProjectsChanged();
        }}
      />
    </div>
  );
}
