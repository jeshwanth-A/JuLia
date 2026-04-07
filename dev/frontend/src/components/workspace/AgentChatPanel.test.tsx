import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AgentMessage } from "@/hooks/useAgent";
import type { Message } from "@/types/opencode";

const createRuntimeFileMock = vi.hoisted(() => vi.fn(async () => ({ file_id: "file-draw" })));
const setContextOpenMock = vi.hoisted(() => vi.fn());
const setResourceSubTabMock = vi.hoisted(() => vi.fn());
const setSidebarOpenMock = vi.hoisted(() => vi.fn());
const setSidebarTabMock = vi.hoisted(() => vi.fn());
const setStoreOverlayOpenMock = vi.hoisted(() => vi.fn());
const bindSessionToProjectMock = vi.hoisted(() => vi.fn());
const workspaceStateMock = vi.hoisted(() => ({
  currentProjectId: null as string | null,
}));
const getSettingsMock = vi.hoisted(() =>
  vi.fn(async () => ({
    plugin: {
      loop: {
        show_thinking: false,
        show_tool_details: false,
        show_governed_progress: false,
        show_followup_prompt: true,
        thinking_display: "expanded",
        query_mode: "forge_choose",
      },
      tools: {
        execution_mode: "dynamic_both",
      },
    },
  })),
);
const applyResponseInteractionMock = vi.hoisted(() =>
  vi.fn(async () => ({
    session_id: "session-interaction",
    turn_id: "turn-interaction",
    work_item_id: "work-item-interaction",
    response_interaction: {
      schema: "response_interaction_v1",
      canvas_id: "canvas-interaction",
    },
  })),
);
const continueResponseInteractionMock = vi.hoisted(() =>
  vi.fn(async (): Promise<Record<string, unknown>> => ({
    response: "Steered follow-up.",
    steps: [],
    response_interaction: {
      schema: "response_interaction_v1",
      canvas_id: "canvas-interaction",
      session_id: "session-interaction",
      turn_id: "turn-interaction",
      work_item_id: "work-item-interaction",
    },
  })),
);
const updateSettingsMock = vi.hoisted(() =>
  vi.fn(async (patch: {
    plugin?: {
      loop?: {
        show_thinking?: boolean;
        show_tool_details?: boolean;
        show_governed_progress?: boolean;
        show_followup_prompt?: boolean;
        query_mode?: string;
      };
      tools?: {
        execution_mode?: string;
      };
    };
  }) => ({
    plugin: {
      loop: {
        show_thinking: patch.plugin?.loop?.show_thinking ?? false,
        show_tool_details: patch.plugin?.loop?.show_tool_details ?? false,
        show_governed_progress: patch.plugin?.loop?.show_governed_progress ?? false,
        show_followup_prompt: patch.plugin?.loop?.show_followup_prompt ?? true,
        thinking_display: "expanded",
        query_mode: patch.plugin?.loop?.query_mode ?? "forge_choose",
      },
      tools: {
        execution_mode: patch.plugin?.tools?.execution_mode ?? "dynamic_both",
      },
    },
  })),
);
const messageRendererPropsMock = vi.hoisted(() => vi.fn());
const openCodeContextMock = vi.hoisted(() => ({
  state: {
    connected: true,
    error: null,
    messages: [{ id: "msg-1", role: "assistant" }] as Message[],
    parts: new Map([["msg-1", []]]),
    streaming: false,
    currentAgent: "build",
    currentModel: "codex-lb/gpt-5.4",
    needsProviderSetup: false,
    agents: [{ name: "build" }, { name: "plan" }],
    models: [{ id: "gpt-5.4", providerID: "codex-lb" }],
    supportedModels: [{ id: "gpt-5.4", providerID: "codex-lb" }],
    sessions: [],
    session: null,
  },
  sendCommand: vi.fn(),
  sendShell: vi.fn(),
  searchFiles: vi.fn(async () => []),
  createSession: vi.fn(async () => ({ id: "session-new" })),
  shareSession: vi.fn(async () => {}),
  unshareSession: vi.fn(async () => {}),
  summarizeSession: vi.fn(async () => {}),
  abortSession: vi.fn(async () => {}),
  revertSession: vi.fn(async () => {}),
  unrevertSession: vi.fn(async () => {}),
  setCurrentAgent: vi.fn(),
  setCurrentModel: vi.fn(),
  setCurrentVariant: vi.fn(),
}));

