"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { listTools, updateTool, type ToolInputSchema, type ToolRecord } from "@/lib/api";

import {
  TOOLS_STATE_CHANGE_EVENT,
  TOOLS_STATE_STORAGE_KEY,
} from "./WorkspaceEventContexts";
import {
  CONTEXT_FILE_DRAG_MIME,
  encodeContextDragPayload,
} from "./contextDrag";

type ToolFilter = "system" | "file";

const HIDDEN_TOOL_IDS = new Set([
  "capture_viewport",
  "export_model",
  "generate_model",
  "get_model_info",
  "set_parameter",
  "suggest_param_fix",
  "suggest_parameter_fix",
]);

function StarIcon({ filled }: { filled: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="14" height="14" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
    </svg>
  );
}

function ResetIcon() {
  return (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 12a9 9 0 1 1-2.64-6.36" />
      <path d="M21 3v6h-6" />
    </svg>
  );
}

function ConfigureIcon({ expanded }: { expanded: boolean }) {
  return expanded ? (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 3v6" />
      <path d="M12 15v6" />
      <path d="M4.22 4.22l4.24 4.24" />
      <path d="M15.54 15.54l4.24 4.24" />
      <path d="M3 12h6" />
      <path d="M15 12h6" />
      <path d="M4.22 19.78l4.24-4.24" />
      <path d="M15.54 8.46l4.24-4.24" />
    </svg>
  );
}

function normalizeToolType(value: unknown): ToolFilter {
  const token = String(value ?? "").trim().toLowerCase();
  if (token === "file" || token === "legacy-image") {
    return "file";
  }
  return "system";
}

interface ToolsStateChangeDetail {
  enabledMap: Record<string, boolean>;
  enabledTools: string[];
  disabledTools: string[];
  updatedAt: number;
}

function buildToolsState(rows: ToolRecord[]): ToolsStateChangeDetail {
  const enabledMap = Object.fromEntries(rows.map((tool) => [tool.id, Boolean(tool.enabled)]));
  const enabledTools = rows.filter((tool) => tool.enabled).map((tool) => tool.id).sort((a, b) => a.localeCompare(b));
  const disabledTools = rows.filter((tool) => !tool.enabled).map((tool) => tool.id).sort((a, b) => a.localeCompare(b));
  return {
    enabledMap,
    enabledTools,
    disabledTools,
    updatedAt: Date.now(),
  };
}

function publishToolsState(rows: ToolRecord[]): void {
  const detail = buildToolsState(rows);
  try {
    localStorage.setItem(TOOLS_STATE_STORAGE_KEY, JSON.stringify(detail.enabledMap));
  } catch {
    // Ignore storage failures and continue with runtime event updates.
  }
  window.dispatchEvent(new CustomEvent<ToolsStateChangeDetail>(TOOLS_STATE_CHANGE_EVENT, { detail }));
}

