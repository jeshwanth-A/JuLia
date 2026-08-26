import { describe, expect, it } from "vitest";

import {
  filterJuLiaCompatibleProviders,
  filterJuLiaCompatibleModels,
  formatModelLabel,
  formatModelLabelWithToolCapability,
  isJuLiaCompatibleModel,
  isJuLiaSupportedProviderID,
  JULIA_RUNTIME_COPY,
  parseModelToken,
  pickPreferredModelToken,
  resolveJuLiaProviderConnectionState,
  resolveModelToolCapability,
} from "./juliaRuntime";

describe("juliaRuntime", () => {
  it("parses provider tokens with nested model ids", () => {
    expect(parseModelToken("nvidia/openai/gpt-oss-120b")).toEqual({
      token: "nvidia/openai/gpt-oss-120b",
      providerID: "nvidia",
      modelID: "openai/gpt-oss-120b",
    });
  });

  it("formats model labels with provider display names", () => {
    expect(formatModelLabel("nvidia/openai/gpt-oss-120b")).toBe("openai/gpt-oss-120b · NVIDIA");
  });

  it("keeps engine-advertised providers as Forge-compatible models", () => {
    expect(
      filterJuLiaCompatibleModels([
        { id: "gpt-5", providerID: "openai" },
        { id: "gemini-2.5-pro", providerID: "google" },
        { id: "claude-sonnet-4-5", providerID: "anthropic" },
        { id: "openai/gpt-oss-120b", providerID: "nvidia" },
        { id: "llama-3.3-70b-versatile", providerID: "groq" },
        { id: "mistral-large-latest", providerID: "mistral" },
        { id: "openai/gpt-4o-mini", providerID: "openrouter" },
        { id: "grok-4", providerID: "xai" },
        { id: "meta-llama/Llama-3.3-70B-Instruct-Turbo", providerID: "together" },
        { id: "meta-llama/Llama-3.3-70B-Instruct-Turbo", providerID: "togetherai" },
        { id: "anthropic.claude-sonnet-4-5-v1:0", providerID: "amazon-bedrock" },
        { id: "minimaxai/minimax-m2", providerID: "nvidia" },
        { id: "minimaxai/minimax-m2.7", providerID: "nvidia" },
      ]),
    ).toEqual([
      { id: "gpt-5", providerID: "openai" },
      { id: "gemini-2.5-pro", providerID: "google" },
      { id: "claude-sonnet-4-5", providerID: "anthropic" },
      { id: "openai/gpt-oss-120b", providerID: "nvidia" },
      { id: "llama-3.3-70b-versatile", providerID: "groq" },
      { id: "mistral-large-latest", providerID: "mistral" },
      { id: "openai/gpt-4o-mini", providerID: "openrouter" },
      { id: "grok-4", providerID: "xai" },
      { id: "meta-llama/Llama-3.3-70B-Instruct-Turbo", providerID: "together" },
      { id: "meta-llama/Llama-3.3-70B-Instruct-Turbo", providerID: "togetherai" },
      { id: "anthropic.claude-sonnet-4-5-v1:0", providerID: "amazon-bedrock" },
      { id: "minimaxai/minimax-m2.7", providerID: "nvidia" },
    ]);
    expect(isJuLiaCompatibleModel("google/gemini-2.5-pro")).toBe(true);
    expect(isJuLiaCompatibleModel("anthropic/claude-sonnet-4-5")).toBe(true);
    expect(isJuLiaCompatibleModel("amazon-bedrock/anthropic.claude-sonnet-4-5-v1:0")).toBe(true);
    expect(isJuLiaCompatibleModel("nvidia/minimaxai/minimax-m2")).toBe(false);
  });

  it("labels model tool execution capability", () => {
    expect(formatModelLabelWithToolCapability("openai/gpt-5")).toBe("gpt-5 · OpenAI · Tools");
    expect(resolveModelToolCapability("nvidia/google/gemma-4-31b-it").label).toBe("Text tools");
    expect(resolveModelToolCapability("google/gemini-2.5-pro").label).toBe("Chat only");
    expect(
      resolveModelToolCapability({
        providerID: "google",
        id: "gemini-2.5-pro",
        capabilities: { toolcall: true },
      }).label,
    ).toBe("Text tools");
    expect(
      resolveModelToolCapability({
        providerID: "anthropic",
        id: "claude-haiku",
        tool_call: false,
      }).label,
    ).toBe("Chat only");
    expect(
      formatModelLabelWithToolCapability({
        providerID: "openai",
        id: "gpt-5",
        capabilities: { toolcall: true },
      }),
    ).toBe("gpt-5 · OpenAI · Tools");
  });

  it("keeps engine-advertised provider entries", () => {
    expect(
      filterJuLiaCompatibleProviders([
        { id: "openai", name: "OpenAI" },
        { id: "nvidia", name: "NVIDIA" },
        { id: "nvidia 2", name: "NVIDIA 2" },
        { id: "groq", name: "Groq" },
        { id: "mistral", name: "Mistral" },
        { id: "openrouter", name: "OpenRouter" },
        { id: "xai", name: "xAI" },
        { id: "together", name: "Together" },
        { id: "anthropic", name: "Anthropic" },
        { id: "amazon-bedrock", name: "Amazon Bedrock" },
        { id: "", name: "Empty" },
      ]),
    ).toEqual([
      { id: "openai", name: "OpenAI" },
      { id: "nvidia", name: "NVIDIA" },
      { id: "nvidia 2", name: "NVIDIA 2" },
      { id: "groq", name: "Groq" },
      { id: "mistral", name: "Mistral" },
      { id: "openrouter", name: "OpenRouter" },
      { id: "xai", name: "xAI" },
      { id: "together", name: "Together" },
      { id: "anthropic", name: "Anthropic" },
      { id: "amazon-bedrock", name: "Amazon Bedrock" },
    ]);
    expect(isJuLiaSupportedProviderID("openai")).toBe(true);
    expect(isJuLiaSupportedProviderID("nvidia 2")).toBe(true);
    expect(isJuLiaSupportedProviderID("openrouter")).toBe(true);
    expect(isJuLiaSupportedProviderID("together")).toBe(true);
    expect(isJuLiaSupportedProviderID("anthropic")).toBe(true);
    expect(isJuLiaSupportedProviderID("sap-ai-core")).toBe(true);
    expect(isJuLiaSupportedProviderID("")).toBe(false);
  });

  it("prefers the default Forge model when available", () => {
    expect(
      pickPreferredModelToken(
        ["nvidia/openai/gpt-oss-120b", "openai/gpt-5"],
        "",
      ),
    ).toBe("openai/gpt-5");
  });

  it("distinguishes manageable and external provider connections", () => {
    expect(
      resolveJuLiaProviderConnectionState(
        { id: "nvidia", name: "NVIDIA", source: "api", key: "nvapi-test" },
        new Set<string>(),
      ),
    ).toEqual({
      connected: true,
      manageable: true,
      detail: "Saved in Fora settings.",
    });

    expect(
      resolveJuLiaProviderConnectionState(
        { id: "openai", name: "OpenAI", source: "custom" },
        new Set<string>(["openai"]),
        1,
      ),
    ).toEqual({
      connected: true,
      manageable: true,
      detail: "Saved connection.",
    });

    expect(
      resolveJuLiaProviderConnectionState(
        { id: "nvidia", name: "NVIDIA", source: "config" },
        new Set<string>(["nvidia"]),
        0,
      ),
    ).toEqual({
      connected: true,
      manageable: true,
      detail: "Saved connection.",
    });

    expect(
      resolveJuLiaProviderConnectionState(
        { id: "nvidia", name: "NVIDIA", source: "custom", disconnected: true },
        new Set<string>(),
        1,
      ),
    ).toEqual({
      connected: false,
      manageable: true,
      detail: "Saved connection available.",
    });
  });
});

