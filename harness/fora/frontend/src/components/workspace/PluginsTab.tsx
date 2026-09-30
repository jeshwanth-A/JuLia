"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  disablePlugin,
  enablePlugin,
  getSettings,
  getSettingsSchema,
  listPlugins,
  updateSettings,
  type PluginRecord,
  type PluginSettingsSchemaGroup,
  type SettingsPayload,
} from "@/lib/api";
import { SettingsRenderer } from "@/components/settings/SettingsRenderer";
import { getErrorMessage } from "@/lib/utils";

const DEFAULT_PLUGIN_IDS = ["github", "figma", "sentry"];

function describePlugin(plugin: PluginRecord | undefined, fallbackId: string): string {
  if (plugin?.description) {
    return plugin.description;
  }
  if (fallbackId === "github") {
    return "GitHub repositories, issues, pull requests and code search via personal access token.";
  }
  if (fallbackId === "figma") {
    return "Live canvas via Fora Bridge, plus cloud comments. PAT in this panel is used automatically — the agent should not ask you to paste a token or file URL in chat.";
  }
  if (fallbackId === "sentry") {
    return "Sentry error tracking, issues, crash events, and stack traces via Sentry Auth Token.";
  }
  return "Plugin tools.";
}

export function PluginsTab() {
  const [plugins, setPlugins] = useState<PluginRecord[]>([]);
  const [schemaGroups, setSchemaGroups] = useState<PluginSettingsSchemaGroup[]>([]);
  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingPluginIds, setPendingPluginIds] = useState<Set<string>>(new Set());
  const [savingPath, setSavingPath] = useState<string | null>(null);
  const [lastActionStatus, setLastActionStatus] = useState<string | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [pluginPayload, schemaPayload, settingsPayload] = await Promise.all([
        listPlugins(signal),
        getSettingsSchema(signal),
        getSettings(signal),
      ]);
      if (signal?.aborted) return;
      setPlugins(pluginPayload.plugins ?? []);
      setSchemaGroups(
        (schemaPayload.schema ?? []).filter(
          (group) =>
            Boolean(group.plugin_id) &&
            !group.plugin_id.startsWith("base-") &&
            !group.plugin_id.startsWith("preset-"),
        ),
      );
      setSettings(settingsPayload);
      setError(null);
    } catch (cause) {
      if (signal?.aborted) return;
      setPlugins([]);
      setSchemaGroups([]);
      setSettings(null);
      setError(cause instanceof Error ? cause.message : "Failed to load plugins.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const visibleGroups = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    const byId = new Map(plugins.map((plugin) => [plugin.id, plugin]));
    const schemaById = new Map(schemaGroups.map((group) => [group.plugin_id, group]));

    const allIds = Array.from(
      new Set([
        ...DEFAULT_PLUGIN_IDS,
        ...Array.from(schemaById.keys()).filter((id) => !id.startsWith("base-") && !id.startsWith("preset-")),
        ...plugins
          .filter((p) => !p.id.startsWith("base-") && !p.id.startsWith("preset-") && p.type !== "preset")
          .map((p) => p.id),
      ]),
    );

    const groups = allIds.map((id) => {
      const plugin = byId.get(id);
      const schema = schemaById.get(id);
      const name =
        plugin?.name ??
        (id === "github" ? "GitHub" : id === "figma" ? "Figma" : id === "sentry" ? "Sentry" : id);
      return {
        id,
        plugin,
        name,
        description: describePlugin(plugin, id),
        enabled: plugin?.enabled ?? false,
        loaded: plugin?.loaded ?? false,
        version: plugin?.version ?? "",
        schema,
      };
    });
    if (!term) return groups;
    return groups.filter((entry) =>
      [entry.id, entry.name, entry.description].join(" ").toLowerCase().includes(term),
    );
  }, [plugins, schemaGroups, searchTerm]);

  const markPending = useCallback((pluginId: string, pending: boolean) => {
    setPendingPluginIds((current) => {
      const next = new Set(current);
      if (pending) next.add(pluginId);
      else next.delete(pluginId);
      return next;
    });
  }, []);

  const handleToggle = useCallback(async (pluginId: string, enabled: boolean) => {
    markPending(pluginId, true);
    try {
      const updated = enabled ? await disablePlugin(pluginId) : await enablePlugin(pluginId);
      setPlugins((current) => current.map((item) => (item.id === pluginId ? updated : item)));
      setLastActionStatus(`${updated.name || updated.id} ${updated.enabled ? "enabled" : "disabled"}.`);
      setError(null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Failed to update plugin.";
      setError(message);
      setLastActionStatus(message);
    } finally {
      markPending(pluginId, false);
    }
  }, [markPending]);

  const handleSettingChange = useCallback(async (path: string, value: unknown) => {
    setSavingPath(path);
    try {
      const parts = path.split(".").filter(Boolean);
      const patch: Record<string, unknown> = {};
      let cursor = patch;
      parts.forEach((part, index) => {
        if (index === parts.length - 1) cursor[part] = value;
        else cursor = (cursor[part] as Record<string, unknown>) ??= {};
      });
      const next = await updateSettings(patch);
      setSettings(next);
      setError(null);
    } catch (cause) {
      setError(getErrorMessage(cause, "Failed to save setting."));
    } finally {
      setSavingPath(null);
    }
  }, []);

  return (
    <section className="files-panel context-pane--tools flex h-full w-full flex-col overflow-hidden">
      <div className="files-panel__header flex flex-col gap-3 border-b border-[var(--app-border)] p-3">
        <input
          aria-label="Search plugins"
          className="files-panel__search-input w-full rounded-lg border border-[var(--app-border)] px-3 py-2 text-[13px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
          onChange={(event) => setSearchTerm(event.target.value)}
          placeholder="Search plugins..."
          type="search"
          value={searchTerm}
        />
        {lastActionStatus ? (
          <span className="route-chip" role="status" aria-live="polite">{lastActionStatus}</span>
        ) : null}
      </div>

      <div className="flex-1 overflow-auto p-3">
        {error ? (
          <p className="route-error" role="alert">{error}</p>
        ) : loading ? (
          <p className="route-empty">Loading plugins…</p>
        ) : visibleGroups.length === 0 ? (
          <p className="route-empty">
            {searchTerm.trim() ? "No plugins match your search." : "No plugins installed yet. Add one to extend Fora with new tools."}
          </p>
        ) : (
          <div className="route-stack" style={{ gap: 14 }}>
            {visibleGroups.map((entry) => {
              const pending = pendingPluginIds.has(entry.id);
              return (
                <section className="route-stack context-tool-scope-section" style={{ gap: 8 }} key={entry.id}>
                  <div className="context-tool-collection-header route-inline">
                    <div className="context-tool-collection-header__copy route-stack" style={{ gap: 4 }}>
                      <h3 className="route-card-title">{entry.name}</h3>
                      <p className="route-empty">{entry.description}</p>
                    </div>
                    <div className="route-inline context-tool-collection-header__count" style={{ gap: 6, justifyContent: "flex-end", flexWrap: "wrap" }}>
                      {entry.version ? <span className="route-chip tabular-nums">{entry.version}</span> : null}
                      <span className="route-chip">{entry.enabled ? "Enabled" : "Disabled"}</span>
                      <span className="route-chip">{entry.loaded ? "Loaded" : "Unloaded"}</span>
                      <button
                        aria-label={entry.enabled ? `Disable ${entry.id}` : `Enable ${entry.id}`}
                        className={`settings-toggle${entry.enabled ? " settings-toggle--on" : ""} disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]`}
                        title={entry.enabled ? `Disable ${entry.name}` : `Enable ${entry.name}`}
                        disabled={pending || !entry.plugin}
                        onClick={() => { void handleToggle(entry.id, entry.enabled); }}
                        type="button"
                      >
                        <span className="settings-toggle__thumb" />
                      </button>
                    </div>
                  </div>
                  {entry.schema ? (
                    <SettingsRenderer
                      disabled={pending}
                      onChange={(path, _spec, value) => { void handleSettingChange(path, value); }}
                      savingPath={savingPath}
                      schemaGroups={[entry.schema]}
                      settings={settings}
                    />
                  ) : (
                    <p className="route-empty">No options for this plugin yet.</p>
                  )}
                </section>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
