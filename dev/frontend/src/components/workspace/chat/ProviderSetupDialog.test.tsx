import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

const openCodeContextMock = vi.hoisted(() => ({
  listAvailableProviders: vi.fn(async () => ({
    all: [
      { id: "anthropic", name: "Anthropic", models: { "claude-4": {} } },
      { id: "openai", name: "OpenAI", models: { "gpt-5": {} } },
    ],
    connected: ["anthropic"],
  })),
  listProviderAuthMethods: vi.fn(async () => ({
    anthropic: [{ type: "api" as const, label: "API key" }],
    openai: [{ type: "api" as const, label: "API key" }],
  })),
  connectProviderApiKey: vi.fn(),
  authorizeProviderOAuth: vi.fn(),
  completeProviderOAuth: vi.fn(),
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/lib/utils", () => ({
  getErrorMessage: (_cause: unknown, fallback: string) => fallback,
}));

import { ProviderSetupDialog } from "./ProviderSetupDialog";

describe("ProviderSetupDialog — Forge-first contract", () => {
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
    await screen.findByText("Anthropic");
  });

  it("renders provider choices after loading without OpenCode product framing", async () => {
    render(<ProviderSetupDialog onDismiss={vi.fn()} onOpenSettings={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText("Anthropic")).toBeInTheDocument();
    });

    expect(screen.getByText("OpenAI")).toBeInTheDocument();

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
});
