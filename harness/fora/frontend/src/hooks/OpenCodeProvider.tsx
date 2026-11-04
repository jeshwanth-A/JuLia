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
  type SessionStatusInfo,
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
import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";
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
  AGENT_RETRY_DELAY_MS,
  PART_COALESCE_MS,
  PREFERRED_AGENT_ORDER,
  RUNTIME_RETRY_DELAY_MS,
  agentUnavailableFromDirectory,
  agentUnavailableFromError,
  type AgentUnavailableInfo,
  enrichModelsReasoningVariants,
  getModelVariants,
  pickPreferredVariant,
  sortById,
  toPartsMap,
  upsertById,
} from "@/hooks/opencode/openCodeProviderUtils";
import {
  readQueryDefaultModel,
  readQueryDefaultThinking,
  readQueryDefaultThinkingForModel,
  readQueryLastUsedModel,
  readQueryLastUsedThinking,
  readSessionModel,
  readSessionThinking,
  writeQueryLastUsedModel,
  writeQueryLastUsedThinking,
  writeSessionModel,
  writeSessionThinking,
} from "@/components/workspace/queryBar/queryDefaults";
import { request } from "@/lib/api";

export type {
  OpenCodeProviderAuthMethod,
  OpenCodeProviderAuthorization,
  OpenCodeProviderDirectory,
  OpenCodeProviderDirectoryItem,
  OpenCodeProviderProps,
  OpenCodeState,
} from "@/hooks/opencode/openCodeProviderTypes";

const OpenCodeContext = createContext<OpenCodeContextValue | null>(null);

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

function isRunningSessionStatus(status: SessionStatusInfo | undefined): boolean {
  return Boolean(status && status.type !== "idle");
}

