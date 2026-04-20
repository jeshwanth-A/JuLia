import { describe, expect, it } from "vitest";

import {
  filterJuLiaCompatibleProviders,
  filterJuLiaCompatibleModels,
  formatModelLabel,
  isJuLiaCompatibleModel,
  isJuLiaSupportedProviderID,
  JULIA_RUNTIME_COPY,
  parseModelToken,
  pickPreferredModelToken,
  resolveJuLiaProviderConnectionState,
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

  it("filters to the current Forge-compatible providers", () => {
    expect(
      filterJuLiaCompatibleModels([
        { id: "gpt-5", providerID: "openai" },
        { id: "gemini-2.5-pro", providerID: "google" },
        { id: "openai/gpt-oss-120b", providerID: "nvidia" },
      ]),
    ).toEqual([
      { id: "gpt-5", providerID: "openai" },
      { id: "openai/gpt-oss-120b", providerID: "nvidia" },
    ]);
    expect(isJuLiaCompatibleModel("google/gemini-2.5-pro")).toBe(false);
  });

  it("filters Forge-compatible provider entries", () => {
    expect(
      filterJuLiaCompatibleProviders([
        { id: "openai", name: "OpenAI" },
        { id: "nvidia", name: "NVIDIA" },
        { id: "nvidia 2", name: "NVIDIA 2" },
        { id: "anthropic", name: "Anthropic" },
      ]),
    ).toEqual([
      { id: "openai", name: "OpenAI" },
      { id: "nvidia", name: "NVIDIA" },
      { id: "nvidia 2", name: "NVIDIA 2" },
    ]);
    expect(isJuLiaSupportedProviderID("openai")).toBe(true);
    expect(isJuLiaSupportedProviderID("nvidia 2")).toBe(true);
    expect(isJuLiaSupportedProviderID("anthropic")).toBe(false);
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
      detail: "Saved in Forge settings.",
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
    "runtimeSkills",
    "runtimeInventory",
    "providerSelectionRequired",
    "providerAuthMethodRequired",
    "providerApiKeyRequired",
    "providerOAuthCodeRequired",
  ] as const satisfies readonly (keyof typeof JULIA_RUNTIME_COPY)[];

  it("all static copy strings reference Forge, not OpenCode as a user-facing product", () => {
    for (const key of PUBLIC_COPY_KEYS) {
      const value = JULIA_RUNTIME_COPY[key];
      if (typeof value !== "string") continue;
      expect(value).not.toMatch(/\bOpenCode\s+(connected|disconnected|online|offline|engine|providers)\b/i);
    }
  });

  it("connection labels contain Forge", () => {
    expect(JULIA_RUNTIME_COPY.runtimeConnected).toContain("Forge");
    expect(JULIA_RUNTIME_COPY.runtimeDisconnected).toContain("Forge");
  });

  it("provider setup copy references Forge, not OpenCode", () => {
    expect(JULIA_RUNTIME_COPY.providerSetupTitle).toContain("Forge");
    expect(JULIA_RUNTIME_COPY.providerSetupDescription).toContain("Forge");
    expect(JULIA_RUNTIME_COPY.providerSetupDescription).not.toMatch(/OpenCode is online/i);
  });

  it("settings offline copy references Forge runtime, not OpenCode engine", () => {
    expect(JULIA_RUNTIME_COPY.providerSettingsOffline).toContain("Forge");
    expect(JULIA_RUNTIME_COPY.providerSettingsOffline).not.toMatch(/OpenCode engine/i);
  });

  it("dynamic copy factories produce Forge-first messages", () => {
    const unsupported = JULIA_RUNTIME_COPY.chatModelUnsupported("google/gemini-3-pro");
    expect(unsupported).toContain("Forge");
    expect(unsupported).not.toMatch(/\bOpenCode\b/i);

    const healthFailed = JULIA_RUNTIME_COPY.runtimeHealthCheckFailed(503);
    expect(healthFailed).toContain("Forge");

    const webOnly = JULIA_RUNTIME_COPY.webOnlyCommand("init");
    expect(webOnly).not.toMatch(/\bOpenCode\b.*product/i);
  });
});
