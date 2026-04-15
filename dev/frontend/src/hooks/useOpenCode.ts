"use client";

import { useCallback, useMemo } from "react";

import { createOpencodeClient, type OpencodeClient } from "@opencode/sdk/client";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";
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

const DEFAULT_OPENCODE_URL = "http://localhost:4096";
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

function resolveBaseUrl(baseUrl?: string): string {
  const fromArgument = baseUrl?.trim();
  if (fromArgument) {
    return fromArgument;
  }
  const fromEnv = process.env.NEXT_PUBLIC_OPENCODE_URL?.trim();
  return fromEnv || DEFAULT_OPENCODE_URL;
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

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function createClient(options: OpenCodeClientOptions = {}): OpencodeClient {
  return createOpencodeClient({
    baseUrl: resolveBaseUrl(options.baseUrl),
    directory: resolveDirectory(options.directory),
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
      revert,
      unrevert,
      abort,
      remove,
      select,
    }),
    [create, get, update, revert, unrevert, abort, list, remove, select],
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

export function useSSE(client: OpencodeClient, directory?: string) {
  const connect = useCallback(
    async ({ onEvent, onError, signal }: OpenCodeSseInput): Promise<void> => {
      while (!signal?.aborted) {
        try {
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
        } catch (cause) {
          if (signal?.aborted) {
            return;
          }
          onError?.(cause);
          await sleep(SSE_RETRY_DELAY_MS);
        }
      }
    },
    [client, directory],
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
  const client = useMemo(() => createClient({ baseUrl, directory }), [baseUrl, directory]);

  const session = useSession(client, directory);
  const messages = useMessages(client, directory);
  const sendMessage = useSendMessage(client, directory);
  const agents = useAgents(client, directory);
  const models = useModels(client, directory);
  const config = useConfig(client, directory);
  const tools = useTools(client, directory);
  const files = useFiles(client, directory);
  const permission = usePermission(client, directory);
  const sse = useSSE(client, directory);

  return useMemo(
    () => ({
      baseUrl: resolveBaseUrl(baseUrl),
      directory: resolveDirectory(directory),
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
      baseUrl,
      client,
      config,
      directory,
      files,
      messages,
      models,
      permission,
      sendMessage,
      session,
      sse,
      tools,
    ],
  );
}

export type { Agent, Config, Event, Message, Model, Part, Permission, Provider, Session, Todo };
