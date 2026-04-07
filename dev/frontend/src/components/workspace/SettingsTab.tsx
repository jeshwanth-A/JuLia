"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/hooks/useAuth";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { toast } from "@/lib/toast";
import {
  getSettings,
  getSettingsSchema,
  updateSettings,
  type PluginSettingsSchemaGroup,
  type SettingsPayload,
  type UserProfile,
} from "@/lib/api";
import { useUserProfile } from "@/hooks/useUserProfile";
import {
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
} from "./WorkspaceEventContexts";
import {
  useOpenCodeContext,
  type OpenCodeProviderAuthMethod,
  type OpenCodeProviderDirectoryItem,
} from "@/hooks/OpenCodeProvider";
import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";
import { buildPathPatch, getErrorMessage } from "@/lib/utils";

type PermissionState = "allow" | "ask" | "deny";
type SaveState = "idle" | "saving" | "saved" | "error";
type McpType = "local" | "remote";

const SAVE_DEBOUNCE_MS = 500;
const PERMISSION_OPTIONS: PermissionState[] = ["allow", "ask", "deny"];
const CURATED_PERMISSION_TOOL_IDS = [
  "read_file",
  "list_files",
  "read_url",
  "install_package",
  "install_store_package",
  "delete_file",
  "generate_model",
  "export_model",
  "generate_image",
  "capture_viewport",
  "create_vision",
  "promote_to_vision",
  "delete_vision",
  "list_agents",
  "disable_agent",
  "delete_agent",
] as const;
const TOOL_LABELS: Record<string, string> = {
  read_file: "Read file",
  list_files: "List files",
  read_url: "Read URL",
  install_package: "Install package",
  install_store_package: "Install store package",
  delete_file: "Delete file",
  generate_model: "Generate model",
  export_model: "Export model",
  generate_image: "Generate image",
  capture_viewport: "Capture viewport",
  create_vision: "Create vision",
  promote_to_vision: "Promote to vision",
  delete_vision: "Delete vision",
  list_agents: "List agents",
  disable_agent: "Disable agent",
  delete_agent: "Delete agent",
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getAtPath(source: unknown, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  let current: unknown = source;
  for (const part of parts) {
    if (!isRecord(current)) {
      return undefined;
    }
    current = current[part];
  }
  return current;
}

function publishSettingsChanged(settings: SettingsPayload): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<SettingsChangedDetail>(SETTINGS_CHANGED_EVENT, {
      detail: { settings },
    }),
  );
}

function mergePatch(base: unknown, patch: Record<string, unknown>): SettingsPayload {
  const source = isRecord(base) ? base : {};
  const merged: Record<string, unknown> = { ...source };
  for (const [key, value] of Object.entries(patch)) {
    if (isRecord(value) && isRecord(merged[key])) {
      merged[key] = mergePatch(merged[key], value);
      continue;
    }
    if (isRecord(value)) {
      merged[key] = mergePatch({}, value);
      continue;
    }
    merged[key] = value;
  }
  return merged;
}

function toMcpServerEntries(value: unknown): Array<[string, Record<string, unknown>]> {
  if (!isRecord(value)) {
    return [];
  }
  return Object.entries(value)
    .filter((entry): entry is [string, Record<string, unknown>] => isRecord(entry[1]))
    .sort((a, b) => a[0].localeCompare(b[0]));
}

function getSchemaChoices(
  schemaGroups: PluginSettingsSchemaGroup[],
  pluginId: string,
  key: string,
): string[] {
  const section = schemaGroups.find((group) => group.plugin_id === pluginId);
  if (!section) {
    return [];
  }
  const item = section.schema.find((candidate) => candidate.key === key);
  if (!item || !Array.isArray(item.choices)) {
    return [];
  }
  return item.choices.map((choice) => String(choice).trim()).filter(Boolean);
}

function resolvePermission(value: unknown): PermissionState {
  const token = String(value ?? "").trim().toLowerCase();
  if (token === "allow" || token === "ask" || token === "deny") {
    return token;
  }
  return "ask";
}

function formatToolLabel(toolId: string): string {
  return (
    TOOL_LABELS[toolId] ??
    toolId
      .split("_")
      .filter(Boolean)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ")
  );
}

