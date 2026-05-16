"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import {
  getAgentBudget,
  getAgentWebSocketUrl,
  resetAgent,
  runAgentTool,
  type AgentBudget,
} from "@/lib/api";
import { API_PROTOCOL_VERSION } from "@/lib/generated/contracts";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export interface AgentToolCall {
  name: string;
  arguments: Record<string, unknown>;
}

export interface AgentObservation {
  tool_name: string;
  result: unknown;
  success: boolean;
  error: string;
}

export interface AgentStep {
  thought: string;
  tool_calls: AgentToolCall[];
  observations: AgentObservation[];
  annotation?: Record<string, unknown>;
  tool_name?: string;
  status?: string;
  description?: string;
  result_type?: string;
  metadata?: Record<string, unknown>;
}

export interface AgentStepRecord {
  id: string;
  queryId: number;
  index: number;
  step: AgentStep;
}

export interface AgentMessage {
  id: string;
  queryId: number;
  role: "user" | "assistant" | "system" | "error";
  text: string;
  createdAt: string;
  annotations?: Record<string, unknown>[];
}

type ConnectionState = "connecting" | "connected" | "disconnected";
const MAX_RECONNECT_ATTEMPTS = 10;
const RECONNECT_BASE_DELAY_MS = 1000;
const RECONNECT_MAX_DELAY_MS = 30_000;
const HEARTBEAT_INTERVAL_MS = 30_000;
const HEARTBEAT_STALE_THRESHOLD_MS = 120_000;

interface UseAgentOptions {
  projectId?: string | null;
  sessionId?: string | null;
  onRuntimeFilesChanged?: (detail: RuntimeFilesChangedNotification) => void;
}

interface ActiveAgentRequest {
  queryId: number;
  requestId: string;
  projectId: string | null;
  requestScopeKey: string;
  viewScopeKey: string;
}

interface RuntimeFilesChangedNotification {
  projectId?: string | null;
}

export interface AgentSummary {
  totalQueries: number;
  totalSteps: number;
  activeStepCount: number;
}

export interface UseAgentResult {
  addSystemMessage: (text: string) => void;
  budget: AgentBudget | null;
  clearConversation: () => void;
  connectionState: ConnectionState;
  ingestResponseEnvelope: (payload: Record<string, unknown>) => void;
  error: string | null;
  executeTool: (toolCall: AgentToolCall) => Promise<AgentObservation>;
  isReconnecting: boolean;
  isStreaming: boolean;
  loading: boolean;
  messages: AgentMessage[];
  data: {
    messages: AgentMessage[];
    steps: AgentStepRecord[];
    budget: AgentBudget | null;
  };
  refreshBudget: () => Promise<AgentBudget | null>;
  resetConversation: () => Promise<void>;
  sendQuery: (text: string, context?: Record<string, unknown>) => void;
  statusText: string;
  steps: AgentStepRecord[];
  summary: AgentSummary;
}

interface AgentSocketEnvelope {
  type?: unknown;
  request_id?: unknown;
  text?: unknown;
  step?: unknown;
  output?: unknown;
  message?: unknown;
}

function makeId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function readErrorDetail(value: unknown): string {
  if (typeof value === "string") {
    return value.trim();
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return "";
  }
  const record = value as Record<string, unknown>;
  if (typeof record.detail === "string" && record.detail.trim()) {
    return record.detail.trim();
  }
  if (typeof record.message === "string" && record.message.trim()) {
    return record.message.trim();
  }
  if (record.error && typeof record.error === "object" && !Array.isArray(record.error)) {
    return readErrorDetail(record.error);
  }
  return "";
}

function formatAgentErrorMessage(value: unknown): string {
  const raw = String(value ?? "").trim() || "Agent request failed.";
  const jsonStart = raw.indexOf("{");
  let prefix = "";
  let detail = "";

  if (jsonStart >= 0) {
    prefix = raw.slice(0, jsonStart).replace(/:\s*$/, "").trim();
    try {
      detail = readErrorDetail(JSON.parse(raw.slice(jsonStart)));
    } catch {
      detail = "";
    }
  }

  const message = detail ? `${prefix ? `${prefix}: ` : ""}${detail}` : raw;
  if (
    /model is not supported|provider.*unavailable|connection.*unavailable|model connection/i.test(message) &&
    !/Open Models/i.test(message)
  ) {
    return `${message} Open Models to choose another model connection or connect a supported provider.`;
  }
  return message;
}

function normalizeToolCall(value: unknown): AgentToolCall {
  const payload = typeof value === "object" && value !== null ? value : {};
  const candidate = payload as { name?: unknown; arguments?: unknown };
  const rawArgs = candidate.arguments;
  return {
    name: String(candidate.name ?? "").trim(),
    arguments: typeof rawArgs === "object" && rawArgs !== null && !Array.isArray(rawArgs) ? { ...rawArgs } : {},
  };
}

