"use client";

import { useEffect, useMemo, useRef, useState, type DragEvent, type ReactNode } from "react";

import { useRuntimeFiles } from "@/hooks/useRuntimeFiles";
import { toast } from "@/lib/toast";

import type { RuntimeFileRecord } from "@/lib/api";
import {
  RUNTIME_FILES_CHANGED_EVENT,
  useAgentContext,
} from "./WorkspaceEventContexts";
import {
  CONTEXT_FILE_DRAG_MIME,
  encodeContextDragPayload,
} from "./contextDrag";
import { OverviewOverlay } from "./OverviewOverlay";
import { useWorkspaceHelpDetails } from "./useWorkspaceHelpDetails";
import { WorkspaceSigil } from "./WorkspaceSigil";
import { useWorkspaceState } from "./WorkspaceStateContext";

type FilesViewMode = "tree" | "folders" | "grid";
type FileCategory = "all" | "image" | "video" | "document" | "code" | "other";

interface FileTreeNode {
  name: string;
  path: string;
  children: Map<string, FileTreeNode>;
  files: RuntimeFileRecord[];
}

interface FolderGroup {
  directory: string;
  displayName: string;
  parentPath: string | null;
  fileCount: number;
  totalSizeBytes: number;
  lastUpdatedAt: string | null;
  files: RuntimeFileRecord[];
}

const VIEW_MODE_STORAGE_PREFIX = "julia.files-panel.view-mode";

function normalizeLocation(value: string): string {
  return String(value || "").trim().replace(/\\+/g, "/").replace(/\/+/g, "/");
}

// ----------------------------------------------------------------------------
// Crisp Tailwind Icons
// ----------------------------------------------------------------------------
function RefreshIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="23 4 23 10 17 10" />
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
    </svg>
  );
}

function PlusIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </svg>
  );
}

function DrawIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
    </svg>
  );
}

function TreeIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="18" height="5" />
      <rect x="3" y="15" width="18" height="5" />
      <path d="M12 8v7" />
    </svg>
  );
}

function GridIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="7" height="7" rx="0" />
      <rect x="14" y="3" width="7" height="7" rx="0" />
      <rect x="3" y="14" width="7" height="7" rx="0" />
      <rect x="14" y="14" width="7" height="7" rx="0" />
    </svg>
  );
}

function ClearIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  );
}

function StarIcon({ filled, className }: { filled: boolean; className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
    </svg>
  );
}

function FolderIcon({ open, className }: { open: boolean; className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill={open ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      {open ? <path d="M3 7h18l-2 11H5L3 7z" /> : <path d="M3 7h5l2 2h11v9H3V7z" />}
    </svg>
  );
}

function SearchIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="8"></circle>
      <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
    </svg>
  );
}

// ----------------------------------------------------------------------------
// Utilities
// ----------------------------------------------------------------------------
function formatTimestamp(value: string | null | undefined): string {
  const normalized = typeof value === "string" ? value.trim() : "";
  if (!normalized) return "Unknown";
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return normalized;
  return date.toLocaleString();
}

