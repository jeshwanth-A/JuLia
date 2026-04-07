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
  type SessionMessageRecord,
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
import type { Agent, Event, Message, Model, Part, Permission, Session, Todo } from "@/types/opencode";

const PART_COALESCE_MS = 16;
const PREFERRED_AGENT_ORDER = [JULIA_DEFAULT_AGENT, "plan"] as const;
const PREFERRED_VARIANT_ORDER = [JULIA_DEFAULT_VARIANT, "high", "xhigh", "low"] as const;
function sortById<T extends { id: string }>(items: T[]): T[] {
  return [...items].sort((left, right) => left.id.localeCompare(right.id));
}

function upsertById<T extends { id: string }>(items: T[], item: T): T[] {
  const index = items.findIndex((entry) => entry.id === item.id);
  if (index === -1) {
    return sortById([...items, item]);
  }
  const next = [...items];
  next[index] = item;
  return sortById(next);
}

function toPartsMap(records: SessionMessageRecord[]): Map<string, Part[]> {
  const next = new Map<string, Part[]>();
  for (const record of records) {
    next.set(record.info.id, sortById(record.parts));
  }
  return next;
}

function pickPreferredVariant(variantKeys: string[], currentVariant: string): string {
  if (variantKeys.length === 0) {
    return "";
  }
  if (currentVariant && variantKeys.includes(currentVariant)) {
    return currentVariant;
  }
  for (const variant of PREFERRED_VARIANT_ORDER) {
    if (variantKeys.includes(variant)) {
      return variant;
    }
  }
  return variantKeys[0] ?? "";
}

function getModelVariants(model?: Model): Record<string, unknown> {
  return model?.variants ?? {};
}

export interface OpenCodeState {
  connected: boolean;
  needsProviderSetup: boolean;
  session: Session | null;
  sessions: Session[];
  messages: Message[];
  parts: Map<string, Part[]>;
  streaming: boolean;
  currentAgent: string;
  currentModel: string;
  currentVariant: string;
  permissions: Permission[];
  tools: string[];
  agents: Agent[];
  models: Model[];
  supportedModels: Model[];
  todos: Todo[];
  error: string | null;
}

export interface OpenCodeProviderDirectoryItem {
  id: string;
  name: string;
  env: string[];
  models: Record<string, unknown>;
}

export interface OpenCodeProviderDirectory {
  all: OpenCodeProviderDirectoryItem[];
  default: Record<string, string>;
  connected: string[];
}

export interface OpenCodeProviderAuthMethod {
  type: "oauth" | "api";
  label: string;
}

export interface OpenCodeProviderAuthorization {
  url: string;
  method: "auto" | "code";
  instructions: string;
}

interface OpenCodeContextValue {
  state: OpenCodeState;
  refreshCatalog: () => Promise<void>;
  listAvailableProviders: () => Promise<OpenCodeProviderDirectory>;
  listProviderAuthMethods: () => Promise<Record<string, OpenCodeProviderAuthMethod[]>>;
  connectProviderApiKey: (providerID: string, apiKey: string) => Promise<void>;
  disconnectProvider: (providerID: string) => Promise<void>;
  deleteProviderCredentials: (providerID: string) => Promise<void>;
  authorizeProviderOAuth: (providerID: string, method: number) => Promise<OpenCodeProviderAuthorization | undefined>;
  completeProviderOAuth: (providerID: string, method: number, code?: string) => Promise<void>;
  refreshSessions: () => Promise<Session[]>;
  refreshMessages: (sessionID?: string) => Promise<void>;
  createSession: (title?: string) => Promise<Session>;
  selectSession: (sessionID: string) => Promise<void>;
  deleteSession: (sessionID: string) => Promise<void>;
  updateSessionTitle: (sessionID: string, title: string) => Promise<void>;
  shareSession: (sessionID?: string) => Promise<void>;
  unshareSession: (sessionID?: string) => Promise<void>;
  summarizeSession: (providerID: string, modelID: string, sessionID?: string) => Promise<void>;
  abortSession: (sessionID?: string) => Promise<void>;
  revertSession: (sessionID?: string) => Promise<void>;
  unrevertSession: (sessionID?: string) => Promise<void>;
  sendMessage: (input: Omit<SendMessageInput, "sessionID"> & { sessionID?: string }) => Promise<void>;
  sendCommand: (input: Omit<SendCommandInput, "sessionID"> & { sessionID?: string }) => Promise<void>;
  sendShell: (input: Omit<SendShellInput, "sessionID" | "agent"> & { sessionID?: string; agent?: string }) => Promise<void>;
  searchFiles: (query: string, includeDirectories?: boolean) => Promise<string[]>;
  setCurrentAgent: (agent: string) => void;
  setCurrentModel: (model: string) => void;
  setCurrentVariant: (variant: string) => void;
  replyPermission: (permissionID: string, response: PermissionResponse) => Promise<boolean>;
}