function normalizeObservation(value: unknown): AgentObservation {
  const payload = typeof value === "object" && value !== null ? value : {};
  const candidate = payload as {
    tool_name?: unknown;
    result?: unknown;
    success?: unknown;
    error?: unknown;
  };
  return {
    tool_name: String(candidate.tool_name ?? "").trim(),
    result: candidate.result ?? null,
    success: Boolean(candidate.success),
    error: String(candidate.error ?? ""),
  };
}

function normalizeStep(value: unknown): AgentStep {
  const payload = typeof value === "object" && value !== null ? value : {};
  const candidate = payload as {
    thought?: unknown;
    tool_calls?: unknown;
    observations?: unknown;
    annotation?: unknown;
    tool_name?: unknown;
    status?: unknown;
    description?: unknown;
    result_type?: unknown;
    metadata?: unknown;
  };
  const toolCalls = Array.isArray(candidate.tool_calls) ? candidate.tool_calls.map(normalizeToolCall) : [];
  const observations = Array.isArray(candidate.observations) ? candidate.observations.map(normalizeObservation) : [];
  const rawAnno = typeof candidate.annotation === "object" && candidate.annotation !== null ? candidate.annotation : undefined;
  const rawMetadata =
    typeof candidate.metadata === "object" && candidate.metadata !== null && !Array.isArray(candidate.metadata)
      ? (candidate.metadata as Record<string, unknown>)
      : undefined;
  return {
    thought: String(candidate.thought ?? "").trim(),
    tool_calls: toolCalls,
    observations,
    ...(rawAnno ? { annotation: rawAnno as Record<string, unknown> } : {}),
    ...(typeof candidate.tool_name === "string" ? { tool_name: candidate.tool_name } : {}),
    ...(typeof candidate.status === "string" ? { status: candidate.status } : {}),
    ...(typeof candidate.description === "string" ? { description: candidate.description } : {}),
    ...(typeof candidate.result_type === "string" ? { result_type: candidate.result_type } : {}),
    ...(rawMetadata ? { metadata: rawMetadata } : {}),
  };
}

function parseSocketEnvelope(value: unknown): AgentSocketEnvelope | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  return value as AgentSocketEnvelope;
}

function asAnnotationRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return null;
  }
  return value as Record<string, unknown>;
}

function dedupeAnnotations(
  annotations: Record<string, unknown>[],
): Record<string, unknown>[] {
  const seen = new Set<string>();
  const deduped: Record<string, unknown>[] = [];
  for (const annotation of annotations) {
    let fingerprint = "";
    try {
      fingerprint = JSON.stringify(annotation);
    } catch {
      fingerprint = `${String(annotation.schema ?? annotation._type ?? "annotation")}:${deduped.length}`;
    }
    if (!fingerprint || seen.has(fingerprint)) {
      continue;
    }
    seen.add(fingerprint);
    deduped.push(annotation);
  }
  return deduped;
}

function collectOutputAnnotations(
  output: Record<string, unknown>,
  stepAnnotations: Record<string, unknown>[] = [],
): Record<string, unknown>[] {
  const annotations = [...stepAnnotations];

  // Only include selection_state if there's an active proposal needing user approval
  const selectionState = asAnnotationRecord(output.selection_state);
  if (selectionState) {
    const proposalSelection = typeof selectionState.proposal_selection === "object" && selectionState.proposal_selection !== null
      ? (selectionState.proposal_selection as Record<string, unknown>)
      : null;
    const proposalState = String(proposalSelection?.state || "").trim().toLowerCase();
    // Only show proposal cards when actively in "propose" state — not when scope is already locked/satisfied
    if (proposalState === "propose") {
      annotations.push(selectionState);
    }
  }

  for (const candidate of [
    output.annotation,
    output.multi_agent_run_graph,
    output.super_multi_agent_run_graph,
    output.irb,
    output.response_interaction,
    output.task_graph,
  ]) {
    const annotation = asAnnotationRecord(candidate);
    if (annotation) {
      annotations.push(annotation);
    }
  }
  return dedupeAnnotations(annotations);
}

function canonicalResponseText(output: Record<string, unknown>): string {
  return String(output.public_text ?? output.response ?? "").trim();
}

function normalizePublicStep(value: unknown): AgentStep {
  const record =
    typeof value === "object" && value !== null && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : {};
  const metadata =
    typeof record.metadata === "object" &&
    record.metadata !== null &&
    !Array.isArray(record.metadata)
      ? (record.metadata as Record<string, unknown>)
      : undefined;
  return {
    thought: "",
    tool_calls: [],
    observations: [],
    ...(typeof record.tool_name === "string" ? { tool_name: record.tool_name } : {}),
    ...(typeof record.status === "string" ? { status: record.status } : {}),
    ...(typeof record.description === "string"
      ? { description: record.description }
      : {}),
    ...(typeof record.result_type === "string"
      ? { result_type: record.result_type }
      : {}),
    ...(metadata ? { metadata } : {}),
  };
}

