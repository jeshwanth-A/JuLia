import React, { useEffect } from "react";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  OpenCodeProvider,
  useOpenCodeContext,
} from "./OpenCodeProvider";
import type { OpenCodeContextValue } from "./opencode/openCodeProviderTypes";
import type { OpenCodeSseInput, SessionMessageRecord } from "./useOpenCode";
import type { Event, Message, Session } from "@/types/opencode";

function deferred<T>() {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((innerResolve, innerReject) => {
    resolve = innerResolve;
    reject = innerReject;
  });
  return { promise, resolve, reject };
}

const requestMock = vi.hoisted(() => vi.fn());
const openCodeMocks = vi.hoisted(() => {
  const mocks = {
    agentsList: vi.fn(),
    configGet: vi.fn(),
    configPatch: vi.fn(),
    filesSearch: vi.fn(),
    messagesList: vi.fn(),
    permissionReply: vi.fn(),
    sendCommand: vi.fn(),
    sendMessage: vi.fn(),
    sendShell: vi.fn(),
    sessionAbort: vi.fn(),
    sessionCreate: vi.fn(),
    sessionFork: vi.fn(),
    sessionGet: vi.fn(),
    sessionList: vi.fn(),
    sessionRemove: vi.fn(),
    sessionRevert: vi.fn(),
    sessionSelect: vi.fn(),
    sessionStatus: vi.fn(),
    sessionUnrevert: vi.fn(),
    sessionUpdate: vi.fn(),
    sessionShare: vi.fn(),
    sessionUnshare: vi.fn(),
    sseConnect: vi.fn(),
    toolsIds: vi.fn(),
  };
  return {
    ...mocks,
    api: {
      agents: { list: mocks.agentsList },
      client: {
        session: {
          share: mocks.sessionShare,
          unshare: mocks.sessionUnshare,
        },
      },
      config: { get: mocks.configGet, patch: mocks.configPatch },
      files: { search: mocks.filesSearch },
      messages: { list: mocks.messagesList },
      permission: { reply: mocks.permissionReply },
      sendMessage: {
        command: mocks.sendCommand,
        send: mocks.sendMessage,
        shell: mocks.sendShell,
      },
      session: {
        abort: mocks.sessionAbort,
        create: mocks.sessionCreate,
        fork: mocks.sessionFork,
        get: mocks.sessionGet,
        list: mocks.sessionList,
        remove: mocks.sessionRemove,
        revert: mocks.sessionRevert,
        select: mocks.sessionSelect,
        status: mocks.sessionStatus,
        unrevert: mocks.sessionUnrevert,
        update: mocks.sessionUpdate,
      },
      sse: { connect: mocks.sseConnect },
      tools: { ids: mocks.toolsIds },
    },
  };
});

vi.mock("@/lib/api", () => ({
  request: requestMock,
}));

vi.mock("@/hooks/useOpenCode", () => ({
  useOpenCode: () => openCodeMocks.api,
}));

function session(id: string): Session {
  return { id, title: id } as Session;
}

function textMessage(id: string, sessionID: string, text: string): Message {
  return {
    id,
    sessionID,
    role: "assistant",
    time: { created: Date.now() },
    text,
  } as unknown as Message;
}

function record(message: Message): SessionMessageRecord {
  return { info: message, parts: [] };
}

function Probe({ onContext }: { onContext: (context: OpenCodeContextValue) => void }) {
  const context = useOpenCodeContext();
  useEffect(() => {
    onContext(context);
  }, [context, onContext]);
  return null;
}

