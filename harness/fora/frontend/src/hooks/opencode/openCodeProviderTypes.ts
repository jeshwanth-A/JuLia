"use client";

import type { ReactNode } from "react";

import type {
  SendCommandInput,
  SendMessageInput,
  SendShellInput,
  PermissionResponse,
  SessionStatusInfo,
} from "@/hooks/useOpenCode";
import type { Agent, Message, Model, Part, Permission, Session, Todo } from "@/types/opencode";
import type { AgentUnavailableInfo } from "@/hooks/opencode/openCodeProviderUtils";

export interface OpenCodeState {
  connected: boolean;
  needsProviderSetup: boolean;
  session: Session | null;
  sessions: Session[];
  sessionStatuses: Record<string, SessionStatusInfo>;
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
  /** Set while `GET /api/agent/models` says the agent is down; the last catalog and chosen model are kept. */
  agentUnavailable: AgentUnavailableInfo | null;
}

export interface OpenCodeProviderDirectoryItem {
  id: string;
  name: string;
  env: string[];
  source?: "env" | "config" | "custom" | "api";
  disconnected?: boolean;
  key?: string | null;
  options?: Record<string, unknown>;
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

export interface OpenCodeContextValue {
  state: OpenCodeState;
  refreshRuntimeConnection: () => Promise<boolean>;
  refreshCatalog: () => Promise<void>;
  /** Asks the agent for its model list now; resolves true when it answered. */
  retryAgentConnection: () => Promise<boolean>;
  listAvailableProviders: () => Promise<OpenCodeProviderDirectory>;
  listProviderAuthMethods: () => Promise<Record<string, OpenCodeProviderAuthMethod[]>>;
  connectProviderApiKey: (providerID: string, apiKey: string) => Promise<void>;
  reconnectProvider: (providerID: string) => Promise<void>;
  disconnectProvider: (providerID: string) => Promise<void>;
  deleteProviderCredentials: (providerID: string) => Promise<void>;
  authorizeProviderOAuth: (providerID: string, method: number) => Promise<OpenCodeProviderAuthorization | undefined>;
  completeProviderOAuth: (providerID: string, method: number, code?: string) => Promise<void>;
  refreshSessions: () => Promise<Session[]>;
  refreshSessionStatuses: () => Promise<Record<string, SessionStatusInfo>>;
  refreshMessages: (sessionID?: string) => Promise<void>;
  createSession: (title?: string) => Promise<Session>;
  forkSession: (sessionID: string, messageID?: string) => Promise<Session>;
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

export interface OpenCodeProviderProps {
  children: ReactNode;
  baseUrl?: string;
  directory?: string;
  initialAgent?: string;
  initialModel?: string;
  initialVariant?: string;
}
