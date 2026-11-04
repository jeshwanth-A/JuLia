"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type DragEvent, type MouseEvent as ReactMouseEvent } from "react";

import {
  deleteRuntimeFile,
  downloadRuntimeFile,
  getRuntimeFileContent,
  getRuntimeFilePreview,
  listProjects,
  listRuntimeFiles,
  transferRuntimeFile,
  updateRuntimeFile,
  updateRuntimeFileContent,
  type ProjectRecord,
  type RuntimeFileContentResponse,
  type RuntimeFilePreviewResponse,
  type RuntimeFileRecord,
} from "@/lib/api";

import { useRuntimeFiles } from "@/hooks/useRuntimeFiles";
import { toast } from "@/lib/toast";
import {
  compareProjectsDefaultFirst,
  isDefaultSpaceProject,
} from "@/lib/workspaceProjects";

import { CONTEXT_FILE_DRAG_MIME, encodeContextDragPayload } from "./contextDrag";
import {
  PROJECTS_CHANGED_EVENT,
  RUNTIME_FILES_CHANGED_EVENT,
  useAgentContext,
} from "./WorkspaceEventContexts";
import { useWorkspaceState } from "./WorkspaceStateContext";
import { WorkspaceSigil } from "./WorkspaceSigil";
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";

type FilesViewMode = "tree" | "grid";

interface FileTreeFolder {
  path: string;
  name: string;
  folders: FileTreeFolder[];
  files: RuntimeFileRecord[];
  totalFiles: number;
}

interface FileTreeRoot {
  folders: FileTreeFolder[];
  files: RuntimeFileRecord[];
}

interface MutableFileTreeFolder {
  path: string;
  name: string;
  folders: Map<string, MutableFileTreeFolder>;
  files: RuntimeFileRecord[];
}

interface FileActionMenuState {
  file: RuntimeFileRecord;
  ownerProjectId: string | null;
  x: number;
  y: number;
}

function normalizeLocationForDisplay(value: string): string {
  const normalized = value.replace(/\\+/g, "/");
  const parts = normalized.split("/").filter(Boolean);
  if (parts[0]?.toLowerCase() === "files") {
    parts.shift();
  }
  return parts.join("/");
}

function prefixedLocationForRecord(file: RuntimeFileRecord, prefix: string): string {
  const normalized = normalizeLocationForDisplay(file.location || file.title || file.file_id);
  const normalizedPrefix = normalizeLocationForDisplay(prefix);
  if (!normalizedPrefix) {
    return normalized;
  }
  if (!normalized) {
    return normalizedPrefix;
  }
  if (normalized === normalizedPrefix || normalized.startsWith(`${normalizedPrefix}/`)) {
    return normalized;
  }
  return `${normalizedPrefix}/${normalized}`;
}

function locationForDisplay(file: RuntimeFileRecord): string {
  return normalizeLocationForDisplay(file.location || file.title || file.file_id);
}

function fileNameForRecord(file: RuntimeFileRecord): string {
  const normalized = locationForDisplay(file);
  const parts = normalized.split("/").filter(Boolean);
  return parts[parts.length - 1] || file.title || file.file_id;
}

function directoryForRecord(file: RuntimeFileRecord): string {
  const normalized = locationForDisplay(file);
  const parts = normalized.split("/").filter(Boolean);
  if (parts.length <= 1) return "Root";
  return parts.slice(0, -1).join("/");
}

function formatTimestamp(value: string | null | undefined): string {
  const token = typeof value === "string" ? value.trim() : "";
  if (!token) return "Unknown";
  const date = new Date(token);
  if (Number.isNaN(date.getTime())) return token;
  return date.toLocaleString();
}

function formatCompactTimestamp(value: string | null | undefined): string {
  const token = typeof value === "string" ? value.trim() : "";
  if (!token) return "Unknown";
  const date = new Date(token);
  if (Number.isNaN(date.getTime())) return token;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function formatSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function projectOwnerForFile(file: RuntimeFileRecord, fallbackProjectId?: string | null): string | null {
  return String(file.project_id ?? fallbackProjectId ?? "").trim() || null;
}

function RefreshIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="23 4 23 10 17 10" />
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </svg>
  );
}

function DrawIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
    </svg>
  );
}

function SearchIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="8" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </svg>
  );
}