describe("OpenCodeProvider session scoping", () => {
  beforeEach(() => {
    vi.useRealTimers();
    requestMock.mockImplementation(async (path: string) => {
      if (path === "/api/runtime/opencode/health") {
        return { ok: true };
      }
      if (path === "/api/agent/models") {
        return {
          all: [
            {
              id: "openai",
              name: "OpenAI",
              env: [],
              models: {
                "gpt-5": { id: "gpt-5", providerID: "openai" },
              },
            },
          ],
          connected: ["openai"],
          default: {},
        };
      }
      return {};
    });
    openCodeMocks.agentsList.mockResolvedValue([{ name: "build" }]);
    openCodeMocks.configGet.mockResolvedValue({});
    openCodeMocks.configPatch.mockResolvedValue({});
    openCodeMocks.filesSearch.mockResolvedValue([]);
    openCodeMocks.messagesList.mockResolvedValue([]);
    openCodeMocks.permissionReply.mockResolvedValue(true);
    openCodeMocks.sendCommand.mockResolvedValue(undefined);
    openCodeMocks.sendMessage.mockResolvedValue(undefined);
    openCodeMocks.sendShell.mockResolvedValue(undefined);
    openCodeMocks.sessionAbort.mockResolvedValue(undefined);
    openCodeMocks.sessionCreate.mockResolvedValue(session("session-new"));
    openCodeMocks.sessionFork.mockResolvedValue(session("session-fork"));
    openCodeMocks.sessionGet.mockImplementation(async (sessionID: string) => session(sessionID));
    openCodeMocks.sessionList.mockResolvedValue([session("session-a"), session("session-z")]);
    openCodeMocks.sessionRemove.mockResolvedValue(true);
    openCodeMocks.sessionRevert.mockResolvedValue(undefined);
    openCodeMocks.sessionSelect.mockImplementation(async (sessionID: string) => session(sessionID));
    openCodeMocks.sessionShare.mockResolvedValue({ data: {} });
    openCodeMocks.sessionStatus.mockResolvedValue({});
    openCodeMocks.sessionUnrevert.mockResolvedValue(undefined);
    openCodeMocks.sessionUnshare.mockResolvedValue({ data: {} });
    openCodeMocks.sessionUpdate.mockImplementation(async (sessionID: string) => session(sessionID));
    openCodeMocks.sseConnect.mockResolvedValue(undefined);
    openCodeMocks.toolsIds.mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("keeps stale session message loads out of the newly selected session", async () => {
    const sessionZLoad = deferred<SessionMessageRecord[]>();
    const sessionALoad = deferred<SessionMessageRecord[]>();
    openCodeMocks.messagesList.mockImplementation((sessionID: string) => {
      if (sessionID === "session-z") {
        return sessionZLoad.promise;
      }
      if (sessionID === "session-a") {
        return sessionALoad.promise;
      }
      return Promise.resolve([]);
    });

    let latestContext: OpenCodeContextValue | null = null;
    const handleContext = vi.fn((context: OpenCodeContextValue) => {
      latestContext = context;
    });
    const getContext = () => {
      if (!latestContext) {
        throw new Error("OpenCode context was not rendered.");
      }
      return latestContext;
    };

    render(
      <OpenCodeProvider directory="test-runtime">
        <Probe onContext={handleContext} />
      </OpenCodeProvider>,
    );

    await waitFor(() => {
      expect(getContext().state.session?.id).toBe("session-z");
    });

    let selectPromise!: Promise<void>;
    act(() => {
      selectPromise = getContext().selectSession("session-a");
    });

    await waitFor(() => {
      expect(getContext().state.session?.id).toBe("session-a");
      expect(getContext().state.messages).toEqual([]);
    });

    await act(async () => {
      sessionZLoad.resolve([
        record(textMessage("message-stale", "session-z", "Stale project transcript.")),
      ]);
      await Promise.resolve();
    });

    expect(getContext().state.session?.id).toBe("session-a");
    expect(getContext().state.messages).toEqual([]);

    await act(async () => {
      sessionALoad.resolve([
        record(textMessage("message-current", "session-a", "Current project transcript.")),
      ]);
      await selectPromise;
    });

    await waitFor(() => {
      expect(getContext().state.messages.map((message) => message.id)).toEqual([
        "message-current",
      ]);
    });
  });

  function renderProbe() {
    let latestContext: OpenCodeContextValue | null = null;
    render(
      <OpenCodeProvider directory="test-runtime" initialModel="openai/gpt-5">
        <Probe onContext={(context) => { latestContext = context; }} />
      </OpenCodeProvider>,
    );
    return () => {
      if (!latestContext) {
        throw new Error("OpenCode context was not rendered.");
      }
      return latestContext;
    };
  }

  const catalog = {
    all: [
      {
        id: "openai",
        name: "OpenAI",
        env: [],
        models: { "gpt-5": { id: "gpt-5", providerID: "openai" } },
      },
    ],
    connected: ["openai"],
    default: {},
  };

  it.each([
    [
      "old shape: 200 with error agent_unavailable",
      async () => ({ all: [], connected: [], default: {}, models: [], error: "agent_unavailable", source: "agent", agent_url: "http://127.0.0.1:7201" }),
    ],
    [
      "new shape: 503 whose detail names the agent",
      async () => {
        throw new Error(JSON.stringify({ detail: { error: "agent_unavailable", agent_url: "http://127.0.0.1:7201" } }));
      },
    ],
  ])("keeps the chosen model and reports the agent as unreachable (%s)", async (_label, agentModels) => {
    let agentDown = false;
    requestMock.mockImplementation(async (path: string) => {
      if (path === "/api/runtime/opencode/health") return { ok: true };
      if (path === "/api/agent/models") return agentDown ? agentModels() : catalog;
      return {};
    });
    const getContext = renderProbe();

    await waitFor(() => {
      expect(getContext().state.connected).toBe(true);
      expect(getContext().state.currentModel).toBe("openai/gpt-5");
      expect(getContext().state.supportedModels.length).toBe(1);
    });

    agentDown = true;
    let answered = true;
    await act(async () => {
      answered = await getContext().retryAgentConnection();
    });

    expect(answered).toBe(false);
    const state = getContext().state;
    expect(state.agentUnavailable?.code).toBe("agent_unavailable");
    expect(state.agentUnavailable?.message).toContain("http://127.0.0.1:7201");
    expect(state.needsProviderSetup).toBe(false);
    expect(state.currentModel).toBe("openai/gpt-5");
    expect(state.supportedModels.map((model) => model.id)).toEqual(["gpt-5"]);
    expect(state.connected).toBe(true);
    expect(state.sessions.map((entry) => entry.id)).toEqual(["session-a", "session-z"]);

    agentDown = false;
    await act(async () => {
      answered = await getContext().retryAgentConnection();
    });
    expect(answered).toBe(true);
    expect(getContext().state.agentUnavailable).toBeNull();
    expect(getContext().state.currentModel).toBe("openai/gpt-5");
  });

  it("loads sessions and keeps the stored model when the agent is down from the start", async () => {
    requestMock.mockImplementation(async (path: string) => {
      if (path === "/api/runtime/opencode/health") return { ok: true };
      if (path === "/api/agent/models") {
        return { all: [], connected: [], default: {}, error: "agent_unavailable", agent_url: "http://127.0.0.1:7201" };
      }
      return {};
    });
    const getContext = renderProbe();

    await waitFor(() => {
      expect(getContext().state.connected).toBe(true);
      expect(getContext().state.agentUnavailable?.code).toBe("agent_unavailable");
    });
    expect(getContext().state.needsProviderSetup).toBe(false);
    expect(getContext().state.currentModel).toBe("openai/gpt-5");
    expect(getContext().state.sessions.length).toBe(2);
  });

  it("clears a transient runtime stream error when the event stream reconnects", async () => {
    let capturedSseInput: OpenCodeSseInput | null = null;
    openCodeMocks.sseConnect.mockImplementation((input: OpenCodeSseInput) => {
      capturedSseInput = input;
      return new Promise<void>(() => {});
    });

    let latestContext: OpenCodeContextValue | null = null;
    const handleContext = vi.fn((context: OpenCodeContextValue) => {
      latestContext = context;
    });
    const getContext = () => {
      if (!latestContext) {
        throw new Error("OpenCode context was not rendered.");
      }
      return latestContext;
    };

    render(
      <OpenCodeProvider directory="test-runtime">
        <Probe onContext={handleContext} />
      </OpenCodeProvider>,
    );

    await waitFor(() => {
      expect(capturedSseInput).not.toBeNull();
    });

    act(() => {
      capturedSseInput?.onError?.(new Error("Failed to fetch"));
    });

    await waitFor(() => {
      expect(getContext().state.connected).toBe(false);
      expect(getContext().state.error).toBe("Failed to fetch");
    });

    act(() => {
      capturedSseInput?.onEvent({ type: "server.connected" } as Event);
    });

    await waitFor(() => {
      expect(getContext().state.connected).toBe(true);
      expect(getContext().state.error).toBeNull();
    });
  });
});
