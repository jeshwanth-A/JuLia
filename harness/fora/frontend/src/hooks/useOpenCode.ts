"use client";

import { useCallback, useMemo } from "react";

import { createOpencodeClient, type OpencodeClient } from "@opencode/sdk/client";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";
import { fetchApi, getApiBaseUrl } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";
import type {
  Agent,
  AgentPartInput,
  Config,
  Event,
  FilePartInput,
  Message,
  Model,
  Part,
  Permission,
  Provider,
  Session,
  SubtaskPartInput,
  TextPartInput,
  Todo,
} from "@/types/opencode";

type ApiResult<T> = {
  data?: T;
  error?: unknown;
};

type QueryShape = {
  directory?: string;
};

const OPENCODE_PROXY_PATH = "/api/runtime/opencode";
const SSE_RETRY_DELAY_MS = 1_000;

export type OpenCodePartInput = TextPartInput | FilePartInput | AgentPartInput | SubtaskPartInput;
export type PermissionResponse = "once" | "always" | "reject";

export interface OpenCodeClientOptions {
  baseUrl?: string;
  directory?: string;
}

export interface SessionCreateInput {
  parentID?: string;
  title?: string;
}

export interface SessionForkInput {
  messageID?: string;
}

export type SessionStatusInfo =
  | { type: "idle" }
  | { type: "busy" }
  | { type: "retry"; attempt: number; message: string; next: number };

export interface SessionUpdateInput {
  title?: string;
}

export interface SessionMessageRecord {
  info: Message;
  parts: Part[];
}

export interface SendMessageInput {
  sessionID: string;
  parts: OpenCodePartInput[];
  messageID?: string;
  model?: {
    providerID: string;
    modelID: string;
  };
  agent?: string;
  noReply?: boolean;
  system?: string;
  tools?: Record<string, boolean>;
  variant?: string;
}

export interface SendCommandInput {
  sessionID: string;
  command: string;
  arguments: string;
  messageID?: string;
  agent?: string;
  model?: string;
  variant?: string;
  parts?: FilePartInput[];
}

export interface SendShellInput {
  sessionID: string;
  command: string;
  agent: string;
  model?: {
    providerID: string;
    modelID: string;
  };
}

export interface OpenCodeSseInput {
  onEvent: (event: Event) => void;
  onError?: (error: unknown) => void;
  signal?: AbortSignal;
}

export type UseOpenCodeOptions = OpenCodeClientOptions;

function resolveDirectory(directory?: string): string | undefined {
  const value = directory?.trim();
  return value ? value : undefined;
}

function normalizeBaseUrl(value: string): string {
  return value.trim().replace(/\/$/, "");
}

function defaultProxyBaseUrl(): string {
  return `${getApiBaseUrl()}${OPENCODE_PROXY_PATH}`;
}

function isBackendProxyBaseUrl(value: string): boolean {
  try {
    return new URL(value).pathname.replace(/\/$/, "").endsWith(OPENCODE_PROXY_PATH);
  } catch {
    return value.replace(/\/$/, "").endsWith(OPENCODE_PROXY_PATH);
  }
}

function resolveBaseUrl(baseUrl?: string): string {
  const fromArgument = baseUrl?.trim();
  if (fromArgument) {
    return normalizeBaseUrl(fromArgument);
  }
  const fromEnv = process.env.NEXT_PUBLIC_OPENCODE_URL?.trim();
  if (fromEnv && isBackendProxyBaseUrl(fromEnv)) {
    // Keep backend-proxy traffic on the same API origin as the rest of Forge.
    return defaultProxyBaseUrl();
  }
  return defaultProxyBaseUrl();
}

function buildQuery(directory?: string): QueryShape | undefined {
  const resolved = resolveDirectory(directory);
  return resolved ? { directory: resolved } : undefined;
}

function assertNoError(result: ApiResult<unknown>, fallback: string): void {
  if (result.error) {
    throw new Error(getErrorMessage(result.error, fallback));
  }
}

