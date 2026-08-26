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
    currentModel: "nvidia/z-ai/glm5",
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
  listProviderAuthMethods: vi.fn(async (): Promise<MockAuthMethods> => ({
    nvidia: [{ type: "api" as "api" | "oauth", label: "API key" }],
    openai: [{ type: "api" as "api" | "oauth", label: "API key" }],
  })),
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
const workspaceStateMock = vi.hoisted(() => ({
  state: { autoScrollEnabled: true },
  setAutoScrollEnabled: vi.fn(),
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

vi.mock("@/components/workspace/WorkspaceStateContext", () => ({
  useWorkspaceState: () => workspaceStateMock,
}));

vi.mock("@/lib/utils", async () => {
  const actual = await vi.importActual<typeof import("@/lib/utils")>("@/lib/utils");
  return {
    ...actual,
    getErrorMessage: (_cause: unknown, fallback: string) => fallback,
  };
});

import { getSettings, updateSettings } from "@/lib/api";
import { SettingsTab } from "./SettingsTab";

const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

describe("SettingsTab — Forge-first contract", () => {
  beforeEach(() => {
    getSettingsMock.mockReset();
    getSettingsMock.mockResolvedValue({});
    updateSettingsMock.mockReset();
    updateSettingsMock.mockImplementation(async (patch) => patch);
    updateUserProfileMock.mockReset();
    workspaceStateMock.state.autoScrollEnabled = true;
    workspaceStateMock.setAutoScrollEnabled.mockReset();
    openCodeContextMock.state.connected = true;
    openCodeContextMock.state.currentModel = "nvidia/z-ai/glm5";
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

  it("shows settings load failures without trapping composer options in a loading state", async () => {
    getSettingsMock.mockRejectedValueOnce(new Error("timeout"));

    render(<SettingsTab surface="composerToggles" />);

    expect(await screen.findByText("Failed to load settings.")).toBeInTheDocument();
    expect(screen.getByText("Auto summarize old context")).toBeInTheDocument();
    expect(screen.queryByText("IRB")).not.toBeInTheDocument();
    expect(screen.queryByText("Loading settings...")).not.toBeInTheDocument();
  });

  it("shows impact-focused action policies instead of raw tool permission rows", async () => {
    getSettingsMock.mockResolvedValueOnce({
      plugin: {
        tools: {
          permissions: {
            "*": "ask",
            capture_viewport: "deny",
            list_files: "allow",
            read_file: "allow",
          },
        },
      },
    });

    render(<SettingsTab surface="forge" />);

    expect(await screen.findByRole("heading", { name: "Action Policy" })).toBeInTheDocument();
    expect(screen.getByText("Read workspace context")).toBeInTheDocument();
    expect(screen.getByText("Change workspace records")).toBeInTheDocument();
    expect(screen.queryByText("Capture viewport")).not.toBeInTheDocument();

    const workspaceWriteRow = screen.getByText("Change workspace records").closest(".settings-permission-row");
    expect(workspaceWriteRow).not.toBeNull();
    fireEvent.click(
      within(workspaceWriteRow as HTMLElement).getByRole("button", {
        name: "Set Change workspace records action policy to deny",
      }),
    );

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalled();
    });
    expect(updateSettingsMock.mock.calls.at(-1)?.[0]).toMatchObject({
      plugin: {
        tools: {
          permissions: {
            create_item: "deny",
            delete_file: "deny",
            delete_item: "deny",
            write_file: "deny",
          },
        },
      },
    });
  });

  it("shows both disconnect and delete actions for connected model connections", async () => {
    render(<SettingsTab />);

    expect(await screen.findByRole("button", { name: "Disconnect" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
  });

  it("opens the provider setup form on the active chat model provider when available", async () => {
    openCodeContextMock.state.currentModel = "openai/gpt-5";
    openCodeContextMock.listAvailableProviders.mockResolvedValue({
      all: [
        { id: "302ai", name: "302.AI", source: "custom", disconnected: false, env: [], models: { "gpt-5": {} } },
        { id: "google", name: "Google", source: "custom", disconnected: false, env: [], models: { "gemma-4-31b-it": {} } },
        { id: "openai", name: "OpenAI", source: "custom", disconnected: false, env: [], models: { "gpt-5": {} } },
      ],
      default: {},
      connected: ["google", "openai"],
    });
    openCodeContextMock.listProviderAuthMethods.mockResolvedValue({
      "302ai": [{ type: "api", label: "API key" }],
      google: [{ type: "api", label: "API key" }],
      openai: [{ type: "api", label: "API key" }],
    } satisfies MockAuthMethods);

    render(<SettingsTab surface="models" />);

    const providerSelect = await screen.findByRole("button", { name: "Provider" });
    await waitFor(() => {
      expect(providerSelect).toHaveTextContent("OpenAI");
    });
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
    const popup = {
      closed: false,
      close: vi.fn(),
      document: { title: "" },
      location: { href: "" },
      opener: null,
    } as unknown as Window;
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => popup);
    let resolveComplete: (() => void) | undefined;
    openCodeContextMock.completeProviderOAuth.mockImplementationOnce(
      () => new Promise<void>((resolve) => {
        resolveComplete = resolve;
      }),
    );
    openCodeContextMock.listProviderAuthMethods.mockResolvedValue({
      nvidia: [{ type: "api", label: "API key" }],
      openai: [{ type: "oauth", label: "ChatGPT Pro/Plus (browser)" }],
    } satisfies MockAuthMethods);

    render(<SettingsTab />);

    fireEvent.click(await screen.findByRole("button", { name: "Provider" }));
    fireEvent.click(await screen.findByRole("option", { name: /openai/i }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Provider" })).toHaveTextContent("OpenAI");
    });
    fireEvent.click(screen.getByRole("button", { name: "Continue in browser" }));

    await waitFor(() => {
      expect(openCodeContextMock.authorizeProviderOAuth).toHaveBeenCalledWith("openai", 0);
    });
    expect(openSpy).toHaveBeenCalledWith("about:blank", "_blank");
    expect(popup.location.href).toBe("https://auth.example/openai");
    expect(screen.getByRole("button", { name: "Open in this browser" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open new tab" })).toBeInTheDocument();
    resolveComplete?.();
    await waitFor(() => {
      expect(openCodeContextMock.completeProviderOAuth).toHaveBeenCalledWith("openai", 0, undefined);
    });

    openSpy.mockRestore();
  });

  it("routes disconnect and delete actions through the provider handlers", async () => {
    render(<SettingsTab />);

    fireEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
    expect(await screen.findByRole("dialog", { name: "Disconnect provider?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Disconnect provider" }));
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

    const instructions = await screen.findByLabelText("Workspace instructions");
    fireEvent.change(instructions, {
      target: { value: "Prefer small, well-explained edits." },
    });
    await waitFor(() => {
      expect(instructions).toHaveValue("Prefer small, well-explained edits.");
    });
    fireEvent.click(await screen.findByRole("button", { name: "Save workspace instructions" }));

    await waitFor(() => {
      expect(updateUserProfileMock).toHaveBeenCalledWith({
        coding_style: { extra_notes: "Prefer small, well-explained edits." },
      });
    });
  });

  it("keeps response style, transcript toggles, and workspace instructions in personalization controls", async () => {
    render(<SettingsTab surface="personalization" />);

    expect(await screen.findByLabelText("Response style")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Personalization" })).not.toBeInTheDocument();
    expect(screen.getByText("Auto-scroll to bottom on new messages")).toBeInTheDocument();
    expect(screen.getByText("Show follow-up prompt on every response")).toBeInTheDocument();
    expect(screen.getByLabelText("Workspace instructions")).toBeInTheDocument();
    expect(screen.queryByLabelText("Autonomy level")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Clarification frequency")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Validation mode")).not.toBeInTheDocument();
    expect(screen.queryByText("Ask before irreversible actions")).not.toBeInTheDocument();
    expect(screen.queryByText("Prefer inferring over asking")).not.toBeInTheDocument();
    expect(screen.queryByText("Show tool usage")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Response style"), {
      target: { value: "concise" },
    });
    await waitFor(() => {
      expect(updateUserProfileMock).toHaveBeenCalledWith({
        communication: { response_length: "concise" },
      });
    });

    fireEvent.click(screen.getByLabelText("Auto-scroll to bottom on new messages"));
    expect(workspaceStateMock.setAutoScrollEnabled).toHaveBeenCalledWith(false);

    fireEvent.click(screen.getByLabelText("Show follow-up prompt on every response"));
    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledWith({
        plugin: { loop: { show_followup_prompt: false } },
      });
    }, { timeout: 1500 });
  });

  it("does not expose retired response-control mode toggles in composer settings", async () => {
    render(<SettingsTab surface="composerToggles" />);

    expect(await screen.findByLabelText("Auto summarize old context")).toBeInTheDocument();
    expect(screen.queryByLabelText("IRB")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Show IRB")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Simple mode")).not.toBeInTheDocument();
    expect(screen.queryByText("Response Bar")).not.toBeInTheDocument();
  });

  it("routes compaction controls to the agent memory settings that runtime reads", async () => {
    render(<SettingsTab surface="compaction" />);

    fireEvent.change(await screen.findByLabelText("Auto summarize old context"), {
      target: { value: "false" },
    });

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalled();
    }, { timeout: 1500 });
    expect(updateSettingsMock.mock.calls.at(-1)?.[0]).toMatchObject({
      plugin: {
        tools: {
          compaction: { auto: false },
          summarize_memory: false,
        },
        memory: {
          strategy: "sliding_window",
        },
      },
    });

    expect(screen.queryByLabelText("Recent turns before summary")).not.toBeInTheDocument();
  });
});
