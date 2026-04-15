"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { toast } from "@/lib/toast";
import {
  getSettings,
  getSettingsSchema,
  updateSettings,
  type PluginSettingsSchemaGroup,
  type SettingsPayload,
} from "@/lib/api";
import {
  useOpenCodeContext,
  type OpenCodeProviderAuthMethod,
  type OpenCodeProviderDirectoryItem,
} from "@/hooks/OpenCodeProvider";
import {
  filterJuLiaCompatibleProviders,
  JULIA_RUNTIME_COPY,
  resolveJuLiaProviderConnectionState,
} from "@/lib/juliaRuntime";
import { buildPathPatch, getErrorMessage } from "@/lib/utils";
import { AgentPersonalizationPanel } from "@/components/workspace/settings/AgentPersonalizationPanel";
import { OpenCodeOAuthDialog } from "@/components/workspace/settings/OpenCodeOAuthDialog";
import {
  CompactionSettingsSection,
  McpServersSection,
  OpenCodeProviderSettingsSection,
  PermissionsSettingsSection,
  TaskRoutingSection,
} from "@/components/workspace/settings/SettingsPanels";
import {
  extractAuthorizationCode,
  getAtPath,
  getSchemaChoices,
  mergePatch,
  normalizeTaskRoutingHeadings,
  publishSettingsChanged,
  resolvePermission,
  toMcpServerEntries,
  isRecord,
} from "@/components/workspace/settings/settingsUtils";
import type {
  McpType,
  OpenCodeOAuthDialogState,
  PermissionState,
  SaveState,
  TaskRoutingHeading,
} from "@/components/workspace/settings/settingsTypes";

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

