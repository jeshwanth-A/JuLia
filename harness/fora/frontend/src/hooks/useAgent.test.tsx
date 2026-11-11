import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useAgent } from "./useAgent";

const getAgentBudgetMock = vi.hoisted(() => vi.fn(async () => null));
const getAgentWebSocketUrlMock = vi.hoisted(() => vi.fn(async () => "ws://localhost/ws/agent"));
const resetAgentMock = vi.hoisted(() => vi.fn(async () => ({})));
const runAgentToolMock = vi.hoisted(() => vi.fn(async () => ({ result: null })));
const requestMock = vi.hoisted(() => vi.fn(async (..._args: unknown[]): Promise<unknown> => ({})));
const getProjectConversationMock = vi.hoisted(() =>
  vi.fn<(...args: unknown[]) => Promise<{ conversation?: { messages: Array<Record<string, unknown>> } }>>(),
);
const toastMock = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  warning: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  getAgentBudget: getAgentBudgetMock,
  getProjectConversation: getProjectConversationMock,
  getAgentWebSocketUrl: getAgentWebSocketUrlMock,
  request: requestMock,
  resetAgent: resetAgentMock,
  runAgentTool: runAgentToolMock,
}));

vi.mock("@/lib/toast", () => ({
  toast: toastMock,
}));

class MockWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSED = 3;

  readonly url: string;
  readyState = MockWebSocket.CONNECTING;
  onopen: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  sent: string[] = [];

  constructor(url: string) {
    this.url = url;
    mockSockets.push(this);
  }

  send(payload: string) {
    this.sent.push(payload);
  }

  close() {
    this.readyState = MockWebSocket.CLOSED;
  }
}

const mockSockets: MockWebSocket[] = [];
const originalWebSocket = globalThis.WebSocket;
type UseAgentHookProps = { projectId: string | null; sessionId: string | null };

function latestRequestId(socket: MockWebSocket): string {
  const payload = JSON.parse(socket.sent[socket.sent.length - 1] ?? "{}") as { request_id?: unknown };
  const requestId = String(payload.request_id ?? "").trim();
  expect(requestId).toMatch(/^agent-request-/);
  return requestId;
}

