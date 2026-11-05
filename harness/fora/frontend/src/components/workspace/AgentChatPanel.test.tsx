import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  NonstopRunResponse,
  SavedContextNoteRecord,
  WorkItemRecord,
} from "@/lib/api";
import type { AgentMessage } from "@/hooks/useAgent";
import type {
  ForgeIrbAction,
  ForgeIrbCanvas,
  ForgeIrbState,
} from "@/types/forgeIrb";
import type { Message } from "@/types/opencode";

type MockRoutingHeading = { name?: string; default_model?: string; guidance?: string };

type MockSettingsResponse = {
  plugin: {
    loop: {
      show_thinking: boolean;
      show_tool_details: boolean;
      show_governed_progress: boolean;
      show_followup_prompt: boolean;
      show_irb?: boolean;
      show_response_interaction_bar?: boolean;
      simple_message_mode?: boolean;
      thinking_display: string;
      control_policy?: string;
      continuation_mode?: string;
      access_scope?: string;
      memory_scope?: string;
      query_mode?: string;
      routing_headings?: MockRoutingHeading[];
      model_availability?: Record<string, unknown>;
    };
    tools: {
      capability_selection?: string[];
      execution_mode?: string;
    };
  };
};

const createRuntimeFileMock = vi.hoisted(() => vi.fn(async () => ({ file_id: "file-draw" })));
const setContextOpenMock = vi.hoisted(() => vi.fn());
const setResourceSubTabMock = vi.hoisted(() => vi.fn());
const setSidebarOpenMock = vi.hoisted(() => vi.fn());
const setSidebarTabMock = vi.hoisted(() => vi.fn());
const setMemoryOverlayOpenMock = vi.hoisted(() => vi.fn());
const setSessionsOverlayOpenMock = vi.hoisted(() => vi.fn());
const setStoreOverlayOpenMock = vi.hoisted(() => vi.fn());
const setViewsOverlayOpenMock = vi.hoisted(() => vi.fn());
const setInteractionFileRequestMock = vi.hoisted(() => vi.fn());
const setInteractionProgramRequestMock = vi.hoisted(() => vi.fn());
const bindSessionToProjectMock = vi.hoisted(() => vi.fn());
const getProjectForSessionMock = vi.hoisted(() => vi.fn(() => null as string | null));
const getSessionIdsForProjectMock = vi.hoisted(() => vi.fn(() => [] as string[]));
const setLastSessionForProjectMock = vi.hoisted(() => vi.fn());
const openDrawModalMock = vi.hoisted(() => vi.fn());
const workspaceStateMock = vi.hoisted(() => ({
  currentProjectId: null as string | null,
  isHydrated: true,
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
        control_policy: "forge_chooses",
        continuation_mode: "reply_once",
        routing_headings: [],
      },
      tools: {
        capability_selection: ["use_existing_tools", "create_tools"],
      },
    },
  })),
);
const listSavedContextNotesMock = vi.hoisted(() =>
  vi.fn(async (): Promise<{ count: number; records: SavedContextNoteRecord[] }> => ({
    count: 0,
    records: [],
  })),
);
const createSavedContextNoteMock = vi.hoisted(() =>
  vi.fn(
    async (payload: {
      project_id: string;
      session_id: string;
      assistant_message_id: string;
      content: string;
      order_index?: number;
      source?: Record<string, unknown> | null;
    }): Promise<{ record: SavedContextNoteRecord }> => ({
      record: {
        id: `${payload.assistant_message_id}:note-${payload.order_index ?? 0}`,
        schema_version: "forge.memory.v1.saved_context_note",
        user_id: "user-test",
        project_id: payload.project_id,
        session_id: payload.session_id,
        assistant_message_id: payload.assistant_message_id,
        content: payload.content,
        order_index: payload.order_index ?? 0,
        status: "active",
        source: payload.source ?? null,
        created_at: "2026-04-11T00:00:00.000Z",
        updated_at: "2026-04-11T00:00:00.000Z",
      },
    }),
  ),
);
const updateSavedContextNoteMock = vi.hoisted(() =>
  vi.fn(
    async (noteId: string, payload: { content?: string | null }): Promise<{ record: SavedContextNoteRecord }> => ({
      record: {
        id: noteId,
        schema_version: "forge.memory.v1.saved_context_note",
        user_id: "user-test",
        project_id: "project-test",
        session_id: "session-test",
        assistant_message_id: "msg-1",
        content: String(payload.content ?? ""),
        order_index: 0,
        status: "active",
        source: null,
        created_at: "2026-04-11T00:00:00.000Z",
        updated_at: "2026-04-11T00:00:01.000Z",
      },
    }),
  ),
);
const deleteSavedContextNoteMock = vi.hoisted(() => vi.fn(async () => undefined));
const runtimeModeMock = vi.hoisted(() => ({ mode: "dev" as "dev" | "publish" }));
const requestMock = vi.hoisted(() => vi.fn(async () => ({})));
const postSessionReportMock = vi.hoisted(() =>
  vi.fn(async (_payload?: Record<string, unknown>) => ({
    filename: "report.md",
    path: "/tmp/report.md",
    relative_path: "reports/inbox/report.md",
  })),
);
const toastMock = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  info: vi.fn(),
  warning: vi.fn(),
}));
const applyIrbActionMock = vi.hoisted(() =>
  vi.fn(async (): Promise<Record<string, unknown>> => ({
    session_id: "session-interaction",
    turn_id: "turn-interaction",
    work_item_id: "work-item-interaction",
    irb: null,
    continuation: {
      payload: {
        response: "Steered follow-up.",
        steps: [],
        irb: null,
      },
    },
  })),
);
const createNonstopRunResponse = vi.hoisted(() => (overrides: Record<string, unknown> = {}): NonstopRunResponse => ({
  run: {
    schema: "nonstop_run_state_v1",
    run_id: "nsr-test",
    project_id: "project-test",
    session_id: "session-test",
    status: "active",
    objective: "Build this",
    iteration: 1,
    budget: {
      max_iterations: 3,
      iterations_used: 1,
      max_consecutive_failures: 2,
      max_no_progress_iterations: 2,
    },
    last_action_truth: {
      schema: "action_truth_v1",
      summary: "Iteration one complete.",
      states: [
        { state: "planned", description: "Run Nonstop iteration 1." },
        { state: "attempted", description: "Dispatched one governed Forge turn." },
        { state: "next", description: "Continue from the latest checkpoint." },
      ],
    },
    next_intent: {
      intent_id: "intent-next",
      kind: "inspect",
      summary: "Continue from the latest checkpoint.",
    },
    checkpoints: [
      {
        checkpoint_id: "cp-1",
        run_id: "nsr-test",
        iteration: 1,
        summary: "Iteration one complete.",
        action_truth: {
          schema: "action_truth_v1",
          summary: "Iteration one complete.",
          states: [{ state: "attempted", description: "Dispatched one governed Forge turn." }],
        },
      },
    ],
    started_at: "2026-05-12T00:00:00+00:00",
    updated_at: "2026-05-12T00:00:01+00:00",
    ...(overrides.run as Record<string, unknown> | undefined),
  },
  controls: [
    { action_id: "nonstop.pause", action_type: "pause", label: "Pause" },
    { action_id: "nonstop.stop", action_type: "stop", label: "Stop" },
    { action_id: "nonstop.recover", action_type: "recover", label: "Recover" },
  ],
  iterations: [
    {
      iteration: 1,
      public_text: "Iteration one complete.",
      action_truth: {
        schema: "action_truth_v1",
        summary: "Iteration one complete.",
        states: [{ state: "attempted", description: "Dispatched one governed Forge turn." }],
      },
    },
  ],
  ...(overrides as Partial<NonstopRunResponse>),
}));
const listNonstopRunsMock = vi.hoisted(() =>
  vi.fn(async (): Promise<{ count: number; runs: unknown[] }> => ({ count: 0, runs: [] })),
);
const getNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse()),
);
const startNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse()),
);
const pauseNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse({
    run: { status: "paused", paused: true, stop_reason: "user_paused" },
    controls: [
      { action_id: "nonstop.resume", action_type: "resume", label: "Resume" },
      { action_id: "nonstop.stop", action_type: "stop", label: "Stop" },
      { action_id: "nonstop.recover", action_type: "recover", label: "Recover" },
    ],
  })),
);
const recoverNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse()),
);
const resumeNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse()),
);
const retryNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse()),
);
const stopNonstopRunMock = vi.hoisted(() =>
  vi.fn(async (): Promise<NonstopRunResponse> => createNonstopRunResponse({
    run: { status: "stopped", stopped: true, stop_reason: "user_stopped" },
    controls: [],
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
const updateSettingsMock = vi.hoisted(() => {
  const persisted = {
    plugin: {
      loop: {
        show_thinking: false,
        show_tool_details: false,
        show_governed_progress: false,
        show_followup_prompt: true,
        thinking_display: "expanded",
        control_policy: "forge_chooses",
        continuation_mode: "reply_once",
        access_scope: "project",
        memory_scope: "project",
        routing_headings: [] as MockRoutingHeading[],
      },
      tools: {
        capability_selection: ["use_existing_tools", "create_tools"] as string[],
      },
    },
  };
  const fn = vi.fn(async (patch: {
    plugin?: {
      loop?: {
        show_thinking?: boolean;
        show_tool_details?: boolean;
        show_governed_progress?: boolean;
        show_followup_prompt?: boolean;
        control_policy?: string;
        continuation_mode?: string;
        access_scope?: string;
        memory_scope?: string;
        routing_headings?: MockRoutingHeading[];
      };
      tools?: {
        capability_selection?: string[];
      };
    };
  }): Promise<MockSettingsResponse> => {
    persisted.plugin.loop = {
      ...persisted.plugin.loop,
      ...(patch.plugin?.loop ?? {}),
    };
    persisted.plugin.tools = {
      ...persisted.plugin.tools,
      ...(patch.plugin?.tools ?? {}),
    };
    return {
      plugin: {
        loop: { ...persisted.plugin.loop },
        tools: { ...persisted.plugin.tools },
      },
    };
  });
  return Object.assign(fn, {
    resetPersisted() {
      persisted.plugin.loop.show_thinking = false;
      persisted.plugin.loop.show_tool_details = false;
      persisted.plugin.loop.show_governed_progress = false;
      persisted.plugin.loop.show_followup_prompt = true;
      persisted.plugin.loop.thinking_display = "expanded";
      persisted.plugin.loop.control_policy = "forge_chooses";
      persisted.plugin.loop.continuation_mode = "reply_once";
      persisted.plugin.loop.access_scope = "project";
      persisted.plugin.loop.memory_scope = "project";
      persisted.plugin.loop.routing_headings = [];
      persisted.plugin.tools.capability_selection = ["use_existing_tools", "create_tools"];
      delete (persisted.plugin.loop as { work_mode?: string }).work_mode;
      delete (persisted.plugin.loop as { taskation_mode?: string }).taskation_mode;
      delete (persisted.plugin.loop as { agent_structure?: string }).agent_structure;
    },
  });
});
const messageRendererPropsMock = vi.hoisted(() => vi.fn());
const openCodeContextMock = vi.hoisted(() => ({
  state: {
    connected: true,
    error: null as string | null,
    messages: [{ id: "msg-1", role: "assistant" }] as Message[],
    parts: new Map([["msg-1", []]]),
    streaming: false,
    currentAgent: "build",
    currentModel: "openai/gpt-5",
    needsProviderSetup: false,
    agents: [{ name: "build" }, { name: "plan" }],
    models: [{ id: "gpt-5", providerID: "openai" }],
    supportedModels: [{ id: "gpt-5", providerID: "openai" }],
    sessions: [] as Array<{ id: string; title?: string }>,
    sessionStatuses: {} as Record<string, { type: string }>,
    session: { id: "session-test", title: "" },
    agentUnavailable: null as { code: string; message: string; agentUrl: string | null } | null,
  },
  retryAgentConnection: vi.fn(async () => false),
  sendCommand: vi.fn(),
  sendShell: vi.fn(),
  searchFiles: vi.fn(async () => []),
  createSession: vi.fn(async () => ({ id: "session-new" })),
  selectSession: vi.fn(async () => {}),
  forkSession: vi.fn(async () => ({ id: "session-fork" })),
  refreshSessionStatuses: vi.fn(async () => ({})),
  updateSessionTitle: vi.fn(async () => {}),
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
  sendLetterFollowup: vi.fn(),
  cancelQuery: vi.fn(),
  clearConversation: vi.fn(),
  truncateLastUserTurn: vi.fn(),
  runtimeId: null as string | null,
  letterRuntime: null as { nodes: Array<{ id: string }> } | null,
}));

vi.mock("@/hooks/useForgeRuntimeMode", () => ({
  useForgeRuntimeMode: () => runtimeModeMock.mode,
}));

vi.mock("@/lib/toast", () => ({
  toast: toastMock,
}));

vi.mock("@/lib/api", () => ({
  applyIrbAction: applyIrbActionMock,
  request: requestMock,
  postSessionReport: postSessionReportMock,
  createSavedContextNote: createSavedContextNoteMock,
  createRuntimeFile: createRuntimeFileMock,
  deleteSavedContextNote: deleteSavedContextNoteMock,
  getNonstopRun: getNonstopRunMock,
  getSettings: getSettingsMock,
  listNonstopRuns: listNonstopRunsMock,
  listSavedContextNotes: listSavedContextNotesMock,
  listWorkItems: listWorkItemsMock,
  pauseNonstopRun: pauseNonstopRunMock,
  recoverNonstopRun: recoverNonstopRunMock,
  resumeNonstopRun: resumeNonstopRunMock,
  retryNonstopRun: retryNonstopRunMock,
  startNonstopRun: startNonstopRunMock,
  stopNonstopRun: stopNonstopRunMock,
  updateSavedContextNote: updateSavedContextNoteMock,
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
  WORK_ITEMS_CHANGED_EVENT: "julia:work-items-changed",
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
    setMemoryOverlayOpen: setMemoryOverlayOpenMock,
    setSessionsOverlayOpen: setSessionsOverlayOpenMock,
    setStoreOverlayOpen: setStoreOverlayOpenMock,
    setViewsOverlayOpen: setViewsOverlayOpenMock,
    setInteractionFileRequest: setInteractionFileRequestMock,
    setInteractionProgramRequest: setInteractionProgramRequestMock,
  }),
}));

vi.mock("@/lib/projectSessionBindings", () => ({
  PROJECT_SESSION_BINDINGS_EVENT: "julia:project-session-bindings-changed",
  bindSessionToProject: bindSessionToProjectMock,
  getProjectForSession: getProjectForSessionMock,
  getSessionIdsForProject: getSessionIdsForProjectMock,
  getProjectSessionBindings: () => ({}),
  getLastSessionForProject: () => null,
  setLastSessionForProject: setLastSessionForProjectMock,
}));

vi.mock("./QueryBar", () => ({
  QueryBar: ({
    inputId,
    mode,
    onSubmit,
    onChangeMode,
    onCycleAgent,
    onChangeControlPolicy,
    onChangeContinuationMode,
    onChangeAccessScope,
    onChangeMemoryScope,
    onChangeCapabilitySelection,
    onChangeTaskationMode,
    continuationMode,
    taskationMode,
    submitLabel,
    submitDisabled,
    activeIrb,
    onIrbAction,
  }: {
    inputId: string;
    mode?: string;
    onSubmit: (value: string) => void;
    onChangeMode?: (mode: string) => void;
    onCycleAgent?: (direction: "next" | "prev") => void;
    onChangeControlPolicy?: (mode: string) => void;
    onChangeContinuationMode?: (mode: string) => void;
    onChangeAccessScope?: (scope: string) => void;
    onChangeMemoryScope?: (scope: string) => void;
    onChangeCapabilitySelection?: (selection: string[]) => void;
    onChangeTaskationMode?: (mode: string) => void;
    continuationMode?: string;
    taskationMode?: string;
    submitLabel?: string;
    submitDisabled?: boolean;
    activeIrb?: ForgeIrbCanvas | null;
    onIrbAction?: (canvas: ForgeIrbCanvas, action: ForgeIrbAction, state: ForgeIrbState) => void;
  }) => {
    const canvas = activeIrb ?? null;
    return (
    <div data-testid={inputId} id={inputId}>
      {canvas?.title ? <div>{canvas.title}</div> : null}
      {Array.isArray(canvas?.actions)
        ? canvas.actions.map((action) => (
            <button
              key={`dock-${action.action_id}`}
              type="button"
              onClick={() =>
                onIrbAction?.(
                  canvas,
                  action,
                  action.action_type === "submit_with_recommendations"
                    ? { ...(canvas.recommended_state || {}) }
                    : { ...canvas.state, choices: { ...canvas.state.choices, selected_route_id: "recovery" } },
                )
              }
            >
              {action.label || action.action_id}
            </button>
          ))
        : null}
      <div aria-label={`${inputId}-mode-state`}>{mode ?? "build"}</div>
      <div aria-label={`${inputId}-taskation-state`}>{taskationMode ?? "single_agent"}</div>
      <div aria-label={`${inputId}-continuation-state`}>{continuationMode ?? "reply_once"}</div>
      <div aria-label={`${inputId}-submit-label`}>{submitLabel ?? "Send query"}</div>
      <button aria-label={`${inputId}-mode-plan`} onClick={() => onChangeMode?.("plan")} type="button">
        Plan Mode
      </button>
      <button aria-label={`${inputId}-nonstop-mode`} onClick={() => onChangeContinuationMode?.("nonstop")} type="button">
        Nonstop
      </button>
      <button aria-label={`${inputId}-mode-multi-agent`} onClick={() => onChangeTaskationMode?.("multi_agent")} type="button">
        Multi Agent
      </button>
      <button
        aria-label={`${inputId}-mode-super-multi-agent`}
        onClick={() => onChangeTaskationMode?.("super_multi_agent")}
        type="button"
      >
        Super Multi Agent
      </button>
      <button aria-label={`${inputId}-mode-cycle-prev`} onClick={() => onCycleAgent?.("prev")} type="button">
        Previous Mode
      </button>
      <button onClick={() => onChangeControlPolicy?.("forge_chooses")} type="button">
        Forge chooses
      </button>
      <button onClick={() => onChangeControlPolicy?.("i_choose")} type="button">
        I choose
      </button>
      <button aria-label={`${inputId}-access-workspace`} onClick={() => onChangeAccessScope?.("workspace")} type="button">
        All Projects Access
      </button>
      <button aria-label={`${inputId}-memory-project`} onClick={() => onChangeMemoryScope?.("project")} type="button">
        Project Memory
      </button>
      <button aria-label={`${inputId}-capability-existing`} onClick={() => onChangeCapabilitySelection?.(["use_existing_tools"])} type="button">
        Use Existing Tools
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
        aria-label={`${inputId}-toggle-thinking`}
        onClick={() => onSubmit("/toggle-thinking")}
        type="button"
      >
        Toggle Thinking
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
        aria-label={`${inputId}-provider`}
        onClick={() => onSubmit("/provider")}
        type="button"
      >
        Provider
      </button>
      <button
        aria-label={`${inputId}-memory`}
        onClick={() => onSubmit("/memory")}
        type="button"
      >
        Memory
      </button>
      <button
        aria-label={`${inputId}-agents`}
        onClick={() => onSubmit("/agents")}
        type="button"
      >
        Agents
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
        aria-label={`${inputId}-bare-slash`}
        onClick={() => onSubmit("/")}
        type="button"
      >
        Bare Slash
      </button>
      <button
        aria-label={`${inputId}-stop`}
        onClick={() => onSubmit("/stop")}
        type="button"
      >
        Stop
      </button>
      <button
        aria-label={`${inputId}-themes`}
        onClick={() => onSubmit("/themes")}
        type="button"
      >
        Themes
      </button>
      <button
        aria-label={`${inputId}-draw`}
        onClick={() => onSubmit("/draw")}
        type="button"
      >
        Draw
      </button>
      <button
        aria-label={`${inputId}-redo`}
        onClick={() => onSubmit("/redo")}
        type="button"
      >
        Redo
      </button>
      <button
        aria-label={`${inputId}-redo-spaced`}
        onClick={() => onSubmit("/ redo")}
        type="button"
      >
        Redo Spaced
      </button>
      <button
        aria-label={`${inputId}-slash-structured`}
        onClick={() =>
          onSubmit(
            JSON.stringify({
              text: "/explain src/components\npreserve the newline",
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
    );
  },
}));

vi.mock("./MessageRenderer", () => ({
  MessageRenderer: ({
    annotations,
    showReasoning,
    thinkingDisplay,
    showToolDetails,
    showGovernedProgress,
    onIrbAction,
  }: {
    annotations?: Record<string, unknown>[];
    showReasoning: boolean;
    thinkingDisplay: string;
    showToolDetails?: boolean;
    showGovernedProgress?: boolean;
    onIrbAction?: (canvas: ForgeIrbCanvas, action: ForgeIrbAction, state: ForgeIrbState) => void;
  }) => {
    messageRendererPropsMock({
      annotations,
      showReasoning,
      thinkingDisplay,
      showToolDetails,
      showGovernedProgress,
      onIrbAction,
    });
    const localState = {
      selected_file_refs: [],
      selected_tool_ids: [],
      selected_runnable_file_refs: [],
      selected_program_refs: [],
      selected_resource_ids: [],
      selected_model_token: null,
      choices: { selected_route_id: "local_artifact" },
      toggles: {},
      configuration: {},
      tool_approvals: {},
    } as ForgeIrbState;
    const canvas = {
      schema: "forge_irb_v2",
      irb_id: "irb-interaction",
      project_id: "project-test",
      session_id: "session-interaction",
      turn_id: "turn-interaction",
      work_item_id: "work-item-interaction",
      mode: "i_choose",
      status: "waiting",
      title: "Renderer response controls",
      blocks: [],
      actions: [],
      state: localState,
      recommended_state: localState,
      resources: [],
    } as ForgeIrbCanvas;
    return (
      <div>
        <div>{`${showReasoning ? "shown" : "hidden"}:${thinkingDisplay}`}</div>
        <div>{showToolDetails ? "tools" : "no-tools"}</div>
        <div>{showGovernedProgress ? "governed" : "no-governed"}</div>
        <button
          aria-label="apply-interaction"
          onClick={() =>
            onIrbAction?.(
              canvas,
              { action_id: "action.apply_selection", action_type: "apply_selection", label: "Apply interaction" },
              localState,
            )
          }
          type="button"
        >
          Apply interaction
        </button>
        <button
          aria-label="continue-interaction"
          onClick={() =>
            onIrbAction?.(
              canvas,
              { action_id: "action.continue", action_type: "continue_with_selection", label: "Continue interaction" },
              { ...localState, choices: { selected_route_id: "recovery" } },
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
    openDrawModal: openDrawModalMock,
    closeDrawModal: vi.fn(),
    drawCanvasRef: { current: null },
    drawModalRef: { current: null },
    drawCloseButtonRef: { current: null },
    drawingRef: { current: false },
    drawLastPointRef: { current: null },
    clearDrawCanvas: vi.fn(),
    attachDrawToQuery: vi.fn(),
    saveDrawToFiles: vi.fn(),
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

function createForgeIrbState(overrides: Partial<ForgeIrbState> = {}): ForgeIrbState {
  return {
    selected_file_refs: [],
    selected_tool_ids: [],
    selected_runnable_file_refs: [],
    selected_program_refs: [],
    selected_resource_ids: [],
    selected_model_token: null,
    choices: {},
    toggles: {},
    configuration: {},
    tool_approvals: {},
    ...overrides,
  };
}

function createForgeIrbCanvas(overrides: Partial<ForgeIrbCanvas> = {}): ForgeIrbCanvas {
  return {
    schema: "forge_irb_v2",
    irb_id: "irb-test",
    project_id: "project-test",
    session_id: "session-interaction",
    turn_id: "turn-interaction",
    work_item_id: "work-item-interaction",
    mode: "i_choose",
    status: "waiting",
    title: "Quick check before continuing",
    summary: "",
    blocks: [],
    actions: [],
    state: createForgeIrbState(),
    recommended_state: createForgeIrbState(),
    resources: [],
    ...overrides,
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
    irb: ForgeIrbCanvas | null;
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
    irb:
      overrides.irb ??
      createForgeIrbCanvas({
        irb_id: `irb-${workItemId}`,
        session_id: "session-task",
        turn_id: `turn-${workItemId}`,
        work_item_id: workItemId,
        title: `Controls for ${workItemId}`,
        actions: [
          {
            action_id: `action-${workItemId}`,
            label: `Continue ${workItemId}`,
            action_type: "continue_with_selection",
          },
        ],
        state: createForgeIrbState({ choices: { selected_route_id: "local_artifact" } }),
      }),
    response_interaction: null,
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
    window.localStorage.setItem("julia-response-surface-mode", "irb");
    updateSettingsMock.resetPersisted();
    runtimeModeMock.mode = "dev";
    requestMock.mockClear();
    postSessionReportMock.mockClear();
    toastMock.error.mockClear();
    toastMock.success.mockClear();
    toastMock.info.mockClear();
    juliaAgentMock.runtimeId = null;
    juliaAgentMock.letterRuntime = null;
    applyIrbActionMock.mockClear();
    applyIrbActionMock.mockResolvedValue({
      session_id: "session-interaction",
      turn_id: "turn-interaction",
      work_item_id: "work-item-interaction",
      irb: null,
      continuation: {
        payload: {
          response: "Steered follow-up.",
          steps: [],
          irb: null,
        },
      },
    });
    createRuntimeFileMock.mockClear();
    getSettingsMock.mockClear();
    getNonstopRunMock.mockClear();
    listNonstopRunsMock.mockClear();
    pauseNonstopRunMock.mockClear();
    recoverNonstopRunMock.mockClear();
    resumeNonstopRunMock.mockClear();
    retryNonstopRunMock.mockClear();
    startNonstopRunMock.mockClear();
    stopNonstopRunMock.mockClear();
    listWorkItemsMock.mockClear();
    messageRendererPropsMock.mockClear();
    updateWorkItemMock.mockClear();
    juliaAgentMock.ingestResponseEnvelope.mockClear();
    juliaAgentMock.messages = [];
    juliaAgentMock.steps = [];
    juliaAgentMock.error = null;
    juliaAgentMock.isStreaming = false;
    juliaAgentMock.sendQuery.mockClear();
    juliaAgentMock.cancelQuery.mockClear();
    juliaAgentMock.clearConversation.mockClear();
    juliaAgentMock.truncateLastUserTurn.mockClear();
    createSavedContextNoteMock.mockClear();
    updateSavedContextNoteMock.mockClear();
    deleteSavedContextNoteMock.mockClear();
    listSavedContextNotesMock.mockClear();
    openCodeContextMock.createSession.mockClear();
    openCodeContextMock.selectSession.mockClear();
    openCodeContextMock.forkSession.mockClear();
    openCodeContextMock.refreshSessionStatuses.mockClear();
    openCodeContextMock.updateSessionTitle.mockClear();
    openCodeContextMock.sendCommand.mockClear();
    openCodeContextMock.sendShell.mockClear();
    openCodeContextMock.setCurrentAgent.mockClear();
    openCodeContextMock.setCurrentModel.mockClear();
    openCodeContextMock.setCurrentVariant.mockClear();
    openCodeContextMock.state.messages = [
      { id: "msg-1", sessionID: "session-test", role: "assistant", agent: "build", time: { created: 1 } } as Message,
    ];
    openCodeContextMock.state.parts = new Map([["msg-1", []]]);
    openCodeContextMock.state.currentAgent = "build";
    openCodeContextMock.state.currentModel = "openai/gpt-5";
    openCodeContextMock.state.error = null;
    openCodeContextMock.state.connected = true;
    openCodeContextMock.state.needsProviderSetup = false;
    openCodeContextMock.state.agentUnavailable = null;
    openCodeContextMock.retryAgentConnection.mockClear();
    openCodeContextMock.state.agents = [{ name: "build" }, { name: "plan" }];
    openCodeContextMock.state.supportedModels = [
      { id: "gpt-5", providerID: "openai" },
      { id: "gpt-5-mini", providerID: "openai" },
    ];
    openCodeContextMock.state.session = { id: "session-test", title: "" };
    openCodeContextMock.state.sessions = [];
    openCodeContextMock.state.sessionStatuses = {};
    updateSettingsMock.mockClear();
    setContextOpenMock.mockClear();
    setResourceSubTabMock.mockClear();
    setSidebarOpenMock.mockClear();
    setSidebarTabMock.mockClear();
    setMemoryOverlayOpenMock.mockClear();
    setSessionsOverlayOpenMock.mockClear();
    setStoreOverlayOpenMock.mockClear();
    setViewsOverlayOpenMock.mockClear();
    setInteractionFileRequestMock.mockClear();
    setInteractionProgramRequestMock.mockClear();
    bindSessionToProjectMock.mockClear();
    getProjectForSessionMock.mockClear();
    getProjectForSessionMock.mockReturnValue(null);
    getSessionIdsForProjectMock.mockClear();
    getSessionIdsForProjectMock.mockReturnValue([]);
    setLastSessionForProjectMock.mockClear();
    openDrawModalMock.mockClear();
    workspaceStateMock.currentProjectId = null;
    workspaceStateMock.isHydrated = true;
    listWorkItemsMock.mockResolvedValue({
      count: 0,
      work_items: [],
    });
    listNonstopRunsMock.mockResolvedValue({ count: 0, runs: [] });
    getNonstopRunMock.mockResolvedValue(createNonstopRunResponse());
    startNonstopRunMock.mockResolvedValue(createNonstopRunResponse());
    pauseNonstopRunMock.mockResolvedValue(createNonstopRunResponse({
      run: { status: "paused", paused: true, stop_reason: "user_paused" },
      controls: [
        { action_id: "nonstop.resume", action_type: "resume", label: "Resume" },
        { action_id: "nonstop.stop", action_type: "stop", label: "Stop" },
        { action_id: "nonstop.recover", action_type: "recover", label: "Recover" },
      ],
    }));
    recoverNonstopRunMock.mockResolvedValue(createNonstopRunResponse());
    resumeNonstopRunMock.mockResolvedValue(createNonstopRunResponse());
    retryNonstopRunMock.mockResolvedValue(createNonstopRunResponse());
    stopNonstopRunMock.mockResolvedValue(createNonstopRunResponse({
      run: { status: "stopped", stopped: true, stop_reason: "user_stopped" },
      controls: [],
    }));
    window.localStorage.removeItem("forge.workspace.memoryReadScope");
    listSavedContextNotesMock.mockResolvedValue({
      count: 0,
      records: [],
    });
  });

  it("shows heading, export, view work, and query bar in Dev", async () => {
    render(<AgentChatPanel />);
    expect(await screen.findByRole("textbox", { name: "Session heading" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "export" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "feedback" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "view work" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "token usage" })).toBeInTheDocument();
    expect(document.getElementById("workspace-query-input")).toBeTruthy();
  });

  it("hides the IRB chip strip when IRB is off", async () => {
    window.localStorage.setItem("julia-response-surface-mode", "simple");
    juliaAgentMock.messages = [
      {
        id: "assistant-irb",
        queryId: 1,
        role: "assistant",
        text: "Need a choice",
        createdAt: "2026-08-16T00:00:00.000Z",
        annotations: [
          {
            schema: "forge_irb_v2",
            irb_id: "irb.hidden",
            title: "Hidden",
            blocks: [],
            actions: [],
            state: {},
          },
        ],
      },
    ];
    render(<AgentChatPanel />);
    expect(await screen.findByRole("button", { name: "view work" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "irb00" })).toBeNull();
  });

  it("stacks IRB chips when IRB is on", async () => {
    window.localStorage.setItem("julia-response-surface-mode", "irb");
    juliaAgentMock.messages = [
      {
        id: "assistant-irb-1",
        queryId: 1,
        role: "assistant",
        text: "first",
        createdAt: "2026-08-16T00:00:00.000Z",
        annotations: [
          {
            schema: "forge_irb_v2",
            irb_id: "irb.alpha",
            title: "One",
            blocks: [],
            actions: [],
            state: {},
          },
        ],
      },
      {
        id: "assistant-irb-2",
        queryId: 2,
        role: "assistant",
        text: "second",
        createdAt: "2026-08-16T00:00:01.000Z",
        annotations: [
          {
            schema: "forge_irb_v2",
            irb_id: "irb.beta",
            title: "Two",
            blocks: [],
            actions: [],
            state: {},
          },
        ],
      },
    ];
    render(<AgentChatPanel />);
    expect(await screen.findByRole("button", { name: "irb00" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "irb01" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "view work" })).toBeInTheDocument();
  });

  it("copies the whole conversation when export is clicked", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    juliaAgentMock.messages = [
      {
        id: "user-export",
        queryId: 1,
        role: "user",
        text: "hello export",
        createdAt: "2026-08-16T00:00:00.000Z",
      },
    ];
    render(<AgentChatPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "export" }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalled();
    });
    expect(String(writeText.mock.calls[0]?.[0] ?? "")).toContain("hello export");
    expect(toastMock.success).toHaveBeenCalled();
  });

  it("copies the session and saves a feedback report from the heading", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    postSessionReportMock.mockResolvedValue({
      filename: "2026-08-17T143022Z-frozen-chat.md",
      path: "/tmp/report.md",
      relative_path: "reports/inbox/2026-08-17T143022Z-frozen-chat.md",
    });
    juliaAgentMock.messages = [
      {
        id: "user-feedback",
        queryId: 1,
        role: "user",
        text: "hello feedback",
        createdAt: "2026-08-16T00:00:00.000Z",
      },
    ];
    render(<AgentChatPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "feedback" }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalled();
    });
    expect(String(writeText.mock.calls[0]?.[0] ?? "")).toContain("hello feedback");
    fireEvent.change(screen.getByRole("textbox", { name: "Feedback note" }), {
      target: { value: "Chat froze after Enter." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => {
      expect(postSessionReportMock).toHaveBeenCalled();
    });
    expect(postSessionReportMock.mock.calls[0]?.[0]).toEqual(
      expect.objectContaining({
        note: "Chat froze after Enter.",
        session_id: "session-test",
        transcript: expect.stringContaining("hello feedback"),
      }),
    );
    expect(toastMock.success).toHaveBeenCalled();
    await waitFor(() => {
      expect(screen.queryByRole("textbox", { name: "Feedback note" })).toBeNull();
    });
  });

  it("hides session chrome in Publish", async () => {
    runtimeModeMock.mode = "publish";
    render(<AgentChatPanel />);
    expect(screen.queryByRole("textbox", { name: "Session heading" })).toBeNull();
    expect(screen.queryByRole("button", { name: "export" })).toBeNull();
    expect(screen.queryByRole("button", { name: "feedback" })).toBeNull();
    expect(screen.queryByRole("button", { name: "view work" })).toBeNull();
    expect(screen.queryByRole("button", { name: "token usage" })).toBeNull();
    expect(document.getElementById("workspace-query-input")).toBeTruthy();
  });

  it("loads reasoning display from canonical settings", async () => {
    render(<AgentChatPanel />);

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalledTimes(1);
      expect(screen.getByText("hidden:expanded")).toBeInTheDocument();
    });
  });

  it("waits for workspace hydration before loading task work items", async () => {
    workspaceStateMock.isHydrated = false;
    workspaceStateMock.currentProjectId = "project-hydrated";
    const { rerender } = render(<AgentChatPanel />);

    await screen.findByText("Workspace ready");
    expect(listWorkItemsMock).not.toHaveBeenCalled();

    workspaceStateMock.isHydrated = true;
    rerender(<AgentChatPanel />);

    await waitFor(() => {
      expect(listWorkItemsMock).toHaveBeenCalledWith(
        { limit: 200, projectId: "project-hydrated" },
        expect.any(AbortSignal),
      );
    });
  });

  it("does not load unscoped task work items while the active project is unsettled", async () => {
    workspaceStateMock.isHydrated = true;
    workspaceStateMock.currentProjectId = null;
    const { rerender } = render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    expect(listWorkItemsMock).not.toHaveBeenCalled();

    workspaceStateMock.currentProjectId = "project-ready";
    rerender(<AgentChatPanel />);

    await waitFor(() => {
      expect(listWorkItemsMock).toHaveBeenCalledWith(
        { limit: 200, projectId: "project-ready" },
        expect.any(AbortSignal),
      );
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

  it("forks a new thread from a transcript message", async () => {
    workspaceStateMock.currentProjectId = "project-123";
    openCodeContextMock.state.session = { id: "session-test", title: "" };
    openCodeContextMock.state.messages = [
      { id: "msg-1", sessionID: "session-test", role: "assistant", agent: "build", time: { created: 1 } } as Message,
    ];
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);

    render(<AgentChatPanel />);

    fireEvent.click(await screen.findByLabelText("Continue from this message in a new session"));

    await waitFor(() => {
      expect(openCodeContextMock.forkSession).toHaveBeenCalledWith("session-test", undefined);
      expect(bindSessionToProjectMock).toHaveBeenCalledWith("project-123", "session-fork");
      expect(setLastSessionForProjectMock).toHaveBeenCalledWith("project-123", "session-fork");
    });
  });

  it("does not render an unbound runtime session inside the selected project", async () => {
    workspaceStateMock.currentProjectId = "project-empty";
    openCodeContextMock.state.messages = [
      { id: "msg-random", role: "assistant", agent: "build", time: { created: 1 } },
    ];
    openCodeContextMock.state.session = { id: "session-random", title: "" };
    getSessionIdsForProjectMock.mockReturnValue([]);
    getProjectForSessionMock.mockReturnValue(null);

    render(<AgentChatPanel />);

    await waitFor(() => expect(getSettingsMock).toHaveBeenCalledTimes(1));
    expect(messageRendererPropsMock).not.toHaveBeenCalled();
    expect(screen.getByText("No response in this project yet")).toBeInTheDocument();
    expect(screen.getByText(/files, and follow-ups tied to this project/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open Files" })).toBeInTheDocument();
  });

  it("filters OpenCode transcript messages to the active project session", async () => {
    workspaceStateMock.currentProjectId = "project-active";
    openCodeContextMock.state.session = { id: "session-active", title: "" };
    openCodeContextMock.state.messages = [
      { id: "msg-active", sessionID: "session-active", role: "assistant", agent: "build", time: { created: 1 } } as Message,
      { id: "msg-stale", sessionID: "session-stale", role: "assistant", agent: "plan", time: { created: 2 } } as Message,
      { id: "msg-unscoped", role: "assistant", agent: "plan", time: { created: 3 } } as Message,
    ];
    openCodeContextMock.state.parts = new Map([
      ["msg-active", []],
      ["msg-stale", []],
      ["msg-unscoped", []],
    ]);
    getSessionIdsForProjectMock.mockReturnValue(["session-active"]);
    getProjectForSessionMock.mockImplementation((sessionId?: string | null) =>
      sessionId === "session-active" ? "project-active" : null,
    );

    const { container } = render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    const authors = Array.from(container.querySelectorAll(".workspace-message-card__author")).map((node) =>
      node.textContent?.trim(),
    );
    expect(authors).toEqual(["Build"]);
    expect(container.querySelectorAll(".workspace-message-card")).toHaveLength(1);
  });

  it("opens the projects panel from the no-project empty state", async () => {
    openCodeContextMock.state.messages = [];
    openCodeContextMock.state.parts = new Map();
    openCodeContextMock.state.session = { id: "session-empty", title: "" };

    render(<AgentChatPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Open Projects" }));

    expect(setSidebarOpenMock).toHaveBeenCalledWith(true);
    expect(setSidebarTabMock).toHaveBeenCalledWith("projects");
  });

  it("opens the models rail from the missing-provider empty state", async () => {
    const openContext = vi.fn();
    openCodeContextMock.state.messages = [];
    openCodeContextMock.state.parts = new Map();
    openCodeContextMock.state.currentModel = "";
    openCodeContextMock.state.needsProviderSetup = true;

    render(<AgentChatPanel isContextVisible={false} onToggleContext={openContext} />);

    fireEvent.click(await screen.findByRole("button", { name: "Open Models" }));

    expect(setContextOpenMock).toHaveBeenCalledWith(true);
    expect(setResourceSubTabMock).toHaveBeenCalledWith("models");
    expect(openContext).toHaveBeenCalledTimes(1);
  });

  it("says the agent is unreachable, keeps the model and retries on demand", async () => {
    openCodeContextMock.state.agentUnavailable = {
      code: "agent_unavailable",
      message: "Can't reach the agent at http://127.0.0.1:7201. Your model is kept; retrying every 10 s.",
      agentUrl: "http://127.0.0.1:7201",
    };
    openCodeContextMock.state.needsProviderSetup = false;
    openCodeContextMock.state.error = "agent letter failed: <urlopen error [Errno 111] Connection refused>";

    render(<AgentChatPanel />);

    const alerts = await screen.findAllByRole("alert");
    expect(alerts).toHaveLength(1);
    expect(alerts[0]).toHaveTextContent("Can't reach the agent at http://127.0.0.1:7201");
    expect(screen.queryByText(/Connect a Fora model connection/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(openCodeContextMock.retryAgentConnection).toHaveBeenCalled());
  });

  it("opens the project's session from the chat alone (no sidebar mounted, as in narrow windows)", async () => {
    workspaceStateMock.currentProjectId = "project-narrow";
    openCodeContextMock.state.session = { id: "session-elsewhere", title: "" };
    openCodeContextMock.state.sessions = [
      { id: "session-elsewhere", title: "" },
      { id: "session-of-project", title: "Mine" },
    ];
    getSessionIdsForProjectMock.mockReturnValue(["session-of-project"]);
    getProjectForSessionMock.mockReturnValue(null);
    openCodeContextMock.selectSession.mockClear();

    render(<AgentChatPanel />);

    await waitFor(() => expect(openCodeContextMock.selectSession).toHaveBeenCalledWith("session-of-project"));
  });

  it("rewrites a raw agent connection failure into plain words", async () => {
    openCodeContextMock.state.error = "agent letter failed: <urlopen error [Errno 111] Connection refused>";

    render(<AgentChatPanel />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The agent didn't answer, so the message was not sent. Start the agent, then use Redo.",
    );
    await waitFor(() => expect(openCodeContextMock.retryAgentConnection).toHaveBeenCalled());
  });

  it("treats the backend's plain 'agent isn't reachable' sentence as an agent connection failure", async () => {
    openCodeContextMock.state.error = "The agent isn't reachable right now. Check that it's running and try again.";

    render(<AgentChatPanel />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The agent didn't answer, so the message was not sent. Start the agent, then use Redo.",
    );
    await waitFor(() => expect(openCodeContextMock.retryAgentConnection).toHaveBeenCalled());
  });

  it("renders raw runtime fetch failures as an actionable workspace alert", async () => {
    openCodeContextMock.state.error = "Failed to fetch";

    render(<AgentChatPanel />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Fora's connection to its local API is retrying. Check that the API is running, then refresh the workspace.",
    );
    expect(screen.queryByText("Failed to fetch")).not.toBeInTheDocument();
  });

  it("creates and binds a project session before sending from an empty project", async () => {
    workspaceStateMock.currentProjectId = "project-empty";
    openCodeContextMock.state.session = { id: "session-random", title: "" };
    getSessionIdsForProjectMock.mockReturnValue([]);
    getProjectForSessionMock.mockReturnValue(null);

    render(<AgentChatPanel />);

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(openCodeContextMock.createSession).toHaveBeenCalledTimes(1);
      expect(openCodeContextMock.createSession).toHaveBeenCalledWith("Build this");
      expect(bindSessionToProjectMock).toHaveBeenCalledWith("project-empty", "session-new");
      expect(setLastSessionForProjectMock).toHaveBeenCalledWith("project-empty", "session-new");
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({ session_id: "session-new" }),
      );
    });
  });

  it("starts and controls a scoped Nonstop run from the workspace composer", async () => {
    workspaceStateMock.currentProjectId = "project-test";
    openCodeContextMock.state.session = { id: "session-test", title: "" };
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    listNonstopRunsMock.mockResolvedValue({ count: 0, runs: [] });
    startNonstopRunMock.mockResolvedValueOnce(createNonstopRunResponse({
      iterations: [
        {
          iteration: 1,
          public_text: "Iteration one complete.",
          action_truth: {
            schema: "action_truth_v1",
            summary: "Iteration one complete.",
            states: [{ state: "attempted", description: "Dispatched one governed Forge turn." }],
          },
          super_multi_agent_run_graph: {
            schema: "super_multi_agent_run_graph_v1",
            run_id: "smar-test",
          },
        },
      ],
    }));

    render(<AgentChatPanel />);

    fireEvent.click(await screen.findByLabelText("workspace-query-input-nonstop-mode"));
    await waitFor(() => expect(updateSettingsMock).toHaveBeenCalledWith({
      plugin: { loop: { continuation_mode: "nonstop" } },
    }));

    expect(await screen.findByLabelText("Nonstop run controls")).toHaveTextContent("Ready for the next prompt");
    expect(screen.getByLabelText("workspace-query-input-submit-label")).toHaveTextContent("Start Nonstop");

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(startNonstopRunMock).toHaveBeenCalledWith(expect.objectContaining({
        project_id: "project-test",
        session_id: "session-test",
        objective: "Build this",
        selected_model_token: "openai/gpt-5",
        agent_structure: "single",
        capability_selection: ["use_existing_tools", "create_tools"],
        control_policy: "forge_chooses",
        memory_scope: "project",
        access_scope: "project",
        run_immediately: true,
        max_auto_iterations: 1,
      }));
    });
    expect(juliaAgentMock.sendQuery).not.toHaveBeenCalled();
    expect(juliaAgentMock.ingestResponseEnvelope).toHaveBeenCalledWith(expect.objectContaining({
      public_text: "Iteration one complete.",
      super_multi_agent_run_graph: expect.objectContaining({ run_id: "smar-test" }),
    }));
    expect(screen.getByLabelText("Nonstop run controls")).toHaveTextContent("Iteration 1 / 3");
    expect(screen.getByRole("button", { name: "Pause" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(pauseNonstopRunMock).toHaveBeenCalledWith("nsr-test", { maxIterations: 1 }));
    expect(screen.getByLabelText("Nonstop run controls")).toHaveTextContent("user paused");

    fireEvent.click(screen.getByRole("button", { name: "Tools" }));
    expect(setContextOpenMock).toHaveBeenCalledWith(true);
    expect(setResourceSubTabMock).toHaveBeenCalledWith("tools");
  });

  it("does not send the first prompt into a project after the user switches away during session creation", async () => {
    workspaceStateMock.currentProjectId = "project-empty";
    openCodeContextMock.state.session = { id: "session-random", title: "" };
    getSessionIdsForProjectMock.mockReturnValue([]);
    getProjectForSessionMock.mockReturnValue(null);
    let resolveCreatedSession: (value: { id: string }) => void = () => {};
    openCodeContextMock.createSession.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveCreatedSession = resolve;
      }),
    );

    const { rerender } = render(<AgentChatPanel />);

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(openCodeContextMock.createSession).toHaveBeenCalledWith("Build this");
    });

    workspaceStateMock.currentProjectId = "project-other";
    rerender(<AgentChatPanel />);

    await act(async () => {
      resolveCreatedSession({ id: "session-created-after-switch" });
      await Promise.resolve();
    });

    expect(bindSessionToProjectMock).toHaveBeenCalledWith(
      "project-empty",
      "session-created-after-switch",
    );
    expect(juliaAgentMock.sendQuery).not.toHaveBeenCalled();
  });

  it("renames a generic active project session from the first prompt before sending", async () => {
    workspaceStateMock.currentProjectId = "project-active";
    openCodeContextMock.state.session = {
      id: "session-existing",
      title: "New session - 2026-04-24T12:00:00.000Z",
    };
    openCodeContextMock.state.sessions = [
      {
        id: "session-existing",
        title: "New session - 2026-04-24T12:00:00.000Z",
      },
    ];
    getSessionIdsForProjectMock.mockReturnValue(["session-existing"]);
    getProjectForSessionMock.mockReturnValue("project-active");

    render(<AgentChatPanel />);

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(openCodeContextMock.updateSessionTitle).toHaveBeenCalledWith("session-existing", "Build this");
      expect(openCodeContextMock.createSession).not.toHaveBeenCalled();
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({ session_id: "session-existing" }),
      );
    });
  });

  it("updates reasoning visibility through /toggle-thinking and opens the Models rail for /models", async () => {
    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("workspace-query-input-toggle-thinking"));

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
    expect(setResourceSubTabMock).toHaveBeenCalledWith("models");
  });

  it("does not execute removed slash commands", async () => {
    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("workspace-query-input-provider"));
    fireEvent.click(screen.getByLabelText("workspace-query-input-agents"));

    expect(setContextOpenMock).not.toHaveBeenCalled();
    expect(setResourceSubTabMock).not.toHaveBeenCalled();
  });

  it("keeps /toggle-thinking as the settings-backed reasoning command", async () => {
    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-toggle-thinking"));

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
  });

  it("does not toggle removed visibility commands", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("no-tools");
    await screen.findByText("no-governed");
    fireEvent.click(screen.getByLabelText("workspace-query-input-details"));
    fireEvent.click(screen.getByLabelText("workspace-query-input-governed"));

    expect(updateSettingsMock).not.toHaveBeenCalled();
    expect(screen.getByText("no-tools")).toBeInTheDocument();
    expect(screen.getByText("no-governed")).toBeInTheDocument();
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
          control_policy: "forge_chooses",
          continuation_mode: "reply_once",
        },
        tools: {
          capability_selection: ["use_existing_tools", "create_tools"],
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
    workspaceStateMock.currentProjectId = "project-test";
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    getProjectForSessionMock.mockReturnValue("project-test");
    openCodeContextMock.state.messages = [
      { id: "msg-1", sessionID: "session-test", role: "assistant", agent: "build", time: { created: 1 } } as Message,
      { id: "msg-2", sessionID: "session-test", role: "assistant", agent: "build", time: { created: 2 } } as Message,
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
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("1 saved context note")).toBeInTheDocument();
    });

    const messageBars = Array.from(document.querySelectorAll("[data-followup-message-id]"));
    expect(messageBars).toHaveLength(2);
    expect(messageBars[0]?.textContent).toContain("1 saved context note");
    expect(messageBars[1]?.textContent).not.toContain("1 saved context note");
  });

  it("lets the user edit saved context under an assistant response", async () => {
    workspaceStateMock.currentProjectId = "project-test";
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    getProjectForSessionMock.mockReturnValue("project-test");

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await screen.findByText("Saved context");

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Edit saved context 1"), {
      target: { value: "Keep summaries short and direct." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(updateSavedContextNoteMock).toHaveBeenCalledWith("msg-1:note-0", {
        content: "Keep summaries short and direct.",
      });
      expect(screen.getByText("Keep summaries short and direct.")).toBeInTheDocument();
    });
  });

  it("renders memory context only from backend memory trace annotations", async () => {
    openCodeContextMock.state.messages = [];
    openCodeContextMock.state.parts = new Map();
    juliaAgentMock.messages = [
      {
        id: "assistant-memory",
        queryId: 1,
        role: "assistant",
        text: "Done.",
        createdAt: "2026-04-11T00:00:00.000Z",
        annotations: [
          {
            memory_trace: {
              schema: "forge_memory_trace_v1",
              selected_memory_scope: "current_project",
              included_durable_memory_ids: ["memory-1"],
              included_summary_ids: ["summary-1"],
              included_note_ids: ["note-1"],
              included_instruction_blocks: ["workspace_instructions", "project_instructions"],
              excluded_candidates: [{ id: "memory-2", reason: "conflict" }],
              token_budget: {
                memory_tokens_used: 12,
                summary_tokens_used: 20,
              },
            },
          },
        ],
      },
    ];

    render(<AgentChatPanel />);

    fireEvent.click(await screen.findByText("Memory context"));

    expect(screen.getByText("Context trace")).toBeInTheDocument();
    expect(screen.getByText("Records included: 1 memories, 1 summaries, 1 saved notes, 0 recent messages.")).toBeInTheDocument();
    expect(screen.getByText("Instructions included: workspace yes, project yes.")).toBeInTheDocument();
  });

  it("labels failed memory resolution as a context warning", async () => {
    openCodeContextMock.state.messages = [];
    openCodeContextMock.state.parts = new Map();
    juliaAgentMock.messages = [
      {
        id: "assistant-memory-error",
        queryId: 1,
        role: "assistant",
        text: "Done.",
        createdAt: "2026-04-11T00:00:00.000Z",
        annotations: [
          {
            memory_trace: {
              schema: "forge_memory_trace_v1",
              selected_memory_scope: "current_session",
              included_durable_memory_ids: [],
              included_summary_ids: [],
              included_note_ids: [],
              included_recent_message_ids: [],
              included_instruction_blocks: ["workspace_instructions"],
              memory_context_error: { type: "KeyError", message: "missing runtime session" },
              token_budget: {
                memory_tokens_used: 0,
                summary_tokens_used: 0,
              },
            },
          },
        ],
      },
    ];

    render(<AgentChatPanel />);

    fireEvent.click(await screen.findByText("Context warning"));

    expect(screen.getByText("Memory resolver: KeyError missing runtime session")).toBeInTheDocument();
    expect(screen.getByText("Instructions included: workspace yes, project no.")).toBeInTheDocument();
  });

  it("binds slash-created sessions to the active project for /new", async () => {
    workspaceStateMock.currentProjectId = "project-123";

    render(<AgentChatPanel />);

    fireEvent.click(screen.getByLabelText("workspace-query-input-new"));

    await waitFor(() => {
      expect(openCodeContextMock.createSession).toHaveBeenCalledTimes(1);
      expect(bindSessionToProjectMock).toHaveBeenCalledWith("project-123", "session-new");
      expect(setLastSessionForProjectMock).toHaveBeenCalledWith("project-123", "session-new");
      expect(openCodeContextMock.selectSession).toHaveBeenCalledWith("session-new");
      expect(juliaAgentMock.clearConversation).not.toHaveBeenCalled();
    });
  });

  it("shows the error and binds no phantom session if createSession throws for /new", async () => {
    // The session provider already falls back to a local session when the
    // engine is offline; a throw that still reaches /new is a real failure, so
    // the controller must not invent a second, unbound session id.
    workspaceStateMock.currentProjectId = "project-123";
    openCodeContextMock.createSession.mockRejectedValueOnce(new Error("Engine offline"));

    render(<AgentChatPanel />);

    fireEvent.click(screen.getByLabelText("workspace-query-input-new"));

    await waitFor(() => {
      expect(openCodeContextMock.createSession).toHaveBeenCalledTimes(1);
      expect(toastMock.error).toHaveBeenCalledWith("Engine offline");
    });
    expect(bindSessionToProjectMock).not.toHaveBeenCalled();
    expect(setLastSessionForProjectMock).not.toHaveBeenCalled();
    expect(juliaAgentMock.clearConversation).not.toHaveBeenCalled();
    expect(toastMock.success).not.toHaveBeenCalledWith("New session started.");
  });

  it("does not cancel query when submitting slash commands or bare slash while streaming", async () => {
    juliaAgentMock.isStreaming = true;

    render(<AgentChatPanel />);

    // Submitting bare slash does not cancel query
    fireEvent.click(screen.getByLabelText("workspace-query-input-bare-slash"));
    expect(juliaAgentMock.cancelQuery).not.toHaveBeenCalled();

    // Submitting /memory does not cancel query
    fireEvent.click(screen.getByLabelText("workspace-query-input-memory"));
    expect(juliaAgentMock.cancelQuery).not.toHaveBeenCalled();
    expect(setMemoryOverlayOpenMock).toHaveBeenCalledWith(true);
  });

  it("stops streaming when submitting /stop", async () => {
    juliaAgentMock.isStreaming = true;

    render(<AgentChatPanel />);

    fireEvent.click(screen.getByLabelText("workspace-query-input-stop"));
    expect(juliaAgentMock.cancelQuery).toHaveBeenCalledTimes(1);
  });

  it("opens the draw modal for /draw", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-draw"));

    expect(openDrawModalMock).toHaveBeenCalledWith("query");
  });

  it("opens the Memory Manager for /memory", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-memory"));

    expect(setMemoryOverlayOpenMock).toHaveBeenCalledWith(true);
  });

  it("opens the centered session overview for /sessions", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-sessions"));

    expect(setSessionsOverlayOpenMock).toHaveBeenCalledWith(true);
    expect(setSidebarTabMock).not.toHaveBeenCalledWith("sessions");
  });

  it("preserves multiline slash arguments and forwards file parts to OpenCode commands", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-slash-structured"));

    await waitFor(() => {
      expect(openCodeContextMock.sendCommand).toHaveBeenCalledWith({
        command: "explain",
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

  it("executes /redo and / redo slash commands by truncating last turn and re-submitting prompt", async () => {
    workspaceStateMock.currentProjectId = "project-redo-test";
    juliaAgentMock.messages = [
      {
        id: "msg-user-1",
        role: "user",
        text: "Initial question",
        queryId: 1,
        createdAt: "2026-04-11T00:00:00.000Z",
      },
      {
        id: "msg-asst-1",
        role: "assistant",
        text: "Initial answer",
        queryId: 1,
        createdAt: "2026-04-11T00:01:00.000Z",
      },
      {
        id: "msg-user-2",
        role: "user",
        text: "Message to redo",
        queryId: 2,
        createdAt: "2026-04-11T00:02:00.000Z",
      },
      {
        id: "msg-asst-2",
        role: "assistant",
        text: "Old answer",
        queryId: 2,
        createdAt: "2026-04-11T00:03:00.000Z",
      },
    ];
    juliaAgentMock.truncateLastUserTurn.mockReturnValue({
      text: "Message to redo",
      queryId: 2,
      remainingMessages: [
        {
          id: "msg-user-1",
          role: "user",
          text: "Initial question",
          queryId: 1,
          createdAt: "2026-04-11T00:00:00.000Z",
        },
        {
          id: "msg-asst-1",
          role: "assistant",
          text: "Initial answer",
          queryId: 1,
          createdAt: "2026-04-11T00:01:00.000Z",
        },
      ],
      remainingSteps: [],
    });

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-redo"));

    await waitFor(() => {
      expect(juliaAgentMock.truncateLastUserTurn).toHaveBeenCalled();
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Message to redo",
        expect.objectContaining({
          recent_session_messages: expect.arrayContaining([
            expect.objectContaining({ content: "Initial question" }),
            expect.objectContaining({ content: "Initial answer" }),
          ]),
        }),
      );
    });
    const callContext = juliaAgentMock.sendQuery.mock.calls.at(-1)?.[1] as {
      recent_session_messages?: Array<{ content?: string }>;
    };
    const contents = (callContext?.recent_session_messages ?? []).map((m) => m.content);
    expect(contents).not.toContain("Message to redo");
    expect(contents).not.toContain("Old answer");
  });

  it("executes redo when clicking the Redo button in transcript", async () => {
    workspaceStateMock.currentProjectId = "project-redo-btn-test";
    juliaAgentMock.messages = [
      {
        id: "msg-user-1",
        role: "user",
        text: "Question 1",
        queryId: 1,
        createdAt: "2026-04-11T00:00:00.000Z",
      },
      {
        id: "msg-asst-1",
        role: "assistant",
        text: "Answer 1",
        queryId: 1,
        createdAt: "2026-04-11T00:01:00.000Z",
      },
    ];
    juliaAgentMock.truncateLastUserTurn.mockReturnValue({
      text: "Question 1",
      queryId: 1,
      remainingMessages: [],
      remainingSteps: [],
    });

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");
    const redoBtn = screen.getByRole("button", { name: /redo last message/i });
    expect(redoBtn).toBeInTheDocument();

    fireEvent.click(redoBtn);

    await waitFor(() => {
      expect(juliaAgentMock.truncateLastUserTurn).toHaveBeenCalled();
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Question 1",
        expect.objectContaining({
          recent_session_messages: [],
        }),
      );
    });
  });

  it("keeps project task records out of the single-agent chat surface", async () => {
    workspaceStateMock.currentProjectId = "project-task-surface";
    listWorkItemsMock.mockResolvedValue({
      count: 2,
      work_items: [
        createTaskWorkItem({
          work_item_id: "task-frontend",
          title: "Frontend polish",
          updated_at: "2026-04-11T00:10:00.000Z",
          irb: createForgeIrbCanvas({
            irb_id: "irb-task-frontend",
            session_id: "session-task",
            turn_id: "turn-task-frontend",
            work_item_id: "task-frontend",
            title: "Frontend controls",
            actions: [
              {
                action_id: "action-task-frontend",
                label: "Continue frontend",
                action_type: "continue_with_selection",
              },
            ],
            state: createForgeIrbState({ choices: { selected_route_id: "local_artifact" } }),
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
          irb: createForgeIrbCanvas({
            irb_id: "irb-task-backend",
            session_id: "session-task",
            turn_id: "turn-task-backend",
            work_item_id: "task-backend",
            title: "Backend controls",
            actions: [
              {
                action_id: "action-task-backend",
                label: "Continue backend",
                action_type: "continue_with_selection",
              },
            ],
            state: createForgeIrbState({ choices: { selected_route_id: "delegate" } }),
          }),
          task: {
            task_heading: "Backend",
            selected_model_token: "openai/gpt-5-mini",
          },
        }),
      ],
    });

    render(<AgentChatPanel />);

    await waitFor(() => {
      expect(listWorkItemsMock).toHaveBeenCalled();
    });
    expect(screen.queryByText("Live task board")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Task model")).not.toBeInTheDocument();
    expect(screen.queryByText("Frontend controls")).not.toBeInTheDocument();
    expect(screen.queryByText("Backend controls")).not.toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-submit")).toBeInTheDocument();
  });

  it("keeps composer response controls visible when legacy hidden-control settings are loaded", async () => {
    getSettingsMock.mockResolvedValueOnce({
      plugin: {
        loop: {
          show_thinking: false,
          show_tool_details: false,
          show_governed_progress: false,
          show_followup_prompt: true,
          show_irb: false,
          show_response_interaction_bar: false,
          thinking_display: "expanded",
          query_mode: "forge_choose",
          routing_headings: [],
        },
        tools: {
          execution_mode: "dynamic_both",
        },
      },
    });
    juliaAgentMock.messages = [
      {
        id: "assistant-hidden-controls",
        queryId: 1,
        role: "assistant",
        text: "Review this.",
        createdAt: "2026-04-11T00:00:00.000Z",
        annotations: [
          createForgeIrbCanvas({
            irb_id: "irb-hidden-controls",
            session_id: "session-task",
            turn_id: "turn-task-hidden",
            work_item_id: "task-hidden-controls",
            title: "Hidden response controls",
            actions: [
              {
                action_id: "action-hidden-controls",
                label: "Continue hidden",
                action_type: "continue_with_selection",
              },
            ],
          }) as unknown as Record<string, unknown>,
        ],
      },
    ];

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");

    expect(screen.getByText("Hidden response controls")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue hidden" })).toBeInTheDocument();
    expect(screen.getByLabelText("workspace-query-input-submit")).toBeInTheDocument();
  });

  it("migrates legacy simple-message settings into final control axes", async () => {
    getSettingsMock.mockResolvedValueOnce({
      plugin: {
        loop: {
          show_thinking: false,
          show_tool_details: false,
          show_governed_progress: false,
          show_followup_prompt: true,
          show_irb: true,
          show_response_interaction_bar: true,
          simple_message_mode: true,
          thinking_display: "expanded",
          query_mode: "user_choose",
          routing_headings: [],
        },
        tools: {
          execution_mode: "dynamic_both",
        },
      },
    });

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          control_policy: "i_choose",
          continuation_mode: "reply_once",
          capability_selection: ["use_existing_tools", "create_tools"],
          session_overrides: expect.objectContaining({
            control_policy: "i_choose",
            continuation_mode: "reply_once",
            capability_selection: ["use_existing_tools", "create_tools"],
          }),
          captured_turn_context: expect.objectContaining({
            control_policy: "i_choose",
            continuation_mode: "reply_once",
            capability_selection: ["use_existing_tools", "create_tools"],
          }),
        }),
      );
    });
    const context = juliaAgentMock.sendQuery.mock.calls.at(-1)?.[1] as Record<string, unknown>;
    expect(context).not.toHaveProperty("query_mode");
    expect(context).not.toHaveProperty("simple_message_mode");
  });

  it("does not bind free-text submits to stale selected task work items", async () => {
    workspaceStateMock.currentProjectId = "project-task-submit";
    getSettingsMock.mockResolvedValueOnce({
      plugin: {
        loop: {
          show_thinking: false,
          show_tool_details: false,
          show_governed_progress: false,
          show_followup_prompt: true,
          thinking_display: "expanded",
          control_policy: "forge_chooses",
          continuation_mode: "reply_once",
          model_availability: {
            parent: ["openai/gpt-5", "openai/gpt-5-mini"],
            child: ["openai/gpt-5-mini"],
            parent_specializations: {
              "openai/gpt-5": "coordination",
              "openai/gpt-5-mini": "backend parent",
            },
            child_specializations: {
              "openai/gpt-5-mini": "implementation",
            },
          },
        },
        tools: {
          capability_selection: ["use_existing_tools", "create_tools"],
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

    await waitFor(() => {
      expect(listWorkItemsMock).toHaveBeenCalled();
    });
    fireEvent.click(screen.getByLabelText("workspace-query-input-mode-multi-agent"));
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          taskation_mode: "multi",
          model_availability: expect.objectContaining({
            parent: ["openai/gpt-5", "openai/gpt-5-mini"],
            child: ["openai/gpt-5-mini"],
            parent_specializations: expect.objectContaining({
              "openai/gpt-5": "coordination",
            }),
            child_specializations: expect.objectContaining({
              "openai/gpt-5-mini": "implementation",
            }),
          }),
          session_overrides: expect.objectContaining({
            selected_model_token: "openai/gpt-5",
            taskation_mode: "multi",
            model_availability: expect.objectContaining({
              parent_specializations: expect.objectContaining({
                "openai/gpt-5": "coordination",
              }),
            }),
          }),
          captured_turn_context: expect.objectContaining({
            taskation_mode: "multi",
            model_availability: expect.objectContaining({
              child_specializations: expect.objectContaining({
                "openai/gpt-5-mini": "implementation",
              }),
            }),
          }),
        }),
      );
    });
    const context = juliaAgentMock.sendQuery.mock.calls.at(-1)?.[1] as Record<string, unknown>;
    expect(context).not.toHaveProperty("multi_agent_guild_presets");
    expect(context.work_item_id).toBeUndefined();
    expect(context.work_item_ref).toBeUndefined();
    expect(context.active_work_item_id).toBeUndefined();
  });

  it("sends the selected Super Multi Agent mode in Forge chat context", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("workspace-query-input-mode-super-multi-agent"));
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          // Canonical product mode (legacy super_multi_agent → god)
          taskation_mode: "multi",
          session_overrides: expect.objectContaining({
            taskation_mode: "multi",
          }),
          captured_turn_context: expect.objectContaining({
            taskation_mode: "multi",
          }),
        }),
      );
    });
  });

  it("routes IRB actions through the dedicated action endpoint", async () => {
    openCodeContextMock.state.session = { id: "session-interaction", title: "" };

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("apply-interaction"));

    await waitFor(() => {
      expect(applyIrbActionMock).toHaveBeenCalledWith(expect.objectContaining({
        irb_id: "irb-interaction",
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        project_id: null,
        action_id: "action.apply_selection",
        action_type: "apply_selection",
        state: expect.objectContaining({
          choices: { selected_route_id: "local_artifact" },
        }),
      }));
    });

    fireEvent.click(screen.getByLabelText("continue-interaction"));

    await waitFor(() => {
      expect(applyIrbActionMock).toHaveBeenCalledWith(expect.objectContaining({
        irb_id: "irb-interaction",
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        project_id: null,
        action_id: "action.continue",
        action_type: "continue_with_selection",
        state: expect.objectContaining({
          choices: { selected_route_id: "recovery" },
        }),
      }));
      expect(juliaAgentMock.ingestResponseEnvelope).toHaveBeenCalledWith({
        response: "Steered follow-up.",
        steps: [],
        irb: null,
      });
    });
  });

  it("sends a letter-path IRB answer over the normal send with the pick in words", async () => {
    // 8 Oct live fault 8: the answer went out as a bare HTTP post with the
    // button label as its only words and none of the session's settings.
    openCodeContextMock.state.session = { id: "session-interaction", title: "" };
    juliaAgentMock.runtimeId = "rt_letter";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("continue-interaction"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Continue interaction (picked: recovery)",
        expect.objectContaining({
          latest_kind: "human_answered",
          runtime_id: "rt_letter",
          irb_id: "irb-interaction",
          text: "Continue interaction (picked: recovery)",
          state: expect.objectContaining({ choices: { selected_route_id: "recovery" } }),
          persist_session_exchange: true,
          session_overrides: expect.objectContaining({ selected_model_token: expect.any(String) }),
        }),
      );
    });
    expect(applyIrbActionMock).not.toHaveBeenCalled();
  });

  it("ignores stale IRB continuations after switching project sessions", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    openCodeContextMock.state.session = { id: "session-a", title: "" };
    openCodeContextMock.state.messages = [
      { id: "msg-1", sessionID: "session-a", role: "assistant", agent: "build", time: { created: 1 } } as Message,
    ];
    getSessionIdsForProjectMock.mockImplementation((projectId?: string | null) => {
      if (projectId === "project-a") return ["session-a"];
      if (projectId === "project-b") return ["session-b"];
      return [];
    });
    getProjectForSessionMock.mockImplementation((sessionId?: string | null) => {
      if (sessionId === "session-a") return "project-a";
      if (sessionId === "session-b") return "project-b";
      return null;
    });
    let resolveIrbAction: (value: Record<string, unknown>) => void = () => {};
    applyIrbActionMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveIrbAction = resolve;
      }),
    );

    const { rerender } = render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("continue-interaction"));

    await waitFor(() => {
      expect(applyIrbActionMock).toHaveBeenCalledTimes(1);
    });

    workspaceStateMock.currentProjectId = "project-b";
    openCodeContextMock.state.session = { id: "session-b", title: "" };
    rerender(<AgentChatPanel />);

    await act(async () => {
      resolveIrbAction({
        irb: null,
        continuation: {
          payload: {
            response: "Stale follow-up.",
            steps: [],
            irb: null,
          },
        },
      });
      await Promise.resolve();
    });

    expect(juliaAgentMock.ingestResponseEnvelope).not.toHaveBeenCalled();
  });

  it("ignores stale IRB continuations when the canvas session no longer matches the active session", async () => {
    workspaceStateMock.currentProjectId = "project-a";
    openCodeContextMock.state.session = { id: "session-b", title: "" };
    getSessionIdsForProjectMock.mockImplementation((projectId?: string | null) => {
      if (projectId === "project-a") return ["session-a", "session-b"];
      return [];
    });
    getProjectForSessionMock.mockImplementation((sessionId?: string | null) => {
      if (sessionId === "session-a" || sessionId === "session-b") return "project-a";
      return null;
    });
    juliaAgentMock.messages = [
      {
        id: "assistant-stale-session-canvas",
        queryId: 1,
        role: "assistant",
        text: "Stale controls.",
        createdAt: "2026-03-31T00:00:00.000Z",
        annotations: [
          createForgeIrbCanvas({
            irb_id: "irb-stale-session",
            session_id: "session-a",
            turn_id: "turn-session-a",
            work_item_id: "work-item-stale-session",
            title: "Stale session controls",
            actions: [
              {
                action_id: "action.continue",
                action_type: "continue_with_selection",
                label: "Use stale controls",
              },
            ],
          }) as unknown as Record<string, unknown>,
        ],
      },
    ];
    let resolveIrbAction: (value: Record<string, unknown>) => void = () => {};
    applyIrbActionMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveIrbAction = resolve;
      }),
    );

    render(<AgentChatPanel />);

    await screen.findByText("Stale session controls");
    fireEvent.click(screen.getByRole("button", { name: "Use stale controls" }));

    await waitFor(() => {
      expect(applyIrbActionMock).toHaveBeenCalledWith(expect.objectContaining({
        session_id: "session-a",
      }));
    });

    await act(async () => {
      resolveIrbAction({
        irb: null,
        continuation: {
          payload: {
            response: "Wrong session follow-up.",
            steps: [],
            irb: null,
          },
        },
      });
      await Promise.resolve();
    });

    expect(juliaAgentMock.ingestResponseEnvelope).not.toHaveBeenCalled();
  });

  it("refreshes work-item records after interaction submits without rendering the task board", async () => {
    workspaceStateMock.currentProjectId = "project-interaction";
    getProjectForSessionMock.mockReturnValue("project-interaction");
    openCodeContextMock.state.session = { id: "session-interaction", title: "" };
    openCodeContextMock.state.messages = [
      { id: "msg-1", sessionID: "session-interaction", role: "assistant", agent: "build", time: { created: 1 } } as Message,
    ];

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
            irb: createForgeIrbCanvas({
              irb_id: "irb-recovered",
              session_id: "session-interaction",
              turn_id: "turn-interaction",
              work_item_id: "work-item-interaction",
              title: "Recovered task controls",
              actions: [
                {
                  action_id: "action.recommend",
                  label: "Use recovered controls",
                  action_type: "submit_with_recommendations",
                },
              ],
              recommended_state: createForgeIrbState({ choices: { selected_route_id: "local_artifact" } }),
              state: createForgeIrbState({ choices: { selected_route_id: "local_artifact" } }),
            }),
          }),
        ],
      });

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("continue-interaction"));

    await waitFor(() => {
      expect(listWorkItemsMock).toHaveBeenCalledTimes(2);
    });
    expect(screen.queryByText("Live task board")).not.toBeInTheDocument();
    expect(screen.queryByText("Recovered task")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Task model")).not.toBeInTheDocument();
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
            ...createForgeIrbCanvas({
              irb_id: "irb-approval",
              session_id: "session-interaction",
              turn_id: "turn-interaction",
              work_item_id: "work-item-interaction",
              title: "Quick check before continuing",
              actions: [
                {
                  action_id: "action.proceed_with_recommendations",
                  label: "Go with Forge's picks",
                  action_type: "submit_with_recommendations",
                },
              ],
              state: createForgeIrbState({
                choices: { selected_route_id: "manual" },
              }),
              recommended_state: createForgeIrbState({
                choices: { selected_route_id: "local_artifact" },
              }),
            }),
          },
        ],
      },
    ];
    applyIrbActionMock.mockResolvedValueOnce({
      irb: null,
      continuation: {
        payload: {
          response: "Recommended follow-up.",
          steps: [],
          irb: null,
        },
      },
    });

    render(<AgentChatPanel />);

    await screen.findByText("Quick check before continuing");

    fireEvent.click(screen.getByRole("button", { name: "Go with Forge's picks" }));

    await waitFor(() => {
      expect(applyIrbActionMock).toHaveBeenCalledWith(expect.objectContaining({
        irb_id: "irb-approval",
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        project_id: null,
        action_id: "action.proceed_with_recommendations",
        action_type: "submit_with_recommendations",
        state: expect.objectContaining({
          choices: { selected_route_id: "local_artifact" },
        }),
      }));
    });
  });

  it("sends the selected decision policy in Forge chat context", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: "I choose" }));
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          control_policy: "i_choose",
          session_overrides: expect.objectContaining({
            control_policy: "i_choose",
          }),
        }),
      );
    });
    const context = juliaAgentMock.sendQuery.mock.calls.at(-1)?.[1] as Record<string, unknown>;
    expect(context).not.toHaveProperty("query_mode");
  });

  it("sends the selected Build or Plan work mode in Forge chat context", async () => {
    openCodeContextMock.state.agents = [{ name: "build" }];
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    expect(screen.getByLabelText("workspace-query-input-mode-state")).toHaveTextContent("build");
    fireEvent.click(screen.getByLabelText("workspace-query-input-mode-plan"));
    expect(screen.getByLabelText("workspace-query-input-mode-state")).toHaveTextContent("plan");
    expect(openCodeContextMock.setCurrentAgent).not.toHaveBeenCalledWith("plan");

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          work_mode: "plan",
          agent_mode: "plan",
          captured_turn_context: expect.objectContaining({
            work_mode: "plan",
            agent_mode: "plan",
          }),
          session_overrides: expect.objectContaining({
            work_mode: "plan",
            agent_mode: "plan",
          }),
        }),
      );
    });
  });

  it("sends selected access, memory, and capability options in Forge chat context", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByLabelText("workspace-query-input-access-workspace"));
    fireEvent.click(screen.getByLabelText("workspace-query-input-memory-project"));
    fireEvent.click(screen.getByLabelText("workspace-query-input-capability-existing"));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledWith({
        plugin: {
          tools: {
            capability_selection: ["use_existing_tools"],
          },
        },
      });
    });

    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          access_scope: "workspace",
          memory_scope: "project",
          capability_selection: ["use_existing_tools"],
          taskation_mode: "single",
          captured_turn_context: expect.objectContaining({
            schema: "forge_captured_turn_context_v1",
            taskation_mode: "single",
            access_scope: "workspace",
            memory_scope: "project",
            capability_selection: ["use_existing_tools"],
            selected_file_refs: [],
            selected_tool_ids: [],
            selected_program_refs: [],
          }),
          session_overrides: expect.objectContaining({
            access_scope: "workspace",
            memory_scope: "project",
            capability_selection: ["use_existing_tools"],
            taskation_mode: "single",
          }),
        }),
      );
      expect(window.localStorage.getItem("forge.workspace.memoryReadScope")).toBe("project");
    });
  });

  it("sends recent visible transcript context for Forge memory rehydration", async () => {
    juliaAgentMock.messages = [
      {
        id: "julia-user-name",
        queryId: 1,
        role: "user",
        text: "I am Jeshwanth",
        createdAt: "2026-04-11T00:00:00.000Z",
      },
      {
        id: "julia-assistant-name",
        queryId: 1,
        role: "assistant",
        text: "Hi Jeshwanth.",
        createdAt: "2026-04-11T00:00:01.000Z",
      },
    ];

    render(<AgentChatPanel />);

    await screen.findAllByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      const context = juliaAgentMock.sendQuery.mock.calls[0]?.[1] as Record<string, unknown>;
      expect(context.persist_session_exchange).toBe(true);
      expect(context.recent_session_messages).toEqual([
        expect.objectContaining({
          id: "julia-user-name",
          role: "user",
          content: "I am Jeshwanth",
        }),
        expect.objectContaining({
          id: "julia-assistant-name",
          role: "assistant",
          content: "Hi Jeshwanth.",
        }),
      ]);
    });
  });

  it("restores the remembered composer memory read scope on reload", async () => {
    window.localStorage.setItem("forge.workspace.memoryReadScope", "project");

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
      expect(juliaAgentMock.sendQuery).toHaveBeenCalledWith(
        "Build this",
        expect.objectContaining({
          memory_scope: "project",
          session_overrides: expect.objectContaining({
            memory_scope: "project",
          }),
        }),
      );
    });
  });

  it("applies saved follow-ups only when sending from that message bar", async () => {
    workspaceStateMock.currentProjectId = "project-test";
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    getProjectForSessionMock.mockReturnValue("project-test");
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("1 saved context note")).toBeInTheDocument();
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
        expect.not.objectContaining({
          session_overrides: expect.objectContaining({
            chat_memory_notes: expect.any(Array),
          }),
        }),
      );
    });
  });

  it("lets the user clear saved follow-up notes for one message", async () => {
    workspaceStateMock.currentProjectId = "project-test";
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    getProjectForSessionMock.mockReturnValue("project-test");
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("1 saved context note")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Clear saved context" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(screen.queryByText("1 saved context note")).not.toBeInTheDocument();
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
    workspaceStateMock.currentProjectId = "project-test";
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    getProjectForSessionMock.mockReturnValue("project-test");
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("1 saved context note")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Keep the tone direct." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("2 saved context notes")).toBeInTheDocument();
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
    workspaceStateMock.currentProjectId = "project-test";
    getSessionIdsForProjectMock.mockReturnValue(["session-test"]);
    getProjectForSessionMock.mockReturnValue("project-test");
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");

    fireEvent.click(screen.getByRole("button", { name: /Add a follow-up/i }));
    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Remember I prefer short summaries." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("1 saved context note")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Save to project context" })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("Add context, ask a follow-up, or refine..."), {
      target: { value: "Keep the tone direct." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save to project context" }));

    await waitFor(() => {
      expect(screen.getByText("2 saved context notes")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("Delete saved context 1"));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(screen.getByText("1 saved context note")).toBeInTheDocument();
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

  it("keeps one active IRB panel and strips duplicate history annotations", async () => {
    openCodeContextMock.state.session = { id: "session-interaction", title: "" };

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
            ...createForgeIrbCanvas({
              irb_id: "irb-approval",
              session_id: "session-interaction",
              turn_id: "turn-interaction",
              work_item_id: "work-item-interaction",
              title: "Quick check before continuing",
              blocks: [
                {
                  block_id: "route",
                  block_type: "choose",
                  label: "Approach",
                  state_key: "selected_route_id",
                  options: [
                    { option_id: "local_artifact", label: "Local", value: "local_artifact" },
                    { option_id: "delegate", label: "Delegate", value: "delegate" },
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
              state: createForgeIrbState({
                choices: { selected_route_id: "local_artifact" },
              }),
            }),
          },
        ],
      },
    ];
    applyIrbActionMock.mockResolvedValueOnce({
      irb: createForgeIrbCanvas({
        irb_id: "irb-approval-next",
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        title: "Forge wants to delegate this",
        actions: [
          {
            action_id: "action.recommend",
            label: "Go with Forge's picks",
            action_type: "submit_with_recommendations",
          },
        ],
      }),
      continuation: null,
    });

    render(<AgentChatPanel />);

    await screen.findByText("Quick check before continuing");

    expect(screen.getAllByText("Quick check before continuing")).toHaveLength(1);
    expect(messageRendererPropsMock.mock.calls[0]?.[0]?.annotations).toBeUndefined();

    fireEvent.click(screen.getByRole("button", { name: "Use my selections" }));

    await waitFor(() => {
      expect(applyIrbActionMock).toHaveBeenCalledWith(expect.objectContaining({
        irb_id: "irb-approval",
        session_id: "session-interaction",
        turn_id: "turn-interaction",
        work_item_id: "work-item-interaction",
        project_id: null,
        action_id: "action.continue",
        state: expect.objectContaining({
          choices: { selected_route_id: "recovery" },
        }),
      }));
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

  it("renders the integrated IRB dock inside the composer region", async () => {
    juliaAgentMock.messages = [
      {
        id: "assistant-interaction-dock",
        queryId: 1,
        role: "assistant",
        text: "Review this.",
        createdAt: "2026-03-31T00:00:00.000Z",
        annotations: [
          createForgeIrbCanvas({
            irb_id: "irb-dock",
            session_id: "session-dock",
            turn_id: "turn-dock",
            work_item_id: "work-item-dock",
            title: "Choices are ready",
            blocks: [],
            actions: [],
          }) as unknown as Record<string, unknown>,
        ],
      },
    ];

    render(<AgentChatPanel />);

    await screen.findByText("Choices are ready");
    expect(screen.getByText("Choices are ready")).toBeInTheDocument();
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

    await waitFor(() => {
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
  });

  it("forwards regular chat file parts into Forge attachment context", async () => {
    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-chat-structured"));

    await waitFor(() => {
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
  });

  it("passes normalized NVIDIA models into Forge chat submits", async () => {
    openCodeContextMock.state.currentModel = "nvidia/openai/gpt-oss-120b";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    await waitFor(() => {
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
  });

  it("blocks deprecated model selections from Forge chat", async () => {
    openCodeContextMock.state.currentModel = "nvidia/minimaxai/minimax-m2";

    render(<AgentChatPanel />);

    await screen.findByText("hidden:expanded");
    fireEvent.click(screen.getByLabelText("workspace-query-input-submit"));

    expect(juliaAgentMock.sendQuery).not.toHaveBeenCalled();
    expect(
      screen.getByText(
        "Fora chat can use provider/model connections advertised by the embedded runtime. The selected model connection (nvidia/minimaxai/minimax-m2) is not available for Fora chat.",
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