export function SettingsTab() {
  const {
    state: openCodeState,
    refreshRuntimeConnection,
    listAvailableProviders,
    listProviderAuthMethods,
    connectProviderApiKey,
    reconnectProvider,
    authorizeProviderOAuth,
    completeProviderOAuth,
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
  const [openCodeOauthCompleting, setOpenCodeOauthCompleting] = useState(false);
  const [openCodeOauthDialog, setOpenCodeOauthDialog] = useState<OpenCodeOAuthDialogState | null>(null);
  const [openCodeOauthCode, setOpenCodeOauthCode] = useState("");
  const [openCodeOauthError, setOpenCodeOauthError] = useState<string | null>(null);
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
  const routingHeadings = useMemo(
    () => normalizeTaskRoutingHeadings(getAtPath(settings, "plugin.loop.routing_headings")),
    [settings],
  );

  const selectedOpenCodeMethods = useMemo(() => {
    if (!selectedOpenCodeProviderID) {
      return [] as OpenCodeProviderAuthMethod[];
    }
    return openCodeAuthMethods[selectedOpenCodeProviderID] ?? [{ type: "api", label: "API key" }];
  }, [openCodeAuthMethods, selectedOpenCodeProviderID]);
  const selectedOpenCodeMethod = useMemo(
    () => selectedOpenCodeMethods[selectedOpenCodeMethodIndex] ?? selectedOpenCodeMethods[0] ?? null,
    [selectedOpenCodeMethodIndex, selectedOpenCodeMethods],
  );
  const forgeCompatibleOpenCodeProviders = useMemo(
    () => filterJuLiaCompatibleProviders(openCodeProviders),
    [openCodeProviders],
  );
  const openCodeConnectedSet = useMemo(() => new Set(openCodeConnectedIDs), [openCodeConnectedIDs]);
  const openCodeOauthDisplayCode = useMemo(
    () => (openCodeOauthDialog?.mode === "auto" ? extractAuthorizationCode(openCodeOauthDialog.instructions) : ""),
    [openCodeOauthDialog],
  );

  const allProviderStatuses = useMemo(
    () =>
      forgeCompatibleOpenCodeProviders
        .map((provider) => {
          const state = resolveJuLiaProviderConnectionState(
            provider,
            openCodeConnectedSet,
            openCodeAuthMethods[provider.id]?.length ?? 0,
          );
          return {
            provider,
            connected: state.connected,
            detail: state.detail,
            manageable: state.manageable,
          };
        })
        .filter(({ provider, connected }) => connected || provider.disconnected),
    [forgeCompatibleOpenCodeProviders, openCodeAuthMethods, openCodeConnectedSet],
  );

  const closeOpenCodeOauthDialog = useCallback(() => {
    setOpenCodeOauthDialog(null);
    setOpenCodeOauthCode("");
    setOpenCodeOauthError(null);
  }, []);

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

  const updateRoutingHeadings = useCallback((next: TaskRoutingHeading[]) => {
    updateValue("plugin.loop.routing_headings", next);
  }, [updateValue]);

  const addRoutingHeading = useCallback(() => {
    const activeModel = String(getAtPath(settings, "plugin.router.active_model") ?? "gpt-5").trim() || "gpt-5";
    const fallbackModel = activeModel.includes("/") ? activeModel : `openai/${activeModel}`;
    const existingKeys = new Set(routingHeadings.map((item) => item.name.toLowerCase()));
    let index = routingHeadings.length + 1;
    let nextName = `Heading ${index}`;
    while (existingKeys.has(nextName.toLowerCase())) {
      index += 1;
      nextName = `Heading ${index}`;
    }
    updateRoutingHeadings([
      ...routingHeadings,
      { name: nextName, default_model: fallbackModel },
    ]);
  }, [routingHeadings, settings, updateRoutingHeadings]);

  const patchRoutingHeading = useCallback((index: number, patch: Partial<TaskRoutingHeading>) => {
    updateRoutingHeadings(
      routingHeadings.map((item, itemIndex) =>
        itemIndex === index
          ? {
              name: String(patch.name ?? item.name).trim(),
              default_model: String(patch.default_model ?? item.default_model).trim(),
            }
          : item,
      ),
    );
  }, [routingHeadings, updateRoutingHeadings]);

  const removeRoutingHeading = useCallback((index: number) => {
    updateRoutingHeadings(routingHeadings.filter((_, itemIndex) => itemIndex !== index));
  }, [routingHeadings, updateRoutingHeadings]);

  useEffect(() => {
    if (forgeCompatibleOpenCodeProviders.length === 0) {
      if (selectedOpenCodeProviderID) {
        setSelectedOpenCodeProviderID("");
      }
      return;
    }
    if (!forgeCompatibleOpenCodeProviders.some((provider) => provider.id === selectedOpenCodeProviderID)) {
      setSelectedOpenCodeProviderID(forgeCompatibleOpenCodeProviders[0].id);
      setSelectedOpenCodeMethodIndex(0);
    }
  }, [forgeCompatibleOpenCodeProviders, selectedOpenCodeProviderID]);

  const refreshOpenCodeProviders = useCallback(async () => {
    setOpenCodeLoading(true);
    setOpenCodeError(null);

    const runtimeConnected = openCodeState.connected || (await refreshRuntimeConnection());
    if (!runtimeConnected) {
      setOpenCodeProviders([]);
      setOpenCodeConnectedIDs([]);
      setOpenCodeAuthMethods({});
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSettingsOffline);
      setOpenCodeLoading(false);
      return;
    }

    try {
      const [directory, methods] = await Promise.all([
        listAvailableProviders(),
        listProviderAuthMethods(),
      ]);
      setOpenCodeProviders(directory.all ?? []);
      setOpenCodeConnectedIDs(directory.connected ?? []);
      setOpenCodeAuthMethods(methods ?? {});
      const compatibleProviders = filterJuLiaCompatibleProviders(directory.all ?? []);
      if (!selectedOpenCodeProviderID && compatibleProviders.length > 0) {
        setSelectedOpenCodeProviderID(compatibleProviders[0].id);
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
    refreshRuntimeConnection,
    selectedOpenCodeProviderID,
  ]);

  const completeOpenCodeOauth = useCallback(
    async (dialog: OpenCodeOAuthDialogState, code?: string) => {
      setOpenCodeOauthCompleting(true);
      setOpenCodeOauthError(null);
      try {
        await completeProviderOAuth(dialog.providerID, dialog.methodIndex, code);
        closeOpenCodeOauthDialog();
        toast.success(`Connected ${dialog.providerName} successfully.`);
        await refreshOpenCodeProviders();
      } catch (cause) {
        const message = getErrorMessage(cause, `Failed to connect ${dialog.providerName}.`);
        setOpenCodeOauthError(message);
        toast.error(message);
      } finally {
        setOpenCodeOauthCompleting(false);
      }
    },
    [closeOpenCodeOauthDialog, completeProviderOAuth, refreshOpenCodeProviders],
  );

  const connectSelectedOpenCodeProvider = useCallback(async () => {
    const providerID = selectedOpenCodeProviderID.trim();
    if (!providerID) {
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSelectionRequired);
      return;
    }
    const method = selectedOpenCodeMethod;
    if (!method) {
      setOpenCodeError(JULIA_RUNTIME_COPY.providerSettingsNoAuthMethod);
      return;
    }
    const providerName = forgeCompatibleOpenCodeProviders.find((provider) => provider.id === providerID)?.name ?? providerID;
    if (method.type === "api") {
      if (!openCodeApiKey.trim()) {
        setOpenCodeError(JULIA_RUNTIME_COPY.providerApiKeyRequired);
        return;
      }
      setOpenCodeBusyProviderID(providerID);
      setOpenCodeError(null);
      try {
        await connectProviderApiKey(providerID, openCodeApiKey.trim());
        setOpenCodeApiKey("");
        await refreshOpenCodeProviders();
        toast.success(`Connected ${providerName} successfully.`);
      } catch (cause) {
        const message = getErrorMessage(cause, `Failed to connect ${providerName}.`);
        setOpenCodeError(message);
        toast.error(message);
      } finally {
        setOpenCodeBusyProviderID(null);
      }
      return;
    }

    setOpenCodeBusyProviderID(providerID);
    setOpenCodeError(null);
    setOpenCodeOauthError(null);
    try {
      const authorization = await authorizeProviderOAuth(providerID, selectedOpenCodeMethodIndex);
      const dialog: OpenCodeOAuthDialogState = {
        providerID,
        providerName,
        methodIndex: selectedOpenCodeMethodIndex,
        methodLabel: method.label || "OAuth",
        instructions: authorization?.instructions ?? "",
        url: authorization?.url ?? "",
        mode: authorization?.method ?? "code",
      };
      setOpenCodeOauthDialog(dialog);
      setOpenCodeOauthCode("");
      if (dialog.url) {
        window.open(dialog.url, "_blank", "noopener,noreferrer");
      }
      if (dialog.mode === "auto") {
        await completeOpenCodeOauth(dialog);
      }
    } catch (cause) {
      const message = getErrorMessage(cause, `Failed to start ${providerName} sign-in.`);
      setOpenCodeOauthError(message);
      toast.error(message);
      return;
    } finally {
      setOpenCodeBusyProviderID(null);
    }
  }, [
    authorizeProviderOAuth,
    connectProviderApiKey,
    forgeCompatibleOpenCodeProviders,
    openCodeApiKey,
    refreshOpenCodeProviders,
    completeOpenCodeOauth,
    selectedOpenCodeMethodIndex,
    selectedOpenCodeMethod,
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
        toast.success(`Disconnected ${forgeCompatibleOpenCodeProviders.find((p) => p.id === id)?.name ?? id}.`);
      } catch (cause) {
        setOpenCodeError(getErrorMessage(cause, `Failed to disconnect ${id}.`));
      } finally {
        setOpenCodeBusyProviderID(null);
      }
    },
    [disconnectProvider, forgeCompatibleOpenCodeProviders, refreshOpenCodeProviders],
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
        toast.success(`Deleted ${forgeCompatibleOpenCodeProviders.find((p) => p.id === id)?.name ?? id} connection.`);
      } catch (cause) {
        setOpenCodeError(
          getErrorMessage(cause, JULIA_RUNTIME_COPY.providerSettingsDeleteFailed),
        );
      } finally {
        setOpenCodeBusyProviderID(null);
      }
    },
    [deleteProviderCredentials, forgeCompatibleOpenCodeProviders, refreshOpenCodeProviders],
  );

  const reconnectOpenCodeProvider = useCallback(
    async (providerID: string) => {
      const id = providerID.trim();
      if (!id) return;
      setOpenCodeBusyProviderID(id);
      setOpenCodeError(null);
      try {
        await reconnectProvider(id);
        await refreshOpenCodeProviders();
        toast.success(`Connected ${forgeCompatibleOpenCodeProviders.find((p) => p.id === id)?.name ?? id}.`);
      } catch (cause) {
        setOpenCodeError(getErrorMessage(cause, `Failed to connect ${id}.`));
      } finally {
        setOpenCodeBusyProviderID(null);
      }
    },
    [forgeCompatibleOpenCodeProviders, reconnectProvider, refreshOpenCodeProviders],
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

  const currentSettings: SettingsPayload = settings ?? {};
  const defaultPermission = resolvePermission(getAtPath(settings, "plugin.tools.permissions.*"));

  return (
    <div className="route-stack">
      <AgentPersonalizationPanel />

      <CompactionSettingsSection
        settings={currentSettings}
        onUpdateValue={updateValue}
      />

      <OpenCodeProviderSettingsSection
        runtimeConnected={openCodeState.connected}
        saveState={saveState}
        error={error}
        providerError={openCodeError}
        providers={forgeCompatibleOpenCodeProviders}
        selectedProviderId={selectedOpenCodeProviderID}
        selectedMethods={selectedOpenCodeMethods}
        selectedMethodIndex={selectedOpenCodeMethodIndex}
        selectedMethod={selectedOpenCodeMethod}
        apiKey={openCodeApiKey}
        busyProviderId={openCodeBusyProviderID}
        oauthCompleting={openCodeOauthCompleting}
        loading={openCodeLoading}
        allProviderStatuses={allProviderStatuses}
        onRefresh={() => {
          void refreshOpenCodeProviders();
        }}
        onSelectProvider={(providerId) => {
          setSelectedOpenCodeProviderID(providerId);
          setSelectedOpenCodeMethodIndex(0);
          setOpenCodeError(null);
          closeOpenCodeOauthDialog();
        }}
        onSelectMethod={(methodIndex) => {
          setSelectedOpenCodeMethodIndex(Number.isFinite(methodIndex) ? methodIndex : 0);
          setOpenCodeError(null);
          closeOpenCodeOauthDialog();
        }}
        onChangeApiKey={(value) => {
          setOpenCodeApiKey(value);
          setOpenCodeError(null);
        }}
        onConnect={() => {
          void connectSelectedOpenCodeProvider();
        }}
        onDisconnect={(providerId) => {
          void disconnectOpenCodeProvider(providerId);
        }}
        onReconnect={(providerId) => {
          const provider = forgeCompatibleOpenCodeProviders.find((item) => item.id === providerId);
          if (provider?.disconnected) {
            void reconnectOpenCodeProvider(providerId);
            return;
          }
          setSelectedOpenCodeProviderID(providerId);
          setSelectedOpenCodeMethodIndex(0);
          setOpenCodeError(null);
          closeOpenCodeOauthDialog();
          requestAnimationFrame(() => {
            const apiKeyInput = document.querySelector<HTMLInputElement>(
              'input[type="password"][placeholder*="sk-"]'
            );
            if (apiKeyInput) {
              apiKeyInput.scrollIntoView({ behavior: "smooth", block: "center" });
              apiKeyInput.focus();
            }
          });
        }}
        onRequestDelete={setPendingDeleteProvider}
      />

      <PermissionsSettingsSection
        defaultPermission={defaultPermission}
        permissionOptions={PERMISSION_OPTIONS}
        permissionToolIds={permissionToolIds}
        permissionFor={permissionFor}
        formatToolLabel={formatToolLabel}
        onChangeDefaultPermission={(permission) => updateValue("plugin.tools.permissions.*", permission)}
        onChangePermission={(toolId, permission) => updateValue(`plugin.tools.permissions.${toolId}`, permission)}
      />

      <McpServersSection
        entries={mcpEntries}
        newName={newMcpName}
        newType={newMcpType}
        newCommand={newMcpCommand}
        newUrl={newMcpUrl}
        onSetNewName={setNewMcpName}
        onSetNewType={setNewMcpType}
        onSetNewCommand={setNewMcpCommand}
        onSetNewUrl={setNewMcpUrl}
        onToggleEnabled={(name, enabled) => updateValue(`plugin.tools.mcp_servers.${name}.enabled`, enabled)}
        onRemove={removeMcpServer}
        onAdd={addMcpServer}
      />

      <TaskRoutingSection
        headings={routingHeadings}
        modelOptions={(openCodeState.supportedModels ?? []).map((m) => `${m.providerID}/${m.id}`)}
        onAdd={addRoutingHeading}
        onPatch={patchRoutingHeading}
        onRemove={removeRoutingHeading}
      />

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
      <OpenCodeOAuthDialog
        dialog={openCodeOauthDialog}
        displayCode={openCodeOauthDisplayCode}
        code={openCodeOauthCode}
        error={openCodeOauthError}
        isCompleting={openCodeOauthCompleting}
        onClose={closeOpenCodeOauthDialog}
        onCodeChange={(value) => {
          setOpenCodeOauthCode(value);
          setOpenCodeOauthError(null);
        }}
        onSubmit={(dialog, code) => {
          void completeOpenCodeOauth(dialog, code);
        }}
      />
    </div>
  );
}