function unwrap<T>(result: ApiResult<T>, fallback: string): T {
  assertNoError(result, fallback);
  if (result.data === undefined) {
    throw new Error(fallback);
  }
  return result.data;
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal?.aborted) {
      resolve();
      return;
    }
    let timeout: ReturnType<typeof setTimeout>;
    const onAbort = () => {
      clearTimeout(timeout);
      finish();
    };
    const finish = () => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    };
    timeout = setTimeout(finish, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function buildRuntimeUrl(baseUrl: string, path: string, directory?: string): string {
  const query = buildQuery(directory);
  const queryString = query ? new URLSearchParams(query as Record<string, string>).toString() : "";
  return `${baseUrl.replace(/\/$/, "")}${path}${queryString ? `?${queryString}` : ""}`;
}

async function consumeEventStream(response: Response, onEvent: (event: Event) => void, onError?: (error: unknown) => void, signal?: AbortSignal): Promise<void> {
  if (!response.body) {
    throw new Error("Forge runtime event stream did not return a body.");
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  const emitChunk = (chunk: string) => {
    const data = chunk
      .split(/\r\n|\n|\r/)
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.replace(/^data:\s*/, ""))
      .join("\n")
      .trim();
    if (!data) {
      return;
    }
    let event: Event;
    try {
      event = JSON.parse(data) as Event;
    } catch (cause) {
      onError?.(cause);
      return;
    }
    try {
      onEvent(event);
    } catch (cause) {
      onError?.(cause);
    }
  };
  try {
    while (!signal?.aborted) {
      const { done, value } = await reader.read();
      if (done) {
        if (buffer) {
          emitChunk(buffer);
        }
        return;
      }
      buffer += value;
      const chunks = buffer.split(/\r\n\r\n|\n\n|\r\r/);
      buffer = chunks.pop() ?? "";
      for (const chunk of chunks) {
        emitChunk(chunk);
      }
    }
  } finally {
    try {
      await reader.cancel();
    } catch {
      // The stream may already be closed.
    }
  }
}

export function createClient(options: OpenCodeClientOptions = {}): OpencodeClient {
  const resolvedBaseUrl = resolveBaseUrl(options.baseUrl);
  const usesBackendProxy = isBackendProxyBaseUrl(resolvedBaseUrl);
  return createOpencodeClient({
    baseUrl: resolvedBaseUrl,
    directory: usesBackendProxy ? undefined : resolveDirectory(options.directory),
    ...(usesBackendProxy ? { fetch: fetchApi } : {}),
  });
}

export function useSession(client: OpencodeClient, directory?: string) {
  const list = useCallback(async (): Promise<Session[]> => {
    const result = (await client.session.list({ query: buildQuery(directory) })) as ApiResult<Session[]>;
    return unwrap(result, JULIA_RUNTIME_COPY.sessionsListFailed);
  }, [client, directory]);

  const create = useCallback(
    async (input: SessionCreateInput = {}): Promise<Session> => {
      const result = (await client.session.create({
        query: buildQuery(directory),
        body: input,
      })) as ApiResult<Session>;
      return unwrap(result, JULIA_RUNTIME_COPY.sessionCreateFailed);
    },
    [client, directory],
  );

  const fork = useCallback(
    async (sessionID: string, input: SessionForkInput = {}): Promise<Session> => {
      const result = (await client.session.fork({
        query: buildQuery(directory),
        path: { id: sessionID },
        body: input,
      })) as ApiResult<Session>;
      return unwrap(result, JULIA_RUNTIME_COPY.sessionForkFailed);
    },
    [client, directory],
  );

  const status = useCallback(async (): Promise<Record<string, SessionStatusInfo>> => {
    const result = (await client.session.status({
      query: buildQuery(directory),
    })) as ApiResult<Record<string, SessionStatusInfo>>;
    return unwrap(result, JULIA_RUNTIME_COPY.sessionStatusFailed);
  }, [client, directory]);

  const get = useCallback(
    async (sessionID: string): Promise<Session> => {
      const result = (await client.session.get({
        query: buildQuery(directory),
        path: { id: sessionID },
      })) as ApiResult<Session>;
      return unwrap(result, JULIA_RUNTIME_COPY.sessionLoadFailed);
    },
    [client, directory],
  );

  const update = useCallback(
    async (sessionID: string, input: SessionUpdateInput): Promise<Session> => {
      const result = (await client.session.update({
        query: buildQuery(directory),
        path: { id: sessionID },
        body: input,
      })) as ApiResult<Session>;
      return unwrap(result, JULIA_RUNTIME_COPY.sessionTitleUpdateFailed);
    },
    [client, directory],
  );

  const revert = useCallback(
    async (sessionID: string): Promise<void> => {
      const result = (await client.session.revert({
        query: buildQuery(directory),
        path: { id: sessionID },
      })) as ApiResult<unknown>;
      assertNoError(result, JULIA_RUNTIME_COPY.sessionRevertFailed);
    },
    [client, directory],
  );

  const unrevert = useCallback(
    async (sessionID: string): Promise<void> => {
      const result = (await client.session.unrevert({
        query: buildQuery(directory),
        path: { id: sessionID },
      })) as ApiResult<unknown>;
      assertNoError(result, JULIA_RUNTIME_COPY.sessionUnrevertFailed);
    },
    [client, directory],
  );

  const abort = useCallback(
    async (sessionID: string): Promise<void> => {
      const result = (await client.session.abort({
        query: buildQuery(directory),
        path: { id: sessionID },
      })) as ApiResult<unknown>;
      assertNoError(result, JULIA_RUNTIME_COPY.sessionAbortFailed);
    },
    [client, directory],
  );

  const remove = useCallback(
    async (sessionID: string): Promise<boolean> => {
      const result = (await client.session.delete({
        query: buildQuery(directory),
        path: { id: sessionID },
      })) as ApiResult<boolean>;
      return Boolean(unwrap(result, JULIA_RUNTIME_COPY.sessionDeleteFailed));
    },
    [client, directory],
  );

  const select = useCallback(
    async (sessionID: string): Promise<Session> => {
      return get(sessionID);
    },
    [get],
  );

  return useMemo(
    () => ({
      list,
      create,
      get,
      update,
      fork,
      status,
      revert,
      unrevert,
      abort,
      remove,
      select,
    }),
    [create, fork, get, status, update, revert, unrevert, abort, list, remove, select],
  );
}

export function useMessages(client: OpencodeClient, directory?: string) {
  const list = useCallback(
    async (sessionID: string, limit?: number): Promise<SessionMessageRecord[]> => {
      const result = (await client.session.messages({
        query: {
          ...(buildQuery(directory) ?? {}),
          ...(typeof limit === "number" ? { limit } : {}),
        },
        path: { id: sessionID },
      })) as ApiResult<SessionMessageRecord[]>;
      return unwrap(result, JULIA_RUNTIME_COPY.sessionMessagesLoadFailed);
    },
    [client, directory],
  );

  return useMemo(
    () => ({
      list,
    }),
    [list],
  );
}

export function useSendMessage(client: OpencodeClient, directory?: string) {
  const send = useCallback(
    async (input: SendMessageInput): Promise<void> => {
      const result = (await client.session.promptAsync({
        query: buildQuery(directory),
        path: { id: input.sessionID },
        body: {
          messageID: input.messageID,
          model: input.model,
          agent: input.agent,
          noReply: input.noReply,
          system: input.system,
          tools: input.tools,
          ...(input.variant ? { variant: input.variant } : {}),
          parts: input.parts,
        },
      })) as ApiResult<unknown>;
      assertNoError(result, JULIA_RUNTIME_COPY.sessionPromptFailed);
    },
    [client, directory],
  );

  const command = useCallback(
    async (input: SendCommandInput): Promise<void> => {
      const result = (await client.session.command({
        query: buildQuery(directory),
        path: { id: input.sessionID },
        body: {
          command: input.command,
          arguments: input.arguments,
          messageID: input.messageID,
          agent: input.agent,
          model: input.model,
          ...(input.variant ? { variant: input.variant } : {}),
        },
      })) as ApiResult<unknown>;
      assertNoError(result, JULIA_RUNTIME_COPY.sessionCommandFailed);
    },
    [client, directory],
  );

  const shell = useCallback(
    async (input: SendShellInput): Promise<void> => {
      const result = (await client.session.shell({
        query: buildQuery(directory),
        path: { id: input.sessionID },
        body: {
          command: input.command,
          agent: input.agent,
          model: input.model,
        },
      })) as ApiResult<unknown>;
      assertNoError(result, JULIA_RUNTIME_COPY.sessionShellFailed);
    },
    [client, directory],
  );

  return useMemo(
    () => ({
      send,
      command,
      shell,
    }),
    [command, send, shell],
  );
}

export function useAgents(client: OpencodeClient, directory?: string) {
  const list = useCallback(async (): Promise<Agent[]> => {
    const result = (await client.app.agents({
      query: buildQuery(directory),
    })) as ApiResult<Agent[]>;
    return unwrap(result, JULIA_RUNTIME_COPY.agentsListFailed);
  }, [client, directory]);

  return useMemo(
    () => ({
      list,
    }),
    [list],
  );
}

export function useModels(client: OpencodeClient, directory?: string) {
  const listProviders = useCallback(async (): Promise<{ providers: Provider[]; default: Record<string, string> }> => {
    const result = (await client.config.providers({
      query: buildQuery(directory),
    })) as ApiResult<{ providers: Provider[]; default: Record<string, string> }>;
    return unwrap(result, JULIA_RUNTIME_COPY.modelProvidersListFailed);
  }, [client, directory]);

  const listModels = useCallback(async (): Promise<Model[]> => {
    const payload = await listProviders();
    const seen = new Set<string>();
    return payload.providers
      .flatMap((provider) => Object.values(provider.models ?? {}) as Model[])
      .filter((model) => {
        const token = `${model.providerID}/${model.id}`;
        if (seen.has(token)) {
          return false;
        }
        seen.add(token);
        return true;
      });
  }, [listProviders]);

  return useMemo(
    () => ({
      listProviders,
      listModels,
    }),
    [listModels, listProviders],
  );
}

export function useConfig(client: OpencodeClient, directory?: string) {
  const get = useCallback(async (): Promise<Config> => {
    const result = (await client.config.get({
      query: buildQuery(directory),
    })) as ApiResult<Config>;
    return unwrap(result, JULIA_RUNTIME_COPY.runtimeConfigLoadFailed);
  }, [client, directory]);

  const patch = useCallback(
    async (config: Config): Promise<Config> => {
      const result = (await client.config.update({
        query: buildQuery(directory),
        body: config,
      })) as ApiResult<Config>;
      return unwrap(result, JULIA_RUNTIME_COPY.runtimeConfigUpdateFailed);
    },
    [client, directory],
  );

  return useMemo(
    () => ({
      get,
      patch,
    }),
    [get, patch],
  );
}

export function useTools(client: OpencodeClient, directory?: string) {
  const ids = useCallback(async (): Promise<string[]> => {
    const result = (await client.tool.ids({
      query: buildQuery(directory),
    })) as ApiResult<string[]>;
    return unwrap(result, JULIA_RUNTIME_COPY.runtimeToolIdsListFailed);
  }, [client, directory]);

  const listForModel = useCallback(
    async (provider: string, model: string) => {
      const result = (await client.tool.list({
        query: {
          ...(buildQuery(directory) ?? {}),
          provider,
          model,
        },
      })) as ApiResult<unknown>;
      return unwrap(result, JULIA_RUNTIME_COPY.runtimeToolsListFailed);
    },
    [client, directory],
  );

  return useMemo(
    () => ({
      ids,
      listForModel,
    }),
    [ids, listForModel],
  );
}

export function useFiles(client: OpencodeClient, directory?: string) {
  const search = useCallback(
    async (query: string, includeDirectories = false): Promise<string[]> => {
      const result = (await client.find.files({
        query: {
          ...(buildQuery(directory) ?? {}),
          query,
          dirs: includeDirectories ? "true" : "false",
        },
      })) as ApiResult<string[]>;
      return unwrap(result, JULIA_RUNTIME_COPY.runtimeFileSearchFailed);
    },
    [client, directory],
  );

  return useMemo(
    () => ({
      search,
    }),
    [search],
  );
}

export function usePermission(client: OpencodeClient, directory?: string) {
  const reply = useCallback(
    async (sessionID: string, permissionID: string, response: PermissionResponse): Promise<boolean> => {
      const result = (await client.postSessionIdPermissionsPermissionId({
        query: buildQuery(directory),
        path: {
          id: sessionID,
          permissionID,
        },
        body: { response },
      })) as ApiResult<boolean>;
      return Boolean(unwrap(result, JULIA_RUNTIME_COPY.permissionReplyFailed));
    },
    [client, directory],
  );

  return useMemo(
    () => ({
      reply,
    }),
    [reply],
  );
}

export function useSSE(client: OpencodeClient, directory: string | undefined, baseUrl: string, useApiFetch: boolean) {
  const connect = useCallback(
    async ({ onEvent, onError, signal }: OpenCodeSseInput): Promise<void> => {
      let retryAttempt = 0;
      while (!signal?.aborted) {
        let retryDelay = SSE_RETRY_DELAY_MS;
        try {
          if (useApiFetch) {
            const response = await fetchApi(
              new Request(buildRuntimeUrl(baseUrl, "/event", directory), {
                headers: { Accept: "text/event-stream" },
                signal,
              }),
            );
            if (!response.ok) {
              try {
                await response.body?.cancel();
              } catch {
                // The response may already be closed.
              }
              throw new Error(`SSE failed: ${response.status} ${response.statusText}`);
            }
            await consumeEventStream(response, onEvent, onError, signal);
          } else {
            const events = await client.event.subscribe({
              query: buildQuery(directory),
              signal,
            });
            for await (const event of events.stream) {
              if (signal?.aborted) {
                return;
              }
              onEvent(event as Event);
            }
          }
          retryAttempt = 0;
        } catch (cause) {
          if (signal?.aborted) {
            return;
          }
          onError?.(cause);
          retryDelay = Math.min(SSE_RETRY_DELAY_MS * 2 ** retryAttempt, 30_000);
          retryAttempt += 1;
        }
        if (signal?.aborted) {
          return;
        }
        await sleep(retryDelay, signal);
      }
    },
    [baseUrl, client, directory, useApiFetch],
  );

  return useMemo(
    () => ({
      connect,
    }),
    [connect],
  );
}

export function useOpenCode(options: UseOpenCodeOptions = {}) {
  const { baseUrl, directory } = options;
  const resolvedBaseUrl = resolveBaseUrl(baseUrl);
  const usesBackendProxy = isBackendProxyBaseUrl(resolvedBaseUrl);
  const sdkDirectory = usesBackendProxy ? undefined : directory;
  const client = useMemo(() => createClient({ baseUrl: resolvedBaseUrl, directory: sdkDirectory }), [resolvedBaseUrl, sdkDirectory]);

  const session = useSession(client, sdkDirectory);
  const messages = useMessages(client, sdkDirectory);
  const sendMessage = useSendMessage(client, sdkDirectory);
  const agents = useAgents(client, sdkDirectory);
  const models = useModels(client, sdkDirectory);
  const config = useConfig(client, sdkDirectory);
  const tools = useTools(client, sdkDirectory);
  const files = useFiles(client, sdkDirectory);
  const permission = usePermission(client, sdkDirectory);
  const sse = useSSE(client, sdkDirectory, resolvedBaseUrl, usesBackendProxy);

  return useMemo(
    () => ({
      baseUrl: resolvedBaseUrl,
      directory: resolveDirectory(sdkDirectory),
      client,
      session,
      messages,
      sendMessage,
      agents,
      models,
      config,
      tools,
      files,
      permission,
      sse,
    }),
    [
      agents,
      resolvedBaseUrl,
      client,
      config,
      files,
      messages,
      models,
      permission,
      sendMessage,
      session,
      sdkDirectory,
      sse,
      tools,
    ],
  );
}

export type { Agent, Config, Event, Message, Model, Part, Permission, Provider, Session, Todo };