function formatRelativeTime(value: string | null | undefined): string {
  const normalized = typeof value === "string" ? value.trim() : "";
  if (!normalized) return "Unknown";
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return normalized;

  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "now";
  if (diffMin < 60) return `${diffMin}m`;

  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h`;

  const diffDays = Math.floor(diffHr / 24);
  if (diffDays < 7) return `${diffDays}d`;

  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function formatSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

function normalizePath(value: string): string {
  return value.replace(/\\+/g, "/").replace(/^\/+/, "").trim();
}

function fileNameForRecord(file: RuntimeFileRecord): string {
  const normalized = normalizePath(file.location);
  const parts = normalized.split("/").filter(Boolean);
  return parts[parts.length - 1] || file.title || file.file_id;
}

function directoryForRecord(file: RuntimeFileRecord): string {
  const normalized = normalizePath(file.location);
  const parts = normalized.split("/").filter(Boolean);
  if (parts.length <= 1) return "Root";
  return parts.slice(0, -1).join("/");
}

function categoryForRecord(file: RuntimeFileRecord): FileCategory {
  const mediaType = file.media_type.toLowerCase();
  const extension = fileNameForRecord(file).split(".").pop()?.toLowerCase() ?? "";
  if (mediaType.startsWith("image/") || ["png", "jpg", "jpeg", "gif", "webp", "svg", "bmp"].includes(extension)) return "image";
  if (mediaType.startsWith("video/") || ["mp4", "mov", "avi", "mkv", "webm"].includes(extension)) return "video";
  if (["ts", "tsx", "js", "jsx", "py", "go", "rs", "json", "yml", "yaml", "css", "html", "sql"].includes(extension)) return "code";
  if (["txt", "md", "pdf", "doc", "docx", "ppt", "pptx", "csv", "xlsx"].includes(extension)) return "document";
  return "other";
}

function categoryLabel(category: FileCategory): string {
  switch (category) {
    case "image":
      return "Image";
    case "video":
      return "Video";
    case "document":
      return "Document";
    case "code":
      return "Code";
    default:
      return "File";
  }
}

function createTreeNode(name: string, path: string): FileTreeNode {
  return { name, path, children: new Map(), files: [] };
}

function buildTree(files: RuntimeFileRecord[]): FileTreeNode {
  const root = createTreeNode("Root", "");

  for (const file of files) {
    const normalized = normalizePath(file.location);
    const parts = normalized.split("/").filter(Boolean);
    const directories = parts.slice(0, -1);
    let cursor = root;

    for (const directory of directories) {
      const nextPath = cursor.path ? `${cursor.path}/${directory}` : directory;
      let child = cursor.children.get(directory);
      if (!child) {
        child = createTreeNode(directory, nextPath);
        cursor.children.set(directory, child);
      }
      cursor = child;
    }

    cursor.files.push(file);
  }

  return root;
}

function countDescendantFiles(node: FileTreeNode): number {
  let total = node.files.length;
  for (const child of node.children.values()) {
    total += countDescendantFiles(child);
  }
  return total;
}

function compareFolderDirectories(left: string, right: string): number {
  const leftIsRoot = left === "Root";
  const rightIsRoot = right === "Root";
  if (leftIsRoot && !rightIsRoot) return -1;
  if (!leftIsRoot && rightIsRoot) return 1;

  const leftDepth = leftIsRoot ? 0 : left.split("/").filter(Boolean).length;
  const rightDepth = rightIsRoot ? 0 : right.split("/").filter(Boolean).length;
  if (leftDepth !== rightDepth) {
    return leftDepth - rightDepth;
  }
  return left.localeCompare(right);
}

function summarizeFolderGroup(directory: string, files: RuntimeFileRecord[]): FolderGroup {
  const normalized = directory === "Root" ? [] : directory.split("/").filter(Boolean);
  const displayName = normalized.at(-1) ?? "Workspace root";
  const parentPath = normalized.length > 1 ? normalized.slice(0, -1).join("/") : null;
  const totalSizeBytes = files.reduce((total, file) => total + (Number.isFinite(file.size_bytes) ? file.size_bytes : 0), 0);
  const lastUpdatedAt =
    files
      .map((file) => file.updated_at)
      .filter((value): value is string => typeof value === "string" && value.trim().length > 0)
      .sort((left, right) => Date.parse(right) - Date.parse(left))[0] ?? null;

  return {
    directory,
    displayName,
    parentPath,
    fileCount: files.length,
    totalSizeBytes,
    lastUpdatedAt,
    files: [...files].sort((left, right) => fileNameForRecord(left).localeCompare(fileNameForRecord(right))),
  };
}

// ----------------------------------------------------------------------------
// Main Component
// ----------------------------------------------------------------------------
export function FilesPanel({ projectId }: { projectId?: string | null }) {
  const { files, loading, error, refreshFiles, toggleFavorite, createFile } = useRuntimeFiles(projectId);
  const { requestDrawOpen } = useAgentContext();
  const {
    state: { interactionFileRequest },
    setInteractionFileRequest,
  } = useWorkspaceState();
  const helpDetails = useWorkspaceHelpDetails();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [roleFilter, setRoleFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState<FileCategory>("all");
  const [viewMode, setViewMode] = useState<FilesViewMode>("grid");
  const [expandedDirectories, setExpandedDirectories] = useState<Set<string>>(new Set([""]));
  const [pendingFavoriteId, setPendingFavoriteId] = useState<string | null>(null);
  const [pendingUploadCount, setPendingUploadCount] = useState(0);
  const [selectedFile, setSelectedFile] = useState<RuntimeFileRecord | null>(null);

  const handleFilesSelected = async (selectedFiles: FileList | File[]) => {
    const queue = Array.from(selectedFiles ?? []);
    if (!projectId || queue.length === 0) {
      return;
    }

    setPendingUploadCount(queue.length);
    let uploadedCount = 0;
    try {
      for (const file of queue) {
        if (file.type.startsWith("text/") || !file.type) {
          const content = await file.text();
          await createFile({
            filename: file.name,
            content,
            title: file.name,
            source: "upload",
            source_tool_name: "files_panel_upload",
          });
        } else {
          const dataUrl = await new Promise<string>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
              if (typeof reader.result === "string") {
                resolve(reader.result);
                return;
              }
              reject(new Error(`Failed to encode ${file.name}.`));
            };
            reader.onerror = () => reject(reader.error ?? new Error(`Failed to encode ${file.name}.`));
            reader.readAsDataURL(file);
          });
          const match = dataUrl.match(/^data:([^;,]+)?;base64,(.+)$/);
          if (!match) {
            throw new Error(`Failed to encode ${file.name}.`);
          }
          await createFile({
            filename: file.name,
            title: file.name,
            source: "upload",
            source_tool_name: "files_panel_upload",
            content_base64: match[2],
            media_type: match[1] || file.type || "application/octet-stream",
          });
        }
        uploadedCount += 1;
      }
      window.dispatchEvent(
        new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, {
          detail: { projectId },
        }),
      );
      toast.success(`Saved ${uploadedCount} file${uploadedCount === 1 ? "" : "s"} to Files.`);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to save files.");
    } finally {
      setPendingUploadCount(0);
    }
  };

  useEffect(() => {
    if (typeof window === "undefined") return;
    const key = `${VIEW_MODE_STORAGE_PREFIX}:${projectId || "global"}`;
    const stored = window.localStorage.getItem(key);
    if (stored === "tree" || stored === "folders" || stored === "grid") {
      setViewMode(stored);
    } else {
      setViewMode("grid");
    }
  }, [projectId]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const key = `${VIEW_MODE_STORAGE_PREFIX}:${projectId || "global"}`;
    window.localStorage.setItem(key, viewMode);
  }, [projectId, viewMode]);

  const roleOptions = useMemo(() => {
    return Array.from(new Set(files.map((file) => file.role).filter(Boolean))).sort((left, right) => left.localeCompare(right));
  }, [files]);

  const filteredFiles = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    return files.filter((file) => {
      if (file.archived) return false;
      if (favoriteOnly && !file.favorite) return false;
      if (roleFilter !== "all" && file.role !== roleFilter) return false;
      if (categoryFilter !== "all" && categoryForRecord(file) !== categoryFilter) return false;
      if (!term) return true;

      const haystack = [
        file.title,
        file.location,
        file.role,
        file.description,
        ...file.tags,
      ].join(" ").toLowerCase();
      return haystack.includes(term);
    });
  }, [categoryFilter, favoriteOnly, files, roleFilter, searchTerm]);

  const tree = useMemo(() => buildTree(filteredFiles), [filteredFiles]);

  const groupedFolders = useMemo(() => {
    const groups = new Map<string, RuntimeFileRecord[]>();
    for (const file of filteredFiles) {
      const directory = directoryForRecord(file);
      const existing = groups.get(directory) ?? [];
      existing.push(file);
      groups.set(directory, existing);
    }
    return Array.from(groups.entries())
      .sort(([left], [right]) => compareFolderDirectories(left, right))
      .map(([directory, groupFiles]) => summarizeFolderGroup(directory, groupFiles));
  }, [filteredFiles]);

  const hasActiveFilters = favoriteOnly || roleFilter !== "all" || categoryFilter !== "all" || searchTerm.trim().length > 0;

  const handleToggleFavorite = async (file: RuntimeFileRecord) => {
    setPendingFavoriteId(file.file_id);
    try {
      await toggleFavorite(file.file_id, !file.favorite);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Failed to update file favorite.");
    } finally {
      setPendingFavoriteId(null);
    }
  };

  const toggleDirectory = (path: string) => {
    setExpandedDirectories((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  const setFileDragPayload = (event: DragEvent<HTMLElement>, file: RuntimeFileRecord) => {
    const displayName = fileNameForRecord(file);
    const token = file.location || file.file_id;
    const payload = encodeContextDragPayload({
      fileId: file.file_id,
      fromSection: "files",
      name: displayName,
      kind: categoryForRecord(file),
      token,
      label: displayName,
      detail: file.location || "File",
    });
    event.dataTransfer.setData(CONTEXT_FILE_DRAG_MIME, payload);
    event.dataTransfer.setData("text/plain", payload);
    event.dataTransfer.effectAllowed = "copy";
  };

  const renderFileRow = (
    file: RuntimeFileRecord,
    options: {
      dense?: boolean;
      showDirectory?: boolean;
    } = {},
  ) => {
    const displayName = fileNameForRecord(file);
    const directory = directoryForRecord(file);
    const dense = options.dense ?? false;
    const showDirectory = options.showDirectory ?? !dense;

    return (
      <div
        key={file.file_id}
        className={`files-panel__row group/filerow flex flex-row items-center justify-between gap-2 px-2 py-1.5 rounded-none transition-all cursor-pointer ${pendingFavoriteId === file.file_id ? "opacity-50" : ""}`}
        draggable
        onDragStart={(event) => setFileDragPayload(event, file)}
        onClick={() => setSelectedFile(file)}
        title={file.location || displayName}
      >
        <div className="flex items-center gap-3 flex-1 min-w-0 pr-2">
          <div className="files-panel__row-icon relative shrink-0 flex items-center justify-center w-6 h-6 rounded-none transition-colors shadow-sm">
            <WorkspaceSigil
              kind="file"
              size={dense ? 14 : 16}
              tone={file.favorite ? "accent" : "muted"}
            />
          </div>
          <div className="flex flex-col min-w-0 flex-1">
            <span className="files-panel__row-title truncate text-sm font-medium tracking-tight transition-colors block">
              {displayName}
            </span>
            <div className="files-panel__row-meta flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1 text-xs transition-opacity">
              {showDirectory && directory !== "Root" && (
                <span className="files-panel__row-directory min-w-0 break-words font-medium">
                  {directory}
                </span>
              )}
              {file.role && (
                <span className="files-panel__row-role uppercase tracking-wider font-semibold">
                  {file.role}
                </span>
              )}
              <span>{formatSize(file.size_bytes)}</span>
              {!dense && <span className="min-w-0 break-words">· {formatTimestamp(file.updated_at)}</span>}
            </div>
          </div>
        </div>

        <button
          aria-label={file.favorite ? `Unfavorite ${displayName}` : `Favorite ${displayName}`}
          draggable={false}
          disabled={pendingFavoriteId === file.file_id}
          onClick={(e) => { e.stopPropagation(); void handleToggleFavorite(file); }}
          title={file.favorite ? "Remove favorite" : "Add favorite"}
          type="button"
          className={`files-panel__favorite-btn shrink-0 p-1.5 rounded-none transition-all ${file.favorite ? "files-panel__favorite-btn--active opacity-100" : "opacity-0 group-hover/filerow:opacity-100 focus:opacity-100"}`}
        >
          <StarIcon filled={file.favorite} className="w-3.5 h-3.5" />
        </button>
      </div>
    );
  };

  const renderTreeNode = (node: FileTreeNode, depth = 0): ReactNode => {
    const directoryNodes = Array.from(node.children.values()).sort((left, right) => left.name.localeCompare(right.name));
    const fileNodes = [...node.files].sort((left, right) => fileNameForRecord(left).localeCompare(fileNameForRecord(right)));

    return (
      <div key={node.path || "root"} className="space-y-[2px]">
        {directoryNodes.map((child) => {
          const isExpanded = expandedDirectories.has(child.path);
          const fileCount = countDescendantFiles(child);
          return (
            <div key={child.path} className="flex flex-col">
              <button
                className="files-panel__tree-folder group/folder flex items-center w-full px-2 py-1.5 rounded-none transition-colors text-left focus:outline-none focus:ring-1"
                onClick={() => toggleDirectory(child.path)}
                type="button"
              >
                <div className={`shrink-0 w-4 h-4 mr-1 flex items-center justify-center transition-transform duration-200 ${isExpanded ? "rotate-90 files-panel__tree-folder-arrow files-panel__tree-folder-arrow--open" : "files-panel__tree-folder-arrow"}`}>
                  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M9 18l6-6-6-6"/></svg>
                </div>
                <FolderIcon open={isExpanded} className={`files-panel__tree-folder-icon shrink-0 w-4 h-4 mr-2 transition-colors${isExpanded ? " files-panel__tree-folder-icon--open" : ""}`} />
                <span className="files-panel__row-title font-medium text-sm truncate tracking-wide flex-1 min-w-0">
                  {child.name}
                </span>
                <span className="files-panel__tree-count text-xs px-1.5 py-0.5 rounded-none ml-2 transition-colors shadow-sm font-semibold shrink-0">
                  {fileCount}
                </span>
              </button>
              {isExpanded && (
                <div className="files-panel__tree-branch mt-[2px] ml-[1.125rem] pl-1.5 space-y-[2px]">
                  {renderTreeNode(child, depth + 1)}
                </div>
              )}
            </div>
          );
        })}
        {fileNodes.length > 0 && (
          <div className="mt-[2px] space-y-[2px]">
            {fileNodes.map((file) => renderFileRow(file, { dense: true }))}
          </div>
        )}
      </div>
    );
  };

  const renderFileGridCard = (file: RuntimeFileRecord) => {
    const displayName = fileNameForRecord(file);
    const directory = directoryForRecord(file);
    const category = categoryForRecord(file);
    const categoryText = categoryLabel(category);
    const preview = file.preview?.trim() || file.description?.trim() || file.notes?.trim();
    const updatedAtLabel = formatRelativeTime(file.updated_at);

    return (
      <div
        aria-label={`Open ${displayName}`}
        key={file.file_id}
        className="files-panel__grid-card group/filecard flex min-h-[132px] flex-col rounded-none p-3 text-left transition-all"
        draggable
        onClick={() => setSelectedFile(file)}
        onDragStart={(event) => setFileDragPayload(event, file)}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            setSelectedFile(file);
          }
        }}
        role="button"
        tabIndex={0}
      >
        <div className="flex items-start justify-between gap-2.5">
          <div className="flex min-w-0 items-start gap-2.5">
            <div className="files-panel__grid-icon flex h-9 w-9 shrink-0 items-center justify-center rounded-none">
              <WorkspaceSigil kind="file" size={16} tone={file.favorite ? "accent" : "muted"} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="files-panel__grid-title line-clamp-2 break-words text-sm font-semibold leading-5 tracking-tight">{displayName}</div>
              <div className="files-panel__grid-directory mt-1 truncate text-xs">
                {directory === "Root" ? "Workspace root" : directory}
              </div>
            </div>
          </div>
          <button
            aria-label={file.favorite ? `Unfavorite ${displayName}` : `Favorite ${displayName}`}
            draggable={false}
            disabled={pendingFavoriteId === file.file_id}
            onClick={(event) => {
              event.stopPropagation();
              void handleToggleFavorite(file);
            }}
            title={file.favorite ? "Remove favorite" : "Add favorite"}
            type="button"
            className={`files-panel__favorite-btn shrink-0 rounded-none p-1.5 transition-all ${file.favorite ? "files-panel__favorite-btn--active" : ""}`}
          >
            <StarIcon filled={file.favorite} className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
          <span className="files-panel__chip">{categoryText}</span>
          <span className="files-panel__chip">{formatSize(file.size_bytes)}</span>
          <span className="files-panel__chip">{updatedAtLabel}</span>
          {file.role ? <span className="files-panel__chip">{file.role}</span> : null}
        </div>

        <div className="files-panel__grid-preview mt-2 flex-1 overflow-hidden text-xs leading-5">
          {preview ? (
            <p className="line-clamp-2 whitespace-pre-wrap">{preview}</p>
          ) : (
            <p className="files-panel__grid-placeholder">Open for details and preview.</p>
          )}
        </div>
      </div>
    );
  };

  const selectedFileDetails = selectedFile
    ? [
        { label: "Path", value: selectedFile.location || "-" },
        { label: "Role", value: selectedFile.role || "-" },
        { label: "Type", value: selectedFile.media_type || "-" },
        { label: "Size", value: formatSize(selectedFile.size_bytes) },
        { label: "Created", value: formatTimestamp(selectedFile.created_at) },
        { label: "Updated", value: formatTimestamp(selectedFile.updated_at) },
        { label: "Storage", value: selectedFile.storage_mode || "-" },
      ]
    : [];

  useEffect(() => {
    if (!interactionFileRequest?.path || files.length === 0) {
      return;
    }
    const targetPath = normalizeLocation(interactionFileRequest.path);
    const matchedFile = files.find((file) => {
      const location = normalizeLocation(file.location || "");
      const title = normalizeLocation(file.title || "");
      return location === targetPath || title === targetPath;
    });
    if (!matchedFile) {
      return;
    }
    setSelectedFile((current) =>
      current?.file_id === matchedFile.file_id ? current : matchedFile,
    );
    setInteractionFileRequest((current) =>
      current?.requestId === interactionFileRequest.requestId ? null : current,
    );
  }, [files, interactionFileRequest, setInteractionFileRequest]);

  return (
    <section className="files-panel flex flex-col h-full shadow-2xl relative overflow-hidden group/container">
      <div className="files-panel__ambient absolute top-[-20%] right-[-10%] w-[150%] h-[50%] pointer-events-none rounded-none" />

      <input
        ref={fileInputRef}
        multiple
        onChange={(event) => {
          const selectedFiles = event.target.files;
          if (selectedFiles && selectedFiles.length > 0) {
            void handleFilesSelected(selectedFiles);
          }
          event.target.value = "";
        }}
        className="hidden"
        type="file"
      />

      <div className="flex-1 flex flex-col z-10 w-full min-h-0 relative">
        {!projectId ? (
          <div className="files-panel__empty-state flex flex-col items-center justify-center p-8 text-center h-full gap-5">
            <div className="files-panel__empty-iconbox w-16 h-16 rounded-none flex items-center justify-center shadow-inner relative overflow-hidden group/iconbox shrink-0 border border-[var(--app-border-strong)]">
               <div className="files-panel__empty-iconglow absolute inset-0 opacity-0 group-hover/iconbox:opacity-100 transition-opacity duration-500" />
               <WorkspaceSigil kind="file" size={28} tone="muted" />
            </div>
            <div>
              <h3 className="files-panel__empty-title text-sm font-semibold tracking-wide mb-1.5 uppercase">Select a project</h3>
              <p className="files-panel__empty-copy text-xs leading-relaxed max-w-[280px]">
                Pick a project in the left rail to browse, upload, and organize workspace files.
              </p>
            </div>
          </div>
        ) : (
          <>
            <div className="files-panel__header flex flex-col p-3 gap-3 sticky top-0 z-20 shadow-sm shrink-0">
              <div className="flex items-center gap-x-2 gap-y-2 flex-wrap">
                <div className="relative flex-1 group/search">
                  <SearchIcon className="files-panel__search-icon absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 transition-colors" />
                  <input
                    className="files-panel__search-input w-full rounded-lg py-2 pl-9 pr-8 text-[13px] focus:outline-none focus:ring-1 transition-all tracking-wide"
                    onChange={(e) => setSearchTerm(e.target.value)}
                    placeholder="Search files..."
                    type="text"
                    value={searchTerm}
                  />
                  {hasActiveFilters && (
                    <button
                      className="files-panel__clear-btn absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded-md transition-colors"
                      onClick={() => {
                        setSearchTerm("");
                        setFavoriteOnly(false);
                        setRoleFilter("all");
                        setCategoryFilter("all");
                      }}
                      title="Clear filters"
                    >
                      <ClearIcon className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>

                <div className="files-panel__action-cluster flex items-center gap-1 p-1 rounded-none shrink-0 border border-[var(--app-border-strong)]">
                   <button
                     className="files-panel__icon-btn p-1.5 rounded-none transition-all group/btn border border-transparent hover:border-[var(--app-border)]"
                     onClick={() => fileInputRef.current?.click()}
                     title="Add File"
                   >
                     <PlusIcon className="w-4 h-4 group-hover/btn:scale-110 transition-transform" />
                   </button>
                   <button
                     className="files-panel__icon-btn p-1.5 rounded-none transition-all group/btn border border-transparent hover:border-[var(--app-border)]"
                     onClick={() => requestDrawOpen("files")}
                     title="Draw Canvas"
                   >
                     <DrawIcon className="w-4 h-4 group-hover/btn:scale-110 transition-transform" />
                   </button>
                   <div className="files-panel__divider w-px h-4 mx-1" />
                   <button
                     className="files-panel__icon-btn p-1.5 rounded-none transition-all group/btn border border-transparent hover:border-[var(--app-border)]"
                     onClick={() => void refreshFiles()}
                     title="Refresh"
                   >
                     <RefreshIcon className="w-4 h-4 group-active/btn:rotate-180 transition-transform duration-300" />
                   </button>
                </div>
              </div>

              <div className="files-panel__subtoolbar flex flex-wrap items-center justify-between gap-y-2 gap-x-2 text-xs">
                <div className="flex items-center gap-2 flex-1 min-w-0">
                  <select
                    className="files-panel__select focus:outline-none cursor-pointer rounded-none pl-1 pr-0 py-1 transition-colors file-select border border-[var(--app-border-strong)] max-w-full text-ellipsis"
                    onChange={(e) => setRoleFilter(e.target.value)}
                    value={roleFilter}
                  >
                    <option className="files-panel__select-option" value="all">All roles</option>
                    {roleOptions.map((role) => (
                      <option className="files-panel__select-option" key={role} value={role}>{role}</option>
                    ))}
                  </select>
                  <div className="files-panel__divider-dot w-1 h-1 rounded-none" />
                  <select
                    className="files-panel__select focus:outline-none cursor-pointer rounded-none pl-1 pr-0 py-1 transition-colors file-select border border-[var(--app-border-strong)] max-w-full text-ellipsis"
                    onChange={(e) => setCategoryFilter(e.target.value as FileCategory)}
                    value={categoryFilter}
                  >
                    <option className="files-panel__select-option" value="all">All types</option>
                    <option className="files-panel__select-option" value="image">Images</option>
                    <option className="files-panel__select-option" value="video">Videos</option>
                    <option className="files-panel__select-option" value="document">Documents</option>
                    <option className="files-panel__select-option" value="code">Code</option>
                    <option className="files-panel__select-option" value="other">Other</option>
                  </select>
                </div>

                <div className="files-panel__action-cluster files-panel__action-cluster--compact flex items-center gap-1 p-1 rounded-none shrink-0 border border-[var(--app-border-strong)]">
                   <button
                     className={`files-panel__mode-btn p-1.5 rounded-none relative overflow-hidden transition-all flex items-center gap-1.5 border border-transparent ${favoriteOnly ? "files-panel__mode-btn--favorite files-panel__mode-btn--active border-[var(--app-border)] shadow-sm" : "hover:border-[var(--app-border)]"}`}
                     onClick={() => setFavoriteOnly((prev) => !prev)}
                     title="Favorites"
                   >
                     {favoriteOnly && <div className="absolute inset-0 border rounded-none pointer-events-none files-panel__favorite-outline" />}
                     <StarIcon filled={favoriteOnly} className="w-3.5 h-3.5" />
                   </button>
                   <div className="files-panel__divider w-px h-3 mx-0.5" />
                    <button
                      className={`files-panel__mode-btn p-1.5 rounded-none transition-all border border-transparent ${viewMode === "tree" ? "files-panel__mode-btn--active border-[var(--app-border)] shadow-sm" : "hover:border-[var(--app-border)]"}`}
                      onClick={() => setViewMode("tree")}
                      title="Tree View"
                    >
                     <TreeIcon className="w-3.5 h-3.5" />
                   </button>
                    <button
                      className={`files-panel__mode-btn p-1.5 rounded-none transition-all border border-transparent ${viewMode === "folders" ? "files-panel__mode-btn--active border-[var(--app-border)] shadow-sm" : "hover:border-[var(--app-border)]"}`}
                      onClick={() => setViewMode("folders")}
                      title="Folders View"
                    >
                      <FolderIcon open={false} className="w-3.5 h-3.5" />
                    </button>
                    <button
                      className={`files-panel__mode-btn p-1.5 rounded-none transition-all border border-transparent ${viewMode === "grid" ? "files-panel__mode-btn--active border-[var(--app-border)] shadow-sm" : "hover:border-[var(--app-border)]"}`}
                      onClick={() => setViewMode("grid")}
                      title="Grid View"
                    >
                      <GridIcon className="w-3.5 h-3.5" />
                    </button>
                 </div>
               </div>
             </div>

            <div className="files-panel__content flex-1 overflow-y-auto overflow-x-hidden p-3 relative min-h-0 isolate">
              {loading && files.length === 0 ? (
                <div className="files-panel__empty-state flex flex-col items-center justify-center p-8 text-center h-full gap-4 opacity-70">
                  <div className="w-10 h-10 border-2 border-blue-500/20 border-t-blue-500 rounded-full animate-spin mb-2" />
                  <div>
                    <h3 className="files-panel__empty-title text-sm font-semibold tracking-wide mb-1.5 uppercase">Scanning workspace</h3>
                    <p className="files-panel__empty-copy text-xs max-w-[200px] leading-relaxed">
                      Pulling the latest runtime file index for this project.
                    </p>
                  </div>
                </div>
              ) : pendingUploadCount > 0 ? (
                <div className="files-panel__empty-state flex flex-col items-center justify-center p-8 text-center h-full gap-4">
                  <div className="w-10 h-10 border-2 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin mb-2" />
                  <div>
                    <h3 className="files-panel__empty-title text-sm font-semibold tracking-wide mb-1.5 uppercase">
                      Saving {pendingUploadCount} file{pendingUploadCount === 1 ? "" : "s"}
                    </h3>
                    <p className="files-panel__empty-copy text-xs max-w-[200px] leading-relaxed">
                      Uploads stay in the active project and will appear here as soon as they finish.
                    </p>
                  </div>
                </div>
              ) : error ? (
                <div className="files-panel__empty-state flex flex-col items-center justify-center p-8 text-center h-full gap-5">
                  <div className="w-16 h-16 rounded-none bg-red-500/10 flex items-center justify-center shadow-inner border border-red-500/20 text-red-400 shrink-0 border border-[var(--app-border-strong)]">
                      <WorkspaceSigil kind="file" size={28} tone="muted" />
                  </div>
                  <div>
                    <h3 className="files-panel__error-title text-sm font-semibold tracking-wide mb-1.5 uppercase">Couldn&apos;t load files</h3>
                    <p className="text-xs text-red-400/70 max-w-[200px] leading-relaxed">{error.message}</p>
                  </div>
                </div>
              ) : filteredFiles.length === 0 ? (
                <div className="files-panel__empty-state flex flex-col items-center justify-center p-8 text-center h-full gap-5">
                  <div className="files-panel__empty-iconbox files-panel__empty-iconbox--muted w-16 h-16 rounded-3xl flex items-center justify-center shadow-inner opacity-60 shrink-0">
                      <WorkspaceSigil kind="file" size={28} tone="muted" />
                  </div>
                  <div>
                    <h3 className="files-panel__empty-title text-sm font-semibold tracking-wide mb-1.5 uppercase">
                      {hasActiveFilters ? "No matches found" : "Workspace is empty"}
                    </h3>
                    <p className="files-panel__empty-copy text-xs max-w-[200px] leading-relaxed mb-4">
                      {hasActiveFilters
                        ? "Try broadening your search or clearing active filters."
                        : "Upload files or open the draw canvas to add context."}
                    </p>
                    {hasActiveFilters && (
                      <button 
                        onClick={() => { setSearchTerm(""); setFavoriteOnly(false); setRoleFilter("all"); setCategoryFilter("all"); }}
                        className="files-panel__secondary-btn px-4 py-2 rounded-lg text-xs font-semibold uppercase tracking-wider transition-colors border hover:shadow-lg"
                      >
                        Clear filters
                      </button>
                    )}
                  </div>
                </div>
              ) : viewMode === "tree" ? (
                <div className="pb-4 pr-1">{renderTreeNode(tree)}</div>
              ) : viewMode === "folders" ? (
                <div className="pb-4 space-y-3 min-w-0">
                  {groupedFolders.map((group) => (
                    <div
                      key={group.directory}
                      className="files-panel__folder-card min-w-0 overflow-hidden rounded-[1.1rem]"
                    >
                      <div className="files-panel__folder-header px-4 py-3">
                        <div className="flex min-w-0 items-start justify-between gap-3">
                          <div className="flex min-w-0 items-start gap-3">
                            <div className="files-panel__folder-icon mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl">
                              <FolderIcon open className="h-4 w-4" />
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="files-panel__folder-title text-[13px] font-semibold tracking-tight truncate">
                                {group.displayName}
                              </div>
                              <div className="files-panel__folder-meta mt-1 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[11px]">
                                <span className="min-w-0 break-words">
                                  {group.directory === "Root"
                                    ? "Top level files"
                                    : group.parentPath ?? "Top level folder"}
                                </span>
                              </div>
                            </div>
                          </div>
                          <span className="files-panel__folder-badge shrink-0 rounded-full px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.16em]">
                            {group.fileCount} {group.fileCount === 1 ? "file" : "files"}
                          </span>
                        </div>
                        <div className="files-panel__folder-meta mt-3 flex flex-wrap items-center gap-2 text-[10px] uppercase tracking-[0.18em]">
                          <span className="files-panel__chip px-2.5 py-1">
                            {formatSize(group.totalSizeBytes)}
                          </span>
                          {group.lastUpdatedAt ? (
                            <span className="files-panel__chip px-2.5 py-1">
                              Updated {formatRelativeTime(group.lastUpdatedAt)}
                            </span>
                          ) : null}
                        </div>
                      </div>
                      <div className="space-y-1.5 p-2 min-w-0">
                         {group.files.map((file) => renderFileRow(file, { dense: true, showDirectory: true }))}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-[repeat(auto-fill,minmax(min(180px,100%),1fr))] gap-2.5 pb-4">
                  {filteredFiles.map((file) => renderFileGridCard(file))}
                </div>
              )}
            </div>
          </>
        )}
      </div>

      <OverviewOverlay
        onClose={() => setSelectedFile(null)}
        open={selectedFile !== null}
        subtitle={selectedFile?.location || undefined}
        title={selectedFile ? fileNameForRecord(selectedFile) : "File overview"}
      >
        {selectedFile ? (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,0.95fr)_minmax(280px,0.75fr)]">
            <section className="space-y-4">
              <div className="rounded-2xl border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-2 text-xs font-semibold uppercase tracking-[0.22em] text-[var(--app-text-dim)]">Summary</div>
                <div className="space-y-3 text-sm leading-6 text-[var(--app-text)]">
                  <p>{selectedFile.description || selectedFile.notes || "No description is available for this file."}</p>
                  {selectedFile.preview ? (
                    <div>
                      <div className="mb-1 text-xs font-semibold uppercase tracking-[0.18em] text-[var(--app-text-dim)]">Preview</div>
                      <pre className="files-panel__preview-block max-h-[340px] overflow-auto whitespace-pre-wrap rounded-xl border p-3 text-[12px] leading-6">
                        {selectedFile.preview}
                      </pre>
                    </div>
                  ) : null}
                </div>
              </div>
            </section>

            <aside className="space-y-4">
              <div className="rounded-2xl border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-[var(--app-text-dim)]">Details</div>
                <div className="space-y-3">
                  {selectedFileDetails.map((detail) => (
                    <div key={detail.label}>
                      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--app-text-dim)]">{detail.label}</div>
                      <div className="mt-1 break-words text-sm text-[var(--app-text)]">{detail.value}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-[var(--app-text-dim)]">Tags</div>
                {selectedFile.tags.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {selectedFile.tags.map((tag) => (
                      <span key={tag} className="rounded-full border border-[var(--app-border-subtle)] px-2.5 py-1 text-xs text-[var(--app-text)]">
                        {tag}
                      </span>
                    ))}
                  </div>
                ) : (
                  <div className="text-sm text-[var(--app-text-dim)]">No tags attached.</div>
                )}
              </div>

              <div className="rounded-2xl border border-[var(--app-border)] bg-[var(--app-surface,rgba(255,255,255,0.02))] p-4">
                <div className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-[var(--app-text-dim)]">Help Setup</div>
                <div className="space-y-3">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--app-text-dim)]">Model</div>
                    <div className="mt-1 break-words text-sm text-[var(--app-text)]">{helpDetails.modelLabel}</div>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--app-text-dim)]">Thinking</div>
                    <div className="mt-1 break-words text-sm text-[var(--app-text)]">
                      {helpDetails.showThinking ? `Shown as ${helpDetails.thinkingDisplay}` : "Hidden"}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--app-text-dim)]">Query mode</div>
                    <div className="mt-1 break-words text-sm text-[var(--app-text)]">{helpDetails.queryMode}</div>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--app-text-dim)]">Tooling</div>
                    <div className="mt-1 break-words text-sm text-[var(--app-text)]">{helpDetails.executionMode}</div>
                  </div>
                  <div className="text-sm text-[var(--app-text-dim)]">
                    Details cards: {helpDetails.showToolDetails ? "on" : "off"} · Governed progress: {helpDetails.showGovernedProgress ? "on" : "off"} · Follow-up: {helpDetails.showFollowUpPrompt ? "on" : "off"}
                  </div>
                </div>
              </div>
            </aside>
          </div>
        ) : null}
      </OverviewOverlay>
    </section>
  );
}