function normalizeEnvelopeSteps(
  output: Record<string, unknown>,
): Array<Omit<AgentStepRecord, "queryId">> {
  const rawPublicSteps = Array.isArray(output.public_steps) ? output.public_steps : [];
  if (rawPublicSteps.length > 0) {
    return rawPublicSteps.map((step, index) => ({
      id: makeId("step"),
      index: index + 1,
      step: normalizePublicStep(step),
    }));
  }
  const rawCompatSteps = Array.isArray(output.steps) ? output.steps : [];
  return rawCompatSteps.map((step, index) => ({
    id: makeId("step"),
    index: index + 1,
    step: normalizeStep(step),
  }));
}

const RUNTIME_FILE_MUTATION_TOOLS = new Set([
  "create_file",
  "create_runtime_file",
  "delete_file",
  "delete_runtime_file",
  "export_file",
  "export_model",
  "register_file",
  "save_file",
  "transfer_file",
  "update_file",
  "update_file_content",
  "update_runtime_file",
  "write_file",
]);

const RUNTIME_FILE_MUTATION_FLAGS = [
  "created",
  "updated",
  "deleted",
  "registered",
  "saved",
  "written",
];

function normalizeToolNameValue(value: unknown): string {
  return String(value ?? "").trim().toLowerCase();
}

function collectStepToolNames(step: AgentStep): string[] {
  const names = new Set<string>();
  const add = (value: unknown) => {
    const name = normalizeToolNameValue(value);
    if (name) {
      names.add(name);
    }
  };
  add(step.tool_name);
  step.tool_calls.forEach((call) => add(call.name));
  step.observations.forEach((observation) => add(observation.tool_name));
  const toolNames = step.metadata?.tool_names;
  if (Array.isArray(toolNames)) {
    toolNames.forEach(add);
  }
  return Array.from(names);
}

function stepStatusAllowsRuntimeFileRefresh(step: AgentStep): boolean {
  const status = normalizeToolNameValue(step.status);
  return !["blocked", "canceled", "cancelled", "error", "failed"].includes(status);
}

function resultLooksLikeRuntimeFileMutation(result: unknown): boolean {
  if (typeof result !== "object" || result === null || Array.isArray(result)) {
    return false;
  }
  const record = result as Record<string, unknown>;
  const hasFileIdentity =
    typeof record.file_id === "string" ||
    typeof record.location === "string" ||
    typeof record.storage_ref === "string";
  if (!hasFileIdentity) {
    return false;
  }
  return RUNTIME_FILE_MUTATION_FLAGS.some((flag) => Boolean(record[flag]));
}

function stepMutatesRuntimeFiles(step: AgentStep): boolean {
  if (!stepStatusAllowsRuntimeFileRefresh(step)) {
    return false;
  }
  const toolNames = collectStepToolNames(step);
  const hasRuntimeFileMutationTool = toolNames.some((name) => RUNTIME_FILE_MUTATION_TOOLS.has(name));
  if (hasRuntimeFileMutationTool) {
    return step.observations.length === 0 || step.observations.some((observation) => observation.success);
  }
  return step.observations.some(
    (observation) => observation.success && resultLooksLikeRuntimeFileMutation(observation.result),
  );
}

function runtimeFileMutationFingerprint(record: AgentStepRecord): string {
  return [
    record.queryId,
    record.index,
    collectStepToolNames(record.step).sort().join(","),
    normalizeToolNameValue(record.step.status),
    normalizeToolNameValue(record.step.result_type),
  ].join(":");
}

function normalizeScopeToken(value?: string | null): string {
  return String(value ?? "").trim();
}

function agentScopeKey(projectId?: string | null, sessionId?: string | null): string {
  return `${normalizeScopeToken(projectId)}::${normalizeScopeToken(sessionId)}`;
}

function socketEventMatchesActiveRequest(
  envelope: AgentSocketEnvelope,
  activeRequest: ActiveAgentRequest,
): boolean {
  const requestId = String(envelope.request_id ?? "").trim();
  return Boolean(requestId) && requestId === activeRequest.requestId;
}

function projectHistoryStorageKey(projectId: string, sessionId?: string | null): string {
  const base = `julia-agent-history-v1:${projectId}`;
  return sessionId ? `${base}:${sessionId}` : base;
}

function normalizePersistedMessage(value: unknown): AgentMessage | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return null;
  }
  const candidate = value as Partial<AgentMessage>;
  const role = String(candidate.role ?? "").trim() as AgentMessage["role"];
  if (!["user", "assistant", "system", "error"].includes(role)) {
    return null;
  }
  const text = String(candidate.text ?? "").trim();
  if (!text) {
    return null;
  }
  const createdAt = String(candidate.createdAt ?? "").trim();
  return {
    id: String(candidate.id ?? makeId(role)),
    queryId: Number.isFinite(Number(candidate.queryId)) ? Number(candidate.queryId) : 0,
    role,
    text,
    createdAt: createdAt || new Date().toISOString(),
    ...(Array.isArray(candidate.annotations) ? { annotations: candidate.annotations as Record<string, unknown>[] } : {}),
  };
}