describe("useAgent", () => {
  beforeEach(() => {
    mockSockets.length = 0;
    window.localStorage.clear();
    getAgentBudgetMock.mockClear();
    getAgentWebSocketUrlMock.mockClear();
    resetAgentMock.mockClear();
    runAgentToolMock.mockClear();
    requestMock.mockReset();
    requestMock.mockResolvedValue({});
    getProjectConversationMock.mockReset();
    getProjectConversationMock.mockResolvedValue({ conversation: { messages: [] } });
    toastMock.error.mockClear();
    toastMock.success.mockClear();
    toastMock.warning.mockClear();
    vi.stubGlobal("WebSocket", MockWebSocket);
  });

  afterEach(() => {
    vi.stubGlobal("WebSocket", originalWebSocket);
  });

  it("drops in-flight WebSocket output after switching project scope", async () => {
    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "project-a",
          sessionId: "session-a",
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Build project A.", {
        session_id: "session-a",
      });
    });

    expect(result.current.messages.map((message) => message.text)).toEqual([
      "Build project A.",
    ]);

    act(() => {
      rerender({ projectId: "project-b", sessionId: null });
    });

    await waitFor(() => {
      expect(result.current.messages).toEqual([]);
      expect(result.current.isStreaming).toBe(false);
    });

    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "status",
            text: "Analyzing request...",
          }),
        }),
      );
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            output: {
              schema: "response_envelope_v1",
              public_text: "Project A result.",
              public_steps: [],
            },
          }),
        }),
      );
    });

    expect(result.current.messages).toEqual([]);
    expect(result.current.statusText).not.toBe("Analyzing request...");
  });

  it("does not attach a stale project response to a newer active request", async () => {
    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "project-a",
          sessionId: "session-a",
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Build project A.", {
        session_id: "session-a",
      });
    });
    const projectARequest = JSON.parse(
      socket.sent.find((frame) => JSON.parse(frame).type === "query") ?? "{}",
    ) as { request_id?: string };
    expect(projectARequest.request_id).toMatch(/^agent-request-/);

    act(() => {
      rerender({ projectId: "project-b", sessionId: "session-b" });
    });

    await waitFor(() => {
      expect(result.current.messages).toEqual([]);
      expect(result.current.isStreaming).toBe(false);
    });

    act(() => {
      result.current.sendQuery("Build project B.", {
        session_id: "session-b",
      });
    });
    const projectBRequest = JSON.parse(
      socket.sent.filter((frame) => JSON.parse(frame).type === "query")[1] ?? "{}",
    ) as { request_id?: string };
    expect(projectBRequest.request_id).toMatch(/^agent-request-/);
    expect(projectBRequest.request_id).not.toBe(projectARequest.request_id);

    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            output: {
              schema: "response_envelope_v1",
              public_text: "Uncorrelated legacy result.",
              public_steps: [],
            },
          }),
        }),
      );
    });

    expect(result.current.messages.map((message) => message.text)).toEqual([
      "Build project B.",
    ]);

    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: projectARequest.request_id,
            output: {
              schema: "response_envelope_v1",
              public_text: "Project A result.",
              public_steps: [],
            },
          }),
        }),
      );
    });

    expect(result.current.messages.map((message) => message.text)).toEqual([
      "Build project B.",
    ]);

    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: projectBRequest.request_id,
            output: {
              schema: "response_envelope_v1",
              public_text: "Project B result.",
              public_steps: [],
            },
          }),
        }),
      );
    });

    await waitFor(() => {
      expect(result.current.messages.map((message) => message.text)).toEqual([
        "Build project B.",
        "Project B result.",
      ]);
    });
  });

  it("cancelQuery stops streaming and sends a cancel frame so a new task can be sent", async () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "project-cancel", sessionId: "session-cancel" }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });
    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });
    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Long god-mode job");
    });
    expect(result.current.isStreaming).toBe(true);
    const requestId = latestRequestId(socket);

    act(() => {
      result.current.cancelQuery();
    });

    expect(result.current.isStreaming).toBe(false);
    const cancelFrame = JSON.parse(socket.sent[socket.sent.length - 1] ?? "{}") as {
      type?: string;
      request_id?: string;
    };
    expect(cancelFrame.type).toBe("cancel");
    expect(cancelFrame.request_id).toBe(requestId);
    expect(result.current.messages.some((message) => message.text.includes("Generation stopped"))).toBe(
      true,
    );

    // New task must not be blocked by the cancelled turn.
    act(() => {
      result.current.sendQuery("New task after cancel");
    });
    expect(result.current.isStreaming).toBe(true);
    expect(result.current.messages.map((message) => message.text)).toContain("New task after cancel");
  });

  it("clears the visible transcript when no project is selected", async () => {
    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "project-a",
          sessionId: "session-a",
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Project A transcript.", {
        session_id: "session-a",
      });
      const requestId = latestRequestId(socket);
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: requestId,
            output: {
              schema: "response_envelope_v1",
              public_text: "Project A answer.",
              public_steps: [],
            },
          }),
        }),
      );
    });

    await waitFor(() => {
      expect(result.current.messages.map((message) => message.text)).toEqual([
        "Project A transcript.",
        "Project A answer.",
      ]);
    });

    act(() => {
      rerender({ projectId: null, sessionId: null });
    });

    await waitFor(() => {
      expect(result.current.messages).toEqual([]);
      expect(result.current.steps).toEqual([]);
      expect(result.current.isStreaming).toBe(false);
    });
  });

  it("clears scoped provider errors when switching to an empty project", async () => {
    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "project-a",
          sessionId: "session-a",
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Use the selected provider.", {
        session_id: "session-a",
      });
    });
    const requestId = latestRequestId(socket);

    await act(async () => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "error",
            request_id: requestId,
            message: "OpenAI API key is required.",
          }),
        }),
      );
    });

    await waitFor(() => {
      expect(result.current.error).toBe("OpenAI API key is required.");
      expect(result.current.messages.map((message) => message.role)).toEqual(["user", "error"]);
    });

    act(() => {
      rerender({ projectId: "project-b", sessionId: null });
    });

    await waitFor(() => {
      expect(result.current.error).toBeNull();
      expect(result.current.messages).toEqual([]);
      expect(result.current.isStreaming).toBe(false);
    });
  });

  it("truncateLastUserTurn removes the last user message and its response and steps", async () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "project-redo", sessionId: "session-redo" }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    // Send first turn
    act(() => {
      result.current.sendQuery("First message");
    });
    const req1 = latestRequestId(socket);
    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: req1,
            output: {
              schema: "response_envelope_v1",
              public_text: "First response",
              public_steps: [],
            },
          }),
        }),
      );
    });

    // Send second turn
    act(() => {
      result.current.sendQuery("Second message to redo");
    });
    const req2 = latestRequestId(socket);
    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: req2,
            output: {
              schema: "response_envelope_v1",
              public_text: "Second response",
              public_steps: [],
            },
          }),
        }),
      );
    });

    await waitFor(() => {
      expect(result.current.messages.map((m) => m.text)).toEqual([
        "First message",
        "First response",
        "Second message to redo",
        "Second response",
      ]);
    });

    // Assigned inside act(); the cast keeps TS from narrowing it to null.
    let truncated = null as {
      text: string;
      queryId: number;
      remainingMessages: unknown[];
      remainingSteps: unknown[];
    } | null;
    act(() => {
      truncated = result.current.truncateLastUserTurn();
    });

    expect(truncated).not.toBeNull();
    expect(truncated?.text).toBe("Second message to redo");
    expect(result.current.messages.map((m) => m.text)).toEqual([
      "First message",
      "First response",
    ]);

    const stored = JSON.parse(
      window.localStorage.getItem("julia-agent-history-v1:project-redo:session-redo") ?? "{}",
    ) as { messages?: Array<{ text: string }> };
    expect((stored.messages ?? []).map((m) => m.text)).toEqual([
      "First message",
      "First response",
    ]);
  });

  it("keeps the first project message when a newly bound session becomes active", async () => {
    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "project-empty",
          sessionId: null,
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    await act(async () => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Start this project.", {
        session_id: "session-new",
      });
      rerender({ projectId: "project-empty", sessionId: "session-new" });
    });
    const requestId = latestRequestId(socket);

    await waitFor(() => {
      expect(result.current.messages.map((message) => message.text)).toEqual([
        "Start this project.",
      ]);
    });

    await act(async () => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: requestId,
            output: {
              schema: "response_envelope_v1",
              public_text: "Project started.",
              public_steps: [],
            },
          }),
        }),
      );
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(result.current.messages.map((message) => message.text)).toEqual([
        "Start this project.",
        "Project started.",
      ]);
    });
  });

  it("keeps the first project message when session binding happens before state refs flush", async () => {
    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "project-empty",
          sessionId: null,
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    await act(async () => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Start this project immediately.", {
        session_id: "session-new",
      });
      rerender({ projectId: "project-empty", sessionId: "session-new" });
    });

    await waitFor(() => {
      expect(result.current.messages.map((message) => message.text)).toEqual([
        "Start this project immediately.",
      ]);
      expect(result.current.isStreaming).toBe(true);
    });
  });

  it("surfaces an error if the agent socket closes during an active request", async () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "project-a", sessionId: "session-a" }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Will the socket close?", {
        session_id: "session-a",
      });
    });

    act(() => {
      socket.readyState = MockWebSocket.CLOSED;
      socket.onclose?.(
        new CloseEvent("close", {
          code: 1006,
          reason: "transport closed",
        }),
      );
    });

    await waitFor(() => {
      // The run lives on the server: a dropped socket is not an error.
      expect(result.current.error).toBeNull();
      expect(result.current.messages.map((message) => message.role)).toEqual(["user"]);
      expect(result.current.statusText).toContain("Reconnecting");
    });
  });

  it("makes provider model errors readable and actionable", async () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "project-a", sessionId: "session-a" }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Say OK.", {
        session_id: "session-a",
      });
    });
    const requestId = latestRequestId(socket);

    await act(async () => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "error",
            request_id: requestId,
            message:
              "OpenAI unavailable: {\"detail\":\"The 'gpt-5' model is not supported when using Codex with a ChatGPT account.\"}",
          }),
        }),
      );
    });

    await waitFor(() => {
      expect(result.current.error).toBe(
        "OpenAI unavailable: The 'gpt-5' model is not supported when using Codex with a ChatGPT account. Open Models to choose another model connection or connect a supported provider.",
      );
      expect(result.current.messages.map((message) => message.role)).toEqual(["user", "error"]);
    });
  });

  it("notifies runtime file listeners when model file-tool steps complete", async () => {
    const onRuntimeFilesChanged = vi.fn();
    const { result } = renderHook(() =>
      useAgent({
        projectId: "project-files",
        sessionId: "session-files",
        onRuntimeFilesChanged,
      }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    await act(async () => {
      result.current.sendQuery("Create notes.txt.", {
        session_id: "session-files",
      });
      await Promise.resolve();
    });
    const requestId = latestRequestId(socket);

    await act(async () => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "step",
            request_id: requestId,
            step: {
              schema: "public_step_summary_v1",
              step_id: "step_1",
              tool_name: "write_file",
              status: "completed",
              description: "Updated a file.",
              result_type: "file",
              metadata: {
                tool_names: ["write_file"],
                success_count: 1,
                failure_count: 0,
              },
            },
          }),
        }),
      );
      await Promise.resolve();
    });

    expect(onRuntimeFilesChanged).toHaveBeenCalledTimes(1);
    expect(onRuntimeFilesChanged).toHaveBeenCalledWith({ projectId: "project-files" });
  });

  it("refreshes the Run panel when model run-tool steps complete", async () => {
    const onRunsChanged = vi.fn();
    window.addEventListener("julia:runs-changed", onRunsChanged);
    try {
      const { result } = renderHook(() =>
        useAgent({ projectId: "project-runs", sessionId: "session-runs" }),
      );

      await waitFor(() => {
        expect(mockSockets).toHaveLength(1);
      });

      const socket = mockSockets[0];
      act(() => {
        socket.readyState = MockWebSocket.OPEN;
        socket.onopen?.(new Event("open"));
      });

      await waitFor(() => {
        expect(result.current.connectionState).toBe("connected");
      });

      await act(async () => {
        result.current.sendQuery("Add a start-server run.", {
          session_id: "session-runs",
        });
        await Promise.resolve();
      });
      const requestId = latestRequestId(socket);

      await act(async () => {
        socket.onmessage?.(
          new MessageEvent("message", {
            data: JSON.stringify({
              type: "step",
              request_id: requestId,
              step: {
                schema: "public_step_summary_v1",
                step_id: "step_run_1",
                tool_name: "create_run",
                status: "completed",
                description: "Created Start server.",
                metadata: {
                  tool_names: ["create_run"],
                  success_count: 1,
                  failure_count: 0,
                },
              },
            }),
          }),
        );
        await Promise.resolve();
      });

      expect(onRunsChanged).toHaveBeenCalledTimes(1);
      expect(onRunsChanged.mock.calls[0]?.[0]).toMatchObject({
        detail: { projectId: "project-runs" },
      });
    } finally {
      window.removeEventListener("julia:runs-changed", onRunsChanged);
    }
  });

  it("attaches IRB annotations from WebSocket response envelopes", async () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "project-response-bar", sessionId: "session-response-bar" }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });

    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("Check response controls.", {
        session_id: "session-response-bar",
      });
    });
    const requestId = latestRequestId(socket);

    expect(socket.sent.filter((frame) => JSON.parse(frame).type === "query")).toHaveLength(1);

    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "response",
            request_id: requestId,
            output: {
              schema: "response_envelope_v1",
              turn_id: "turn-response-bar",
              status: "complete",
              public_text: "Done.",
              public_steps: [],
              irb: {
                schema: "forge_irb_v2",
                irb_id: "irb-response-controls",
                session_id: "session-response-bar",
                turn_id: "turn-response-bar",
                title: "Continue This Work",
                mode: "user_choose",
                status: "waiting",
                blocks: [],
                actions: [
                  {
                    action_id: "action.continue",
                    action_type: "continue_with_selection",
                    label: "Continue",
                  },
                ],
                state: {},
                recommended_state: {},
                resources: [],
              },
              multi_agent_run_graph: {
                schema: "multi_agent_run_graph_v1",
                run_id: "mar-response-controls",
                project_id: "project-response-bar",
                session_id: "session-response-bar",
                status: "complete",
                owner_agent: {
                  schema: "multi_agent_node_v1",
                  agent_id: "owner-response-controls",
                  role: "owner",
                  heading: "Owner Agent",
                  task: "Coordinate response controls.",
                  status: "complete",
                },
                children: [],
              },
              super_multi_agent_run_graph: {
                schema: "super_multi_agent_run_graph_v1",
                run_id: "smar-response-controls",
                project_id: "project-response-bar",
                session_id: "session-response-bar",
                status: "complete",
                root_owner_id: "owner-response-controls",
                owner_nodes: [
                  {
                    schema: "super_multi_agent_owner_node_v1",
                    agent_id: "owner-response-controls",
                    run_id: "smar-response-controls",
                    owner_path: ["owner-response-controls"],
                    spawn_depth: 0,
                    heading: "Super Owner",
                    objective: "Coordinate recursive response controls.",
                    status: "complete",
                    authority_scope_id: "owner-response-controls.scope",
                    budget_slice: { max_model_calls: 1 },
                  },
                ],
                worker_nodes: [],
                reviewer_nodes: [],
                command_ledger: [],
                leases: [],
                conflicts: [],
                authority_scopes: [],
              },
            },
          }),
        }),
      );
    });

    await waitFor(() => {
      const assistant = result.current.messages.find(
        (message) => message.role === "assistant",
      );
      expect(assistant?.text).toBe("Done.");
      expect(assistant?.annotations).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            schema: "forge_irb_v2",
            title: "Continue This Work",
          }),
          expect.objectContaining({
            schema: "multi_agent_run_graph_v1",
            run_id: "mar-response-controls",
          }),
          expect.objectContaining({
            schema: "super_multi_agent_run_graph_v1",
            run_id: "smar-response-controls",
          }),
        ]),
      );
    });
  });

  it("shows the pulsing node as generatingDetail during hierarchy progress", async () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "p1", sessionId: "s1" }),
    );

    await waitFor(() => {
      expect(mockSockets).toHaveLength(1);
    });

    const socket = mockSockets[0];
    act(() => {
      socket.readyState = MockWebSocket.OPEN;
      socket.onopen?.(new Event("open"));
    });
    await waitFor(() => {
      expect(result.current.connectionState).toBe("connected");
    });

    act(() => {
      result.current.sendQuery("build a site", { session_id: "s1" });
    });
    expect(result.current.isStreaming).toBe(true);

    const requestId = latestRequestId(socket);
    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "hierarchy_progress",
            request_id: requestId,
            hierarchy_run: {
              status: "running",
              mode: "multi",
              nodes: [
                { id: "n0", role: "node", heading: "n0", status: "waiting" },
                { id: "n0.0", role: "node", heading: "Frontend", status: "activating" },
              ],
            },
          }),
        }),
      );
    });

    expect(result.current.generatingDetail).toContain("n0.0");
    expect(result.current.generatingDetail).toContain("Frontend");

    // No node mid-pulse anymore → detail clears back to status text.
    act(() => {
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "hierarchy_progress",
            request_id: requestId,
            hierarchy_run: {
              status: "running",
              mode: "god",
              nodes: [
                { id: "n0", role: "node", heading: "n0", status: "waiting" },
                { id: "n0.0", role: "node", heading: "Frontend", status: "waiting" },
              ],
            },
          }),
        }),
      );
    });
    expect(result.current.generatingDetail).toBe("");
  });

  it("keeps letter runtime from the query envelope", () => {
    const { result } = renderHook(() =>
      useAgent({ projectId: "p1", sessionId: "s1" }),
    );
    act(() => {
      result.current.ingestResponseEnvelope({
        public_text: "Need a choice",
        runtime_id: "rt_1",
        runtime: { nodes: [{ id: "U0", role: "harness", heading: "You" }], mail: [], activations: [] },
        irb: {
          schema: "forge_irb_v2",
          irb_id: "irb.a",
          project_id: "p1",
          session_id: "s1",
          mode: "forge_chooses",
          status: "waiting",
          title: "Pick",
          blocks: [{ block_id: "choice", block_type: "choose", options: [{ option_id: "a", label: "A" }] }],
          actions: [],
          state: {},
          recommended_state: {},
          resources: [],
        },
      });
    });
    expect(result.current.runtimeId).toBe("rt_1");
    expect(result.current.letterRuntime?.nodes[0].id).toBe("U0");
    const assistant = result.current.messages.find((message) => message.role === "assistant");
    expect(assistant?.annotations).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          schema: "forge_irb_v2",
          irb_id: "irb.a",
        }),
      ]),
    );
  });

  it("hydrates letter runtime from the session snapshot", async () => {
    requestMock.mockResolvedValueOnce({
      runtime_id: "rt_stored",
      runtime: {
        status: "done",
        mode: "god",
        nodes: [{ id: "n0", role: "node", heading: "n0", boss_id: "U0" }],
        mail: [],
        activations: [{ from: "U0", op: "letter", to: "n0", text: "hi" }],
      },
    });
    const { result } = renderHook(() =>
      useAgent({ projectId: "p1", sessionId: "s1" }),
    );
    await waitFor(() => {
      expect(result.current.runtimeId).toBe("rt_stored");
      expect(result.current.letterRuntime?.nodes[0].id).toBe("n0");
    });
    expect(requestMock).toHaveBeenCalledWith(
      "/api/agent/letter-runtime?project_id=p1&session_id=s1",
    );
  });

  it("clears and isolates state immediately when switching between sessions", async () => {
    requestMock.mockImplementation(async (url: unknown) => {
      const urlStr = String(url);
      if (urlStr.includes("session_id=s1")) {
        return {
          runtime_id: "rt_session_1",
          runtime: {
            status: "done",
            mode: "single",
            nodes: [{ id: "n0_s1", role: "node", heading: "Session 1 Node", boss_id: "U0" }],
            mail: [],
            activations: [],
          },
        };
      }
      return {
        runtime_id: "",
        runtime: {
          status: "idle",
          mode: "single",
          nodes: [],
          mail: [],
          activations: [],
        },
      };
    });

    const { result, rerender } = renderHook(
      ({ projectId, sessionId }: UseAgentHookProps) => useAgent({ projectId, sessionId }),
      {
        initialProps: {
          projectId: "p1",
          sessionId: "s1",
        } as UseAgentHookProps,
      },
    );

    await waitFor(() => {
      expect(result.current.runtimeId).toBe("rt_session_1");
      expect(result.current.letterRuntime?.nodes[0].id).toBe("n0_s1");
    });

    // Ingest a message in Session 1
    act(() => {
      result.current.ingestResponseEnvelope({
        public_text: "Session 1 response",
      });
    });

    expect(result.current.messages.some((m) => m.text === "Session 1 response")).toBe(true);

    // Switch to Session 2
    act(() => {
      rerender({ projectId: "p1", sessionId: "s2" });
    });

    // Immediately, Session 1's messages, runtime, and generating details must NOT leak into Session 2
    expect(result.current.messages.some((m) => m.text === "Session 1 response")).toBe(false);
    expect(result.current.letterRuntime).toBeNull();
    expect(result.current.runtimeId).toBeNull();
    expect(result.current.isStreaming).toBe(false);
    expect(result.current.generatingDetail).toBe("");

    // Switch back to Session 1
    act(() => {
      rerender({ projectId: "p1", sessionId: "s1" });
    });

    await waitFor(() => {
      expect(result.current.messages.some((m) => m.text === "Session 1 response")).toBe(true);
      expect(result.current.runtimeId).toBe("rt_session_1");
      expect(result.current.letterRuntime?.nodes[0].id).toBe("n0_s1");
    });
  });
});
