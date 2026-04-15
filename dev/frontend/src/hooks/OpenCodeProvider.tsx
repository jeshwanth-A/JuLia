"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  useOpenCode,
  type SendCommandInput,
  type SendShellInput,
  type PermissionResponse,
  type SendMessageInput,
} from "@/hooks/useOpenCode";
import {
  JULIA_DEFAULT_AGENT,
  JULIA_DEFAULT_MODEL,
  JULIA_DEFAULT_VARIANT,
  JULIA_RUNTIME_COPY,
  filterJuLiaCompatibleModels,
  pickPreferredModelToken,
} from "@/lib/juliaRuntime";
import { getErrorMessage } from "@/lib/utils";
import type { Agent, Message, Model, Part, Permission, Session, Todo } from "@/types/opencode";
import { createOpenCodeEventHandler } from "@/hooks/opencode/createOpenCodeEventHandler";
import type {
  OpenCodeContextValue,
  OpenCodeProviderAuthMethod,
  OpenCodeProviderAuthorization,
  OpenCodeProviderDirectory,
  OpenCodeProviderProps,
  OpenCodeState,
} from "@/hooks/opencode/openCodeProviderTypes";
import {
  PART_COALESCE_MS,
  PREFERRED_AGENT_ORDER,
  RUNTIME_RETRY_DELAY_MS,
  getModelVariants,
  pickPreferredVariant,
  sortById,
  toPartsMap,
  upsertById,
} from "@/hooks/opencode/openCodeProviderUtils";

export type {
  OpenCodeProviderAuthMethod,
  OpenCodeProviderAuthorization,
  OpenCodeProviderDirectory,
  OpenCodeProviderDirectoryItem,
  OpenCodeProviderProps,
  OpenCodeState,
} from "@/hooks/opencode/openCodeProviderTypes";

const OpenCodeContext = createContext<OpenCodeContextValue | null>(null);

function extractRuntimeResponseMessage(payload: unknown): string {
  if (!payload || typeof payload !== "object") {
    return "";
  }

  if ("message" in payload && typeof payload.message === "string" && payload.message.trim()) {
    return payload.message.trim();
  }

  if ("detail" in payload && typeof payload.detail === "string" && payload.detail.trim()) {
    return payload.detail.trim();
  }

  if ("error" in payload) {
    const nested = extractRuntimeResponseMessage(payload.error);
    if (nested) {
      return nested;
    }
    if (typeof payload.error === "string" && payload.error.trim()) {
      return payload.error.trim();
    }
  }

  return "";
}

function dedupeModelsByToken(models: Model[]): Model[] {
  const seen = new Set<string>();
  return models.filter((model) => {
    const token = `${model.providerID}/${model.id}`;
    if (seen.has(token)) {
      return false;
    }
    seen.add(token);
    return true;
  });
}

