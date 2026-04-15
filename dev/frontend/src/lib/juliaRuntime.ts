"use client";

import type { Model } from "@/types/opencode";

export const JULIA_DEFAULT_AGENT = "build";
export const JULIA_DEFAULT_MODEL = "openai/gpt-5";
export const JULIA_DEFAULT_VARIANT = "medium";
export const JULIA_SUPPORTED_PROVIDER_IDS = ["nvidia", "openai"] as const;

const JULIA_SUPPORTED_PROVIDER_ID_SET = new Set<string>(JULIA_SUPPORTED_PROVIDER_IDS);

const PROVIDER_LABELS: Record<string, string> = {
  google: "Google",
  "github-copilot": "GitHub Copilot",
  groq: "Groq",
  mistral: "Mistral",
  nvidia: "NVIDIA",
  openai: "OpenAI",
  opencode: "OpenCode",
  openrouter: "OpenRouter",
  xai: "xAI",
};

export const JULIA_RUNTIME_COPY = {
  runtimeConnected: "Forge runtime connected",
  runtimeDisconnected: "Forge runtime disconnected",
  runtimeOffline: "The Forge runtime is offline.",
  runtimeGeneratingDetail: "The embedded runtime is generating a response.",
  agentAnalyzingDetail: "Forge is analyzing your request.",
  providerSetupTitle: "Connect a Forge model connection",
  providerSetupDescription:
    "The Forge runtime is online, but no Forge-compatible model connection is ready yet. Connect one provider to enable chat, slash commands, and file-aware prompts.",
  providerSetupContinueError: "Select a provider to continue.",
  providerAlreadyConnected: (providerName: string) => `${providerName} is already connected.`,
  providerSelectionRequired: "Select a provider.",
  providerAuthMethodRequired: "Select a provider and auth method.",
  providerApiKeyRequired: "API key is required.",
  providerOAuthCodeRequired: "Paste the authorization code from your provider.",
  providerSetupLoading: "Loading available model connections...",
  providerSetupLoadFailed: "Failed to load Forge model connections.",
  providerSetupOauthFailed: "Failed to start the provider connection flow.",
  providerSettingsOffline:
    "The Forge runtime is offline. Ensure the Forge API is running and wait a few seconds for the embedded runtime to start.",
  providerSettingsLoadFailed: "Failed to load Forge model connection settings.",
  providerSettingsDeleteFailed: "Failed to delete the saved Forge model connection.",
  providerSettingsTitle: "Model Connections",
  providerSettingsDescription:
    "Connect providers for Forge chat models (/, @, #). The Forge API auto-starts the embedded runtime in local dev.",
  providerSettingsEmpty: "No model connections are connected yet.",
  providerSettingsConnectHint: "Use Connect after entering details above.",
  providerSettingsNoAuthMethod: "No auth method is available for this provider.",
  providerSettingsChatOauthOnly: "OAuth setup is available from the model connection dialog in chat.",
  shellOffline: "The Forge runtime is offline. Shell commands require the embedded runtime.",
  helpText:
    "Slash commands: /new /sessions /models /agents /connect /mcps /skills /status /themes /compact /share /unshare /undo /redo /thinking /details /governed /followup /help, plus embedded runtime commands like /init and /review when available.",
  webOnlyCommand: (command: string) => `/${command} is available in the embedded runtime TUI, not Forge web.`,
  chatModelRequired: "Connect a Forge-compatible model connection before using Forge chat.",
  chatModelUnsupported: (modelToken: string) =>
    `Forge chat currently supports NVIDIA and OpenAI models. The selected model connection (${modelToken}) will not be used in Forge chat.`,
  sessionTitleUpdateFailed: "Failed to update the Forge session title.",
  sessionsListFailed: "Failed to list Forge runtime sessions.",
  sessionCreateFailed: "Failed to create a Forge runtime session.",
  sessionLoadFailed: "Failed to load the Forge runtime session.",
  sessionDeleteFailed: "Failed to delete the Forge runtime session.",
  sessionMessagesLoadFailed: "Failed to load Forge runtime messages.",
  sessionPromptFailed: "Failed to send the Forge runtime prompt.",
  sessionCommandFailed: "Failed to execute the Forge runtime command.",
  sessionShellFailed: "Failed to execute the Forge runtime shell command.",
  agentsListFailed: "Failed to list Forge runtime agents.",
  modelProvidersListFailed: "Failed to list Forge model providers.",
  runtimeConfigLoadFailed: "Failed to load Forge runtime configuration.",
  runtimeConfigUpdateFailed: "Failed to update Forge runtime configuration.",
  runtimeToolIdsListFailed: "Failed to list Forge runtime tool IDs.",
  runtimeToolsListFailed: "Failed to list Forge runtime tools.",
  runtimeFileSearchFailed: "Failed to search Forge runtime files.",
  permissionReplyFailed: "Failed to submit the Forge permission response.",
  sessionRevertFailed: "Failed to revert the Forge runtime session.",
  sessionUnrevertFailed: "Failed to restore the Forge runtime session.",
  sessionAbortFailed: "Failed to abort the Forge runtime session.",
  sessionShareFailed: "Failed to share the Forge session.",
  sessionUnshareFailed: "Failed to unshare the Forge session.",
  sessionCompactFailed: "Failed to compact the Forge session.",
  providersListFailed: "Failed to list Forge model connections.",
  providerAuthLoadFailed: "Failed to load model connection methods.",
  runtimeHealthCheckFailed: (status: number) => `Forge runtime health check failed (${status}).`,
  noActiveSession: "No active Forge runtime session.",
  sessionError: "Forge runtime session error.",
  runtimeInitializeFailed: "Failed to initialize the Forge runtime state.",
  runtimeStreamDisconnected: "Forge runtime event stream disconnected.",
  runtimeStreamConnectFailed: "Failed to connect the Forge runtime event stream.",
  connectRuntimeProvider: "Connect a model provider to the Forge runtime.",
  runtimeSkills: "Open available Forge runtime skills and commands.",
  runtimeInventory: "Open Forge runtime inventory.",
} as const;