function AgentPersonalizationPanel() {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const {
    profile,
    loading: profileLoading,
    error: profileError,
    updateProfile,
  } = useUserProfile();
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
    },
    [],
  );

  const handleProfileUpdate = useCallback(
    async (section: keyof UserProfile, field: string, value: unknown) => {
      if (!profile) {
        return;
      }
      const currentSection = isRecord(profile[section]) ? (profile[section] as Record<string, unknown>) : {};
      setSaveError(null);
      setSaveState("saving");
      try {
        await updateProfile({ [section]: { ...currentSection, [field]: value } } as Partial<UserProfile>);
        setSaveState("saved");
        if (saveTimerRef.current) {
          clearTimeout(saveTimerRef.current);
        }
        saveTimerRef.current = setTimeout(() => {
          saveTimerRef.current = null;
          setSaveState("idle");
        }, 1500);
      } catch (cause) {
        setSaveError(getErrorMessage(cause, "Failed to update personalization."));
        setSaveState("error");
      }
    },
    [profile, updateProfile],
  );

  if (authLoading) {
    return (
      <details className="settings-panel">
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Personalization</h3>
            <p className="settings-panel__meta">Loading collaboration controls.</p>
          </div>
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          <p className="route-empty">Loading account state...</p>
        </div>
      </details>
    );
  }

  if (!isAuthenticated || !user) {
    return (
      <details className="settings-panel">
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Personalization</h3>
            <p className="settings-panel__meta">Sign in to tune how Forge plans, asks, validates, and explains.</p>
          </div>
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          <div className="route-inline" style={{ gap: 8, flexWrap: "wrap" }}>
            <Link className="route-btn route-btn--primary route-btn--small" href="/login?next=/workspace">
              Log in
            </Link>
            <Link className="route-btn route-btn--secondary route-btn--small" href="/signup">
              Create account
            </Link>
          </div>
        </div>
      </details>
    );
  }

  return (
    <details className="settings-panel" open>
      <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
        <div className="settings-panel__header-content">
          <h3 className="settings-panel__title">Personalization</h3>
          <p className="settings-panel__meta">High-signal collaboration defaults for workspace chat.</p>
        </div>
        {saveState === "idle" ? null : (
          <span className={`settings-save-indicator settings-save-indicator--${saveState}`} role="status" aria-live="polite">
            {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Save failed"}
          </span>
        )}
      </summary>
      <div className="settings-panel__content settings-panel__content--expanded">
        {profileError ? <p className="route-error">{profileError.message}</p> : null}
        {saveError ? <p className="route-error">{saveError}</p> : null}
        {profileLoading || !profile ? (
          <p className="route-empty">Loading personalization controls...</p>
        ) : (
          <div className="route-stack">
            <div className="route-grid-2">
              <label className="route-field">
                <span className="route-label">Autonomy level</span>
                <select className="route-select" onChange={(event) => void handleProfileUpdate("autonomy", "level", event.target.value)} value={profile.autonomy?.level || "medium"}>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </label>
              <label className="route-field">
                <span className="route-label">Clarification frequency</span>
                <select className="route-select" onChange={(event) => void handleProfileUpdate("clarification", "frequency", event.target.value)} value={profile.clarification?.frequency || "medium"}>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </label>
              <label className="route-field">
                <span className="route-label">Response length</span>
                <select className="route-select" onChange={(event) => void handleProfileUpdate("communication", "response_length", event.target.value)} value={profile.communication?.response_length || "balanced"}>
                  <option value="concise">Concise</option>
                  <option value="balanced">Balanced</option>
                  <option value="verbose">Verbose</option>
                </select>
              </label>
              <label className="route-field">
                <span className="route-label">Validation mode</span>
                <select className="route-select" onChange={(event) => void handleProfileUpdate("validation", "mode", event.target.value)} value={profile.validation?.mode || "propose"}>
                  <option value="auto">Auto-run</option>
                  <option value="propose">Propose</option>
                  <option value="skip">Skip</option>
                </select>
              </label>
            </div>

            <div className="route-stack" style={{ gap: 10 }}>
              <label className="route-inline" style={{ alignItems: "center", gap: 8 }}>
                <input checked={profile.autonomy?.ask_before_irreversible ?? true} className="route-checkbox" onChange={(event) => void handleProfileUpdate("autonomy", "ask_before_irreversible", event.target.checked)} type="checkbox" />
                <span className="route-label" style={{ margin: 0 }}>Ask before irreversible actions</span>
              </label>
              <label className="route-inline" style={{ alignItems: "center", gap: 8 }}>
                <input checked={profile.clarification?.prefer_infer_over_ask ?? false} className="route-checkbox" onChange={(event) => void handleProfileUpdate("clarification", "prefer_infer_over_ask", event.target.checked)} type="checkbox" />
                <span className="route-label" style={{ margin: 0 }}>Prefer inferring over asking</span>
              </label>
              <label className="route-inline" style={{ alignItems: "center", gap: 8 }}>
                <input checked={profile.explanation?.show_tool_usage ?? false} className="route-checkbox" onChange={(event) => void handleProfileUpdate("explanation", "show_tool_usage", event.target.checked)} type="checkbox" />
                <span className="route-label" style={{ margin: 0 }}>Show tool usage</span>
              </label>
            </div>

          </div>
        )}
      </div>
    </details>
  );
}