const juliaAgentMock = vi.hoisted(() => ({
  messages: [] as AgentMessage[],
  steps: [],
  error: null,
  isStreaming: false,
  connectionState: "connected",
  statusText: "Agent connected.",
  ingestResponseEnvelope: vi.fn(),
  sendQuery: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  applyResponseInteraction: applyResponseInteractionMock,
  createRuntimeFile: createRuntimeFileMock,
  continueResponseInteraction: continueResponseInteractionMock,
  getSettings: getSettingsMock,
  updateSettings: updateSettingsMock,
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/hooks/useAgent", () => ({
  useAgent: () => juliaAgentMock,
}));

vi.mock("./WorkspaceEventContexts", () => ({
  RUNTIME_FILES_CHANGED_EVENT: "julia:runtime-files-changed",
  SETTINGS_CHANGED_EVENT: "julia:settings-changed",
  useAgentContext: () => ({ registerDrawHandler: () => () => {} }),
  useWorkspaceContext: () => ({ registerSubmitHandler: () => () => {} }),
}));

vi.mock("./WorkspaceStateContext", () => ({
  useWorkspaceState: () => ({
    state: workspaceStateMock,
    setContextOpen: setContextOpenMock,
    setResourceSubTab: setResourceSubTabMock,
    setSidebarOpen: setSidebarOpenMock,
    setSidebarTab: setSidebarTabMock,
    setStoreOverlayOpen: setStoreOverlayOpenMock,
  }),
}));

vi.mock("@/lib/projectSessionBindings", () => ({
  bindSessionToProject: bindSessionToProjectMock,
}));

vi.mock("./QueryBar", () => ({
  QueryBar: ({
    inputId,
    onSubmit,
    onChangeQueryMode,
    submitDisabled,
  }: {
    inputId: string;
    onSubmit: (value: string) => void;
    onChangeQueryMode?: (mode: string) => void;
    submitDisabled?: boolean;
  }) => (
    <div data-testid={inputId}>
      <button onClick={() => onChangeQueryMode?.("forge_choose")} type="button">
        Forge chooses
      </button>
      <button onClick={() => onChangeQueryMode?.("user_choose")} type="button">
        I choose
      </button>
      <button
        aria-label={`${inputId}-submit`}
        disabled={submitDisabled}
        onClick={() => onSubmit("Build this")}
        type="button"
      >
        Submit
      </button>
      <button
        aria-label={`${inputId}-thinking`}
        onClick={() => onSubmit("/thinking")}
        type="button"
      >
        Thinking
      </button>
      <button
        aria-label={`${inputId}-details`}
        onClick={() => onSubmit("/details")}
        type="button"
      >
        Details
      </button>
      <button
        aria-label={`${inputId}-governed`}
        onClick={() => onSubmit("/governed")}
        type="button"
      >
        Governed
      </button>
      <button
        aria-label={`${inputId}-followup`}
        onClick={() => onSubmit("/followup")}
        type="button"
      >
        Followup
      </button>
      <button
        aria-label={`${inputId}-models`}
        onClick={() => onSubmit("/models")}
        type="button"
      >
        Models
      </button>
      <button
        aria-label={`${inputId}-sessions`}
        onClick={() => onSubmit("/sessions")}
        type="button"
      >
        Sessions
      </button>
      <button
        aria-label={`${inputId}-new`}
        onClick={() => onSubmit("/new")}
        type="button"
      >
        New
      </button>
      <button
        aria-label={`${inputId}-themes`}
        onClick={() => onSubmit("/themes")}
        type="button"
      >
        Themes
      </button>
      <button
        aria-label={`${inputId}-slash-structured`}
        onClick={() =>
          onSubmit(
            JSON.stringify({
              text: "/review src/components\npreserve the newline",
              parts: [
                {
                  type: "file",
                  mime: "image/png",
                  filename: "diagram.png",
                  url: "data:image/png;base64,abc123",
                },
              ],
            }),
          )
        }
        type="button"
      >
        Structured slash
      </button>
      <button
        aria-label={`${inputId}-chat-structured`}
        onClick={() =>
          onSubmit(
            JSON.stringify({
              text: "Review the attachment",
              parts: [
                {
                  type: "file",
                  mime: "text/markdown",
                  filename: "notes.md",
                  url: "data:text/markdown;base64,IyBub3Rlcwo=",
                },
              ],
            }),
          )
        }
        type="button"
      >
        Structured chat
      </button>
    </div>
  ),
}));

