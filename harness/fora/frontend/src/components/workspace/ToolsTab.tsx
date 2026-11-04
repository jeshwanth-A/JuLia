"use client";

import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type MouseEvent as ReactMouseEvent,
} from "react";

import {
  createTool,
  deleteTool,
  listProjects,
  listTools,
  testTool,
  updateTool,
  type ProjectRecord,
  type ToolCreatePayload,
  type ToolRecord,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { CONTEXT_FILE_DRAG_MIME, encodeContextDragPayload } from "./contextDrag";
import {
  QUERY_ATTACH_TOKEN_EVENT,
  TOOLS_STATE_CHANGE_EVENT,
} from "./WorkspaceEventContexts";
import { useWorkspaceState } from "./WorkspaceStateContext";
import { WorkspaceSigil } from "./WorkspaceSigil";

export type ToolsViewMode = "tree" | "grid";
type ToolScopeId = "__forge__" | "__all__" | string;

export type ScopedToolRecord = ToolRecord & {
  scopeProjectId?: string | null;
  scopeProjectName?: string | null;
};

type ToolEditorMode = "create" | "edit";

interface ToolEditorState {
  mode: ToolEditorMode;
  tool?: ScopedToolRecord;
}

interface ToolFormState {
  name: string;
  description: string;
  parametersJson: string;
  defaultsJson: string;
  handlerCode: string;
  blueprintJson: string;
  testArgsJson: string;
  secretRequirementsJson: string;
  secretValuesJson: string;
  networkAccess: boolean;
  networkAllowlist: string;
}

interface ToolActionMenuState {
  tool: ScopedToolRecord;
  x: number;
  y: number;
}

interface ToolCategoryGroup {
  id: string;
  name: string;
  tools: ScopedToolRecord[];
}

const FORGE_SCOPE_ID = "__forge__";
const ALL_SCOPE_ID = "__all__";
const ALL_PROJECTS_LABEL = "All Projects";
const HIDDEN_AUTHORITY_CLASSES = new Set([
  "kernel_primitive",
  "compatibility_hidden",
  "deprecated_remove",
]);

const EMPTY_TOOL_FORM: ToolFormState = {
  name: "",
  description: "",
  parametersJson: "{}",
  defaultsJson: "{}",
  handlerCode: "",
  blueprintJson: "{}",
  testArgsJson: "{}",
  secretRequirementsJson: "[]",
  secretValuesJson: "{}",
  networkAccess: false,
  networkAllowlist: "",
};

const AUTHORITY_LABELS: Record<string, string> = {
  locked_base: "Locked base",
  forge_domain: "Fora domain",
  gated_risky: "Gated",
  project_package: "Scoped",
};

const CATEGORY_LABELS: Record<string, string> = {
  files: "File Operations",
  execution: "Runs & Execution",
  run: "Runs & Execution",
  drawings: "Drawings & Canvas",
  vision: "Vision & Media",
  items: "Items & Work",
  memory: "Items & Work",
  store: "Store & Packages",
  tools: "Tool Management",
  web: "Web & Research",
  project: "Custom & Scoped",
  dynamic: "Custom & Scoped",
  kernel: "Kernel & System",
  system: "System Builtins",
};

function humanizeToken(token: string): string {
  const cleaned = token.replace(/[_-]+/g, " ").trim();
  return cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : token;
}

function categoryLabel(category?: string | null): string {
  const key = String(category || "").trim().toLowerCase();
  return CATEGORY_LABELS[key] || humanizeToken(key || "General");
}

function projectLabel(project: ProjectRecord): string {
  const name = String(project.name ?? "").trim();
  if (name) return name;
  return String(project.id ?? "").trim() || "Project";
}

function compareProjects(left: ProjectRecord, right: ProjectRecord): number {
  return projectLabel(left).localeCompare(projectLabel(right), undefined, { sensitivity: "base" });
}

function isSystemTool(tool: ToolRecord): boolean {
  const scopeClass = String(tool.scope_class ?? "").trim().toLowerCase();
  if (scopeClass === "system") return true;
  if (["project", "workspace", "package", "user"].includes(scopeClass)) return false;
  const toolType = String(tool.tool_type ?? "").trim().toLowerCase();
  return !tool.project_id && !tool.package_id && toolType === "system";
}

function normalizedMetadata(value: unknown): string {
  return String(value ?? "").trim().toLowerCase();
}

function toolAuthorityClass(tool: ToolRecord): string {
  return normalizedMetadata(tool.authority_class);
}

function toolUiVisibility(tool: ToolRecord): string {
  return normalizedMetadata(tool.ui_visibility);
}

function isNormalRailTool(tool: ToolRecord): boolean {
  const authorityClass = toolAuthorityClass(tool);
  return toolUiVisibility(tool) !== "hidden" && !HIDDEN_AUTHORITY_CLASSES.has(authorityClass);
}

function authorityLabel(tool: ToolRecord): string {
  const authorityClass = toolAuthorityClass(tool);
  if (authorityClass && AUTHORITY_LABELS[authorityClass]) return AUTHORITY_LABELS[authorityClass];
  const uiVisibility = toolUiVisibility(tool);
  if (uiVisibility === "gated") return "Gated";
  if (uiVisibility === "scoped") return "Scoped";
  return isSystemTool(tool) ? "Fora" : "Scoped";
}

function riskLabel(tool: ToolRecord): string | null {
  const riskLevel = normalizedMetadata(tool.risk_level);
  if (!riskLevel || riskLevel === "routine" || riskLevel === "low") return null;
  return humanizeToken(riskLevel);
}

function matchesToolSearch(tool: ScopedToolRecord, searchTerm: string): boolean {
  const term = searchTerm.trim().toLowerCase();
  if (!term) return true;
  return [
    tool.id,
    tool.name,
    tool.description,
    tool.category,
    categoryLabel(tool.category),
    tool.tool_type,
    tool.scope_class,
    tool.scopeProjectName,
    tool.authority_class,
    tool.ui_visibility,
    tool.risk_level,
    tool.source_owner,
    authorityLabel(tool),
  ].join(" ").toLowerCase().includes(term);
}

function toolProjectId(tool: ScopedToolRecord): string | null {
  return String(tool.project_id ?? tool.scopeProjectId ?? "").trim() || null;
}

function isDynamicScopedTool(tool: ScopedToolRecord): boolean {
  if (isSystemTool(tool)) return false;
  const source = String(tool.source ?? "").trim().toLowerCase();
  return tool.is_dynamic === true || source === "dynamic" || source === "project";
}

function toolParametersForEdit(tool: ScopedToolRecord): Record<string, unknown> {
  const properties: Record<string, unknown> = { ...(tool.schema?.properties ?? {}) };
  const required = new Set(tool.schema?.required ?? []);
  for (const [key, value] of Object.entries(properties)) {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      properties[key] = { ...value, required: required.has(key) };
    }
  }
  return properties;
}

