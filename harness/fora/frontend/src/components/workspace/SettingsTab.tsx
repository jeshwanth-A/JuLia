"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { toast } from "@/lib/toast";
import {
  getSettings,
  updateSettings,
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
  FigmaSettingsSection,
  GitHubSettingsSection,
  McpServersSection,
  OpenCodeProviderSettingsSection,
  PermissionsSettingsSection,
} from "@/components/workspace/settings/SettingsPanels";
import {
  closeProviderAuthorizationWindow,
  openProviderAuthorizationUrl,
  preopenProviderAuthorizationWindow,
} from "@/components/workspace/settings/providerAuthorizationWindow";
import {
  extractAuthorizationCode,
  getAtPath,
  mergePatch,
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
} from "@/components/workspace/settings/settingsTypes";
import { getActiveForgeRuntimeMode } from "@/lib/forgeRuntimeMode";

const SAVE_DEBOUNCE_MS = 500;
const PERMISSION_OPTIONS: PermissionState[] = ["allow", "ask", "deny"];
const PERMISSION_POLICY_GROUPS = [
  {
    id: "workspace-read",
    label: "Read workspace context",
    description: "Inspect project files, saved items, views, and search results before answering.",
    toolIds: ["read_file", "list_files", "read", "get_item", "list_items", "search_items", "summarize_items"],
  },
  {
    id: "workspace-write",
    label: "Change workspace records",
    description: "Create, edit, move, promote, or delete files, items, visions, and saved views.",
    toolIds: [
      "write_file",
      "create_item",
      "update_item",
      "delete_file",
      "delete_item",
      "create_saved_view",
      "update_saved_view",
      "delete_saved_view",
      "transfer_file",
      "promote_item",
    ],
  },
  {
    id: "web-access",
    label: "Use web and URLs",
    description: "Search the web, read external URLs, or fetch outside references into the workspace.",
    toolIds: ["web_search", "read_url", "fetch_reference"],
  },
  {
    id: "code-execution",
    label: "Run code or tests",
    description: "Execute scripts, custom tests, or command-like tools that can spend time or touch the workspace.",
    toolIds: ["run_script", "run_custom_test", "generate_test_code", "shell_command", "bash", "execute_command"],
  },
  {
    id: "packages-tools",
    label: "Install packages and tools",
    description: "Install marketplace packages, register new tools, update tools, or disable installed capabilities.",
    toolIds: [
      "install_package",
      "install_store_package",
      "register_tool",
      "register_vision_tool",
      "update_tool",
      "delete_tool",
      "enable_plugin",
      "disable_plugin",
      "uninstall_plugin",
    ],
  },
  {
    id: "visual-model-work",
    label: "Create visuals and models",
    description: "Generate images, capture the viewport, create visions, or export model artifacts.",
    toolIds: [
      "generate_image",
      "create_vision",
      "capture_viewport",
      "promote_to_vision",
      "update_vision",
      "update_vision_metadata",
      "delete_vision",
      "generate_model",
      "export_model",
      "set_parameter",
    ],
  },
  {
    id: "agent-runtime",
    label: "Manage agents and settings",
    description: "Spawn, disable, or delete agents and change runtime settings.",
    toolIds: ["spawn_agent", "disable_agent", "delete_agent", "update_setting"],
  },
  {
    id: "github-access",
    label: "GitHub repositories and actions",
    description: "Read, search, or update GitHub repositories, issues, pull requests, files, and workflows.",
    toolIds: [
      "github_get_repo",
      "github_list_issues",
      "github_get_issue",
      "github_create_issue",
      "github_update_issue",
      "github_list_issue_comments",
      "github_create_issue_comment",
      "github_list_pulls",
      "github_get_pull",
      "github_create_pull",
      "github_merge_pull",
      "github_list_pull_files",
      "github_list_pull_commits",
      "github_create_pull_review",
      "github_list_commits",
      "github_get_commit",
      "github_compare",
      "github_list_branches",
      "github_get_branch",
      "github_create_branch",
      "github_get_content",
      "github_create_or_update_file",
      "github_delete_file",
      "github_search_code",
      "github_search_issues",
      "github_search_repos",
      "github_list_releases",
      "github_get_release",
      "github_create_release",
      "github_list_workflows",
      "github_list_workflow_runs",
      "github_get_workflow_run",
      "github_rerun_workflow",
      "github_list_check_runs",
    ],
  },
  {
    id: "sentry-access",
    label: "Sentry errors and issues",
    description: "Query and manage Sentry projects, issues, and crash events.",
    toolIds: [
      "sentry_list_projects",
      "sentry_list_issues",
      "sentry_get_issue",
      "sentry_get_latest_event",
      "sentry_update_issue",
    ],
  },
] as const;

