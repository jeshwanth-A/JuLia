"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { FileCode2, FolderOpen, Play, Plus, RefreshCw } from "lucide-react";

import {
  createRuntimeFile,
  getRuntimeFileContent,
  listProjects,
  listRuntimeRunnableFiles,
  runRuntimeRunnableFile,
  type ProjectRecord,
  type RuntimeRunnableFileRecord,
  type RuntimeRunnableFileRunResponse,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { compareProjectsDefaultFirst, isDefaultSpaceProject } from "@/lib/workspaceProjects";

import { PROJECTS_CHANGED_EVENT, RIC_OPEN_FILE_EVENT, RUNTIME_FILES_CHANGED_EVENT } from "./WorkspaceEventContexts";
import { useWorkspaceState } from "./WorkspaceStateContext";

function normalizeLocation(value: string): string {
  return String(value || "").trim().replace(/\\+/g, "/").replace(/\/+/g, "/");
}

function fileNameForRecord(file: RuntimeRunnableFileRecord): string {
  const normalized = normalizeLocation(file.location);
  const parts = normalized.split("/").filter(Boolean);
  return parts[parts.length - 1] || file.title || file.runnable_file_id;
}

function directoryForRecord(file: RuntimeRunnableFileRecord): string {
  const normalized = normalizeLocation(file.location);
  const parts = normalized.split("/").filter(Boolean);
  if (parts.length <= 1) {
    return ".";
  }
  return parts.slice(0, -1).join("/");
}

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

function formatSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function summarizeRun(result: RuntimeRunnableFileRunResponse): string {
  const stdout = String(result.stdout ?? "").trim();
  const stderr = String(result.stderr ?? "").trim();
  if (result.status === "blocked") {
    return result.error?.message || "Run is blocked by confirmation policy.";
  }
  if (result.status === "failed") {
    return stderr || result.error?.message || `Run failed${typeof result.exit_code === "number" ? ` with exit code ${result.exit_code}` : ""}.`;
  }
  return stdout || stderr || "Run completed.";
}

function isHtmlRunnable(file: RuntimeRunnableFileRecord): boolean {
  return file.runner === "html" || file.extension === ".html" || file.extension === ".htm";
}

function buildSandboxedPreviewDocument(content: string): string {
  const fallback = content || "<!doctype html><html><body></body></html>";
  if (typeof DOMParser !== "function") {
    return fallback.replace(/<script[\s\S]*?<\/script>/gi, "");
  }
  const parser = new DOMParser();
  const document = parser.parseFromString(fallback, "text/html");
  document.querySelectorAll("script").forEach((node) => node.remove());
  document.querySelectorAll("*").forEach((node) => {
    Array.from(node.attributes).forEach((attribute) => {
      if (attribute.name.toLowerCase().startsWith("on")) {
        node.removeAttribute(attribute.name);
      }
    });
  });
  return `<!doctype html>${document.documentElement.outerHTML}`;
}

type HtmlPreviewState = {
  status: "loading" | "ready" | "failed";
  content?: string;
  message?: string;
};

const PROGRAM_TEMPLATES = [
  {
    label: "Python",
    extension: ".py",
    slug: "program",
    mediaType: "text/x-python",
    content: ["print(\"hello from Forge program\")", ""].join("\n"),
  },
  {
    label: "JavaScript",
    extension: ".js",
    slug: "script",
    mediaType: "text/javascript",
    content: ["console.log(\"hello from Forge program\");", ""].join("\n"),
  },
  {
    label: "HTML",
    extension: ".html",
    slug: "page",
    mediaType: "text/html",
    content: [
      "<!doctype html>",
      "<html>",
      "  <body>",
      "    <h1>Hello from Forge program</h1>",
      "  </body>",
      "</html>",
      "",
    ].join("\n"),
  },
  {
    label: "Command",
    extension: ".cmd",
    slug: "command",
    mediaType: "text/plain",
    content: ["@echo off", "echo hello from Forge program", ""].join("\r\n"),
  },
];

export function ProgramsPanel({ projectId }: { projectId?: string | null }) {
  const {
    state: { interactionProgramRequest },
    setInteractionProgramRequest,
    setResourceSubTab,
  } = useWorkspaceState();
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(projectId ?? null);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [runnableFiles, setRunnableFiles] = useState<RuntimeRunnableFileRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedRunnableId, setSelectedRunnableId] = useState<string | null>(null);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [templateMenuOpen, setTemplateMenuOpen] = useState(false);
  const [lastRunById, setLastRunById] = useState<Record<string, RuntimeRunnableFileRunResponse>>({});
  const [htmlPreviewById, setHtmlPreviewById] = useState<Record<string, HtmlPreviewState>>({});
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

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

  const sortedRunnableFiles = useMemo(
    () =>
      runnableFiles
        .filter((file) => isAllView || String(file.project_id ?? "").trim() === selectedProjectId)
        .sort((left, right) => right.updated_at.localeCompare(left.updated_at)),
    [isAllView, runnableFiles, selectedProjectId],
  );
  const selectedRunnable = sortedRunnableFiles.find((file) => file.runnable_file_id === selectedRunnableId) ?? sortedRunnableFiles[0] ?? null;

  const projectButtons = useMemo(
    () => [
      {
        id: "__all__",
        label: "All Projects",
        project: defaultSpaceProject,
        isAll: true,
        count: runnableFiles.length,
      },
      ...nonDefaultProjects.map((project) => ({
        id: project.id,
        label: labelProjectFolder(project),
        project,
        isAll: false,
        count: runnableFiles.filter((file) => String(file.project_id ?? "").trim() === project.id).length,
      })),
    ],
    [defaultSpaceProject, nonDefaultProjects, runnableFiles],
  );

  const projectLabelById = useMemo(() => {
    const labels = new Map<string, string>();
    projects.forEach((project) => labels.set(project.id, labelProjectFolder(project)));
    return labels;
  }, [projects]);

  const refreshRunnableFiles = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const projectPayload = await listProjects(signal);
      if (signal?.aborted) return;
      const rows = (projectPayload.projects ?? []).sort(compareProjects);
      setProjects(rows);
      if (rows.length === 0) {
        setRunnableFiles([]);
        setError(null);
        return;
      }
      const filePayloads = await Promise.all(
        rows.map((project) => listRuntimeRunnableFiles({ projectId: project.id, signal })),
      );
      if (signal?.aborted) return;
      setRunnableFiles(
        filePayloads.flatMap((payload, index) =>
          (payload.runnable_files ?? []).map((file) => ({
            ...file,
            project_id: file.project_id || rows[index]?.id || "",
          })),
        ),
      );
      setError(null);
    } catch (cause) {
      if (!signal?.aborted) {
        setProjects([]);
      setRunnableFiles([]);
        setError(cause instanceof Error ? cause.message : "Failed to load runnable files.");
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refreshRunnableFiles(controller.signal);
    return () => controller.abort();
  }, [refreshRunnableFiles]);

  useEffect(() => {
    setSelectedProjectId(projectId ?? null);
  }, [projectId]);

  useEffect(() => {
    const handleWorkspaceChanged = () => {
      void refreshRunnableFiles();
    };
    window.addEventListener(RUNTIME_FILES_CHANGED_EVENT, handleWorkspaceChanged as EventListener);
    window.addEventListener(PROJECTS_CHANGED_EVENT, handleWorkspaceChanged as EventListener);
    return () => {
      window.removeEventListener(RUNTIME_FILES_CHANGED_EVENT, handleWorkspaceChanged as EventListener);
      window.removeEventListener(PROJECTS_CHANGED_EVENT, handleWorkspaceChanged as EventListener);
    };
  }, [refreshRunnableFiles]);

  const handleOpenSource = useCallback((file: RuntimeRunnableFileRecord) => {
    if (typeof window === "undefined") {
      return;
    }
    setResourceSubTab("files");
    window.dispatchEvent(new CustomEvent(RIC_OPEN_FILE_EVENT, {
      detail: {
        path: file.location,
        file_id: file.file_id,
      },
    }));
  }, [setResourceSubTab]);

  const handleRun = useCallback(async (file: RuntimeRunnableFileRecord) => {
    const ownerProjectId = String(file.project_id ?? "").trim();
    if (!ownerProjectId || !file.runnable_file_id) {
      return;
    }
    setSelectedRunnableId(file.runnable_file_id);
    setRunningId(file.runnable_file_id);
    try {
      const response = await runRuntimeRunnableFile(file.runnable_file_id, {
        project_id: ownerProjectId,
        timeout_seconds: 300,
      });
      setLastRunById((current) => ({ ...current, [file.runnable_file_id]: response }));
      if (response.status === "completed") {
        toast.success(`${fileNameForRecord(file)} completed.`);
        if (isHtmlRunnable(file)) {
          setHtmlPreviewById((current) => ({
            ...current,
            [file.runnable_file_id]: { status: "loading", message: "Preparing preview..." },
          }));
          try {
            const content = await getRuntimeFileContent(file.file_id, { projectId: ownerProjectId });
            setHtmlPreviewById((current) => ({
              ...current,
              [file.runnable_file_id]: {
                status: "ready",
                content: buildSandboxedPreviewDocument(content.content ?? ""),
              },
            }));
          } catch (previewCause) {
            setHtmlPreviewById((current) => ({
              ...current,
              [file.runnable_file_id]: {
                status: "failed",
                message: previewCause instanceof Error ? previewCause.message : "Preview could not be loaded.",
              },
            }));
          }
        }
      } else if (response.status === "blocked") {
        toast.info(`${fileNameForRecord(file)} needs approval.`);
      } else {
        toast.error(`${fileNameForRecord(file)} failed.`);
      }
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to run file.";
      setLastRunById((current) => ({
        ...current,
        [file.runnable_file_id]: {
          schema: "runtime_runnable_file_run_v1",
          project_id: ownerProjectId,
          runnable_file_id: file.runnable_file_id,
          file_id: file.file_id,
          status: "failed",
          stderr: message,
        },
      }));
      toast.error(message);
    } finally {
      setRunningId(null);
    }
  }, []);

  const handleCreateStarter = useCallback(async (template: (typeof PROGRAM_TEMPLATES)[number]) => {
    const targetProjectId = String(createTargetProjectId ?? "").trim();
    if (!targetProjectId) {
      toast.error("Select a project before adding a program file.");
      return;
    }
    setCreating(true);
    try {
      const stamp = new Date().toISOString().replace(/[-:.TZ]/g, "").slice(0, 14);
      const filename = `${template.slug}-${stamp}${template.extension}`;
      const created = await createRuntimeFile({
        project_id: targetProjectId,
        filename,
        title: filename,
        content: template.content,
        media_type: template.mediaType,
        role: "artifact",
        source: "programs_panel",
        source_tool_name: "programs_panel_create",
      });
      setSelectedProjectId(targetProjectId);
      setSelectedRunnableId(created.file_id);
      setTemplateMenuOpen(false);
      setStatusMessage(`Added ${filename} to ${currentProjectLabel}.`);
      window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: targetProjectId } }));
      await refreshRunnableFiles();
      toast.success(`Added ${filename}.`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to add a program file.";
      setStatusMessage(message);
      toast.error(message);
    } finally {
      setCreating(false);
    }
  }, [createTargetProjectId, currentProjectLabel, refreshRunnableFiles]);

  useEffect(() => {
    if (!interactionProgramRequest || runnableFiles.length === 0) {
      return;
    }
    const targetPath = normalizeLocation(interactionProgramRequest.path || "");
    const targetProgramId = String(interactionProgramRequest.programId || "").trim();
    const matchedFile = runnableFiles.find((file) => {
      const filePath = normalizeLocation(file.location || "");
      return (
        (targetPath && filePath === targetPath) ||
        (targetProgramId && (file.runnable_file_id === targetProgramId || file.file_id === targetProgramId))
      );
    });
    if (!matchedFile) {
      return;
    }
    setSelectedProjectId(String(matchedFile.project_id ?? "").trim() || null);
    setSelectedRunnableId(matchedFile.runnable_file_id);
    void handleRun(matchedFile);
    setInteractionProgramRequest((current) =>
      current?.requestId === interactionProgramRequest.requestId ? null : current,
    );
  }, [handleRun, interactionProgramRequest, runnableFiles, setInteractionProgramRequest]);

  return (
    <div className="context-tab-scroll-wrap programs-panel">
      <div className="programs-panel__header">
        <div>
          <div className="text-sm font-semibold text-app-text">Programs</div>
          <div className="text-xs text-app-text-muted">Programs are runnable files, not Forge tools.</div>
        </div>
        <div className="route-inline" style={{ gap: 8 }}>
          <button
            aria-label={creating ? "Adding program" : "Add program"}
            aria-expanded={templateMenuOpen}
            className="context-toolbar__button context-toolbar__button--action programs-panel__add-button"
            disabled={!createTargetProjectId || creating}
            onClick={() => setTemplateMenuOpen((current) => !current)}
            title="Add program"
            type="button"
          >
            <Plus aria-hidden="true" size={14} />
          </button>
          <button
            className="context-toolbar__button context-toolbar__button--action"
            onClick={() => void refreshRunnableFiles()}
            type="button"
          >
            <RefreshCw aria-hidden="true" size={14} />
            Refresh
          </button>
        </div>
      </div>

      {templateMenuOpen ? (
        <div aria-label="Program templates" className="programs-panel__template-menu" role="menu">
          {PROGRAM_TEMPLATES.map((template) => (
            <button
              className="route-btn route-btn--secondary route-btn--small"
              disabled={creating}
              key={template.extension}
              onClick={() => void handleCreateStarter(template)}
              role="menuitem"
              type="button"
            >
              {template.label}
              <span className="route-chip">{template.extension}</span>
            </button>
          ))}
        </div>
      ) : null}

      <div className="programs-panel__scope">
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
        {statusMessage ? <span className="route-chip" role="status">{statusMessage}</span> : null}
      </div>

      {loading ? (
        <div className="px-3 py-4 text-sm text-app-text-muted">Loading runnable files...</div>
      ) : error ? (
        <div className="px-3 py-4 text-sm text-[var(--app-error)]">{error}</div>
      ) : sortedRunnableFiles.length === 0 ? (
        <div className="programs-panel__empty">
          <p>No runnable program files were found in {currentProjectLabel}.</p>
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <button className="route-btn route-btn--primary route-btn--small" disabled={!createTargetProjectId || creating} onClick={() => setTemplateMenuOpen(true)} type="button">
              <Plus aria-hidden="true" size={14} />
              Add program
            </button>
            <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setResourceSubTab("files")} type="button">
              Open Files
            </button>
          </div>
        </div>
      ) : (
        <div className="programs-panel__layout">
          <div className="programs-panel__list">
            {sortedRunnableFiles.map((file) => {
              const isSelected = selectedRunnable?.runnable_file_id === file.runnable_file_id;
              const isRunning = runningId === file.runnable_file_id;
              const ownerLabel = projectLabelById.get(String(file.project_id ?? "").trim()) ?? "Project";
              const runnableLabel = isHtmlRunnable(file) ? "Preview" : "Run";
              return (
                <button
                  aria-pressed={isSelected}
                  className={`programs-panel__row${isSelected ? " programs-panel__row--selected" : ""}`}
                  key={file.runnable_file_id}
                  onClick={() => setSelectedRunnableId(file.runnable_file_id)}
                  type="button"
                >
                  <FileCode2 aria-hidden="true" size={16} />
                  <span className="programs-panel__row-copy">
                    <strong>{fileNameForRecord(file)}</strong>
                    <span>{isAllView ? `${ownerLabel} · ` : ""}{directoryForRecord(file)} · {file.runner} · {runnableLabel}</span>
                  </span>
                  <span className="route-chip">{isRunning ? "Running" : file.extension}</span>
                </button>
              );
            })}
          </div>

          {selectedRunnable ? (
            <div className="programs-panel__detail">
              {(() => {
                const htmlPreview = htmlPreviewById[selectedRunnable.runnable_file_id];
                const htmlRunnable = isHtmlRunnable(selectedRunnable);
                return (
                  <>
              <div className="route-stack" style={{ gap: 4 }}>
                <span className="route-chip">Run overview</span>
                <strong>{fileNameForRecord(selectedRunnable)}</strong>
                <span className="text-xs text-app-text-muted">{selectedRunnable.location}</span>
                {isAllView ? (
                  <span className="text-xs text-app-text-muted">
                    {projectLabelById.get(String(selectedRunnable.project_id ?? "").trim()) ?? "Project"}
                  </span>
                ) : null}
              </div>
              <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
                <span className="route-chip">{selectedRunnable.runner}</span>
                <span className="route-chip">{formatSize(selectedRunnable.size_bytes)}</span>
                <span className="route-chip">
                  {htmlRunnable ? "Sandboxed preview" : (selectedRunnable.run_requires_confirmation ? "Approval may be required" : "Governed run")}
                </span>
              </div>
              <div className="route-inline" style={{ gap: 8 }}>
                <button
                  className="route-btn route-btn--primary route-btn--small"
                  disabled={runningId === selectedRunnable.runnable_file_id}
                  onClick={() => void handleRun(selectedRunnable)}
                  type="button"
                >
                  <Play aria-hidden="true" size={14} />
                  {runningId === selectedRunnable.runnable_file_id ? "Running..." : (htmlRunnable ? "Preview" : "Run")}
                </button>
                <button className="route-btn route-btn--secondary route-btn--small" onClick={() => handleOpenSource(selectedRunnable)} type="button">
                  <FileCode2 aria-hidden="true" size={14} />
                  Open source
                </button>
              </div>
              {lastRunById[selectedRunnable.runnable_file_id] ? (
                <div className={`programs-panel__result programs-panel__result--${lastRunById[selectedRunnable.runnable_file_id].status}`}>
                  <div className="programs-panel__result-head">
                    <span>{lastRunById[selectedRunnable.runnable_file_id].status}</span>
                    {typeof lastRunById[selectedRunnable.runnable_file_id].exit_code === "number" ? (
                      <span>exit {lastRunById[selectedRunnable.runnable_file_id].exit_code}</span>
                    ) : null}
                  </div>
                  <pre>{summarizeRun(lastRunById[selectedRunnable.runnable_file_id])}</pre>
                </div>
              ) : null}
              {htmlRunnable && htmlPreview ? (
                <div className={`programs-panel__html-preview programs-panel__html-preview--${htmlPreview.status}`} role="region" aria-label="HTML preview">
                  <div className="programs-panel__result-head">
                    <span>Preview</span>
                    <span>{htmlPreview.status}</span>
                  </div>
                  {htmlPreview.status === "ready" ? (
                    <iframe
                      sandbox=""
                      srcDoc={htmlPreview.content || "<!doctype html><title>Empty preview</title>"}
                      title={`Preview of ${fileNameForRecord(selectedRunnable)}`}
                    />
                  ) : (
                    <p>{htmlPreview.message || "Preview is not available."}</p>
                  )}
                </div>
              ) : null}
                  </>
                );
              })()}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
