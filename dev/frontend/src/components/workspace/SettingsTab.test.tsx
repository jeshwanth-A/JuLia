import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

type MockAuthMethods = Record<string, Array<{ type: "api" | "oauth"; label: string }>>;
type MockProviderDirectory = {
  all: Array<{
    id: string;
    name: string;
    source?: "env" | "config" | "custom" | "api";
    disconnected?: boolean;
    env?: string[];
    key?: string;
    models: Record<string, unknown>;
  }>;
  default: Record<string, string>;
  connected: string[];
};

const openCodeContextMock = vi.hoisted(() => ({
  state: {
    connected: true,
  },
  refreshRuntimeConnection: vi.fn(async () => true),
  listAvailableProviders: vi.fn(async (): Promise<MockProviderDirectory> => ({
    all: [
      { id: "nvidia", name: "NVIDIA", source: "config" as const, disconnected: false, env: [], models: { "z-ai/glm5": {} } },
      { id: "openai", name: "OpenAI", source: "custom" as const, disconnected: false, env: [], models: { "gpt-5": {} } },
    ],
    default: {},
    connected: ["nvidia"],
  })),
  listProviderAuthMethods: vi.fn(async () => ({
    nvidia: [{ type: "api" as "api" | "oauth", label: "API key" }],
    openai: [{ type: "api" as "api" | "oauth", label: "API key" }],
  } satisfies MockAuthMethods)),
  connectProviderApiKey: vi.fn(async () => {}),
  reconnectProvider: vi.fn(async () => {}),
  authorizeProviderOAuth: vi.fn(async () => ({
    url: "https://auth.example/openai",
    method: "auto" as const,
    instructions: "Enter code: ABCD-EFGH",
  })),
  completeProviderOAuth: vi.fn(async () => {}),
  disconnectProvider: vi.fn(async () => {}),
  deleteProviderCredentials: vi.fn(async () => {}),
}));

