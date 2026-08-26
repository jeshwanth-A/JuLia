import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

const setActionLogsOverlayOpenMock = vi.hoisted(() => vi.fn());

const openCodeContextMock = vi.hoisted(() => ({
  state: {
    connected: true,
    error: null,
    messages: [] as Array<{ id: string }>,
    parts: new Map<string, Array<{ type: string; tokens?: { input: number; output: number } }>>(),
    streaming: false,
    currentAgent: "build",
    currentModel: "openai/gpt-5",
    currentVariant: "medium",
    agents: [{ name: "build" }, { name: "plan" }],
    models: [{ id: "gpt-5", providerID: "openai" }],
    supportedModels: [{ id: "gpt-5", providerID: "openai" }],
    sessions: [{ id: "session-1", title: "Test Session" }],
    session: { id: "session-1", title: "Test Session" },
    needsProviderSetup: false,
  },
  selectSession: vi.fn(),
  createSession: vi.fn(),
  updateSessionTitle: vi.fn(),
  setCurrentAgent: vi.fn(),
  setCurrentModel: vi.fn(),
  setCurrentVariant: vi.fn(),
  abortSession: vi.fn(),
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/hooks/useBrainStatus", () => ({
  useBrainStatus: () => ({
    brainStatus: {
      brain_id: "brain-test",
      mode: "embedded",
      connection_state: "connected",
      label: "Test brain",
    },
    loading: false,
  }),
}));

vi.mock("../WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    setActionLogsOverlayOpen: setActionLogsOverlayOpenMock,
  }),
}));

import { AgentStatusBar } from "./AgentStatusBar";

describe("AgentStatusBar — Forge-first contract", () => {
  it("renders Forge runtime connected label when engine is online", () => {
    openCodeContextMock.state.connected = true;
    render(<AgentStatusBar />);

    expect(screen.getByText(JULIA_RUNTIME_COPY.runtimeConnected)).toBeInTheDocument();
    expect(screen.queryByText(/OpenCode/i)).not.toBeInTheDocument();
  });

  it("renders Forge runtime disconnected label when engine is offline", () => {
    openCodeContextMock.state.connected = false;
    render(<AgentStatusBar />);

    expect(screen.getByText(JULIA_RUNTIME_COPY.runtimeDisconnected)).toBeInTheDocument();
    expect(screen.queryByText(/OpenCode/i)).not.toBeInTheDocument();
  });

  it("does not expose any OpenCode product branding in user-facing text", () => {
    openCodeContextMock.state.connected = true;
    const { container } = render(<AgentStatusBar />);

    const textContent = container.textContent ?? "";
    expect(textContent).not.toMatch(/OpenCode\s+(connected|disconnected|online|offline)/i);
  });

  it("shows model labels through the shared runtime presenter", () => {
    openCodeContextMock.state.connected = true;
    render(<AgentStatusBar />);

    expect(screen.getByText(/gpt-5 · OpenAI/)).toBeInTheDocument();
  });

  it("shows session input and output tokens separately", () => {
    openCodeContextMock.state.connected = true;
    openCodeContextMock.state.messages = [{ id: "msg-1" }];
    openCodeContextMock.state.parts = new Map([
      [
        "msg-1",
        [
          {
            type: "step-finish",
            tokens: { input: 1200, output: 34 },
          },
        ],
      ],
    ]);
    render(<AgentStatusBar />);

    expect(screen.getByText("1,200 in · 34 out")).toBeInTheDocument();
  });
});