vi.mock("./MessageRenderer", () => ({
  MessageRenderer: ({
    annotations,
    showReasoning,
    thinkingDisplay,
    showToolDetails,
    showGovernedProgress,
    onInteractionSubmit,
  }: {
    annotations?: Record<string, unknown>[];
    showReasoning: boolean;
    thinkingDisplay: string;
    showToolDetails?: boolean;
    showGovernedProgress?: boolean;
    onInteractionSubmit?: (
      canvas: {
        canvas_id: string;
        session_id: string;
        turn_id: string;
        work_item_id: string;
      },
      action: { action_id: string; action_type?: string },
        state: Record<string, unknown>,
      ) => void;
    }) => {
    messageRendererPropsMock({
      annotations,
      showReasoning,
      thinkingDisplay,
      showToolDetails,
      showGovernedProgress,
      onInteractionSubmit,
    });
    return (
      <div>
        <div>{`${showReasoning ? "shown" : "hidden"}:${thinkingDisplay}`}</div>
        <div>{showToolDetails ? "tools" : "no-tools"}</div>
        <div>{showGovernedProgress ? "governed" : "no-governed"}</div>
        <button
          aria-label="apply-interaction"
          onClick={() =>
            onInteractionSubmit?.(
              {
                canvas_id: "canvas-interaction",
                session_id: "session-interaction",
                turn_id: "turn-interaction",
                work_item_id: "work-item-interaction",
              },
              { action_id: "action.apply_selection", action_type: "apply_selection" },
              { selected_route_id: "local_artifact" },
            )
          }
          type="button"
        >
          Apply interaction
        </button>
        <button
          aria-label="continue-interaction"
          onClick={() =>
            onInteractionSubmit?.(
              {
                canvas_id: "canvas-interaction",
                session_id: "session-interaction",
                turn_id: "turn-interaction",
                work_item_id: "work-item-interaction",
              },
              { action_id: "action.continue", action_type: "continue_with_selection" },
              { selected_route_id: "recovery" },
            )
          }
          type="button"
        >
          Continue interaction
        </button>
      </div>
    );
  },
}));

vi.mock("./PermissionDialog", () => ({
  PermissionDialog: () => null,
}));

vi.mock("./chat/AgentStatusBar", () => ({
  AgentStatusBar: () => null,
}));

vi.mock("./chat/DrawModal", () => ({
  DrawModal: () => null,
}));

vi.mock("./chat/ProviderSetupDialog", () => ({
  ProviderSetupDialog: () => null,
}));

vi.mock("./chat/useDrawModal", () => ({
  useDrawModal: () => ({
    showDrawModal: false,
    drawTarget: "query",
    openDrawModal: vi.fn(),
    closeDrawModal: vi.fn(),
    drawCanvasRef: { current: null },
    drawModalRef: { current: null },
    drawCloseButtonRef: { current: null },
    drawingRef: { current: false },
    drawLastPointRef: { current: null },
    clearDrawCanvas: vi.fn(),
    attachDrawToQuery: vi.fn(),
    drawLine: vi.fn(),
  }),
}));

vi.mock("./chat/useChatKeyboardNav", () => ({
  useChatKeyboardNav: () => ({
    focusedIndex: null,
    isFocusedMode: false,
    messageRefs: { current: [] as Array<HTMLDivElement | null> },
    messagesEndRef: { current: null as HTMLDivElement | null },
    scrollContainerRef: { current: null as HTMLElement | null },
  }),
}));

import { AgentChatPanel } from "./AgentChatPanel";

