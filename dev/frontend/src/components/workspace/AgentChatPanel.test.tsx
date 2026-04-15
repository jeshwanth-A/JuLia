import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  ResponseInteractionAction,
  ResponseInteractionCanvas,
  ScopedMemoryRecord,
  WorkItemRecord,
} from "@/lib/api";
import type { AgentMessage } from "@/hooks/useAgent";
import type { Message } from "@/types/opencode";

type MockRoutingHeading = { name?: string; default_model?: string };

type MockSettingsResponse = {
  plugin: {
    loop: {
      show_thinking: boolean;
      show_tool_details: boolean;
      show_governed_progress: boolean;
      show_followup_prompt: boolean;
      thinking_display: string;
      query_mode: string;
      routing_headings?: MockRoutingHeading[];
    };
    tools: {
      execution_mode: string;
    };
  };
};

const createRuntimeFileMock = vi.hoisted(() => vi.fn(async () => ({ file_id: "file-draw" })));
const setContextOpenMock = vi.hoisted(() => vi.fn());
const setResourceSubTabMock = vi.hoisted(() => vi.fn());
const setSidebarOpenMock = vi.hoisted(() => vi.fn());
const setSidebarTabMock = vi.hoisted(() => vi.fn());
const setStoreOverlayOpenMock = vi.hoisted(() => vi.fn());
const setInteractionFileRequestMock = vi.hoisted(() => vi.fn());
const setInteractionProgramRequestMock = vi.hoisted(() => vi.fn());
const bindSessionToProjectMock = vi.hoisted(() => vi.fn());
const workspaceStateMock = vi.hoisted(() => ({
  currentProjectId: null as string | null,
}));
const getSettingsMock = vi.hoisted(() =>
  vi.fn(async (): Promise<MockSettingsResponse> => ({
    plugin: {
      loop: {
        show_thinking: false,
        show_tool_details: false,
        show_governed_progress: false,
        show_followup_prompt: true,
        thinking_display: "expanded",
        query_mode: "forge_choose",
        routing_headings: [],
      },
      tools: {
        execution_mode: "dynamic_both",
      },
    },
  })),
);
const listScopedMemoryRecordsMock = vi.hoisted(() =>
  vi.fn(async (): Promise<{ count: number; records: ScopedMemoryRecord[] }> => ({
    count: 0,
    records: [],
  })),
);
const createScopedMemoryRecordMock = vi.hoisted(() =>
  vi.fn(
    async (payload: {
      scope: string;
      project_id?: string | null;
      session_id?: string | null;
      text: string;
      source: string;
      anchor_message_id?: string | null;
      metadata?: Record<string, unknown>;
    }): Promise<{ record: ScopedMemoryRecord }> => ({
      record: {
        id: `${payload.anchor_message_id ?? "memory"}:${payload.text}`,
        user_id: "user-test",
        scope: payload.scope,
        project_id: payload.project_id ?? null,
        session_id: payload.session_id ?? null,
        text: payload.text,
        source: payload.source,
        anchor_message_id: payload.anchor_message_id ?? null,
        metadata: payload.metadata ?? {},
        created_at: "2026-04-11T00:00:00.000Z",
        updated_at: "2026-04-11T00:00:00.000Z",
      },
    }),
  ),
);
const deleteScopedMemoryRecordMock = vi.hoisted(() => vi.fn(async () => undefined));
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
const listWorkItemsMock = vi.hoisted(() =>
  vi.fn(async (): Promise<{ count: number; work_items: WorkItemRecord[] }> => ({
    count: 0,
    work_items: [],
  })),
);
const updateWorkItemMock = vi.hoisted(() =>
  vi.fn(async (workItemId: string, updates: { task?: Record<string, unknown> }) => ({
    work_item_id: workItemId,
    storage_ref: `state/work_items/${workItemId}.record.json`,
    title: "Updated task",
    status: "in_progress",
    query_text: "Updated task query",
    content: "",
    tags: [],
    clarifying_questions: [],
    test_proposals: [],
    custom_tests: [],
    steps: [],
    related_vision_ids: [],
    related_file_ids: [],
    related_tool_ids: [],
    related_action_ids: [],
    response_interaction: null,
    created_at: "2026-04-11T00:00:00.000Z",
    updated_at: "2026-04-11T00:00:00.000Z",
    task: {
      is_task: true,
      task_status: "in_progress",
      task_heading: "Frontend",
      selected_model_token: String(updates.task?.selected_model_token ?? "openai/gpt-5"),
      task_graph_id: "graph-updated",
      parent_work_item_id: null,
      delegation_timeline: [],
      ...(updates.task ?? {}),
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
        routing_headings?: Array<{ name?: string; default_model?: string }>;
      };
      tools?: {
        execution_mode?: string;
      };
    };
  }): Promise<MockSettingsResponse> => ({
    plugin: {
      loop: {
        show_thinking: patch.plugin?.loop?.show_thinking ?? false,
        show_tool_details: patch.plugin?.loop?.show_tool_details ?? false,
        show_governed_progress: patch.plugin?.loop?.show_governed_progress ?? false,
        show_followup_prompt: patch.plugin?.loop?.show_followup_prompt ?? true,
        thinking_display: "expanded",
        query_mode: patch.plugin?.loop?.query_mode ?? "forge_choose",
        routing_headings: patch.plugin?.loop?.routing_headings ?? [],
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
    currentModel: "openai/gpt-5",
    needsProviderSetup: false,
    agents: [{ name: "build" }, { name: "plan" }],
    models: [{ id: "gpt-5", providerID: "openai" }],
    supportedModels: [{ id: "gpt-5", providerID: "openai" }],
    sessions: [],
    session: { id: "session-test" },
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
  createScopedMemoryRecord: createScopedMemoryRecordMock,
  createRuntimeFile: createRuntimeFileMock,
  deleteScopedMemoryRecord: deleteScopedMemoryRecordMock,
  continueResponseInteraction: continueResponseInteractionMock,
  getSettings: getSettingsMock,
  listScopedMemoryRecords: listScopedMemoryRecordsMock,
  listWorkItems: listWorkItemsMock,
  updateWorkItem: updateWorkItemMock,
  updateSettings: updateSettingsMock,
}));

vi.mock("@/hooks/OpenCodeProvider", () => ({
  useOpenCodeContext: () => openCodeContextMock,
}));

vi.mock("@/hooks/useAgent", () => ({
  useAgent: () => juliaAgentMock,
}));

vi.mock("./WorkspaceEventContexts", () => ({
  RIC_OPEN_FILE_EVENT: "ric:open-file",
  RIC_RUN_PROGRAM_EVENT: "ric:run-program",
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
    setInteractionFileRequest: setInteractionFileRequestMock,
    setInteractionProgramRequest: setInteractionProgramRequestMock,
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
    activeInteraction,
    onInteractionSubmit,
  }: {
    inputId: string;
    onSubmit: (value: string) => void;
    onChangeQueryMode?: (mode: string) => void;
    submitDisabled?: boolean;
    activeInteraction?: {
      title?: string;
      state?: Record<string, unknown>;
      recommended_state?: Record<string, unknown>;
      actions?: Array<{ action_id: string; action_type?: string; label?: string }>;
    } | null;
    onInteractionSubmit?: (
      canvas: {
        title?: string;
        state?: Record<string, unknown>;
        recommended_state?: Record<string, unknown>;
        actions?: Array<{ action_id: string; action_type?: string; label?: string }>;
      },
      action: { action_id: string; action_type?: string; label?: string },
      state: Record<string, unknown>,
    ) => void;
  }) => (
    <div data-testid={inputId}>
      {activeInteraction?.title ? <div>{activeInteraction.title}</div> : null}
      {Array.isArray(activeInteraction?.actions)
        ? activeInteraction.actions.map((action) => (
            <button
              key={`dock-${action.action_id}`}
              type="button"
              onClick={() =>
                onInteractionSubmit?.(
                  activeInteraction,
                  action,
                  action.action_type === "submit_with_recommendations"
                    ? { ...(activeInteraction.recommended_state || {}) }
                    : { selected_route_id: "recovery" },
                )
              }
            >
              {action.label || action.action_id}
            </button>
          ))
        : null}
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

vi.mock("./ResponseInteractionView", () => ({
  ResponseInteractionView: ({
    canvas,
    onSubmit,
  }: {
    canvas: {
      title?: string;
      session_id?: string;
      turn_id?: string;
      work_item_id?: string;
      state?: Record<string, unknown>;
      recommended_state?: Record<string, unknown>;
      actions?: Array<{ action_id: string; action_type?: string; label?: string }>;
    };
    onSubmit?: (action: { action_id: string; action_type?: string }, state: Record<string, unknown>) => void;
  }) => (
    <div>
      {canvas.title ? <div>{canvas.title}</div> : null}
      {Array.isArray(canvas.actions)
        ? canvas.actions.map((action) => (
            <button
              key={action.action_id}
              type="button"
              onClick={() =>
                onSubmit?.(
                  action,
                  action.action_type === "submit_with_recommendations"
                    ? { ...(canvas.recommended_state || {}) }
                    : { selected_route_id: "recovery" },
                )
              }
            >
              {action.label || action.action_id}
            </button>
          ))
        : null}
    </div>
  ),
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

function createResponseInteractionAction(
  overrides: Partial<ResponseInteractionAction> & Pick<ResponseInteractionAction, "action_id" | "label">,
): ResponseInteractionAction {
  return {
    action_id: overrides.action_id,
    label: overrides.label,
    action_type: overrides.action_type ?? "continue_with_selection",
    prompt: overrides.prompt ?? "",
    state_patch: overrides.state_patch ?? {},
    metadata: overrides.metadata ?? {},
  };
}

function createResponseInteractionCanvas(
  overrides: Partial<ResponseInteractionCanvas> &
    Pick<ResponseInteractionCanvas, "canvas_id" | "session_id" | "turn_id">,
): ResponseInteractionCanvas {
  return {
    schema: overrides.schema ?? "response_interaction_v1",
    canvas_id: overrides.canvas_id,
    session_id: overrides.session_id,
    turn_id: overrides.turn_id,
    work_item_id: overrides.work_item_id ?? null,
    work_item_ref: overrides.work_item_ref ?? null,
    status: overrides.status ?? "",
    title: overrides.title ?? "",
    subtitle: overrides.subtitle ?? "",
    blocks: overrides.blocks ?? [],
    actions: overrides.actions ?? [],
    state: overrides.state ?? {},
    recommended_state: overrides.recommended_state ?? {},
    response_bar: overrides.response_bar ?? {
      schema: "response_bar_v1",
      region: "",
      layout: [],
      workspace_state_refs: [],
      workspace_preview_refs: [],
      saved_view_refs: [],
      viewport_preview_refs: [],
      reload_behavior: "",
      relaunch_behavior: "",
      metadata: {},
    },
    rehydrate: overrides.rehydrate ?? {},
    metadata: overrides.metadata ?? {},
    interaction_phase: overrides.interaction_phase,
    updated_at: overrides.updated_at ?? "",
  };
}

function createTaskWorkItem(
  overrides: Partial<{
    work_item_id: string;
    storage_ref: string;
    title: string;
    status: string;
    query_text: string;
    created_at: string;
    updated_at: string;
    response_interaction: ResponseInteractionCanvas | null;
    task: Record<string, unknown>;
  }> = {},
): WorkItemRecord {
  const workItemId = overrides.work_item_id ?? "task-work-item-1";
  return {
    schema: "work_item/v1",
    kind: "task",
    work_item_id: workItemId,
    storage_ref: overrides.storage_ref ?? `state/work_items/${workItemId}.record.json`,
    title: overrides.title ?? "Task orchestration",
    summary: "",
    status: overrides.status ?? "in_progress",
    query_text: overrides.query_text ?? "Implement task orchestration",
    content: "",
    tags: [],
    clarifying_questions: [],
    test_proposals: [],
    custom_tests: [],
    steps: [],
    related_context_files: [],
    related_files: [],
    related_tools: [],
    related_action_ids: [],
    response_interaction:
      overrides.response_interaction ??
      createResponseInteractionCanvas({
        canvas_id: `canvas-${workItemId}`,
        session_id: "session-task",
        turn_id: `turn-${workItemId}`,
        work_item_id: workItemId,
        title: `Controls for ${workItemId}`,
        actions: [
          createResponseInteractionAction({
            action_id: `action-${workItemId}`,
            label: `Continue ${workItemId}`,
            action_type: "continue_with_selection",
          }),
        ],
        state: { selected_route_id: "local_artifact" },
      }),
    created_at: overrides.created_at ?? "2026-04-11T00:00:00.000Z",
    updated_at: overrides.updated_at ?? "2026-04-11T00:05:00.000Z",
    provenance: {},
    task: {
      is_task: true,
      task_status: "in_progress",
      task_heading: "Frontend",
      selected_model_token: "openai/gpt-5",
      task_graph_id: `graph-${workItemId}`,
      parent_work_item_id: null,
      delegation_timeline: [
        {
          event_id: `task-opened-${workItemId}`,
          event_type: "task_opened",
          status: "in_progress",
          title: "Task opened",
          detail: "Forge opened a task shell.",
          timestamp: "2026-04-11T00:00:00.000Z",
          metadata: {},
        },
      ],
      ...(overrides.task ?? {}),
    },
  };
}

describe("AgentChatPanel", () => {
  beforeEach(() => {
    applyResponseInteractionMock.mockClear();
    createRuntimeFileMock.mockClear();
    continueResponseInteractionMock.mockClear();
    getSettingsMock.mockClear();
    listWorkItemsMock.mockClear();
    messageRendererPropsMock.mockClear();
    updateWorkItemMock.mockClear();
    juliaAgentMock.ingestResponseEnvelope.mockClear();
    juliaAgentMock.messages = [];
    juliaAgentMock.steps = [];
    juliaAgentMock.error = null;
    juliaAgentMock.isStreaming = false;
    juliaAgentMock.sendQuery.mockClear();
    createScopedMemoryRecordMock.mockClear();
    deleteScopedMemoryRecordMock.mockClear();
    listScopedMemoryRecordsMock.mockClear();
    openCodeContextMock.createSession.mockClear();
    openCodeContextMock.sendCommand.mockClear();
    openCodeContextMock.sendShell.mockClear();
    openCodeContextMock.state.messages = [{ id: "msg-1", role: "assistant", agent: "build", time: { created: 1 } }];
    openCodeContextMock.state.parts = new Map([["msg-1", []]]);
    openCodeContextMock.state.currentAgent = "build";
    openCodeContextMock.state.currentModel = "openai/gpt-5";
    openCodeContextMock.state.supportedModels = [
      { id: "gpt-5", providerID: "openai" },
      { id: "gpt-5-mini", providerID: "openai" },
    ];
    openCodeContextMock.state.session = { id: "session-test" };
    updateSettingsMock.mockClear();
    setContextOpenMock.mockClear();
    setResourceSubTabMock.mockClear();
    setSidebarOpenMock.mockClear();
    setSidebarTabMock.mockClear();
    setStoreOverlayOpenMock.mockClear();
    setInteractionFileRequestMock.mockClear();
    setInteractionProgramRequestMock.mockClear();
    bindSessionToProjectMock.mockClear();
    workspaceStateMock.currentProjectId = null;
    listWorkItemsMock.mockResolvedValue({
      count: 0,
      work_items: [],
    });
    listScopedMemoryRecordsMock.mockResolvedValue({
      count: 0,
      records: [],
    });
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

  it("keeps saved follow-ups scoped to the assistant message they were added from", async () => {
    openCodeContextMock.state.messages = [
      { id: "msg-1", role: "assistant", agent: "build", time: { created: 1 } },
      { id: "msg-2", role: "assistant", agent: "build", time: { created: 2 } },
    ];
    openCodeContextMock.state.parts = new Map([
      ["msg-1", []],
      ["msg-2", []],
    ]);

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");

    const followUpTriggers = screen.getAllByRole("button", { name: /Add a follow-up/i });
    fireEvent.click(followUpTriggers[0]);
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("Saved in this chat")).toBeInTheDocument();
    });

    const messageBars = Array.from(document.querySelectorAll("[data-followup-message-id]"));
    expect(messageBars).toHaveLength(2);
    expect(messageBars[0]?.textContent).toContain("Saved in this chat");
    expect(messageBars[1]?.textContent).not.toContain("Saved in this chat");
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
        model: "openai/gpt-5",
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

  it("renders task cards and switches the selected task controls", async () => {
    listWorkItemsMock.mockResolvedValue({
      count: 2,
      work_items: [
        createTaskWorkItem({
          work_item_id: "task-frontend",
          title: "Frontend polish",
          updated_at: "2026-04-11T00:10:00.000Z",
          response_interaction: createResponseInteractionCanvas({
            canvas_id: "canvas-task-frontend",
            session_id: "session-task",
            turn_id: "turn-task-frontend",
            work_item_id: "task-frontend",
            title: "Frontend controls",
            actions: [
              createResponseInteractionAction({
                action_id: "action-task-frontend",
                label: "Continue frontend",
                action_type: "continue_with_selection",
              }),
            ],
            state: { selected_route_id: "local_artifact" },
          }),
          task: {
            task_heading: "Frontend",
            selected_model_token: "openai/gpt-5",
          },
        }),
        createTaskWorkItem({
          work_item_id: "task-backend",
          title: "Backend delegation",
          updated_at: "2026-04-11T00:04:00.000Z",
          response_interaction: createResponseInteractionCanvas({
            canvas_id: "canvas-task-backend",
            session_id: "session-task",
            turn_id: "turn-task-backend",
            work_item_id: "task-backend",
            title: "Backend controls",
            actions: [
              createResponseInteractionAction({
                action_id: "action-task-backend",
                label: "Continue backend",
                action_type: "continue_with_selection",
              }),
            ],
            state: { selected_route_id: "delegate" },
          }),
          task: {
            task_heading: "Backend",
            selected_model_token: "openai/gpt-5-mini",
          },
        }),
      ],
    });

    render(<AgentChatPanel />);

    await screen.findByText("Live task board");
    expect(screen.getAllByText("Frontend controls")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: /Backend delegation/i }));

    await waitFor(() => {
      expect(screen.getAllByText("Backend controls")).toHaveLength(2);
    });
  });

  it("binds free-text submits to the selected task work item and routing headings", async () => {
    getSettingsMock.mockResolvedValueOnce({
      plugin: {
        loop: {
          show_thinking: false,
          show_tool_details: false,
          show_governed_progress: false,
          show_followup_prompt: true,
          thinking_display: "expanded",
          query_mode: "forge_choose",
          routing_headings: [
            { name: "Frontend", default_model: "openai/gpt-5" },
            { name: "Backend", default_model: "openai/gpt-5-mini" },
          ],
        },
        tools: {
          execution_mode: "dynamic_both",
        },
      },
    });
    listWorkItemsMock.mockResolvedValue({
      count: 1,
      work_items: [
        createTaskWorkItem({
          work_item_id: "task-alpha",
          storage_ref: "state/work_items/task-alpha.record.json",
          title: "Selected task",
          task: {
            selected_model_token: "openai/gpt-5-mini",
          },
        }),
      ],
    });

    render(<AgentChatPanel />);

    await screen.findByText("Live task board");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          work_item_id: "task-alpha",
          work_item_ref: "state/work_items/task-alpha.record.json",
          session_overrides: expect.objectContaining({
            selected_model_token: "openai/gpt-5-mini",
            task_routing_headings: [
              { name: "Frontend", default_model: "openai/gpt-5" },
              { name: "Backend", default_model: "openai/gpt-5-mini" },
            ],
          }),
        }),
      );
    });
  });

  it("updates the selected task model from the task detail panel", async () => {
    listWorkItemsMock.mockResolvedValue({
      count: 1,
      work_items: [
        createTaskWorkItem({
          work_item_id: "task-model",
          task: {
            selected_model_token: "openai/gpt-5",
          },
        }),
      ],
    });

    render(<AgentChatPanel />);

    await screen.findByText("Live task board");
    fireEvent.change(screen.getByLabelText("Task model"), {
      target: { value: "openai/gpt-5-mini" },
    });

    await waitFor(() => {
      expect(updateWorkItemMock).toHaveBeenCalledWith(
        "task-model",
        expect.objectContaining({
          task: expect.objectContaining({
            is_task: true,
            selected_model_token: "openai/gpt-5-mini",
          }),
        }),
      );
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

  it("refreshes task cards after interaction submits and reselects the owning task", async () => {
    listWorkItemsMock
      .mockResolvedValueOnce({
        count: 0,
        work_items: [],
      })
      .mockResolvedValueOnce({
        count: 1,
        work_items: [
          createTaskWorkItem({
            work_item_id: "work-item-interaction",
            title: "Recovered task",
            response_interaction: createResponseInteractionCanvas({
              canvas_id: "canvas-recovered",
              session_id: "session-interaction",
              turn_id: "turn-interaction",
              work_item_id: "work-item-interaction",
              title: "Recovered task controls",
              actions: [
                createResponseInteractionAction({
                  action_id: "action.recommend",
                  label: "Use recovered controls",
                  action_type: "submit_with_recommendations",
                }),
              ],
              recommended_state: { selected_route_id: "local_artifact" },
              state: { selected_route_id: "local_artifact" },
            }),
          }),
        ],
      });

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("continue-interaction"));

    await waitFor(() => {
      expect(listWorkItemsMock).toHaveBeenCalledTimes(2);
      expect(screen.getAllByText("Recovered task")).toHaveLength(2);
      expect(screen.getByLabelText("Task model")).toBeInTheDocument();
    });
  });

  it("continues with recommended interaction state when proceeding with agent recommendations", async () => {
    juliaAgentMock.messages = [
      {
        id: "assistant-approval",
        queryId: 1,
        role: "assistant",
        text: "Approval needed.",
        createdAt: "2026-03-31T00:00:00.000Z",
        annotations: [
          {
            schema: "response_interaction_v1",
            canvas_id: "canvas-approval",
            session_id: "session-interaction",
            turn_id: "turn-interaction",
            work_item_id: "work-item-interaction",
            title: "Quick check before continuing",
            blocks: [],
            actions: [
              {
                action_id: "action.proceed_with_recommendations",
                label: "Go with Forge's picks",
                action_type: "submit_with_recommendations",
              },
            ],
            state: { selected_route_id: "local_artifact" },
            recommended_state: { selected_route_id: "local_artifact" },
          },
        ],
      },
    ];
    continueResponseInteractionMock.mockResolvedValueOnce({
      response: "Recommended follow-up.",
      steps: [],
      response_interaction: null,
    });

    render(<AgentChatPanel />);

    await screen.findByText("Quick check before continuing");

    fireEvent.click(screen.getByRole("button", { name: "Go with Forge's picks" }));

    await waitFor(() => {
      expect(continueResponseInteractionMock).toHaveBeenCalledWith({
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        action_id: "action.proceed_with_recommendations",
        state: { selected_route_id: "local_artifact" },
      });
      expect(applyResponseInteractionMock).not.toHaveBeenCalled();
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

  it("applies saved follow-ups only when sending from that message bar", async () => {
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
            follow_up_anchor: expect.objectContaining({
              message_id: "msg-1",
            }),
          }),
        }),
      );
    });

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

  it("lets the user clear saved follow-up notes for one message", async () => {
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

  it("shows saved follow-up items in append order and sends them together", async () => {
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

    expect(screen.getByText("1.")).toBeInTheDocument();
    expect(screen.getByText("Remember I prefer short summaries.")).toBeInTheDocument();
    expect(screen.getByText("2.")).toBeInTheDocument();
    expect(screen.getByText("Keep the tone direct.")).toBeInTheDocument();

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
            follow_up_anchor: expect.objectContaining({
              message_id: "msg-1",
            }),
          }),
        }),
      );
    });
  });

  it("lets the user delete a single saved follow-up item", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("Saved in this chat")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Keep the tone direct." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(screen.getByText("2 saved in this chat")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("Delete saved follow-up 1"));

    await waitFor(() => {
      expect(screen.getByText("Saved in this chat")).toBeInTheDocument();
    });

    expect(screen.queryByText("Remember I prefer short summaries.")).not.toBeInTheDocument();
    expect(screen.getByText("Keep the tone direct.")).toBeInTheDocument();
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
            title: "Quick check before continuing",
            blocks: [
              {
                block_id: "route",
                block_type: "choice_group",
                label: "Approach",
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
                action_id: "action.proceed_with_recommendations",
                label: "Go with Forge's picks",
                action_type: "submit_with_recommendations",
              },
              {
                action_id: "action.continue",
                label: "Use my selections",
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
        title: "Forge wants to delegate this",
        blocks: [],
        actions: [
          {
            action_id: "action.recommend",
            label: "Go with Forge's picks",
            action_type: "submit_with_recommendations",
          },
        ],
        state: {},
      },
    });

    render(<AgentChatPanel />);

    await screen.findByText("Quick check before continuing");

    expect(screen.getAllByText("Quick check before continuing")).toHaveLength(1);
    expect(messageRendererPropsMock.mock.calls[0]?.[0]?.annotations).toBeUndefined();

    fireEvent.click(screen.getByRole("button", { name: "Use my selections" }));

    await waitFor(() => {
      expect(continueResponseInteractionMock).toHaveBeenCalledWith({
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        action_id: "action.continue",
        state: { selected_route_id: "recovery" },
      });
      expect(screen.getByRole("button", { name: "Go with Forge's picks" })).toBeInTheDocument();
    });

    expect(screen.queryByText("Quick check before continuing")).not.toBeInTheDocument();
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

  it("routes file preview events into the files panel", async () => {
    render(<AgentChatPanel />);

    window.dispatchEvent(new CustomEvent("ric:open-file", {
      detail: { path: "src/app/page.tsx" },
    }));

    await waitFor(() => {
      expect(setContextOpenMock).toHaveBeenCalledWith(true);
      expect(setResourceSubTabMock).toHaveBeenCalledWith("files");
      expect(setInteractionFileRequestMock).toHaveBeenCalledWith(
        expect.objectContaining({ path: "src/app/page.tsx" }),
      );
    });
  });

  it("routes program preview events into the programs panel", async () => {
    render(<AgentChatPanel />);

    window.dispatchEvent(new CustomEvent("ric:run-program", {
      detail: { path: "scripts/build.js", program_id: "file-123" },
    }));

    await waitFor(() => {
      expect(setContextOpenMock).toHaveBeenCalledWith(true);
      expect(setResourceSubTabMock).toHaveBeenCalledWith("programs");
      expect(setInteractionProgramRequestMock).toHaveBeenCalledWith(
        expect.objectContaining({ path: "scripts/build.js", programId: "file-123" }),
      );
    });
  });

  it("renders the integrated interaction dock inside the composer region", async () => {
    juliaAgentMock.messages = [
      {
        id: "assistant-interaction-dock",
        queryId: 1,
        role: "assistant",
        text: "Review this.",
        createdAt: "2026-03-31T00:00:00.000Z",
        annotations: [
          {
            schema: "response_interaction_v1",
            canvas_id: "canvas-dock",
            session_id: "session-dock",
            turn_id: "turn-dock",
            work_item_id: "work-item-dock",
            interaction_phase: "post_execution",
            title: "Here's where things stand",
            blocks: [],
            actions: [],
            state: {},
          },
        ],
      },
    ];

    render(<AgentChatPanel />);

    await screen.findByText("Here's where things stand");
    expect(screen.getByText("Here's where things stand")).toBeInTheDocument();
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

  it("passes the selected OpenAI model into Forge chat submits", async () => {
    openCodeContextMock.state.currentModel = "openai/gpt-5";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
      "Build this",
      expect.objectContaining({
        agent_active_model: "gpt-5",
        session_overrides: expect.objectContaining({
          selected_model_token: "openai/gpt-5",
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
        agent_active_model: "gpt-5",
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
        "Forge chat currently supports NVIDIA and OpenAI models. The selected model connection (google/gemini-3-pro-preview) will not be used in Forge chat.",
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