describe("juliaRuntime — Forge-first contract assertions", () => {
  const PUBLIC_COPY_KEYS = [
    "runtimeConnected",
    "runtimeDisconnected",
    "runtimeOffline",
    "runtimeGeneratingDetail",
    "agentAnalyzingDetail",
    "providerSetupTitle",
    "providerSetupDescription",
    "providerSetupContinueError",
    "providerSetupLoading",
    "providerSetupLoadFailed",
    "providerSetupOauthFailed",
    "providerSettingsOffline",
    "providerSettingsLoadFailed",
    "providerSettingsTitle",
    "providerSettingsDescription",
    "providerSettingsEmpty",
    "providerSettingsConnectHint",
    "providerSettingsNoAuthMethod",
    "providerSettingsChatOauthOnly",
    "shellOffline",
    "helpText",
    "chatModelRequired",
    "sessionTitleUpdateFailed",
    "sessionsListFailed",
    "sessionCreateFailed",
    "sessionLoadFailed",
    "sessionDeleteFailed",
    "sessionMessagesLoadFailed",
    "sessionPromptFailed",
    "sessionCommandFailed",
    "sessionShellFailed",
    "agentsListFailed",
    "modelProvidersListFailed",
    "runtimeConfigLoadFailed",
    "runtimeConfigUpdateFailed",
    "runtimeToolIdsListFailed",
    "runtimeToolsListFailed",
    "runtimeFileSearchFailed",
    "permissionReplyFailed",
    "sessionRevertFailed",
    "sessionUnrevertFailed",
    "sessionAbortFailed",
    "sessionShareFailed",
    "sessionUnshareFailed",
    "sessionCompactFailed",
    "providersListFailed",
    "providerAuthLoadFailed",
    "noActiveSession",
    "sessionError",
    "runtimeInitializeFailed",
    "runtimeStreamDisconnected",
    "runtimeStreamConnectFailed",
    "connectRuntimeProvider",
    "runtimeInventory",
    "providerSelectionRequired",
    "providerAuthMethodRequired",
    "providerApiKeyRequired",
    "providerOAuthCodeRequired",
  ] as const satisfies readonly (keyof typeof JULIA_RUNTIME_COPY)[];

  it("all static copy strings do not advertise OpenCode as a user-facing product", () => {
    for (const key of PUBLIC_COPY_KEYS) {
      const value = JULIA_RUNTIME_COPY[key];
      if (typeof value !== "string") continue;
      expect(value).not.toMatch(/\bOpenCode\s+(connected|disconnected|online|offline|engine|providers)\b/i);
    }
  });

  it("connection labels contain Fora", () => {
    expect(JULIA_RUNTIME_COPY.runtimeConnected).toContain("Fora");
    expect(JULIA_RUNTIME_COPY.runtimeDisconnected).toContain("Fora");
  });

  it("provider setup copy references Fora, not OpenCode", () => {
    expect(JULIA_RUNTIME_COPY.providerSetupTitle).toContain("Fora");
    expect(JULIA_RUNTIME_COPY.providerSetupDescription).toContain("Fora");
    expect(JULIA_RUNTIME_COPY.providerSetupDescription).not.toMatch(/OpenCode is online/i);
  });

  it("help text advertises the draw slash command", () => {
    expect(JULIA_RUNTIME_COPY.helpText).toContain("/draw");
  });

  it("settings offline copy references Fora runtime, not OpenCode engine", () => {
    expect(JULIA_RUNTIME_COPY.providerSettingsOffline).toContain("Fora");
    expect(JULIA_RUNTIME_COPY.providerSettingsOffline).not.toMatch(/OpenCode engine/i);
  });

  it("dynamic copy factories produce Fora-first messages", () => {
    const unsupported = JULIA_RUNTIME_COPY.chatModelUnsupported("google/gemini-3-pro");
    expect(unsupported).toContain("Fora");
    expect(unsupported).toContain("embedded runtime");
    expect(unsupported).not.toMatch(/\bOpenCode\b/i);

    const healthFailed = JULIA_RUNTIME_COPY.runtimeHealthCheckFailed(503);
    expect(healthFailed).toContain("Fora");

    const webOnly = JULIA_RUNTIME_COPY.webOnlyCommand("init");
    expect(webOnly).not.toMatch(/\bOpenCode\b.*product/i);
  });
});