export function OpenCodeProvider({
  children,
  baseUrl,
  directory,
  initialAgent = JULIA_DEFAULT_AGENT,
  initialModel = JULIA_DEFAULT_MODEL,
  initialVariant = JULIA_DEFAULT_VARIANT,
}: OpenCodeProviderProps) {
  const explicitDirectory = directory?.trim() ?? "";
  // Dev vs Publish change the authenticated user / account scope directory.
  const runtimeMode = useForgeRuntimeMode();
  const [scopedDirectory, setScopedDirectory] = useState(explicitDirectory);
  const [runtimeScopeReady, setRuntimeScopeReady] = useState(Boolean(explicitDirectory));
  const runtimeDirectory = explicitDirectory || scopedDirectory;
  const opencode = useOpenCode({ baseUrl, directory: runtimeDirectory || undefined });
  const [connected, setConnected] = useState(false);
  const [opencodeAvailable, setOpencodeAvailable] = useState(false);
  const [needsProviderSetup, setNeedsProviderSetup] = useState(false);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionStatuses, setSessionStatuses] = useState<Record<string, SessionStatusInfo>>({});
  const [session, setSession] = useState<Session | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [parts, setParts] = useState<Map<string, Part[]>>(new Map());
  const [streaming, setStreaming] = useState(false);
  const [currentAgent, setCurrentAgent] = useState(initialAgent);
  const [currentModel, setCurrentModel] = useState(
    () => readQueryLastUsedModel() || readQueryDefaultModel() || initialModel,
  );
  const [currentVariant, setCurrentVariant] = useState(
    () => readQueryLastUsedThinking() || readQueryDefaultThinking() || initialVariant,
  );
  const [permissions, setPermissions] = useState<Permission[]>([]);
  const [tools, setTools] = useState<string[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [supportedModels, setSupportedModels] = useState<Model[]>([]);
  const [todos, setTodos] = useState<Todo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [agentUnavailable, setAgentUnavailable] = useState<AgentUnavailableInfo | null>(null);

  const activeSessionIdRef = useRef<string | null>(null);
  const partQueueRef = useRef<Part[]>([]);
  const partTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const runtimeInitRef = useRef<Promise<boolean> | null>(null);
  const runtimeRetryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const agentRetryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const refreshCatalogRef = useRef<() => Promise<boolean>>(async () => false);
  const messageLoadSeqRef = useRef(0);
  const sessionStatusesRef = useRef<Record<string, SessionStatusInfo>>({});

  useEffect(() => {
    sessionStatusesRef.current = sessionStatuses;
  }, [sessionStatuses]);

  useEffect(() => {
    let cancelled = false;
    if (explicitDirectory) {
      setScopedDirectory(explicitDirectory);
      setRuntimeScopeReady(true);
      return () => {
        cancelled = true;
      };
    }

    // Drop previous mode's sessions while the new user scope is loading.
    setRuntimeScopeReady(false);
    setScopedDirectory("");
    setSessions([]);
    setSession(null);
    setMessages([]);
    setParts(new Map());
    void request<{ directory?: string }>("/api/runtime/opencode/scope")
      .then((payload) => {
        if (cancelled) {
          return;
        }
        const nextDirectory = String(payload.directory ?? "").trim();
        if (!nextDirectory) {
          throw new Error("Forge runtime scope is missing.");
        }
        setScopedDirectory(nextDirectory);
        setRuntimeScopeReady(true);
      })
      .catch((cause) => {
        if (cancelled) {
          return;
        }
        setScopedDirectory("");
        setRuntimeScopeReady(false);
        setConnected(false);
        setOpencodeAvailable(false);
        setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.runtimeInitializeFailed));
      });

    return () => {
      cancelled = true;
    };
  }, [explicitDirectory, runtimeMode]);

  useEffect(() => {
    runtimeInitRef.current = null;
    activeSessionIdRef.current = null;
    setConnected(false);
    setOpencodeAvailable(false);
    setNeedsProviderSetup(false);
    setSessions([]);
    setSession(null);
    setMessages([]);
    setParts(new Map());
    setPermissions([]);
    setTodos([]);
  }, [runtimeDirectory]);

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

  const clearVisibleSessionMessages = useCallback(() => {
    if (partTimerRef.current) {
      clearTimeout(partTimerRef.current);
      partTimerRef.current = null;
    }
    partQueueRef.current = [];
    setMessages([]);
    setParts(new Map());
  }, []);

  const refreshMessages = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      const requestSeq = messageLoadSeqRef.current + 1;
      messageLoadSeqRef.current = requestSeq;
      if (!targetID) {
        clearVisibleSessionMessages();
        return;
      }
      const records = await opencode.messages.list(targetID);
      if (
        messageLoadSeqRef.current !== requestSeq ||
        activeSessionIdRef.current !== targetID
      ) {
        return;
      }
      setMessages(sortById(records.map((entry) => entry.info)));
      setParts(toPartsMap(records));
    },
    [clearVisibleSessionMessages, opencode.messages],
  );

  const refreshSessions = useCallback(async (): Promise<Session[]> => {
    const listed = sortById(await opencode.session.list());
    setSessions(listed);
    if (listed.length === 0) {
      activeSessionIdRef.current = null;
      messageLoadSeqRef.current += 1;
      setSession(null);
      setStreaming(false);
      clearVisibleSessionMessages();
      return listed;
    }
    const activeID = activeSessionIdRef.current;
    const selected = (activeID && listed.find((entry) => entry.id === activeID)) || listed[listed.length - 1];
    setSession(selected);
    activeSessionIdRef.current = selected.id;
    await refreshMessages(selected.id);
    return listed;
  }, [clearVisibleSessionMessages, opencode.session, refreshMessages]);

  const createSession = useCallback(
    async (title?: string): Promise<Session> => {
      try {
        const created = await opencode.session.create(title ? { title } : {});
        setSessions((current) => upsertById(current, created));
        setSession(created);
        activeSessionIdRef.current = created.id;
        messageLoadSeqRef.current += 1;
        setStreaming(false);
        clearVisibleSessionMessages();
        setPermissions([]);
        setTodos([]);
        return created;
      } catch {
        const fallbackId = `ses_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
        const fallbackSession: Session = {
          id: fallbackId,
          version: "local",
          projectID: "local",
          directory: "",
          title: title || `New session - ${new Date().toISOString()}`,
          time: { created: Date.now(), updated: Date.now() },
        };
        setSessions((current) => upsertById(current, fallbackSession));
        setSession(fallbackSession);
        activeSessionIdRef.current = fallbackSession.id;
        messageLoadSeqRef.current += 1;
        setStreaming(false);
        clearVisibleSessionMessages();
        setPermissions([]);
        setTodos([]);
        return fallbackSession;
      }
    },
    [clearVisibleSessionMessages, opencode.session],
  );

  const forkSession = useCallback(
    async (sessionID: string, messageID?: string): Promise<Session> => {
      const sourceID = sessionID.trim();
      if (!sourceID) {
        throw new Error(JULIA_RUNTIME_COPY.noActiveSession);
      }
      const created = await opencode.session.fork(
        sourceID,
        messageID?.trim() ? { messageID: messageID.trim() } : {},
      );
      setSessions((current) => upsertById(current, created));
      setSession(created);
      activeSessionIdRef.current = created.id;
      messageLoadSeqRef.current += 1;
      setStreaming(false);
      clearVisibleSessionMessages();
      setPermissions([]);
      setTodos([]);
      return created;
    },
    [clearVisibleSessionMessages, opencode.session],
  );

  const refreshSessionStatuses = useCallback(async (): Promise<Record<string, SessionStatusInfo>> => {
    const statuses = await opencode.session.status();
    sessionStatusesRef.current = statuses;
    setSessionStatuses(statuses);
    const activeID = activeSessionIdRef.current;
    setStreaming(Boolean(activeID && isRunningSessionStatus(statuses[activeID])));
    return statuses;
  }, [opencode.session]);

  const selectSession = useCallback(
    async (sessionID: string) => {
      const targetID = sessionID.trim();
      if (!targetID) {
        return;
      }
      const switchingSessions = activeSessionIdRef.current !== targetID;
      if (switchingSessions) {
        messageLoadSeqRef.current += 1;
        clearVisibleSessionMessages();
      }

      // Update local state first so the UI responds immediately while the
      // message list for the target session is loading.
      const fallbackSession = sessions.find((s) => s.id === targetID) ?? null;
      if (fallbackSession) {
        setSession(fallbackSession);
        activeSessionIdRef.current = fallbackSession.id;
      } else {
        activeSessionIdRef.current = targetID;
      }
      setStreaming(isRunningSessionStatus(sessionStatusesRef.current[targetID]));
      setPermissions([]);
      setTodos([]);

      try {
        const selected = await opencode.session.get(targetID);
        setSession(selected);
        activeSessionIdRef.current = selected.id;
        setStreaming(isRunningSessionStatus(sessionStatusesRef.current[selected.id]));
        const savedModel = readSessionModel(selected.id);
        const savedThinking = readSessionThinking(selected.id);
        if (savedModel) {
          setCurrentModel(savedModel);
          writeQueryLastUsedModel(savedModel);
        }
        if (savedThinking) {
          setCurrentVariant(savedThinking);
          writeQueryLastUsedThinking(savedThinking);
        }
        await refreshMessages(selected.id);
      } catch {
        // Keep the newly selected session visible, but never restore stale
        // messages from the previous session/project while offline.
        const savedModel = readSessionModel(targetID);
        const savedThinking = readSessionThinking(targetID);
        if (savedModel) {
          setCurrentModel(savedModel);
          writeQueryLastUsedModel(savedModel);
        }
        if (savedThinking) {
          setCurrentVariant(savedThinking);
          writeQueryLastUsedThinking(savedThinking);
        }
        await refreshMessages(targetID).catch(() => {});
      }
    },
    [clearVisibleSessionMessages, opencode.session, refreshMessages, sessions],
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
        query: runtimeDirectory ? { directory: runtimeDirectory } : undefined,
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
    [opencode.client.session, opencode.session, runtimeDirectory],
  );

  const unshareSession = useCallback(
    async (sessionID?: string) => {
      const targetID = sessionID ?? activeSessionIdRef.current;
      if (!targetID) return;
      const result = await opencode.client.session.unshare({
        query: runtimeDirectory ? { directory: runtimeDirectory } : undefined,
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
    [opencode.client.session, opencode.session, runtimeDirectory],
  );

  const summarizeSession = useCallback(
    async (_providerID: string, _modelID: string, _sessionID?: string) => {
      throw new Error(
        "Forge memory compaction is owned by /api/memory/compact. Use the workspace /compact command for prompt-critical memory.",
      );
    },
    [],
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
    const payload = await request<OpenCodeProviderDirectory>("/api/agent/models");
    if (!payload) {
      throw new Error(JULIA_RUNTIME_COPY.providersListFailed);
    }
    const down = agentUnavailableFromDirectory(payload);
    if (down) {
      throw new Error(down.message);
    }
    return payload;
  }, []);

  /** One read of the agent's catalog: the directory, or why the agent can't give one. */
  const readAgentCatalog = useCallback(async (): Promise<
    { directory: OpenCodeProviderDirectory; down: null } | { directory: null; down: AgentUnavailableInfo }
  > => {
    let payload: unknown;
    try {
      payload = await request<OpenCodeProviderDirectory>("/api/agent/models");
    } catch (cause) {
      return { directory: null, down: agentUnavailableFromError(cause) };
    }
    const down = agentUnavailableFromDirectory(payload);
    if (down) {
      return { directory: null, down };
    }
    return { directory: payload as OpenCodeProviderDirectory, down: null };
  }, []);

  const scheduleAgentRetry = useCallback(() => {
    if (agentRetryTimerRef.current) {
      clearTimeout(agentRetryTimerRef.current);
    }
    agentRetryTimerRef.current = setTimeout(() => {
      agentRetryTimerRef.current = null;
      void refreshCatalogRef.current().catch(() => {});
    }, AGENT_RETRY_DELAY_MS);
  }, []);

  /**
   * Resolves true when the agent answered with a catalog. While the agent is down, the last catalog and the
   * chosen model + thinking stay as they are (an empty answer is not "no provider connected"), and a retry
   * is scheduled.
   */
  const refreshCatalog = useCallback(async (): Promise<boolean> => {
    const [nextAgents, catalog, nextTools] = await Promise.all([
      opencode.agents.list(),
      readAgentCatalog(),
      opencode.tools.ids(),
    ]);
    setAgents(nextAgents);
    setTools(nextTools);
    if (!catalog.directory) {
      setAgentUnavailable(catalog.down);
      scheduleAgentRetry();
      return false;
    }
    if (agentRetryTimerRef.current) {
      clearTimeout(agentRetryTimerRef.current);
      agentRetryTimerRef.current = null;
    }
    setAgentUnavailable(null);
    const providerDirectory = catalog.directory;
    const connectedProviderIDs = new Set(providerDirectory.connected ?? []);
    // The 'opencode' and 'opencode-go' providers offer free, keyless
    // models built into the engine.  The engine may not report them as
    // "connected" (no API key to validate), so treat them as implicitly
    // connected so their models always appear in the catalog.
    const FREE_PROVIDER_IDS = ["opencode", "opencode-go", "tokenharbor"];
    for (const freeID of FREE_PROVIDER_IDS) {
      if ((providerDirectory.all ?? []).some((p) => p.id === freeID)) {
        connectedProviderIDs.add(freeID);
      }
    }
    const nextModels = enrichModelsReasoningVariants(
      dedupeModelsByToken(
        (providerDirectory.all ?? [])
          .filter((provider) => connectedProviderIDs.has(provider.id))
          .flatMap((provider) => Object.values(provider.models ?? {}) as Model[]),
      ),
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

    setModels(nextModels);
    setSupportedModels(nextSupportedModels);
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
      const preferredThinking = readQueryDefaultThinkingForModel(selectedModelToken) || currentVariant;
      const nextVariant = pickPreferredVariant(variantKeys, preferredThinking);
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
    return true;
  }, [currentAgent, currentModel, currentVariant, opencode.agents, opencode.tools, readAgentCatalog, scheduleAgentRetry]);

  useEffect(() => {
    refreshCatalogRef.current = refreshCatalog;
  }, [refreshCatalog]);

  useEffect(() => () => {
    if (agentRetryTimerRef.current) {
      clearTimeout(agentRetryTimerRef.current);
      agentRetryTimerRef.current = null;
    }
  }, []);

  const retryAgentConnection = useCallback(async (): Promise<boolean> => {
    if (agentRetryTimerRef.current) {
      clearTimeout(agentRetryTimerRef.current);
      agentRetryTimerRef.current = null;
    }
    try {
      return await refreshCatalogRef.current();
    } catch (cause) {
      setAgentUnavailable(agentUnavailableFromError(cause));
      scheduleAgentRetry();
      return false;
    }
  }, [scheduleAgentRetry]);

  const listAvailableProviders = readProviderDirectory;

  const listProviderAuthMethods = useCallback(async (): Promise<Record<string, OpenCodeProviderAuthMethod[]>> => {
    return request<Record<string, OpenCodeProviderAuthMethod[]>>("/api/runtime/opencode/provider/auth");
  }, []);

  const refreshProviderCatalog = useCallback(async (providerID: string): Promise<void> => {
    await request<boolean>("/api/runtime/opencode/instance/dispose", { method: "POST" });
    await refreshCatalog();
  }, [refreshCatalog]);

  const refreshCatalogForContext = useCallback(async (): Promise<void> => {
    await refreshCatalog();
  }, [refreshCatalog]);

  const requestRuntimeJson = useCallback(async <T,>(path: string, init: RequestInit, fallback: string): Promise<T> => {
    try {
      return await request<T>(`/api/runtime/opencode${path}`, init);
    } catch (cause) {
      throw new Error(getErrorMessage(cause, fallback));
    }
  }, []);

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
      return requestRuntimeJson<OpenCodeProviderAuthorization | undefined>(
        `/provider/${encodeURIComponent(id)}/oauth/authorize`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ method }),
        },
        `Failed to start OAuth for ${id}.`,
      );
    },
    [requestRuntimeJson],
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
    if (token) {
      writeQueryLastUsedModel(token);
      if (activeSessionIdRef.current) {
        writeSessionModel(activeSessionIdRef.current, token);
      }
    }
    const selectedModel = models.find((item) => `${item.providerID}/${item.id}` === token);
    const variantKeys = Object.keys(getModelVariants(selectedModel));
    if (variantKeys.length === 0) {
      if (currentVariant) {
        setCurrentVariant("");
      }
      return;
    }
    const preferredThinking = readQueryDefaultThinkingForModel(token) || currentVariant;
    const nextVariant = pickPreferredVariant(variantKeys, preferredThinking);
    if (nextVariant !== currentVariant) {
      setCurrentVariant(nextVariant);
      if (nextVariant) {
        writeQueryLastUsedThinking(nextVariant);
        if (activeSessionIdRef.current) {
          writeSessionThinking(activeSessionIdRef.current, nextVariant);
        }
      }
    }
  }, [currentVariant, models]);

  const updateCurrentVariant = useCallback((variant: string) => {
    const trimmed = variant.trim();
    setCurrentVariant(trimmed);
    if (trimmed) {
      writeQueryLastUsedThinking(trimmed);
      if (activeSessionIdRef.current) {
        writeSessionThinking(activeSessionIdRef.current, trimmed);
      }
    }
  }, []);

  const checkHealth = useCallback(async () => {
    await request<{ ok: boolean }>("/api/runtime/opencode/health");
  }, []);

  const refreshRuntimeConnection = useCallback(async (): Promise<boolean> => {
    if (!runtimeScopeReady || !runtimeDirectory) {
      setConnected(false);
      return false;
    }
    if (runtimeInitRef.current) {
      return runtimeInitRef.current;
    }

    const run = (async () => {
      try {
        setError(null);
        await checkHealth();
        setOpencodeAvailable(true);
        await refreshCatalog();
        await refreshSessions();
        await refreshSessionStatuses().catch(() => {});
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
  }, [checkHealth, refreshCatalog, refreshSessionStatuses, refreshSessions, runtimeDirectory, runtimeScopeReady]);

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
        setSessionStatuses,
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
      sessionStatuses,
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
      agentUnavailable,
    }),
    [
      agentUnavailable,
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
      sessionStatuses,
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
      refreshCatalog: refreshCatalogForContext,
      retryAgentConnection,
      listAvailableProviders,
      listProviderAuthMethods,
      connectProviderApiKey,
      reconnectProvider,
      disconnectProvider,
      deleteProviderCredentials,
      authorizeProviderOAuth,
      completeProviderOAuth,
      refreshSessions,
      refreshSessionStatuses,
      refreshMessages,
      createSession,
      forkSession,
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
      forkSession,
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
      refreshCatalogForContext,
      retryAgentConnection,
      listAvailableProviders,
      listProviderAuthMethods,
      connectProviderApiKey,
      reconnectProvider,
      disconnectProvider,
      deleteProviderCredentials,
      authorizeProviderOAuth,
      completeProviderOAuth,
      refreshMessages,
      refreshSessionStatuses,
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