interface OpenCodeProviderProps {
  children: React.ReactNode;
  baseUrl?: string;
  directory?: string;
  initialAgent?: string;
  initialModel?: string;
  initialVariant?: string;
}

const OpenCodeContext = createContext<OpenCodeContextValue | null>(null);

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

  const refreshCatalog = useCallback(async () => {
    const [nextAgents, providersPayload, nextTools] = await Promise.all([
      opencode.agents.list(),
      opencode.models.listProviders(),
      opencode.tools.ids(),
    ]);
    const nextModels = providersPayload.providers.flatMap((provider) => Object.values(provider.models ?? {}) as Model[]);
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
  }, [currentAgent, currentModel, currentVariant, opencode.agents, opencode.models, opencode.tools]);

  const listAvailableProviders = useCallback(async (): Promise<OpenCodeProviderDirectory> => {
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

  const listProviderAuthMethods = useCallback(async (): Promise<Record<string, OpenCodeProviderAuthMethod[]>> => {
    const result = await opencode.client.provider.auth({
      query: directory ? { directory } : undefined,
    }) as { data?: Record<string, OpenCodeProviderAuthMethod[]>; error?: unknown };
    if (result.error) {
      throw new Error(getErrorMessage(result.error, JULIA_RUNTIME_COPY.providerAuthLoadFailed));
    }
    return result.data ?? {};
  }, [directory, opencode.client.provider]);

  const connectProviderApiKey = useCallback(async (providerID: string, apiKey: string): Promise<void> => {
    const id = providerID.trim();
    const key = apiKey.trim();
    if (!id || !key) {
      throw new Error("Provider ID and API key are required.");
    }
    const result = await opencode.client.auth.set({
      query: directory ? { directory } : undefined,
      path: { id },
      body: { type: "api", key },
    }) as { data?: boolean; error?: unknown };
    if (result.error) {
      throw new Error(getErrorMessage(result.error, `Failed to connect provider ${id}.`));
    }
    const disposeResult = await opencode.client.instance.dispose({
      query: directory ? { directory } : undefined,
    }) as { data?: boolean; error?: unknown };
    if (disposeResult.error) {
      throw new Error(getErrorMessage(disposeResult.error, `Failed to refresh provider ${id}.`));
    }
    await refreshCatalog();
  }, [directory, opencode.client.auth, opencode.client.instance, refreshCatalog]);

  const removeProviderCredentials = useCallback(async (providerID: string): Promise<void> => {
    const id = providerID.trim();
    if (!id) {
      throw new Error("Provider ID is required.");
    }
    const base = opencode.baseUrl.replace(/\/$/, "");
    const params = new URLSearchParams();
    if (directory) {
      params.set("directory", directory);
    }
    const response = await fetch(
      `${base}/auth/${encodeURIComponent(id)}${params.toString() ? `?${params.toString()}` : ""}`,
      {
        method: "DELETE",
      },
    );
    if (!response.ok) {
      throw new Error(`Failed to disconnect provider ${id} (${response.status}).`);
    }
    const disposeResult = await opencode.client.instance.dispose({
      query: directory ? { directory } : undefined,
    }) as { data?: boolean; error?: unknown };
    if (disposeResult.error) {
      throw new Error(getErrorMessage(disposeResult.error, `Failed to refresh provider ${id}.`));
    }
    await refreshCatalog();
  }, [directory, opencode.baseUrl, opencode.client.instance, refreshCatalog]);

  const disconnectProvider = useCallback(async (providerID: string): Promise<void> => {
    await removeProviderCredentials(providerID);
  }, [removeProviderCredentials]);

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
      const result = await opencode.client.provider.oauth.callback({
        query: directory ? { directory } : undefined,
        path: { id },
        body: {
          method,
          ...(code ? { code } : {}),
        },
      }) as { data?: boolean; error?: unknown };
      if (result.error) {
        throw new Error(getErrorMessage(result.error, `Failed to complete OAuth for ${id}.`));
      }
      await refreshCatalog();
    },
    [directory, opencode.client.provider.oauth, refreshCatalog],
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

  const handleEvent = useCallback(
    (event: Event) => {
      if (event.type === "server.connected") {
        setConnected(true);
        return;
      }
      if (event.type === "server.instance.disposed") {
        setConnected(false);
        setStreaming(false);
        return;
      }
      if (event.type === "message.updated") {
        if (event.properties.info.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setMessages((current) => upsertById(current, event.properties.info));
        return;
      }
      if (event.type === "message.removed") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setMessages((current) => current.filter((message) => message.id !== event.properties.messageID));
        setParts((current) => {
          const next = new Map(current);
          next.delete(event.properties.messageID);
          return next;
        });
        return;
      }
      if (event.type === "message.part.updated") {
        if (event.properties.part.sessionID !== activeSessionIdRef.current) {
          return;
        }
        queuePart(event.properties.part);
        return;
      }
      if (event.type === "message.part.removed") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setParts((current) => {
          const next = new Map(current);
          const existing = next.get(event.properties.messageID);
          if (!existing) {
            return next;
          }
          next.set(
            event.properties.messageID,
            existing.filter((part) => part.id !== event.properties.partID),
          );
          return next;
        });
        return;
      }
      if (event.type === "permission.updated") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setPermissions((current) => upsertById(current, event.properties));
        return;
      }
      if (event.type === "permission.replied") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setPermissions((current) => current.filter((permission) => permission.id !== event.properties.permissionID));
        return;
      }
      if (event.type === "todo.updated") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setTodos(sortById(event.properties.todos));
        return;
      }
      if (event.type === "session.status") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setStreaming(event.properties.status.type !== "idle");
        return;
      }
      if (event.type === "session.idle") {
        if (event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        setStreaming(false);
        return;
      }
      if (event.type === "session.error") {
        if (event.properties.sessionID && event.properties.sessionID !== activeSessionIdRef.current) {
          return;
        }
        const details = event.properties.error?.data;
        const message =
          details && typeof details === "object" && "message" in details && typeof details.message === "string"
            ? details.message
            : JULIA_RUNTIME_COPY.sessionError;
        setError(message);
        setStreaming(false);
        return;
      }
      if (event.type === "session.created") {
        setSessions((current) => upsertById(current, event.properties.info));
        return;
      }
      if (event.type === "session.updated") {
        setSessions((current) => upsertById(current, event.properties.info));
        if (event.properties.info.id === activeSessionIdRef.current) {
          setSession(event.properties.info);
        }
        return;
      }
      if (event.type === "session.deleted") {
        setSessions((current) => current.filter((entry) => entry.id !== event.properties.info.id));
        if (event.properties.info.id === activeSessionIdRef.current) {
          setSession(null);
          setMessages([]);
          setParts(new Map());
          setPermissions([]);
          setTodos([]);
        }
      }
    },
    [queuePart],
  );

  useEffect(() => {
    let disposed = false;
    const run = async () => {
      try {
        setError(null);
        await checkHealth();
        setOpencodeAvailable(true);
        await refreshCatalog();
        const loaded = await refreshSessions();
        if (!disposed && loaded.length === 0) {
          const created = await createSession();
          await refreshMessages(created.id);
        }
        if (!disposed) {
          setConnected(true);
        }
      } catch (cause) {
        if (!disposed) {
          setOpencodeAvailable(false);
          setConnected(false);
          setError(getErrorMessage(cause, JULIA_RUNTIME_COPY.runtimeInitializeFailed));
          setNeedsProviderSetup(false);
        }
      }
    };
    void run();
    return () => {
      disposed = true;
    };
  }, [checkHealth, createSession, refreshCatalog, refreshMessages, refreshSessions]);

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
      refreshCatalog,
      listAvailableProviders,
    listProviderAuthMethods,
    connectProviderApiKey,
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
      refreshCatalog,
      listAvailableProviders,
    listProviderAuthMethods,
    connectProviderApiKey,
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
