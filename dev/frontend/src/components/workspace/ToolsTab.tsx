"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { listProjects, listTools, updateTool, type ProjectRecord, type ToolRecord } from "@/lib/api";
import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";
import { buildDefaultSpaceName } from "@/lib/workspaceProjects";

import { TOOLS_STATE_CHANGE_EVENT, TOOLS_STATE_STORAGE_KEY } from "./WorkspaceEventContexts";
import { CONTEXT_FILE_DRAG_MIME, encodeContextDragPayload } from "./contextDrag";
import { useWorkspaceState } from "./WorkspaceStateContext";

type ToolSectionId = "system" | "space" | "project";

const HIDDEN_TOOL_IDS = new Set([
  "capture_viewport",
  "export_model",
  "generate_model",
  "get_model_info",
  "set_parameter",
  "suggest_param_fix",
  "suggest_parameter_fix",
]);

function publishToolsState(rows: ToolRecord[]): void {
  const enabledMap = Object.fromEntries(rows.map((tool) => [tool.id, Boolean(tool.enabled)]));
  try {
    localStorage.setItem(TOOLS_STATE_STORAGE_KEY, JSON.stringify(enabledMap));
  } catch {}
  window.dispatchEvent(new CustomEvent(TOOLS_STATE_CHANGE_EVENT, {
    detail: {
      enabledMap,
      enabledTools: rows.filter((tool) => tool.enabled).map((tool) => tool.id).sort((a, b) => a.localeCompare(b)),
      disabledTools: rows.filter((tool) => !tool.enabled).map((tool) => tool.id).sort((a, b) => a.localeCompare(b)),
      updatedAt: Date.now(),
    },
  }));
}

function humanizeToken(token: string): string {
  const cleaned = token.replace(/[_-]+/g, " ").trim();
  return cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : token;
}

function normalizeToolType(value: unknown): "system" | "file" {
  const token = String(value ?? "").trim().toLowerCase();
  return token === "file" || token === "legacy-image" ? "file" : "system";
}

function resolveCollectionId(tool: ToolRecord): string {
  const token = String(tool.category ?? "").trim().toLowerCase();
  if (!token || token === "all" || token === String(tool.tool_type ?? "").trim().toLowerCase()) {
    return "general";
  }
  return token;
}

function sectionIdForTool(tool: ToolRecord): ToolSectionId {
  const scopeClass = String(tool.scope_class ?? "").trim().toLowerCase();
  if (scopeClass === "system") return "system";
  return normalizeToolType(tool.tool_type) === "file" ? "space" : "project";
}

function summaryForSection(sectionId: ToolSectionId, spaceLabel: string, projectLabel: string): string {
  if (sectionId === "system") {
    return "Core runtime actions for orchestration, execution, search, and automation.";
  }
  if (sectionId === "space") {
    return `${spaceLabel} helpers that live with the shared workspace and file layer.`;
  }
  return `${projectLabel} tools active for the current project and its package stack.`;
}