function humanizeToken(token: string): string {
  const cleaned = token.replace(/[_-]+/g, " ").trim();
  if (!cleaned) return token;
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

function resolveCollectionId(tool: ToolRecord): string {
  const token = String(tool.category ?? "").trim().toLowerCase();
  if (!token || token === "all" || token === String(tool.tool_type ?? "").trim().toLowerCase()) {
    return "general";
  }
  return token;
}

function describeCollection(collectionId: string, type: ToolFilter): string {
  const token = collectionId.trim().toLowerCase();
  if (type === "system") {
    if (token === "general") return "Core runtime actions for orchestration, search, and automation.";
    if (token.includes("shell") || token.includes("bash") || token.includes("process")) {
      return "Command-line and process controls for the runtime environment.";
    }
    if (token.includes("web") || token.includes("search") || token.includes("fetch")) {
      return "External research, web search, and HTTP fetch actions.";
    }
    if (token.includes("plan") || token.includes("task") || token.includes("todo")) {
      return "Planning, task decomposition, and multi-step execution helpers.";
    }
    if (token.includes("code") || token.includes("edit") || token.includes("refactor")) {
      return "Code editing, refactoring, and source transformation tools.";
    }
    if (token.includes("memory") || token.includes("context") || token.includes("knowledge")) {
      return "Memory, context window, and knowledge management tools.";
    }
    return `${humanizeToken(collectionId)} controls for the Forge runtime.`;
  }

  if (token === "general") return "Shared file actions for assets, references, and workspace attachments.";
  if (token.includes("image") || token.includes("draw") || token.includes("media")) {
    return "Image generation, visual editing, and drawing asset helpers.";
  }
  if (token.includes("model") || token.includes("3d") || token.includes("cad") || token.includes("design")) {
    return "3D model, CAD, and design-reference helpers for the workspace.";
  }
  if (token.includes("document") || token.includes("text") || token.includes("pdf")) {
    return "Document parsing, text extraction, and file conversion helpers.";
  }
  if (token.includes("audio") || token.includes("sound") || token.includes("music")) {
    return "Audio processing, transcription, and sound asset helpers.";
  }
  return `${humanizeToken(collectionId)} helpers for workspace files.`;
}

function resolveChoiceControl(tool: ToolRecord): { parameter: string; options: string[]; value: unknown } | null {
  if (tool.choice && tool.choice.parameter && Array.isArray(tool.choice.options) && tool.choice.options.length > 0) {
    return {
      parameter: tool.choice.parameter,
      options: tool.choice.options,
      value: tool.choice.value,
    };
  }

  const properties = tool.schema?.properties ?? {};
  for (const [name, schema] of Object.entries(properties)) {
    if (Array.isArray(schema.enum) && schema.enum.length > 0) {
      return {
        parameter: name,
        options: schema.enum,
        value: tool.parameters?.[name] ?? schema.default ?? schema.enum[0],
      };
    }
  }
  return null;
}

function buildToolDraft(tool: ToolRecord): Record<string, unknown> {
  const draft: Record<string, unknown> = {};
  const properties = tool.schema?.properties ?? {};

  for (const [name, schema] of Object.entries(properties)) {
    const sourceValue = tool.parameters?.[name] ?? schema.default ?? (schema.enum?.[0] ?? "");
    const typeToken = String(schema.type ?? "string").toLowerCase();
    if ((typeToken === "array" || typeToken === "object") && typeof sourceValue !== "string") {
      draft[name] = JSON.stringify(sourceValue ?? (typeToken === "array" ? [] : {}), null, 2);
      continue;
    }
    draft[name] = sourceValue;
  }

  return draft;
}

function normalizePatchValue(schema: ToolInputSchema["properties"][string], rawValue: unknown): unknown {
  const typeToken = String(schema?.type ?? "string").toLowerCase();

  if (typeToken === "boolean") {
    return Boolean(rawValue);
  }

  if (typeToken === "integer") {
    if (rawValue === "") return null;
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed)) throw new Error("Expected an integer value.");
    return Math.trunc(parsed);
  }

  if (typeToken === "number") {
    if (rawValue === "") return null;
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed)) throw new Error("Expected a numeric value.");
    return parsed;
  }

  if (typeToken === "array") {
    if (typeof rawValue !== "string") {
      if (Array.isArray(rawValue)) return rawValue;
      throw new Error("Expected a JSON array.");
    }
    const parsed = JSON.parse(rawValue);
    if (!Array.isArray(parsed)) throw new Error("Expected a JSON array.");
    return parsed;
  }

  if (typeToken === "object") {
    if (typeof rawValue !== "string") {
      if (rawValue && typeof rawValue === "object" && !Array.isArray(rawValue)) {
        return rawValue;
      }
      throw new Error("Expected a JSON object.");
    }
    const parsed = JSON.parse(rawValue);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("Expected a JSON object.");
    }
    return parsed;
  }

  return rawValue;
}

