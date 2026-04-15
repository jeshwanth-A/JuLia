"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";

import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";
import {
  archiveProject,
  createProject,
  deleteProject,
  duplicateProject,
  listProjects,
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
import {
  buildDefaultSpaceName,
  compareProjectsDefaultFirst,
  isDefaultSpaceProject,
} from "@/lib/workspaceProjects";

import { useWorkspaceState } from "../WorkspaceStateContext";
import { PROJECTS_CHANGED_EVENT } from "../WorkspaceEventContexts";

const PlusIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);
const RefreshIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="23 4 23 10 17 10" /><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
  </svg>
);
const FolderIcon = () => (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 7h5l2 2h11v9H3V7z" />
  </svg>
);
const LockIcon = () => (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
    <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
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
interface DeleteDialogState { id: string; name: string; mode: "archive" | "delete"; }

function clearPersistedProjectSelection(projectId: string) {
  if (typeof window === "undefined") {
    return;
  }
  if (window.localStorage.getItem("julia-active-project-id") === projectId) {
    window.localStorage.removeItem("julia-active-project-id");
  }
  const rawWorkspaceState = window.localStorage.getItem("julia-workspace-state-v1");
  if (!rawWorkspaceState) {
    return;
  }
  try {
    const parsed = JSON.parse(rawWorkspaceState) as { currentProjectId?: string | null } & Record<string, unknown>;
    if (parsed.currentProjectId !== projectId) {
      return;
    }
    const nextState = { ...parsed };
    delete nextState.currentProjectId;
    window.localStorage.setItem(
      "julia-workspace-state-v1",
      JSON.stringify(nextState),
    );
  } catch {
    window.localStorage.removeItem("julia-workspace-state-v1");
  }
}

export function ProjectsPanel() {
  const {
    state: { currentProjectId },
    setCurrentProjectId,
    setSidebarTab,
  } = useWorkspaceState();
  const {
    state: opencode,
    createSession,
    selectSession,
  } = useOpenCodeContext();
  const { profile } = useForgeAccountProfile();

  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [busyProjectId, setBusyProjectId] = useState<string | null>(null);
  const [bindingsVersion, setBindingsVersion] = useState(0);

  // Inline rename state
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const renameInputRef = useRef<HTMLInputElement | null>(null);

  // Context menu
  const [contextMenu, setContextMenu] = useState<CtxMenuState | null>(null);
  const [deleteDialog, setDeleteDialog] = useState<DeleteDialogState | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const spaceLabel = buildDefaultSpaceName(profile?.forge_name);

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

  useEffect(() => {
    const controller = new AbortController();
    void refreshProjects(controller.signal);
    return () => controller.abort();
  }, [refreshProjects]);

  useEffect(() => {
    if (projects.length === 0) {
      return;
    }
    if (!currentProjectId || !projects.some((project) => project.id === currentProjectId)) {
      setCurrentProjectId(projects[0].id);
    }
  }, [currentProjectId, projects, setCurrentProjectId]);

  useEffect(() => {
    const handleBindingsChanged = () => setBindingsVersion((current) => current + 1);
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
    return () => window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
  }, []);

  // Close context menu on click/escape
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
    if (!editingProjectId) return;
    const frame = window.requestAnimationFrame(() => {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [editingProjectId]);

  const visibleProjects = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    return [...projects]
      .sort((left, right) => {
        const defaultSort = compareProjectsDefaultFirst(left, right);
        if (defaultSort !== 0) {
          return defaultSort;
        }
        return right.updated_at.localeCompare(left.updated_at);
      })
      .filter((project) => {
        if (!term) return true;
        return project.name.toLowerCase().includes(term);
      });
  }, [projects, searchTerm]);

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

  const ensureProjectSession = useCallback(async (project: ProjectRecord) => {
    const knownSessionIds = getSessionIdsForProject(project.id);
    const preferredSessionId = getLastSessionForProject(project.id) ?? knownSessionIds[0] ?? "";
    const preferredSession = (preferredSessionId
      ? opencode.sessions.find((session) => session.id === preferredSessionId)
      : undefined) ?? opencode.sessions.find((session) => knownSessionIds.includes(session.id));

    if (preferredSession) {
      setLastSessionForProject(project.id, preferredSession.id);
      if (preferredSession.id !== opencode.session?.id) {
        await selectSession(preferredSession.id);
      }
      return;
    }

    const activeSessionId = opencode.session?.id ?? null;
    const activeSessionProject = activeSessionId ? getProjectForSession(activeSessionId) : null;
    if (activeSessionId && !activeSessionProject) {
      bindSessionToProject(project.id, activeSessionId);
      setLastSessionForProject(project.id, activeSessionId);
      return;
    }

    const created = await createSession();
    bindSessionToProject(project.id, created.id);
    setLastSessionForProject(project.id, created.id);
  }, [createSession, opencode.session?.id, opencode.sessions, selectSession]);

  const handleSelectProject = useCallback(async (project: ProjectRecord) => {
    setBusyProjectId(project.id);
    try {
      setCurrentProjectId(project.id);
      await ensureProjectSession(project);
      setSidebarTab("sessions");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to switch project.");
    } finally {
      setBusyProjectId(null);
    }
  }, [ensureProjectSession, setCurrentProjectId, setSidebarTab]);

  // Inline create
  const handleCreate = useCallback(async () => {
    if (isCreating) return;
    setIsCreating(true);
    try {
      const response = await createProject({ name: "New Project" });
      const newProject = response.project;
      setProjects((current) => [newProject, ...current]);
      setCurrentProjectId(newProject.id);
      // Start rename immediately
      setEditingProjectId(newProject.id);
      setEditingTitle(newProject.name);
      notifyProjectsChanged();
      toast.success("Project created.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to create project.");
    } finally {
      setIsCreating(false);
    }
  }, [isCreating, notifyProjectsChanged, setCurrentProjectId]);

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

  // Archive
  const handleArchive = useCallback((projectId: string, name: string) => {
    const project = projects.find((item) => item.id === projectId);
    if (isDefaultSpaceProject(project)) {
      toast.error("My Space is fixed and cannot be archived.");
      return;
    }
    setContextMenu(null);
    setDeleteDialog({ id: projectId, name, mode: "archive" });
  }, [projects]);

  const handleDelete = useCallback((projectId: string, name: string) => {
    const project = projects.find((item) => item.id === projectId);
    if (isDefaultSpaceProject(project)) {
      toast.error("My Space is fixed and cannot be deleted.");
      return;
    }
    setContextMenu(null);
    setDeleteDialog({ id: projectId, name, mode: "delete" });
  }, [projects]);

  const confirmDeleteDialog = useCallback(async () => {
    if (!deleteDialog || isDeleting) return;
    setIsDeleting(true);
    try {
      if (deleteDialog.mode === "delete") {
        await deleteProject(deleteDialog.id);
        removeProjectSessionBindings(deleteDialog.id);
      } else {
        await archiveProject(deleteDialog.id);
      }
      clearPersistedProjectSelection(deleteDialog.id);
      const remaining = projects.filter((project) => project.id !== deleteDialog.id);
      setProjects(remaining);
      if (currentProjectId === deleteDialog.id) {
        if (remaining.length > 0) {
          setCurrentProjectId(remaining[0].id);
        } else {
          await refreshProjects();
        }
      }
      notifyProjectsChanged();
      toast.success(deleteDialog.mode === "delete" ? "Project deleted." : "Project archived.");
    } catch (cause) {
      toast.error(
        cause instanceof Error
          ? cause.message
          : deleteDialog.mode === "delete"
            ? "Failed to delete project."
            : "Failed to archive project.",
      );
    } finally {
      setDeleteDialog(null);
      setIsDeleting(false);
    }
  }, [currentProjectId, deleteDialog, isDeleting, notifyProjectsChanged, projects, refreshProjects, setCurrentProjectId]);

  const handleOpenContextMenu = useCallback((event: ReactMouseEvent<HTMLButtonElement>, projectId: string) => {
    event.preventDefault();
    setContextMenu({ projectId, x: event.clientX, y: event.clientY });
  }, []);

  return (
    <div className="sidebar-panel">
      {/* Header */}
      <div className="sidebar-panel-header">
        <h3 className="sidebar-panel-title">Projects</h3>
        <div className="sidebar-header-actions">
          <button
            className="sidebar-icon-btn"
            disabled={isCreating}
            onClick={() => void handleCreate()}
            title="New project"
            type="button"
          >
            <PlusIcon />
          </button>
          <button
            className="sidebar-icon-btn"
            onClick={() => void refreshProjects()}
            title="Refresh projects"
            type="button"
          >
            <RefreshIcon />
          </button>
        </div>
      </div>

      {/* Filter */}
      <div className="sidebar-filter">
        <input
          className="sidebar-filter-input"
          onChange={(event) => setSearchTerm(event.target.value)}
          placeholder="Search projects…"
          type="text"
          value={searchTerm}
        />
      </div>

      {/* List */}
      <div className="sidebar-list">
        {loading && projects.length === 0 ? (
          <div className="sidebar-empty">Loading projects...</div>
        ) : error ? (
          <div className="sidebar-empty sidebar-empty--error">{error}</div>
        ) : visibleProjects.length === 0 ? (
          <div className="sidebar-empty">{searchTerm ? "No matching projects" : "No projects yet"}</div>
        ) : (
          visibleProjects.map((project) => {
            const isActive = currentProjectId === project.id;
            const isSpaceProject = isDefaultSpaceProject(project);
            const sessionCount = sessionCountByProject.get(project.id) ?? 0;
            const projectTitle = isSpaceProject ? spaceLabel : project.name || "Untitled project";
            const metaParts = [formatProjectSessionLabel(sessionCount)];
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
                className={`sidebar-list-item${isActive ? " sidebar-list-item--active" : ""}`}
              >
                <button
                  className="sidebar-list-item-btn"
                  aria-label={`Project ${projectTitle}`}
                  aria-busy={busyProjectId === project.id}
                  aria-current={isActive ? "true" : undefined}
                  onClick={() => void handleSelectProject(project)}
                  onDoubleClick={() => { if (!isSpaceProject) beginRename(project.id, project.name || ""); }}
                  onContextMenu={(e) => { if (!isSpaceProject) handleOpenContextMenu(e, project.id); }}
                  title={isSpaceProject ? "Forge-managed default space" : "Double-click to rename"}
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
                          if (e.key === "Enter") { e.preventDefault(); void commitRename(); }
                          else if (e.key === "Escape") { e.preventDefault(); setEditingProjectId(null); }
                        }}
                      />
                    ) : (
                      <span className="sidebar-list-item-title">
                        <span aria-hidden="true" className="sidebar-list-item-icon">
                          {isSpaceProject ? <LockIcon /> : <FolderIcon />}
                        </span>
                        {projectTitle}
                      </span>
                    )}
                    <span className="sidebar-list-item-meta">{metaParts.join(" · ")}</span>
                  </div>
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Context Menu */}
      {contextMenu && (() => {
        const project = projects.find((p) => p.id === contextMenu.projectId);
        if (!project) return null;
        return (
          <div
            className="context-menu"
            style={{ left: contextMenu.x, top: contextMenu.y }}
            onClick={(e) => e.stopPropagation()}
          >
            <button className="context-menu-item" onClick={() => beginRename(project.id, project.name || "")} type="button">
              Rename
            </button>
            <button className="context-menu-item" onClick={() => void handleDuplicate(project.id)} type="button">
              Duplicate
            </button>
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
          </div>
        );
      })()}

      <ConfirmDialog
        cancelLabel="Keep project"
        confirmLabel={
          deleteDialog?.mode === "delete"
            ? (isDeleting ? "Deleting..." : "Delete project")
            : (isDeleting ? "Archiving..." : "Archive project")
        }
        description={deleteDialog?.mode === "delete"
          ? `This permanently deletes "${deleteDialog?.name || "Untitled project"}" and clears its sidebar bindings.`
          : `This archives "${deleteDialog?.name || "Untitled project"}" and removes it from the active list.`}
        isPending={isDeleting}
        onCancel={() => setDeleteDialog(null)}
        onConfirm={() => void confirmDeleteDialog()}
        open={deleteDialog !== null}
        title={deleteDialog?.mode === "delete" ? "Delete this project?" : "Archive this project?"}
        tone="danger"
      />
    </div>
  );
}
