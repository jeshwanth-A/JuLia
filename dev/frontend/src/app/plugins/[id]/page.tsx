"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ComingSoon } from "@/components/common/ComingSoon";
import { AppHeader } from "@/components/layout/AppHeader";
import { PluginInstaller } from "@/components/plugins/PluginInstaller";
import { SettingsRenderer } from "@/components/settings/SettingsRenderer";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";
import {
  disablePlugin,
  enablePlugin,
  getCurrentUser,
  getPlugin,
  getSettings,
  installPlugin,
  rollbackPlugin,
  uninstallPlugin,
  updateSettings,
  type AuthUser,
  type PluginRecord,
  type PluginSettingsSchemaGroup,
  type SettingSchemaItem,
  type SettingsPayload,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { buildPathPatch, getErrorMessage, loadCachedSettings } from "@/lib/utils";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function mergePatch(base: unknown, patch: Record<string, unknown>): SettingsPayload {
  const source = isRecord(base) ? base : {};
  const merged: Record<string, unknown> = { ...source };
  for (const [key, value] of Object.entries(patch)) {
    if (isRecord(value) && isRecord(merged[key])) {
      merged[key] = mergePatch(merged[key], value);
    } else if (isRecord(value)) {
      merged[key] = mergePatch({}, value);
    } else {
      merged[key] = value;
    }
  }
  return merged;
}

function formatPrice(plugin: PluginRecord): string {
  const amount = Number(plugin.price_cents ?? 0);
  if (!Number.isFinite(amount) || amount <= 0) {
    return "Free";
  }
  const currency = String(plugin.currency ?? "usd").toUpperCase();
  return `${currency} ${(amount / 100).toFixed(2)}`;
}

function formatTimestamp(value: string | undefined): string {
  const token = String(value ?? "").trim();
  if (!token) {
    return "Not recorded";
  }
  const date = new Date(token);
  if (Number.isNaN(date.getTime())) {
    return token;
  }
  return date.toLocaleString();
}

function getPluginIconToken(plugin: PluginRecord): string {
  const icon = String(plugin.icon ?? "").trim();
  if (icon && icon.length <= 2) {
    return icon;
  }
  return plugin.name.trim().slice(0, 1).toUpperCase() || "P";
}

function isVerifiedPublisher(plugin: PluginRecord): boolean {
  const source = String(plugin.source ?? "").trim().toLowerCase();
  const author = String(plugin.author ?? "").trim().toLowerCase();
  const id = plugin.id.trim().toLowerCase();
  return (
    source.includes("official") ||
    source.includes("julia") ||
    author.includes("julia") ||
    id.startsWith("julia-") ||
    id.includes("official")
  );
}

function getPublisherName(plugin: PluginRecord): string {
  const author = String(plugin.author ?? "").trim();
  if (author) {
    return author;
  }
  return isVerifiedPublisher(plugin) ? "Forge" : "Independent creator";
}

const SETTINGS_CACHE_KEY = "julia-settings-cache-v1";
const SETTINGS_SAVE_DEBOUNCE_MS = 500;

type ActionType = "install" | "uninstall" | "enable" | "disable" | "rollback";
type DetailTab = "overview" | "release" | "settings";

export default function PluginDetailPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const params = useParams<{ id: string }>();
  const pluginId = Array.isArray(params?.id) ? params.id[0] : params?.id;

  const [activeTab, setActiveTab] = useState<DetailTab>("overview");
  const [plugin, setPlugin] = useState<PluginRecord | null>(null);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [settings, setSettings] = useState<SettingsPayload | null>(() =>
    loadCachedSettings<SettingsPayload>(SETTINGS_CACHE_KEY),
  );
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<ActionType | null>(null);
  const [savingPath, setSavingPath] = useState<string | null>(null);
  const [confirmUninstallOpen, setConfirmUninstallOpen] = useState(false);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingPatchRef = useRef<Record<string, unknown>>({});
  const lastSyncedSettingsRef = useRef<SettingsPayload | null>(null);

  useEffect(() => {
    if (!pluginId) {
      setIsLoading(false);
      setPlugin(null);
      return;
    }

    const controller = new AbortController();
    let mounted = true;

    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        const [pluginPayload, settingsPayload, userPayload] = await Promise.all([
          getPlugin(pluginId, controller.signal),
          getSettings(controller.signal),
          getCurrentUser(controller.signal).catch(() => null),
        ]);
        if (!mounted || controller.signal.aborted) {
          return;
        }
        setPlugin(pluginPayload);
        setSettings(settingsPayload);
        setCurrentUser(userPayload?.user ?? null);
        lastSyncedSettingsRef.current = settingsPayload;
      } catch (cause) {
        if (mounted && !controller.signal.aborted) {
          const message = getErrorMessage(cause, "Unexpected package detail error.");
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
  }, [pluginId]);

  useEffect(() => {
    if (typeof window === "undefined" || !settings) {
      return;
    }
    window.localStorage.setItem(SETTINGS_CACHE_KEY, JSON.stringify(settings));
  }, [settings]);

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
    },
    [],
  );

  const schemaGroups = useMemo<PluginSettingsSchemaGroup[]>(() => {
    if (!plugin?.settings?.namespace || !Array.isArray(plugin.settings.schema) || !plugin.settings.schema.length) {
      return [];
    }
    return [
      {
        plugin_id: plugin.id,
        plugin_name: plugin.name,
        plugin_type: plugin.type,
        namespace: plugin.settings.namespace,
        schema: plugin.settings.schema,
      },
    ];
  }, [plugin]);

  const flushPendingSave = useCallback(async () => {
    const patch = pendingPatchRef.current;
    if (!Object.keys(patch).length) {
      return;
    }
    pendingPatchRef.current = {};
    const previousSettings = lastSyncedSettingsRef.current;
    try {
      const updatedSettings = await updateSettings(patch);
      setSettings(updatedSettings);
      lastSyncedSettingsRef.current = updatedSettings;
      toast.success("Package settings saved.");
    } catch (cause) {
      if (previousSettings) {
        setSettings(previousSettings);
      }
      const message = getErrorMessage(cause, "Unexpected package detail error.");
      setError(message);
      toast.error(message);
    } finally {
      setSavingPath(null);
    }
  }, []);

  const handleSettingChange = useCallback(
    (path: string, _spec: SettingSchemaItem, value: unknown) => {
      const patch = buildPathPatch(path, value);
      if (!Object.keys(patch).length) {
        return;
      }
      setSettings((current) => mergePatch(current, patch));
      setSavingPath(path);
      setError(null);
      pendingPatchRef.current = mergePatch(pendingPatchRef.current, patch);
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
      saveTimerRef.current = setTimeout(() => {
        saveTimerRef.current = null;
        void flushPendingSave();
      }, SETTINGS_SAVE_DEBOUNCE_MS);
    },
    [flushPendingSave],
  );

  const runAction = useCallback(
    async (action: ActionType) => {
      if (!plugin) {
        return;
      }

      setBusyAction(action);
      setError(null);
      try {
        if (action === "install") {
          const updated = await installPlugin(plugin.id);
          setPlugin(updated);
          toast.success(`${plugin.name} installed.`);
        } else if (action === "uninstall") {
          await uninstallPlugin(plugin.id);
          setPlugin((current) =>
            current
              ? {
                  ...current,
                  installed: false,
                  enabled: false,
                  loaded: false,
                }
              : current,
          );
          setActiveTab("overview");
          toast.success(`${plugin.name} uninstalled.`);
        } else if (action === "enable") {
          const updated = await enablePlugin(plugin.id);
          setPlugin(updated);
          toast.success(`${plugin.name} enabled.`);
        } else if (action === "disable") {
          const updated = await disablePlugin(plugin.id);
          setPlugin(updated);
          toast.success(`${plugin.name} disabled.`);
        } else {
          const updated = await rollbackPlugin(plugin.id);
          setPlugin(updated);
          toast.success(`${plugin.name} rolled back.`);
        }

        const updatedSettings = await getSettings();
        setSettings(updatedSettings);
        lastSyncedSettingsRef.current = updatedSettings;
      } catch (cause) {
        const message = getErrorMessage(cause, "Unexpected package detail error.");
        setError(message);
        toast.error(message);
      } finally {
        setBusyAction(null);
      }
    },
    [plugin],
  );

  const publisherName = plugin ? getPublisherName(plugin) : "";
  const compatibilityEntries = useMemo(
    () => Object.entries(plugin?.compatibility ?? {}),
    [plugin?.compatibility],
  );
  const capabilitySummary = useMemo(() => {
    if (!plugin) {
      return [];
    }
    return [
      {
        label: "Status",
        value: plugin.installed ? (plugin.enabled ? "Installed & active" : "Installed") : "Not installed",
        note: plugin.loaded ? "Loaded into runtime" : "Awaiting runtime load",
      },
      {
        label: "Price",
        value: formatPrice(plugin),
        note: plugin.download_url ? "Delivery URL recorded" : "Registry delivery",
      },
      {
        label: "Settings",
        value: schemaGroups.length ? `${schemaGroups[0].schema.length} controls` : "No custom controls",
        note: plugin.settings?.namespace ? `Namespace ${plugin.settings.namespace}` : "Manifest only",
      },
      {
        label: "Release",
        value: plugin.version || "Version not set",
        note: formatTimestamp(plugin.uploaded_at),
      },
    ];
  }, [plugin, schemaGroups]);

  const showSettingsTab = schemaGroups.length > 0 && Boolean(plugin?.installed);

  if (!isLoading && currentUser && !currentUser.is_admin) {
    return <ComingSoon />;
  }

  return (
    <main className="route-shell app-bg">
      <AppHeader
        title="Package Profile"
        subtitle={plugin ? `${plugin.name} configuration, release metadata, and install controls.` : pluginId ?? "Unknown package"}
        backLink={{ href: "/plugins", label: "Marketplace" }}
      />

      <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
        {error ? <p className="route-error">{error}</p> : null}

        {isLoading ? (
          <section className="route-skeleton-grid" aria-busy="true" aria-live="polite">
            {Array.from({ length: 4 }).map((_, index) => (
              <article className="route-card route-stack route-skeleton--card" key={`plugin-detail-skeleton-${index}`}>
                <div className="route-skeleton route-skeleton--title" />
                <div className="route-skeleton route-skeleton--text" />
                <div className="route-skeleton route-skeleton--button" />
              </article>
            ))}
          </section>
        ) : !plugin ? (
          <section className="route-card route-stack">
            <h2 className="route-card-title">Package unavailable</h2>
            <p className="route-copy">The requested package could not be found in the marketplace or local library.</p>
            <div className="route-inline">
              <Link className="route-btn route-btn--primary route-btn--small" href="/plugins">
                Return to marketplace
              </Link>
            </div>
          </section>
        ) : (
          <>
            <section className="route-card route-stack">
              <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 20 }}>
                <div className="route-inline" style={{ alignItems: "flex-start", gap: 18, flex: 1 }}>
                  <div
                    aria-hidden
                    className="app-border"
                    style={{
                      width: 88,
                      height: 88,
                      borderRadius: 0,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      background: "color-mix(in srgb, var(--app-accent) 10%, var(--app-surface) 90%)",
                      fontSize: "2rem",
                      fontWeight: 700,
                    }}
                  >
                    {getPluginIconToken(plugin)}
                  </div>

                  <div className="route-stack" style={{ gap: 8, flex: 1 }}>
                    <div className="route-inline" style={{ gap: 8 }}>
                      <span className="route-chip">{plugin.type}</span>
                      <span className="route-chip">{plugin.version || "v1"}</span>
                      {isVerifiedPublisher(plugin) ? <span className="route-chip">Verified</span> : null}
                      {plugin.installed ? <span className="route-chip">{plugin.enabled ? "Active" : "Installed"}</span> : null}
                    </div>
                    <h2 className="route-title" style={{ fontSize: "2.1rem" }}>{plugin.name}</h2>
                    <p className="route-copy" style={{ margin: 0, maxWidth: "70ch" }}>{plugin.description}</p>
                    <div className="route-inline" style={{ gap: 8 }}>
                      <span className="route-chip">By {publisherName}</span>
                      <span className="route-chip">Price {formatPrice(plugin)}</span>
                      <span className="route-chip">Published {formatTimestamp(plugin.uploaded_at)}</span>
                    </div>
                  </div>
                </div>

                <div className="route-stack" style={{ minWidth: 240, gap: 10 }}>
                  <PluginInstaller
                    onInstall={() => void runAction("install")}
                    onUninstall={() => setConfirmUninstallOpen(true)}
                    pending={busyAction === "install" || busyAction === "uninstall"}
                    plugin={plugin}
                  />
                  <div className="route-inline">
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={Boolean(busyAction || !plugin.installed || plugin.enabled)}
                      onClick={() => void runAction("enable")}
                      type="button"
                    >
                      {busyAction === "enable" ? "Enabling..." : "Enable"}
                    </button>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={Boolean(busyAction || !plugin.installed || !plugin.enabled)}
                      onClick={() => void runAction("disable")}
                      type="button"
                    >
                      {busyAction === "disable" ? "Disabling..." : "Disable"}
                    </button>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      disabled={Boolean(busyAction || !plugin.installed)}
                      onClick={() => void runAction("rollback")}
                      type="button"
                    >
                      {busyAction === "rollback" ? "Rolling back..." : "Rollback"}
                    </button>
                  </div>
                  <div className="route-inline">
                    {plugin.download_url ? (
                      <a
                        className="route-btn route-btn--secondary route-btn--small"
                        href={plugin.download_url}
                        rel="noopener noreferrer"
                        target="_blank"
                      >
                        Open delivery
                      </a>
                    ) : null}
                    <a
                      className="route-link"
                      href={`mailto:support@julia.com?subject=Package%20support%20for%20${encodeURIComponent(plugin.name)}`}
                    >
                      Contact support
                    </a>
                  </div>
                </div>
              </div>
            </section>

            <section className="route-grid-3">
              {capabilitySummary.map((item) => (
                <article className="route-card route-stack" key={item.label}>
                  <span className="route-label">{item.label}</span>
                  <h3 className="route-card-title" style={{ marginBottom: 0 }}>{item.value}</h3>
                  <p className="route-empty">{item.note}</p>
                </article>
              ))}
            </section>

            <section className="route-card route-stack" style={{ padding: 0, overflow: "hidden" }}>
              <div
                className="route-inline"
                role="tablist"
                style={{ gap: 0, borderBottom: "1px solid var(--app-border-subtle)", padding: "0 18px" }}
              >
                {[
                  { id: "overview", label: "Overview" },
                  { id: "release", label: "Release" },
                  ...(showSettingsTab ? [{ id: "settings", label: "Settings" }] : []),
                ].map((tab) => {
                  const selected = activeTab === tab.id;
                  return (
                    <button
                      aria-selected={selected}
                      className="route-link"
                      key={tab.id}
                      onClick={() => setActiveTab(tab.id as DetailTab)}
                      role="tab"
                      style={{
                        border: "none",
                        borderBottom: selected ? "2px solid var(--app-accent)" : "2px solid transparent",
                        borderRadius: 0,
                        background: "transparent",
                        color: selected ? "var(--app-accent)" : "var(--app-text-muted)",
                        cursor: "pointer",
                        fontWeight: 700,
                        padding: "14px 16px 12px",
                      }}
                      type="button"
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              <div style={{ padding: 22 }}>
                {activeTab === "overview" ? (
                  <div className="route-grid-2">
                    <article className="route-card route-stack">
                      <span className="route-label">What ships</span>
                      <h3 className="route-card-title" style={{ marginBottom: 0 }}>Package scope</h3>
                      <p className="route-copy">{plugin.description}</p>
                      <div className="route-inline">
                        <span className="route-chip">ID {plugin.id}</span>
                        <span className="route-chip">Type {plugin.type}</span>
                        {plugin.entry ? <span className="route-chip">Entry {plugin.entry}</span> : null}
                      </div>
                    </article>

                    <article className="route-card route-stack">
                      <span className="route-label">Publisher</span>
                      <h3 className="route-card-title" style={{ marginBottom: 0 }}>{publisherName}</h3>
                      <p className="route-copy">
                        {isVerifiedPublisher(plugin)
                          ? "This package appears to come from an official or trusted Forge source."
                          : "This package comes from an independent creator. Review source metadata before enabling it broadly."}
                      </p>
                      <div className="route-inline">
                        <span className="route-chip">{plugin.author || "No author metadata"}</span>
                        <span className="route-chip">{plugin.source || "Local registry"}</span>
                      </div>
                    </article>

                    <article className="route-card route-stack">
                      <span className="route-label">Requirements</span>
                      <h3 className="route-card-title" style={{ marginBottom: 0 }}>Runtime dependencies</h3>
                      <p className="route-copy">
                        {plugin.requires?.length || plugin.python_requires?.length
                          ? "Review the dependency footprint before enabling this package across shared projects."
                          : "No extra dependency metadata was declared for this package."}
                      </p>
                      <div className="route-inline">
                        {(plugin.requires ?? []).map((item) => (
                          <span className="route-chip" key={`requires-${item}`}>{item}</span>
                        ))}
                        {(plugin.python_requires ?? []).map((item) => (
                          <span className="route-chip" key={`python-${item}`}>py:{item}</span>
                        ))}
                        {!plugin.requires?.length && !plugin.python_requires?.length ? (
                          <span className="route-chip">No declared requirements</span>
                        ) : null}
                      </div>
                    </article>

                    <article className="route-card route-stack">
                      <span className="route-label">Compatibility</span>
                      <h3 className="route-card-title" style={{ marginBottom: 0 }}>Manifest notes</h3>
                      <div className="route-stack" style={{ gap: 8 }}>
                        {compatibilityEntries.length ? (
                          compatibilityEntries.map(([key, value]) => (
                            <div className="route-inline" key={key} style={{ justifyContent: "space-between", gap: 12 }}>
                              <span className="route-empty">{key}</span>
                              <span className="route-chip">{String(value)}</span>
                            </div>
                          ))
                        ) : (
                          <p className="route-empty">No compatibility constraints were provided in the manifest.</p>
                        )}
                      </div>
                    </article>
                  </div>
                ) : null}

                {activeTab === "release" ? (
                  <div className="route-grid-2">
                    <article className="route-card route-stack">
                      <span className="route-label">Release ledger</span>
                      <h3 className="route-card-title" style={{ marginBottom: 0 }}>{plugin.version || "Version not set"}</h3>
                      <div className="route-stack" style={{ gap: 8 }}>
                        <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
                          <span className="route-empty">Published</span>
                          <span className="route-chip">{formatTimestamp(plugin.uploaded_at)}</span>
                        </div>
                        <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
                          <span className="route-empty">Delivery</span>
                          <span className="route-chip">{plugin.download_url ? "Remote URL" : "Registry managed"}</span>
                        </div>
                        <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
                          <span className="route-empty">Removable</span>
                          <span className="route-chip">{plugin.removable === false ? "Pinned" : "Yes"}</span>
                        </div>
                        <div className="route-inline" style={{ justifyContent: "space-between", gap: 12 }}>
                          <span className="route-empty">Signature</span>
                          <span className="route-chip">
                            {plugin.signature_sha256 ? `${plugin.signature_sha256.slice(0, 10)}...` : "Not recorded"}
                          </span>
                        </div>
                      </div>
                    </article>

                    <article className="route-card route-stack">
                      <span className="route-label">Operational notes</span>
                      <h3 className="route-card-title" style={{ marginBottom: 0 }}>Install posture</h3>
                      <p className="route-copy">
                        This page only reports metadata available from the package manifest and the marketplace registry. Use installed settings and project-level package stacks for runtime behavior.
                      </p>
                      <div className="route-inline">
                        <span className="route-chip">{plugin.installed ? "Installed on this account" : "Not installed yet"}</span>
                        <span className="route-chip">{plugin.auto_install ? "Auto install" : "Manual install"}</span>
                        <span className="route-chip">{plugin.loaded ? "Runtime loaded" : "Registry only"}</span>
                      </div>
                    </article>
                  </div>
                ) : null}

                {activeTab === "settings" ? (
                  <div className="route-stack">
                    <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                      <div className="route-stack" style={{ gap: 4 }}>
                        <h3 className="route-card-title" style={{ marginBottom: 0 }}>Live package controls</h3>
                        <p className="route-empty">
                          Changes save into account settings and apply to this package namespace.
                        </p>
                      </div>
                      <span className="route-chip">
                        {savingPath ? `Saving ${savingPath}` : plugin.enabled ? "Package active" : "Package idle"}
                      </span>
                    </div>

                    <SettingsRenderer
                      disabled={Boolean(busyAction)}
                      onChange={handleSettingChange}
                      savingPath={savingPath}
                      schemaGroups={schemaGroups}
                      settings={settings}
                    />
                  </div>
                ) : null}
              </div>
            </section>
          </>
        )}
      </section>

      <ConfirmDialog
        cancelLabel="Keep package"
        confirmLabel="Uninstall package"
        description="This removes the package from the account library and disables its runtime capabilities."
        isPending={busyAction === "uninstall"}
        onCancel={() => setConfirmUninstallOpen(false)}
        onConfirm={() => {
          setConfirmUninstallOpen(false);
          void runAction("uninstall");
        }}
        open={confirmUninstallOpen}
        title="Uninstall this package?"
        tone="danger"
      />
    </main>
  );
}
