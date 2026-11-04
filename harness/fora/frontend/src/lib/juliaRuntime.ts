"use client";

import type { Model } from "@/types/opencode";

export const JULIA_DEFAULT_AGENT = "build";
export const JULIA_DEFAULT_MODEL = "openai/gpt-5";
export const JULIA_DEFAULT_VARIANT = "medium";
// Kept as a preferred/display-family list for legacy imports. Fora chat now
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
  runtimeConnected: "Fora runtime connected",
  runtimeDisconnected: "Fora runtime disconnected",
  runtimeOffline: "The Fora runtime is offline.",
  runtimeGeneratingDetail: "The embedded runtime is generating a response.",
  agentAnalyzingDetail: "Fora is analyzing your request.",
  providerSetupTitle: "Connect a Fora model connection",
  providerSetupDescription:
    "The Fora runtime is online, but no model connection is ready yet. Connect any provider from the embedded runtime to enable chat, slash commands, and file-aware prompts.",
  providerSetupContinueError: "Select a provider to continue.",
  providerAlreadyConnected: (providerName: string) => `${providerName} is already connected.`,
  providerSelectionRequired: "Select a provider.",
  providerAuthMethodRequired: "Select a provider and auth method.",
  providerApiKeyRequired: "API key is required.",
  providerOAuthCodeRequired: "Paste the authorization code from your provider.",
  providerSetupLoading: "Loading available model connections...",
  providerSetupLoadFailed: "Failed to load Fora model connections.",
  providerSetupOauthFailed: "Failed to start the provider connection flow.",
  providerSettingsOffline:
    "The Fora runtime is offline. Ensure the Fora API is running and wait a few seconds for the embedded runtime to start.",
  providerSettingsLoadFailed: "Failed to load Fora model connection settings.",
  providerSettingsDeleteFailed: "Failed to delete the saved Fora model connection.",
  providerSettingsTitle: "Model Connections",
  providerSettingsDescription:
    "Connect providers for Fora chat models (/, @, #). The Fora API auto-starts the embedded runtime in local dev.",
  providerSettingsEmpty: "No model connections are connected yet.",
  providerSettingsConnectHint: "Use Connect after entering details above.",
  providerSettingsNoAuthMethod: "No auth method is available for this provider.",
  providerSettingsChatOauthOnly: "OAuth setup is available from the model connection dialog in chat.",
  shellOffline: "The Fora runtime is offline. Shell commands require the embedded runtime.",
  helpText:
    "Slash commands: /new /sessions /model /models /draw /export /mcps /status /settings /forge /compact /show-steps /share /undo /redo /thinking /toggle-thinking.",
  webOnlyCommand: (command: string) => `/${command} is available in the embedded runtime TUI, not Fora web.`,
  chatModelRequired: "Connect a Fora-compatible model connection before using Fora chat.",
  chatModelUnsupported: (modelToken: string) =>
    `Fora chat can use provider/model connections advertised by the embedded runtime. The selected model connection (${modelToken}) is not available for Fora chat.`,
  sessionTitleUpdateFailed: "Failed to update the Fora session title.",
  sessionsListFailed: "Failed to list Fora runtime sessions.",
  sessionStatusFailed: "Failed to load Fora runtime session status.",
  sessionCreateFailed: "Failed to create a Fora runtime session.",
  sessionForkFailed: "Failed to start a Fora thread from that message.",
  sessionLoadFailed: "Failed to load the Fora runtime session.",
  sessionDeleteFailed: "Failed to delete the Fora runtime session.",
  sessionMessagesLoadFailed: "Failed to load Fora runtime messages.",
  sessionPromptFailed: "Failed to send the Fora runtime prompt.",
  sessionCommandFailed: "Failed to execute the Fora runtime command.",
  sessionShellFailed: "Failed to execute the Fora runtime shell command.",
  agentsListFailed: "Failed to list Fora runtime agents.",
  modelProvidersListFailed: "Failed to list Fora model providers.",
  runtimeConfigLoadFailed: "Failed to load Fora runtime configuration.",
  runtimeConfigUpdateFailed: "Failed to update Fora runtime configuration.",
  runtimeToolIdsListFailed: "Failed to list Fora runtime tool IDs.",
  runtimeToolsListFailed: "Failed to list Fora runtime tools.",
  runtimeFileSearchFailed: "Failed to search Fora runtime files.",
  permissionReplyFailed: "Failed to submit the Fora permission response.",
  sessionRevertFailed: "Failed to revert the Fora runtime session.",
  sessionUnrevertFailed: "Failed to restore the Fora runtime session.",
  sessionAbortFailed: "Failed to abort the Fora runtime session.",
  sessionShareFailed: "Failed to share the Fora session.",
  sessionUnshareFailed: "Failed to unshare the Fora session.",
  sessionCompactFailed: "Failed to compact the Fora session.",
  providersListFailed: "Failed to list Fora model connections.",
  providerAuthLoadFailed: "Failed to load model connection methods.",
  runtimeHealthCheckFailed: (status: number) => `Fora runtime health check failed (${status}).`,
  noActiveSession: "No active Fora runtime session.",
  sessionError: "Fora runtime session error.",
  runtimeInitializeFailed: "Failed to initialize the Fora runtime state.",
  runtimeStreamDisconnected: "Fora runtime event stream disconnected.",
  runtimeStreamConnectFailed: "Failed to connect the Fora runtime event stream.",
  connectRuntimeProvider: "Connect a model provider to the Fora runtime.",
  runtimeInventory: "Open Fora runtime inventory.",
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
    const label = Object.prototype.hasOwnProperty.call(PROVIDER_LABELS, family)
      ? PROVIDER_LABELS[family]
      : humanizeToken(family);
    return suffix ? `${label} ${humanizeToken(suffix)}` : label;
  }
  const key = token.toLowerCase();
  return Object.prototype.hasOwnProperty.call(PROVIDER_LABELS, key)
    ? PROVIDER_LABELS[key]
    : humanizeToken(token);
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
  const direct = coerceBoolean(record.tool_call) ?? coerceBoolean(record.toolcall);
  if (direct !== undefined) {
    return direct;
  }
  const capabilities = asRecord(record.capabilities);
  if (!capabilities) {
    return undefined;
  }
  return coerceBoolean(capabilities.toolcall)
    ?? coerceBoolean(capabilities.tool_call)
    ?? coerceBoolean(capabilities.tools);
}

