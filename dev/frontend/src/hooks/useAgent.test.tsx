import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useAgent } from "./useAgent";

const getAgentBudgetMock = vi.hoisted(() => vi.fn(async () => null));
const getAgentWebSocketUrlMock = vi.hoisted(() => vi.fn(async () => "ws://localhost/ws/agent"));
const resetAgentMock = vi.hoisted(() => vi.fn(async () => ({})));
const runAgentToolMock = vi.hoisted(() => vi.fn(async () => ({ result: null })));
const toastMock = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  warning: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  getAgentBudget: getAgentBudgetMock,
  getAgentWebSocketUrl: getAgentWebSocketUrlMock,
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
    const projectARequest = JSON.parse(socket.sent[0] ?? "{}") as { request_id?: string };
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
    const projectBRequest = JSON.parse(socket.sent[1] ?? "{}") as { request_id?: string };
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
    });
    const requestId = latestRequestId(socket);

    expect(result.current.messages.map((message) => message.text)).toEqual([
      "Start this project.",
    ]);

    act(() => {
      rerender({ projectId: "project-empty", sessionId: "session-new" });
    });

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
      expect(result.current.error).toBe(
        "Forge connection closed before the response finished. Check the backend/provider state and try again.",
      );
      expect(result.current.messages.map((message) => message.role)).toEqual(["user", "error"]);
      expect(result.current.isStreaming).toBe(false);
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

    expect(socket.sent).toHaveLength(1);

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
});