function editorStateFromTool(tool: ScopedToolRecord): ToolFormState {
  const metadata = tool.metadata ?? {};
  const blueprint = tool.blueprint ?? (metadata.blueprint as Record<string, unknown> | undefined) ?? {};
  return {
    name: tool.name || tool.id,
    description: tool.description || "",
    parametersJson: JSON.stringify(toolParametersForEdit(tool), null, 2),
    defaultsJson: JSON.stringify(tool.parameters ?? {}, null, 2),
    handlerCode: "",
    blueprintJson: JSON.stringify(blueprint, null, 2),
    testArgsJson: "{}",
    secretRequirementsJson: JSON.stringify(tool.secret_requirements ?? metadata.secret_requirements ?? [], null, 2),
    secretValuesJson: "{}",
    networkAccess: Boolean(tool.network_access ?? metadata.network_access),
    networkAllowlist: Array.isArray(tool.network_allowlist ?? metadata.network_allowlist)
      ? (tool.network_allowlist ?? (metadata.network_allowlist as string[])).join("\n")
      : "",
  };
}

function parseJsonField<T>(value: string, fallback: T, label: string): T {
  const text = value.trim();
  if (!text) return fallback;
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new Error(`${label} must be valid JSON.`);
  }
  const expectsArray = Array.isArray(fallback);
  if (
    parsed === null ||
    typeof parsed !== "object" ||
    Array.isArray(parsed) !== expectsArray
  ) {
    throw new Error(`${label} must be a JSON ${expectsArray ? "array" : "object"}.`);
  }
  return parsed as T;
}

function authoritySummary(tools: ScopedToolRecord[]) {
  return tools.reduce(
    (summary, tool) => {
      const authorityClass = toolAuthorityClass(tool);
      if (authorityClass === "locked_base") summary.locked += 1;
      else if (authorityClass === "forge_domain") summary.domain += 1;
      else if (authorityClass === "gated_risky") summary.gated += 1;
      else if (authorityClass === "project_package" || !isSystemTool(tool)) summary.scoped += 1;
      else summary.other += 1;
      return summary;
    },
    { locked: 0, domain: 0, gated: 0, scoped: 0, other: 0 },
  );
}

function RefreshIcon() {
  return (
    <svg aria-hidden="true" fill="none" height="16" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" viewBox="0 0 24 24" width="16">
      <polyline points="23 4 23 10 17 10" />
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg aria-hidden="true" fill="none" height="16" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" viewBox="0 0 24 24" width="16">
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </svg>
  );
}

function SearchIcon({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" className={className} fill="none" height="16" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" viewBox="0 0 24 24" width="16">
      <circle cx="11" cy="11" r="8" />
      <line x1="21" x2="16.65" y1="21" y2="16.65" />
    </svg>
  );
}

function FolderIcon({ open }: { open: boolean }) {
  return (
    <svg aria-hidden="true" fill={open ? "currentColor" : "none"} height="16" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" viewBox="0 0 24 24" width="16">
      {open ? <path d="M3 7h18l-2 11H5L3 7z" /> : <path d="M3 7h5l2 2h11v9H3V7z" />}
    </svg>
  );
}

interface ToolInspectorProps {
  tool: ScopedToolRecord;
  onClose: () => void;
  onToggle: (tool: ScopedToolRecord) => void;
  onTest: (tool: ScopedToolRecord, args: Record<string, unknown>) => Promise<unknown>;
  onEdit?: (tool: ScopedToolRecord) => void;
  onDelete?: (tool: ScopedToolRecord) => void;
}

