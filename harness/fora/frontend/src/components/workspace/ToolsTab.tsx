"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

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

import { useWorkspaceState } from "./WorkspaceStateContext";

type ToolScopeId = "__forge__" | "__all__" | string;

type ScopedToolRecord = ToolRecord & {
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

const FORGE_SCOPE_ID = "__forge__";
const ALL_SCOPE_ID = "__all__";
const ALL_PROJECTS_LABEL = "All Projects";
const HIDDEN_AUTHORITY_CLASSES = new Set(["kernel_primitive", "compatibility_hidden", "deprecated_remove"]);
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

function humanizeToken(token: string): string {
  const cleaned = token.replace(/[_-]+/g, " ").trim();
  return cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : token;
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
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new Error(`${label} must be valid JSON.`);
  }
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

export function ToolsTab() {
  const {
    state: { currentProjectId, isHydrated },
  } = useWorkspaceState();
  const [selectedScopeId, setSelectedScopeId] = useState<ToolScopeId>(currentProjectId || ALL_SCOPE_ID);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [systemTools, setSystemTools] = useState<ScopedToolRecord[]>([]);
  const [projectTools, setProjectTools] = useState<ScopedToolRecord[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingToolIds, setPendingToolIds] = useState<Set<string>>(new Set());
  const [lastActionStatus, setLastActionStatus] = useState<string | null>(null);
  const [editor, setEditor] = useState<ToolEditorState | null>(null);
  const [toolForm, setToolForm] = useState<ToolFormState>(EMPTY_TOOL_FORM);

  const refreshTools = useCallback(async (signal?: AbortSignal) => {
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
      if (signal?.aborted) return;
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

      if (signal?.aborted) return;
      setSystemTools(Array.from(systemById.values()).sort((left, right) => left.name.localeCompare(right.name)));
      setProjectTools(Array.from(projectByKey.values()).sort((left, right) => left.name.localeCompare(right.name)));
      setError(null);
    } catch (cause) {
      if (signal?.aborted) return;
      setSystemTools([]);
      setProjectTools([]);
      setProjects([]);
      setError(cause instanceof Error ? cause.message : "Failed to load tools.");
    } finally {
      if (!signal?.aborted) setLoading(false);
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

  const handleToggle = useCallback(async (tool: ScopedToolRecord) => {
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
      setLastActionStatus(`${updated.name || updated.id} ${updated.enabled ? "enabled" : "disabled"}.`);
      setError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to update tool.";
      setError(message);
      setLastActionStatus(message);
    } finally {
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
    : null;

  const handleSaveTool = useCallback(async () => {
    const projectId = editor?.mode === "edit" && editor.tool ? toolProjectId(editor.tool) : selectedProjectIdForCreate;
    if (!projectId) {
      setError("Choose a project scope before creating a tool.");
      return;
    }
    const name = toolForm.name.trim();
    const description = toolForm.description.trim();
    if (!name || !description) {
      setError("Tool name and description are required.");
      return;
    }
    setPendingToolIds((current) => new Set(current).add(name));
    try {
      const parameters = parseJsonField<Record<string, unknown>>(toolForm.parametersJson, {}, "Parameters");
      const defaults = parseJsonField<Record<string, unknown>>(toolForm.defaultsJson, {}, "Defaults");
      const blueprint = parseJsonField<Record<string, unknown>>(toolForm.blueprintJson, {}, "Blueprint");
      const secretRequirements = parseJsonField<unknown[]>(toolForm.secretRequirementsJson, [], "Secret requirements");
      const secretValues = parseJsonField<Record<string, unknown>>(toolForm.secretValuesJson, {}, "Secret values");
      const payload: ToolCreatePayload = {
        name,
        description,
        interaction_type: "configure",
        category: "project",
        tool_type: "dynamic",
        parameters,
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
      setError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to save tool.";
      setError(message);
      setLastActionStatus(message);
    } finally {
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(name);
        return next;
      });
    }
  }, [editor, refreshTools, selectedProjectIdForCreate, toolForm]);

  const handleTestDynamicTool = useCallback(async (tool: ScopedToolRecord) => {
    const projectId = toolProjectId(tool);
    if (!projectId) return;
    const rawArgs = window.prompt(`Test arguments for ${tool.id}`, "{}");
    if (rawArgs === null) return;
    setPendingToolIds((current) => new Set(current).add(tool.id));
    try {
      const args = parseJsonField<Record<string, unknown>>(rawArgs, {}, "Test arguments");
      const response = await testTool(tool.id, { arguments: args }, { projectId });
      setLastActionStatus(`${tool.id} test ${response.passed ? "passed" : "failed"}.`);
      await refreshTools();
      setError(response.passed ? null : response.error || "Tool test failed.");
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to test tool.";
      setError(message);
      setLastActionStatus(message);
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
      setError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to delete tool.";
      setError(message);
      setLastActionStatus(message);
    } finally {
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(tool.id);
        return next;
      });
    }
  }, [refreshTools]);

  const renderToolRow = (tool: ScopedToolRecord) => {
    const lockedTool = isSystemTool(tool);
    const pending = pendingToolIds.has(tool.id);
    const risk = riskLabel(tool);
    const dynamicScoped = isDynamicScopedTool(tool);
    return (
      <article className="context-tool-item" key={`${lockedTool ? "forge" : tool.scopeProjectId ?? "workspace"}:${tool.id}`}>
        <div className="context-tool-item__content">
          <div className="context-tool-item__row">
            <div className="context-tool-item__name-row">
              <code className="context-tool-item__name">{tool.id}</code>
            </div>
            <div className="route-inline" style={{ gap: 6, justifyContent: "flex-end" }}>
              {dynamicScoped ? (
                <>
                  <button className="route-btn route-btn--small route-btn--secondary" disabled={pending} onClick={() => { void handleTestDynamicTool(tool); }} type="button">
                    Test
                  </button>
                  <button className="route-btn route-btn--small route-btn--secondary" disabled={pending} onClick={() => openEditEditor(tool)} type="button">
                    Edit
                  </button>
                  <button className="route-btn route-btn--small route-btn--secondary" disabled={pending} onClick={() => { void handleDeleteDynamicTool(tool); }} type="button">
                    Delete
                  </button>
                </>
              ) : null}
              <button
                aria-label={tool.enabled ? `Disable ${tool.id}` : `Enable ${tool.id}`}
                className={`settings-toggle${tool.enabled ? " settings-toggle--on" : ""}`}
                disabled={pending}
                onClick={() => {
                  void handleToggle(tool);
                }}
                type="button"
              >
                <span className="settings-toggle__thumb" />
              </button>
            </div>
          </div>
          <p className="context-tool-item__description">{tool.description || "No description available."}</p>
          <div className="route-inline context-tool-item__meta">
            <span className="route-chip">{lockedTool ? "Fora" : tool.scopeProjectName || "Project"}</span>
            <span className="route-chip">{authorityLabel(tool)}</span>
            <span className="route-chip">{tool.enabled ? "Enabled" : "Disabled"}</span>
            {tool.install_status ? <span className="route-chip">Install {humanizeToken(tool.install_status)}</span> : null}
            {tool.test_status ? <span className="route-chip">Test {humanizeToken(tool.test_status)}</span> : null}
            {risk ? <span className="route-chip">Risk {risk}</span> : null}
            <span className="route-chip">{humanizeToken(String(tool.category || tool.tool_type || "tool"))}</span>
          </div>
        </div>
      </article>
    );
  };

  return (
    <section className="files-panel context-pane--tools flex h-full w-full flex-col overflow-hidden">
      <div className="files-panel__header flex flex-col gap-3 border-b border-[var(--app-border)] p-3">
        <div className="route-inline files-panel__project-switcher" style={{ gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {scopeButtons.map((entry, index) => (
            <span className="route-inline" key={entry.id} style={{ gap: 8 }}>
              {index > 0 ? <span aria-hidden="true" className="files-panel__project-divider">|</span> : null}
              <button
                aria-pressed={entry.id === selectedScopeId}
                className={`route-btn route-btn--small flex items-center justify-center gap-1.5 ${entry.id === selectedScopeId ? "route-btn--primary" : "route-btn--secondary"}`}
                onClick={() => setSelectedScopeId(entry.id)}
                type="button"
              >
                <span>{entry.label}</span>
              </button>
            </span>
          ))}
        </div>

        <input
          className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px]"
          onChange={(event) => setSearchTerm(event.target.value)}
          placeholder="Search tools..."
          type="text"
          value={searchTerm}
        />

        {lastActionStatus ? (
          <span className="route-chip" role="status" aria-live="polite">{lastActionStatus}</span>
        ) : null}
      </div>

      <div className="flex-1 overflow-auto p-3">
        {error ? (
          <p className="route-error">{error}</p>
        ) : loading ? (
          <p className="route-empty">Loading tools...</p>
        ) : (
          <div className="route-stack" style={{ gap: 14 }}>
            <section className="route-stack context-tool-scope-section" style={{ gap: 8 }}>
              <div className="context-tool-collection-header route-inline">
                <div className="context-tool-collection-header__copy route-stack" style={{ gap: 4 }}>
                  <h3 className="route-card-title">
                    {selectedScopeId === FORGE_SCOPE_ID ? "Fora tools" : `${selectedScopeLabel} tool additions`}
                  </h3>
                  <p className="route-empty">
                    {selectedScopeId === FORGE_SCOPE_ID
                      ? "Fora-owned non-project tools live here."
                      : selectedScopeId === ALL_SCOPE_ID
                        ? "Project, package, and live-generated tool additions across all projects."
                        : "Project, package, and live-generated tool additions for this project."}
                  </p>
                </div>
                <div className="route-inline context-tool-collection-header__count" style={{ gap: 6, justifyContent: "flex-end", flexWrap: "wrap" }}>
                  {selectedProjectIdForCreate ? (
                    <button className="route-btn route-btn--small route-btn--primary" onClick={openCreateEditor} type="button">
                      New
                    </button>
                  ) : null}
                  {summaryChips.map((entry) => (
                    <span className="route-chip" key={entry.label}>{entry.label} {entry.count}</span>
                  ))}
                </div>
              </div>
              {editor ? (
                <div className="route-stack border border-[var(--app-border)] p-3" style={{ gap: 10, borderRadius: 8 }}>
                  <div className="route-inline" style={{ justifyContent: "space-between", gap: 8 }}>
                    <h4 className="route-card-title">{editor.mode === "create" ? "New project tool" : `Edit ${toolForm.name}`}</h4>
                    <button className="route-btn route-btn--small route-btn--secondary" onClick={() => setEditor(null)} type="button">
                      Close
                    </button>
                  </div>
                  <div className="grid gap-2 md:grid-cols-2">
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Name
                      <input
                        className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px]"
                        disabled={editor.mode === "edit"}
                        onChange={(event) => setToolForm((current) => ({ ...current, name: event.target.value }))}
                        value={toolForm.name}
                      />
                    </label>
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Description
                      <input
                        className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, description: event.target.value }))}
                        value={toolForm.description}
                      />
                    </label>
                  </div>
                  <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                    Handler
                    <textarea
                      className="files-panel__search-input min-h-[140px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                      onChange={(event) => setToolForm((current) => ({ ...current, handlerCode: event.target.value }))}
                      placeholder={editor.mode === "edit" ? "Leave empty to keep the current handler." : "Python code. Use args and print JSON."}
                      value={toolForm.handlerCode}
                    />
                  </label>
                  <div className="grid gap-2 md:grid-cols-2">
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Parameters JSON
                      <textarea
                        className="files-panel__search-input min-h-[96px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, parametersJson: event.target.value }))}
                        value={toolForm.parametersJson}
                      />
                    </label>
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Defaults JSON
                      <textarea
                        className="files-panel__search-input min-h-[96px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, defaultsJson: event.target.value }))}
                        value={toolForm.defaultsJson}
                      />
                    </label>
                  </div>
                  <div className="grid gap-2 md:grid-cols-2">
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Blueprint JSON
                      <textarea
                        className="files-panel__search-input min-h-[96px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, blueprintJson: event.target.value }))}
                        value={toolForm.blueprintJson}
                      />
                    </label>
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Secret Requirements JSON
                      <textarea
                        className="files-panel__search-input min-h-[96px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, secretRequirementsJson: event.target.value }))}
                        value={toolForm.secretRequirementsJson}
                      />
                    </label>
                  </div>
                  <div className="grid gap-2 md:grid-cols-2">
                    <label className="route-stack text-[12px]" style={{ gap: 4 }}>
                      Secret Values JSON
                      <textarea
                        className="files-panel__search-input min-h-[80px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, secretValuesJson: event.target.value }))}
                        value={toolForm.secretValuesJson}
                      />
                    </label>
                    <div className="route-stack text-[12px]" style={{ gap: 8 }}>
                      <label className="route-inline" style={{ gap: 8 }}>
                        <input
                          checked={toolForm.networkAccess}
                          onChange={(event) => setToolForm((current) => ({ ...current, networkAccess: event.target.checked }))}
                          type="checkbox"
                        />
                        Network
                      </label>
                      <textarea
                        className="files-panel__search-input min-h-[58px] w-full rounded-lg border border-[var(--app-border)] px-3 py-2 font-mono text-[12px]"
                        onChange={(event) => setToolForm((current) => ({ ...current, networkAllowlist: event.target.value }))}
                        placeholder="api.example.com"
                        value={toolForm.networkAllowlist}
                      />
                    </div>
                  </div>
                  <div className="route-inline" style={{ gap: 8, justifyContent: "flex-end" }}>
                    <button className="route-btn route-btn--small route-btn--secondary" onClick={() => setEditor(null)} type="button">
                      Cancel
                    </button>
                    <button className="route-btn route-btn--small route-btn--primary" onClick={() => { void handleSaveTool(); }} type="button">
                      Save
                    </button>
                  </div>
                </div>
              ) : null}
              {visibleTools.length === 0 ? (
                <p className="route-empty">
                  {selectedScopeId === FORGE_SCOPE_ID ? "No Fora tools." : `No project tools in ${selectedScopeLabel}.`}
                </p>
              ) : (
                <div className="context-tool-list">{visibleTools.map((tool) => renderToolRow(tool))}</div>
              )}
            </section>
          </div>
        )}
      </div>
    </section>
  );
}