function providerIdFromModelToken(modelToken: string | undefined): string {
  const cleaned = String(modelToken ?? "").trim();
  const separatorIndex = cleaned.indexOf("/");
  return separatorIndex > 0 ? cleaned.slice(0, separatorIndex) : "";
}

function selectPreferredOpenCodeProviderId(
  providers: OpenCodeProviderDirectoryItem[],
  connectedProviderIds: readonly string[],
  currentModelToken: string | undefined,
): string {
  if (providers.length === 0) {
    return "";
  }

  const providerIds = new Set(providers.map((provider) => provider.id));
  const activeModelProviderId = providerIdFromModelToken(currentModelToken);
  if (activeModelProviderId && providerIds.has(activeModelProviderId)) {
    return activeModelProviderId;
  }

  const connectedProviderId = connectedProviderIds.find((providerId) => providerIds.has(providerId));
  return connectedProviderId ?? providers[0].id;
}

type SettingsTabSurface =
  | "full"
  | "forge"
  | "models"
  | "options"
  | "personalization"
  | "permissions"
  | "compaction"
  | "compactionToggle"
  | "composerToggles";

interface SettingsTabProps {
  surface?: SettingsTabSurface;
}

export function SettingsTab({ surface = "full" }: SettingsTabProps = {}) {
  const showPersonalization = surface === "full" || surface === "options" || surface === "personalization";
  const showCompaction =
    surface === "full" ||
    surface === "options" ||
    surface === "compaction" ||
    surface === "compactionToggle" ||
    surface === "composerToggles";
  const showProviders = surface === "full" || surface === "models";
  const showPermissions = surface === "full" || surface === "forge" || surface === "permissions";
  const showWorkspaceSettings = surface === "full" || surface === "forge";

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
  const [pendingDisconnectProvider, setPendingDisconnectProvider] = useState<OpenCodeProviderDirectoryItem | null>(null);
  const [pendingDeleteProvider, setPendingDeleteProvider] = useState<OpenCodeProviderDirectoryItem | null>(null);

  const [newMcpName, setNewMcpName] = useState("");
  const [newMcpType, setNewMcpType] = useState<McpType>("local");
  const [newMcpCommand, setNewMcpCommand] = useState("npx @modelcontextprotocol/server-filesystem .");
  const [newMcpUrl, setNewMcpUrl] = useState("");
  const [githubTokenDraft, setGithubTokenDraft] = useState<string | null>(null);
  const [figmaTokenDraft, setFigmaTokenDraft] = useState<string | null>(null);

  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const saveStateTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingPatchRef = useRef<Record<string, unknown>>({});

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
  const preferredOpenCodeProviderID = useMemo(
    () => selectPreferredOpenCodeProviderId(
      forgeCompatibleOpenCodeProviders,
      openCodeConnectedIDs,
      openCodeState.currentModel,
    ),
    [forgeCompatibleOpenCodeProviders, openCodeConnectedIDs, openCodeState.currentModel],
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

  const updatePermissionPolicy = useCallback(
    (toolIds: readonly string[], permission: PermissionState) => {
      const permissionsPatch: Record<string, PermissionState> = {};
      for (const toolId of toolIds) {
        permissionsPatch[toolId] = permission;
      }
      applyPatch({ plugin: { tools: { permissions: permissionsPatch } } });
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

  const permissionPolicyModeFor = useCallback(
    (toolIds: readonly string[]): PermissionState | "mixed" => {
      const modes = new Set<PermissionState>();
      for (const toolId of toolIds) {
        modes.add(permissionFor(toolId));
      }
      if (modes.size === 1) {
        return Array.from(modes)[0] ?? "ask";
      }
      return "mixed";
    },
    [permissionFor],
  );

  const permissionPolicies = useMemo(
    () =>
      PERMISSION_POLICY_GROUPS.map((group) => ({
        ...group,
        mode: permissionPolicyModeFor(group.toolIds),
      })),
    [permissionPolicyModeFor],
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

  useEffect(() => {
    if (forgeCompatibleOpenCodeProviders.length === 0) {
      if (selectedOpenCodeProviderID) {
        setSelectedOpenCodeProviderID("");
      }
      return;
    }
    if (!forgeCompatibleOpenCodeProviders.some((provider) => provider.id === selectedOpenCodeProviderID)) {
      setSelectedOpenCodeProviderID(preferredOpenCodeProviderID);
      setSelectedOpenCodeMethodIndex(0);
    }
  }, [forgeCompatibleOpenCodeProviders, preferredOpenCodeProviderID, selectedOpenCodeProviderID]);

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
        setSelectedOpenCodeProviderID(
          selectPreferredOpenCodeProviderId(
            compatibleProviders,
            directory.connected ?? [],
            openCodeState.currentModel,
          ),
        );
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
    openCodeState.currentModel,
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
    const authWindow = preopenProviderAuthorizationWindow();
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
        openProviderAuthorizationUrl(dialog.url, authWindow);
      } else {
        closeProviderAuthorizationWindow(authWindow);
      }
      if (dialog.mode === "auto") {
        await completeOpenCodeOauth(dialog);
      }
    } catch (cause) {
      closeProviderAuthorizationWindow(authWindow);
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
        setPendingDisconnectProvider(null);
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
        const payload = await getSettings(controller.signal);
        if (cancelled || controller.signal.aborted) {
          return;
        }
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
    if (!showProviders) {
      return;
    }
    void refreshOpenCodeProviders();
  }, [refreshOpenCodeProviders, showProviders]);

  if (isLoading) {
    return (
      <section aria-busy="true" aria-live="polite" className="route-card" role="status">
        <p className="route-empty">Loading settings...</p>
      </section>
    );
  }

  const currentSettings: SettingsPayload = settings ?? {};
  const defaultPermission = resolvePermission(getAtPath(settings, "plugin.tools.permissions.*"));
  const ultimateAccess = Boolean(getAtPath(settings, "plugin.tools.ultimate_access"));
  const ultimateAvailable = getActiveForgeRuntimeMode() === "dev";
  const githubSavedToken = String(getAtPath(settings, "plugin.github.token") ?? "");
  const githubToken = githubTokenDraft ?? "";
  const githubBaseUrl = String(getAtPath(settings, "plugin.github.base_url") ?? "https://api.github.com");
  const githubTimeoutSeconds = Number(getAtPath(settings, "plugin.github.timeout_seconds") ?? 20);
  const githubDefaultOwner = String(getAtPath(settings, "plugin.github.default_owner") ?? "");
  const githubDefaultRepo = String(getAtPath(settings, "plugin.github.default_repo") ?? "");
  const figmaSavedToken = String(getAtPath(settings, "plugin.figma.token") ?? "");
  const figmaToken = figmaTokenDraft ?? "";
  const figmaBaseUrl = String(getAtPath(settings, "plugin.figma.base_url") ?? "https://api.figma.com");
  const figmaTimeoutSeconds = Number(getAtPath(settings, "plugin.figma.timeout_seconds") ?? 20);
  const figmaDefaultFileKey = String(getAtPath(settings, "plugin.figma.default_file_key") ?? "");

  return (
    <div className="route-stack">
      {error ? (
        <p className="route-error" role="alert">
          {error}
        </p>
      ) : null}

      {showPersonalization ? (
        <AgentPersonalizationPanel
          compact={surface === "personalization"}
          settings={currentSettings}
          onUpdateSetting={updateValue}
        />
      ) : null}

      {showCompaction ? (
        <CompactionSettingsSection
          compact={surface === "compactionToggle" || surface === "composerToggles"}
          settings={currentSettings}
          onUpdateValue={updateValue}
        />
      ) : null}

      {showProviders ? (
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
            setPendingDisconnectProvider(
              forgeCompatibleOpenCodeProviders.find((provider) => provider.id === providerId) ?? null,
            );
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
      ) : null}

      {showPermissions ? (
        <PermissionsSettingsSection
          defaultPermission={defaultPermission}
          permissionPolicies={permissionPolicies}
          permissionOptions={PERMISSION_OPTIONS}
          ultimateAccess={ultimateAccess}
          ultimateAvailable={ultimateAvailable}
          onChangeDefaultPermission={(permission) => updateValue("plugin.tools.permissions.*", permission)}
          onChangePermissionPolicy={updatePermissionPolicy}
          onChangeUltimateAccess={(enabled) => {
            // Master switch: backend materializes full-power gates when true.
            updateValue("plugin.tools.ultimate_access", enabled);
          }}
        />
      ) : null}

      {showWorkspaceSettings ? (
        <GitHubSettingsSection
          token={githubToken}
          tokenSaved={githubSavedToken.trim().length > 0}
          baseUrl={githubBaseUrl}
          timeoutSeconds={Number.isFinite(githubTimeoutSeconds) ? githubTimeoutSeconds : 20}
          defaultOwner={githubDefaultOwner}
          defaultRepo={githubDefaultRepo}
          onTokenChange={(value) => setGithubTokenDraft(value)}
          onTokenSave={() => {
            updateValue("plugin.github.token", githubToken.trim());
            setGithubTokenDraft("");
          }}
          onTokenClear={() => {
            updateValue("plugin.github.token", "");
            setGithubTokenDraft("");
          }}
          onBaseUrlChange={(value) => updateValue("plugin.github.base_url", value)}
          onTimeoutChange={(value) => updateValue("plugin.github.timeout_seconds", value)}
          onDefaultOwnerChange={(value) => updateValue("plugin.github.default_owner", value)}
          onDefaultRepoChange={(value) => updateValue("plugin.github.default_repo", value)}
        />
      ) : null}

      {showWorkspaceSettings ? (
        <FigmaSettingsSection
          token={figmaToken}
          tokenSaved={figmaSavedToken.trim().length > 0}
          baseUrl={figmaBaseUrl}
          timeoutSeconds={Number.isFinite(figmaTimeoutSeconds) ? figmaTimeoutSeconds : 20}
          defaultFileKey={figmaDefaultFileKey}
          onTokenChange={(value) => setFigmaTokenDraft(value)}
          onTokenSave={() => {
            updateValue("plugin.figma.token", figmaToken.trim());
            setFigmaTokenDraft("");
          }}
          onTokenClear={() => {
            updateValue("plugin.figma.token", "");
            setFigmaTokenDraft("");
          }}
          onBaseUrlChange={(value) => updateValue("plugin.figma.base_url", value)}
          onTimeoutChange={(value) => updateValue("plugin.figma.timeout_seconds", value)}
          onDefaultFileKeyChange={(value) => updateValue("plugin.figma.default_file_key", value)}
        />
      ) : null}

      {showWorkspaceSettings ? (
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
      ) : null}

      {showProviders ? (
        <ConfirmDialog
        cancelLabel="Keep connected"
        confirmLabel="Disconnect provider"
        description={`Disconnect ${pendingDisconnectProvider?.name ?? "this provider"} from active use while keeping its saved connection available for reconnect.`}
        isPending={Boolean(pendingDisconnectProvider && openCodeBusyProviderID === pendingDisconnectProvider.id)}
        onCancel={() => setPendingDisconnectProvider(null)}
        onConfirm={() => {
          if (pendingDisconnectProvider) {
            void disconnectOpenCodeProvider(pendingDisconnectProvider.id);
          }
        }}
        open={pendingDisconnectProvider !== null}
        title="Disconnect provider?"
        tone="danger"
      />
      ) : null}
      {showProviders ? (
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
      ) : null}
      {showProviders ? (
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
      ) : null}
    </div>
  );
}