export interface ModelTokenParts {
  token: string;
  providerID: string;
  modelID: string;
}

export type JuLiaProviderSource = "env" | "config" | "custom" | "api";

export interface JuLiaProviderRecord {
  id: string;
  name: string;
  env?: string[];
  models?: Record<string, unknown>;
  source?: JuLiaProviderSource;
  disconnected?: boolean;
  key?: string | null;
  options?: Record<string, unknown>;
}

export interface JuLiaProviderConnectionState {
  connected: boolean;
  manageable: boolean;
  detail: string;
}

type ModelLike = string | Pick<Model, "providerID" | "id">;

function hasNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function resolveJuLiaProviderFamily(providerID: string): string | null {
  const token = providerID.trim().toLowerCase();
  if (!token) {
    return null;
  }
  if (JULIA_SUPPORTED_PROVIDER_ID_SET.has(token)) {
    return token;
  }
  for (const candidate of JULIA_SUPPORTED_PROVIDER_IDS) {
    if (token.startsWith(`${candidate} `) || token.startsWith(`${candidate}-`) || token.startsWith(`${candidate}_`)) {
      return candidate;
    }
  }
  return null;
}

function resolveJuLiaProviderSuffix(providerID: string, family: string): string {
  return providerID.trim().slice(family.length).replace(/^[-_\s]+/, "").trim();
}

function humanizeToken(value: string): string {
  return value
    .split(/[\s-_/]+/)
    .filter(Boolean)
    .map((part) => {
      if (part.length <= 3) {
        return part.toUpperCase();
      }
      return part.charAt(0).toUpperCase() + part.slice(1);
    })
    .join(" ");
}

export function parseModelToken(modelToken: string): ModelTokenParts | undefined {
  const token = modelToken.trim();
  if (!token) {
    return undefined;
  }
  const splitIndex = token.indexOf("/");
  if (splitIndex <= 0 || splitIndex >= token.length - 1) {
    return undefined;
  }
  return {
    token,
    providerID: token.slice(0, splitIndex),
    modelID: token.slice(splitIndex + 1),
  };
}

export function toModelToken(model: ModelLike): string {
  if (typeof model === "string") {
    return model.trim();
  }
  return `${model.providerID}/${model.id}`;
}

export function formatProviderLabel(providerID: string): string {
  const token = providerID.trim();
  if (!token) {
    return "Unknown provider";
  }
  const family = resolveJuLiaProviderFamily(token);
  if (family) {
    const suffix = resolveJuLiaProviderSuffix(token, family);
    const label = PROVIDER_LABELS[family] ?? humanizeToken(family);
    return suffix ? `${label} ${humanizeToken(suffix)}` : label;
  }
  return PROVIDER_LABELS[token.toLowerCase()] ?? humanizeToken(token);
}

