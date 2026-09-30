"use client";

import { useEffect, useMemo, useState } from "react";

import {
  getProjectBudgetPolicy,
  getProject,
  getProjectProfile,
  getProjectSettings,
  listPlugins,
  listTools,
  pickLocalDirectory,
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
import { getProjectWorkspacePath } from "@/lib/projectLock";
import { getActiveForgeRuntimeMode } from "@/lib/forgeRuntimeMode";
import { CenteredOverlay } from "@/components/workspace/CenteredOverlay";

interface ForgeDesktopBridge {
  selectDirectory?: () => Promise<string | null>;
}

declare global {
  interface Window {
    forgeDesktop?: ForgeDesktopBridge;
  }
}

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
  autoUpdateInstructions: boolean;
  packageActivation: string[];
  workspacePath: string;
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
  const [livingInstructions, setLivingInstructions] = useState("");
  const [projectGoals, setProjectGoals] = useState("");
  const [latestProjectState, setLatestProjectState] = useState<Record<string, unknown>>({});
  const [autoUpdateInstructions, setAutoUpdateInstructions] = useState(true);
  const [workspacePath, setWorkspacePath] = useState("");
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
      setLivingInstructions("");
      setProjectGoals("");
      setLatestProjectState({});
      setAutoUpdateInstructions(true);
      setWorkspacePath("");
      setToolCount(0);
      setError(null);
      setLoadedSnapshot(null);
      return;
    }

    const state = project.state ?? {};
    const initialColor = typeof state.color === "string" ? state.color : "";
    const initialWorkspacePath = getProjectWorkspacePath(project);
    setColor(initialColor);
    setWorkspacePath(initialWorkspacePath);
    setBudgetThreshold("");
    setPackages([]);
    setInstructions("");
    setLivingInstructions("");
    setProjectGoals("");
    setLatestProjectState(state);
    setAutoUpdateInstructions(true);
    setToolCount(0);
    setError(null);
    setLoadedSnapshot(null);

    const controller = new AbortController();
    let mounted = true;
    setLoading(true);

    void Promise.all([
      listPlugins(controller.signal).catch(() => ({ plugins: [] })),
      getProjectProfile(project.id, controller.signal),
      getProject(project.id, controller.signal),
      getProjectSettings(project.id, controller.signal),
      getProjectBudgetPolicy(project.id, controller.signal),
      listTools({ projectId: project.id }, controller.signal).catch(() => ({ tools: [] })),
    ])
      .then(([pluginPayload, profile, projectPayload, projectSettings, budgetPolicy, toolPayload]) => {
        if (!mounted || controller.signal.aborted) {
          return;
        }
        const settingsRecord = projectSettings as ProjectSettingsRecord;
        const budgetRecord = budgetPolicy as ProjectBudgetPolicyRecord;
        const nextInstructions = profile.project_conventions?.description ?? "";
        const latestState = projectPayload.project.state ?? {};
        setLatestProjectState(latestState);
        const nextLivingInstructions = typeof latestState.project_instructions === "string" && latestState.project_instructions.trim()
          ? latestState.project_instructions
          : nextInstructions;
        const nextProjectGoals = typeof latestState.project_goals === "string" ? latestState.project_goals : "";
        const nextAutoUpdateInstructions = latestState.auto_update_instructions !== false;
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
        setLivingInstructions(nextLivingInstructions);
        setProjectGoals(nextProjectGoals);
        setAutoUpdateInstructions(nextAutoUpdateInstructions);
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
          autoUpdateInstructions: nextAutoUpdateInstructions,
          packageActivation: rawPackages,
          workspacePath: initialWorkspacePath,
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
  const workspacePathDirty = Boolean(loadedSnapshot) && workspacePath.trim() !== loadedSnapshot?.workspacePath;
  const settingsDirty = Boolean(loadedSnapshot) && (
    colorDirty ||
    workspacePathDirty ||
    instructions !== loadedSnapshot?.instructions ||
    autoUpdateInstructions !== loadedSnapshot?.autoUpdateInstructions ||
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
    const nextWorkspacePath = workspacePath.trim();
    const nextState = {
      ...latestProjectState,
      color: nextColor || undefined,
      auto_update_instructions: autoUpdateInstructions,
    };

    try {
      const [payload] = await Promise.all([
        updateProject(project.id, { state: nextState, workspace_path: nextWorkspacePath }),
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
      setWorkspacePath(nextWorkspacePath);
      setLatestProjectState(nextState);
      setPackages(nextPackages);
      setLoadedSnapshot({
        budgetCents: nextBudgetCents,
        color: nextColor,
        instructions,
        autoUpdateInstructions,
        packageActivation: nextPackages,
        workspacePath: nextWorkspacePath,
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

  const handleChooseDirectory = async () => {
    const picker = window.forgeDesktop?.selectDirectory;
    try {
      if (picker) {
        const selected = await picker();
        if (selected) {
          setWorkspacePath(selected);
        }
        return;
      }

      if (getActiveForgeRuntimeMode() !== "dev") {
        toast.info("Paste an absolute folder path here. Folder picking is available in local Dev or the desktop app.");
        return;
      }

      const { directory } = await pickLocalDirectory();
      if (directory) {
        setWorkspacePath(directory);
      }
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Unable to choose a project directory."));
    }
  };

  return (
    <CenteredOverlay
      ariaLabel="Project settings"
      closeLabel="Close settings"
      hideHeader={false}
      onClose={onClose}
      open={Boolean(project)}
      panelClassName="project-settings-overlay"
      scrollBody={true}
      size="options"
      subtitle="Directory, budget, packages, color and instructions"
      title={`Project Settings — ${projectTitle}`}
    >
      <div className="route-stack" style={{ padding: "0 2px" }}>
        <section className="route-card">
          <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
            <div className="route-stack" style={{ gap: 4 }}>
              <span className="route-label">Project Setup</span>
              <h3 className="route-card-title" style={{ marginBottom: 0 }}>{projectTitle}</h3>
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

        <section className="route-card route-stack">
          <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
            <div className="route-stack" style={{ gap: 6 }}>
              <h2 className="route-card-title">Project directory</h2>
              <p className="route-copy" style={{ margin: 0 }}>
                Attach any real folder so Files, tools, and agent chat work inside that project tree.
              </p>
            </div>
            <span className="route-chip">{workspacePath.trim() ? "Attached" : "Not attached"}</span>
          </div>
          <label className="route-field">
            <span className="route-label">Absolute folder path</span>
            <div className="route-inline" style={{ gap: 8, alignItems: "stretch", flexWrap: "wrap" }}>
              <input
                aria-label="Project directory path"
                className="route-input"
                disabled={loading || saving}
                onChange={(event) => setWorkspacePath(event.target.value)}
                placeholder="/home/you/projects/my-app"
                style={{ flex: 1 }}
                type="text"
                value={workspacePath}
              />
              <button
                className="route-btn route-btn--secondary"
                disabled={loading || saving}
                onClick={() => void handleChooseDirectory()}
                type="button"
              >
                Choose folder
              </button>
              <button
                aria-label="Detach project directory"
                className="route-btn route-btn--secondary"
                disabled={loading || saving || !workspacePath.trim()}
                onClick={() => setWorkspacePath("")}
                type="button"
              >
                Detach
              </button>
            </div>
          </label>
          <p className="route-empty" style={{ margin: 0 }}>
            The folder must already exist on the machine running Fora. Saving an empty path detaches it.
          </p>
        </section>

        <section className="route-grid-3">
          <article className="route-card route-stack">
            <span className="route-label">Budget</span>
            <h2 className="route-card-title tabular-nums" style={{ marginBottom: 0 }}>{formatThreshold(budgetThreshold)}</h2>
            <p className="route-empty">Project-bound warning threshold used during routing and execution.</p>
          </article>
          <article className="route-card route-stack">
            <span className="route-label">Packages</span>
            <h2 className="route-card-title tabular-nums" style={{ marginBottom: 0 }}>{packages.length}</h2>
            <p className="route-empty">Only selected package tools stay active by default.</p>
          </article>
          <article className="route-card route-stack">
            <span className="route-label">Tools</span>
            <h2 className="route-card-title tabular-nums" style={{ marginBottom: 0 }}>{toolCount}</h2>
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
                style={{ width: 120 }}
                type="text"
                value={color}
              />
              <button
                aria-label="Save project color"
                className="route-btn route-btn--secondary"
                disabled={loading || saving || !colorDirty}
                onClick={() => void handleSave(false)}
                type="button"
              >
                Save color
              </button>
            </div>
          </div>
        </section>

        <section className="route-card route-stack">
          <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
            <div className="route-stack" style={{ gap: 6 }}>
              <h2 className="route-card-title">Project guidance</h2>
              <p className="route-copy" style={{ margin: 0 }}>
                Instructions and expectations for Forge when working in this project.
              </p>
            </div>
          </div>
          <label className="route-field">
            <span className="route-label">Instructions</span>
            <textarea
              aria-label="Instructions for Forge"
              className="route-textarea"
              disabled={loading || saving}
              onChange={(event) => {
                setInstructions(event.target.value);
                setLivingInstructions(event.target.value);
              }}
              placeholder="e.g. Always use TypeScript, prefer functional components, add tests for new features..."
              rows={4}
              value={livingInstructions || instructions}
            />
          </label>
          {projectGoals ? (
            <div className="route-field">
              <span className="route-label">Current project goals</span>
              <p className="route-copy" style={{ margin: 0, whiteSpace: "pre-wrap" }}>
                {projectGoals}
              </p>
            </div>
          ) : null}
          <label className="route-checkbox-label">
            <input
              aria-label="Allow Forge to update project instructions and goals"
              checked={autoUpdateInstructions}
              disabled={loading || saving}
              onChange={(event) => setAutoUpdateInstructions(event.target.checked)}
              type="checkbox"
            />
            <span>
              <span className="route-label" style={{ display: "block" }}>Allow Forge to update project instructions and goals</span>
              <span className="route-empty" style={{ display: "block", marginTop: 4 }}>
                When enabled, Forge can keep this project&apos;s living guidance and goals current with the work.
              </span>
            </span>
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
    </CenteredOverlay>
  );
}
