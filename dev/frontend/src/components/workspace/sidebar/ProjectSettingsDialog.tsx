"use client";

import { useEffect, useMemo, useState } from "react";

import {
  getProjectBudgetPolicy,
  getProjectProfile,
  getProjectSettings,
  listPlugins,
  listTools,
  updateProject,
  updateProjectBudgetPolicy,
  updateProjectProfile,
  updateProjectSettings,
  type PluginRecord,
  type ProjectBudgetPolicyRecord,
  type ProjectProfile,
  type ProjectRecord,
  type ProjectSettingsRecord,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

interface ProjectSettingsDialogProps {
  project: ProjectRecord | null;
  onClose: () => void;
  onProjectUpdated?: (project: ProjectRecord) => void;
}

function formatThreshold(value: string): string {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return "No alert";
  }
  return `$${parsed.toFixed(2)}`;
}

function parseBudgetCents(value: string): number {
  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) && parsed > 0 ? Math.round(parsed * 100) : 0;
}

function normalizeColorValue(value: string | undefined): string {
  return String(value ?? "").trim().toLowerCase();
}

function normalizeStringList(values: string[]): string[] {
  const seen = new Set<string>();
  const normalized: string[] = [];

  for (const value of values) {
    const nextValue = String(value).trim();
    if (!nextValue || seen.has(nextValue)) {
      continue;
    }
    seen.add(nextValue);
    normalized.push(nextValue);
  }

  return normalized;
}

function normalizePluginIdentity(value: string | undefined): string {
  return String(value ?? "").trim().toLowerCase();
}

function getPluginDisplayKey(plugin: PluginRecord): string {
  const parts = [
    normalizePluginIdentity(plugin.name),
    normalizePluginIdentity(plugin.description),
    normalizePluginIdentity(plugin.type),
    normalizePluginIdentity(plugin.version),
  ];
  return parts.some(Boolean) ? parts.join("|") : `id:${plugin.id.trim()}`;
}

function dedupeVisiblePlugins(plugins: PluginRecord[]): PluginRecord[] {
  const seenIds = new Set<string>();
  const seenDisplayKeys = new Set<string>();
  const deduped: PluginRecord[] = [];

  for (const plugin of plugins) {
    const id = plugin.id.trim();
    const displayKey = getPluginDisplayKey(plugin);
    if ((id && seenIds.has(id)) || seenDisplayKeys.has(displayKey)) {
      continue;
    }
    if (id) {
      seenIds.add(id);
    }
    seenDisplayKeys.add(displayKey);
    deduped.push(plugin);
  }

  return deduped;
}

interface LoadedProjectSettingsSnapshot {
  budgetCents: number;
  color: string;
  instructions: string;
  packageActivation: string[];
}

function sameStringList(left: string[], right: string[]): boolean {
  return left.length === right.length && left.every((value, index) => value === right[index]);
}

