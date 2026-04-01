"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { AppHeader } from "@/components/layout/AppHeader";
import {
  archiveProject,
  listPlugins,
  listProjects,
  updateProject,
  type PluginRecord,
  type ProjectRecord,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function formatTimestamp(value: string): string {
  if (!value.trim()) {
    return "Unknown";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString();
}

function formatThreshold(value: string): string {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return "No alert";
  }
  return `$${parsed.toFixed(2)}`;
}

export default function ProjectSettingsPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const projectId = Array.isArray(params?.id) ? params.id[0] : params?.id ?? "";

  const [project, setProject] = useState<ProjectRecord | null>(null);
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [budgetThreshold, setBudgetThreshold] = useState("");
  const [activePackages, setActivePackages] = useState<string[]>([]);
  const [isSaving, setIsSaving] = useState(false);
  const [confirmArchiveOpen, setConfirmArchiveOpen] = useState(false);
  const [isArchiving, setIsArchiving] = useState(false);

  useEffect(() => {
    if (!projectId) {
      setError("Project not found.");
      setIsLoading(false);
      return;
    }

    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        const [projectPayload, pluginPayload] = await Promise.all([
          listProjects(controller.signal, { includeArchived: true }),
          listPlugins(controller.signal),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }

        const currentProject = projectPayload.projects?.find((item) => item.id === projectId) ?? null;
        if (!currentProject) {
          setProject(null);
          setPlugins(pluginPayload.plugins ?? []);
          setError("Project not found.");
          return;
        }

        const state = currentProject.state ?? {};
        setProject(currentProject);
        setPlugins(pluginPayload.plugins ?? []);
        setBudgetThreshold(typeof state.budget_threshold === "number" ? String(state.budget_threshold) : "");
        setActivePackages(
          Array.isArray(state.active_packages)
            ? state.active_packages.map((value) => String(value)).filter(Boolean)
            : [],
        );
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          const message = getErrorMessage(cause, "Failed to load project setup.");
          setError(message);
          toast.error(message);
        }
      } finally {
        if (mounted && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, [projectId]);

  const availablePlugins = useMemo(
    () => [...plugins].sort((left, right) => left.name.localeCompare(right.name, undefined, { sensitivity: "base" })),
    [plugins],
  );

  const handleTogglePackage = useCallback((pluginId: string) => {
    setActivePackages((current) =>
      current.includes(pluginId) ? current.filter((value) => value !== pluginId) : [...current, pluginId],
    );
  }, []);

  const handleSaveSettings = useCallback(async () => {
    if (!project) {
      return;
    }

    setIsSaving(true);
    setError(null);

    const parsedThreshold = Number.parseFloat(budgetThreshold);
    const nextState = {
      ...project.state,
      budget_threshold: Number.isFinite(parsedThreshold) && parsedThreshold > 0 ? parsedThreshold : null,
      active_packages: activePackages,
    };

    try {
      const response = await updateProject(project.id, { state: nextState });
      setProject(response.project);
      toast.success("Project setup saved.");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to save project setup.");
      setError(message);
      toast.error(message);
    } finally {
      setIsSaving(false);
    }
  }, [activePackages, budgetThreshold, project]);

  const handleArchiveProject = useCallback(async () => {
    if (!project || project.archived_at) {
      setConfirmArchiveOpen(false);
      return;
    }

    setIsArchiving(true);
    setConfirmArchiveOpen(false);
    setError(null);
    try {
      await archiveProject(project.id);
      toast.success("Project archived.");
      router.push("/projects");
    } catch (cause) {
      const message = getErrorMessage(cause, "Unable to archive project.");
      setError(message);
      toast.error(message);
    } finally {
      setIsArchiving(false);
    }
  }, [project, router]);

  const selectedPlugins = activePackages.length;

  return (
    <main className="route-shell app-bg">
      <AppHeader
        title="Project Setup"
        subtitle={project ? `Policies, default packages, and alert thresholds for ${project.name}.` : "Loading project setup."}
        backLink={{ href: "/projects", label: "Projects" }}
      />

      <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
        {error ? <p className="route-error">{error}</p> : null}

        {isLoading ? (
          <section className="route-skeleton-grid" aria-busy="true" aria-live="polite">
            {Array.from({ length: 3 }).map((_, index) => (
              <article className="route-card route-stack route-skeleton--card" key={`project-settings-skeleton-${index}`}>
                <div className="route-skeleton route-skeleton--title" />
                <div className="route-skeleton route-skeleton--text" />
                <div className="route-skeleton route-skeleton--button" />
              </article>
            ))}
          </section>
        ) : !project ? (
          <section className="route-card route-stack">
            <h2 className="route-card-title">Project unavailable</h2>
            <p className="route-copy">The project could not be found. It may have been deleted or archived elsewhere.</p>
            <div className="route-inline">
              <Link className="route-btn route-btn--primary route-btn--small" href="/projects">
                Return to projects
              </Link>
            </div>
          </section>
        ) : (
          <>
            <section className="route-grid-3">
              <article className="route-card route-stack">
                <span className="route-label">Budget alert</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>{formatThreshold(budgetThreshold)}</h2>
                <p className="route-empty">Warn the team before this project burns through its account allocation.</p>
              </article>
              <article className="route-card route-stack">
                <span className="route-label">Default packages</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>{selectedPlugins}</h2>
                <p className="route-empty">Packages auto-enabled whenever this project is loaded into the workspace.</p>
              </article>
              <article className="route-card route-stack">
                <span className="route-label">Project state</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>{project.archived_at ? "Archived" : "Active"}</h2>
                <p className="route-empty">Updated {formatTimestamp(project.updated_at)}</p>
              </article>
            </section>

            <section className="route-grid-2">
              <article className="route-card route-stack">
                <span className="route-label">Project details</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>{project.name}</h2>
                <p className="route-copy">
                  Tune project-specific defaults here so the workspace opens with the right package set and alert posture.
                </p>
                <div className="route-inline">
                  <span className="route-chip">Created {formatTimestamp(project.created_at)}</span>
                  <span className="route-chip">Updated {formatTimestamp(project.updated_at)}</span>
                </div>
              </article>

              <article className="route-card route-stack">
                <span className="route-label">Workspace link</span>
                <h2 className="route-card-title" style={{ marginBottom: 0 }}>Jump back into the editor</h2>
                <p className="route-copy">
                  Save here, then reopen the workspace to continue with the project selection and package stack already prepared.
                </p>
                <div className="route-inline">
                  <Link className="route-btn route-btn--primary route-btn--small" href="/workspace">
                    Open workspace
                  </Link>
                  <Link className="route-btn route-btn--secondary route-btn--small" href="/plugins">
                    Browse packages
                  </Link>
                </div>
              </article>
            </section>

            <section className="route-card route-stack">
              <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                <div className="route-stack" style={{ gap: 6 }}>
                  <h2 className="route-card-title">Budget policy</h2>
                  <p className="route-copy" style={{ margin: 0 }}>
                    Set an internal warning threshold for this project. Leave blank to rely only on account-wide caps.
                  </p>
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
                  <p className="route-copy" style={{ margin: 0 }}>
                    Choose which installed marketplace packages should light up by default whenever this project is loaded.
                  </p>
                </div>
                <span className="route-chip">{selectedPlugins} selected</span>
              </div>

              {availablePlugins.length === 0 ? (
                <div className="route-stack">
                  <p className="route-empty">No packages are installed yet for this account.</p>
                  <div className="route-inline">
                    <Link className="route-btn route-btn--primary route-btn--small" href="/plugins">
                      Open marketplace
                    </Link>
                  </div>
                </div>
              ) : (
                <div className="route-grid-2">
                  {availablePlugins.map((plugin) => {
                    const selected = activePackages.includes(plugin.id);
                    return (
                      <button
                        aria-pressed={selected}
                        className="route-card route-stack"
                        key={plugin.id}
                        onClick={() => handleTogglePackage(plugin.id)}
                        style={{
                          cursor: "pointer",
                          textAlign: "left",
                          padding: 18,
                          borderColor: selected
                            ? "color-mix(in srgb, var(--app-accent) 50%, var(--app-border) 50%)"
                            : undefined,
                          background: selected
                            ? "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface) 90%)"
                            : undefined,
                        }}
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

            <section className="route-inline" style={{ justifyContent: "space-between", alignItems: "center", gap: 16 }}>
              <p className="route-copy" style={{ margin: 0 }}>
                Changes stay scoped to this project. They do not overwrite global account or workspace defaults.
              </p>
              <div className="route-inline">
                <button
                  className="route-btn route-btn--primary"
                  disabled={isSaving || isArchiving}
                  onClick={() => void handleSaveSettings()}
                  type="button"
                >
                  {isSaving ? "Saving..." : "Save project setup"}
                </button>
              </div>
            </section>

            <section
              className="route-card route-stack"
              style={{
                borderColor: "color-mix(in srgb, var(--app-error) 30%, var(--app-border) 70%)",
                background: "color-mix(in srgb, var(--app-error) 6%, var(--app-surface) 94%)",
              }}
            >
              <span className="route-label">Danger zone</span>
              <h2 className="route-card-title" style={{ marginBottom: 0 }}>Archive this project</h2>
              <p className="route-copy">
                Archiving removes the project from active lists and workspace switching. Restore flows should be handled from backend operations, not this UI.
              </p>
              <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center", gap: 16 }}>
                <span className="route-chip">{project.archived_at ? `Archived ${formatTimestamp(project.archived_at)}` : "Active project"}</span>
                <button
                  className="route-btn route-btn--secondary"
                  disabled={Boolean(project.archived_at) || isArchiving}
                  onClick={() => setConfirmArchiveOpen(true)}
                  style={{
                    borderColor: "color-mix(in srgb, var(--app-error) 40%, var(--app-border) 60%)",
                    color: "var(--app-error)",
                  }}
                  type="button"
                >
                  {project.archived_at ? "Already archived" : isArchiving ? "Archiving..." : "Archive project"}
                </button>
              </div>
            </section>
          </>
        )}
      </section>

      <ConfirmDialog
        cancelLabel="Keep active"
        confirmLabel="Archive project"
        description={`"${project?.name || "This project"}" will be removed from active workspace selection and project lists.`}
        isPending={isArchiving}
        onCancel={() => setConfirmArchiveOpen(false)}
        onConfirm={() => void handleArchiveProject()}
        open={confirmArchiveOpen}
        title="Archive this project?"
        tone="danger"
      />
    </main>
  );
}