const updateUserProfileMock = vi.hoisted(() => vi.fn(async () => {}));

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
      coding_style: { extra_notes: "" },
    },
    loading: false,
    error: null,
    updateProfile: updateUserProfileMock,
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
    updateUserProfileMock.mockReset();
    openCodeContextMock.state.connected = true;
    openCodeContextMock.refreshRuntimeConnection.mockReset();
    openCodeContextMock.refreshRuntimeConnection.mockResolvedValue(true);
    openCodeContextMock.listAvailableProviders.mockResolvedValue({
      all: [
        { id: "nvidia", name: "NVIDIA", source: "config", disconnected: false, env: [], models: { "z-ai/glm5": {} } },
        { id: "openai", name: "OpenAI", source: "custom", disconnected: false, env: [], models: { "gpt-5": {} } },
      ],
      default: {},
      connected: ["nvidia"],
    });
    openCodeContextMock.listProviderAuthMethods.mockResolvedValue({
      nvidia: [{ type: "api", label: "API key" }],
      openai: [{ type: "api", label: "API key" }],
    } satisfies MockAuthMethods);
    openCodeContextMock.reconnectProvider.mockReset();
    openCodeContextMock.reconnectProvider.mockResolvedValue(undefined);
    openCodeContextMock.authorizeProviderOAuth.mockReset();
    openCodeContextMock.authorizeProviderOAuth.mockResolvedValue({
      url: "https://auth.example/openai",
      method: "auto",
      instructions: "Enter code: ABCD-EFGH",
    });
    openCodeContextMock.completeProviderOAuth.mockReset();
    openCodeContextMock.completeProviderOAuth.mockResolvedValue(undefined);
  });

  it("renders Forge-first model connection copy without the old inline About card", async () => {
    render(<SettingsTab />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsTitle)).toBeInTheDocument();
    });

    expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsDescription)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "About Forge" })).not.toBeInTheDocument();
    expect(screen.queryByText("OpenCode Providers")).not.toBeInTheDocument();
    expect(screen.queryByText("Failed to load OpenCode provider settings.")).not.toBeInTheDocument();
  });

  it("shows Forge-first offline runtime copy when the embedded runtime is unavailable", async () => {
    openCodeContextMock.state.connected = false;
    openCodeContextMock.refreshRuntimeConnection.mockResolvedValue(false);

    render(<SettingsTab />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSettingsOffline)).toBeInTheDocument();
    });
  });

  it("retries the runtime connection before loading provider settings when startup is still in flight", async () => {
    openCodeContextMock.state.connected = false;
    openCodeContextMock.refreshRuntimeConnection.mockImplementation(async () => {
      openCodeContextMock.state.connected = true;
      return true;
    });

    render(<SettingsTab />);

    await waitFor(() => {
      expect(openCodeContextMock.refreshRuntimeConnection).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(screen.getByText("Connected: 1 / 1")).toBeInTheDocument();
    });
  });

  it("does not render default providers in the status list before they are connected", async () => {
    render(<SettingsTab />);

    await waitFor(() => {
      expect(screen.getByText("Connected: 1 / 1")).toBeInTheDocument();
    });

    expect(screen.queryByText("Not connected.")).not.toBeInTheDocument();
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
    fireEvent.click(screen.getAllByRole("button", { name: "Connect" })[0]);

    await waitFor(() => {
      expect(openCodeContextMock.connectProviderApiKey).toHaveBeenCalledWith("nvidia", "nvidia-test-key");
    });
  });

  it("reconnects saved disconnected connections without asking for the key again", async () => {
    openCodeContextMock.listAvailableProviders.mockResolvedValue({
      all: [
        { id: "nvidia", name: "NVIDIA", source: "custom", disconnected: true, env: [], models: { "z-ai/glm5": {} } },
        { id: "openai", name: "OpenAI", source: "custom", disconnected: false, env: [], models: { "gpt-5": {} } },
      ],
      default: {},
      connected: [],
    });

    render(<SettingsTab />);

    const row = (await screen.findByText("Saved connection available.")).closest(".route-inline");
    expect(row).not.toBeNull();
    fireEvent.click(within(row as HTMLElement).getByRole("button", { name: "Connect" }));

    await waitFor(() => {
      expect(openCodeContextMock.reconnectProvider).toHaveBeenCalledWith("nvidia");
    });
    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
  });

  it("supports browser-based OAuth connections from settings", async () => {
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);
    openCodeContextMock.listProviderAuthMethods.mockResolvedValue({
      nvidia: [{ type: "api", label: "API key" }],
      openai: [{ type: "oauth", label: "ChatGPT Pro/Plus (browser)" }],
    } satisfies MockAuthMethods);

    render(<SettingsTab />);

    fireEvent.change(await screen.findByLabelText("Provider"), {
      target: { value: "openai" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Continue in browser" }));

    await waitFor(() => {
      expect(openCodeContextMock.authorizeProviderOAuth).toHaveBeenCalledWith("openai", 0);
    });
    expect(openSpy).toHaveBeenCalledWith("https://auth.example/openai", "_blank", "noopener,noreferrer");
    await waitFor(() => {
      expect(openCodeContextMock.completeProviderOAuth).toHaveBeenCalledWith("openai", 0, undefined);
    });

    openSpy.mockRestore();
  });

  it("routes disconnect and delete actions through the provider handlers", async () => {
    render(<SettingsTab />);

    fireEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
    await waitFor(() => {
      expect(openCodeContextMock.disconnectProvider).toHaveBeenCalledWith("nvidia");
    });

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete connection" }));

    await waitFor(() => {
      expect(openCodeContextMock.deleteProviderCredentials).toHaveBeenCalledWith("nvidia");
    });
  });

  it("saves workspace instructions through the personalization profile", async () => {
    render(<SettingsTab />);

    fireEvent.change(await screen.findByLabelText("Workspace instructions"), {
      target: { value: "Prefer small, well-explained edits." },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Save workspace instructions" }));

    await waitFor(() => {
      expect(updateUserProfileMock).toHaveBeenCalledWith({
        coding_style: { extra_notes: "Prefer small, well-explained edits." },
      });
    });
  });
});