export function ProjectSettingsDialog({
  project,
  onClose,
  onProjectUpdated,
}: ProjectSettingsDialogProps) {
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [color, setColor] = useState("");
  const [budgetThreshold, setBudgetThreshold] = useState("");
  const [packages, setPackages] = useState<string[]>([]);
  const [instructions, setInstructions] = useState("");
  const [toolCount, setToolCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadedSnapshot, setLoadedSnapshot] = useState<LoadedProjectSettingsSnapshot | null>(null);

  useEffect(() => {
    if (!project) {
      setColor("");
      setBudgetThreshold("");
      setPackages([]);
      setInstructions("");
      setToolCount(0);
      setError(null);
      setLoadedSnapshot(null);
      return;
    }

    const state = project.state ?? {};
    const initialColor = typeof state.color === "string" ? state.color : "";
    setColor(initialColor);
    setBudgetThreshold("");
    setPackages([]);
    setInstructions("");
    setToolCount(0);
    setError(null);
    setLoadedSnapshot(null);

    const controller = new AbortController();
    let mounted = true;
    setLoading(true);

    void Promise.all([
      listPlugins(controller.signal).catch(() => ({ plugins: [] })),
      getProjectProfile(project.id, controller.signal),
      getProjectSettings(project.id, controller.signal),
      getProjectBudgetPolicy(project.id, controller.signal),
      listTools({ projectId: project.id }, controller.signal).catch(() => ({ tools: [] })),
    ])
      .then(([pluginPayload, profile, projectSettings, budgetPolicy, toolPayload]) => {
        if (!mounted || controller.signal.aborted) {
          return;
        }
        const settingsRecord = projectSettings as ProjectSettingsRecord;
        const budgetRecord = budgetPolicy as ProjectBudgetPolicyRecord;
        const nextInstructions = profile.project_conventions?.description ?? "";
        const nextPackages = Array.isArray(settingsRecord.package_activation)
          ? normalizeStringList(settingsRecord.package_activation)
          : [];
        const rawPackages = Array.isArray(settingsRecord.package_activation)
          ? settingsRecord.package_activation.map((value) => String(value))
          : [];
        const nextBudgetCents =
          typeof budgetRecord.spend_warning_cents === "number" && budgetRecord.spend_warning_cents > 0
            ? budgetRecord.spend_warning_cents
            : 0;
        setPlugins(pluginPayload.plugins ?? []);
        setInstructions(nextInstructions);
        setPackages(nextPackages);
        setBudgetThreshold(
          nextBudgetCents > 0
            ? String(nextBudgetCents / 100)
            : "",
        );
        setToolCount(Array.isArray(toolPayload.tools) ? toolPayload.tools.length : 0);
        setLoadedSnapshot({
          budgetCents: nextBudgetCents,
          color: normalizeColorValue(initialColor),
          instructions: nextInstructions,
          packageActivation: rawPackages,
        });
      })
      .catch((cause) => {
        if (!mounted || controller.signal.aborted) {
          return;
        }
        const message = getErrorMessage(cause, "Unable to load project settings.");
        setError(message);
        toast.error(message);
      })
      .finally(() => {
        if (mounted && !controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [project]);

  useEffect(() => {
    if (!project) {
      return undefined;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented) {
        onClose();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose, project]);

  const availablePlugins = useMemo(
    () =>
      dedupeVisiblePlugins(plugins).sort((left, right) =>
        left.name.localeCompare(right.name, undefined, { sensitivity: "base" }),
      ),
    [plugins],
  );

  const normalizedPackages = useMemo(() => normalizeStringList(packages), [packages]);
  const currentBudgetCents = parseBudgetCents(budgetThreshold);
  const colorDirty = Boolean(loadedSnapshot) && normalizeColorValue(color) !== loadedSnapshot?.color;
  const settingsDirty = Boolean(loadedSnapshot) && (
    colorDirty ||
    instructions !== loadedSnapshot?.instructions ||
    currentBudgetCents !== loadedSnapshot?.budgetCents ||
    !sameStringList(normalizedPackages, loadedSnapshot?.packageActivation ?? [])
  );
  const saveDisabled = saving || loading || !settingsDirty;

  const handleSave = async (closeOnSave = true) => {
    if (!project || loading || !settingsDirty) {
      return;
    }

    setSaving(true);
    setError(null);
    const nextBudgetCents = currentBudgetCents;
    const nextPackages = normalizedPackages;
    const nextColor = normalizeColorValue(color);
    const nextState = {
      ...project.state,
      color: nextColor || undefined,
    };

    try {
      const [payload] = await Promise.all([
        updateProject(project.id, { state: nextState }),
        updateProjectSettings(project.id, {
          package_activation: nextPackages,
        } as Partial<ProjectSettingsRecord>),
        updateProjectBudgetPolicy(project.id, {
          spend_warning_cents: nextBudgetCents,
        } as Partial<ProjectBudgetPolicyRecord>),
        updateProjectProfile(project.id, {
          project_conventions: {
            description: instructions,
          },
        } as Partial<ProjectProfile>),
      ]);
      onProjectUpdated?.(payload.project);
      setColor(nextColor);
      setPackages(nextPackages);
      setLoadedSnapshot({
        budgetCents: nextBudgetCents,
        color: nextColor,
        instructions,
        packageActivation: nextPackages,
      });
      toast.success("Project setup saved.");
      if (closeOnSave) {
        onClose();
      }
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to save project setup.");
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  };

  if (!project) {
    return null;
  }

  const projectTitle = project.name || "Untitled project";

  return (
    <div className="overlay-backdrop" onClick={onClose}>
      <aside
        aria-label="Project settings"
        aria-modal="true"
        className="project-settings-dialog"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
      >
        <div className="route-stack">
          <section className="route-card">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <span className="route-label">Project Setup</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>{projectTitle}</h2>
                <p className="route-copy" style={{ margin: 0 }}>
                  Policies, default packages, and project-scoped guidance.
                </p>
              </div>
              <div className="route-inline" style={{ gap: 8 }}>
                <button className="route-btn route-btn--primary route-btn--small" disabled={saveDisabled} onClick={() => void handleSave(false)} type="button">
                  {saving ? "Saving..." : "Save settings"}
                </button>
                <button className="route-btn route-btn--secondary route-btn--small" onClick={onClose} type="button">
                  Close
                </button>
              </div>
            </div>
          </section>

          {error ? <p className="route-error">{error}</p> : null}

          <section className="route-grid-3">
            <article className="route-card route-stack">
              <span className="route-label">Budget</span>
              <h2 className="route-card-title" style={{ marginBottom: 0 }}>{formatThreshold(budgetThreshold)}</h2>
              <p className="route-empty">Project-bound warning threshold used during routing and execution.</p>
            </article>
            <article className="route-card route-stack">
              <span className="route-label">Packages</span>
              <h2 className="route-card-title" style={{ marginBottom: 0 }}>{packages.length}</h2>
              <p className="route-empty">Only selected package tools stay active by default.</p>
            </article>
            <article className="route-card route-stack">
              <span className="route-label">Tools</span>
              <h2 className="route-card-title" style={{ marginBottom: 0 }}>{toolCount}</h2>
              <p className="route-empty">Current project tool inventory after filtering.</p>
            </article>
          </section>

          <section className="route-card route-stack">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h2 className="route-card-title">Project color</h2>
                <p className="route-copy" style={{ margin: 0 }}>Choose a color to distinguish this project.</p>
              </div>
              <div className="project-settings-dialog__swatch" style={{ background: color || "var(--app-surface-muted)" }} />
            </div>
            <div className="route-field">
              <span className="route-label">Color</span>
              <div className="route-inline" style={{ gap: 8 }}>
                <input
                  aria-label="Project color picker"
                  className="route-input"
                  onChange={(event) => setColor(event.target.value)}
                  style={{ width: 48, padding: 0, height: 36 }}
                  type="color"
                  value={color || "#888888"}
                />
                <input
                  aria-label="Project color hex value"
                  className="route-input"
                  onChange={(event) => setColor(event.target.value)}
                  placeholder="#888888"
                  style={{ flex: 1 }}
                  type="text"
                  value={color}
                />
                <button
                  aria-label="Save project color"
                  className="route-btn route-btn--primary"
                  disabled={saving || loading || !colorDirty}
                  onClick={() => void handleSave(false)}
                  type="button"
                >
                  {saving ? "..." : "Save color"}
                </button>
              </div>
            </div>
          </section>

          <section className="route-card route-stack">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h2 className="route-card-title">Project instructions</h2>
                <p className="route-copy" style={{ margin: 0 }}>Persistent guidance for Forge inside this project.</p>
              </div>
              <span className="route-chip">{instructions.trim() ? "Configured" : "Optional"}</span>
            </div>
            <label className="route-field">
              <span className="route-label">Instructions for Forge</span>
              <textarea
                className="route-input"
                disabled={loading}
                onChange={(event) => setInstructions(event.target.value)}
                placeholder="Describe architecture, domain rules, stack expectations, or project-specific constraints."
                rows={7}
                style={{ width: "100%", resize: "vertical", minHeight: 160 }}
                value={instructions}
              />
            </label>
          </section>

          <section className="route-card route-stack">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h2 className="route-card-title">Budget policy</h2>
                <p className="route-copy" style={{ margin: 0 }}>Set an internal warning threshold for this project.</p>
              </div>
              <span className="route-chip">{formatThreshold(budgetThreshold)}</span>
            </div>
            <label className="route-field">
              <span className="route-label">Threshold in USD</span>
              <input
                className="route-input"
                inputMode="decimal"
                min="0"
                onChange={(event) => setBudgetThreshold(event.target.value)}
                placeholder="50.00"
                step="0.01"
                type="number"
                value={budgetThreshold}
              />
            </label>
          </section>

          <section className="route-card route-stack">
            <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
              <div className="route-stack" style={{ gap: 6 }}>
                <h2 className="route-card-title">Default package stack</h2>
                <p className="route-copy" style={{ margin: 0 }}>Choose installed packages that should light up by default.</p>
              </div>
              <span className="route-chip">{packages.length} selected</span>
            </div>

            {availablePlugins.length === 0 ? (
              <p className="route-empty">{loading ? "Loading packages..." : "No packages are installed yet for this account."}</p>
            ) : (
              <div className="route-grid-2">
                {availablePlugins.map((plugin) => {
                  const selected = packages.includes(plugin.id);
                  return (
                    <button
                      aria-pressed={selected}
                      className="route-card route-stack project-settings-dialog__package"
                      key={plugin.id}
                      onClick={() =>
                        setPackages((current) =>
                          current.includes(plugin.id)
                            ? current.filter((value) => value !== plugin.id)
                            : [...current, plugin.id],
                        )
                      }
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
              Changes stay scoped to this project.
            </p>
            <button className="route-btn route-btn--primary" disabled={saveDisabled} onClick={() => void handleSave()} type="button">
              {saving ? "Saving..." : "Save project setup"}
            </button>
          </section>
        </div>
      </aside>
    </div>
  );
}