function ToolInspector({
  tool,
  onClose,
  onToggle,
  onTest,
  onEdit,
  onDelete,
}: ToolInspectorProps) {
  const [activeTab, setActiveTab] = useState<"overview" | "test" | "schema">("overview");
  const [testArgs, setTestArgs] = useState<string>(() => JSON.stringify(tool.parameters || {}, null, 2));
  const [testRunning, setTestRunning] = useState(false);
  const [testResult, setTestResult] = useState<(Record<string, unknown> & { passed?: boolean }) | null>(null);
  const [testError, setTestError] = useState<string | null>(null);

  const lockedTool = isSystemTool(tool);
  const dynamicScoped = isDynamicScopedTool(tool);
  const risk = riskLabel(tool);

  const schemaProperties = useMemo(() => {
    const props = tool.schema?.properties ?? {};
    const requiredSet = new Set(tool.schema?.required ?? []);
    return Object.entries(props).map(([key, value]) => {
      const field = (typeof value === "object" && value !== null ? value : {}) as Record<string, unknown>;
      return {
        name: key,
        type: typeof field.type === "string" ? field.type : "any",
        description: typeof field.description === "string" ? field.description : "",
        required: requiredSet.has(key),
        default: field.default !== undefined ? JSON.stringify(field.default) : null,
      };
    });
  }, [tool.schema]);

  const handleRunTest = async () => {
    setTestRunning(true);
    setTestError(null);
    setTestResult(null);
    try {
      const parsedArgs = parseJsonField<Record<string, unknown>>(testArgs, {}, "Test Arguments");
      const res = (await onTest(tool, parsedArgs)) as (Record<string, unknown> & { passed?: boolean }) | null;
      setTestResult(res);
    } catch (err) {
      setTestError(err instanceof Error ? err.message : "Test execution failed.");
    } finally {
      setTestRunning(false);
    }
  };

  const copyToolTag = () => {
    const tag = `#tool:${tool.id}`;
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(tag).then(
        () => toast.success(`Copied ${tag} to clipboard.`),
        () => toast.error("Could not copy to clipboard."),
      );
    }
  };

  return (
    <div
      className="files-panel__overview-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div aria-label="Tool overview" aria-modal="true" className="files-panel__overview-dialog" role="dialog">
        <div className="files-panel__inspector">
          <div className="files-panel__editor-head">
            <div className="route-stack" style={{ gap: 4, minWidth: 0 }}>
              <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
                <WorkspaceSigil kind="tool" size={20} tone={tool.enabled ? "accent" : "muted"} />
                <strong className="truncate text-base font-bold">{tool.name || tool.id}</strong>
                <button
                  className="route-chip cursor-pointer hover:bg-[var(--app-accent)] hover:text-white"
                  onClick={copyToolTag}
                  title="Copy #tool tag to clipboard"
                  type="button"
                >
                  #{tool.id}
                </button>
              </div>
            </div>

            <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
              {dynamicScoped && onEdit ? (
                <button
                  className="route-btn route-btn--secondary route-btn--small"
                  onClick={() => {
                    onClose();
                    onEdit(tool);
                  }}
                  type="button"
                >
                  Edit
                </button>
              ) : null}
              {dynamicScoped && onDelete ? (
                <button
                  className="route-btn route-btn--secondary route-btn--small text-[var(--app-error)]"
                  onClick={() => {
                    onClose();
                    onDelete(tool);
                  }}
                  type="button"
                >
                  Delete
                </button>
              ) : null}
              <button
                aria-label={tool.enabled ? `Disable ${tool.id}` : `Enable ${tool.id}`}
                className={`settings-toggle${tool.enabled ? " settings-toggle--on" : ""}`}
                onClick={() => onToggle(tool)}
                title={tool.enabled ? "Click to disable tool" : "Click to enable tool"}
                type="button"
              >
                <span className="settings-toggle__thumb" />
              </button>
              <button className="route-btn route-btn--secondary route-btn--small" onClick={onClose} type="button">
                Close
              </button>
            </div>
          </div>

          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap", marginTop: 12 }}>
            <span className="route-chip">{lockedTool ? "Fora Builtin" : tool.scopeProjectName || "Project"}</span>
            <span className="route-chip">{authorityLabel(tool)}</span>
            <span className="route-chip">{categoryLabel(tool.category || tool.tool_type)}</span>
            <span className="route-chip">{tool.enabled ? "Enabled" : "Disabled"}</span>
            {risk ? <span className="route-chip">Risk {risk}</span> : null}
            {tool.install_status ? <span className="route-chip">Install {humanizeToken(tool.install_status)}</span> : null}
            {tool.test_status ? <span className="route-chip">Test {humanizeToken(tool.test_status)}</span> : null}
          </div>

          <div className="route-inline" style={{ gap: 8, marginTop: 14, borderBottom: "1px solid var(--app-border)", paddingBottom: 8 }}>
            <button
              className={`route-btn route-btn--small ${activeTab === "overview" ? "route-btn--primary" : "route-btn--secondary"}`}
              onClick={() => setActiveTab("overview")}
              type="button"
            >
              Overview & Schema
            </button>
            <button
              className={`route-btn route-btn--small ${activeTab === "test" ? "route-btn--primary" : "route-btn--secondary"}`}
              onClick={() => setActiveTab("test")}
              type="button"
            >
              Test Runner
            </button>
            <button
              className={`route-btn route-btn--small ${activeTab === "schema" ? "route-btn--primary" : "route-btn--secondary"}`}
              onClick={() => setActiveTab("schema")}
              type="button"
            >
              Raw Schema
            </button>
          </div>

          <div className="files-panel__preview-block mt-3 p-3 overflow-auto" style={{ maxHeight: "420px" }}>
            {activeTab === "overview" && (
              <div className="route-stack" style={{ gap: 14 }}>
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--app-text-dim)] mb-1">Description</h4>
                  <p className="route-copy text-sm" style={{ margin: 0 }}>{tool.description || "No description provided."}</p>
                </div>

                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--app-text-dim)] mb-2">
                    Parameters ({schemaProperties.length})
                  </h4>
                  {schemaProperties.length === 0 ? (
                    <p className="route-empty text-xs">This tool accepts no arguments.</p>
                  ) : (
                    <div className="route-stack" style={{ gap: 6 }}>
                      {schemaProperties.map((prop) => (
                        <div
                          key={prop.name}
                          className="rounded-md border border-[var(--app-border)] p-2.5 bg-[var(--app-bg-inset)]"
                        >
                          <div className="flex items-center justify-between gap-2 mb-1">
                            <code className="font-bold text-xs text-[var(--app-accent)]">{prop.name}</code>
                            <div className="flex items-center gap-2">
                              <span className="route-chip text-[11px]">{prop.type}</span>
                              {prop.required ? <span className="route-chip text-[11px] text-[var(--app-accent)]">Required</span> : null}
                            </div>
                          </div>
                          {prop.description ? (
                            <p className="text-xs text-[var(--app-text-muted)] mb-1">{prop.description}</p>
                          ) : null}
                          {prop.default ? (
                            <p className="text-[11px] text-[var(--app-text-dim)]">Default: <code>{prop.default}</code></p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {activeTab === "test" && (
              <div className="route-stack" style={{ gap: 10 }}>
                <label className="files-panel__title-field">
                  <span>Test Arguments (JSON)</span>
                  <textarea
                    className="files-panel__content-editor"
                    onChange={(event) => setTestArgs(event.target.value)}
                    rows={6}
                    spellCheck={false}
                    style={{ minHeight: "130px" }}
                    value={testArgs}
                  />
                </label>
                <div className="flex justify-end">
                  <button
                    className="route-btn route-btn--primary route-btn--small"
                    disabled={testRunning}
                    onClick={() => { void handleRunTest(); }}
                    type="button"
                  >
                    {testRunning ? "Running Test..." : "Run Test"}
                  </button>
                </div>

                {testError ? <p className="route-error">{testError}</p> : null}

                {testResult ? (
                  <div className="rounded-md border border-[var(--app-border)] p-3 bg-[var(--app-bg-inset)]">
                    <div className="flex items-center justify-between mb-2">
                      <strong className="text-xs font-bold uppercase tracking-wider">Test Output</strong>
                      <span className={`route-chip ${testResult.passed ? "text-[var(--app-accent)]" : "text-[var(--app-error)]"}`}>
                        {testResult.passed ? "Passed" : "Failed"}
                      </span>
                    </div>
                    <pre className="files-panel__preview-text text-xs">
                      {JSON.stringify(testResult, null, 2)}
                    </pre>
                  </div>
                ) : null}
              </div>
            )}

            {activeTab === "schema" && (
              <div>
                <pre className="files-panel__preview-text text-xs">
                  {JSON.stringify(tool.schema ?? {}, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function ToolsTab() {
  const {
    state: { currentProjectId, isHydrated },
  } = useWorkspaceState();

  const [selectedScopeId, setSelectedScopeId] = useState<ToolScopeId>(currentProjectId || ALL_SCOPE_ID);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [systemTools, setSystemTools] = useState<ScopedToolRecord[]>([]);
  const [projectTools, setProjectTools] = useState<ScopedToolRecord[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [viewMode, setViewMode] = useState<ToolsViewMode>("tree");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingToolIds, setPendingToolIds] = useState<Set<string>>(new Set());
  const [lastActionStatus, setLastActionStatus] = useState<string | null>(null);
  const pendingToggleIdsRef = useRef(new Set<string>());
  const refreshRequestIdRef = useRef(0);
  const savingRef = useRef(false);
  const [saving, setSaving] = useState(false);

  const [collapsedCategories, setCollapsedCategories] = useState<Set<string>>(new Set());
  const [selectedTool, setSelectedTool] = useState<ScopedToolRecord | null>(null);
  const [toolActionMenu, setToolActionMenu] = useState<ToolActionMenuState | null>(null);

  const [editor, setEditor] = useState<ToolEditorState | null>(null);
  const [toolForm, setToolForm] = useState<ToolFormState>(EMPTY_TOOL_FORM);
  const draggedToolRef = useRef<ScopedToolRecord | null>(null);
  const editorDialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!editor) return;
    const previousFocus = document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null;
    editorDialogRef.current
      ?.querySelector<HTMLElement>("input, textarea, button")
      ?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setEditor(null);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, [editor]);

  const refreshTools = useCallback(async (signal?: AbortSignal) => {
    const requestId = ++refreshRequestIdRef.current;
    const isCurrentRequest = () => requestId === refreshRequestIdRef.current && !signal?.aborted;
    if (!isHydrated) {
      setLoading(true);
      return;
    }
    setLoading(true);
    try {
      const projectPayload = await listProjects(signal).catch((cause) => {
        if (signal?.aborted) throw cause;
        return { projects: [] };
      });
      if (!isCurrentRequest()) return;
      const projectRows = [...(projectPayload.projects ?? [])].sort(compareProjects);
      setProjects(projectRows);

      const targets = projectRows.length > 0
        ? projectRows
        : currentProjectId
          ? ([{ id: currentProjectId, name: "Current Project" }] as ProjectRecord[])
          : [];
      const payloads = targets.length > 0
        ? await Promise.all(targets.map((project) => listTools({ projectId: project.id }, signal).then((payload) => ({ payload, project }))))
        : [{ payload: await listTools(signal), project: null }];

      const systemById = new Map<string, ScopedToolRecord>();
      const projectByKey = new Map<string, ScopedToolRecord>();
      for (const entry of payloads) {
        for (const tool of entry.payload.tools ?? []) {
          if (!isNormalRailTool(tool)) continue;
          if (isSystemTool(tool)) {
            systemById.set(tool.id, { ...tool, scopeProjectId: null, scopeProjectName: "Fora" });
            continue;
          }
          const ownerProjectId = String(tool.project_id ?? entry.project?.id ?? "").trim() || null;
          const ownerProjectName = entry.project ? projectLabel(entry.project) : "Project";
          const key = `${ownerProjectId ?? "workspace"}:${tool.id}`;
          projectByKey.set(key, {
            ...tool,
            scopeProjectId: ownerProjectId,
            scopeProjectName: ownerProjectName,
          });
        }
      }

      if (!isCurrentRequest()) return;
      const nextSystemTools = Array.from(systemById.values()).sort((left, right) => left.name.localeCompare(right.name));
      const nextProjectTools = Array.from(projectByKey.values()).sort((left, right) => left.name.localeCompare(right.name));
      setSystemTools(nextSystemTools);
      setProjectTools(nextProjectTools);
      setSelectedTool((current) => {
        if (!current) return current;
        const refreshed = isSystemTool(current)
          ? nextSystemTools.find((tool) => tool.id === current.id)
          : nextProjectTools.find((tool) => tool.id === current.id && toolProjectId(tool) === toolProjectId(current));
        return refreshed ?? null;
      });
      setLoadError(null);
      setActionError(null);
    } catch (cause) {
      if (!isCurrentRequest()) return;
      setSystemTools([]);
      setProjectTools([]);
      setProjects([]);
      setLoadError(cause instanceof Error ? cause.message : "Failed to load tools.");
    } finally {
      if (isCurrentRequest()) setLoading(false);
    }
  }, [currentProjectId, isHydrated]);

  useEffect(() => {
    setSelectedScopeId((current) => {
      if (current === FORGE_SCOPE_ID || current === ALL_SCOPE_ID) return current;
      return currentProjectId || ALL_SCOPE_ID;
    });
  }, [currentProjectId]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshTools(controller.signal);
    return () => controller.abort();
  }, [refreshTools]);

  useEffect(() => {
    if (!toolActionMenu) return;
    const closeMenu = () => setToolActionMenu(null);
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeMenu();
    };
    window.addEventListener("click", closeMenu);
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("scroll", closeMenu, true);
    return () => {
      window.removeEventListener("click", closeMenu);
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("scroll", closeMenu, true);
    };
  }, [toolActionMenu]);

  const scopeButtons = useMemo(
    () => [
      { id: FORGE_SCOPE_ID, label: "Fora" },
      { id: ALL_SCOPE_ID, label: ALL_PROJECTS_LABEL },
      ...projects.map((project) => ({
        id: project.id,
        label: projectLabel(project),
      })),
    ],
    [projects],
  );

  const selectedScopeLabel = useMemo(() => {
    if (selectedScopeId === FORGE_SCOPE_ID) return "Fora";
    if (selectedScopeId === ALL_SCOPE_ID) return ALL_PROJECTS_LABEL;
    return projectLabel(projects.find((project) => project.id === selectedScopeId) ?? ({ id: selectedScopeId, name: "Current Project" } as ProjectRecord));
  }, [projects, selectedScopeId]);

  const visibleTools = useMemo(() => {
    const source = selectedScopeId === FORGE_SCOPE_ID
      ? systemTools
      : projectTools.filter((tool) => selectedScopeId === ALL_SCOPE_ID || toolProjectId(tool) === selectedScopeId);
    return source.filter((tool) => matchesToolSearch(tool, searchTerm));
  }, [projectTools, searchTerm, selectedScopeId, systemTools]);

  const visibleSummary = useMemo(() => authoritySummary(visibleTools), [visibleTools]);
  const summaryChips = useMemo(
    () => [
      { label: "Visible", count: visibleTools.length },
      { label: "Locked", count: visibleSummary.locked },
      { label: "Domain", count: visibleSummary.domain },
      { label: "Gated", count: visibleSummary.gated },
      { label: "Scoped", count: visibleSummary.scoped },
    ].filter((entry) => entry.label === "Visible" || entry.count > 0),
    [visibleSummary, visibleTools.length],
  );

  const toolCategories = useMemo<ToolCategoryGroup[]>(() => {
    const grouped = new Map<string, ScopedToolRecord[]>();
    for (const tool of visibleTools) {
      const catKey = String(tool.category || tool.tool_type || "other").trim().toLowerCase();
      const list = grouped.get(catKey) || [];
      list.push(tool);
      grouped.set(catKey, list);
    }
    return Array.from(grouped.entries()).map(([id, tools]) => ({
      id,
      name: categoryLabel(id),
      tools,
    })).sort((a, b) => a.name.localeCompare(b.name));
  }, [visibleTools]);

  const handleToggle = useCallback(async (tool: ScopedToolRecord) => {
    if (pendingToggleIdsRef.current.has(tool.id)) return;
    pendingToggleIdsRef.current.add(tool.id);
    setPendingToolIds((current) => new Set(current).add(tool.id));
    try {
      const response = await updateTool(tool.id, { enabled: !tool.enabled }, { projectId: toolProjectId(tool) });
      const updated = response.tool;
      if (isSystemTool(tool)) {
        setSystemTools((current) => current.map((item) => item.id === tool.id ? { ...updated, scopeProjectId: null, scopeProjectName: "Fora" } : item));
      } else {
        setProjectTools((current) => current.map((item) => {
          const sameTool = item.id === tool.id && toolProjectId(item) === toolProjectId(tool);
          return sameTool
            ? {
                ...updated,
                scopeProjectId: toolProjectId(tool),
                scopeProjectName: tool.scopeProjectName,
              }
            : item;
        }));
      }
      setSelectedTool((current) => current?.id === tool.id ? { ...current, ...updated } : current);
      setLastActionStatus(`${updated.name || updated.id} ${updated.enabled ? "enabled" : "disabled"}.`);
      window.dispatchEvent(new CustomEvent(TOOLS_STATE_CHANGE_EVENT, { detail: { toolId: tool.id, enabled: updated.enabled } }));
      setActionError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to update tool.";
      setActionError(message);
      setLastActionStatus(message);
    } finally {
      pendingToggleIdsRef.current.delete(tool.id);
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(tool.id);
        return next;
      });
    }
  }, []);

  const openCreateEditor = useCallback(() => {
    setEditor({ mode: "create" });
    setToolForm(EMPTY_TOOL_FORM);
    setLastActionStatus(null);
  }, []);

  const openEditEditor = useCallback((tool: ScopedToolRecord) => {
    setEditor({ mode: "edit", tool });
    setToolForm(editorStateFromTool(tool));
    setLastActionStatus(null);
  }, []);

  const selectedProjectIdForCreate = selectedScopeId !== FORGE_SCOPE_ID && selectedScopeId !== ALL_SCOPE_ID
    ? selectedScopeId
    : (projects[0]?.id ?? null);

  const handleSaveTool = useCallback(async () => {
    const projectId = editor?.mode === "edit" && editor.tool ? toolProjectId(editor.tool) : selectedProjectIdForCreate;
    if (!projectId) {
      setActionError("Choose a project scope before creating a tool.");
      return;
    }
    const name = toolForm.name.trim();
    const description = toolForm.description.trim();
    if (!name || !description) {
      setActionError("Tool name and description are required.");
      return;
    }
    if (savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setPendingToolIds((current) => new Set(current).add(name));
    try {
      const parameters = parseJsonField<Record<string, unknown>>(toolForm.parametersJson, {}, "Parameters");
      const defaults = parseJsonField<Record<string, unknown>>(toolForm.defaultsJson, {}, "Defaults");
      const blueprint = parseJsonField<Record<string, unknown>>(toolForm.blueprintJson, {}, "Blueprint");
      const secretRequirements = parseJsonField<unknown[]>(toolForm.secretRequirementsJson, [], "Secret requirements");
      const secretValues = parseJsonField<Record<string, unknown>>(toolForm.secretValuesJson, {}, "Secret values");
      const required = Object.entries(parameters).flatMap(([key, value]) =>
        value && typeof value === "object" && !Array.isArray(value) && (value as Record<string, unknown>).required === true
          ? [key]
          : [],
      );
      const properties = Object.fromEntries(Object.entries(parameters).map(([key, value]) => {
        if (!value || typeof value !== "object" || Array.isArray(value)) return [key, value];
        const property = { ...(value as Record<string, unknown>) };
        delete property.required;
        return [key, property];
      }));
      const payload: ToolCreatePayload = {
        name,
        description,
        interaction_type: "configure",
        category: "project",
        tool_type: "dynamic",
        parameters: { type: "object", properties, ...(required.length ? { required } : {}) },
        defaults,
        blueprint,
        planning_status: Object.keys(blueprint).length > 0 ? "reviewed" : "implicit",
        install_status: "installed",
        test_status: "untested",
        secret_requirements: secretRequirements,
        network_access: toolForm.networkAccess,
        network_allowlist: toolForm.networkAllowlist.split(/\r?\n|,/).map((item) => item.trim()).filter(Boolean),
        enabled: true,
        source: "dynamic",
      };
      if (toolForm.handlerCode.trim()) payload.handler_code = toolForm.handlerCode;
      if (Object.keys(secretValues).length > 0) payload.secret_values = secretValues;
      const response = await createTool(payload, { projectId });
      setLastActionStatus(`${response.tool.name || response.tool.id} saved.`);
      setEditor(null);
      setToolForm(EMPTY_TOOL_FORM);
      await refreshTools();
      setSelectedScopeId(projectId);
      setActionError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to save tool.";
      setActionError(message);
      setLastActionStatus(message);
    } finally {
      savingRef.current = false;
      setSaving(false);
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(name);
        return next;
      });
    }
  }, [editor, refreshTools, selectedProjectIdForCreate, toolForm]);

  const handleTestDynamicTool = useCallback(async (tool: ScopedToolRecord, explicitArgs?: Record<string, unknown>) => {
    const projectId = toolProjectId(tool);
    if (!projectId) return { passed: false, error: "No project scope found." };
    let args = explicitArgs;
    if (!args) {
      const rawArgs = window.prompt(`Test arguments for ${tool.id}`, "{}");
      if (rawArgs === null) return { passed: false, error: "Canceled" };
      args = parseJsonField<Record<string, unknown>>(rawArgs, {}, "Test arguments");
    }
    setPendingToolIds((current) => new Set(current).add(tool.id));
    try {
      const response = await testTool(tool.id, { arguments: args }, { projectId });
      setLastActionStatus(`${tool.id} test ${response.passed ? "passed" : "failed"}.`);
      await refreshTools();
      setActionError(response.passed ? null : response.error || "Tool test failed.");
      return response;
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to test tool.";
      setActionError(message);
      setLastActionStatus(message);
      throw cause;
    } finally {
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(tool.id);
        return next;
      });
    }
  }, [refreshTools]);

  const handleDeleteDynamicTool = useCallback(async (tool: ScopedToolRecord) => {
    const projectId = toolProjectId(tool);
    if (!projectId) return;
    if (!window.confirm(`Delete ${tool.id}?`)) return;
    setPendingToolIds((current) => new Set(current).add(tool.id));
    try {
      await deleteTool(tool.id, { projectId });
      setLastActionStatus(`${tool.id} deleted.`);
      await refreshTools();
      setActionError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to delete tool.";
      setActionError(message);
      setLastActionStatus(message);
    } finally {
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(tool.id);
        return next;
      });
    }
  }, [refreshTools]);

  const handleToolDragStart = useCallback((tool: ScopedToolRecord, event: DragEvent<HTMLElement>) => {
    draggedToolRef.current = tool;
    const payload = encodeContextDragPayload({
      fileId: tool.id,
      fromSection: "tool",
      name: tool.id,
      kind: "tool",
      token: tool.id,
      label: tool.name || tool.id,
      detail: tool.description || "Tool",
    });
    event.dataTransfer.setData(CONTEXT_FILE_DRAG_MIME, payload);
    event.dataTransfer.setData("text/plain", `#tool:${tool.id}`);
    event.dataTransfer.effectAllowed = "copy";
  }, []);

  const handleToolDragEnd = useCallback(() => {
    draggedToolRef.current = null;
  }, []);

  const openToolActionMenu = useCallback((tool: ScopedToolRecord, event: ReactMouseEvent<HTMLElement>) => {
    event.preventDefault();
    event.stopPropagation();
    setToolActionMenu({
      tool,
      x: event.clientX,
      y: event.clientY,
    });
  }, []);

  const attachToolToPrompt = (tool: ScopedToolRecord) => {
    window.dispatchEvent(
      new CustomEvent(QUERY_ATTACH_TOKEN_EVENT, {
        detail: { token: tool.id, kind: "tool", trigger: "#", label: tool.name || tool.id },
      }),
    );
    toast.success(`Attached #${tool.id} to query prompt.`);
  };

  const renderToolRow = (tool: ScopedToolRecord) => {
    const lockedTool = isSystemTool(tool);
    const pending = pendingToolIds.has(tool.id);
    const risk = riskLabel(tool);
    const dynamicScoped = isDynamicScopedTool(tool);

    return (
      <div
        key={`${lockedTool ? "forge" : tool.scopeProjectId ?? "workspace"}:${tool.id}`}
        className={`files-panel__row flex items-center justify-between gap-3 rounded-md px-2 py-1.5 cursor-pointer hover:bg-[var(--app-surface-hover)] ${pending ? "opacity-60" : ""}`}
        draggable
        onClick={() => setSelectedTool(tool)}
        onContextMenu={(event) => openToolActionMenu(tool, event)}
        onDragEnd={handleToolDragEnd}
        onDragStart={(event) => handleToolDragStart(tool, event)}
        title={tool.description || tool.id}
      >
        <div className="flex min-w-0 items-center gap-3 flex-1">
          <WorkspaceSigil kind="tool" size={16} tone={tool.enabled ? "accent" : "muted"} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <code className="truncate text-sm font-semibold text-[var(--app-text)]">{tool.id}</code>
              <span className="route-chip text-[11px]">{authorityLabel(tool)}</span>
              {risk ? <span className="route-chip text-[11px]">Risk {risk}</span> : null}
            </div>
            <p className="truncate text-xs text-[var(--app-text-dim)] m-0">{tool.description || "No description available."}</p>
          </div>
        </div>

        <div className="route-inline flex-shrink-0" style={{ gap: 6, alignItems: "center" }}>
          {dynamicScoped ? (
            <>
              <button
                className="route-btn route-btn--small route-btn--secondary"
                disabled={pending}
                onClick={(e) => {
                  e.stopPropagation();
                  void handleTestDynamicTool(tool).catch((cause) => {
                    toast.error(cause instanceof Error ? cause.message : "Test failed.");
                  });
                }}
                type="button"
              >
                Test
              </button>
              <button
                className="route-btn route-btn--small route-btn--secondary"
                disabled={pending}
                onClick={(e) => {
                  e.stopPropagation();
                  openEditEditor(tool);
                }}
                type="button"
              >
                Edit
              </button>
              <button
                className="route-btn route-btn--small route-btn--secondary text-[var(--app-error)]"
                disabled={pending}
                onClick={(e) => {
                  e.stopPropagation();
                  void handleDeleteDynamicTool(tool);
                }}
                type="button"
              >
                Delete
              </button>
            </>
          ) : null}

          <button
            aria-label={tool.enabled ? `Disable ${tool.id}` : `Enable ${tool.id}`}
            className={`settings-toggle${tool.enabled ? " settings-toggle--on" : ""}`}
            disabled={pending}
            onClick={(e) => {
              e.stopPropagation();
              void handleToggle(tool);
            }}
            title={tool.enabled ? "Click to disable tool" : "Click to enable tool"}
            type="button"
          >
            <span className="settings-toggle__thumb" />
          </button>
        </div>
      </div>
    );
  };

  const renderCategoryFolder = (group: ToolCategoryGroup) => {
    const toggleKey = `cat:${selectedScopeId}:${group.id}`;
    const searchActive = searchTerm.trim().length > 0;
    const isOpen = searchActive || !collapsedCategories.has(toggleKey);

    return (
      <div key={group.id} className="route-stack" style={{ gap: 4 }}>
        <button
          className="files-panel__tree-folder flex items-center gap-3 rounded-md px-2 py-2 text-left cursor-pointer hover:bg-[var(--app-surface-hover)]"
          onClick={() => {
            if (searchActive) return;
            setCollapsedCategories((current) => {
              const next = new Set(current);
              if (next.has(toggleKey)) next.delete(toggleKey);
              else next.add(toggleKey);
              return next;
            });
          }}
          type="button"
        >
          <FolderIcon open={isOpen} />
          <span className="flex-1 truncate font-medium text-xs uppercase tracking-wider text-[var(--app-text-dim)]">{group.name}</span>
          <span className="route-chip">{group.tools.length}</span>
        </button>

        {isOpen ? (
          <div className="route-stack" style={{ gap: 4, paddingLeft: 14 }}>
            {group.tools.map((tool) => renderToolRow(tool))}
          </div>
        ) : null}
      </div>
    );
  };

  return (
    <section className="files-panel context-pane--tools tabs-polish flex h-full w-full flex-col overflow-hidden">
      <div className="files-panel__header flex flex-col gap-3 border-b border-[var(--app-border)] p-3">
        <div className="route-inline files-panel__project-switcher" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {scopeButtons.map((entry, index) => (
            <Fragment key={entry.id}>
              {index > 0 ? <span aria-hidden="true" className="files-panel__project-divider">|</span> : null}
              <button
                aria-pressed={entry.id === selectedScopeId}
                className={`route-btn route-btn--small flex items-center justify-center gap-1.5 ${entry.id === selectedScopeId ? "route-btn--primary" : "route-btn--secondary"}`}
                onClick={() => setSelectedScopeId(entry.id)}
                type="button"
              >
                <FolderIcon open={entry.id === selectedScopeId} />
                <span>{entry.label}</span>
              </button>
            </Fragment>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <div className="relative flex-1">
            <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--app-text-muted)]" />
            <input
              aria-label="Search tools"
              className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] py-2 pl-9 pr-3 text-[13px]"
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Search tools..."
              type="text"
              value={searchTerm}
            />
          </div>

          <button
            aria-label="New"
            className="files-panel__icon-btn p-2 flex items-center gap-1"
            onClick={openCreateEditor}
            title="Create dynamic tool"
            type="button"
          >
            <PlusIcon />
            <span className="text-xs font-semibold">New</span>
          </button>

          <button
            aria-label="Refresh tool list"
            className="files-panel__icon-btn p-2"
            onClick={() => { void refreshTools(); }}
            title="Refresh tools"
            type="button"
          >
            <RefreshIcon />
          </button>
        </div>

        <div className="route-inline" style={{ gap: 8, alignItems: "center", justifyContent: "space-between" }}>
          <div className="route-inline" style={{ gap: 8 }}>
            <button
              aria-pressed={viewMode === "tree"}
              className={`route-btn route-btn--small ${viewMode === "tree" ? "route-btn--primary" : "route-btn--secondary"}`}
              onClick={() => setViewMode("tree")}
              type="button"
            >
              Tree
            </button>
            <button
              aria-pressed={viewMode === "grid"}
              className={`route-btn route-btn--small ${viewMode === "grid" ? "route-btn--primary" : "route-btn--secondary"}`}
              onClick={() => setViewMode("grid")}
              type="button"
            >
              Grid
            </button>
          </div>

          <div className="route-inline" style={{ gap: 6, flexWrap: "wrap" }}>
            {summaryChips.map((chip) => (
              <span key={chip.label} className="route-chip">
                {chip.label} {chip.count}
              </span>
            ))}
          </div>
        </div>

        {lastActionStatus ? (
          <span className="route-chip" role="status" aria-live="polite">
            {lastActionStatus}
          </span>
        ) : null}
      </div>

      <div className="flex-1 overflow-auto p-3">
        {loadError ? (
          <p className="route-error">{loadError}</p>
        ) : loading ? (
          <p className="route-empty">Loading tools...</p>
        ) : visibleTools.length === 0 ? (
          <p className="route-empty tabs-empty">
            {searchTerm.trim()
              ? `No tools match "${searchTerm.trim()}".`
              : selectedScopeId === FORGE_SCOPE_ID
                ? "No Fora tools."
                : `No project tools in ${selectedScopeLabel}.`}
          </p>
        ) : viewMode === "tree" ? (
          <div className="route-stack" style={{ gap: 10 }}>
            {toolCategories.map((group) => renderCategoryFolder(group))}
          </div>
        ) : (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-3">
            {visibleTools.map((tool) => {
              const lockedTool = isSystemTool(tool);
              const pending = pendingToolIds.has(tool.id);
              const risk = riskLabel(tool);
              return (
                <div
                  key={`${lockedTool ? "forge" : tool.scopeProjectId ?? "workspace"}:${tool.id}`}
                  className={`files-panel__grid-card route-card route-stack min-w-0 overflow-hidden text-left p-3 rounded-lg border border-[var(--app-border)] bg-[var(--app-surface)] cursor-pointer hover:border-[var(--app-accent)] transition-colors ${pending ? "opacity-60" : ""}`}
                  draggable
                  onClick={() => setSelectedTool(tool)}
                  onContextMenu={(event) => openToolActionMenu(tool, event)}
                  onDragEnd={handleToolDragEnd}
                  onDragStart={(event) => handleToolDragStart(tool, event)}
                  title={tool.description || tool.id}
                >
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-1.5 min-w-0 flex-1">
                      <WorkspaceSigil kind="tool" size={16} tone={tool.enabled ? "accent" : "muted"} />
                      <strong className="truncate text-sm font-bold text-[var(--app-text)]">{tool.id}</strong>
                    </div>
                    <button
                      aria-label={tool.enabled ? `Disable ${tool.id}` : `Enable ${tool.id}`}
                      className={`settings-toggle flex-shrink-0${tool.enabled ? " settings-toggle--on" : ""}`}
                      disabled={pending}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleToggle(tool);
                      }}
                      title={tool.enabled ? "Click to disable tool" : "Click to enable tool"}
                      type="button"
                    >
                      <span className="settings-toggle__thumb" />
                    </button>
                  </div>

                  <p className="text-xs text-[var(--app-text-muted)] line-clamp-2 mb-3 min-h-[32px]">
                    {tool.description || "No description available."}
                  </p>

                  <div className="route-inline flex-wrap gap-1 mt-auto">
                    <span className="route-chip text-[11px]">{lockedTool ? "Fora" : tool.scopeProjectName || "Project"}</span>
                    <span className="route-chip text-[11px]">{authorityLabel(tool)}</span>
                    {risk ? <span className="route-chip text-[11px]">Risk {risk}</span> : null}
                  </div>
                </div>
              );
            })}
          </div>
        )}
        {actionError ? <p className="route-error" role="alert">{actionError}</p> : null}
      </div>

      {toolActionMenu ? (
        <div
          className="files-panel__context-menu"
          onClick={(event) => event.stopPropagation()}
          role="menu"
          style={{
            left: toolActionMenu.x,
            top: toolActionMenu.y,
          }}
        >
          <button
            onClick={() => {
              attachToolToPrompt(toolActionMenu.tool);
              setToolActionMenu(null);
            }}
            role="menuitem"
            type="button"
          >
            Attach #{toolActionMenu.tool.id}
          </button>
          <button
            onClick={() => {
              if (typeof navigator !== "undefined" && navigator.clipboard) {
                const tag = `#tool:${toolActionMenu.tool.id}`;
                void navigator.clipboard.writeText(tag).then(
                  () => toast.success(`Copied ${tag}`),
                  () => toast.error("Could not copy to clipboard."),
                );
              }
              setToolActionMenu(null);
            }}
            role="menuitem"
            type="button"
          >
            Copy #tool tag
          </button>
          <button
            onClick={() => {
              const target = toolActionMenu.tool;
              setToolActionMenu(null);
              setSelectedTool(target);
            }}
            role="menuitem"
            type="button"
          >
            Inspect Schema & Test
          </button>
          <button
            onClick={() => {
              const target = toolActionMenu.tool;
              setToolActionMenu(null);
              void handleToggle(target);
            }}
            role="menuitem"
            type="button"
          >
            {toolActionMenu.tool.enabled ? "Disable tool" : "Enable tool"}
          </button>
          {isDynamicScopedTool(toolActionMenu.tool) ? (
            <>
              <button
                onClick={() => {
                  const target = toolActionMenu.tool;
                  setToolActionMenu(null);
                  openEditEditor(target);
                }}
                role="menuitem"
                type="button"
              >
                Edit dynamic tool
              </button>
              <button
                className="files-panel__context-menu-danger"
                onClick={() => {
                  const target = toolActionMenu.tool;
                  setToolActionMenu(null);
                  void handleDeleteDynamicTool(target);
                }}
                role="menuitem"
                type="button"
              >
                Delete dynamic tool
              </button>
            </>
          ) : null}
        </div>
      ) : null}

      {selectedTool ? (
        <ToolInspector
          onClose={() => setSelectedTool(null)}
          onDelete={handleDeleteDynamicTool}
          onEdit={openEditEditor}
          onTest={handleTestDynamicTool}
          onToggle={handleToggle}
          tool={selectedTool}
        />
      ) : null}

      {editor ? (
        <div
          className="files-panel__overview-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              setEditor(null);
            }
          }}
        >
          <div aria-label="Tool editor" aria-modal="true" className="files-panel__overview-dialog" ref={editorDialogRef} role="dialog" tabIndex={-1}>
            <div className="files-panel__inspector">
              <div className="files-panel__editor-head">
                <strong className="text-base font-bold">
                  {editor.mode === "create" ? "Create Dynamic Tool" : `Edit Tool: ${editor.tool?.id}`}
                </strong>
                <div className="route-inline" style={{ gap: 8 }}>
                  <button className="route-btn route-btn--secondary route-btn--small" onClick={() => setEditor(null)} type="button">
                    Cancel
                  </button>
                  <button
                    className="route-btn route-btn--primary route-btn--small"
                    disabled={saving}
                    onClick={() => { void handleSaveTool(); }}
                    type="button"
                  >
                    Save
                  </button>
                </div>
              </div>

              <div className="files-panel__preview-block mt-3 p-3 overflow-auto route-stack" style={{ gap: 12, maxHeight: "520px" }}>
                <label className="files-panel__title-field">
                  <span>Name</span>
                  <input
                    aria-label="Name"
                    className="files-panel__title-input"
                    onChange={(event) => setToolForm((current) => ({ ...current, name: event.target.value }))}
                    placeholder="my_custom_tool"
                    value={toolForm.name}
                  />
                </label>

                <label className="files-panel__title-field">
                  <span>Description</span>
                  <textarea
                    aria-label="Description"
                    className="files-panel__content-editor"
                    onChange={(event) => setToolForm((current) => ({ ...current, description: event.target.value }))}
                    placeholder="What does this tool do?"
                    rows={3}
                    style={{ minHeight: "70px" }}
                    value={toolForm.description}
                  />
                </label>

                <div className="files-panel__metadata-grid">
                  <label className="files-panel__title-field">
                    <span>Parameters (JSON Schema properties)</span>
                    <textarea
                      aria-label="Parameters JSON"
                      className="files-panel__content-editor"
                      onChange={(event) => setToolForm((current) => ({ ...current, parametersJson: event.target.value }))}
                      rows={6}
                      spellCheck={false}
                      style={{ minHeight: "110px" }}
                      value={toolForm.parametersJson}
                    />
                  </label>

                  <label className="files-panel__title-field">
                    <span>Defaults (JSON)</span>
                    <textarea
                      aria-label="Defaults JSON"
                      className="files-panel__content-editor"
                      onChange={(event) => setToolForm((current) => ({ ...current, defaultsJson: event.target.value }))}
                      rows={6}
                      spellCheck={false}
                      style={{ minHeight: "110px" }}
                      value={toolForm.defaultsJson}
                    />
                  </label>
                </div>

                <label className="files-panel__title-field">
                  <span>Handler Code (Python)</span>
                  <textarea
                    aria-label="Handler Code"
                    className="files-panel__content-editor"
                    onChange={(event) => setToolForm((current) => ({ ...current, handlerCode: event.target.value }))}
                    placeholder="def handle(args): ..."
                    rows={6}
                    spellCheck={false}
                    style={{ minHeight: "110px" }}
                    value={toolForm.handlerCode}
                  />
                </label>

                <label className="files-panel__title-field">
                  <span>Blueprint / Metadata (JSON)</span>
                  <textarea
                    aria-label="Blueprint JSON"
                    className="files-panel__content-editor"
                    onChange={(event) => setToolForm((current) => ({ ...current, blueprintJson: event.target.value }))}
                    rows={4}
                    spellCheck={false}
                    style={{ minHeight: "80px" }}
                    value={toolForm.blueprintJson}
                  />
                </label>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
