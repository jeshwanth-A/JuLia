"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { ArrowUpRight, Edit3, FolderOpen, Play, Plus, RefreshCw, Square, Terminal, Trash2, Eye, X } from "lucide-react";

import {
  createRun,
  deleteRun,
  executeRun,
  getRunStatus,
  listProjects,
  listRuns,
  stopRun,
  updateRun,
  type ProjectRecord,
  type RunExecuteResponse,
  type RunRecord,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { compareProjectsDefaultFirst, isDefaultSpaceProject } from "@/lib/workspaceProjects";

import { PROJECTS_CHANGED_EVENT, RUNS_CHANGED_EVENT } from "./WorkspaceEventContexts";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";

function labelProjectFolder(project: ProjectRecord): string {
  const projectName = String(project.name ?? "").trim();
  if (isDefaultSpaceProject(project)) {
    return "All Projects";
  }
  return projectName || "Untitled project";
}

function compareProjects(left: ProjectRecord, right: ProjectRecord): number {
  const defaultSort = compareProjectsDefaultFirst(left, right);
  if (defaultSort !== 0) return defaultSort;
  return left.name.localeCompare(right.name, undefined, { sensitivity: "base" });
}

function summarizeExecution(result: RunExecuteResponse): string {
  const stdout = String(result.stdout ?? "").trim();
  const stderr = String(result.stderr ?? "").trim();
  if (stdout && stderr) {
    return `${stdout}\n\n[stderr]\n${stderr}`;
  }
  if (stdout) return stdout;
  if (stderr) return stderr;
  if (result.status === "running") {
    return "Process is running...";
  }
  if (result.status === "blocked") {
    return result.error?.message || "Run is blocked by confirmation policy.";
  }
  if (result.status === "stopped") {
    return "Run stopped.";
  }
  if (result.status === "failed") {
    return result.error?.message || `Run failed${typeof result.exit_code === "number" ? ` with exit code ${result.exit_code}` : ""}.`;
  }
  return "Run completed.";
}

function snippetExecution(result: RunExecuteResponse): string {
  const prior = [result.stdout, result.stderr]
    .map((value) => String(value ?? "").replace(/\s+/g, " ").trim())
    .find(Boolean);
  if (prior) return prior;
  if (result.status === "running") {
    return "Running...";
  }
  return summarizeExecution(result).replace(/\s+/g, " ").trim();
}

export function RunsPanel({ projectId }: { projectId?: string | null }) {
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(projectId ?? null);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Overlay state
  const [overlayRun, setOverlayRun] = useState<RunRecord | null>(null);
  const [overlayMode, setOverlayMode] = useState<"view" | "edit">("view");
  const [executingIds, setExecutingIds] = useState<Record<string, true>>({});
  const [lastExecution, setLastExecution] = useState<Record<string, RunExecuteResponse>>({});
  const [runFilter, setRunFilter] = useState("");

  // Create form state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [createName, setCreateName] = useState("");
  const [createCommand, setCreateCommand] = useState("");
  const [creating, setCreating] = useState(false);

  // Edit form state
  const [editName, setEditName] = useState("");
  const [editCommand, setEditCommand] = useState("");

  const runtimeMode = useForgeRuntimeMode();

  const defaultSpaceProject = useMemo(
    () => projects.find((project) => isDefaultSpaceProject(project)) ?? null,
    [projects],
  );

  const nonDefaultProjects = useMemo(
    () => projects.filter((project) => !isDefaultSpaceProject(project)),
    [projects],
  );

  const isAllView = !selectedProjectId || Boolean(defaultSpaceProject?.id && selectedProjectId === defaultSpaceProject.id);

  const currentProject = useMemo(() => {
    if (isAllView) {
      return defaultSpaceProject;
    }
    return projects.find((project) => project.id === selectedProjectId) ?? null;
  }, [defaultSpaceProject, isAllView, projects, selectedProjectId]);

  const currentProjectLabel = isAllView
    ? "All Projects"
    : (currentProject ? labelProjectFolder(currentProject) : "this project");

  const createTargetProjectId = isAllView ? (defaultSpaceProject?.id ?? null) : (selectedProjectId ?? null);

  const scopedRuns = useMemo(
    () =>
      runs
        .filter((run) => isAllView || String(run.project_id ?? "").trim() === selectedProjectId)
        .sort((left, right) => right.updated_at.localeCompare(left.updated_at)),
    [isAllView, runs, selectedProjectId],
  );

  const filteredRuns = useMemo(() => {
    const query = runFilter.trim().toLowerCase();
    if (!query) return scopedRuns;
    return scopedRuns.filter((run) => {
      return run.name.toLowerCase().includes(query) || run.command.toLowerCase().includes(query);
    });
  }, [runFilter, scopedRuns]);

  const projectLabelById = useMemo(() => {
    const labels = new Map<string, string>();
    projects.forEach((project) => labels.set(project.id, labelProjectFolder(project)));
    return labels;
  }, [projects]);

  const projectButtons = useMemo(
    () => [
      {
        id: "__all__",
        label: "All Projects",
        project: defaultSpaceProject,
        isAll: true,
        count: runs.length,
      },
      ...nonDefaultProjects.map((project) => ({
        id: project.id,
        label: labelProjectFolder(project),
        project,
        isAll: false,
        count: runs.filter((run) => String(run.project_id ?? "").trim() === project.id).length,
      })),
    ],
    [defaultSpaceProject, nonDefaultProjects, runs],
  );

  const refreshRuns = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const projectPayload = await listProjects(signal);
      if (signal?.aborted) return;
      const rows = (projectPayload.projects ?? []).sort(compareProjects);
      setProjects(rows);
      if (rows.length === 0) {
        setRuns([]);
        setError(null);
        return;
      }
      const runPayloads = await Promise.all(
        rows.map((project) => listRuns({ projectId: project.id, signal })),
      );
      if (signal?.aborted) return;
      const fetchedRuns: RunRecord[] = [];
      const executions: Record<string, RunExecuteResponse> = {};
      runPayloads.forEach((payload, index) => {
        (payload.runs ?? []).forEach((run) => {
          const pid = run.project_id || rows[index]?.id || "";
          fetchedRuns.push({
            ...run,
            project_id: pid,
          });
          if (run.last_execution) {
            executions[run.run_id] = run.last_execution;
          }
        });
      });
      setRuns(fetchedRuns);
      setLastExecution((current) => ({ ...current, ...executions }));
      setError(null);
    } catch (cause) {
      if (!signal?.aborted) {
        setProjects([]);
        setRuns([]);
        setError(cause instanceof Error ? cause.message : "Failed to load runs.");
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setProjects([]);
    setRuns([]);
    void refreshRuns(controller.signal);
    return () => controller.abort();
  }, [refreshRuns, runtimeMode]);

  useEffect(() => {
    setSelectedProjectId(projectId ?? null);
  }, [projectId]);

  useEffect(() => {
    const handleChanged = () => {
      void refreshRuns();
    };
    window.addEventListener(RUNS_CHANGED_EVENT, handleChanged as EventListener);
    window.addEventListener(PROJECTS_CHANGED_EVENT, handleChanged as EventListener);
    return () => {
      window.removeEventListener(RUNS_CHANGED_EVENT, handleChanged as EventListener);
      window.removeEventListener(PROJECTS_CHANGED_EVENT, handleChanged as EventListener);
    };
  }, [refreshRuns]);

  // Periodic polling for active running tasks
  useEffect(() => {
    const activeRuns = runs.filter((run) => {
      const exec = lastExecution[run.run_id];
      return exec?.status === "running" && Boolean(exec.process_id);
    });
    if (activeRuns.length === 0) return;

    const interval = setInterval(async () => {
      for (const run of activeRuns) {
        const ownerPid = String(run.project_id ?? "").trim();
        if (!ownerPid) continue;
        try {
          const status = await getRunStatus(run.run_id, { projectId: ownerPid });
          setLastExecution((current) => ({
            ...current,
            [run.run_id]: status,
          }));
        } catch {}
      }
    }, 1500);

    return () => clearInterval(interval);
  }, [lastExecution, runs]);

  const handleCreate = useCallback(async () => {
    const targetProjectId = String(createTargetProjectId ?? "").trim();
    if (!targetProjectId) {
      toast.error("Select a project before adding a run.");
      return;
    }
    if (!createName.trim()) {
      toast.error("Name is required.");
      return;
    }
    if (!createCommand.trim()) {
      toast.error("Command is required.");
      return;
    }
    setCreating(true);
    try {
      await createRun({
        project_id: targetProjectId,
        name: createName.trim(),
        command: createCommand.trim(),
      });
      setCreateName("");
      setCreateCommand("");
      setShowCreateForm(false);
      window.dispatchEvent(new CustomEvent(RUNS_CHANGED_EVENT));
      await refreshRuns();
      toast.success(`Added "${createName.trim()}".`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to add run.";
      toast.error(message);
    } finally {
      setCreating(false);
    }
  }, [createCommand, createName, createTargetProjectId, refreshRuns]);

  const handleOpenUrl = useCallback((url: string) => {
    if (!url) return;
    window.open(url, "_blank", "noopener,noreferrer");
  }, []);

  const handleExecute = useCallback(async (run: RunRecord, options?: { approveSetup?: boolean }) => {
    const ownerProjectId = String(run.project_id ?? "").trim();
    if (!ownerProjectId || !run.run_id) return;
    setOverlayRun(run);
    setOverlayMode("view");
    setExecutingIds((current) => ({ ...current, [run.run_id]: true }));
    setLastExecution((current) => ({
      ...current,
      [run.run_id]: {
        schema: "forge_run_execute_v1",
        run_id: run.run_id,
        project_id: ownerProjectId,
        status: "running",
        stdout: current[run.run_id]?.stdout,
        stderr: current[run.run_id]?.stderr,
      },
    }));
    try {
      const response = await executeRun(run.run_id, {
        project_id: ownerProjectId,
        timeout_seconds: 300,
        approve_setup: options?.approveSetup,
      });
      setLastExecution((current) => ({ ...current, [run.run_id]: response }));
      if (response.url) {
        handleOpenUrl(response.url);
      }
      if (response.reused_existing) {
        toast.success(`${run.name} already running — opened.`);
      } else if (response.status === "completed") {
        toast.success(`${run.name} completed.`);
      } else if (response.status === "blocked") {
        toast.info(
          response.setup_needed
            ? `${run.name} needs dependencies installed.`
            : `${run.name} needs approval.`,
        );
      } else if (response.status === "running") {
        toast.info(`${run.name} is running.`);
      } else {
        toast.error(`${run.name} failed.`);
      }
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to execute run.";
      setLastExecution((current) => ({
        ...current,
        [run.run_id]: {
          schema: "forge_run_execute_v1",
          run_id: run.run_id,
          project_id: ownerProjectId,
          status: "failed",
          stderr: message,
        },
      }));
      toast.error(message);
    } finally {
      setExecutingIds((current) => {
        const next = { ...current };
        delete next[run.run_id];
        return next;
      });
    }
  }, [handleOpenUrl]);

  const handleStop = useCallback(async (run: RunRecord) => {
    const ownerProjectId = String(run.project_id ?? "").trim();
    if (!ownerProjectId || !run.run_id) return;
    try {
      const response = await stopRun(run.run_id, { project_id: ownerProjectId });
      setLastExecution((current) => ({ ...current, [run.run_id]: response }));
      setExecutingIds((current) => {
        const next = { ...current };
        delete next[run.run_id];
        return next;
      });
      toast.success(`${run.name} stopped.`);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to stop run.");
    }
  }, []);

  const handleView = useCallback((run: RunRecord) => {
    setOverlayRun(run);
    setOverlayMode("view");
    setEditName(run.name);
    setEditCommand(run.command);
  }, []);

  const handleStartEdit = useCallback(() => {
    if (!overlayRun) return;
    setEditName(overlayRun.name);
    setEditCommand(overlayRun.command);
    setOverlayMode("edit");
  }, [overlayRun]);

  const handleSaveEdit = useCallback(async () => {
    if (!overlayRun) return;
    try {
      const updated = await updateRun(overlayRun.run_id, {
        project_id: overlayRun.project_id,
        name: editName.trim(),
        command: editCommand.trim(),
      });
      setOverlayRun(updated);
      setOverlayMode("view");
      window.dispatchEvent(new CustomEvent(RUNS_CHANGED_EVENT));
      await refreshRuns();
      toast.success(`Updated "${updated.name}".`);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to update run.");
    }
  }, [editCommand, editName, overlayRun, refreshRuns]);

  const handleDelete = useCallback(async () => {
    if (!overlayRun) return;
    const name = overlayRun.name;
    try {
      await deleteRun(overlayRun.run_id, { projectId: overlayRun.project_id });
      setOverlayRun(null);
      window.dispatchEvent(new CustomEvent(RUNS_CHANGED_EVENT));
      await refreshRuns();
      toast.success(`Deleted "${name}".`);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to delete run.");
    }
  }, [overlayRun, refreshRuns]);

  const closeOverlay = useCallback(() => {
    setOverlayRun(null);
    setOverlayMode("view");
  }, []);

  useEffect(() => {
    if (!overlayRun) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      closeOverlay();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [closeOverlay, overlayRun]);

  const overlayExecution = overlayRun ? lastExecution[overlayRun.run_id] ?? null : null;
  const overlayExecuting = overlayRun ? Boolean(executingIds[overlayRun.run_id]) : false;

  return (
    <div className="context-tab-scroll-wrap runs-panel">
      <div className="runs-panel__header">
        <div>
          <div className="text-sm font-semibold text-app-text">Run</div>
          <div className="text-xs text-app-text-muted">
            Terminal commands with venv resolution, start/stop controls, and browser open.
          </div>
        </div>
        <div className="route-inline" style={{ gap: 8 }}>
          <button
            aria-label={creating ? "Adding run" : "Add run"}
            className="context-toolbar__button context-toolbar__button--action runs-panel__add-button"
            disabled={!createTargetProjectId || creating}
            onClick={() => setShowCreateForm((current) => !current)}
            title="Add run"
            type="button"
          >
            <Plus aria-hidden="true" size={14} />
          </button>
          <button
            className="context-toolbar__button context-toolbar__button--action"
            onClick={() => void refreshRuns()}
            type="button"
          >
            <RefreshCw aria-hidden="true" size={14} />
            Refresh
          </button>
        </div>
      </div>

      {showCreateForm ? (
        <div className="runs-panel__create-form">
          <input
            className="runs-panel__input"
            disabled={creating}
            onChange={(e) => setCreateName(e.target.value)}
            placeholder="Run name"
            type="text"
            value={createName}
          />
          <textarea
            className="runs-panel__input runs-panel__textarea"
            disabled={creating}
            onChange={(e) => setCreateCommand(e.target.value)}
            placeholder="Command (runs in the project directory, e.g. python server.py or npm run dev)"
            rows={3}
            value={createCommand}
          />
          <div className="runs-panel__create-row">
            <button
              className="route-btn route-btn--primary route-btn--small"
              disabled={creating || !createName.trim() || !createCommand.trim()}
              onClick={() => void handleCreate()}
              type="button"
            >
              {creating ? "Adding..." : "Add"}
            </button>
            <button
              className="route-btn route-btn--secondary route-btn--small"
              disabled={creating}
              onClick={() => setShowCreateForm(false)}
              type="button"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      <div className="runs-panel__scope">
        <input
          aria-label="Filter runs"
          className="runs-panel__input runs-panel__filter"
          onChange={(e) => setRunFilter(e.target.value)}
          placeholder="Filter name or command"
          type="search"
          value={runFilter}
        />
        {loading && projectButtons.length === 0 ? (
          <span className="route-empty">Loading projects...</span>
        ) : null}
        {projectButtons.map((entry, index) => (
          <Fragment key={entry.id}>
            {index > 0 ? <span aria-hidden="true" className="files-panel__project-divider">|</span> : null}
            <button
              aria-pressed={entry.isAll ? isAllView : (!isAllView && currentProject?.id === entry.id)}
              className={`route-btn route-btn--small flex items-center justify-center gap-1.5 ${(entry.isAll ? isAllView : (!isAllView && currentProject?.id === entry.id)) ? "route-btn--primary" : "route-btn--secondary"}`}
              onClick={() => setSelectedProjectId(entry.isAll ? (defaultSpaceProject?.id ?? null) : entry.id)}
              type="button"
            >
              <FolderOpen aria-hidden="true" size={14} />
              <span>{entry.label}</span>
              <span className="route-chip">{entry.count}</span>
            </button>
          </Fragment>
        ))}
      </div>

      {loading ? (
        <div className="px-3 py-4 text-sm text-app-text-muted">Loading runs...</div>
      ) : error ? (
        <div className="px-3 py-4 text-sm text-[var(--app-error)]">{error}</div>
      ) : filteredRuns.length === 0 ? (
        <div className="runs-panel__empty">
          <p>
            {scopedRuns.length === 0
              ? `No runs in ${currentProjectLabel}.`
              : `No runs match “${runFilter.trim()}”.`}
          </p>
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <button
              className="route-btn route-btn--primary route-btn--small"
              disabled={!createTargetProjectId || creating}
              onClick={() => setShowCreateForm(true)}
              type="button"
            >
              <Plus aria-hidden="true" size={14} />
              Add run
            </button>
          </div>
        </div>
      ) : (
        <div className="runs-panel__list">
          {filteredRuns.map((run) => {
            const ownerLabel = projectLabelById.get(String(run.project_id ?? "").trim()) ?? "Project";
            const execution = lastExecution[run.run_id];
            const isExecuting = Boolean(executingIds[run.run_id]);
            const isOurProcess =
              execution?.status === "running" && Boolean(execution.process_id);
            const isRunning = isOurProcess || isExecuting;
            const status = execution?.reused_existing
              ? "running"
              : isRunning
                ? "running"
                : execution?.status;
            const targetUrl = execution?.url;
            return (
              <div className="runs-panel__row" key={run.run_id}>
                <div className="runs-panel__row-info">
                  <Terminal aria-hidden="true" size={14} />
                  <div className="runs-panel__row-copy">
                    <strong>{run.name}</strong>
                    <span>
                      {isAllView ? `${ownerLabel} · ` : ""}
                      {run.command}
                    </span>
                    {execution ? (
                      <span className="runs-panel__row-snippet" title={snippetExecution(execution)}>
                        {snippetExecution(execution)}
                      </span>
                    ) : null}
                  </div>
                  <span className="route-chip">terminal</span>
                  {status ? (
                    <span className={`runs-panel__status runs-panel__status--${status}`}>{status}</span>
                  ) : null}
                </div>
                <div className="runs-panel__row-actions">
                  {isRunning ? (
                    <button
                      aria-label={`Stop ${run.name}`}
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={() => void handleStop(run)}
                      title="Stop command"
                      type="button"
                    >
                      <Square aria-hidden="true" size={12} />
                      Stop
                    </button>
                  ) : (
                    <button
                      aria-label={`Run ${run.name}`}
                      className="route-btn route-btn--primary route-btn--small"
                      disabled={isExecuting}
                      onClick={() => void handleExecute(run)}
                      title="Run command"
                      type="button"
                    >
                      <Play aria-hidden="true" size={12} />
                      {isExecuting ? "Starting..." : "Run"}
                    </button>
                  )}
                  {targetUrl ? (
                    <button
                      aria-label={`Open ${run.name} in browser`}
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={() => handleOpenUrl(targetUrl)}
                      title={`Open ${targetUrl}`}
                      type="button"
                    >
                      <ArrowUpRight aria-hidden="true" size={12} />
                      Open
                    </button>
                  ) : null}
                  <button
                    aria-label={`View ${run.name}`}
                    className="route-btn route-btn--secondary route-btn--small"
                    onClick={() => handleView(run)}
                    title="View run details"
                    type="button"
                  >
                    <Eye aria-hidden="true" size={12} />
                    View
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Centered overlay modal */}
      {overlayRun ? (
        <div
          className="runs-panel__overlay-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              closeOverlay();
            }
          }}
        >
          <div
            aria-label="Run details"
            aria-modal="true"
            className="runs-panel__overlay-dialog"
            role="dialog"
          >
            <div className="runs-panel__overlay-body">
              {overlayMode === "edit" ? (
                <>
                  <div className="runs-panel__overlay-head">
                    <span className="route-chip">Edit Run</span>
                    <button
                      aria-label="Close run details"
                      className="runs-panel__overlay-close"
                      onClick={closeOverlay}
                      title="Close"
                      type="button"
                    >
                      <X aria-hidden="true" size={16} />
                    </button>
                  </div>
                  <div className="runs-panel__edit-form">
                    <label className="runs-panel__field">
                      <span className="text-xs text-app-text-muted">Name</span>
                      <input
                        className="runs-panel__input"
                        onChange={(e) => setEditName(e.target.value)}
                        type="text"
                        value={editName}
                      />
                    </label>
                    <label className="runs-panel__field">
                      <span className="text-xs text-app-text-muted">Command</span>
                      <textarea
                        className="runs-panel__input runs-panel__textarea"
                        onChange={(e) => setEditCommand(e.target.value)}
                        rows={4}
                        value={editCommand}
                      />
                    </label>
                    <div className="route-inline" style={{ gap: 8 }}>
                      <button
                        className="route-btn route-btn--primary route-btn--small"
                        disabled={!editName.trim() || !editCommand.trim()}
                        onClick={() => void handleSaveEdit()}
                        type="button"
                      >
                        Save
                      </button>
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        onClick={() => setOverlayMode("view")}
                        type="button"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <div className="runs-panel__overlay-head">
                    <div className="runs-panel__overlay-title">
                      <span className="route-chip">Run</span>
                      <strong>{overlayRun.name}</strong>
                    </div>
                    <button
                      aria-label="Close run details"
                      className="runs-panel__overlay-close"
                      onClick={closeOverlay}
                      title="Close"
                      type="button"
                    >
                      <X aria-hidden="true" size={16} />
                    </button>
                  </div>

                  <div className="runs-panel__overlay-meta">
                    <code className="runs-panel__command-display">{overlayRun.command}</code>
                    <div className="route-inline" style={{ gap: 8 }}>
                      <Terminal aria-hidden="true" size={14} />
                      <span className="route-chip">terminal · project directory</span>
                      {isAllView ? (
                        <span className="route-chip">
                          {projectLabelById.get(String(overlayRun.project_id ?? "").trim()) ?? "Project"}
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                    {overlayExecution?.status === "running" && overlayExecution.process_id ? (
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        onClick={() => void handleStop(overlayRun)}
                        type="button"
                      >
                        <Square aria-hidden="true" size={14} />
                        Stop
                      </button>
                    ) : (
                      <button
                        className="route-btn route-btn--primary route-btn--small"
                        disabled={overlayExecuting}
                        onClick={() => void handleExecute(overlayRun)}
                        type="button"
                      >
                        <Play aria-hidden="true" size={14} />
                        {overlayExecuting ? "Starting..." : "Run"}
                      </button>
                    )}
                    {overlayExecution?.setup_needed ? (
                      <button
                        className="route-btn route-btn--primary route-btn--small"
                        disabled={overlayExecuting}
                        onClick={() => void handleExecute(overlayRun, { approveSetup: true })}
                        title={overlayExecution.setup_command || "Install dependencies"}
                        type="button"
                      >
                        Install deps and run
                      </button>
                    ) : null}
                    {overlayExecution?.url ? (
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        onClick={() => handleOpenUrl(overlayExecution.url!)}
                        title={`Open ${overlayExecution.url}`}
                        type="button"
                      >
                        <ArrowUpRight aria-hidden="true" size={14} />
                        Open ({overlayExecution.url})
                      </button>
                    ) : null}
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={handleStartEdit}
                      type="button"
                    >
                      <Edit3 aria-hidden="true" size={14} />
                      Edit
                    </button>
                    <button
                      className="route-btn route-btn--secondary route-btn--small runs-panel__delete-btn"
                      onClick={() => void handleDelete()}
                      type="button"
                    >
                      <Trash2 aria-hidden="true" size={14} />
                      Delete
                    </button>
                  </div>

                  {overlayExecution ? (
                    <div
                      className={`runs-panel__result runs-panel__result--${overlayExecution.status}`}
                    >
                      <div className="runs-panel__result-head">
                        <span>
                          {overlayExecution.status === "running"
                            ? "Running"
                            : overlayExecution.status}
                        </span>
                        {typeof overlayExecution.exit_code === "number" ? (
                          <span>exit {overlayExecution.exit_code}</span>
                        ) : null}
                        {overlayExecution.process_id ? (
                          <span className="route-chip">PID {overlayExecution.process_id}</span>
                        ) : null}
                      </div>
                      <pre>{summarizeExecution(overlayExecution)}</pre>
                    </div>
                  ) : (
                    <p className="runs-panel__hint">
                      Press Run to execute this command and monitor output here.
                    </p>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
