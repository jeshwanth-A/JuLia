"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import {
  archiveProject,
  createProject,
  deleteProject,
  duplicateProject,
  exportProjectBundle,
  listPlugins,
  listProjects,
  updateProject,
  type PluginRecord,
  type ProjectRecord,
} from "@/lib/api";
import {
  bindSessionToProject,
  getLastSessionForProject,
  getProjectForSession,
  getSessionIdsForProject,
  setLastSessionForProject,
} from "@/lib/projectSessionBindings";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

import { useWorkspaceState } from "./WorkspaceStateContext";

type ProjectSortMode = "recent" | "name" | "size";

interface DeleteDialogState {
  id: string;
  name: string;
  mode: "archive" | "delete";
}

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

function getTimestampValue(value: string): number {
  const parsed = new Date(value).getTime();
  return Number.isFinite(parsed) ? parsed : 0;
}

function getProjectSizeScore(project: ProjectRecord): number {
  return Object.keys(project.parameters ?? {}).length + Object.keys(project.state ?? {}).length;
}

function formatThreshold(value: string): string {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return "No alert";
  }
  return `$${parsed.toFixed(2)}`;
}

export function ProjectHubTab() {
  const searchParams = useSearchParams();
  const handledProjectSettingsQueryRef = useRef<string | null>(null);
  const {
    state: { currentProjectId },
    setCurrentProjectId,
    setSidebarTab,
  } = useWorkspaceState();
  const {
    state: openCode,
    createSession,
    selectSession,
  } = useOpenCodeContext();

  const nameInputRef = useRef<HTMLInputElement | null>(null);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [nameDraft, setNameDraft] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortMode, setSortMode] = useState<ProjectSortMode>("recent");
  const [searchTerm, setSearchTerm] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [busyProjectAction, setBusyProjectAction] = useState<string | null>(null);
  const [deleteDialog, setDeleteDialog] = useState<DeleteDialogState | null>(null);

  const [settingsProjectId, setSettingsProjectId] = useState<string | null>(null);
  const [settingsColor, setSettingsColor] = useState("");
  const [settingsBudgetThreshold, setSettingsBudgetThreshold] = useState("");
  const [settingsPackages, setSettingsPackages] = useState<string[]>([]);
  const [settingsSaving, setSettingsSaving] = useState(false);

  const loadData = useCallback(async (signal?: AbortSignal) => {
    const [projectPayload, pluginPayload] = await Promise.all([
      listProjects(signal),
      listPlugins(signal).catch(() => ({ plugins: [] })),
    ]);
    setProjects(projectPayload.projects ?? []);
    setPlugins(pluginPayload.plugins ?? []);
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

  useEffect(() => {
    if (searchParams.get("projectSettings") !== "1") {
      return;
    }
    const projectId = searchParams.get("projectId")?.trim();
    if (!projectId || handledProjectSettingsQueryRef.current === projectId) {
      return;
    }
    const project = projects.find((item) => item.id === projectId);
    if (!project) {
      return;
    }
    handledProjectSettingsQueryRef.current = projectId;
    setSettingsProjectId(project.id);
    const state = project.state ?? {};
    setSettingsColor(typeof state.color === "string" ? state.color : "");
    setSettingsBudgetThreshold(typeof state.budget_threshold === "number" ? String(state.budget_threshold) : "");
    setSettingsPackages(
      Array.isArray(state.active_packages)
        ? state.active_packages.map((value) => String(value)).filter(Boolean)
        : [],
    );
  }, [projects, searchParams]);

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

  const ensureProjectSession = useCallback(async (project: ProjectRecord) => {
    const knownSessionIds = getSessionIdsForProject(project.id);
    const preferredSessionId = getLastSessionForProject(project.id) ?? knownSessionIds[0] ?? "";
    const preferredSession = (preferredSessionId
      ? openCode.sessions.find((session) => session.id === preferredSessionId)
      : undefined) ?? openCode.sessions.find((session) => knownSessionIds.includes(session.id));

    if (preferredSession) {
      setLastSessionForProject(project.id, preferredSession.id);
      if (preferredSession.id !== openCode.session?.id) {
        await selectSession(preferredSession.id);
      }
      return;
    }

    const activeSessionId = openCode.session?.id ?? null;
    const activeSessionProject = activeSessionId ? getProjectForSession(activeSessionId) : null;
    if (activeSessionId && !activeSessionProject) {
      bindSessionToProject(project.id, activeSessionId);
      setLastSessionForProject(project.id, activeSessionId);
      return;
    }

    const created = await createSession(project.name);
    bindSessionToProject(project.id, created.id);
    setLastSessionForProject(project.id, created.id);
  }, [createSession, openCode.session?.id, openCode.sessions, selectSession]);

  const handleOpenProject = useCallback(async (project: ProjectRecord) => {
    setBusyProjectAction(`open:${project.id}`);
    setError(null);
    try {
      setCurrentProjectId(project.id);
      await ensureProjectSession(project);
      setSidebarTab("sessions");
      toast.success("Project opened in workspace.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Failed to switch project.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyProjectAction(null);
    }
  }, [ensureProjectSession, setCurrentProjectId, setSidebarTab]);

  const handleCreateProject = useCallback(async () => {
    const projectName = nameDraft.trim();
    if (!projectName) {
      setError("Project name is required.");
      return;
    }
    setBusyProjectAction("create");
    setError(null);
    try {
      const payload = await createProject({ name: projectName });
      setProjects((current) => [payload.project, ...current]);
      setNameDraft("");
      toast.success("Project created.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unexpected projects error.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyProjectAction(null);
    }
  }, [nameDraft]);

  const handleRenameStart = useCallback((project: ProjectRecord) => {
    setEditingProjectId(project.id);
    setRenameDraft(project.name);
  }, []);

  const handleRenameSave = useCallback(async (projectId: string) => {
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
  }, [projects, renameDraft]);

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

  const handleArchiveProject = useCallback((projectId: string, projectName: string) => {
    setDeleteDialog({ id: projectId, name: projectName, mode: "archive" });
  }, []);

  const handleDeleteProject = useCallback((projectId: string, projectName: string) => {
    setDeleteDialog({ id: projectId, name: projectName, mode: "delete" });
  }, []);

  const confirmDeleteProject = useCallback(async () => {
    if (!deleteDialog) {
      return;
    }
    const projectId = deleteDialog.id;
    setBusyProjectAction(`${deleteDialog.mode}:${projectId}`);
    setError(null);
    try {
      if (deleteDialog.mode === "delete") {
        await deleteProject(projectId);
      } else {
        await archiveProject(projectId);
      }
      setProjects((current) => current.filter((project) => project.id !== projectId));
      if (currentProjectId === projectId) {
        setCurrentProjectId(null);
      }
      toast.success(deleteDialog.mode === "delete" ? "Project deleted." : "Project archived.");
    } catch (cause) {
      const message = getErrorMessage(
        cause,
        deleteDialog.mode === "delete" ? "Unable to delete project." : "Unable to archive project.",
      );
      setError(message);
      toast.error(message);
    } finally {
      setDeleteDialog(null);
      setBusyProjectAction(null);
    }
  }, [currentProjectId, deleteDialog, setCurrentProjectId]);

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

  const handleOpenSettings = useCallback((project: ProjectRecord) => {
    const state = project.state ?? {};
    setSettingsProjectId(project.id);
    setSettingsColor(typeof state.color === "string" ? state.color : "");
    setSettingsBudgetThreshold(typeof state.budget_threshold === "number" ? String(state.budget_threshold) : "");
    setSettingsPackages(
      Array.isArray(state.active_packages)
        ? state.active_packages.map((value) => String(value)).filter(Boolean)
        : [],
    );
  }, []);

  const handleSaveProjectSettings = useCallback(async (closeOnSave = true) => {
    if (!settingsProjectId) {
      return;
    }
    const project = projects.find((item) => item.id === settingsProjectId);
    if (!project) {
      return;
    }

    setSettingsSaving(true);
    setError(null);
    const parsedThreshold = Number.parseFloat(settingsBudgetThreshold);
    const nextState = {
      ...project.state,
      budget_threshold: Number.isFinite(parsedThreshold) && parsedThreshold > 0 ? parsedThreshold : null,
      active_packages: settingsPackages,
      color: settingsColor || undefined,
    };

    try {
      const payload = await updateProject(project.id, { state: nextState });
      setProjects((current) => current.map((item) => (item.id === project.id ? payload.project : item)));
      toast.success("Project setup saved.");
      if (closeOnSave) {
        setSettingsProjectId(null);
      }
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to save project setup.");
      setError(message);
      toast.error(message);
    } finally {
      setSettingsSaving(false);
    }
  }, [projects, settingsBudgetThreshold, settingsPackages, settingsColor, settingsProjectId]);

  const settingsProject = settingsProjectId
    ? projects.find((project) => project.id === settingsProjectId) ?? null
    : null;
  const availablePlugins = useMemo(
    () => [...plugins].sort((left, right) => left.name.localeCompare(right.name, undefined, { sensitivity: "base" })),
    [plugins],
  );

  return (
    <>
      <div className="route-stack" style={{ padding: 12 }}>
        {error ? <p className="route-error">{error}</p> : null}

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
              <input className="route-input" onChange={(event) => setFromDate(event.target.value)} type="date" value={fromDate} />
            </label>
            <label className="route-field">
              <span className="route-label">Updated before</span>
              <input className="route-input" onChange={(event) => setToDate(event.target.value)} type="date" value={toDate} />
            </label>
          </div>
        </section>

        <section className="projects-grid">
          <article className="route-card route-stack project-card project-card--new">
            <span aria-hidden className="project-new-icon">+</span>
            <h2 className="route-card-title">New Project</h2>
            <p className="route-card-description">Create a new workspace project without leaving the right rail.</p>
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
              disabled={busyProjectAction === "create"}
              onClick={() => void handleCreateProject()}
              type="button"
            >
              {busyProjectAction === "create" ? "Creating..." : "Create project"}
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
              const openBusy = busyProjectAction === `open:${project.id}`;
              return (
                <article className="route-card route-stack project-card" key={project.id}>
                  <div
                    aria-hidden
                    className="project-card__preview"
                    style={{ backgroundColor: (project.state && typeof project.state === "object" && "color" in project.state && typeof project.state.color === "string") ? project.state.color : "var(--app-surface-muted)", cursor: "pointer", position: "relative" }}
                    onClick={() => handleOpenSettings(project)}
                    title="Edit project color"
                  >
                    <span>{project.name.slice(0, 1).toUpperCase() || "P"}</span>
                  </div>
                  {isRenaming ? (
                    <div className="route-inline">
                      <input className="route-input" onChange={(event) => setRenameDraft(event.target.value)} value={renameDraft} />
                      <button className="route-btn route-btn--secondary route-btn--small" disabled={renameBusy} onClick={() => void handleRenameSave(project.id)} type="button">
                        {renameBusy ? "Saving..." : "Save"}
                      </button>
                      <button className="route-btn route-btn--secondary route-btn--small" onClick={() => { setEditingProjectId(null); setRenameDraft(""); }} type="button">
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                      <h3 className="ui-block-title">{project.name}</h3>
                      <button className="route-btn route-btn--secondary route-btn--small" onClick={() => handleRenameStart(project)} title="Rename project" type="button">
                        Rename
                      </button>
                    </div>
                  )}
                  <div className="route-inline">
                    <span className="route-chip">{currentProjectId === project.id ? "Current" : "Project"}</span>
                    <span className="route-chip">{getProjectSizeScore(project)} saved signal{getProjectSizeScore(project) === 1 ? "" : "s"}</span>
                  </div>
                  <p className="route-empty">Updated {formatTimestamp(project.updated_at)}</p>
                  <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                    <button className="route-btn route-btn--secondary route-btn--small" disabled={openBusy} onClick={() => void handleOpenProject(project)} type="button">
                      {openBusy ? "Loading..." : "Open"}
                    </button>
                    <button className="route-btn route-btn--secondary route-btn--small" onClick={() => handleOpenSettings(project)} type="button">
                      Settings
                    </button>
                  </div>
                  <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                    <button className="route-btn route-btn--secondary route-btn--small" disabled={duplicateBusy} onClick={() => void handleDuplicateProject(project.id)} type="button">
                      {duplicateBusy ? "Duplicating..." : "Duplicate"}
                    </button>
                    <button className="route-btn route-btn--secondary route-btn--small" disabled={archiveBusy} onClick={() => handleArchiveProject(project.id, project.name)} type="button">
                      {archiveBusy ? "Archiving..." : "Archive"}
                    </button>
                    <button className="route-btn route-btn--secondary route-btn--small" disabled={deleteBusy} onClick={() => handleDeleteProject(project.id, project.name)} type="button">
                      {deleteBusy ? "Deleting..." : "Delete"}
                    </button>
                    <button className="route-btn route-btn--secondary route-btn--small" disabled={exportBusy} onClick={() => void handleExportProject(project.id)} type="button">
                      {exportBusy ? "Exporting..." : "Export ZIP"}
                    </button>
                  </div>
                </article>
              );
            })
          )}
        </section>
        {!isLoading && visibleProjects.length === 0 ? <p className="route-empty">No projects matched your filters.</p> : null}
      </div>

      <ConfirmDialog
        cancelLabel="Keep project"
        confirmLabel={deleteDialog?.mode === "delete" ? "Delete project" : "Archive project"}
        description={
          deleteDialog?.mode === "delete"
            ? `This permanently deletes "${deleteDialog?.name || "Untitled project"}".`
            : `This archives "${deleteDialog?.name || "Untitled project"}" and removes it from active workspace lists.`
        }
        isPending={Boolean(busyProjectAction?.startsWith("delete:") || busyProjectAction?.startsWith("archive:"))}
        onCancel={() => setDeleteDialog(null)}
        onConfirm={() => void confirmDeleteProject()}
        open={deleteDialog !== null}
        title={deleteDialog?.mode === "delete" ? "Delete this project?" : "Archive this project?"}
        tone="danger"
      />

      {settingsProject ? (
        <div className="overlay-backdrop" onClick={() => setSettingsProjectId(null)} style={{ display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100 }}>
          <aside
            aria-label="Project settings"
            aria-modal="true"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
            style={{
              width: "min(980px, 94vw)",
              height: "min(860px, 90vh)",
              background: "var(--app-surface)",
              border: "1px solid var(--app-border-strong, var(--app-border))",
              overflowY: "auto",
              padding: "1rem",
            }}
          >
            <div className="route-stack">
              <section className="route-card">
                <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
                  <div className="route-stack" style={{ gap: 6 }}>
                    <span className="route-label">Project Setup</span>
                    <h2 className="route-card-title" style={{ marginBottom: 0 }}>{settingsProject.name}</h2>
                    <p className="route-copy" style={{ margin: 0 }}>
                      Policies, default packages, and alert thresholds for this project.
                    </p>
                  </div>
                  <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setSettingsProjectId(null)} type="button">
                    Close
                  </button>
                </div>
              </section>

              <section className="route-grid-3">
                <article className="route-card route-stack">
                  <span className="route-label">Budget alert</span>
                  <h2 className="route-card-title" style={{ marginBottom: 0 }}>{formatThreshold(settingsBudgetThreshold)}</h2>
                  <p className="route-empty">Warn the team before this project burns through its account allocation.</p>
                </article>
                <article className="route-card route-stack">
                  <span className="route-label">Default packages</span>
                  <h2 className="route-card-title" style={{ marginBottom: 0 }}>{settingsPackages.length}</h2>
                  <p className="route-empty">Packages auto-enabled when this project is loaded.</p>
                </article>
                <article className="route-card route-stack">
                  <span className="route-label">Project state</span>
                  <h2 className="route-card-title" style={{ marginBottom: 0 }}>{settingsProject.archived_at ? "Archived" : "Active"}</h2>
                  <p className="route-empty">Updated {formatTimestamp(settingsProject.updated_at)}</p>
                </article>
              </section>

              <section className="route-card route-stack">
                <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                  <div className="route-stack" style={{ gap: 6 }}>
                    <h2 className="route-card-title">Project color</h2>
                    <p className="route-copy" style={{ margin: 0 }}>
                      Choose a color to distinguish this project in the hub.
                    </p>
                  </div>
                  <div style={{ width: 32, height: 32, borderRadius: "50%", background: settingsColor || "var(--app-surface-muted)", border: "1px solid var(--app-border)" }} />
                </div>

                <label className="route-field">
                  <span className="route-label">Color (Hex)</span>
                  <div className="route-inline" style={{ gap: 8 }}>
                    <input
                      className="route-input"
                      type="color"
                      onChange={(event) => setSettingsColor(event.target.value)}
                      value={settingsColor || "#888888"}
                      style={{ width: 48, padding: 0, height: 36 }}
                    />
                    <input
                      className="route-input"
                      onChange={(event) => setSettingsColor(event.target.value)}
                      placeholder="#888888"
                      type="text"
                      value={settingsColor}
                      style={{ flex: 1 }}
                    />
                    <button className="route-btn route-btn--primary" disabled={settingsSaving} onClick={() => void handleSaveProjectSettings(false)} type="button">
                      {settingsSaving ? "..." : "Save Color"}
                    </button>
                  </div>
                </label>
              </section>

              <section className="route-card route-stack">
                <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                  <div className="route-stack" style={{ gap: 6 }}>
                    <h2 className="route-card-title">Budget policy</h2>
                    <p className="route-copy" style={{ margin: 0 }}>
                      Set an internal warning threshold for this project. Leave blank to rely only on account-wide caps.
                    </p>
                  </div>
                  <span className="route-chip">{formatThreshold(settingsBudgetThreshold)}</span>
                </div>

                <label className="route-field">
                  <span className="route-label">Threshold in USD</span>
                  <input
                    className="route-input"
                    inputMode="decimal"
                    min="0"
                    onChange={(event) => setSettingsBudgetThreshold(event.target.value)}
                    placeholder="50.00"
                    step="0.01"
                    type="number"
                    value={settingsBudgetThreshold}
                  />
                </label>
              </section>

              <section className="route-card route-stack">
                <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                  <div className="route-stack" style={{ gap: 6 }}>
                    <h2 className="route-card-title">Default package stack</h2>
                    <p className="route-copy" style={{ margin: 0 }}>
                      Choose which installed marketplace packages should light up by default whenever this project is loaded.
                    </p>
                  </div>
                  <span className="route-chip">{settingsPackages.length} selected</span>
                </div>

                {availablePlugins.length === 0 ? (
                  <p className="route-empty">No packages are installed yet for this account.</p>
                ) : (
                  <div className="route-grid-2">
                    {availablePlugins.map((plugin) => {
                      const selected = settingsPackages.includes(plugin.id);
                      return (
                        <button
                          aria-pressed={selected}
                          className="route-card route-stack"
                          key={plugin.id}
                          onClick={() =>
                            setSettingsPackages((current) =>
                              current.includes(plugin.id)
                                ? current.filter((value) => value !== plugin.id)
                                : [...current, plugin.id],
                            )
                          }
                          style={{
                            cursor: "pointer",
                            textAlign: "left",
                            padding: 18,
                            borderColor: selected
                              ? "color-mix(in srgb, var(--app-accent) 50%, var(--app-border) 50%)"
                              : undefined,
                            background: selected
                              ? "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface) 90%)"
                              : undefined,
                          }}
                          type="button"
                        >
                          <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
                            <div className="route-stack" style={{ gap: 4 }}>
                              <strong>{plugin.name}</strong>
                              <span className="route-empty">{plugin.description || plugin.id}</span>
                            </div>
                            <span className="route-chip">{selected ? "Enabled" : "Off"}</span>
                          </div>
                          <div className="route-inline">
                            <span className="route-chip">{plugin.type}</span>
                            <span className="route-chip">{plugin.version || "v1"}</span>
                            {plugin.enabled ? <span className="route-chip">Installed</span> : null}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </section>

              <section className="route-inline" style={{ justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
                <p className="route-copy" style={{ margin: 0 }}>
                  Changes stay scoped to this project. They do not overwrite global account or workspace defaults.
                </p>
                <button className="route-btn route-btn--primary" disabled={settingsSaving} onClick={() => void handleSaveProjectSettings()} type="button">
                  {settingsSaving ? "Saving..." : "Save project setup"}
                </button>
              </section>
            </div>
          </aside>
        </div>
      ) : null}
    </>
  );
}