export function ToolsTab() {
  const [activeToolType, setActiveToolType] = useState<ToolFilter>("system");
  const [tools, setTools] = useState<ToolRecord[]>([]);
  const [toolsLoading, setToolsLoading] = useState(true);
  const [toolsError, setToolsError] = useState<string | null>(null);
  const [pendingToolIds, setPendingToolIds] = useState<Set<string>>(new Set());
  const [expandedToolIds, setExpandedToolIds] = useState<Set<string>>(new Set());
  const [toolDrafts, setToolDrafts] = useState<Record<string, Record<string, unknown>>>({});
  const [toolDraftErrors, setToolDraftErrors] = useState<Record<string, string>>({});
  const [favoriteToolIds, setFavoriteToolIds] = useState<Set<string>>(new Set());

  const refreshTools = useCallback(async (signal?: AbortSignal) => {
    setToolsLoading(true);
    try {
      const payload = await listTools(signal);
      const rows = (Array.isArray(payload.tools) ? payload.tools : []).filter((tool) => !HIDDEN_TOOL_IDS.has(tool.id));
      const sorted = rows.sort((a, b) => a.name.localeCompare(b.name));
      setTools(sorted);
      publishToolsState(sorted);
      setToolsError(null);
    } catch (error) {
      if (signal?.aborted) return;
      const message = error instanceof Error ? error.message : "Failed to load tools.";
      setToolsError(message);
      setTools([]);
    } finally {
      if (!signal?.aborted) {
        setToolsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refreshTools(controller.signal);
    return () => controller.abort();
  }, [refreshTools]);

  const markToolPending = useCallback((toolId: string, pending: boolean) => {
    setPendingToolIds((current) => {
      const next = new Set(current);
      if (pending) next.add(toolId);
      else next.delete(toolId);
      return next;
    });
  }, []);

  useEffect(() => {
    setToolDrafts((current) => {
      const next = { ...current };
      let changed = false;
      for (const tool of tools) {
        const previous = current[tool.id] ?? {};
        const refreshed = buildToolDraft(tool);
        const same = JSON.stringify(previous) === JSON.stringify(refreshed);
        if (!same) {
          next[tool.id] = refreshed;
          changed = true;
        }
      }
      return changed ? next : current;
    });
  }, [tools]);

  const patchTool = useCallback(
    async (toolId: string, payload: { enabled?: boolean; parameters?: Record<string, unknown> }) => {
      markToolPending(toolId, true);
      try {
        const response = await updateTool(toolId, payload);
        const nextTool = response.tool;
        setTools((current) => {
          const merged = current.map((tool) => (tool.id === toolId ? nextTool : tool));
          const sorted = merged.sort((a, b) => a.name.localeCompare(b.name));
          publishToolsState(sorted);
          return sorted;
        });
        setToolsError(null);
      } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to update tool.";
        setToolsError(message);
        throw error;
      } finally {
        markToolPending(toolId, false);
      }
    },
    [markToolPending],
  );

  const toggleToolFavorite = useCallback((toolId: string) => {
    setFavoriteToolIds((current) => {
      const next = new Set(current);
      if (next.has(toolId)) next.delete(toolId);
      else next.add(toolId);
      return next;
    });
  }, []);

  const handleToolToggle = useCallback(
    (tool: ToolRecord) => {
      void patchTool(tool.id, { enabled: !tool.enabled });
    },
    [patchTool],
  );

  const toggleConfigurePanel = useCallback((tool: ToolRecord) => {
    setExpandedToolIds((current) => {
      const next = new Set(current);
      if (next.has(tool.id)) next.delete(tool.id);
      else next.add(tool.id);
      return next;
    });
    setToolDrafts((current) => {
      if (current[tool.id]) return current;
      return { ...current, [tool.id]: buildToolDraft(tool) };
    });
  }, []);

  const setDraftValue = useCallback((toolId: string, key: string, value: unknown) => {
    setToolDrafts((current) => ({
      ...current,
      [toolId]: {
        ...(current[toolId] ?? {}),
        [key]: value,
      },
    }));
    setToolDraftErrors((current) => {
      if (!current[toolId]) return current;
      const next = { ...current };
      delete next[toolId];
      return next;
    });
  }, []);

  const saveToolDraft = useCallback(
    async (tool: ToolRecord) => {
      const properties = tool.schema?.properties ?? {};
      const draft = toolDrafts[tool.id] ?? buildToolDraft(tool);
      const parameters: Record<string, unknown> = {};

      try {
        for (const [key, value] of Object.entries(draft)) {
          const schema = properties[key];
          if (!schema) continue;
          if (value === "") continue;
          parameters[key] = normalizePatchValue(schema, value);
        }
      } catch (error) {
        const message = error instanceof Error ? error.message : "Invalid parameter payload.";
        setToolDraftErrors((current) => ({ ...current, [tool.id]: message }));
        return;
      }

      try {
        await patchTool(tool.id, { parameters });
      } catch {
        // patchTool already exposes the API error in toolsError.
      }
    },
    [patchTool, toolDrafts],
  );

  const visibleTools = useMemo(
    () =>
      tools
        .filter((tool) => {
          return normalizeToolType(tool.tool_type) === activeToolType;
        })
        .sort((a, b) => {
          const aFav = favoriteToolIds.has(a.id) ? 1 : 0;
          const bFav = favoriteToolIds.has(b.id) ? 1 : 0;
          if (bFav !== aFav) return bFav - aFav;
          return a.name.localeCompare(b.name);
        }),
    [activeToolType, favoriteToolIds, tools],
  );

  const toolCollections = useMemo(() => {
    const grouped = new Map<string, ToolRecord[]>();
    for (const tool of visibleTools) {
      const collectionId = resolveCollectionId(tool);
      const bucket = grouped.get(collectionId) ?? [];
      bucket.push(tool);
      grouped.set(collectionId, bucket);
    }
    return Array.from(grouped.entries())
      .sort(([left], [right]) => {
        if (left === "general") return -1;
        if (right === "general") return 1;
        return left.localeCompare(right);
      })
      .map(([collectionId, collectionTools]) => ({
        id: collectionId,
        label: humanizeToken(collectionId),
        description: describeCollection(collectionId, activeToolType),
        tools: collectionTools,
      }));
  }, [activeToolType, visibleTools]);

  const renderConfigureField = useCallback(
    (tool: ToolRecord, name: string, schema: ToolInputSchema["properties"][string]) => {
      const draft = toolDrafts[tool.id] ?? buildToolDraft(tool);
      const value = draft[name] ?? "";
      const typeToken = String(schema.type ?? "string").toLowerCase();

      if (Array.isArray(schema.enum) && schema.enum.length > 0) {
        return (
          <select
            className="route-select"
            onChange={(event) => setDraftValue(tool.id, name, event.target.value)}
            value={String(value)}
          >
            {schema.enum.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        );
      }

      if (typeToken === "boolean") {
        return (
          <button
            aria-label={`Toggle ${name}`}
            className={`settings-toggle${value ? " settings-toggle--on" : ""}`}
            onClick={() => setDraftValue(tool.id, name, !Boolean(value))}
            type="button"
          >
            <span className="settings-toggle__thumb" />
          </button>
        );
      }

      if (typeToken === "array" || typeToken === "object") {
        return (
          <textarea
            className="route-input"
            onChange={(event) => setDraftValue(tool.id, name, event.target.value)}
            rows={4}
            value={String(value)}
          />
        );
      }

      if (typeToken === "integer" || typeToken === "number") {
        return (
          <input
            className="route-input"
            max={typeof schema.maximum === "number" ? schema.maximum : undefined}
            min={typeof schema.minimum === "number" ? schema.minimum : undefined}
            onChange={(event) => setDraftValue(tool.id, name, event.target.value)}
            step={typeToken === "integer" ? 1 : "any"}
            type="number"
            value={String(value)}
          />
        );
      }

      return (
        <input
          className="route-input"
          onChange={(event) => setDraftValue(tool.id, name, event.target.value)}
          type="text"
          value={String(value)}
        />
      );
    },
    [setDraftValue, toolDrafts],
  );

  return (
    <section className="context-pane context-pane--tools context-pane--solo">
      <div className="context-tools-subtabs pt-3 pb-1 flex gap-2">
        <button
          aria-pressed={activeToolType === "system"}
          className={`context-subtab-btn rounded-sm border ${activeToolType === "system" ? " context-subtab-btn--active" : ""}`}
          onClick={() => setActiveToolType("system")}
          type="button"
        >
          System
        </button>
        <button
          aria-pressed={activeToolType === "file"}
          className={`context-subtab-btn rounded-sm border ${activeToolType === "file" ? " context-subtab-btn--active" : ""}`}
          onClick={() => setActiveToolType("file")}
          type="button"
        >
          File
        </button>
      </div>

      <div className="context-pane-body context-pane-body--scroll">
        <div className="context-resource-note">
          <div className="context-resource-note__identity">
            <div className="context-resource-note__copy">
              <p className="context-resource-note__eyebrow">
                {activeToolType === "system" ? "System runtime" : "File helpers"}
              </p>
              <p className="context-resource-note__summary">
                {activeToolType === "system"
                  ? "Core runtime actions for orchestration, execution, search, and automation."
                  : "Workspace file operations for uploads, visuals, documents, and asset handling."}
              </p>
            </div>
          </div>
          <span className="route-chip">{visibleTools.length} visible</span>
        </div>

        {toolsError ? (
          <p className="route-error">{toolsError}</p>
        ) : toolsLoading ? (
          <p className="route-empty">Loading tools...</p>
        ) : visibleTools.length === 0 ? (
          <p className="route-empty">No {activeToolType} tools found.</p>
        ) : (
          <div className="route-stack" style={{ gap: 14 }}>
            {toolCollections.map((collection) => (
              <section className="route-stack" key={collection.id} style={{ gap: 8 }}>
                <div className="context-tool-collection-header route-inline">
                  <div className="context-tool-collection-header__copy route-stack" style={{ gap: 4 }}>
                    <h3 className="route-card-title">{collection.label}</h3>
                    <p className="route-empty">{collection.description}</p>
                  </div>
                  <span className="route-chip context-tool-collection-header__count">{collection.tools.length}</span>
                </div>

                <div className="context-tool-list context-tool-list--interactive">
                  {collection.tools.map((tool) => {
                    const pending = pendingToolIds.has(tool.id);
                    const expanded = expandedToolIds.has(tool.id);
                    const interaction = String(tool.interaction_type).toLowerCase();
                    const choice = resolveChoiceControl(tool);
                    const toolProperties = tool.schema?.properties ?? {};
                    const safeDraft = toolDrafts[tool.id] ?? buildToolDraft(tool);

                    return (
                      <article
                        className="context-tool-item context-tool-item--interactive"
                        draggable
                        key={tool.id}
                        onDragStart={(event) => {
                          const payload = encodeContextDragPayload({
                            fileId: tool.id,
                            fromSection: "tool",
                            name: tool.id,
                            kind: "code",
                            token: tool.id,
                            label: tool.name || tool.id,
                            detail: tool.description || "Tool",
                          });
                          event.dataTransfer.setData(CONTEXT_FILE_DRAG_MIME, payload);
                          event.dataTransfer.setData("text/plain", payload);
                          event.dataTransfer.effectAllowed = "copy";
                        }}
                        title="Drag to query bar"
                      >
                        <div className="context-tool-item__content">
                          <div className="context-tool-item__row">
                            <div className="context-tool-item__name-row">
                              {favoriteToolIds.has(tool.id) ? <span className="route-chip">Fav</span> : null}
                              <code className="context-tool-item__name">{tool.id}</code>
                            </div>
                            <div className="context-tool-item__controls">
                              <button
                                aria-label={tool.enabled ? `Disable ${tool.id}` : `Enable ${tool.id}`}
                                className={`settings-toggle${tool.enabled ? " settings-toggle--on" : ""}`}
                                disabled={pending}
                                onClick={() => handleToolToggle(tool)}
                                type="button"
                              >
                                <span className="settings-toggle__thumb" />
                              </button>

                              {interaction === "choose" && choice ? (
                                <select
                                  className="route-select context-tool-select"
                                  disabled={pending}
                                  onChange={(event) => {
                                    const value = event.target.value;
                                    void patchTool(tool.id, {
                                      parameters: {
                                        [choice.parameter]: value,
                                      },
                                    });
                                    setToolDrafts((current) => ({
                                      ...current,
                                      [tool.id]: {
                                        ...(current[tool.id] ?? safeDraft),
                                        [choice.parameter]: value,
                                      },
                                    }));
                                  }}
                                  value={String(choice.value ?? "")}
                                >
                                  {choice.options.map((option) => (
                                    <option key={option} value={option}>
                                      {option}
                                    </option>
                                  ))}
                                </select>
                              ) : null}

                              {interaction === "configure" ? (
                                <button
                                  className="route-btn route-btn--secondary route-btn--small"
                                  disabled={pending || Object.keys(toolProperties).length === 0}
                                  onClick={() => toggleConfigurePanel(tool)}
                                  style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
                                  type="button"
                                >
                                  <ConfigureIcon expanded={expanded} />
                                  <span>{expanded ? "Hide" : "Configure"}</span>
                                </button>
                              ) : null}

                              <button
                                className="route-btn route-btn--secondary route-btn--small"
                                onClick={() => toggleToolFavorite(tool.id)}
                                style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
                                type="button"
                              >
                                <StarIcon filled={favoriteToolIds.has(tool.id)} />
                                <span>{favoriteToolIds.has(tool.id) ? "Unfavorite" : "Favorite"}</span>
                              </button>
                            </div>
                          </div>
                          <p className="context-tool-item__description">{tool.description}</p>
                          <div className="route-inline" style={{ gap: 8, marginTop: 8 }}>
                            <span className="route-chip">{humanizeToken(resolveCollectionId(tool))}</span>
                            <span className="route-chip">{humanizeToken(interaction)}</span>
                          </div>
                        </div>

                        {interaction === "configure" && expanded ? (
                          <div className="context-tool-config">
                            {Object.entries(toolProperties).length === 0 ? (
                              <p className="route-empty">No parameters available.</p>
                            ) : (
                              <div className="route-stack">
                                {Object.entries(toolProperties).map(([name, schema]) => (
                                  <label className="route-field" key={`${tool.id}-${name}`}>
                                    <span className="route-label">{humanizeToken(name)}</span>
                                    {renderConfigureField(tool, name, schema)}
                                  </label>
                                ))}
                              </div>
                            )}
                            {toolDraftErrors[tool.id] ? (
                              <p className="route-error">{toolDraftErrors[tool.id]}</p>
                            ) : null}
                            <div className="context-tool-config__actions">
                              <button
                                className="route-btn route-btn--secondary route-btn--small"
                                disabled={pending}
                                onClick={() => {
                                  setToolDrafts((current) => ({
                                    ...current,
                                    [tool.id]: buildToolDraft(tool),
                                  }));
                                  setToolDraftErrors((current) => {
                                    if (!current[tool.id]) return current;
                                    const next = { ...current };
                                    delete next[tool.id];
                                    return next;
                                  });
                                }}
                                style={{ display: "inline-flex", alignItems: "center", gap: 6 }}
                                type="button"
                              >
                                <ResetIcon />
                                <span>Reset</span>
                              </button>
                              <button
                                className="route-btn route-btn--primary route-btn--small"
                                disabled={pending}
                                onClick={() => {
                                  void saveToolDraft(tool);
                                }}
                                type="button"
                              >
                                Save
                              </button>
                            </div>
                          </div>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
