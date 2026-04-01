import { describe, expect, it } from "vitest";

import {
  filterJuLiaCompatibleModels,
  formatModelLabel,
  isJuLiaCompatibleModel,
  JULIA_RUNTIME_COPY,
  parseModelToken,
  pickPreferredModelToken,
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

  it("filters to the current JuLia-compatible providers", () => {
    expect(
      filterJuLiaCompatibleModels([
        { id: "gpt-5.4", providerID: "codex-lb" },
        { id: "gemini-2.5-pro", providerID: "google" },
        { id: "openai/gpt-oss-120b", providerID: "nvidia" },
      ]),
    ).toEqual([
      { id: "gpt-5.4", providerID: "codex-lb" },
      { id: "openai/gpt-oss-120b", providerID: "nvidia" },
    ]);
    expect(isJuLiaCompatibleModel("google/gemini-2.5-pro")).toBe(false);
  });

  it("prefers the default JuLia model when available", () => {
    expect(
      pickPreferredModelToken(
        ["nvidia/openai/gpt-oss-120b", "codex-lb/gpt-5.4"],
        "",
      ),
    ).toBe("codex-lb/gpt-5.4");
  });
});

describe("juliaRuntime — JuLia-first contract assertions", () => {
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
    "aboutSummary",
    "aboutLicense",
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
  ] as const;

  it("all static copy strings reference JuLia, not OpenCode as a user-facing product", () => {
    for (const key of PUBLIC_COPY_KEYS) {
      const value = JULIA_RUNTIME_COPY[key];
      if (typeof value !== "string") continue;
      expect(value).not.toMatch(/\bOpenCode\s+(connected|disconnected|online|offline|engine|providers)\b/i);
    }
  });

  it("connection labels contain JuLia", () => {
    expect(JULIA_RUNTIME_COPY.runtimeConnected).toContain("JuLia");
    expect(JULIA_RUNTIME_COPY.runtimeDisconnected).toContain("JuLia");
  });

  it("provider setup copy references JuLia, not OpenCode", () => {
    expect(JULIA_RUNTIME_COPY.providerSetupTitle).toContain("JuLia");
    expect(JULIA_RUNTIME_COPY.providerSetupDescription).toContain("JuLia");
    expect(JULIA_RUNTIME_COPY.providerSetupDescription).not.toMatch(/OpenCode is online/i);
  });

  it("settings offline copy references JuLia runtime, not OpenCode engine", () => {
    expect(JULIA_RUNTIME_COPY.providerSettingsOffline).toContain("JuLia");
    expect(JULIA_RUNTIME_COPY.providerSettingsOffline).not.toMatch(/OpenCode engine/i);
  });

  it("dynamic copy factories produce JuLia-first messages", () => {
    const unsupported = JULIA_RUNTIME_COPY.chatModelUnsupported("google/gemini-3-pro");
    expect(unsupported).toContain("JuLia");
    expect(unsupported).not.toMatch(/\bOpenCode\b/i);

    const healthFailed = JULIA_RUNTIME_COPY.runtimeHealthCheckFailed(503);
    expect(healthFailed).toContain("JuLia");

    const webOnly = JULIA_RUNTIME_COPY.webOnlyCommand("init");
    expect(webOnly).not.toMatch(/\bOpenCode\b.*product/i);
  });
});