function FolderIcon({ open }: { open: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill={open ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      {open ? <path d="M3 7h18l-2 11H5L3 7z" /> : <path d="M3 7h5l2 2h11v9H3V7z" />}
    </svg>
  );
}

function labelProjectFolder(project: ProjectRecord): string {
  const projectName = String(project.name ?? "").trim();
  if (isDefaultSpaceProject(project)) {
    return "All Projects";
  }
  return projectName || "Untitled project";
}

function compareNames(left: string, right: string): number {
  return left.localeCompare(right, undefined, { sensitivity: "base" });
}

function buildProjectFileTree(files: RuntimeFileRecord[], extraRootFolders: string[] = []): FileTreeRoot {
  const root = {
    folders: new Map<string, MutableFileTreeFolder>(),
    files: [] as RuntimeFileRecord[],
  };

  const ensureFolder = (
    folderMap: Map<string, MutableFileTreeFolder>,
    name: string,
    path: string,
  ): MutableFileTreeFolder => {
    const existing = folderMap.get(name);
    if (existing) {
      return existing;
    }
    const created: MutableFileTreeFolder = {
      path,
      name,
      folders: new Map<string, MutableFileTreeFolder>(),
      files: [],
    };
    folderMap.set(name, created);
    return created;
  };

  extraRootFolders.forEach((folderName) => {
    const normalizedName = folderName.trim();
    if (!normalizedName) {
      return;
    }
    ensureFolder(root.folders, normalizedName, normalizedName);
  });

  for (const file of files) {
    const normalized = locationForDisplay(file);
    const parts = normalized.split("/").filter(Boolean);
    if (parts.length <= 1) {
      root.files.push(file);
      continue;
    }

    let folderMap = root.folders;
    let currentPath = "";
    for (const [index, segment] of parts.slice(0, -1).entries()) {
      currentPath = currentPath ? `${currentPath}/${segment}` : segment;
      const folder = ensureFolder(folderMap, segment, currentPath);
      folderMap = folder.folders;
      if (index === parts.length - 2) {
        folder.files.push(file);
      }
    }
  }

  const finalizeFolder = (folder: MutableFileTreeFolder): FileTreeFolder => {
    const folders = Array.from(folder.folders.values())
      .map((entry) => finalizeFolder(entry))
      .sort((left, right) => compareNames(left.name, right.name));
    const ownFiles = [...folder.files].sort((left, right) => compareNames(fileNameForRecord(left), fileNameForRecord(right)));
    const descendantCount = folders.reduce((count, entry) => count + entry.totalFiles, 0);
    return {
      path: folder.path,
      name: folder.name,
      folders,
      files: ownFiles,
      totalFiles: ownFiles.length + descendantCount,
    };
  };

  return {
    folders: Array.from(root.folders.values())
      .map((folder) => finalizeFolder(folder))
      .sort((left, right) => compareNames(left.name, right.name)),
    files: [...root.files].sort((left, right) => compareNames(fileNameForRecord(left), fileNameForRecord(right))),
  };
}

function FileInspector({
  file,
  ownerProjectId,
  onClose,
  onUpdated,
}: {
  file: RuntimeFileRecord;
  ownerProjectId: string | null;
  onClose: () => void;
  onUpdated: (file: RuntimeFileRecord) => void;
}) {
  const [preview, setPreview] = useState<RuntimeFilePreviewResponse | null>(null);
  const [content, setContent] = useState<RuntimeFileContentResponse | null>(null);
  const [contentDraft, setContentDraft] = useState("");
  const [titleDraft, setTitleDraft] = useState(file.title || fileNameForRecord(file));
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [inspectorError, setInspectorError] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const titleInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    titleInputRef.current?.focus();
    return () => {
      if (previouslyFocused?.isConnected) previouslyFocused.focus();
    };
  }, []);

  useEffect(() => {
    setPreview(null);
    setContent(null);
    setContentDraft("");
    setTitleDraft(file.title || fileNameForRecord(file));
    setInspectorError(null);
    const controller = new AbortController();
    const load = async () => {
      try {
        const nextPreview = await getRuntimeFilePreview(file.file_id, {
          projectId: ownerProjectId,
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        setPreview(nextPreview);
        if (nextPreview.editable || nextPreview.preview_kind === "text" || nextPreview.preview_kind === "code") {
          const nextContent = await getRuntimeFileContent(file.file_id, {
            projectId: ownerProjectId,
            signal: controller.signal,
          });
          if (controller.signal.aborted) return;
          setContent(nextContent);
          setContentDraft(nextContent.content ?? "");
        }
      } catch (cause) {
        if (!controller.signal.aborted) {
          setInspectorError(cause instanceof Error ? cause.message : "Failed to load file preview.");
        }
      }
    };
    void load();
    return () => controller.abort();
  }, [file.file_id, ownerProjectId]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const handleSave = async () => {
    const nextTitle = titleDraft.trim() || fileNameForRecord(file);
    const currentTitle = file.title || fileNameForRecord(file);
    const titleChanged = nextTitle !== currentTitle;
    const contentChanged = Boolean(content?.editable) && contentDraft !== (content?.content ?? "");
    if (!titleChanged && !contentChanged) {
      toast.success("No file changes to save.");
      return;
    }
    setBusyAction("save");
    setInspectorError(null);
    try {
      let latestFile: RuntimeFileRecord | null = null;
      if (contentChanged) {
        const updatedContent = await updateRuntimeFileContent(file.file_id, {
          project_id: ownerProjectId,
          content: contentDraft,
        });
        setContent(updatedContent);
        setContentDraft(updatedContent.content ?? "");
        latestFile = updatedContent.file;
        onUpdated(updatedContent.file);
      }
      if (titleChanged) {
        const updatedFile = await updateRuntimeFile(file.file_id, {
          project_id: ownerProjectId,
          title: nextTitle,
        });
        latestFile = updatedFile;
        onUpdated(updatedFile);
      }
      if (latestFile) {
        setTitleDraft(latestFile.title || nextTitle);
      }
      toast.success("File saved.");
    } catch (cause) {
      setInspectorError(cause instanceof Error ? cause.message : "Failed to save file.");
    } finally {
      setBusyAction(null);
    }
  };

  const previewKind = preview?.preview_kind ?? "unknown";
  const canSave = busyAction !== "save" && (titleDraft.trim() !== (file.title || fileNameForRecord(file)) || (Boolean(content?.editable) && contentDraft !== (content?.content ?? "")));

  return (
    <div
      className="files-panel__overview-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        aria-label="File overview"
        aria-modal="true"
        className="files-panel__overview-dialog"
        onKeyDown={(event) => {
          if (event.key !== "Tab") return;
          const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
            'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          );
          if (!focusable?.length) {
            event.preventDefault();
            dialogRef.current?.focus();
            return;
          }
          const first = focusable[0];
          const last = focusable[focusable.length - 1];
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
          }
        }}
        role="dialog"
        tabIndex={-1}
      >
        <div className="files-panel__inspector">
          <div className="files-panel__editor-head">
            <label className="files-panel__title-field">
              <span>Title</span>
              <input
                ref={titleInputRef}
                aria-label="File title"
                className="files-panel__title-input"
                onChange={(event) => setTitleDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    void handleSave();
                  }
                }}
                value={titleDraft}
              />
            </label>
            <div className="route-inline" style={{ gap: 8 }}>
              <button className="route-btn route-btn--secondary route-btn--small" onClick={onClose} type="button">Close</button>
              <button className="route-btn route-btn--primary route-btn--small" disabled={!canSave} onClick={() => { void handleSave(); }} type="button">
                {busyAction === "save" ? "Saving..." : "Save"}
              </button>
            </div>
          </div>

          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap", marginTop: 8 }}>
            <span className="route-chip">{formatSize(preview?.size_bytes ?? file.size_bytes)}</span>
            <span className="route-chip">{previewKind}</span>
            <span className="route-chip">{preview?.media_type || file.media_type || "unknown"}</span>
            {file.favorite ? <span className="route-chip">Favorite</span> : null}
          </div>

          {inspectorError ? <p className="route-error">{inspectorError}</p> : null}

          <div className="files-panel__preview-block mt-3 p-3">
            {previewKind === "image" && preview?.image_url ? (
              <img alt={fileNameForRecord(file)} className="files-panel__preview-image" src={preview.image_url} />
            ) : previewKind === "pdf" ? (
              <p className="route-copy" style={{ margin: 0 }}>PDF preview available. Pages: {preview?.pdf_page_count ?? "unknown"}.</p>
            ) : content?.content !== null && content?.content !== undefined ? (
              <textarea
                aria-label="File content"
                className="files-panel__content-editor"
                disabled={!content.editable || busyAction === "save"}
                onChange={(event) => setContentDraft(event.target.value)}
                onKeyDown={(event) => {
                  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                    event.preventDefault();
                    void handleSave();
                  }
                }}
                spellCheck={false}
                value={contentDraft}
              />
            ) : preview?.text_excerpt ? (
              <pre className="files-panel__preview-text">{preview.text_excerpt}</pre>
            ) : (
              <p className="route-copy" style={{ margin: 0 }}>
                {preview?.warnings?.[0] || "This file can be managed here, but inline preview is not available."}
              </p>
            )}
          </div>

          {content?.editable ? (
            <div className="route-inline" style={{ gap: 8, marginTop: 10, justifyContent: "flex-end" }}>
              {content.truncated ? <span className="route-chip">Truncated preview</span> : null}
              <span className="route-empty" style={{ margin: 0 }}>Ctrl/⌘ + Enter saves content.</span>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

export function FilesPanel({ projectId }: { projectId?: string | null }) {
  const { requestDrawOpen } = useAgentContext();
  const {
    state: { interactionFileRequest },
    setInteractionFileRequest,
  } = useWorkspaceState();
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(projectId ?? null);
  const { files: currentProjectFiles, loading, error, refreshFiles, createFile } = useRuntimeFiles(selectedProjectId);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const draggedFileRef = useRef<RuntimeFileRecord | null>(null);

  const [viewMode, setViewMode] = useState<FilesViewMode>("tree");
  const [searchTerm, setSearchTerm] = useState("");
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [workspaceFiles, setWorkspaceFiles] = useState<RuntimeFileRecord[]>([]);
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [pendingFavoriteId, setPendingFavoriteId] = useState<string | null>(null);
  const [pendingTransferId, setPendingTransferId] = useState<string | null>(null);
  const [dropTargetProjectId, setDropTargetProjectId] = useState<string | null>(null);
  const [pendingUploadCount, setPendingUploadCount] = useState(0);
  const [selectedFile, setSelectedFile] = useState<RuntimeFileRecord | null>(null);
  const [lastUploadStatus, setLastUploadStatus] = useState<string | null>(null);
  const [fileActionMenu, setFileActionMenu] = useState<FileActionMenuState | null>(null);
  const workspaceRequestSeq = useRef(0);

  const allProjectsLabel = "All Projects";

  const refreshWorkspace = useCallback(async (signal?: AbortSignal) => {
    const requestSeq = ++workspaceRequestSeq.current;
    setWorkspaceLoading(true);
    try {
      const projectPayload = await listProjects(signal);
      if (requestSeq !== workspaceRequestSeq.current || signal?.aborted) return;
      const rows = [...(projectPayload.projects ?? [])].sort((left, right) => {
        const defaultSort = compareProjectsDefaultFirst(left, right);
        if (defaultSort !== 0) return defaultSort;
        return String(left.name ?? "").localeCompare(String(right.name ?? ""), undefined, { sensitivity: "base" });
      });
      setProjects(rows);
      const filePayloads = await Promise.all(rows.map((project) => listRuntimeFiles({ limit: 500, projectId: project.id }, signal)));
      if (requestSeq !== workspaceRequestSeq.current || signal?.aborted) return;
      setWorkspaceFiles(
        filePayloads.flatMap((payload, index) =>
          (payload.files ?? []).map((file) => ({
            ...file,
            project_id: file.project_id ?? rows[index]?.id ?? null,
          })),
        ),
      );
      setWorkspaceError(null);
    } catch (cause) {
      if (signal?.aborted || requestSeq !== workspaceRequestSeq.current) return;
      setWorkspaceError(cause instanceof Error ? cause.message : "Failed to load workspace files.");
      setProjects([]);
      setWorkspaceFiles([]);
    } finally {
      if (!signal?.aborted && requestSeq === workspaceRequestSeq.current) setWorkspaceLoading(false);
    }
  }, []);

  const runtimeMode = useForgeRuntimeMode();

  useEffect(() => {
    const controller = new AbortController();
    setProjects([]);
    setWorkspaceFiles([]);
    void refreshWorkspace(controller.signal);
    return () => controller.abort();
  }, [refreshWorkspace, runtimeMode]);

  useEffect(() => {
    setSelectedProjectId(projectId ?? null);
  }, [projectId]);

  useEffect(() => {
    const handleFilesChanged = () => {
      void refreshWorkspace();
    };
    const handleProjectsChanged = () => {
      void refreshWorkspace();
    };
    window.addEventListener(RUNTIME_FILES_CHANGED_EVENT, handleFilesChanged as EventListener);
    window.addEventListener(PROJECTS_CHANGED_EVENT, handleProjectsChanged as EventListener);
    return () => {
      window.removeEventListener(RUNTIME_FILES_CHANGED_EVENT, handleFilesChanged as EventListener);
      window.removeEventListener(PROJECTS_CHANGED_EVENT, handleProjectsChanged as EventListener);
    };
  }, [refreshWorkspace]);

  useEffect(() => {
    if (!fileActionMenu) {
      return;
    }
    const closeMenu = () => setFileActionMenu(null);
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        closeMenu();
      }
    };
    window.addEventListener("click", closeMenu);
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("scroll", closeMenu, true);
    return () => {
      window.removeEventListener("click", closeMenu);
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("scroll", closeMenu, true);
    };
  }, [fileActionMenu]);

  const defaultSpaceProject = useMemo(
    () => projects.find((project) => isDefaultSpaceProject(project)) ?? null,
    [projects],
  );

  const nonDefaultProjects = useMemo(
    () => projects.filter((project) => !isDefaultSpaceProject(project)),
    [projects],
  );

  const isAllView = !selectedProjectId || Boolean(defaultSpaceProject?.id && selectedProjectId === defaultSpaceProject.id);
  const uploadTargetProjectId = isAllView ? (defaultSpaceProject?.id ?? null) : (selectedProjectId ?? null);

  const currentProject = useMemo(
    () => {
      if (isAllView) {
        return defaultSpaceProject;
      }
      return projects.find((project) => project.id === selectedProjectId) ?? null;
    },
    [defaultSpaceProject, isAllView, projects, selectedProjectId],
  );
  const currentProjectLabel = isAllView
    ? allProjectsLabel
    : (currentProject ? labelProjectFolder(currentProject) : "this project");

  const allViewProjectNames = useMemo(
    () => nonDefaultProjects.map((project) => labelProjectFolder(project)),
    [nonDefaultProjects],
  );

  const filteredCurrentFiles = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();

    let baseFiles = currentProjectFiles;

    if (isAllView) {
      baseFiles = workspaceFiles.map((file) => {
        const fileProject = projects.find(p => p.id === file.project_id);
        if (fileProject && fileProject.id !== defaultSpaceProject?.id) {
          const pName = labelProjectFolder(fileProject);
          return { ...file, location: prefixedLocationForRecord(file, pName) };
        }
        return file;
      });
    }

    return baseFiles.filter((file) => {
      if (!term) return true;
      return [file.title, file.location, locationForDisplay(file), file.description, ...file.tags].join(" ").toLowerCase().includes(term);
    });
  }, [currentProjectFiles, workspaceFiles, isAllView, defaultSpaceProject?.id, searchTerm, projects]);

  const filteredProjectTree = useMemo(
    () => buildProjectFileTree(filteredCurrentFiles, isAllView ? allViewProjectNames : []),
    [allViewProjectNames, filteredCurrentFiles, isAllView],
  );

  useEffect(() => {
    setSelectedFile(null);
  }, [selectedProjectId]);

  useEffect(() => {
    if (!interactionFileRequest) {
      return;
    }
    const target = normalizeLocationForDisplay(interactionFileRequest.path || "").toLowerCase();
    if (!target) {
      setInteractionFileRequest((current) =>
        current?.requestId === interactionFileRequest.requestId ? null : current,
      );
      return;
    }
    const candidates = [...filteredCurrentFiles, ...workspaceFiles];
    const matchedFile = candidates.find((file) => {
      const normalizedLocation = normalizeLocationForDisplay(file.location || "").toLowerCase();
      const normalizedTitle = fileNameForRecord(file).toLowerCase();
      const normalizedId = String(file.file_id || "").toLowerCase();
      return normalizedLocation === target || normalizedTitle === target || normalizedId === target;
    });
    if (!matchedFile) {
      return;
    }
    setSelectedFile(matchedFile);
    setInteractionFileRequest((current) =>
      current?.requestId === interactionFileRequest.requestId ? null : current,
    );
  }, [filteredCurrentFiles, interactionFileRequest, setInteractionFileRequest, workspaceFiles]);

  const updateSelectedFileRecord = useCallback((updated: RuntimeFileRecord) => {
    setWorkspaceFiles((current) => current.map((item) => item.file_id === updated.file_id
      ? { ...updated, project_id: updated.project_id ?? item.project_id }
      : item));
    setSelectedFile((current) => current?.file_id === updated.file_id
      ? { ...updated, project_id: updated.project_id ?? current.project_id }
      : current);
    window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: updated.project_id ?? selectedProjectId ?? null } }));
    void refreshFiles();
    void refreshWorkspace();
  }, [refreshFiles, refreshWorkspace, selectedProjectId]);

  const deleteSelectedFileRecord = useCallback((fileId: string, ownerProjectId: string | null) => {
    setWorkspaceFiles((current) => current.filter((item) => item.file_id !== fileId));
    setSelectedFile((current) => current?.file_id === fileId ? null : current);
    window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: ownerProjectId } }));
    void refreshFiles();
    void refreshWorkspace();
  }, [refreshFiles, refreshWorkspace]);

  const displayProjectTree = useMemo<FileTreeFolder>(() => {
    const totalFiles = filteredProjectTree.folders.reduce((count, folder) => count + folder.totalFiles, 0) + filteredProjectTree.files.length;
    return {
      path: `project:${currentProject?.id ?? "project"}`,
      name: currentProjectLabel,
      folders: filteredProjectTree.folders,
      files: filteredProjectTree.files,
      totalFiles,
    };
  }, [currentProject?.id, currentProjectLabel, filteredProjectTree.folders, filteredProjectTree.files]);

  const projectButtons = useMemo(
    () => [
      {
        id: "__all__",
        label: allProjectsLabel,
        project: defaultSpaceProject,
        isAll: true,
      },
      ...nonDefaultProjects.map((project) => ({
        id: project.id,
        label: labelProjectFolder(project),
        project,
        isAll: false,
      })),
    ],
    [allProjectsLabel, defaultSpaceProject, nonDefaultProjects],
  );

  const handleUpload = useCallback(async (selectedFiles: FileList | File[]) => {
    const queue = Array.from(selectedFiles ?? []);
    if (!uploadTargetProjectId || queue.length === 0) return;
    setPendingUploadCount(queue.length);
    let uploadedCount = 0;
    try {
      for (const file of queue) {
        if (file.type.startsWith("text/") || (!file.type && /\.(?:txt|md|markdown|csv|tsv|json|jsonl|xml|html?|css|scss|sass|js|jsx|ts|tsx|mjs|cjs|py|pyi|sh|bash|zsh|yaml|yml|toml|ini|conf|log|sql|rst|tex)$/i.test(file.name))) {
          await createFile({ filename: file.name, title: file.name, content: await file.text(), source: "upload", source_tool_name: "files_panel_upload" });
        } else {
          const dataUrl = await new Promise<string>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => typeof reader.result === "string" ? resolve(reader.result) : reject(new Error(`Failed to encode ${file.name}.`));
            reader.onerror = () => reject(reader.error ?? new Error(`Failed to encode ${file.name}.`));
            reader.readAsDataURL(file);
          });
          const match = dataUrl.match(/^data:([^;,]+)?;base64,(.*)$/);
          if (!match) throw new Error(`Failed to encode ${file.name}.`);
          await createFile({ filename: file.name, title: file.name, content_base64: match[2], media_type: match[1] || file.type || "application/octet-stream", source: "upload", source_tool_name: "files_panel_upload" });
        }
        uploadedCount += 1;
      }
      const message = `Saved ${queue.length} file${queue.length === 1 ? "" : "s"} to ${currentProjectLabel}.`;
      setLastUploadStatus(message);
      toast.success(message);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to save files.";
      setLastUploadStatus(message);
      toast.error(message);
    } finally {
      if (uploadedCount > 0) {
        window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: uploadTargetProjectId } }));
      }
      setPendingUploadCount(0);
    }
  }, [createFile, currentProjectLabel, uploadTargetProjectId]);

  const toggleFavorite = useCallback(async (fileId: string, favorite: boolean) => {
    const file =
      workspaceFiles.find((item) => item.file_id === fileId) ??
      currentProjectFiles.find((item) => item.file_id === fileId);
    if (!file) return;
    const ownerProjectId = String(file.project_id ?? defaultSpaceProject?.id ?? "").trim() || null;
    setPendingFavoriteId(fileId);
    try {
      const updated = await updateRuntimeFile(fileId, { project_id: ownerProjectId, favorite });
      const ownedUpdated = { ...updated, project_id: updated.project_id ?? ownerProjectId };
      setWorkspaceFiles((current) => current.map((item) => item.file_id === fileId ? ownedUpdated : item));
      setSelectedFile((current) => current?.file_id === fileId ? ownedUpdated : current);
      if ((selectedProjectId ?? null) === ownerProjectId) {
        window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: ownerProjectId } }));
      }
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to update file favorite.");
    } finally {
      setPendingFavoriteId(null);
    }
  }, [currentProjectFiles, defaultSpaceProject?.id, selectedProjectId, workspaceFiles]);

  const openFileActionMenu = useCallback((file: RuntimeFileRecord, event: ReactMouseEvent<HTMLElement>) => {
    event.preventDefault();
    event.stopPropagation();
    setFileActionMenu({
      file,
      ownerProjectId: projectOwnerForFile(file, selectedProjectId),
      x: event.clientX,
      y: event.clientY,
    });
  }, [selectedProjectId]);

  const handleContextDownload = useCallback(async () => {
    const menu = fileActionMenu;
    if (!menu) return;
    setFileActionMenu(null);
    try {
      await downloadRuntimeFile(menu.file.file_id, {
        projectId: menu.ownerProjectId,
        filename: fileNameForRecord(menu.file),
      });
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to download file.");
    }
  }, [fileActionMenu]);

  const handleContextFavorite = useCallback(async () => {
    const menu = fileActionMenu;
    if (!menu) return;
    setFileActionMenu(null);
    await toggleFavorite(menu.file.file_id, !menu.file.favorite);
  }, [fileActionMenu, toggleFavorite]);

  const handleContextDelete = useCallback(async () => {
    const menu = fileActionMenu;
    if (!menu) return;
    setFileActionMenu(null);
    if (typeof window !== "undefined" && !window.confirm(`Delete ${fileNameForRecord(menu.file)} from this project?`)) {
      return;
    }
    try {
      await deleteRuntimeFile(menu.file.file_id, { projectId: menu.ownerProjectId, deleteFile: true });
      deleteSelectedFileRecord(menu.file.file_id, menu.ownerProjectId);
      toast.success("File deleted.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to delete file.");
    }
  }, [deleteSelectedFileRecord, fileActionMenu]);

  const handleDropToProject = useCallback(async (targetProject: ProjectRecord, event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    const file = draggedFileRef.current;
    draggedFileRef.current = null;
    setDropTargetProjectId(null);
    if (!file) return;
    const sourceProjectId = String(file.project_id ?? defaultSpaceProject?.id ?? "").trim();
    if (!sourceProjectId) {
      toast.error("Forge could not resolve the file's source project.");
      return;
    }
    if (sourceProjectId === targetProject.id) {
      return;
    }
    setPendingTransferId(file.file_id);
    try {
      await transferRuntimeFile(file.file_id, {
        source_project_id: sourceProjectId,
        target_project_id: targetProject.id,
        mode: event.shiftKey ? "move" : "copy",
      });
      window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: sourceProjectId } }));
      window.dispatchEvent(new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, { detail: { projectId: targetProject.id } }));
      toast.success(`${event.shiftKey ? "Moved" : "Copied"} ${fileNameForRecord(file)} to ${labelProjectFolder(targetProject)}.`);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to transfer file.");
    } finally {
      setPendingTransferId(null);
    }
  }, [defaultSpaceProject?.id]);

  const handleFileDragEnd = useCallback(() => {
    draggedFileRef.current = null;
    setDropTargetProjectId(null);
  }, []);

  const handleFileDragStart = useCallback((file: RuntimeFileRecord, event: DragEvent<HTMLElement>) => {
    draggedFileRef.current = file;
    const payload = encodeContextDragPayload({
      fileId: file.file_id,
      fromSection: "files",
      name: fileNameForRecord(file),
      kind: "code",
      token: file.location || file.file_id,
      label: fileNameForRecord(file),
      detail: file.location || "File",
    });
    event.dataTransfer.setData(CONTEXT_FILE_DRAG_MIME, payload);
    event.dataTransfer.setData("text/plain", payload);
    event.dataTransfer.effectAllowed = "copyMove";
  }, []);

  const renderFileRow = (file: RuntimeFileRecord) => (
    <div
      key={file.file_id}
      className={`files-panel__row flex items-center justify-between gap-3 rounded-md px-2 py-1.5 ${pendingFavoriteId === file.file_id ? "opacity-60" : ""}`}
      draggable
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          setSelectedFile(file);
        } else if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
          event.preventDefault();
          const bounds = event.currentTarget.getBoundingClientRect();
          setFileActionMenu({
            file,
            ownerProjectId: projectOwnerForFile(file, selectedProjectId),
            x: bounds.left,
            y: bounds.bottom,
          });
        }
      }}
      onClick={() => setSelectedFile(file)}
      onContextMenu={(event) => openFileActionMenu(file, event)}
      onDragEnd={handleFileDragEnd}
      onDragStart={(event) => handleFileDragStart(file, event)}
      title={locationForDisplay(file) || fileNameForRecord(file)}
      role="button"
      tabIndex={0}
    >
      <div className="flex min-w-0 items-center gap-3">
        <WorkspaceSigil kind="file" size={16} tone={file.favorite ? "accent" : "muted"} />
        <div className="min-w-0">
          <div className="truncate text-sm font-medium">{fileNameForRecord(file)}</div>
          <div className="truncate text-xs text-[var(--app-text-dim)]">{directoryForRecord(file)}</div>
        </div>
      </div>
      {file.favorite ? <span className="route-chip">Favorite</span> : null}
    </div>
  );

  const renderTreeFolder = (folder: FileTreeFolder, options?: { forceOpen?: boolean; collapsible?: boolean }) => {
    const toggleKey = `folder:${currentProject?.id ?? "project"}:${folder.path}`;
    const searchActive = searchTerm.trim().length > 0;
    const isOpen = searchActive || options?.forceOpen || expanded.has(toggleKey);
    const isCollapsible = options?.collapsible ?? true;
    return (
      <div key={folder.path} className="route-stack" style={{ gap: 4 }}>
        <button
          className="files-panel__tree-folder flex items-center gap-3 rounded-md px-2 py-2 text-left"
          onClick={() => {
            if (searchActive || !isCollapsible) return;
            setExpanded((current) => {
              const next = new Set(current);
              if (next.has(toggleKey)) next.delete(toggleKey);
              else next.add(toggleKey);
              return next;
            });
          }}
          type="button"
        >
          <FolderIcon open={isOpen} />
          <span className="flex-1 truncate">{folder.name}</span>
          <span className="route-chip">{folder.totalFiles}</span>
        </button>
        {isOpen ? (
          <div className="route-stack" style={{ gap: 4, paddingLeft: 18 }}>
            {folder.folders.map((entry) => renderTreeFolder(entry))}
            {folder.files.map((file) => renderFileRow(file))}
          </div>
        ) : null}
      </div>
    );
  };

  return (
    <section className="files-panel flex h-full w-full flex-col overflow-hidden">
      <input
        ref={fileInputRef}
        multiple
        aria-label="Choose files to add"
        className="hidden"
        onChange={(event) => {
          if (event.target.files?.length) {
            void handleUpload(event.target.files);
          }
          event.target.value = "";
        }}
        type="file"
      />

      <>
          <div className="files-panel__header flex flex-col gap-3 border-b border-[var(--app-border)] p-3">
            <div className="route-inline files-panel__project-switcher" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              {workspaceLoading && projectButtons.length === 0 ? (
                <span className="route-empty">Loading projects…</span>
              ) : null}
              {projectButtons.map((entry, index) => (
                <Fragment key={entry.id}>
                  {index > 0 ? <span aria-hidden="true" className="files-panel__project-divider">|</span> : null}
                  <button
                    aria-pressed={entry.isAll ? isAllView : (!isAllView && currentProject?.id === entry.id)}
                    className={`route-btn route-btn--small flex items-center justify-center gap-1.5 ${(entry.isAll ? isAllView : (!isAllView && currentProject?.id === entry.id)) ? "route-btn--primary" : "route-btn--secondary"}`}
                    onClick={() => setSelectedProjectId(entry.isAll ? (defaultSpaceProject?.id ?? null) : entry.id)}
                    onDragEnter={() => {
                      if (!entry.project) return;
                      setDropTargetProjectId(entry.id);
                    }}
                    onDragLeave={() => setDropTargetProjectId((current) => current === entry.id ? null : current)}
                    onDragOver={(event) => {
                      if (!entry.project) return;
                      event.preventDefault();
                      event.dataTransfer.dropEffect = event.shiftKey ? "move" : "copy";
                      setDropTargetProjectId(entry.id);
                    }}
                    onDrop={(event) => {
                      if (!entry.project) return;
                      void handleDropToProject(entry.project, event);
                    }}
                    style={{
                      borderColor: dropTargetProjectId === entry.id ? "var(--app-accent)" : undefined,
                      background: dropTargetProjectId === entry.id
                        ? "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface) 90%)"
                        : undefined,
                    }}
                    type="button"
                  >
                    <FolderIcon open={true} />
                    <span>{entry.label}</span>
                  </button>
                </Fragment>
              ))}
              {pendingTransferId ? <span className="route-chip">Transferring…</span> : null}
            </div>

            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] py-2 pl-9 pr-3 text-[13px]"
                  onChange={(event) => setSearchTerm(event.target.value)}
                  placeholder="Search files…"
                  type="text"
                  value={searchTerm}
                />
              </div>
              <button
                aria-label={`Add file to ${currentProjectLabel}`}
                className="files-panel__icon-btn p-2"
                disabled={!uploadTargetProjectId}
                onClick={() => fileInputRef.current?.click()}
                title={uploadTargetProjectId ? `Add file to ${currentProjectLabel}` : "Select a project before adding a file"}
                type="button"
              >
                <PlusIcon />
              </button>
              <button aria-label="Open draw canvas" className="files-panel__icon-btn p-2" onClick={() => requestDrawOpen("files")} title="Draw canvas" type="button"><DrawIcon /></button>
              <button aria-label="Refresh file list" className="files-panel__icon-btn p-2" onClick={() => { void refreshFiles(); void refreshWorkspace(); }} title="Refresh" type="button"><RefreshIcon /></button>
            </div>

            <div className="route-inline" style={{ gap: 8 }}>
              <button aria-pressed={viewMode === "tree"} className={`route-btn route-btn--small ${viewMode === "tree" ? "route-btn--primary" : "route-btn--secondary"}`} onClick={() => setViewMode("tree")} type="button">Tree</button>
              <button aria-pressed={viewMode === "grid"} className={`route-btn route-btn--small ${viewMode === "grid" ? "route-btn--primary" : "route-btn--secondary"}`} onClick={() => setViewMode("grid")} type="button">Grid</button>
            </div>
            {lastUploadStatus ? (
              <span className="route-chip" role="status" aria-live="polite">{lastUploadStatus}</span>
            ) : null}
          </div>

          <div className="flex-1 overflow-auto p-3">
            {workspaceError && projects.length === 0 ? (
              <p className="route-error">{workspaceError}</p>
            ) : pendingUploadCount > 0 ? (
              <p className="route-empty">Saving {pendingUploadCount} file{pendingUploadCount === 1 ? "" : "s"}…</p>
            ) : viewMode === "tree" ? (
              (loading || (isAllView && workspaceLoading)) ? (
                <p className="route-empty">Loading project files…</p>
              ) : (
                <div className="route-stack" style={{ gap: 8 }}>
                  {renderTreeFolder(displayProjectTree, { forceOpen: true, collapsible: false })}
                </div>
              )
            ) : (loading || (isAllView && workspaceLoading)) ? (
              <p className="route-empty">Loading current project files…</p>
            ) : error ? (
              <p className="route-error">{error.message}</p>
            ) : filteredCurrentFiles.length === 0 ? (
              <p className="route-empty files-panel__empty">No files in {currentProjectLabel}.</p>
            ) : (
              <div className="grid grid-cols-[repeat(auto-fill,minmax(180px,1fr))] gap-3">
                {filteredCurrentFiles.map((file) => (
                  <button
                    key={file.file_id}
                    className="files-panel__grid-card route-card route-stack min-w-0 overflow-hidden text-left"
                    draggable
                    onClick={() => setSelectedFile(file)}
                    onContextMenu={(event) => openFileActionMenu(file, event)}
                    onDragEnd={handleFileDragEnd}
                    onDragStart={(event) => handleFileDragStart(file, event)}
                    title={locationForDisplay(file) || fileNameForRecord(file)}
                    type="button"
                  >
                    <div className="route-inline min-w-0" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                      <div className="min-w-0 flex-1">
                        <strong className="files-panel__grid-title block truncate">{fileNameForRecord(file)}</strong>
                        <p className="files-panel__grid-directory truncate">{directoryForRecord(file)}</p>
                      </div>
                      {file.favorite ? <span className="route-chip">Starred</span> : null}
                    </div>
                    <div className="route-inline files-panel__grid-meta min-w-0" style={{ gap: 8, flexWrap: "wrap" }}>
                      <span className="route-chip files-panel__grid-chip" title={formatSize(file.size_bytes)}>{formatSize(file.size_bytes)}</span>
                      <span className="route-chip files-panel__grid-chip" title={formatTimestamp(file.updated_at)}>{formatCompactTimestamp(file.updated_at)}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {fileActionMenu ? (
            <div
              className="files-panel__context-menu"
              onClick={(event) => event.stopPropagation()}
              role="menu"
              style={{
                left: fileActionMenu.x,
                top: fileActionMenu.y,
              }}
            >
              <button onClick={() => { void handleContextDownload(); }} role="menuitem" type="button">
                Download
              </button>
              <button onClick={() => { void handleContextFavorite(); }} role="menuitem" type="button">
                {fileActionMenu.file.favorite ? "Remove favorite" : "Add favorite"}
              </button>
              <button className="files-panel__context-menu-danger" onClick={() => { void handleContextDelete(); }} role="menuitem" type="button">
                Delete
              </button>
            </div>
          ) : null}

          {selectedFile ? (
              <FileInspector
                file={selectedFile}
                ownerProjectId={projectOwnerForFile(selectedFile, selectedProjectId)}
                onClose={() => setSelectedFile(null)}
                onUpdated={updateSelectedFileRecord}
            />
          ) : null}
      </>
    </section>
  );
}
