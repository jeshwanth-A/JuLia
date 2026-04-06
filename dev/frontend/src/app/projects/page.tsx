"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { RequireForgeName } from "@/components/account/RequireForgeName";
import { AppHeader } from "@/components/layout/AppHeader";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import {
  archiveProject,
  createProject,
  deleteProject,
  duplicateProject,
  exportProjectBundle,
  listProjects,
  loadProject,
  updateProject,
  type ProjectRecord,
} from "@/lib/api";
import { removeProjectSessionBindings } from "@/lib/projectSessionBindings";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function formatTimestamp(value: string): string {
  if (!value.trim()) {
    return "Unknown";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString();
}

type ProjectSortMode = "recent" | "name" | "size";

function getTimestampValue(value: string): number {
  const parsed = new Date(value).getTime();
  return Number.isFinite(parsed) ? parsed : 0;
}

function getProjectSizeScore(project: ProjectRecord): number {
  return Object.keys(project.parameters ?? {}).length + Object.keys(project.state ?? {}).length;
}

const ACTIVE_PROJECT_STORAGE_KEY = "julia-active-project-id";
const WORKSPACE_STATE_STORAGE_KEY = "julia-workspace-state-v1";

interface DeleteDialogState {
  id: string;
  name: string;
}

function clearPersistedProjectSelection(projectId: string) {
  if (typeof window === "undefined") {
    return;
  }
  if (window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY) === projectId) {
    window.localStorage.removeItem(ACTIVE_PROJECT_STORAGE_KEY);
  }
  const rawWorkspaceState = window.localStorage.getItem(WORKSPACE_STATE_STORAGE_KEY);
  if (!rawWorkspaceState) {
    return;
  }
  try {
    const parsed = JSON.parse(rawWorkspaceState) as { currentProjectId?: string | null } & Record<string, unknown>;
    if (parsed.currentProjectId !== projectId) {
      return;
    }
    window.localStorage.setItem(
      WORKSPACE_STATE_STORAGE_KEY,
      JSON.stringify({
        ...parsed,
        currentProjectId: null,
      }),
    );
  } catch {
    window.localStorage.removeItem(WORKSPACE_STATE_STORAGE_KEY);
  }
}