export function resolveModelToolCapability(model: ModelLike): ModelToolCapabilityLabel {
  const parsed = parseModelToken(toModelToken(model));
  const providerID = parsed?.providerID.trim().toLowerCase() ?? "";
  const providerFamily = resolveJuLiaProviderFamily(parsed?.providerID ?? "") ?? providerID;
  const toolCallState = resolveOpenCodeToolCallState(model);
  if (toolCallState === false) {
    return {
      kind: providerID ? "text_only" : "unknown",
      label: "Chat only",
      description: "OpenCode/model metadata says this model does not support tool calls.",
    };
  }
  if (toolCallState === true && providerID && !NATIVE_TOOL_PROVIDER_IDS.has(providerFamily) && !TEXT_TOOL_PROVIDER_IDS.has(providerFamily)) {
    return {
      kind: "text_tool_protocol",
      label: "Text tools",
      description: "OpenCode/model metadata says this model supports tool calls; Fora uses strict TOOL_CALLS JSON through the engine bridge.",
    };
  }
  if (NATIVE_TOOL_PROVIDER_IDS.has(providerFamily)) {
    return {
      kind: "native_tools",
      label: "Tools",
      description: toolCallState === true
        ? "OpenCode/model metadata says this model supports tool calls, and this connection can receive native Fora tool schemas."
          : providerFamily === "openai"
          ? "OpenAI API-key connections can receive native Fora tool schemas; OAuth is handled as text tools by the backend."
          : "This verified OpenAI-compatible connection can receive native Fora tool schemas.",
    };
  }
  if (TEXT_TOOL_PROVIDER_IDS.has(providerFamily)) {
    return {
      kind: "text_tool_protocol",
      label: "Text tools",
      description: toolCallState === true
        ? "OpenCode/model metadata says this model supports tool calls; Fora requests strict TOOL_CALLS JSON instead of native schemas."
        : "Fora can request strict TOOL_CALLS JSON, but this is not native tool calling.",
    };
  }
  return {
    kind: providerID ? "text_only" : "unknown",
    label: "Chat only",
    description: "Fora will not expect workspace tool execution from this model connection.",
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
        detail: "Saved in Fora settings.",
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
      detail: "Saved in Fora settings.",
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