export function ToolsTab() {
  const {
    state: { currentProjectId },
  } = useWorkspaceState();
  const { profile } = useForgeAccountProfile();
  const [tools, setTools] = useState<ToolRecord[]>([]);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingToolIds, setPendingToolIds] = useState<Set<string>>(new Set());
  const spaceLabel = buildDefaultSpaceName(profile?.forge_name);

  const refreshTools = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [toolPayload, projectPayload] = await Promise.all([
        listTools({ projectId: currentProjectId }, signal),
        listProjects(signal).catch(() => ({ projects: [] })),
      ]);
      const rows = (toolPayload.tools ?? [])
        .filter((tool) => !HIDDEN_TOOL_IDS.has(tool.id))
        .sort((left, right) => left.name.localeCompare(right.name));
      setTools(rows);
      setProjects(projectPayload.projects ?? []);
      publishToolsState(rows);
      setError(null);
    } catch (cause) {
      if (signal?.aborted) return;
      setTools([]);
      setProjects([]);
      setError(cause instanceof Error ? cause.message : "Failed to load tools.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [currentProjectId]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshTools(controller.signal);
    return () => controller.abort();
  }, [refreshTools]);

  const currentProject = useMemo(
    () => projects.find((project) => project.id === currentProjectId) ?? null,
    [currentProjectId, projects],
  );

  const sections = useMemo(() => {
    const projectLabel = currentProject?.name?.trim() || "Current Project";
    const buckets = new Map<ToolSectionId, ToolRecord[]>([
      ["system", []],
      ["space", []],
      ["project", []],
    ]);
    for (const tool of tools) {
      const sectionId = sectionIdForTool(tool);
      buckets.set(sectionId, [...(buckets.get(sectionId) ?? []), tool]);
    }
    return (["system", "space", "project"] as ToolSectionId[]).map((sectionId) => {
      const grouped = new Map<string, ToolRecord[]>();
      for (const tool of buckets.get(sectionId) ?? []) {
        const collectionId = resolveCollectionId(tool);
        grouped.set(collectionId, [...(grouped.get(collectionId) ?? []), tool]);
      }
      return {
        id: sectionId,
        label: sectionId === "system" ? "System" : sectionId === "space" ? spaceLabel : projectLabel,
        summary: summaryForSection(sectionId, spaceLabel, projectLabel),
        count: (buckets.get(sectionId) ?? []).length,
        collections: Array.from(grouped.entries())
          .sort(([left], [right]) => left === "general" ? -1 : right === "general" ? 1 : left.localeCompare(right))
          .map(([collectionId, collectionTools]) => ({
            id: collectionId,
            label: humanizeToken(collectionId),
            tools: collectionTools,
          })),
      };
    });
  }, [currentProject?.name, spaceLabel, tools]);

  const handleToggle = useCallback(async (tool: ToolRecord) => {
    setPendingToolIds((current) => new Set(current).add(tool.id));
    try {
      const response = await updateTool(tool.id, { enabled: !tool.enabled }, { projectId: currentProjectId });
      setTools((current) => {
        const next = current
          .map((item) => item.id === tool.id ? response.tool : item)
          .sort((left, right) => left.name.localeCompare(right.name));
        publishToolsState(next);
        return next;
      });
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Failed to update tool.");
    } finally {
      setPendingToolIds((current) => {
        const next = new Set(current);
        next.delete(tool.id);
        return next;
      });
    }
  }, [currentProjectId]);

  return (
    <section className="context-pane context-pane--tools context-pane--solo">
      <div className="context-pane-body context-pane-body--scroll">
        <div className="context-resource-note">
          <div className="context-resource-note__identity">
            <div className="context-resource-note__copy">
              <p className="context-resource-note__eyebrow">Workspace tool inventory</p>
              <p className="context-resource-note__summary">
                Tools stay grouped by `System`, `{spaceLabel}`, and the current project so the right rail matches workspace scope.
              </p>
            </div>
          </div>
          <span className="route-chip">{tools.length} total</span>
        </div>

        {error ? (
          <p className="route-error">{error}</p>
        ) : loading ? (
          <p className="route-empty">Loading tools...</p>
        ) : tools.length === 0 ? (
          <p className="route-empty">No tools found for this project.</p>
        ) : (
          <div className="route-stack" style={{ gap: 14 }}>
            {sections.map((section) => (
              <section className="route-stack" key={section.id} style={{ gap: 8 }}>
                <div className="context-tool-collection-header route-inline">
                  <div className="context-tool-collection-header__copy route-stack" style={{ gap: 4 }}>
                    <h3 className="route-card-title">{section.label}</h3>
                    <p className="route-empty">{section.summary}</p>
                  </div>
                  <span className="route-chip context-tool-collection-header__count">{section.count}</span>
                </div>

                {section.count === 0 ? (
                  <p className="route-empty">No active tools in this scope.</p>
                ) : (
                  section.collections.map((collection) => (
                    <section className="route-stack" key={`${section.id}-${collection.id}`} style={{ gap: 8 }}>
                      <div className="context-tool-collection-header route-inline">
                        <div className="context-tool-collection-header__copy route-stack" style={{ gap: 4 }}>
                          <h4 className="route-card-title">{collection.label}</h4>
                          <p className="route-empty">{collection.tools.length} tool{collection.tools.length === 1 ? "" : "s"}</p>
                        </div>
                      </div>

                      <div className="context-tool-list context-tool-list--interactive">
                        {collection.tools.map((tool) => (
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
                                  <code className="context-tool-item__name">{tool.id}</code>
                                </div>
                                <div className="context-tool-item__controls">
                                  {String(tool.interaction_type ?? "").trim().toLowerCase() === "configure" ? (
                                    <span className="route-chip">Configure</span>
                                  ) : null}
                                  <button
                                    aria-label={tool.enabled ? `Disable ${tool.id}` : `Enable ${tool.id}`}
                                    className={`settings-toggle${tool.enabled ? " settings-toggle--on" : ""}`}
                                    disabled={pendingToolIds.has(tool.id)}
                                    onClick={() => {
                                      void handleToggle(tool);
                                    }}
                                    type="button"
                                  >
                                    <span className="settings-toggle__thumb" />
                                  </button>
                                </div>
                              </div>
                              <p className="context-tool-item__description">{tool.description}</p>
                              <div className="route-inline" style={{ gap: 8, marginTop: 8 }}>
                                <span className="route-chip">{section.label}</span>
                                <span className="route-chip">{humanizeToken(String(tool.interaction_type ?? "toggle"))}</span>
                              </div>
                            </div>
                          </article>
                        ))}
                      </div>
                    </section>
                  ))
                )}
              </section>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