function normalizePersistedStepRecord(value: unknown): AgentStepRecord | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return null;
  }
  const candidate = value as Partial<AgentStepRecord> & { step?: unknown };
  if (typeof candidate.step !== "object" || candidate.step === null) {
    return null;
  }
  return {
    id: String(candidate.id ?? makeId("step")),
    queryId: Number.isFinite(Number(candidate.queryId)) ? Number(candidate.queryId) : 0,
    index: Number.isFinite(Number(candidate.index)) ? Number(candidate.index) : 0,
    step: normalizeStep(candidate.step),
  };
}

export function useAgent(options: UseAgentOptions = {}): UseAgentResult {
  const { projectId, sessionId, onRuntimeFilesChanged } = options;
  const currentScopeKey = agentScopeKey(projectId, sessionId);
  const wsRef = useRef<WebSocket | null>(null);
  const latestQueryIdRef = useRef(0);
  const activeQueryIdRef = useRef(0);
  const activeRequestRef = useRef<ActiveAgentRequest | null>(null);
  const visibleScopeKeyRef = useRef(currentScopeKey);
  const runtimeFilesChangedRef = useRef(onRuntimeFilesChanged);
  const notifiedRuntimeFileChangeStepsRef = useRef<Set<string>>(new Set());
  const lastSubmittedRef = useRef<{ text: string; at: number }>({ text: "", at: 0 });
  const lastResponseQueryIdRef = useRef<number>(-1);
  const reconnectAttemptsRef = useRef(0);
  const initialLoadDoneRef = useRef(false);

  const [connectionState, setConnectionState] = useState<ConnectionState>("connecting");
  const [isReconnecting, setIsReconnecting] = useState(false);
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [steps, setSteps] = useState<AgentStepRecord[]>([]);
  const [statusText, setStatusText] = useState("Connecting to agent...");
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [budget, setBudget] = useState<AgentBudget | null>(null);
  const [activeStepCount, setActiveStepCount] = useState(0);
  const messagesRef = useRef<AgentMessage[]>([]);
  const stepsRef = useRef<AgentStepRecord[]>([]);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    stepsRef.current = steps;
  }, [steps]);

  useEffect(() => {
    runtimeFilesChangedRef.current = onRuntimeFilesChanged;
  }, [onRuntimeFilesChanged]);

  const appendMessage = useCallback((role: AgentMessage["role"], text: string, queryId: number, annotations?: Record<string, unknown>[]) => {
    const cleaned = text.trim();
    if (!cleaned) {
      return;
    }
    const createdAt = new Date().toISOString();
    setMessages((current) => {
      const previous = current[current.length - 1];
      if (
        previous &&
        previous.role === role &&
        previous.queryId === queryId &&
        previous.text === cleaned
      ) {
        return current;
      }
      return [...current, { id: makeId(role), role, text: cleaned, queryId, createdAt, ...(annotations?.length ? { annotations } : {}) }];
    });
  }, []);

  const refreshBudget = useCallback(async () => {
    try {
      const snapshot = await getAgentBudget();
      setBudget(snapshot);
      return snapshot;
    } catch {
      // Keep UI responsive even if budget endpoint is unavailable.
      return null;
    }
  }, []);

  const notifyRuntimeFilesChangedForSteps = useCallback((
    records: AgentStepRecord[],
    fallbackProjectId?: string | null,
  ) => {
    if (records.length === 0 || !runtimeFilesChangedRef.current) {
      return;
    }
    let shouldNotify = false;
    for (const record of records) {
      if (!stepMutatesRuntimeFiles(record.step)) {
        continue;
      }
      const fingerprint = runtimeFileMutationFingerprint(record);
      if (notifiedRuntimeFileChangeStepsRef.current.has(fingerprint)) {
        continue;
      }
      notifiedRuntimeFileChangeStepsRef.current.add(fingerprint);
      shouldNotify = true;
    }
    if (shouldNotify) {
      runtimeFilesChangedRef.current({ projectId: fallbackProjectId ?? null });
    }
  }, []);

  const executeTool = useCallback(
    async (toolCall: AgentToolCall) => {
      const call = normalizeToolCall(toolCall);
      if (!call.name) {
        throw new Error("Tool call is missing a name.");
      }

      const queryId = activeQueryIdRef.current || latestQueryIdRef.current || 0;
      const prefix = `Manual ${call.name}`;

      try {
        const scopedArguments =
          projectId && !Object.prototype.hasOwnProperty.call(call.arguments, "project_id")
            ? { ...call.arguments, project_id: projectId }
            : call.arguments;
        const payload = await runAgentTool(call.name, scopedArguments);
        const observation: AgentObservation = {
          tool_name: call.name,
          result: payload.result,
          success: true,
          error: "",
        };
        const stepRecord: AgentStepRecord = {
          id: makeId("manual-step"),
          queryId,
          index: stepsRef.current.filter((entry) => entry.queryId === queryId).length + 1,
          step: {
            thought: `${prefix} executed.`,
            tool_calls: [call],
            observations: [observation],
          },
        };
        setSteps((current) => {
          const index = current.filter((entry) => entry.queryId === queryId).length + 1;
          return [...current, { ...stepRecord, index }];
        });
        notifyRuntimeFilesChangedForSteps([stepRecord], projectId ?? null);
        setStatusText(`${prefix} complete.`);
        appendMessage("system", `${prefix} complete.`, queryId);
        await refreshBudget();
        return observation;
      } catch (cause) {
        const message = getErrorMessage(cause, "Unexpected agent error.");
        setSteps((current) => {
          const index = current.filter((entry) => entry.queryId === queryId).length + 1;
          return [
            ...current,
            {
              id: makeId("manual-step"),
              queryId,
              index,
              step: {
                thought: `${prefix} failed.`,
                tool_calls: [call],
                observations: [
                  {
                    tool_name: call.name,
                    result: null,
                    success: false,
                    error: message,
                  },
                ],
              },
            },
          ];
        });
        setError(message);
        setStatusText(`${prefix} failed.`);
        appendMessage("error", `${prefix} failed: ${message}`, queryId);
        await refreshBudget();
        throw cause;
      }
    },
    [appendMessage, notifyRuntimeFilesChangedForSteps, projectId, refreshBudget],
  );

  const sendQuery = useCallback(
    (text: string, context: Record<string, unknown> = {}) => {
      const cleaned = text.trim();
      if (!cleaned) {
        return;
      }

      if (isStreaming) {
        return;
      }

      const now = Date.now();
      const previous = lastSubmittedRef.current;
      if (previous.text === cleaned && now - previous.at < 600) {
        return;
      }
      lastSubmittedRef.current = { text: cleaned, at: now };

      const socket = wsRef.current;
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        setError("Agent WebSocket is not connected.");
        setStatusText("Agent offline.");
        return;
      }

      const contextSessionId =
        typeof context.session_id === "string" && context.session_id.trim()
          ? context.session_id.trim()
          : undefined;
      const queryId = latestQueryIdRef.current + 1;
      const requestId = makeId("agent-request");
      latestQueryIdRef.current = queryId;
      activeQueryIdRef.current = queryId;
      lastResponseQueryIdRef.current = -1;
      activeRequestRef.current = {
        queryId,
        requestId,
        projectId: projectId ?? null,
        requestScopeKey: agentScopeKey(projectId, contextSessionId ?? sessionId),
        viewScopeKey: currentScopeKey,
      };
      setActiveStepCount(0);
      setIsStreaming(true);
      setError(null);
      setStatusText("Sending query...");
      appendMessage("user", cleaned, queryId);

      socket.send(
        JSON.stringify({
          type: "query",
          request_id: requestId,
          text: cleaned,
          project_id: projectId ?? undefined,
          session_id: contextSessionId ?? sessionId ?? undefined,
          context,
        }),
      );
    },
    [appendMessage, currentScopeKey, isStreaming, projectId, sessionId],
  );

  const addSystemMessage = useCallback(
    (text: string) => {
      const queryId = activeQueryIdRef.current || latestQueryIdRef.current || 0;
      appendMessage("system", text, queryId);
    },
    [appendMessage],
  );

  const ingestResponseEnvelope = useCallback(
    (payload: Record<string, unknown>) => {
      const output =
        typeof payload === "object" && payload !== null ? (payload as Record<string, unknown>) : {};
      const responseText = canonicalResponseText(output);
      const queryId = latestQueryIdRef.current + 1;
      const normalizedRecords = normalizeEnvelopeSteps(output).map((record) => ({
        ...record,
        queryId,
      }));
      const stepAnnotations = normalizedRecords
        .map((record) => record.step.annotation)
        .filter((annotation): annotation is Record<string, unknown> => Boolean(annotation));
      const annotations = collectOutputAnnotations(output, stepAnnotations);

      latestQueryIdRef.current = queryId;
      activeQueryIdRef.current = queryId;
      lastResponseQueryIdRef.current = queryId;
      setError(null);
      setIsStreaming(false);
      setStatusText("Response complete.");
      setSteps((current) => [...current, ...normalizedRecords]);
      setActiveStepCount(normalizedRecords.length);
      notifyRuntimeFilesChangedForSteps(normalizedRecords, projectId ?? null);

      if (responseText) {
        appendMessage(
          "assistant",
          responseText,
          queryId,
          annotations.length > 0 ? annotations : undefined,
        );
      }

      void refreshBudget();
    },
    [appendMessage, notifyRuntimeFilesChangedForSteps, projectId, refreshBudget],
  );

  const clearConversation = useCallback(() => {
    setMessages([]);
    setSteps([]);
    setError(null);
    setIsStreaming(false);
    setActiveStepCount(0);
    setStatusText("Conversation cleared.");
    if (typeof window !== "undefined" && projectId) {
      window.localStorage.removeItem(projectHistoryStorageKey(projectId, sessionId));
    }
  }, [projectId, sessionId]);

  const resetConversation = useCallback(async () => {
    await resetAgent();
    clearConversation();
    setStatusText("Agent reset.");
    await refreshBudget();
  }, [clearConversation, refreshBudget]);

  const summary: AgentSummary = {
    totalQueries: latestQueryIdRef.current,
    totalSteps: steps.length,
    activeStepCount,
  };

  useLayoutEffect(() => {
    const previousScopeKey = visibleScopeKeyRef.current;
    visibleScopeKeyRef.current = currentScopeKey;
    if (previousScopeKey === currentScopeKey) {
      return;
    }
    const activeRequest = activeRequestRef.current;
    if (activeRequest?.requestScopeKey === currentScopeKey) {
      activeRequestRef.current = {
        ...activeRequest,
        viewScopeKey: currentScopeKey,
      };
      return;
    }
    if (
      activeRequest &&
      activeRequest.viewScopeKey !== currentScopeKey
    ) {
      activeRequestRef.current = null;
      activeQueryIdRef.current = 0;
      lastResponseQueryIdRef.current = -1;
      lastSubmittedRef.current = { text: "", at: 0 };
      setIsStreaming(false);
      setError(null);
      setActiveStepCount(0);
      setStatusText("Agent connected.");
    }
  }, [currentScopeKey]);

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
    let heartbeatTimer: ReturnType<typeof setInterval> | null = null;
    let lastPongAt = Date.now();

    const clearHeartbeat = () => {
      if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
    };

    const startHeartbeat = () => {
      clearHeartbeat();
      lastPongAt = Date.now();
      heartbeatTimer = setInterval(() => {
        const activeSocket = wsRef.current;
        if (!activeSocket || activeSocket.readyState !== WebSocket.OPEN) {
          return;
        }
        const idleMs = Date.now() - lastPongAt;
        if (idleMs > HEARTBEAT_STALE_THRESHOLD_MS) {
          setIsReconnecting(true);
          setStatusText("Agent connection stale. Reconnecting...");
          activeSocket.close(4001, "Heartbeat timeout");
          return;
        }
        try {
          activeSocket.send(JSON.stringify({ type: "ping", timestamp: Date.now() }));
        } catch {
          setIsReconnecting(true);
          setStatusText("Agent heartbeat failed. Reconnecting...");
          activeSocket.close(4001, "Heartbeat transport error");
        }
      }, HEARTBEAT_INTERVAL_MS);
    };

    const scheduleReconnect = (notice: string) => {
      if (disposed || reconnectTimeout) {
        return;
      }
      const nextAttempt = reconnectAttemptsRef.current + 1;
      if (nextAttempt > MAX_RECONNECT_ATTEMPTS) {
        setIsReconnecting(false);
        setConnectionState("disconnected");
        setStatusText("Agent disconnected. Reconnect failed.");
        setError("Agent reconnect attempts exceeded.");
        toast.error("Agent disconnected. Reconnect failed.");
        return;
      }
      reconnectAttemptsRef.current = nextAttempt;
      const delayMs = Math.min(
        RECONNECT_MAX_DELAY_MS,
        RECONNECT_BASE_DELAY_MS * 2 ** (nextAttempt - 1),
      );
      setIsReconnecting(true);
      setStatusText(`Agent disconnected. Reconnecting... (${nextAttempt}/${MAX_RECONNECT_ATTEMPTS})`);
      if (nextAttempt === 1) {
        toast.warning(notice);
      }
      reconnectTimeout = setTimeout(() => {
        reconnectTimeout = null;
        void connect();
      }, delayMs);
    };

    const connect = async () => {
      if (disposed || reconnectTimeout) {
        return;
      }
      try {
        setConnectionState("connecting");
        if (reconnectAttemptsRef.current > 0) {
          setStatusText(
            `Reconnecting to agent... (${reconnectAttemptsRef.current}/${MAX_RECONNECT_ATTEMPTS})`,
          );
        } else {
          setStatusText("Connecting to agent...");
          setError(null);
        }

        const url = await getAgentWebSocketUrl();
        if (disposed) {
          return;
        }
        socket = new WebSocket(url);
        wsRef.current = socket;

        socket.onopen = () => {
          if (disposed) {
            return;
          }
          if (reconnectAttemptsRef.current > 0) {
            toast.success("Agent reconnected.");
          }
          reconnectAttemptsRef.current = 0;
          setIsReconnecting(false);
          setConnectionState("connected");
          setStatusText("Agent connected.");
          startHeartbeat();
          void refreshBudget();
        };

        socket.onclose = (event) => {
          const activeRequest = activeRequestRef.current;
          if (wsRef.current === socket) {
            wsRef.current = null;
          }
          clearHeartbeat();
          if (disposed) {
            return;
          }
          setConnectionState("disconnected");
          setIsStreaming(false);
          if (event.code === 4400) {
            setIsReconnecting(false);
            setError(`WebSocket protocol mismatch. Expected ${API_PROTOCOL_VERSION}.`);
            setStatusText("WebSocket protocol mismatch.");
            toast.error("Agent protocol mismatch. Please refresh.");
            return;
          }
          if (activeRequest) {
            const message =
              "Forge connection closed before the response finished. Check the backend/provider state and try again.";
            activeRequestRef.current = null;
            activeQueryIdRef.current = 0;
            lastResponseQueryIdRef.current = -1;
            setError(message);
            setStatusText("Agent error.");
            appendMessage("error", message, activeRequest.queryId);
          }
          if (event.code === 1000) {
            setIsReconnecting(false);
            setStatusText("Agent disconnected.");
            return;
          }
          scheduleReconnect("Agent disconnected. Reconnecting...");
        };

        socket.onerror = () => {
          if (disposed) {
            return;
          }
          // The onclose handler will handle reconnection.
          console.warn("WebSocket connection error. Agent will attempt to reconnect.");
        };

        socket.onmessage = (event) => {
          if (disposed) {
            return;
          }

          let payload: unknown;
          try {
            payload = JSON.parse(String(event.data));
          } catch {
            return;
          }

          const envelope = parseSocketEnvelope(payload);
          if (!envelope) {
            return;
          }
          const type = String(envelope.type ?? "").trim().toLowerCase();
          lastPongAt = Date.now();

          if (type === "pong") {
            return;
          }

          if (type === "status") {
            const activeRequest = activeRequestRef.current;
            if (!activeRequest || !socketEventMatchesActiveRequest(envelope, activeRequest)) {
              return;
            }
            const text = String(envelope.text ?? "").trim();
            setStatusText(text || "Running...");
            return;
          }

          if (type === "step") {
            const activeRequest = activeRequestRef.current;
            if (!activeRequest || !socketEventMatchesActiveRequest(envelope, activeRequest)) {
              return;
            }
            const queryId = activeRequest.queryId;
            const stepPayload =
              typeof envelope.step === "object" && envelope.step !== null
                ? (envelope.step as Record<string, unknown>)
                : {};
            const step =
              Array.isArray(stepPayload.tool_calls) || Array.isArray(stepPayload.observations)
                ? normalizeStep(stepPayload)
                : normalizePublicStep(stepPayload);
            const stepRecord: AgentStepRecord = {
              id: makeId("step"),
              queryId,
              index: stepsRef.current.filter((entry) => entry.queryId === queryId).length + 1,
              step,
            };
            setSteps((current) => {
              const index = current.filter((entry) => entry.queryId === queryId).length + 1;
              return [...current, { ...stepRecord, index }];
            });
            notifyRuntimeFilesChangedForSteps([stepRecord], activeRequest.projectId);
            setActiveStepCount((current) => current + 1);
            return;
          }

          if (type === "response") {
            const activeRequest = activeRequestRef.current;
            if (!activeRequest || !socketEventMatchesActiveRequest(envelope, activeRequest)) {
              return;
            }
            const queryId = activeRequest.queryId;
            if (queryId === lastResponseQueryIdRef.current) {
              return;
            }
            lastResponseQueryIdRef.current = queryId;
            const output =
              typeof envelope.output === "object" && envelope.output !== null
                ? (envelope.output as Record<string, unknown>)
                : {};
            const responseText = canonicalResponseText(output);
            const stepAnnotations = stepsRef.current
              .filter((record) => record.queryId === queryId)
              .map((record) => record.step.annotation)
              .filter((annotation): annotation is Record<string, unknown> =>
                Boolean(annotation),
              );
            const dedupedAnnotations = collectOutputAnnotations(
              output,
              stepAnnotations,
            );
            const outputStepRecords = normalizeEnvelopeSteps(output).map((record) => ({
              ...record,
              queryId,
            }));
            notifyRuntimeFilesChangedForSteps(outputStepRecords, activeRequest.projectId);

            if (responseText) {
              appendMessage(
                "assistant",
                responseText,
                queryId,
                dedupedAnnotations.length > 0 ? dedupedAnnotations : undefined,
              );
            }
            setIsStreaming(false);
            setStatusText("Response complete.");
            activeRequestRef.current = null;
            activeQueryIdRef.current = 0;
            void refreshBudget();
            return;
          }

          if (type === "error") {
            const activeRequest = activeRequestRef.current;
            if (!activeRequest || !socketEventMatchesActiveRequest(envelope, activeRequest)) {
              return;
            }
            const queryId = activeRequest.queryId;
            const message = formatAgentErrorMessage(envelope.message);
            setError(message);
            setIsStreaming(false);
            setStatusText("Agent error.");
            activeRequestRef.current = null;
            activeQueryIdRef.current = 0;
            appendMessage("error", message, queryId);
          }
        };
      } catch (cause) {
        if (!disposed) {
          setConnectionState("disconnected");
          setIsStreaming(false);
          setError(getErrorMessage(cause, "Unexpected agent error."));
          scheduleReconnect("Unable to connect to agent. Retrying...");
        }
      }
    };

    void connect();

    return () => {
      disposed = true;
      clearHeartbeat();
      if (reconnectTimeout) {
        clearTimeout(reconnectTimeout);
        reconnectTimeout = null;
      }
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      } else if (socket) {
        socket.close();
      }
      setIsReconnecting(false);
    };
  }, [appendMessage, refreshBudget]);

  useLayoutEffect(() => {
    initialLoadDoneRef.current = false;
    if (typeof window === "undefined" || !projectId) {
      setMessages([]);
      setSteps([]);
      setError(null);
      setIsStreaming(false);
      setActiveStepCount(0);
      latestQueryIdRef.current = 0;
      activeQueryIdRef.current = 0;
      lastResponseQueryIdRef.current = -1;
      initialLoadDoneRef.current = true;
      return;
    }
    if (!sessionId) {
      setMessages([]);
      setSteps([]);
      setError(null);
      setIsStreaming(false);
      setActiveStepCount(0);
      latestQueryIdRef.current = 0;
      activeQueryIdRef.current = 0;
      lastResponseQueryIdRef.current = -1;
      initialLoadDoneRef.current = true;
      return;
    }
    try {
      const raw = window.localStorage.getItem(projectHistoryStorageKey(projectId, sessionId));
      if (!raw) {
        const activeRequest = activeRequestRef.current;
        if (activeRequest?.requestScopeKey === currentScopeKey) {
          initialLoadDoneRef.current = true;
          return;
        }
        setMessages([]);
        setSteps([]);
        setError(null);
        setIsStreaming(false);
        setActiveStepCount(0);
        latestQueryIdRef.current = 0;
        activeQueryIdRef.current = 0;
        lastResponseQueryIdRef.current = -1;
        initialLoadDoneRef.current = true;
        return;
      }
      const payload = JSON.parse(raw) as { messages?: unknown; steps?: unknown };
      const persistedMessages = Array.isArray(payload.messages)
        ? payload.messages.map(normalizePersistedMessage).filter((entry): entry is AgentMessage => entry !== null)
        : [];
      const persistedSteps = Array.isArray(payload.steps)
        ? payload.steps.map(normalizePersistedStepRecord).filter((entry): entry is AgentStepRecord => entry !== null)
        : [];
      setMessages(persistedMessages);
      setSteps(persistedSteps);
      setError(null);
      setIsStreaming(false);
      setActiveStepCount(persistedSteps.length);
      latestQueryIdRef.current = Math.max(
        0,
        ...persistedMessages.map((message) => message.queryId),
        ...persistedSteps.map((step) => step.queryId),
      );
      activeQueryIdRef.current = 0;
      lastResponseQueryIdRef.current = -1;
      if (persistedMessages.length || persistedSteps.length) {
        setStatusText("Loaded project conversation history.");
      }
    } catch {
      setMessages([]);
      setSteps([]);
      setError(null);
      setIsStreaming(false);
      setActiveStepCount(0);
      latestQueryIdRef.current = 0;
      activeQueryIdRef.current = 0;
      lastResponseQueryIdRef.current = -1;
    }
    initialLoadDoneRef.current = true;
  }, [currentScopeKey, projectId, sessionId]);

  useEffect(() => {
    if (typeof window === "undefined" || !projectId || !sessionId || !initialLoadDoneRef.current) {
      return;
    }
    if (messages.length === 0 && steps.length === 0) {
      return;
    }
    try {
      window.localStorage.setItem(
        projectHistoryStorageKey(projectId, sessionId),
        JSON.stringify({ messages, steps, savedAt: new Date().toISOString() }),
      );
    } catch {
      // Ignore storage failures to keep chat responsive.
    }
  }, [messages, projectId, sessionId, steps]);

  return {
    addSystemMessage,
    budget,
    clearConversation,
    connectionState,
    data: { messages, steps, budget },
    error,
    executeTool,
    ingestResponseEnvelope,
    isReconnecting,
    isStreaming,
    loading: connectionState !== "connected" || isStreaming,
    messages,
    refreshBudget,
    resetConversation,
    sendQuery,
    statusText,
    steps,
    summary,
  };
}