export function SettingsTab() {
  const {
    state: openCodeState,
    listAvailableProviders,
    listProviderAuthMethods,
    connectProviderApiKey,
    disconnectProvider,
    deleteProviderCredentials,
  } = useOpenCodeContext();

  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [schemaGroups, setSchemaGroups] = useState<PluginSettingsSchemaGroup[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");

  const [openCodeProviders, setOpenCodeProviders] = useState<OpenCodeProviderDirectoryItem[]>([]);
  const [openCodeConnectedIDs, setOpenCodeConnectedIDs] = useState<string[]>([]);
  const [openCodeAuthMethods, setOpenCodeAuthMethods] = useState<Record<string, OpenCodeProviderAuthMethod[]>>({});
  const [openCodeLoading, setOpenCodeLoading] = useState(false);
  const [openCodeError, setOpenCodeError] = useState<string | null>(null);
  const [selectedOpenCodeProviderID, setSelectedOpenCodeProviderID] = useState("");
  const [selectedOpenCodeMethodIndex, setSelectedOpenCodeMethodIndex] = useState(0);
  const [openCodeApiKey, setOpenCodeApiKey] = useState("");
  const [openCodeBusyProviderID, setOpenCodeBusyProviderID] = useState<string | null>(null);
  const [pendingDeleteProvider, setPendingDeleteProvider] = useState<OpenCodeProviderDirectoryItem | null>(null);

  const [newMcpName, setNewMcpName] = useState("");
  const [newMcpType, setNewMcpType] = useState<McpType>("local");
  const [newMcpCommand, setNewMcpCommand] = useState("npx @modelcontextprotocol/server-filesystem .");
  const [newMcpUrl, setNewMcpUrl] = useState("");

  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const saveStateTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingPatchRef = useRef<Record<string, unknown>>({});

  const permissionToolIds = useMemo(() => {
    const available = new Set<string>();
    for (const item of getSchemaChoices(schemaGroups, "base-tools", "enabled_tools")) {
      if (item !== "all") {
        available.add(item);
      }
    }

    const ids = new Set<string>();
    for (const toolId of CURATED_PERMISSION_TOOL_IDS) {
      if (available.has(toolId)) {
        ids.add(toolId);
      }
    }

    const permissions = getAtPath(settings, "plugin.tools.permissions");
    if (isRecord(permissions)) {
      for (const key of Object.keys(permissions)) {
        if (key !== "*") {
          ids.add(key);
        }
      }
    }
    return Array.from(ids).sort((a, b) => formatToolLabel(a).localeCompare(formatToolLabel(b)));
  }, [schemaGroups, settings]);

  const mcpEntries = useMemo(
    () => toMcpServerEntries(getAtPath(settings, "plugin.tools.mcp_servers")),
    [settings],
  );

  const selectedOpenCodeMethods = useMemo(() => {
    if (!selectedOpenCodeProviderID) {
      return [] as OpenCodeProviderAuthMethod[];
    }
    return openCodeAuthMethods[selectedOpenCodeProviderID] ?? [{ type: "api", label: "API key" }];
  }, [openCodeAuthMethods, selectedOpenCodeProviderID]);

  const connectedOpenCodeProviders = useMemo(
    () => openCodeProviders.filter((provider) => openCodeConnectedIDs.includes(provider.id)),
    [openCodeConnectedIDs, openCodeProviders],
  );

  const applyPatch = useCallback((patch: Record<string, unknown>) => {
    if (!Object.keys(patch).length) {
      return;
    }
    setSettings((current) => mergePatch(current, patch));
    setError(null);
    setSaveState("saving");
    pendingPatchRef.current = mergePatch(pendingPatchRef.current, patch);

    if (saveStateTimerRef.current) {
      clearTimeout(saveStateTimerRef.current);
      saveStateTimerRef.current = null;
    }
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
    }
    saveTimerRef.current = setTimeout(async () => {
      saveTimerRef.current = null;
      const patchToSave = pendingPatchRef.current;
      pendingPatchRef.current = {};
      try {
        const next = await updateSettings(patchToSave);
        setSettings(next);
        publishSettingsChanged(next);
        setSaveState("saved");
        saveStateTimerRef.current = setTimeout(() => {
          saveStateTimerRef.current = null;
          setSaveState("idle");
        }, 1500);
      } catch (cause) {
        setError(getErrorMessage(cause, "Failed to save settings."));
        setSaveState("error");
      }
    }, SAVE_DEBOUNCE_MS);
  }, []);

  const updateValue = useCallback(
    (path: string, value: unknown) => {
      const patch = buildPathPatch(path, value);
      applyPatch(patch);
    },
    [applyPatch],
  );

  const permissionFor = useCallback(
    (toolId: string): PermissionState => {
      const exact = getAtPath(settings, `plugin.tools.permissions.${toolId}`);
      if (exact !== undefined) {
        return resolvePermission(exact);
      }
      return resolvePermission(getAtPath(settings, "plugin.tools.permissions.*"));
    },
    [settings],
  );

  const addMcpServer = useCallback(() => {
    const name = newMcpName.trim();
    if (!name) {
      setError("MCP server name is required.");
      return;
    }
    const current = getAtPath(settings, "plugin.tools.mcp_servers");
    const next = isRecord(current) ? { ...current } : {};
    if (newMcpType === "local") {
      const command = newMcpCommand
        .split(" ")
        .map((item) => item.trim())
        .filter(Boolean);
      if (!command.length) {
        setError("Local MCP command is required.");
        return;
      }
      next[name] = { type: "local", command, enabled: true };
    } else {
      const url = newMcpUrl.trim();
      if (!url) {
        setError("Remote MCP URL is required.");
        return;
      }
      next[name] = { type: "remote", url, enabled: true };
    }
    updateValue("plugin.tools.mcp_servers", next);
    setNewMcpName("");
    setError(null);
  }, [newMcpCommand, newMcpName, newMcpType, newMcpUrl, settings, updateValue]);

  const removeMcpServer = useCallback(
    (name: string) => {
      const current = getAtPath(settings, "plugin.tools.mcp_servers");
      if (!isRecord(current)) {
        return;
      }
      const next = { ...current };
      delete next[name];
      updateValue("plugin.tools.mcp_servers", next);
    },
    [settings, updateValue],
  );

  const refreshOpenCodeProviders = useCallback(async () => {
    if (!openCodeState.connected) {
      setOpenCodeProviders([]);
      setOpenCodeConnectedIDs([]);
      setOpenCodeAuthMethods({});
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSettingsOffline);
      return;
    }
    setOpenCodeLoading(true);
    setOpenCodeError(null);
    try {
      const [directory, methods] = await Promise.all([
        listAvailableProviders(),
        listProviderAuthMethods(),
      ]);
      setOpenCodeProviders(directory.all ?? []);
      setOpenCodeConnectedIDs(directory.connected ?? []);
      setOpenCodeAuthMethods(methods ?? {});
      if (!selectedOpenCodeProviderID && (directory.all?.length ?? 0) > 0) {
        setSelectedOpenCodeProviderID(directory.all[0].id);
      }
    } catch (cause) {
      setOpenCodeError(getErrorMessage(cause, JULIA_RUNTIME_COPY.providerSettingsLoadFailed));
    } finally {
      setOpenCodeLoading(false);
    }
  }, [
    listAvailableProviders,
    listProviderAuthMethods,
    openCodeState.connected,
    selectedOpenCodeProviderID,
  ]);

  const connectSelectedOpenCodeProvider = useCallback(async () => {
    const providerID = selectedOpenCodeProviderID.trim();
    if (!providerID) {
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSelectionRequired);
      return;
    }
    const method = selectedOpenCodeMethods[selectedOpenCodeMethodIndex] ?? selectedOpenCodeMethods[0];
    if (!method) {
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSettingsNoAuthMethod);
      return;
    }
    if (method.type !== "api") {
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSettingsChatOauthOnly);
      return;
    }
    if (!openCodeApiKey.trim()) {
      setOpenCodeError(JULIA_RUNTIME_COPY.providerApiKeyRequired);
      return;
    }
    setOpenCodeBusyProviderID(providerID);
    setOpenCodeError(null);
    try {
      await connectProviderApiKey(providerID, openCodeApiKey.trim());
      setOpenCodeApiKey("");
      toast.success(`Connected ${providerID} successfully.`);
      await refreshOpenCodeProviders();
    } catch (cause) {
      const message = getErrorMessage(cause, `Failed to connect ${providerID}.`);
      setOpenCodeError(message);
      toast.error(message);
    } finally {
      setOpenCodeBusyProviderID(null);
    }
  }, [
    connectProviderApiKey,
    openCodeApiKey,
    refreshOpenCodeProviders,
    selectedOpenCodeMethodIndex,
    selectedOpenCodeMethods,
    selectedOpenCodeProviderID,
  ]);

  const disconnectOpenCodeProvider = useCallback(
    async (providerID: string) => {
      const id = providerID.trim();
      if (!id) return;
      setOpenCodeBusyProviderID(id);
      setOpenCodeError(null);
      try {
        await disconnectProvider(id);
        await refreshOpenCodeProviders();
      } catch (cause) {
        setOpenCodeError(getErrorMessage(cause, `Failed to disconnect ${id}.`));
      } finally {
        setOpenCodeBusyProviderID(null);
      }
    },
    [disconnectProvider, refreshOpenCodeProviders],
  );

  const deleteOpenCodeProvider = useCallback(
    async (providerID: string) => {
      const id = providerID.trim();
      if (!id) return;
      setOpenCodeBusyProviderID(id);
      setOpenCodeError(null);
      try {
        await deleteProviderCredentials(id);
        await refreshOpenCodeProviders();
        setPendingDeleteProvider(null);
      } catch (cause) {
        setOpenCodeError(
          getErrorMessage(cause, JULIA_RUNTIME_COPY.providerSettingsDeleteFailed),
        );
      } finally {
        setOpenCodeBusyProviderID(null);
      }
    },
    [deleteProviderCredentials, refreshOpenCodeProviders],
  );

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    (async () => {
      setIsLoading(true);
      setError(null);
      try {
        const [schemaResponse, payload] = await Promise.all([
          getSettingsSchema(controller.signal),
          getSettings(controller.signal),
        ]);
        if (cancelled || controller.signal.aborted) {
          return;
        }
        setSchemaGroups(schemaResponse.schema ?? []);
        setSettings(payload);
        publishSettingsChanged(payload);
        setSaveState("idle");
      } catch (cause) {
        if (!cancelled && !controller.signal.aborted) {
          setError(getErrorMessage(cause, "Failed to load settings."));
        }
      } finally {
        if (!cancelled && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, []);

  useEffect(
    () => () => {
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
      }
      if (saveStateTimerRef.current) {
        clearTimeout(saveStateTimerRef.current);
      }
    },
    [],
  );

  useEffect(() => {
    void refreshOpenCodeProviders();
  }, [refreshOpenCodeProviders]);

  if (isLoading) {
    return (
      <section className="route-card">
        <p className="route-empty">Loading settings...</p>
      </section>
    );
  }

  return (
    <div className="route-stack">
      <AgentPersonalizationPanel />

      <details className="settings-panel">
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Compaction</h3>
            <p className="settings-panel__meta">Configure context window token management limits.</p>
          </div>
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          <div className="route-grid-2">
            <label className="route-field">
              <span className="route-label">Auto compaction</span>
              <select
                className="route-select"
                onChange={(event) => updateValue("plugin.tools.compaction.auto", event.target.value === "true")}
                value={String(Boolean(getAtPath(settings, "plugin.tools.compaction.auto")))}
              >
                <option value="true">enabled</option>
                <option value="false">disabled</option>
              </select>
            </label>
            <label className="route-field" style={{ gridColumn: "1 / -1" }}>
              <span className="route-label">Reserved tokens</span>
              <input
                className="route-input"
                min={0}
                onChange={(event) => updateValue("plugin.tools.compaction.reserved", Number(event.target.value || "0"))}
                type="number"
                value={String(Number(getAtPath(settings, "plugin.tools.compaction.reserved") ?? 2048))}
              />
            </label>
          </div>
        </div>
      </details>

      <details className="settings-panel" open>
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Provider &amp; Model Runtime</h3>
          </div>
          {saveState === "idle" ? null : (
            <span className={`settings-save-indicator settings-save-indicator--${saveState}`} role="status" aria-live="polite">
              {saveState === "saving" ? "Saving..." : saveState === "saved" ? "Saved" : "Save failed"}
            </span>
          )}
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          {error ? <p className="route-error">{error}</p> : null}
          <div className="route-stack">

                <div className="route-card" style={{ padding: 12 }}>
                  <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div className="ui-block-title">{JULIA_RUNTIME_COPY.providerSettingsTitle}</div>
                      <p className="route-empty" style={{ marginTop: 4 }}>
                        {JULIA_RUNTIME_COPY.providerSettingsDescription}
                      </p>
                    </div>
                    <div className="route-inline" style={{ gap: 8, alignItems: "center" }}>
                      <span
                        className="route-chip"
                        style={{
                          background: openCodeState.connected
                            ? "rgba(34, 197, 94, 0.1)"
                            : "rgba(239, 68, 68, 0.1)",
                          color: openCodeState.connected ? "#166534" : "#b91c1c",
                          borderColor: openCodeState.connected
                            ? "rgba(34, 197, 94, 0.24)"
                            : "rgba(239, 68, 68, 0.22)",
                        }}
                      >
                        {openCodeState.connected ? "Runtime Online" : "Runtime Offline"}
                      </span>
                      <button
                        className="route-btn route-btn--secondary route-btn--small"
                        onClick={() => {
                          void refreshOpenCodeProviders();
                        }}
                        type="button"
                      >
                        Refresh
                      </button>
                    </div>
                  </div>

                  {openCodeError && (
                    <div className="app-border" style={{ marginTop: 8, padding: "10px 12px", background: "rgba(239, 68, 68, 0.06)", borderColor: "rgba(239, 68, 68, 0.18)" }}>
                      <p className="route-error" style={{ margin: 0 }}>{openCodeError}</p>
                      {!openCodeState.connected && (
                        <p className="route-empty" style={{ margin: "6px 0 0", fontSize: "0.78rem" }}>
                          The Forge runtime engine is not reachable. Make sure it is running, then click Refresh.
                        </p>
                      )}
                    </div>
                  )}

                  <div className="route-grid-2" style={{ marginTop: 8 }}>
                    <label className="route-field">
                      <span className="route-label">Provider</span>
                      <select
                        className="route-select"
                        value={selectedOpenCodeProviderID}
                        onChange={(event) => {
                          setSelectedOpenCodeProviderID(event.target.value);
                          setSelectedOpenCodeMethodIndex(0);
                          setOpenCodeError(null);
                        }}
                      >
                        {openCodeProviders.length === 0 ? <option value="">No providers available</option> : null}
                        {openCodeProviders.map((provider) => (
                          <option key={provider.id} value={provider.id}>
                            {provider.name} ({provider.id})
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="route-field">
                      <span className="route-label">Auth method</span>
                      <select
                        className="route-select"
                        value={String(selectedOpenCodeMethodIndex)}
                        onChange={(event) => {
                          const next = Number(event.target.value);
                          setSelectedOpenCodeMethodIndex(Number.isFinite(next) ? next : 0);
                          setOpenCodeError(null);
                        }}
                      >
                        {selectedOpenCodeMethods.map((method, index) => (
                          <option key={`${method.type}-${index}`} value={String(index)}>
                            {method.label || method.type}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                      <span className="route-label">API key</span>
                      <input
                        className="route-input"
                        type="password"
                        placeholder="sk-..."
                        value={openCodeApiKey}
                        onChange={(event) => {
                          setOpenCodeApiKey(event.target.value);
                          setOpenCodeError(null);
                        }}
                        disabled={selectedOpenCodeMethods[selectedOpenCodeMethodIndex]?.type !== "api"}
                      />
                    </label>
                  </div>

                  <div className="route-inline" style={{ justifyContent: "flex-end", marginTop: 8 }}>
                    <button
                      className="route-btn route-btn--secondary route-btn--small"
                      onClick={() => {
                        void connectSelectedOpenCodeProvider();
                      }}
                      disabled={
                        !selectedOpenCodeProviderID ||
                        openCodeBusyProviderID !== null ||
                        selectedOpenCodeMethods[selectedOpenCodeMethodIndex]?.type !== "api"
                      }
                      type="button"
                    >
                      {openCodeBusyProviderID ? "Working..." : "Connect"}
                    </button>
                  </div>

                  <div className="route-inline" style={{ justifyContent: "space-between", marginTop: 8 }}>
                    <span className="route-empty">
                      Connected: {openCodeConnectedIDs.length} / {openCodeProviders.length}
                      {openCodeLoading ? " (loading...)" : ""}
                    </span>
                    <span className="route-empty">{JULIA_RUNTIME_COPY.providerSettingsConnectHint}</span>
                  </div>

                  <div className="route-stack" style={{ marginTop: 8 }}>
                    {connectedOpenCodeProviders.map((provider) => (
                        <div className="route-inline" key={`opencode-${provider.id}`} style={{ justifyContent: "space-between" }}>
                          <span className="route-label" style={{ margin: 0 }}>
                            {provider.name} ({provider.id})
                          </span>
                          <div className="route-inline" style={{ gap: 8 }}>
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              onClick={() => {
                                void disconnectOpenCodeProvider(provider.id);
                              }}
                              disabled={openCodeBusyProviderID === provider.id}
                              type="button"
                            >
                              {openCodeBusyProviderID === provider.id ? "Disconnecting..." : "Disconnect"}
                            </button>
                            <button
                              className="route-btn route-btn--secondary route-btn--small"
                              onClick={() => setPendingDeleteProvider(provider)}
                              disabled={openCodeBusyProviderID === provider.id}
                              type="button"
                            >
                              Delete
                            </button>
                          </div>
                        </div>
                      ))}
                    {connectedOpenCodeProviders.length === 0 && (
                      <p className="route-empty">{JULIA_RUNTIME_COPY.providerSettingsEmpty}</p>
                    )}
                  </div>
                </div>
          </div>
        </div>
      </details>

      <details className="settings-panel">
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">Permissions</h3>
            <p className="settings-panel__meta">Configure default approval modes for Forge actions.</p>
          </div>
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          <div className="route-stack">
            <div className="route-inline" style={{ justifyContent: "space-between" }}>
              <span className="route-label" style={{ margin: 0 }}>Default</span>
              <div className="route-inline">
                {PERMISSION_OPTIONS.map((option) => {
                  const current = resolvePermission(getAtPath(settings, "plugin.tools.permissions.*"));
                  return (
                    <button
                      className={`route-chip${current === option ? " plugin-filter-chip--active" : ""}`}
                      key={`default-${option}`}
                      onClick={() => updateValue("plugin.tools.permissions.*", option)}
                      type="button"
                    >
                      {option}
                    </button>
                  );
                })}
              </div>
            </div>
            {permissionToolIds.length > 0 ? (
              permissionToolIds.map((toolId) => {
                const current = permissionFor(toolId);
                return (
                  <div className="route-inline" key={toolId} style={{ justifyContent: "space-between" }}>
                    <span className="route-label" style={{ margin: 0 }}>{formatToolLabel(toolId)}</span>
                    <div className="route-inline">
                      {PERMISSION_OPTIONS.map((option) => (
                        <button
                          className={`route-chip${current === option ? " plugin-filter-chip--active" : ""}`}
                          key={`${toolId}-${option}`}
                          onClick={() => updateValue(`plugin.tools.permissions.${toolId}`, option)}
                          type="button"
                        >
                          {option}
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="route-empty">No key permission controls available.</p>
            )}
          </div>
        </div>
      </details>

      <details className="settings-panel">
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">MCP Servers</h3>
            <p className="settings-panel__meta">Connect local and remote servers for extended Agent context.</p>
          </div>
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          <div className="route-stack">
                {mcpEntries.length === 0 ? (
                  <p className="route-empty">No MCP servers configured.</p>
                ) : (
                  mcpEntries.map(([name, entry]) => (
                    <div className="route-inline" key={name} style={{ justifyContent: "space-between" }}>
                      <div>
                        <div className="ui-block-title">{name}</div>
                        <p className="route-empty">{String(entry.type ?? "local")}</p>
                      </div>
                      <div className="route-inline">
                        <button
                          className="route-btn route-btn--secondary route-btn--small"
                          onClick={() => updateValue(`plugin.tools.mcp_servers.${name}.enabled`, !Boolean(entry.enabled))}
                          type="button"
                        >
                          {Boolean(entry.enabled) ? "Disable" : "Enable"}
                        </button>
                        <button
                          className="route-btn route-btn--secondary route-btn--small"
                          onClick={() => removeMcpServer(name)}
                          type="button"
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))
                )}
                <div className="route-grid-2">
                  <label className="route-field">
                    <span className="route-label">Server name</span>
                    <input
                      className="route-input"
                      onChange={(event) => setNewMcpName(event.target.value)}
                      placeholder="filesystem"
                      type="text"
                      value={newMcpName}
                    />
                  </label>
                  <label className="route-field">
                    <span className="route-label">Type</span>
                    <select
                      className="route-select"
                      onChange={(event) => setNewMcpType(event.target.value === "remote" ? "remote" : "local")}
                      value={newMcpType}
                    >
                      <option value="local">local</option>
                      <option value="remote">remote</option>
                    </select>
                  </label>
                  {newMcpType === "local" ? (
                    <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                      <span className="route-label">Command</span>
                      <input
                        className="route-input"
                        onChange={(event) => setNewMcpCommand(event.target.value)}
                        type="text"
                        value={newMcpCommand}
                      />
                    </label>
                  ) : (
                    <label className="route-field" style={{ gridColumn: "1 / -1" }}>
                      <span className="route-label">URL</span>
                      <input
                        className="route-input"
                        onChange={(event) => setNewMcpUrl(event.target.value)}
                        placeholder="https://example.com/mcp"
                        type="url"
                        value={newMcpUrl}
                      />
                    </label>
                  )}
                </div>
                <button className="route-btn route-btn--secondary" onClick={addMcpServer} type="button">
                  Add MCP server
                </button>
              </div>
        </div>
      </details>

      <details className="settings-panel">
        <summary className="settings-panel__header settings-panel__toggle">
          <span className="settings-panel__toggle-icon" aria-hidden="true">▾</span>
          <div className="settings-panel__header-content">
            <h3 className="settings-panel__title">About Forge</h3>
            <p className="settings-panel__meta">Provenance and licensing information.</p>
          </div>
        </summary>
        <div className="settings-panel__content settings-panel__content--expanded">
          <div className="route-stack">
            <p className="route-copy" style={{ margin: 0 }}>
              {JULIA_RUNTIME_COPY.aboutSummary}
            </p>
            <p className="route-copy" style={{ margin: 0 }}>
              {JULIA_RUNTIME_COPY.aboutLicense}
            </p>
          </div>
        </div>
      </details>

      <ConfirmDialog
        cancelLabel="Keep connection"
        confirmLabel="Delete connection"
        description={`Delete the saved ${pendingDeleteProvider?.name ?? "provider"} connection from Forge. You can connect it again later with a new key.`}
        isPending={Boolean(pendingDeleteProvider && openCodeBusyProviderID === pendingDeleteProvider.id)}
        onCancel={() => setPendingDeleteProvider(null)}
        onConfirm={() => {
          if (pendingDeleteProvider) {
            void deleteOpenCodeProvider(pendingDeleteProvider.id);
          }
        }}
        open={pendingDeleteProvider !== null}
        title="Delete saved provider connection?"
        tone="danger"
      />
    </div>
  );
}