export function OpenCodeProvider({
  children,
  baseUrl,
  directory,
  initialAgent = JULIA_DEFAULT_AGENT,
  initialModel = JULIA_DEFAULT_MODEL,
  initialVariant = JULIA_DEFAULT_VARIANT,
}: OpenCodeProviderProps) {
  const opencode = useOpenCode({ baseUrl, directory });
  const [connected, setConnected] = useState(false);
  const [opencodeAvailable, setOpencodeAvailable] = useState(false);
  const [needsProviderSetup, setNeedsProviderSetup] = useState(false);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [session, setSession] = useState<Session | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [parts, setParts] = useState<Map<string, Part[]>>(new Map());
  const [streaming, setStreaming] = useState(false);
  const [currentAgent, setCurrentAgent] = useState(initialAgent);
  const [currentModel, setCurrentModel] = useState(initialModel);
  const [currentVariant, setCurrentVariant] = useState(initialVariant);
  const [permissions, setPermissions] = useState<Permission[]>([]);
  const [tools, setTools] = useState<string[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [supportedModels, setSupportedModels] = useState<Model[]>([]);
  const [todos, setTodos] = useState<Todo[]>([]);
  const [error, setError] = useState<string | null>(null);

  const activeSessionIdRef = useRef<string | null>(null);
  const partQueueRef = useRef<Part[]>([]);
  const partTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const runtimeInitRef = useRef<Promise<boolean> | null>(null);
  const runtimeRetryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    activeSessionIdRef.current = session?.id ?? null;
  }, [session?.id]);

  const flushPartQueue = useCallback(() => {
    if (partTimerRef.current) {
      clearTimeout(partTimerRef.current);
      partTimerRef.current = null;
    }
    if (partQueueRef.current.length === 0) {
      return;
    }
    const queue = partQueueRef.current;
    partQueueRef.current = [];
    setParts((current) => {
      const next = new Map(current);
      for (const part of queue) {
        const existing = next.get(part.messageID) ?? [];
        const index = existing.findIndex((entry) => entry.id === part.id);
        if (index === -1) {
          next.set(part.messageID, sortById([...existing, part]));
          continue;
        }
        const updated = [...existing];
        updated[index] = part;
        next.set(part.messageID, sortById(updated));
      }
      return next;
    });
  }, []);

  const queuePart = useCallback(
    (part: Part) => {
      partQueueRef.current.push(part);
      if (partTimerRef.current) {
        return;
      }
      partTimerRef.current = setTimeout(flushPartQueue, PART_COALESCE_MS);
    },
    [flushPartQueue],
  );

  const refreshMessages = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) {
        setMessages([]);
        setParts(new Map());
        return;
      }
      const records = await opencode.messages.list(targetID);
      setMessages(sortById(records.map((entry) => entry.info)));
      setParts(toPartsMap(records));
    },
    [opencode.messages],
  );

  const refreshSessions = useCallback(async (): Promise<Session[]> => {
    const listed = sortById(await opencode.session.list());
    setSessions(listed);
    if (listed.length === 0) {
      setSession(null);
      setMessages([]);
      setParts(new Map());
      return listed;
    }
    const activeID = activeSessionIdRef.current;
    const selected = (activeID && listed.find((entry) => entry.id === activeID)) || listed[listed.length - 1];
    setSession(selected);
    await refreshMessages(selected.id);
    return listed;
  }, [opencode.session, refreshMessages]);

  const createSession = useCallback(
    async (title?: string): Promise<Session> => {
      const created = await opencode.session.create(title ? { title } : {});
      setSessions((current) => upsertById(current, created));
      setSession(created);
      setMessages([]);
      setParts(new Map());
      setPermissions([]);
      setTodos([]);
      return created;
    },
    [opencode.session],
  );

  const selectSession = useCallback(
    async (sessionID: string) => {
      // Update local state first so the UI responds immediately,
      // even if the backend call fails (e.g. OpenCode offline).
      const fallbackSession = sessions.find((s) => s.id === sessionID) ?? null;
      if (fallbackSession) {
        setSession(fallbackSession);
        activeSessionIdRef.current = fallbackSession.id;
      }
      setPermissions([]);
      setTodos([]);

      try {
        const selected = await opencode.session.select(sessionID);
        setSession(selected);
        activeSessionIdRef.current = selected.id;
        await refreshMessages(selected.id);
      } catch {
        // Backend unavailable — keep existing messages intact.
      }
    },
    [opencode.session, refreshMessages, sessions],
  );

  const deleteSession = useCallback(
    async (sessionID: string) => {
      await opencode.session.remove(sessionID);
      await refreshSessions();
    },
    [opencode.session, refreshSessions],
  );

  const updateSessionTitle = useCallback(
    async (sessionID: string, title: string) => {
      const cleanedTitle = title.trim();
      if (!cleanedTitle) {
        return;
      }
      try {
        const updated = await opencode.session.update(sessionID, { title: cleanedTitle });
        setSessions((current) => upsertById(current, updated));
        if (activeSessionIdRef.current === updated.id) {
          setSession(updated);
        }
      } catch (cause) {
        setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.sessionTitleUpdateFailed));
        throw cause;
      }
    },
    [opencode.session],
  );

  const shareSession = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      const result = await opencode.client.session.share({
        query: directory ? { directory } : undefined,
        path: { id: targetID },
      }) as { data?: unknown; error?: unknown };
      if (result.error) {
        throw new Error(getErrorMessage(result.error, JULIA_RUNTIME_COPY.sessionShareFailed));
      }
      const refreshed = await opencode.session.get(targetID);
      setSessions((current) => upsertById(current, refreshed));
      if (activeSessionIdRef.current === targetID) {
        setSession(refreshed);
      }
    },
    [directory, opencode.client.session, opencode.session],
  );

  const unshareSession = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      const result = await opencode.client.session.unshare({
        query: directory ? { directory } : undefined,
        path: { id: targetID },
      }) as { data?: unknown; error?: unknown };
      if (result.error) {
        throw new Error(getErrorMessage(result.error, JULIA_RUNTIME_COPY.sessionUnshareFailed));
      }
      const refreshed = await opencode.session.get(targetID);
      setSessions((current) => upsertById(current, refreshed));
      if (activeSessionIdRef.current === targetID) {
        setSession(refreshed);
      }
    },
    [directory, opencode.client.session, opencode.session],
  );

  const summarizeSession = useCallback(
    async (providerID: string, modelID: string, sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      const result = await opencode.client.session.summarize({
        query: directory ? { directory } : undefined,
        path: { id: targetID },
        body: {
          providerID,
          modelID,
        },
      }) as { data?: unknown; error?: unknown };
      if (result.error) {
        throw new Error(getErrorMessage(result.error, JULIA_RUNTIME_COPY.sessionCompactFailed));
      }
      await refreshMessages(targetID);
    },
    [directory, opencode.client.session, refreshMessages],
  );

  const abortSession = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      await opencode.session.abort(targetID);
    },
    [opencode.session]
  );

  const revertSession = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      await opencode.session.revert(targetID);
      await refreshMessages(targetID);
    },
    [opencode.session, refreshMessages]
  );

  const unrevertSession = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      await opencode.session.unrevert(targetID);
      await refreshMessages(targetID);
    },
    [opencode.session, refreshMessages]
  );

  const readProviderDirectory = useCallback(async (): Promise<OpenCodeProviderDirectory> => {
    const result = await opencode.client.provider.list({
      query: directory ? { directory } : undefined,
    }) as { data?: OpenCodeProviderDirectory; error?: unknown };
    if (result.error) {
      throw new Error(getErrorMessage(result.error, JULIA_RUNTIME_COPY.providersListFailed));
    }
    const payload = result.data;
    if (!payload) {
      throw new Error(JULIA_RUNTIME_COPY.providersListFailed);
    }
    return payload;
  }, [directory, opencode.client.provider]);

  const refreshCatalog = useCallback(async () => {
    const [nextAgents, providerDirectory, nextTools] = await Promise.all([
      opencode.agents.list(),
      readProviderDirectory(),
      opencode.tools.ids(),
    ]);
    const connectedProviderIDs = new Set(providerDirectory.connected ?? []);
    const nextModels = dedupeModelsByToken(
      (providerDirectory.all ?? [])
        .filter((provider) => connectedProviderIDs.has(provider.id))
        .flatMap((provider) => Object.values(provider.models ?? {}) as Model[]),
    );
    const nextSupportedModels = filterJuLiaCompatibleModels(nextModels);
    const modelIDs = nextModels.map((model) => `${model.providerID}/${model.id}`);
    const supportedModelIDs = nextSupportedModels.map((model) => `${model.providerID}/${model.id}`);
    const availablePreferredAgents = PREFERRED_AGENT_ORDER.filter((name) =>
      nextAgents.some((agent) => agent.name === name),
    );
    const nextAgentPool = availablePreferredAgents.length > 0
      ? availablePreferredAgents
      : nextAgents.map((agent) => agent.name);

    setAgents(nextAgents);
    setModels(nextModels);
    setSupportedModels(nextSupportedModels);
    setTools(nextTools);
    setNeedsProviderSetup(supportedModelIDs.length === 0);
    if (modelIDs.length === 0) {
      if (currentModel) {
        setCurrentModel("");
      }
    } else if (supportedModelIDs.length > 0) {
      const nextModelToken = pickPreferredModelToken(supportedModelIDs, currentModel);
      if (nextModelToken !== currentModel) {
        setCurrentModel(nextModelToken);
      }
    } else {
      const nextModelToken = pickPreferredModelToken(modelIDs, currentModel);
      if (nextModelToken !== currentModel) {
        setCurrentModel(nextModelToken);
      }
    }

    const selectedModelToken = supportedModelIDs.length > 0
      ? pickPreferredModelToken(supportedModelIDs, currentModel)
      : pickPreferredModelToken(modelIDs, currentModel);
    const selectedModel = (supportedModelIDs.length > 0 ? nextSupportedModels : nextModels).find(
      (model) => `${model.providerID}/${model.id}` === selectedModelToken,
    );
    const variantKeys = Object.keys(getModelVariants(selectedModel));
    if (variantKeys.length === 0) {
      if (currentVariant) {
        setCurrentVariant("");
      }
    } else {
      const nextVariant = pickPreferredVariant(variantKeys, currentVariant);
      if (nextVariant !== currentVariant) {
        setCurrentVariant(nextVariant);
      }
    }
    if (nextAgentPool.length === 0) {
      if (currentAgent) {
        setCurrentAgent("");
      }
    } else if (!currentAgent || !nextAgentPool.includes(currentAgent)) {
      setCurrentAgent(nextAgentPool[0] ?? JULIA_DEFAULT_AGENT);
    }
  }, [currentAgent, currentModel, currentVariant, opencode.agents, opencode.tools, readProviderDirectory]);

  const listAvailableProviders = readProviderDirectory;

  const listProviderAuthMethods = useCallback(async (): Promise<Record<string, OpenCodeProviderAuthMethod[]>> => {
    const result = await opencode.client.provider.auth({
      query: directory ? { directory } : undefined,
    }) as { data?: Record<string, OpenCodeProviderAuthMethod[]>; error?: unknown };
    if (result.error) {
      throw new Error(getErrorMessage(result.error, JULIA_RUNTIME_COPY.providerAuthLoadFailed));
    }
    return result.data ?? {};
  }, [directory, opencode.client.provider]);

  const refreshProviderCatalog = useCallback(async (providerID: string): Promise<void> => {
    const disposeResult = await opencode.client.instance.dispose({
      query: directory ? { directory } : undefined,
    }) as { data?: boolean; error?: unknown };
    if (disposeResult.error) {
      throw new Error(getErrorMessage(disposeResult.error, `Failed to refresh provider ${providerID}.`));
    }
    await refreshCatalog();
  }, [directory, opencode.client.instance, refreshCatalog]);

  const requestRuntimeJson = useCallback(async <T,>(path: string, init: RequestInit, fallback: string): Promise<T> => {
    const base = opencode.baseUrl.replace(/\/$/, "");
    const params = new URLSearchParams();
    if (directory) {
      params.set("directory", directory);
    }

    const response = await fetch(
      `${base}${path}${params.toString() ? `?${params.toString()}` : ""}`,
      init,
    );

    const raw = await response.text().catch(() => "");
    const parseBody = (): unknown => {
      if (!raw.trim()) {
        return undefined;
      }
      try {
        return JSON.parse(raw);
      } catch {
        return raw.trim();
      }
    };

    const parsed = parseBody();
    if (!response.ok) {
      const message = extractRuntimeResponseMessage(parsed)
        || (typeof parsed === "string" ? parsed : "")
        || `${fallback} (${response.status}).`;
      throw new Error(message);
    }

    return parsed as T;
  }, [directory, opencode.baseUrl]);

  const connectProviderApiKey = useCallback(async (providerID: string, apiKey: string): Promise<void> => {
    const id = providerID.trim();
    const key = apiKey.trim();
    if (!id || !key) {
      throw new Error("Provider ID and API key are required.");
    }
    await requestRuntimeJson(
      `/provider/${encodeURIComponent(id)}/connect`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ key }),
      },
      `Failed to connect provider ${id}.`,
    );
    await refreshProviderCatalog(id);
  }, [refreshProviderCatalog, requestRuntimeJson]);

  const reconnectProvider = useCallback(async (providerID: string): Promise<void> => {
    const id = providerID.trim();
    if (!id) {
      throw new Error("Provider ID is required.");
    }
    await requestRuntimeJson(
      `/provider/${encodeURIComponent(id)}/reconnect`,
      {
        method: "POST",
      },
      `Failed to reconnect provider ${id}.`,
    );
    await refreshProviderCatalog(id);
  }, [refreshProviderCatalog, requestRuntimeJson]);

  const removeProviderCredentials = useCallback(async (providerID: string): Promise<void> => {
    const id = providerID.trim();
    if (!id) {
      throw new Error("Provider ID is required.");
    }
    await requestRuntimeJson(
      `/auth/${encodeURIComponent(id)}`,
      {
        method: "DELETE",
      },
      `Failed to delete provider credentials ${id}.`,
    );
    await refreshProviderCatalog(id);
  }, [refreshProviderCatalog, requestRuntimeJson]);

  const disconnectProvider = useCallback(async (providerID: string): Promise<void> => {
    const id = providerID.trim();
    if (!id) {
      throw new Error("Provider ID is required.");
    }
    await requestRuntimeJson(
      `/auth/${encodeURIComponent(id)}/disconnect`,
      {
        method: "POST",
      },
      `Failed to disconnect provider ${id}.`,
    );
    await refreshProviderCatalog(id);
  }, [refreshProviderCatalog, requestRuntimeJson]);

  const deleteProviderCredentials = useCallback(async (providerID: string): Promise<void> => {
    await removeProviderCredentials(providerID);
  }, [removeProviderCredentials]);

  const authorizeProviderOAuth = useCallback(
    async (providerID: string, method: number): Promise<OpenCodeProviderAuthorization | undefined> => {
      const id = providerID.trim();
      if (!id) {
        throw new Error("Provider ID is required.");
      }
      const result = await opencode.client.provider.oauth.authorize({
        query: directory ? { directory } : undefined,
        path: { id },
        body: { method },
      }) as { data?: OpenCodeProviderAuthorization; error?: unknown };
      if (result.error) {
        throw new Error(getErrorMessage(result.error, `Failed to start OAuth for ${id}.`));
      }
      return result.data;
    },
    [directory, opencode.client.provider.oauth],
  );

  const completeProviderOAuth = useCallback(
    async (providerID: string, method: number, code?: string): Promise<void> => {
      const id = providerID.trim();
      if (!id) {
        throw new Error("Provider ID is required.");
      }
      await requestRuntimeJson(
        `/provider/${encodeURIComponent(id)}/oauth/callback`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            method,
            ...(code ? { code } : {}),
          }),
        },
        `Failed to complete OAuth for ${id}.`,
      );
      await refreshProviderCatalog(id);
    },
    [refreshProviderCatalog, requestRuntimeJson],
  );

  const sendMessage = useCallback(
    async (input: Omit<SendMessageInput, "sessionID"> & { sessionID?: string }) => {
      const targetID = input.sessionID ?? activeSessionIdRef.current ?? (await createSession()).id;
      setStreaming(true);
      setError(null);
      await opencode.sendMessage.send({
        sessionID: targetID,
        parts: input.parts,
        messageID: input.messageID,
        model: input.model,
        variant: input.variant ?? (currentVariant || undefined),
        agent: input.agent ?? currentAgent,
        noReply: input.noReply,
        system: input.system,
        tools: input.tools,
      });
    },
    [createSession, currentAgent, currentVariant, opencode.sendMessage],
  );

  const sendCommand = useCallback(
    async (input: Omit<SendCommandInput, "sessionID"> & { sessionID?: string }) => {
      const targetID = input.sessionID ?? activeSessionIdRef.current ?? (await createSession()).id;
      setStreaming(true);
      setError(null);
      await opencode.sendMessage.command({
        sessionID: targetID,
        command: input.command,
        arguments: input.arguments ?? "",
        messageID: input.messageID,
        agent: input.agent ?? currentAgent,
        model: input.model,
        parts: input.parts,
        variant: input.variant ?? (currentVariant || undefined),
      });
    },
    [createSession, currentAgent, currentVariant, opencode.sendMessage],
  );

  const sendShell = useCallback(
    async (input: Omit<SendShellInput, "sessionID" | "agent"> & { sessionID?: string; agent?: string }) => {
      const targetID = input.sessionID ?? activeSessionIdRef.current ?? (await createSession()).id;
      setStreaming(true);
      setError(null);
      await opencode.sendMessage.shell({
        sessionID: targetID,
        command: input.command,
        agent: (input.agent ?? currentAgent) || "build",
        model: input.model,
      });
    },
    [createSession, currentAgent, opencode.sendMessage],
  );

  const searchFiles = useCallback(
    async (query: string, includeDirectories = true): Promise<string[]> => {
      return opencode.files.search(query, includeDirectories);
    },
    [opencode.files],
  );

  const updateCurrentAgent = useCallback((agent: string) => {
    const next = agent.trim();
    if (!next) {
      setCurrentAgent("");
      return;
    }
    const preferred = next === "build" || next === "plan";
    const available = agents.some((item) => item.name === next);
    if (preferred && available) {
      setCurrentAgent(next);
      return;
    }
    if (!agents.some((item) => item.name === currentAgent)) {
      const fallback = PREFERRED_AGENT_ORDER.map((name) => agents.find((item) => item.name === name)).find(Boolean)
        ?? agents[0];
      setCurrentAgent(fallback?.name ?? "");
    }
  }, [agents, currentAgent]);

  const updateCurrentModel = useCallback((model: string) => {
    const token = model.trim();
    setCurrentModel(token);
    const selectedModel = models.find((item) => `${item.providerID}/${item.id}` === token);
    const variantKeys = Object.keys(getModelVariants(selectedModel));
    if (variantKeys.length === 0) {
      if (currentVariant) {
        setCurrentVariant("");
      }
      return;
    }
    const nextVariant = pickPreferredVariant(variantKeys, currentVariant);
    if (nextVariant !== currentVariant) {
      setCurrentVariant(nextVariant);
    }
  }, [currentVariant, models]);

  const updateCurrentVariant = useCallback((variant: string) => {
    setCurrentVariant(variant.trim());
  }, []);

  const checkHealth = useCallback(async () => {
    const healthUrl = `${opencode.baseUrl.replace(/\/$/, "")}/global/health`;
    const response = await fetch(healthUrl, {
      method: "GET",
      cache: "no-store",
    });
    if (!response.ok) {
      throw new Error(JULIA_RUNTIME_COPY.runtimeHealthCheckFailed(response.status));
    }
  }, [opencode.baseUrl]);

  const refreshRuntimeConnection = useCallback(async (): Promise<boolean> => {
    if (runtimeInitRef.current) {
      return runtimeInitRef.current;
    }

    const run = (async () => {
      try {
        setError(null);
        await checkHealth();
        setOpencodeAvailable(true);
        await refreshCatalog();
        const loaded = await refreshSessions();
        if (loaded.length === 0) {
          const created = await createSession();
          await refreshMessages(created.id);
        }
        setConnected(true);
        return true;
      } catch (cause) {
        setOpencodeAvailable(false);
        setConnected(false);
        setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.runtimeInitializeFailed));
        setNeedsProviderSetup(false);
        return false;
      } finally {
        runtimeInitRef.current = null;
      }
    })();

    runtimeInitRef.current = run;
    return run;
  }, [checkHealth, createSession, refreshCatalog, refreshMessages, refreshSessions]);

  const replyPermission = useCallback(
    async (permissionID: string, response: PermissionResponse): Promise<boolean> => {
      const activeSessionID = activeSessionIdRef.current;
      if (!activeSessionID) {
        throw new Error(JULIA_RUNTIME_COPY.noActiveSession);
      }
      const accepted = await opencode.permission.reply(activeSessionID, permissionID, response);
      setPermissions((current) => current.filter((permission) => permission.id !== permissionID));
      return accepted;
    },
    [opencode.permission],
  );

  const handleEvent = useMemo(
    () =>
      createOpenCodeEventHandler({
        activeSessionIdRef,
        queuePart,
        setConnected,
        setStreaming,
        setMessages,
        setParts,
        setPermissions,
        setTodos,
        setError,
        setSessions,
        setSession,
      }),
    [queuePart],
  );

  useEffect(() => {
    void refreshRuntimeConnection();
  }, [refreshRuntimeConnection]);

  useEffect(() => {
    if (connected) {
      if (runtimeRetryTimerRef.current) {
        clearTimeout(runtimeRetryTimerRef.current);
        runtimeRetryTimerRef.current = null;
      }
      return;
    }

    runtimeRetryTimerRef.current = setTimeout(() => {
      runtimeRetryTimerRef.current = null;
      void refreshRuntimeConnection();
    }, RUNTIME_RETRY_DELAY_MS);

    return () => {
      if (runtimeRetryTimerRef.current) {
        clearTimeout(runtimeRetryTimerRef.current);
        runtimeRetryTimerRef.current = null;
      }
    };
  }, [connected, refreshRuntimeConnection]);

  useEffect(() => {
    if (!opencodeAvailable) {
      return;
    }
    const controller = new AbortController();
    void opencode.sse
      .connect({
        signal: controller.signal,
        onEvent: handleEvent,
        onError: (cause) => {
          if (controller.signal.aborted) {
            return;
          }
          setConnected(false);
          setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.runtimeStreamDisconnected));
        },
      })
      .catch((cause) => {
        if (controller.signal.aborted) {
          return;
        }
        setConnected(false);
        setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.runtimeStreamConnectFailed));
      });

    return () => {
      controller.abort();
      if (partTimerRef.current) {
        clearTimeout(partTimerRef.current);
        partTimerRef.current = null;
      }
      if (runtimeRetryTimerRef.current) {
        clearTimeout(runtimeRetryTimerRef.current);
        runtimeRetryTimerRef.current = null;
      }
      partQueueRef.current = [];
    };
  }, [handleEvent, opencode.sse, opencodeAvailable]);

  const state = useMemo<OpenCodeState>(
    () => ({
      connected,
      needsProviderSetup,
      session,
      sessions,
      messages,
      parts,
      streaming,
      currentAgent,
      currentModel,
      currentVariant,
      permissions,
      tools,
      agents,
      models,
      supportedModels,
      todos,
      error,
    }),
    [
      agents,
      connected,
      currentAgent,
      currentModel,
      currentVariant,
      error,
      messages,
      models,
      supportedModels,
      needsProviderSetup,
      parts,
      permissions,
      session,
      sessions,
      streaming,
      todos,
      tools,
    ],
  );

  const value = useMemo<OpenCodeContextValue>(
    () => ({
      state,
      refreshRuntimeConnection,
      refreshCatalog,
      listAvailableProviders,
      listProviderAuthMethods,
      connectProviderApiKey,
      reconnectProvider,
      disconnectProvider,
      deleteProviderCredentials,
      authorizeProviderOAuth,
      completeProviderOAuth,
      refreshSessions,
      refreshMessages,
      createSession,
      selectSession,
      deleteSession,
      updateSessionTitle,
      shareSession,
      unshareSession,
      summarizeSession,
      abortSession,
      revertSession,
      unrevertSession,
      sendMessage,
      sendCommand,
      sendShell,
      searchFiles,
      setCurrentAgent: updateCurrentAgent,
      setCurrentModel: updateCurrentModel,
      setCurrentVariant: updateCurrentVariant,
      replyPermission,
    }),
    [
      createSession,
      deleteSession,
      abortSession,
      revertSession,
      unrevertSession,
      sendCommand,
      sendShell,
      searchFiles,
      updateCurrentAgent,
      updateCurrentModel,
      updateCurrentVariant,
      refreshRuntimeConnection,
      refreshCatalog,
      listAvailableProviders,
      listProviderAuthMethods,
      connectProviderApiKey,
      reconnectProvider,
      disconnectProvider,
      deleteProviderCredentials,
      authorizeProviderOAuth,
      completeProviderOAuth,
      refreshMessages,
      refreshSessions,
      shareSession,
      unshareSession,
      summarizeSession,
      replyPermission,
      selectSession,
      sendMessage,
      state,
      updateSessionTitle,
    ],
  );

  return <OpenCodeContext.Provider value={value}>{children}</OpenCodeContext.Provider>;
}

export function useOpenCodeContext() {
  const context = useContext(OpenCodeContext);
  if (!context) {
    throw new Error("useOpenCodeContext must be used inside OpenCodeProvider.");
  }
  return context;
}
