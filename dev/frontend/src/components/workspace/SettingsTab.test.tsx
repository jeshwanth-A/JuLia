import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

const openCodeContextMock = vi.hoisted(() => ({
  state: {
    connected: true,
  },
  listAvailableProviders: vi.fn(async () => ({
    all: [
      { id: "anthropic", name: "Anthropic", env: [], models: { "claude-4": {} } },
      { id: "openai", name: "OpenAI", env: [], models: { "gpt-5": {} } },
    ],
    default: {},
    connected: ["anthropic"],
  })),
  listProviderAuthMethods: vi.fn(async () => ({
    anthropic: [{ type: "api" as const, label: "API key" }],
    openai: [{ type: "api" as const, label: "API key" }],
  })),
  connectProviderApiKey: vi.fn(async () => {}),
  disconnectProvider: vi.fn(async () => {}),
  deleteProviderCredentials: vi.fn(async () => {}),
}));

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href?: string;
  } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={typeof href === "string" ? href : ""} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    user: {
      id: "user-1",
      email: "settings@example.com",
      name: "Settings User",
    },
    isAuthenticated: true,
    loading: false,
  }),
}));

vi.mock("@/hooks/useUserProfile", () => ({
  useUserProfile: () => ({
    profile: {
      autonomy: { level: "medium", ask_before_irreversible: true },
      clarification: { frequency: "medium", prefer_infer_over_ask: false },
      communication: { response_length: "balanced" },
      validation: { mode: "propose" },
      explanation: { show_tool_usage: false },
    },
    loading: false,
    error: null,
    updateProfile: vi.fn(async () => {}),
  }),
}));

vi.mock("@/lib/api", () => ({
  getSettings: vi.fn(async () => ({})),
  getSettingsSchema: vi.fn(async () => ({ schema: [] })),
  updateSettings: vi.fn(async () => ({})),
}));

vi.mock("@/lib/utils", async () => {
  const actual = await vi.importActual<typeof import("@/lib/utils")>("@/lib/utils");
  return {
    ...actual,
    getErrorMessage: (_cause: unknown, fallback: string) => fallback,
  };
});

import { SettingsTab } from "./SettingsTab";

describe("SettingsTab — Forge-first contract", () => {
  beforeEach(() => {
    openCodeContextMock.state.connected = true;
    openCodeContextMock.listAvailableProviders.mockResolvedValue({
      all: [
        { id: "anthropic", name: "Anthropic", env: [], models: { "claude-4": {} } },
        { id: "openai", name: "OpenAI", env: [], models: { "gpt-5": {} } },
      ],
      default: {},
      connected: ["anthropic"],
    });
    openCodeContextMock.listProviderAuthMethods.mockResolvedValue({
      anthropic: [{ type: "api", label: "API key" }],
      openai: [{ type: "api", label: "API key" }],
    });
  });

  it("renders Forge-first model connection copy and factual About content", async () => {
    render(<SettingsTab />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsTitle)).toBeInTheDocument();
    });

    expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsDescription)).toBeInTheDocument();
    expect(screen.getByText(JULIA_RUNTIME_COPY.aboutSummary)).toBeInTheDocument();
    expect(screen.getByText(JULIA_RUNTIME_COPY.aboutLicense)).toBeInTheDocument();
    expect(screen.queryByText("OpenCode Providers")).not.toBeInTheDocument();
    expect(screen.queryByText("Failed to load OpenCode provider settings.")).not.toBeInTheDocument();
  });

  it("shows Forge-first offline runtime copy when the embedded runtime is unavailable", async () => {
    openCodeContextMock.state.connected = false;

    render(<SettingsTab />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsOffline)).toBeInTheDocument();
    });
  });

  it("shows Forge-first load failure copy when provider settings cannot be fetched", async () => {
    openCodeContextMock.listAvailableProviders.mockRejectedValueOnce(new Error("boom"));

    render(<SettingsTab />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsLoadFailed)).toBeInTheDocument();
    });
  });

  it("shows both disconnect and delete actions for connected model connections", async () => {
    render(<SettingsTab />);

    expect(await screen.findByRole("button", { name: "Disconnect" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
  });

  it("routes connect through the provider handler with the entered API key", async () => {
    render(<SettingsTab />);

    fireEvent.change(await screen.findByPlaceholderText("sk-..."), {
      target: { value: "nvidia-test-key" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Connect" }));

    await waitFor(() => {
      expect(openCodeContextMock.connectProviderApiKey).toHaveBeenCalledWith("anthropic", "nvidia-test-key");
    });
  });

  it("routes disconnect and delete actions through the provider handlers", async () => {
    render(<SettingsTab />);

    fireEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
    await waitFor(() => {
      expect(openCodeContextMock.disconnectProvider).toHaveBeenCalledWith("anthropic");
    });

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete connection" }));

    await waitFor(() => {
      expect(openCodeContextMock.deleteProviderCredentials).toHaveBeenCalledWith("anthropic");
    });
  });
});
