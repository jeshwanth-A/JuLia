"use client";

import type { Model } from "@/types/opencode";

export const JULIA_DEFAULT_AGENT = "build";
export const JULIA_DEFAULT_MODEL = "openai/gpt-5";
export const JULIA_DEFAULT_VARIANT = "medium";
// Kept as a preferred/display-family list for legacy imports. Forge chat now
// accepts any non-empty provider ID advertised by the embedded runtime.
export const JULIA_SUPPORTED_PROVIDER_IDS = [
  "nvidia",
  "openai",
  "anthropic",
  "google",
  "groq",
  "mistral",
  "openrouter",
  "xai",
  "together",
  "togetherai",
  "github-copilot",
] as const;

const JULIA_SUPPORTED_PROVIDER_ID_SET = new Set<string>(JULIA_SUPPORTED_PROVIDER_IDS);
const JULIA_DEPRECATED_MODEL_TOKENS = new Set<string>([
  "nvidia/minimaxai/minimax-m2",
  "nvidia_nim/minimaxai/minimax-m2",
]);

const PROVIDER_LABELS: Record<string, string> = {
  "amazon-bedrock": "Amazon Bedrock",
  anthropic: "Anthropic",
  azure: "Azure OpenAI",
  "azure-cognitive-services": "Azure Cognitive Services",
  cerebras: "Cerebras",
  cohere: "Cohere",
  deepinfra: "DeepInfra",
  google: "Google",
  "google-vertex": "Google Vertex AI",
  "google-vertex-anthropic": "Google Vertex Anthropic",
  "github-copilot": "GitHub Copilot",
  groq: "Groq",
  mistral: "Mistral",
  nvidia: "NVIDIA",
  openai: "OpenAI",
  opencode: "OpenCode",
  openrouter: "OpenRouter",
  perplexity: "Perplexity",
  together: "Together",
  togetherai: "Together AI",
  v0: "v0",
  venice: "Venice",
  vercel: "Vercel AI Gateway",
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
    "The Forge runtime is online, but no model connection is ready yet. Connect any provider from the embedded runtime to enable chat, slash commands, and file-aware prompts.",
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
    "Slash commands: /new /sessions /model /models /draw /export /mcps /status /settings /forge /compact /share /undo /thinking /toggle-thinking.",
  webOnlyCommand: (command: string) => `/${command} is available in the embedded runtime TUI, not Forge web.`,
  chatModelRequired: "Connect a Forge-compatible model connection before using Forge chat.",
  chatModelUnsupported: (modelToken: string) =>
    `Forge chat can use provider/model connections advertised by the embedded runtime. The selected model connection (${modelToken}) is not available for Forge chat.`,
  sessionTitleUpdateFailed: "Failed to update the Forge session title.",
  sessionsListFailed: "Failed to list Forge runtime sessions.",
  sessionStatusFailed: "Failed to load Forge runtime session status.",
  sessionCreateFailed: "Failed to create a Forge runtime session.",
  sessionForkFailed: "Failed to start a Forge thread from that message.",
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
  runtimeInventory: "Open Forge runtime inventory.",
} as const;

export interface ModelTokenParts {
  token: string;
  providerID: string;
  modelID: string;
}

export type ModelToolCapabilityKind = "native_tools" | "text_tool_protocol" | "text_only" | "unknown";

export interface ModelToolCapabilityLabel {
  kind: ModelToolCapabilityKind;
  label: "Tools" | "Text tools" | "Chat only";
  description: string;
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

type ModelLike = string | (Pick<Model, "providerID" | "id"> & Record<string, unknown>);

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

const NATIVE_TOOL_PROVIDER_IDS = new Set(["openai", "groq", "mistral", "openrouter", "xai", "together", "togetherai"]);
const TEXT_TOOL_PROVIDER_IDS = new Set(["nvidia", "nvidia_nim", "netmind", "netmind_nim"]);

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : undefined;
}

function coerceBoolean(value: unknown): boolean | undefined {
  if (typeof value === "boolean") {
    return value;
  }
  if (typeof value === "number" && (value === 0 || value === 1)) {
    return Boolean(value);
  }
  if (typeof value === "string") {
    const lowered = value.trim().toLowerCase();
    if (["true", "yes", "1"].includes(lowered)) return true;
    if (["false", "no", "0"].includes(lowered)) return false;
  }
  return undefined;
}

function resolveOpenCodeToolCallState(model: ModelLike): boolean | undefined {
  if (typeof model === "string") {
    return undefined;
  }
  const record = asRecord(model);
  if (!record) {
    return undefined;
  }
  const direct = coerceBoolean(record.tool_call ?? record.toolcall);
  if (direct !== undefined) {
    return direct;
  }
  const capabilities = asRecord(record.capabilities);
  if (!capabilities) {
    return undefined;
  }
  return coerceBoolean(capabilities.toolcall ?? capabilities.tool_call ?? capabilities.tools);
}

export function resolveModelToolCapability(model: ModelLike): ModelToolCapabilityLabel {
  const parsed = parseModelToken(toModelToken(model));
  const providerID = parsed?.providerID.trim().toLowerCase() ?? "";
  const toolCallState = resolveOpenCodeToolCallState(model);
  if (toolCallState === false) {
    return {
      kind: providerID ? "text_only" : "unknown",
      label: "Chat only",
      description: "OpenCode/model metadata says this model does not support tool calls.",
    };
  }
  if (toolCallState === true && providerID && !NATIVE_TOOL_PROVIDER_IDS.has(providerID) && !TEXT_TOOL_PROVIDER_IDS.has(providerID)) {
    return {
      kind: "text_tool_protocol",
      label: "Text tools",
      description: "OpenCode/model metadata says this model supports tool calls; Forge uses strict TOOL_CALLS JSON through the engine bridge.",
    };
  }
  if (NATIVE_TOOL_PROVIDER_IDS.has(providerID)) {
    return {
      kind: "native_tools",
      label: "Tools",
      description: toolCallState === true
        ? "OpenCode/model metadata says this model supports tool calls, and this connection can receive native Forge tool schemas."
        : providerID === "openai"
          ? "OpenAI API-key connections can receive native Forge tool schemas; OAuth is handled as text tools by the backend."
          : "This verified OpenAI-compatible connection can receive native Forge tool schemas.",
    };
  }
  if (TEXT_TOOL_PROVIDER_IDS.has(providerID)) {
    return {
      kind: "text_tool_protocol",
      label: "Text tools",
      description: toolCallState === true
        ? "OpenCode/model metadata says this model supports tool calls; Forge requests strict TOOL_CALLS JSON instead of native schemas."
        : "Forge can request strict TOOL_CALLS JSON, but this is not native tool calling.",
    };
  }
  return {
    kind: providerID ? "text_only" : "unknown",
    label: "Chat only",
    description: "Forge will not expect workspace tool execution from this model connection.",
  };
}

export function formatModelLabelWithToolCapability(model: ModelLike): string {
  const capability = resolveModelToolCapability(model);
  return `${formatModelLabel(model)} · ${capability.label}`;
}

export function isJuLiaSupportedProviderID(providerID: string): boolean {
  return providerID.trim().length > 0;
}

export function isJuLiaCompatibleModel(model: ModelLike): boolean {
  const parsed = parseModelToken(toModelToken(model));
  if (!parsed) {
    return false;
  }
  if (JULIA_DEPRECATED_MODEL_TOKENS.has(parsed.token.toLowerCase())) {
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