export default function ProjectsPage() {
  useGlobalShortcuts();
  const router = useRouter();
  const searchParams = useSearchParams();
  const nameInputRef = useRef<HTMLInputElement | null>(null);

  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [nameDraft, setNameDraft] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [openingProjectId, setOpeningProjectId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sortMode, setSortMode] = useState<ProjectSortMode>("recent");
  const [searchTerm, setSearchTerm] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [busyProjectAction, setBusyProjectAction] = useState<string | null>(null);
  const [deleteDialog, setDeleteDialog] = useState<DeleteDialogState | null>(null);

  const loadData = useCallback(async (signal?: AbortSignal) => {
    const projectPayload = await listProjects(signal);
    setProjects(projectPayload.projects ?? []);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        await loadData(controller.signal);
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          const message = getErrorMessage(cause, "Unexpected projects error.");
          setError(message);
          toast.error(message);
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [loadData]);

  useEffect(() => {
    if (searchParams.get("new") !== "1") {
      return;
    }
    const frame = window.requestAnimationFrame(() => {
      nameInputRef.current?.focus();
      nameInputRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [searchParams]);

  const sortedProjects = useMemo(() => {
    const items = [...projects];
    items.sort((left, right) => {
      if (sortMode === "name") {
        return left.name.localeCompare(right.name, undefined, { sensitivity: "base" });
      }
      if (sortMode === "size") {
        return getProjectSizeScore(right) - getProjectSizeScore(left);
      }
      return getTimestampValue(right.updated_at) - getTimestampValue(left.updated_at);
    });
    return items;
  }, [projects, sortMode]);

  const visibleProjects = useMemo(() => {
    const normalizedSearch = searchTerm.trim().toLowerCase();
    const fromTimestamp = fromDate ? new Date(`${fromDate}T00:00:00`).getTime() : null;
    const toTimestamp = toDate ? new Date(`${toDate}T23:59:59`).getTime() : null;
    return sortedProjects.filter((project) => {
      if (normalizedSearch && !project.name.toLowerCase().includes(normalizedSearch)) {
        return false;
      }
      const updatedAt = getTimestampValue(project.updated_at);
      if (fromTimestamp !== null && updatedAt < fromTimestamp) {
        return false;
      }
      if (toTimestamp !== null && updatedAt > toTimestamp) {
        return false;
      }
      return true;
    });
  }, [fromDate, searchTerm, sortedProjects, toDate]);

  const handleCreateProject = useCallback(async () => {
    const projectName = nameDraft.trim();
    if (!projectName) {
      setError("Project name is required.");
      return;
    }
    setCreating(true);
    setError(null);
    try {
      await createProject({
        name: projectName,
      });
      setNameDraft("");
      await loadData();
      toast.success("Project created.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected projects error.");
      setError(message);
      toast.error(message);
    } finally {
      setCreating(false);
    }
  }, [loadData, nameDraft]);

  const handleOpenProject = useCallback(
    async (projectId: string) => {
      setOpeningProjectId(projectId);
      setError(null);
      try {
        const payload = await loadProject(projectId);
        if (typeof window !== "undefined") {
          window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, payload.project.id);
        }
        router.push("/workspace");
      } catch (cause) {
        const message = getErrorMessage(cause, "Unexpected projects error.");
        setError(message);
        toast.error(message);
      } finally {
        setOpeningProjectId(null);
      }
    },
    [router],
  );

  const handleRenameStart = useCallback((project: ProjectRecord) => {
    setEditingProjectId(project.id);
    setRenameDraft(project.name);
  }, []);

  const handleRenameSave = useCallback(
    async (projectId: string) => {
      const nextName = renameDraft.trim();
      if (!nextName) {
        setError("Project name is required.");
        return;
      }
      const previousProjects = projects;
      setBusyProjectAction(`rename:${projectId}`);
      setError(null);
      setProjects((current) =>
        current.map((project) => (project.id === projectId ? { ...project, name: nextName } : project)),
      );
      setEditingProjectId(null);
      setRenameDraft("");
      try {
        const payload = await updateProject(projectId, { name: nextName });
        setProjects((current) => current.map((project) => (project.id === projectId ? payload.project : project)));
        toast.success("Project renamed.");
      } catch (cause) {
        setProjects(previousProjects);
        setEditingProjectId(projectId);
        setRenameDraft(nextName);
        const message = getErrorMessage(cause, "Unable to rename project.");
        setError(message);
        toast.error(message);
      } finally {
        setBusyProjectAction(null);
      }
    },
    [projects, renameDraft],
  );

  const handleDuplicateProject = useCallback(async (projectId: string) => {
    setBusyProjectAction(`duplicate:${projectId}`);
    setError(null);
    try {
      const payload = await duplicateProject(projectId);
      setProjects((current) => [payload.project, ...current]);
      toast.success("Project duplicated.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to duplicate project.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyProjectAction(null);
    }
  }, []);

  const handleArchiveProject = useCallback(async (projectId: string) => {
    setBusyProjectAction(`archive:${projectId}`);
    setError(null);
    try {
      await archiveProject(projectId);
      clearPersistedProjectSelection(projectId);
      setProjects((current) => current.filter((project) => project.id !== projectId));
      toast.success("Project archived.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to archive project.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyProjectAction(null);
    }
  }, []);

  const handleDeleteProject = useCallback((projectId: string, projectName: string) => {
    setDeleteDialog({ id: projectId, name: projectName });
  }, []);

  const confirmDeleteProject = useCallback(async () => {
    if (!deleteDialog) {
      return;
    }
    const projectId = deleteDialog.id;
    setBusyProjectAction(`delete:${projectId}`);
    setError(null);
    try {
      await deleteProject(projectId);
      removeProjectSessionBindings(projectId);
      clearPersistedProjectSelection(projectId);
      setProjects((current) => current.filter((project) => project.id !== projectId));
      toast.success("Project deleted.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to delete project.");
      setError(message);
      toast.error(message);
    } finally {
      setDeleteDialog(null);
      setBusyProjectAction(null);
    }
  }, [deleteDialog]);

  const handleExportProject = useCallback(async (projectId: string) => {
    setBusyProjectAction(`export:${projectId}`);
    setError(null);
    try {
      const payload = await exportProjectBundle(projectId);
      if (typeof window !== "undefined") {
        window.open(payload.download_url, "_blank", "noopener,noreferrer");
      }
      toast.success("Project export started.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to export project.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyProjectAction(null);
    }
  }, []);

  return (
    <RequireForgeName>
      <main className="route-shell app-bg">
      <AppHeader
        title="Projects"
        subtitle="Create, load, and switch between saved workspace projects."
        backLink={{ href: "/workspace", label: "Back" }}
      />

      <section className="route-content route-content--scrollable">
        {error && <p className="route-error">{error}</p>}

        <section className="route-card">
          <div className="route-grid-2">
            <label className="route-field">
              <span className="route-label">Search projects</span>
              <input
                className="route-input"
                onChange={(event) => setSearchTerm(event.target.value)}
                placeholder="Search by name"
                type="search"
                value={searchTerm}
              />
            </label>
            <label className="route-field project-sort-field">
              <span className="route-label">Sort by</span>
              <select
                className="route-select"
                onChange={(event) => setSortMode(event.target.value as ProjectSortMode)}
                value={sortMode}
              >
                <option value="recent">Recent</option>
                <option value="name">Name</option>
                <option value="size">Size</option>
              </select>
            </label>
            <label className="route-field">
              <span className="route-label">Updated after</span>
              <input
                className="route-input"
                onChange={(event) => setFromDate(event.target.value)}
                type="date"
                value={fromDate}
              />
            </label>
            <label className="route-field">
              <span className="route-label">Updated before</span>
              <input
                className="route-input"
                onChange={(event) => setToDate(event.target.value)}
                type="date"
                value={toDate}
              />
            </label>
          </div>
        </section>

        <section className="projects-grid">
          <article className="route-card route-stack project-card project-card--new">
            <span aria-hidden className="project-new-icon">
              +
            </span>
            <h2 className="route-card-title">New Project</h2>
            <p className="route-card-description">Create a new workspace project.</p>
            <input
              ref={nameInputRef}
              className="route-input"
              onChange={(event) => setNameDraft(event.target.value)}
              placeholder="Project name"
              type="text"
              value={nameDraft}
            />
            <button
              className="route-btn route-btn--primary"
              disabled={creating}
              onClick={() => void handleCreateProject()}
              type="button"
            >
              {creating ? "Creating..." : "Create project"}
            </button>
          </article>

          {isLoading ? (
            Array.from({ length: 3 }).map((_, index) => (
              <article className="route-card route-stack project-card route-skeleton--card" key={`project-skeleton-${index}`}>
                <div className="route-skeleton" style={{ height: 92 }} />
                <div className="route-skeleton route-skeleton--title" />
                <div className="route-inline">
                  <span className="route-skeleton route-skeleton--line" style={{ width: 88 }} />
                  <span className="route-skeleton route-skeleton--line" style={{ width: 110 }} />
                </div>
                <div className="route-skeleton route-skeleton--text" />
                <div className="route-skeleton route-skeleton--button" />
              </article>
            ))
          ) : (
            visibleProjects.map((project) => {
              const isRenaming = editingProjectId === project.id;
              const renameBusy = busyProjectAction === `rename:${project.id}`;
              const duplicateBusy = busyProjectAction === `duplicate:${project.id}`;
              const archiveBusy = busyProjectAction === `archive:${project.id}`;
              const deleteBusy = busyProjectAction === `delete:${project.id}`;
              const exportBusy = busyProjectAction === `export:${project.id}`;
              return (
                <article className="route-card route-stack project-card" key={project.id}>
                  <div aria-hidden className="project-card__preview">
                    <span>{project.name.slice(0, 1).toUpperCase() || "P"}</span>
                  </div>
                  {isRenaming ? (
                    <div className="route-inline">
                      <input
                        className="route-input"
                        onChange={(event) => setRenameDraft(event.target.value)}
                        value={renameDraft}
                      />
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        disabled={renameBusy}
                        onClick={() => void handleRenameSave(project.id)}
                        type="button"
                      >
                        {renameBusy ? "Saving..." : "Save"}
                      </button>
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        onClick={() => {
                          setEditingProjectId(null);
                          setRenameDraft("");
                        }}
                        type="button"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                      <h3 className="ui-block-title">{project.name}</h3>
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        onClick={() => handleRenameStart(project)}
                        title="Rename project"
                        type="button"
                      >
                        Rename
                      </button>
                    </div>
                  )}
                  <div className="route-inline">
                    <span className="route-chip">Project</span>
                    <span className="route-chip">{getProjectSizeScore(project)} saved signal{getProjectSizeScore(project) === 1 ? "" : "s"}</span>
                  </div>
                  <p className="route-empty">Updated {formatTimestamp(project.updated_at)}</p>
                  <div className="route-inline">
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={openingProjectId === project.id}
                      onClick={() => void handleOpenProject(project.id)}
                      type="button"
                    >
                      {openingProjectId === project.id ? "Loading..." : "Open in Workspace"}
                    </button>
                    <Link
                      className="route-btn route-btn--secondary route-btn--small"
                      href={`/projects/${project.id}/settings`}
                    >
                      Settings
                    </Link>
                  </div>
                  <div className="route-inline">
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={duplicateBusy}
                      onClick={() => void handleDuplicateProject(project.id)}
                      type="button"
                    >
                      {duplicateBusy ? "Duplicating..." : "Duplicate"}
                    </button>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={archiveBusy}
                      onClick={() => void handleArchiveProject(project.id)}
                      type="button"
                    >
                      {archiveBusy ? "Archiving..." : "Archive"}
                    </button>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={deleteBusy}
                      onClick={() => handleDeleteProject(project.id, project.name)}
                      type="button"
                    >
                      {deleteBusy ? "Deleting..." : "Delete"}
                    </button>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={exportBusy}
                      onClick={() => void handleExportProject(project.id)}
                      type="button"
                    >
                      {exportBusy ? "Exporting..." : "Export ZIP"}
                    </button>
                  </div>
                </article>
              );
            })
          )}
        </section>
        {!isLoading && visibleProjects.length === 0 && <p className="route-empty">No projects matched your filters.</p>}
      </section>
      <ConfirmDialog
        cancelLabel="Keep project"
        confirmLabel={busyProjectAction?.startsWith("delete:") ? "Deleting..." : "Delete project"}
        description={`This permanently deletes "${deleteDialog?.name || "Untitled project"}" and removes its saved sidebar bindings.`}
        isPending={Boolean(busyProjectAction?.startsWith("delete:"))}
        onCancel={() => setDeleteDialog(null)}
        onConfirm={() => void confirmDeleteProject()}
        open={deleteDialog !== null}
        title="Delete this project?"
        tone="danger"
      />
      </main>
    </RequireForgeName>
  );
}
