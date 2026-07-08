"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";

import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";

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
  getLastSessionForProject,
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

const PlusIcon = () => (
  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);
const LockIcon = () => (
  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="5" y="11" width="14" height="10" rx="2" />
    <path d="M8 11V8a4 4 0 0 1 8 0v3" />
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
const GearIcon = () => (
  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.04.04a2 2 0 1 1-2.83 2.83l-.04-.04a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1.03 1.56V21a2 2 0 1 1-4 0v-.07A1.7 1.7 0 0 0 8.97 19.4a1.7 1.7 0 0 0-1.88.34l-.04.04a2 2 0 1 1-2.83-2.83l.04-.04A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.56-1.03H3a2 2 0 1 1 0-4h.07A1.7 1.7 0 0 0 4.6 8.97a1.7 1.7 0 0 0-.34-1.88l-.04-.04a2 2 0 1 1 2.83-2.83l.04.04A1.7 1.7 0 0 0 8.97 4.6 1.7 1.7 0 0 0 10 3.07V3a2 2 0 1 1 4 0v.07a1.7 1.7 0 0 0 1.03 1.53 1.7 1.7 0 0 0 1.88-.34l.04-.04a2 2 0 1 1 2.83 2.83l-.04.04A1.7 1.7 0 0 0 19.4 8.97 1.7 1.7 0 0 0 20.93 10H21a2 2 0 1 1 0 4h-.07A1.7 1.7 0 0 0 19.4 15Z" />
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
  const searchParams = useSearchParams();
  const handledProjectSettingsQueryRef = useRef<string | null>(null);
  const handledNewProjectQueryRef = useRef(false);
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
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState("New Project");
  const [settingsProjectId, setSettingsProjectId] = useState<string | null>(null);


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
    if (!currentProjectId || !projects.some((project) => project.id === currentProjectId)) {
      if (currentProjectId) {
        clearPersistedProjectSelection(currentProjectId);
      }
      setCurrentProjectId(projects[0].id);
    }
  }, [currentProjectId, loading, projects, setCurrentProjectId, setSidebarTab]);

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
      .sort((left, right) => right.updated_at.localeCompare(left.updated_at))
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

  // Archive
  const handleArchive = useCallback((projectId: string, name: string) => {
    setContextMenu(null);
    const target = projects.find((row) => row.id === projectId);
    if (isProjectLocked(target)) {
      toast.error("JuLia is locked and cannot be archived.");
      return;
    }
    setDeleteDialog({ id: projectId, name, mode: "archive" });
  }, [projects]);

  const handleDelete = useCallback((projectId: string, name: string) => {
    setContextMenu(null);
    const target = projects.find((row) => row.id === projectId);
    if (isProjectLocked(target)) {
      toast.error("JuLia is locked and cannot be deleted.");
      return;
    }
    setDeleteDialog({ id: projectId, name, mode: "delete" });
  }, [projects]);

  const confirmDeleteDialog = useCallback(async () => {
    if (!deleteDialog || isDeleting) return;
    const target = projects.find((row) => row.id === deleteDialog.id);
    if (isProjectLocked(target)) {
      toast.error("JuLia is locked and cannot be deleted or archived.");
      setDeleteDialog(null);
      return;
    }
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
          setCurrentProjectId(null);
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

  const settingsProject = settingsProjectId
    ? projects.find((project) => project.id === settingsProjectId) ?? null
    : null;

  return (
    <div className="sidebar-panel">
      {/* Header */}
      <div className="sidebar-panel-header">
        <h3 className="sidebar-panel-title">Projects</h3>
        <div className="sidebar-header-actions">
          <button
            aria-label="New project"
            className="sidebar-icon-btn"
            disabled={isCreating}
            onClick={handleCreate}
            title="New project"
            type="button"
          >
            <PlusIcon />
          </button>
          <button
            aria-label="Refresh projects"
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
            const sessionCount = sessionCountByProject.get(project.id) ?? 0;
            const projectTitle = project.name || "Untitled project";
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
                className={`sidebar-list-item${isActive ? " sidebar-list-item--active" : ""}`}
              >
                <button
                  className="sidebar-list-item-btn"
                  aria-label={`Project ${projectTitle}`}
                  aria-busy={busyProjectId === project.id}
                  aria-current={isActive ? "true" : undefined}
                  onClick={() => void handleSelectProject(project)}
                  onDoubleClick={() => {
                    if (isProjectLocked(project)) return;
                    beginRename(project.id, project.name || "");
                  }}
                  onContextMenu={(e) => handleOpenContextMenu(e, project.id)}
                  title={isProjectLocked(project) ? "Locked creator home" : "Double-click to rename"}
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
                          <FolderIcon />
                        </span>
                        <span className="sidebar-list-item-title-text">{projectTitle}</span>
                        {isProjectLocked(project) ? (
                          <span className="sidebar-list-item-current-badge" title="Locked">
                            <LockIcon /> Locked
                          </span>
                        ) : null}
                        {isActive ? <span className="sidebar-list-item-current-badge">Current</span> : null}
                      </span>
                    )}
                    <span className="sidebar-list-item-meta">
                      {[...(isProjectLocked(project) ? ["creator home"] : []), ...metaParts].join(" · ")}
                    </span>
                  </div>
                </button>
                <button
                  aria-label={`Open settings for ${projectTitle}`}
                  className="sidebar-icon-btn sidebar-list-item-settings"
                  onClick={(event) => {
                    event.stopPropagation();
                    setSettingsProjectId(project.id);
                  }}
                  title="Project settings"
                  type="button"
                >
                  <GearIcon />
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
                Locked (JuLia)
              </button>
            )}
            <button className="context-menu-item" onClick={() => void handleDuplicate(project.id)} type="button">
              Duplicate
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
      {createDialogOpen ? (
        <div className="overlay-backdrop" onClick={() => !isCreating && setCreateDialogOpen(false)}>
          <aside
            aria-label="Create project"
            aria-modal="true"
            className="project-create-dialog route-card route-stack"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="route-stack" style={{ gap: 6 }}>
              <span className="route-label">New project</span>
              <h2 className="route-card-title" style={{ marginBottom: 0 }}>Create project</h2>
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
