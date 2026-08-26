import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

type MockAuthMethods = Record<string, Array<{ type: "api" | "oauth"; label: string }>>;
type MockProviderDirectory = {
  all: Array<{
    id: string;
    name: string;
    source?: "env" | "config" | "custom" | "api";
    disconnected?: boolean;
    key?: string;
    models: Record<string, unknown>;
  }>;
  default: Record<string, string>;
  connected: string[];
};

const openCodeContextMock = vi.hoisted(() => ({
  listAvailableProviders: vi.fn(async (): Promise<MockProviderDirectory> => ({
    all: [
      { id: "nvidia", name: "NVIDIA", source: "config" as const, disconnected: false, models: { "z-ai/glm5": {} } },
      { id: "openai", name: "OpenAI", source: "custom" as const, disconnected: false, models: { "gpt-5": {} } },
    ],
    default: {},
    connected: ["nvidia"],
  })),
  listProviderAuthMethods: vi.fn(async () => ({
    nvidia: [{ type: "api" as "api" | "oauth", label: "API key" }],
    openai: [{ type: "api" as "api" | "oauth", label: "API key" }],
  } satisfies MockAuthMethods)),
  connectProviderApiKey: vi.fn(),
  reconnectProvider: vi.fn(async () => {}),
  authorizeProviderOAuth: vi.fn(async () => ({
    url: "https://auth.example/openai",
    method: "auto" as const,
    instructions: "Enter code: ABCD-EFGH",
  })),
  completeProviderOAuth: vi.fn(async () => {}),
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/lib/utils", () => ({
  getErrorMessage: (_cause: unknown, fallback: string) => fallback,
}));

import { ProviderSetupDialog } from "./ProviderSetupDialog";

describe("ProviderSetupDialog — Forge-first contract", () => {
  beforeEach(() => {
    openCodeContextMock.reconnectProvider.mockReset();
    openCodeContextMock.reconnectProvider.mockResolvedValue(undefined);
  });

  it("renders Forge-first title and description, not OpenCode branding", async () => {
    render(<ProviderSetupDialog onDismiss={vi.fn()} onOpenSettings={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSetupTitle)).toBeInTheDocument();
    });

    expect(screen.getByText(JULIA_RUNTIME_COPY.providerSetupDescription)).toBeInTheDocument();
    expect(screen.queryByText(/OpenCode is online/i)).not.toBeInTheDocument();
  });

  it("uses Forge-first loading text", async () => {
    render(<ProviderSetupDialog onDismiss={vi.fn()} onOpenSettings={vi.fn()} />);

    // The loading text should appear briefly before data loads
    expect(screen.getByText(JULIA_RUNTIME_COPY.providerSetupLoading)).toBeInTheDocument();
    await screen.findByText("NVIDIA");
  });

  it("renders provider choices after loading without OpenCode product framing", async () => {
    render(<ProviderSetupDialog onDismiss={vi.fn()} onOpenSettings={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText("NVIDIA")).toBeInTheDocument();
    });

    expect(screen.getByText("OpenAI")).toBeInTheDocument();
    expect(screen.queryByText("Anthropic")).not.toBeInTheDocument();

    // There should be no user-facing text framing OpenCode as the end-user product
    const dialogContainer = screen.getByText(JULIA_RUNTIME_COPY.providerSetupTitle).closest("div");
    const visibleText = dialogContainer?.textContent ?? "";
    expect(visibleText).not.toMatch(/OpenCode\s+(is\s+online|providers|engine)/i);
  });

  it("shows Forge-first error copy when load fails", async () => {
    openCodeContextMock.listAvailableProviders.mockRejectedValueOnce(new Error("Network error"));

    render(<ProviderSetupDialog onDismiss={vi.fn()} onOpenSettings={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText(JULIA_RUNTIME_COPY.providerSetupLoadFailed)).toBeInTheDocument();
    });
  });

  it("auto-completes browser OAuth methods without a second manual confirmation", async () => {
    const popup = {
      closed: false,
      close: vi.fn(),
      document: { title: "" },
      location: { href: "" },
      opener: null,
    } as unknown as Window;
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => popup);
    openCodeContextMock.listProviderAuthMethods.mockResolvedValueOnce({
      nvidia: [{ type: "api", label: "API key" }],
      openai: [{ type: "oauth", label: "ChatGPT Pro/Plus (browser)" }],
    } satisfies MockAuthMethods);
    const onDismiss = vi.fn();

    render(<ProviderSetupDialog onDismiss={onDismiss} onOpenSettings={vi.fn()} />);

    const openAiCard = (await screen.findByText("OpenAI")).closest("button");
    expect(openAiCard).not.toBeNull();
    fireEvent.click(openAiCard!);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    fireEvent.click(await screen.findByRole("button", { name: "ChatGPT Pro/Plus (browser)" }));

    await waitFor(() => {
      expect(openCodeContextMock.authorizeProviderOAuth).toHaveBeenCalledWith("openai", 0);
    });
    expect(openSpy).toHaveBeenCalledWith("about:blank", "_blank");
    expect(popup.location.href).toBe("https://auth.example/openai");
    await waitFor(() => {
      expect(openCodeContextMock.completeProviderOAuth).toHaveBeenCalledWith("openai", 0, undefined);
      expect(onDismiss).toHaveBeenCalled();
    });

    openSpy.mockRestore();
  });

  it("reconnects a saved disconnected provider directly from the chooser", async () => {
    openCodeContextMock.listAvailableProviders.mockResolvedValueOnce({
      all: [
        { id: "nvidia", name: "NVIDIA", source: "custom", disconnected: true, models: { "z-ai/glm5": {} } },
        { id: "openai", name: "OpenAI", source: "custom", models: { "gpt-5": {} } },
      ],
      default: {},
      connected: [],
    });
    const onDismiss = vi.fn();

    render(<ProviderSetupDialog onDismiss={onDismiss} onOpenSettings={vi.fn()} />);

    const nvidiaCard = (await screen.findByText("NVIDIA")).closest("button");
    expect(nvidiaCard).not.toBeNull();
    fireEvent.click(nvidiaCard!);
    fireEvent.click(screen.getByRole("button", { name: "Connect" }));

    await waitFor(() => {
      expect(openCodeContextMock.reconnectProvider).toHaveBeenCalledWith("nvidia");
      expect(onDismiss).toHaveBeenCalled();
    });
  });
});