export function describeModel(model: ModelLike) {
  const token = toModelToken(model);
  const parsed = parseModelToken(token);
  if (!parsed) {
    return {
      token,
      providerID: "",
      providerLabel: "Unknown provider",
      modelID: token,
      label: token,
    };
  }
  const providerLabel = formatProviderLabel(parsed.providerID);
  return {
    token: parsed.token,
    providerID: parsed.providerID,
    providerLabel,
    modelID: parsed.modelID,
    label: `${parsed.modelID} · ${providerLabel}`,
  };
}

export function formatModelLabel(model: ModelLike): string {
  return describeModel(model).label;
}

export function isJuLiaSupportedProviderID(providerID: string): boolean {
  return resolveJuLiaProviderFamily(providerID) !== null;
}

export function isJuLiaCompatibleModel(model: ModelLike): boolean {
  const parsed = parseModelToken(toModelToken(model));
  if (!parsed) {
    return false;
  }
  return isJuLiaSupportedProviderID(parsed.providerID);
}

export function filterJuLiaCompatibleModels<T extends Pick<Model, "providerID" | "id">>(models: T[]): T[] {
  return models.filter((model) => isJuLiaCompatibleModel(model));
}

export function filterJuLiaCompatibleProviders<T extends Pick<JuLiaProviderRecord, "id">>(providers: T[]): T[] {
  return providers.filter((provider) => isJuLiaSupportedProviderID(provider.id));
}

export function resolveJuLiaProviderConnectionState(
  provider: JuLiaProviderRecord,
  connectedProviderIDs: Iterable<string>,
  authMethodCount = 0,
): JuLiaProviderConnectionState {
  const connectedIDs = connectedProviderIDs instanceof Set
    ? connectedProviderIDs
    : new Set(connectedProviderIDs);
  const source = provider.source ?? "custom";
  const storedKey = hasNonEmptyString(provider.key) ? provider.key.trim() : "";
  const configApiKey = hasNonEmptyString(provider.options?.apiKey)
    ? String(provider.options.apiKey).trim()
    : "";
  const connectedByRuntime = connectedIDs.has(provider.id);

  if (provider.disconnected) {
    return {
      connected: false,
      manageable: true,
      detail: authMethodCount > 0 ? "Saved connection available." : "Saved credentials available.",
    };
  }

  if (connectedByRuntime) {
    if (source === "env") {
      return {
        connected: true,
        manageable: false,
        detail: "Loaded from environment variables.",
      };
    }

    if (source === "config" && (storedKey || configApiKey) && authMethodCount === 0) {
      return {
        connected: true,
        manageable: false,
        detail: "Configured in opencode.json.",
      };
    }

    if (source === "config" && !storedKey && !configApiKey) {
      return {
        connected: true,
        manageable: true,
        detail: "Saved connection.",
      };
    }

    if (source === "api" || storedKey) {
      return {
        connected: true,
        manageable: true,
        detail: "Saved in Forge settings.",
      };
    }

    if (authMethodCount > 0) {
      return {
        connected: true,
        manageable: true,
        detail: "Saved connection.",
      };
    }

    return {
      connected: true,
      manageable: false,
      detail: "Provided by the runtime.",
    };
  }

  if (source === "api") {
    return {
      connected: true,
      manageable: true,
      detail: "Saved in Forge settings.",
    };
  }

  if (source === "config" && (storedKey || configApiKey)) {
    return {
      connected: true,
      manageable: false,
      detail: "Configured in opencode.json.",
    };
  }

  if (source === "env") {
    return {
      connected: true,
      manageable: false,
      detail: "Loaded from environment variables.",
    };
  }

  return {
    connected: false,
    manageable: false,
    detail: "Not connected.",
  };
}

export function pickPreferredModelToken(modelTokens: string[], currentModel: string): string {
  if (currentModel && modelTokens.includes(currentModel)) {
    return currentModel;
  }
  if (modelTokens.includes(JULIA_DEFAULT_MODEL)) {
    return JULIA_DEFAULT_MODEL;
  }
  return modelTokens[0] ?? "";
}