describe("AgentChatPanel", () => {
  beforeEach(() => {
    applyResponseInteractionMock.mockClear();
    createRuntimeFileMock.mockClear();
    continueResponseInteractionMock.mockClear();
    getSettingsMock.mockClear();
    messageRendererPropsMock.mockClear();
    juliaAgentMock.ingestResponseEnvelope.mockClear();
    juliaAgentMock.messages = [];
    juliaAgentMock.steps = [];
    juliaAgentMock.error = null;
    juliaAgentMock.isStreaming = false;
    juliaAgentMock.sendQuery.mockClear();
    openCodeContextMock.createSession.mockClear();
    openCodeContextMock.sendCommand.mockClear();
    openCodeContextMock.sendShell.mockClear();
    openCodeContextMock.state.messages = [{ id: "msg-1", role: "assistant", agent: "build", time: { created: 1 } }];
    openCodeContextMock.state.parts = new Map([["msg-1", []]]);
    openCodeContextMock.state.currentAgent = "build";
    openCodeContextMock.state.currentModel = "codex-lb/gpt-5.4";
    updateSettingsMock.mockClear();
    setContextOpenMock.mockClear();
    setResourceSubTabMock.mockClear();
    setSidebarOpenMock.mockClear();
    setSidebarTabMock.mockClear();
    setStoreOverlayOpenMock.mockClear();
    bindSessionToProjectMock.mockClear();
    workspaceStateMock.currentProjectId = null;
  });

  it("loads reasoning display from canonical settings", async () => {
    render(<AgentChatPanel />);

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalledTimes(1);
      expect(screen.getByText("hidden:expanded")).toBeInTheDocument();
    });
  });

  it("labels OpenCode assistant messages by agent instead of Forge", async () => {
    openCodeContextMock.state.messages = [
      { id: "msg-plan", role: "assistant", agent: "plan", time: { created: 1 } },
    ];
    openCodeContextMock.state.parts = new Map([["msg-plan", []]]);

    const { container } = render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    const authors = Array.from(container.querySelectorAll(".workspace-message-card__author")).map((node) => node.textContent?.trim());
    expect(authors).toContain("Plan");
    expect(authors).not.toContain("Forge");
  });

  it("updates reasoning visibility through settings and opens the shared agent tab", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("workspace-query-input-thinking"));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledWith({
        plugin: {
          loop: {
            show_thinking: true,
          },
        },
      });
      expect(screen.getByText("shown:expanded")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("workspace-query-input-models"));

    expect(setContextOpenMock).toHaveBeenCalledWith(true);
    expect(setResourceSubTabMock).toHaveBeenCalledWith("agent");
  });

  it("toggles tool detail cards through settings-backed slash command", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("no-tools");
    fireEvent.click(screen.getByLabelText("workspace-query-input-details"));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledWith({
        plugin: {
          loop: {
            show_tool_details: true,
          },
        },
      });
      expect(screen.getByText("tools")).toBeInTheDocument();
    });
  });

  it("keeps governed progress hidden by default and toggles it with slash command", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("no-governed");
    fireEvent.click(screen.getByLabelText("workspace-query-input-governed"));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledWith({
        plugin: {
          loop: {
            show_governed_progress: true,
          },
        },
      });
      expect(screen.getByText("governed")).toBeInTheDocument();
    });
  });

  it("hides the inline follow-up prompt when the display setting is off", async () => {
    getSettingsMock.mockResolvedValueOnce({
      plugin: {
        loop: {
          show_thinking: false,
          show_tool_details: false,
          show_governed_progress: false,
          show_followup_prompt: false,
          thinking_display: "expanded",
          query_mode: "forge_choose",
        },
        tools: {
          execution_mode: "dynamic_both",
        },
      },
    });

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    expect(screen.queryByText("Add a follow-up")).not.toBeInTheDocument();
  });

  it("shows the inline follow-up prompt on every assistant response when enabled", async () => {
    openCodeContextMock.state.messages = [
      { id: "msg-1", role: "assistant", agent: "build", time: { created: 1 } },
      { id: "msg-2", role: "user", agent: "build", time: { created: 2 } },
      { id: "msg-3", role: "assistant", agent: "build", time: { created: 3 } },
    ];
    openCodeContextMock.state.parts = new Map([
      ["msg-1", []],
      ["msg-2", []],
      ["msg-3", []],
    ]);

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");

    expect(screen.getAllByRole("button", { name: /Add a follow-up/i })).toHaveLength(2);
  });

  it("opens the sessions sidebar for /sessions", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-sessions"));

    expect(setSidebarOpenMock).toHaveBeenCalledWith(true);
    expect(setSidebarTabMock).toHaveBeenCalledWith("sessions");
  });

  it("binds slash-created sessions to the active project for /new", async () => {
    workspaceStateMock.currentProjectId = "project-123";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-new"));

    await waitFor(() => {
      expect(openCodeContextMock.createSession).toHaveBeenCalledTimes(1);
      expect(bindSessionToProjectMock).toHaveBeenCalledWith("project-123", "session-new");
    });
  });

  it("opens the views panel for /themes", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-themes"));

    expect(setContextOpenMock).toHaveBeenCalledWith(true);
    expect(setResourceSubTabMock).toHaveBeenCalledWith("views");
  });

  it("preserves multiline slash arguments and forwards file parts to OpenCode commands", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-slash-structured"));

    await waitFor(() => {
      expect(openCodeContextMock.sendCommand).toHaveBeenCalledWith({
        command: "review",
        arguments: "src/components\npreserve the newline",
        agent: "build",
        model: "codex-lb/gpt-5.4",
        parts: [
          {
            type: "file",
            mime: "image/png",
            filename: "diagram.png",
            url: "data:image/png;base64,abc123",
          },
        ],
      });
    });
  });

  it("routes response-interaction actions through the dedicated apply and continue endpoints", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("apply-interaction"));

    await waitFor(() => {
      expect(applyResponseInteractionMock).toHaveBeenCalledWith({
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        action_id: "action.apply_selection",
        state: { selected_route_id: "local_artifact" },
      });
    });

    fireEvent.click(screen.getByLabelText("continue-interaction"));

    await waitFor(() => {
      expect(continueResponseInteractionMock).toHaveBeenCalledWith({
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        action_id: "action.continue",
        state: { selected_route_id: "recovery" },
      });
    expect(juliaAgentMock.ingestResponseEnvelope).toHaveBeenCalledWith({
        response: "Steered follow-up.",
        steps: [],
        response_interaction: {
          schema: "response_interaction_v1",
          canvas_id: "canvas-interaction",
          session_id: "session-interaction",
          turn_id: "turn-interaction",
          work_item_id: "work-item-interaction",
        },
      });
    });
  });

  it("sends the selected query mode in Forge chat context", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: "I choose" }));
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
      "Build this",
      expect.objectContaining({
        query_mode: "user_choose",
        session_overrides: expect.objectContaining({
          query_mode: "user_choose",
        }),
      }),
    );
  });

  it("keeps saved follow-up notes active across later sends until cleared", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("Saved in this chat")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Use that for this answer." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenNthCalledWith(
        1,
        "Use that for this answer.",
        expect.objectContaining({
          session_overrides: expect.objectContaining({
            chat_memory_notes: ["Remember I prefer short summaries."],
          }),
        }),
      );
    });

    expect(screen.getByText("Saved in this chat")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenNthCalledWith(
        2,
        "Build this",
        expect.objectContaining({
          session_overrides: expect.objectContaining({
            chat_memory_notes: ["Remember I prefer short summaries."],
          }),
        }),
      );
    });
  });

  it("lets the user clear saved follow-up notes before the next send", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("Saved in this chat")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Clear saved" }));

    await waitFor(() => {
      expect(screen.queryByText("Saved in this chat")).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledTimes(1);
    });

    const context = juliaAgentMock.sendQuery.mock.calls[0]?.[1] as {
      session_overrides?: Record<string, unknown>;
    };
    expect(context.session_overrides?.chat_memory_notes).toBeUndefined();
  });

  it("sends all saved follow-up notes alongside the current message", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("Saved in this chat")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Keep the tone direct." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("2 saved in this chat")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Use that for this answer." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Use that for this answer.",
        expect.objectContaining({
          session_overrides: expect.objectContaining({
            chat_memory_notes: [
              "Remember I prefer short summaries.",
              "Keep the tone direct.",
            ],
          }),
        }),
      );
    });
  });

  it("uses Me for user-authored chat messages", async () => {
    openCodeContextMock.state.messages = [
      { id: "msg-user", role: "user", agent: "build", time: { created: 1 } },
      { id: "msg-assistant", role: "assistant", agent: "build", time: { created: 2 } },
    ];
    openCodeContextMock.state.parts = new Map([
      ["msg-user", []],
      ["msg-assistant", []],
    ]);

    const { container } = render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");

    const authors = Array.from(container.querySelectorAll(".workspace-message-card__author")).map((node) => node.textContent?.trim());
    expect(authors).toContain("Me");
    expect(authors).toContain("Build");
  });

  it("keeps one active interaction panel and strips duplicate history annotations", async () => {
    juliaAgentMock.messages = [
      {
        id: "assistant-approval",
        queryId: 1,
        role: "assistant",
        text: "Approval needed.",
        createdAt: "2026-03-31T00:00:00.000Z",
        annotations: [
          {
            _type: "selection_state",
            proposal_selection: {
              state: "propose",
            },
          },
          {
            schema: "response_interaction_v1",
            canvas_id: "canvas-approval",
            session_id: "session-interaction",
            turn_id: "turn-interaction",
            work_item_id: "work-item-interaction",
            title: "Needs approval",
            blocks: [
              {
                block_id: "route",
                block_type: "choice_group",
                label: "Route",
                state_key: "selected_route_id",
                value: "local_artifact",
                options: [
                  { option_id: "local_artifact", label: "Local" },
                  { option_id: "delegate", label: "Delegate" },
                ],
              },
            ],
            actions: [
              {
                action_id: "action.continue",
                label: "Submit changes",
                action_type: "continue_with_selection",
              },
            ],
            state: {
              selected_route_id: "local_artifact",
            },
          },
        ],
      },
    ];
    continueResponseInteractionMock.mockResolvedValueOnce({
      response: "Steered follow-up.",
      steps: [],
      response_interaction: {
        schema: "response_interaction_v1",
        canvas_id: "canvas-approval",
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        title: "Confirm delegated work",
        blocks: [],
        actions: [
          {
            action_id: "action.recommend",
            label: "Proceed with agent recommendations",
            action_type: "submit_with_recommendations",
          },
        ],
        state: {},
      },
    });

    render(<AgentChatPanel />);

    await screen.findByText("Needs approval");

    expect(screen.getAllByText("Needs approval")).toHaveLength(1);
    expect(messageRendererPropsMock.mock.calls[0]?.[0]?.annotations).toBeUndefined();

    fireEvent.click(screen.getByRole("button", { name: "Delegate" }));
    fireEvent.click(screen.getAllByLabelText("continue-interaction").at(-1)!);

    await waitFor(() => {
      expect(continueResponseInteractionMock).toHaveBeenCalledWith({
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        action_id: "action.continue",
        state: { selected_route_id: "recovery" },
      });
      expect(screen.getByRole("button", { name: "Proceed with agent recommendations" })).toBeInTheDocument();
    });

    expect(screen.queryByText("Needs approval")).not.toBeInTheDocument();
  });

  it("renders the workspace transcript and command composer surfaces", async () => {
    render(
      <AgentChatPanel
        isContextVisible
        isSidebarVisible
        onToggleChat={vi.fn()}
        onToggleContext={vi.fn()}
        onToggleSidebar={vi.fn()}
      />,
    );

    await screen.findByText("hidden:expanded");

    expect(screen.getByText("Build")).toBeInTheDocument();
    expect(screen.getByTestId("workspace-query-input")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-submit")).toBeInTheDocument();
  });

  it("surfaces project-loading and workspace errors in the command deck", async () => {
    render(
      <AgentChatPanel
        projectLoading
        workspaceError="Workspace failed to load."
      />,
    );

    await screen.findByText("Loading the selected project into the workspace.");

    expect(screen.getByText("Workspace failed to load.")).toBeInTheDocument();
  });

  it("passes the selected codex-lb model into Forge chat submits", async () => {
    openCodeContextMock.state.currentModel = "codex-lb/gpt-5.4";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
      "Build this",
      expect.objectContaining({
        agent_active_model: "gpt-5.4",
        session_overrides: expect.objectContaining({
          selected_model_token: "codex-lb/gpt-5.4",
        }),
      }),
    );
  });

  it("forwards regular chat file parts into Forge attachment context", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-chat-structured"));

    expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
      "Review the attachment",
      expect.objectContaining({
        agent_active_model: "gpt-5.4",
        attachment_paths: ["notes.md"],
        attachment_parts: [
          {
            mime: "text/markdown",
            filename: "notes.md",
            url: "data:text/markdown;base64,IyBub3Rlcwo=",
          },
        ],
        attached_context_items: 1,
        attached_files_count: 1,
        has_images: false,
      }),
    );
  });

  it("passes normalized NVIDIA models into Forge chat submits", async () => {
    openCodeContextMock.state.currentModel = "nvidia/openai/gpt-oss-120b";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
      "Build this",
      expect.objectContaining({
        agent_active_model: "openai/gpt-oss-120b",
        session_overrides: expect.objectContaining({
          selected_model_token: "nvidia/openai/gpt-oss-120b",
        }),
      }),
    );
  });

  it("blocks unsupported provider selections from Forge chat", async () => {
    openCodeContextMock.state.currentModel = "google/gemini-3-pro-preview";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    expect(juliaAgentMock.sendQuery).not.toHaveBeenCalled();
    expect(
      screen.getByText(
        "Forge chat currently supports Codex LB and NVIDIA-backed models only. The selected model connection (google/gemini-3-pro-preview) will not be used in Forge chat.",
      ),
    ).toBeInTheDocument();
  });

  it("keeps the composer enabled for typing while generation is in progress", async () => {
    openCodeContextMock.state.streaming = true;

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    expect(screen.getByTestId("workspace-query-input")).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-submit")).toBeDisabled();
  });
});
