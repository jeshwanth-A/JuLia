"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import {
  getAgentBudget,
  getAgentWebSocketUrl,
  getProjectConversation,
  request,
  resetAgent,
  runAgentTool,
  type AgentBudget,
  type ProjectConversationMessage,
} from "@/lib/api";
import {
  normalizeLetterRuntime,
  type LetterRuntime,
} from "@/components/workspace/work/letterRuntime";
import { RUNS_CHANGED_EVENT } from "@/components/workspace/WorkspaceEventContexts";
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

export interface AgentTokenUsage {
  input: number;
  output: number;
}

export interface AgentMessage {
  id: string;
  queryId: number;
  role: "user" | "assistant" | "system" | "error";
  text: string;
  createdAt: string;
  annotations?: Record<string, unknown>[];
  tokens?: AgentTokenUsage;
  /** Short plain-prose digest the model wrote for read-aloud (TTS). */
  speechText?: string;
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
  sessionId: string | null;
  requestScopeKey: string;
  /** Opened by this page to listen to a run started before it loaded. */
  attachOnly?: boolean;
  /** The server confirmed a run is going for it. */
  live?: boolean;
}

interface ScopeRuntimeState {
  runtimeId: string | null;
  letterRuntime: LetterRuntime | null;
  statusText: string;
  generatingDetail: string;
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
  /** Stop the in-flight Forge/JuLia agent turn (Esc / Abort). */
  cancelQuery: () => void;
  clearConversation: () => void;
  connectionState: ConnectionState;
  ingestResponseEnvelope: (payload: Record<string, unknown>) => void;
  letterRuntime: LetterRuntime | null;
  refreshLetterRuntime: () => Promise<void>;
  runtimeId: string | null;
  sendLetterFollowup: (text: string, context?: Record<string, unknown>) => Promise<Record<string, unknown>>;
  error: string | null;
  /** Live detail for the Generating dock line (node mid-pulse), empty when idle. */
  generatingDetail: string;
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
  truncateLastUserTurn: () => {
    text: string;
    queryId: number;
    remainingMessages: AgentMessage[];
    remainingSteps: AgentStepRecord[];
  } | null;
}

interface AgentSocketEnvelope {
  /** On a status reply to an attach: whether a run is being listened to. */
  attached?: boolean;
  type?: unknown;
  request_id?: unknown;
  text?: unknown;
  step?: unknown;
  output?: unknown;
  message?: unknown;
  hierarchy_run?: unknown;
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
    output.hierarchy_run,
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

function asNonNegativeInt(value: unknown): number {
  const n = Number(value);
  if (!Number.isFinite(n) || n < 0) {
    return 0;
  }
  return Math.round(n);
}

/** Read input/output token usage from an agent response envelope. */
export function extractOutputTokenUsage(output: Record<string, unknown>): AgentTokenUsage | null {
  const candidates: unknown[] = [
    output.tokens,
    output.usage,
    output.token_usage,
    (output.annotation as Record<string, unknown> | undefined)?.tokens,
    (output.annotation as Record<string, unknown> | undefined)?.usage,
  ];
  for (const candidate of candidates) {
    if (typeof candidate !== "object" || candidate === null || Array.isArray(candidate)) {
      continue;
    }
    const record = candidate as Record<string, unknown>;
    const input = asNonNegativeInt(
      record.input ?? record.input_tokens ?? record.prompt_tokens ?? record.prompt,
    );
    const outputTokens = asNonNegativeInt(
      record.output ?? record.output_tokens ?? record.completion_tokens ?? record.completion,
    );
    if (input > 0 || outputTokens > 0 || "input" in record || "output" in record || "prompt_tokens" in record) {
      return { input, output: outputTokens };
    }
  }
  return null;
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
  "search_replace",
]);

const RUNTIME_RUN_MUTATION_TOOLS = new Set([
  "create_run",
  "update_run",
  "start_run",
  "delete_run",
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

function stepMutatesRuntimeRuns(step: AgentStep): boolean {
  if (!stepStatusAllowsRuntimeFileRefresh(step)) {
    return false;
  }
  const toolNames = collectStepToolNames(step);
  if (!toolNames.some((name) => RUNTIME_RUN_MUTATION_TOOLS.has(name))) {
    return false;
  }
  return step.observations.length === 0 || step.observations.some((observation) => observation.success);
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

function splitScopeKey(scopeKey: string): { projectId: string | null; sessionId: string | null } {
  const [projectPart = "", sessionPart = ""] = String(scopeKey || "").split("::");
  return {
    projectId: projectPart.trim() || null,
    sessionId: sessionPart.trim() || null,
  };
}

function readSessionHistorySnapshot(
  projectId: string | null,
  sessionId: string | null,
): { messages: AgentMessage[]; steps: AgentStepRecord[] } {
  if (typeof window === "undefined" || !projectId || !sessionId) {
    return { messages: [], steps: [] };
  }
  try {
    const raw = window.localStorage.getItem(projectHistoryStorageKey(projectId, sessionId));
    if (!raw) {
      return { messages: [], steps: [] };
    }
    const payload = JSON.parse(raw) as { messages?: unknown; steps?: unknown };
    const messages = Array.isArray(payload.messages)
      ? payload.messages
          .map(normalizePersistedMessage)
          .filter((entry): entry is AgentMessage => entry !== null)
      : [];
    const steps = Array.isArray(payload.steps)
      ? payload.steps
          .map(normalizePersistedStepRecord)
          .filter((entry): entry is AgentStepRecord => entry !== null)
      : [];
    return { messages, steps };
  } catch {
    return { messages: [], steps: [] };
  }
}

function writeSessionHistorySnapshot(
  projectId: string | null,
  sessionId: string | null,
  messages: AgentMessage[],
  steps: AgentStepRecord[],
): void {
  if (typeof window === "undefined" || !projectId || !sessionId) {
    return;
  }
  try {
    window.localStorage.setItem(
      projectHistoryStorageKey(projectId, sessionId),
      JSON.stringify({
        messages,
        steps,
        savedAt: new Date().toISOString(),
      }),
    );
  } catch {
    // Quota / private mode — keep live UI working.
  }
}

function patchBackgroundSessionHistory(
  request: ActiveAgentRequest,
  mutator: (current: {
    messages: AgentMessage[];
    steps: AgentStepRecord[];
  }) => { messages: AgentMessage[]; steps: AgentStepRecord[] },
): void {
  const current = readSessionHistorySnapshot(request.projectId, request.sessionId);
  const next = mutator(current);
  writeSessionHistorySnapshot(request.projectId, request.sessionId, next.messages, next.steps);
}

function projectHistoryStorageKey(projectId: string, sessionId?: string | null): string {
  const base = `julia-agent-history-v1:${projectId}`;
  return sessionId ? `${base}:${sessionId}` : base;
}

function normalizePersistedMessage(value: unknown): AgentMessage | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return null;
  }
  const candidate = value as Partial<AgentMessage> & {
    content?: unknown;
    created_at?: unknown;
    annotations?: unknown;
    hierarchy_run?: unknown;
    multi_agent_run_graph?: unknown;
    super_multi_agent_run_graph?: unknown;
    irb?: unknown;
    response_interaction?: unknown;
    tokens?: unknown;
    usage?: unknown;
  };
  const role = String(candidate.role ?? "").trim() as AgentMessage["role"];
  if (!["user", "assistant", "system", "error"].includes(role)) {
    return null;
  }
  const text = String(candidate.text ?? candidate.content ?? "").trim();
  if (!text) {
    return null;
  }
  const createdAt = String(candidate.createdAt ?? candidate.created_at ?? "").trim();
  const tokensRaw =
    typeof candidate.tokens === "object" && candidate.tokens !== null && !Array.isArray(candidate.tokens)
      ? (candidate.tokens as unknown as Record<string, unknown>)
      : typeof candidate.usage === "object" && candidate.usage !== null && !Array.isArray(candidate.usage)
        ? (candidate.usage as unknown as Record<string, unknown>)
        : null;
  const tokens = tokensRaw
    ? {
        input: asNonNegativeInt(tokensRaw.input ?? tokensRaw.input_tokens ?? tokensRaw.prompt_tokens),
        output: asNonNegativeInt(tokensRaw.output ?? tokensRaw.output_tokens ?? tokensRaw.completion_tokens),
      }
    : null;
  const annotations: Record<string, unknown>[] = [];
  if (Array.isArray(candidate.annotations)) {
    for (const item of candidate.annotations) {
      if (typeof item === "object" && item !== null && !Array.isArray(item)) {
        annotations.push(item as Record<string, unknown>);
      }
    }
  }
  for (const key of [
    "hierarchy_run",
    "multi_agent_run_graph",
    "super_multi_agent_run_graph",
    "irb",
    "response_interaction",
  ] as const) {
    const valueForKey = candidate[key];
    if (typeof valueForKey === "object" && valueForKey !== null && !Array.isArray(valueForKey)) {
      const record = valueForKey as Record<string, unknown>;
      if (!annotations.includes(record)) {
        annotations.push(record);
      }
    }
  }
  return {
    id: String(candidate.id ?? makeId(role)),
    queryId: Number.isFinite(Number(candidate.queryId)) ? Number(candidate.queryId) : 0,
    role,
    text,
    createdAt: createdAt || new Date().toISOString(),
    ...(annotations.length ? { annotations } : {}),
    ...(tokens && (tokens.input > 0 || tokens.output > 0) ? { tokens } : {}),
    ...(typeof candidate.speechText === "string" && candidate.speechText.trim()
      ? { speechText: candidate.speechText }
      : {}),
  };
}

function conversationMessagesToAgentMessages(
  rows: ProjectConversationMessage[] | undefined,
): AgentMessage[] {
  if (!Array.isArray(rows) || rows.length === 0) {
    return [];
  }
  const out: AgentMessage[] = [];
  let queryId = 0;
  for (const row of rows) {
    const role = String(row?.role ?? "").trim();
    if (role === "user") {
      queryId += 1;
    }
    const normalized = normalizePersistedMessage({
      ...row,
      queryId: role === "assistant" || role === "user" ? queryId : 0,
      text: row?.text ?? row?.content,
      createdAt: row?.created_at,
    });
    if (normalized) {
      out.push(normalized);
    }
  }
  return out;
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
  /** Active runs keyed by project::session — survive session switches. */
  const activeRequestsByScopeRef = useRef<Map<string, ActiveAgentRequest>>(new Map());
  /** Fast lookup by websocket request_id. */
  const activeRequestsByIdRef = useRef<Map<string, ActiveAgentRequest>>(new Map());
  const visibleScopeKeyRef = useRef(currentScopeKey);
  const runtimeFilesChangedRef = useRef(onRuntimeFilesChanged);
  const notifiedRuntimeFileChangeStepsRef = useRef<Set<string>>(new Set());
  const notifiedRuntimeRunChangeStepsRef = useRef<Set<string>>(new Set());
  const lastSubmittedRef = useRef<{ text: string; at: number }>({ text: "", at: 0 });
  const lastResponseQueryIdRef = useRef<number>(-1);
  const reconnectAttemptsRef = useRef(0);
  const initialLoadDoneRef = useRef(false);

  const getActiveRequestForScope = useCallback((scopeKey: string) => {
    const request = activeRequestsByScopeRef.current.get(scopeKey) ?? null;
    // An attach probe counts as a run only once the server confirms one.
    if (request?.attachOnly && !request.live) {
      return null;
    }
    return request;
  }, []);

  const getActiveRequestById = useCallback((requestId: string) => {
    const token = String(requestId || "").trim();
    if (!token) {
      return null;
    }
    return activeRequestsByIdRef.current.get(token) ?? null;
  }, []);

  const registerActiveRequest = useCallback((request: ActiveAgentRequest) => {
    activeRequestsByScopeRef.current.set(request.requestScopeKey, request);
    activeRequestsByIdRef.current.set(request.requestId, request);
  }, []);

  const clearActiveRequest = useCallback((request: ActiveAgentRequest | null | undefined) => {
    if (!request) {
      return;
    }
    const current = activeRequestsByScopeRef.current.get(request.requestScopeKey);
    if (current?.requestId === request.requestId) {
      activeRequestsByScopeRef.current.delete(request.requestScopeKey);
    }
    activeRequestsByIdRef.current.delete(request.requestId);
  }, []);

  const clearAllActiveRequests = useCallback(() => {
    activeRequestsByScopeRef.current.clear();
    activeRequestsByIdRef.current.clear();
  }, []);

  /** Listen to a run already going on the server for this session (if any). */
  const attachToScope = useCallback(
    (scopeKey: string) => {
      const socket = wsRef.current;
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        return;
      }
      if (activeRequestsByScopeRef.current.get(scopeKey)) {
        return; // a run or a probe is already open for it
      }
      const { projectId: scopeProject, sessionId: scopeSession } = splitScopeKey(scopeKey);
      if (!scopeProject || !scopeSession) {
        return;
      }
      const queryId = latestQueryIdRef.current + 1;
      latestQueryIdRef.current = queryId;
      const request: ActiveAgentRequest = {
        queryId,
        requestId: makeId("agent-attach"),
        projectId: scopeProject,
        sessionId: scopeSession,
        requestScopeKey: scopeKey,
        attachOnly: true,
      };
      registerActiveRequest(request);
      socket.send(
        JSON.stringify({
          type: "attach",
          request_id: request.requestId,
          project_id: scopeProject,
          session_id: scopeSession,
          only_running: true,
        }),
      );
    },
    [registerActiveRequest],
  );
  const attachToScopeRef = useRef(attachToScope);
  attachToScopeRef.current = attachToScope;

  const [connectionState, setConnectionState] = useState<ConnectionState>("connecting");
  const [isReconnecting, setIsReconnecting] = useState(false);
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [steps, setSteps] = useState<AgentStepRecord[]>([]);
  const runtimeByScopeRef = useRef<Map<string, ScopeRuntimeState>>(new Map());
  const [transcriptScopeKey, setTranscriptScopeKey] = useState(currentScopeKey);
  const [statusText, setVisibleStatusText] = useState("Connecting to agent...");
  const [isStreaming, setIsStreaming] = useState(false);
  /** Live detail for the Generating dock line, e.g. which node is mid-pulse. */
  const [generatingDetail, setVisibleGeneratingDetail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [budget, setBudget] = useState<AgentBudget | null>(null);
  const [activeStepCount, setActiveStepCount] = useState(0);
  const [runtimeId, setVisibleRuntimeId] = useState<string | null>(null);
  const [letterRuntime, setVisibleLetterRuntime] = useState<LetterRuntime | null>(null);

  // Write through even for hidden sessions; React state is only the visible projection.
  const updateScopeRuntime = useCallback((scopeKey: string, patch: Partial<ScopeRuntimeState>) => {
    const next = {
      runtimeId: null,
      letterRuntime: null,
      statusText: "Agent connected.",
      generatingDetail: "",
      ...runtimeByScopeRef.current.get(scopeKey),
      ...patch,
    };
    runtimeByScopeRef.current.set(scopeKey, next);
    if (visibleScopeKeyRef.current !== scopeKey) return;
    setVisibleRuntimeId(next.runtimeId);
    setVisibleLetterRuntime(next.letterRuntime);
    setVisibleStatusText(next.statusText);
    setVisibleGeneratingDetail(next.generatingDetail);
  }, []);
  const setStatusText = useCallback((value: string) => {
    updateScopeRuntime(visibleScopeKeyRef.current, { statusText: value });
  }, [updateScopeRuntime]);
  const setGeneratingDetail = useCallback((value: string) => {
    updateScopeRuntime(visibleScopeKeyRef.current, { generatingDetail: value });
  }, [updateScopeRuntime]);
  const setRuntimeId = useCallback((value: string | null) => {
    updateScopeRuntime(visibleScopeKeyRef.current, { runtimeId: value });
  }, [updateScopeRuntime]);
  const setLetterRuntime = useCallback((value: LetterRuntime | null) => {
    updateScopeRuntime(visibleScopeKeyRef.current, { letterRuntime: value });
  }, [updateScopeRuntime]);
  const messagesRef = useRef<AgentMessage[]>([]);
  const stepsRef = useRef<AgentStepRecord[]>([]);

  // Flush the committed transcript before the scope-switch layout effects below.
  // Passive effects from the old render must not overwrite the newly loaded refs.
  useLayoutEffect(() => {
    messagesRef.current = messages;
    stepsRef.current = steps;
  }, [messages, steps]);

  useEffect(() => {
    runtimeFilesChangedRef.current = onRuntimeFilesChanged;
  }, [onRuntimeFilesChanged]);

  const appendMessage = useCallback((
    role: AgentMessage["role"],
    text: string,
    queryId: number,
    annotations?: Record<string, unknown>[],
    tokens?: AgentTokenUsage,
    speechText?: string,
  ) => {
    const cleaned = text.trim();
    if (!cleaned) {
      return;
    }
    const speech = String(speechText ?? "").trim();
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
      return [
        ...current,
        {
          id: makeId(role),
          role,
          text: cleaned,
          queryId,
          createdAt,
          ...(annotations?.length ? { annotations } : {}),
          ...(tokens && (tokens.input > 0 || tokens.output > 0) ? { tokens } : {}),
          ...(speech ? { speechText: speech } : {}),
        },
      ];
    });
  }, []);

  /** Live tree event-loop attachment while an n0 run is in progress. */
  const upsertHierarchyProgress = useCallback((scopeKey: string, queryId: number, hierarchyRun: Record<string, unknown>) => {
    const streamId = `hierarchy-stream-${queryId}`;
    const createdAt = new Date().toISOString();
    // Live "generating…" detail: name the node currently mid-pulse.
    const nodes = Array.isArray(hierarchyRun.nodes) ? hierarchyRun.nodes : [];
    const activeNode = nodes.find(
      (item) =>
        typeof item === "object" &&
        item !== null &&
        String((item as Record<string, unknown>).status ?? "") === "activating",
    ) as Record<string, unknown> | undefined;
    const heading = String(activeNode?.heading ?? "").trim();
    const label = String(activeNode?.id ?? "").trim();
    const role = String(activeNode?.role ?? "").trim();
    const liveRuntime = normalizeLetterRuntime(hierarchyRun.runtime || hierarchyRun);
    const nextRunId = String(hierarchyRun.runtime_id || hierarchyRun.run_id || "").trim();
    updateScopeRuntime(scopeKey, {
      generatingDetail: [label, role, heading && `“${heading}”`].filter(Boolean).join(" · "),
      statusText: `Hierarchy · ${String(hierarchyRun.status || "running")} · ${nodes.length} nodes`,
      ...(liveRuntime.nodes.length ? { letterRuntime: liveRuntime } : {}),
      ...(nextRunId ? { runtimeId: nextRunId } : {}),
    });
    if (scopeKey !== visibleScopeKeyRef.current) return;
    setMessages((current) => {
      const idx = current.findIndex((message) => message.id === streamId);
      const annotations = [hierarchyRun];
      if (idx >= 0) {
        const next = [...current];
        next[idx] = {
          ...next[idx],
          annotations,
          text: next[idx].text || "Hierarchy running…",
        };
        return next;
      }
      return [
        ...current,
        {
          id: streamId,
          role: "assistant" as const,
          text: "Hierarchy running…",
          queryId,
          createdAt,
          annotations,
        },
      ];
    });
  }, [updateScopeRuntime]);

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

  const notifyRuntimeRunsChangedForSteps = useCallback((
    records: AgentStepRecord[],
    fallbackProjectId?: string | null,
  ) => {
    if (typeof window === "undefined" || records.length === 0) {
      return;
    }
    let shouldNotify = false;
    for (const record of records) {
      if (!stepMutatesRuntimeRuns(record.step)) {
        continue;
      }
      const fingerprint = runtimeFileMutationFingerprint(record);
      if (notifiedRuntimeRunChangeStepsRef.current.has(fingerprint)) {
        continue;
      }
      notifiedRuntimeRunChangeStepsRef.current.add(fingerprint);
      shouldNotify = true;
    }
    if (shouldNotify) {
      window.dispatchEvent(
        new CustomEvent(RUNS_CHANGED_EVENT, {
          detail: { projectId: fallbackProjectId ?? null },
        }),
      );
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
        notifyRuntimeRunsChangedForSteps([stepRecord], projectId ?? null);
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
    [
      appendMessage,
      notifyRuntimeFilesChangedForSteps,
      notifyRuntimeRunsChangedForSteps,
      projectId,
      refreshBudget,
    ],
  );

  const sendQuery = useCallback(
    (text: string, context: Record<string, unknown> = {}) => {
      let cleaned = text.trim();
      if (!cleaned) {
        const parts = Array.isArray(context.parts) ? context.parts : [];
        if (parts.length > 0) {
          const firstPart = parts[0] as { filename?: string };
          cleaned = firstPart?.filename ? `Voice query (${firstPart.filename})` : "Voice audio query";
        } else {
          return;
        }
      }

      const contextSessionId =
        typeof context.session_id === "string" && context.session_id.trim()
          ? context.session_id.trim()
          : undefined;
      const targetSessionId = contextSessionId ?? sessionId ?? null;
      const requestScopeKey = agentScopeKey(projectId, targetSessionId);
      // Only block if THIS session already has a run — other sessions can run in parallel.
      if (getActiveRequestForScope(requestScopeKey)) {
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

      const queryId = latestQueryIdRef.current + 1;
      const requestId = makeId("agent-request");
      latestQueryIdRef.current = queryId;
      const request: ActiveAgentRequest = {
        queryId,
        requestId,
        projectId: projectId ?? null,
        sessionId: targetSessionId,
        requestScopeKey,
      };
      registerActiveRequest(request);
      updateScopeRuntime(requestScopeKey, { statusText: "Sending query...", generatingDetail: "" });
      const isVisible = requestScopeKey === visibleScopeKeyRef.current;
      if (isVisible) {
        activeQueryIdRef.current = queryId;
        lastResponseQueryIdRef.current = -1;
        setActiveStepCount(0);
        setIsStreaming(true);
        setError(null);
        setStatusText("Sending query...");
        appendMessage("user", cleaned, queryId);
      } else {
        const createdAt = new Date().toISOString();
        patchBackgroundSessionHistory(request, (current) => ({
          messages: [
            ...current.messages,
            {
              id: makeId("user"),
              role: "user",
              text: cleaned,
              queryId,
              createdAt,
            },
          ],
          steps: current.steps,
        }));
      }

      socket.send(
        JSON.stringify({
          type: "query",
          request_id: requestId,
          text: cleaned,
          project_id: projectId ?? undefined,
          session_id: targetSessionId ?? undefined,
          context,
        }),
      );
    },
    [appendMessage, getActiveRequestForScope, projectId, registerActiveRequest, sessionId],
  );

  const cancelQuery = useCallback(() => {
    const activeRequest = getActiveRequestForScope(visibleScopeKeyRef.current);
    if (!activeRequest && !isStreaming) {
      return;
    }
    const queryId = activeRequest?.queryId ?? activeQueryIdRef.current ?? latestQueryIdRef.current;
    const requestId = activeRequest?.requestId;
    const socket = wsRef.current;
    if (socket && socket.readyState === WebSocket.OPEN && requestId) {
      try {
        socket.send(
          JSON.stringify({
            type: "cancel",
            request_id: requestId,
          }),
        );
      } catch {
        // Local cancel still proceeds if the socket write fails.
      }
    }
    const streamId = queryId ? `hierarchy-stream-${queryId}` : "";
    clearActiveRequest(activeRequest);
    activeQueryIdRef.current = 0;
    lastResponseQueryIdRef.current = queryId || lastResponseQueryIdRef.current;
    setIsStreaming(false);
    setStatusText("Generation stopped.");
    setGeneratingDetail("");
    setError(null);
    if (streamId) {
      setMessages((current) => current.filter((message) => message.id !== streamId));
    }
    if (queryId) {
      appendMessage("system", "Generation stopped. You can send a new task.", queryId);
    }
  }, [appendMessage, clearActiveRequest, getActiveRequestForScope, isStreaming]);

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
      const tokens = extractOutputTokenUsage(output);
      const nextRuntimeId = typeof output.runtime_id === "string" ? output.runtime_id.trim() : "";
      if (nextRuntimeId) {
        setRuntimeId(nextRuntimeId);
      }
      const nextRuntime = normalizeLetterRuntime(output.runtime);
      if (nextRuntime.nodes.length > 0) {
        setLetterRuntime(nextRuntime);
      }

      latestQueryIdRef.current = queryId;
      activeQueryIdRef.current = queryId;
      lastResponseQueryIdRef.current = queryId;
      setError(null);
      setIsStreaming(false);
      setStatusText("Response complete.");
      setSteps((current) => [...current, ...normalizedRecords]);
      setActiveStepCount(normalizedRecords.length);
      notifyRuntimeFilesChangedForSteps(normalizedRecords, projectId ?? null);
      notifyRuntimeRunsChangedForSteps(normalizedRecords, projectId ?? null);

      if (responseText) {
        appendMessage(
          "assistant",
          responseText,
          queryId,
          annotations.length > 0 ? annotations : undefined,
          tokens ?? undefined,
          typeof output.speech_text === "string" ? output.speech_text : undefined,
        );
      }

      void refreshBudget();
    },
    [
      appendMessage,
      notifyRuntimeFilesChangedForSteps,
      notifyRuntimeRunsChangedForSteps,
      projectId,
      refreshBudget,
    ],
  );

  const sendLetterFollowup = useCallback(
    async (text: string, context: Record<string, unknown> = {}) => {
      const payload = await request<Record<string, unknown>>("/api/agent/query", {
        method: "POST",
        body: JSON.stringify({ text, context }),
      });
      ingestResponseEnvelope(payload);
      return payload;
    },
    [ingestResponseEnvelope],
  );

  const clearConversation = useCallback(() => {
    setMessages([]);
    setSteps([]);
    setError(null);
    setIsStreaming(false);
    setActiveStepCount(0);
    setRuntimeId(null);
    setLetterRuntime(null);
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

  const truncateLastUserTurn = useCallback((): {
    text: string;
    queryId: number;
    remainingMessages: AgentMessage[];
    remainingSteps: AgentStepRecord[];
  } | null => {
    const currentMessages = messagesRef.current;
    let lastUserIdx = -1;
    for (let i = currentMessages.length - 1; i >= 0; i--) {
      if (currentMessages[i].role === "user") {
        lastUserIdx = i;
        break;
      }
    }
    if (lastUserIdx === -1) {
      return null;
    }
    const lastUserMsg = currentMessages[lastUserIdx];
    const targetQueryId = lastUserMsg.queryId;
    const textToRedo = lastUserMsg.text;

    const nextMessages = currentMessages.slice(0, lastUserIdx);
    const nextSteps = stepsRef.current.filter((step) => step.queryId < targetQueryId);

    setMessages(nextMessages);
    setSteps(nextSteps);
    messagesRef.current = nextMessages;
    stepsRef.current = nextSteps;

    if (typeof window !== "undefined" && projectId && sessionId) {
      if (nextMessages.length === 0 && nextSteps.length === 0) {
        window.localStorage.removeItem(projectHistoryStorageKey(projectId, sessionId));
      } else {
        window.localStorage.setItem(
          projectHistoryStorageKey(projectId, sessionId),
          JSON.stringify({ messages: nextMessages, steps: nextSteps, savedAt: new Date().toISOString() }),
        );
      }
    }

    return {
      text: textToRedo,
      queryId: targetQueryId,
      remainingMessages: nextMessages,
      remainingSteps: nextSteps,
    };
  }, [projectId, sessionId]);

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
    // Leaving a session must NOT cancel its in-flight run — only hide it.
    // Flush visible transcript so background progress can merge into localStorage later.
    if (previousScopeKey && previousScopeKey !== "::") {
      const { projectId: prevProject, sessionId: prevSession } = splitScopeKey(previousScopeKey);
      if (prevProject && prevSession && (messagesRef.current.length || stepsRef.current.length)) {
        writeSessionHistorySnapshot(
          prevProject,
          prevSession,
          messagesRef.current,
          stepsRef.current,
        );
      }
    }
    const resumed = getActiveRequestForScope(currentScopeKey);
    if (!resumed) {
      attachToScopeRef.current(currentScopeKey);
    }
    activeQueryIdRef.current = resumed?.queryId ?? 0;
    lastResponseQueryIdRef.current = -1;
    setIsStreaming(Boolean(resumed));
    setError(null);
    setActiveStepCount(0);
    updateScopeRuntime(currentScopeKey, {
      runtimeId: null,
      letterRuntime: null,
      statusText: resumed ? "Background run still in progress…" : "Agent connected.",
      generatingDetail: "",
      ...runtimeByScopeRef.current.get(currentScopeKey),
      ...(!resumed ? { generatingDetail: "" } : {}),
    });
  }, [currentScopeKey, getActiveRequestForScope, updateScopeRuntime]);

  const refreshLetterRuntime = useCallback(async () => {
    if (!projectId || !sessionId) {
      return;
    }
    const params = new URLSearchParams({
      project_id: projectId,
      session_id: sessionId,
    });
    const scopeKey = agentScopeKey(projectId, sessionId);
    const snapshot = runtimeByScopeRef.current.get(scopeKey);
    try {
      const payload = await request<Record<string, unknown>>(`/api/agent/letter-runtime?${params.toString()}`);
      if (visibleScopeKeyRef.current !== scopeKey || (runtimeByScopeRef.current.get(scopeKey)?.letterRuntime ?? null) !== (snapshot?.letterRuntime ?? null)) return;
      const nextRuntimeId = typeof payload.runtime_id === "string" ? payload.runtime_id.trim() : "";
      const nextRuntime = normalizeLetterRuntime(payload.runtime);
      const hasNodes = nextRuntime.nodes.length > 0;
      updateScopeRuntime(scopeKey, {
        runtimeId: hasNodes ? (nextRuntimeId || null) : null,
        letterRuntime: hasNodes ? nextRuntime : null,
      });
    } catch {
      // ignore
    }
  }, [projectId, sessionId, updateScopeRuntime]);

  useEffect(() => {
    if (!projectId || !sessionId) {
      return;
    }
    let cancelled = false;
    const params = new URLSearchParams({
      project_id: projectId,
      session_id: sessionId,
    });
    const scopeKey = agentScopeKey(projectId, sessionId);
    const load = () => {
      const snapshot = runtimeByScopeRef.current.get(scopeKey);
      void request<Record<string, unknown>>(`/api/agent/letter-runtime?${params.toString()}`)
        .then((payload) => {
          if (cancelled || visibleScopeKeyRef.current !== scopeKey || (runtimeByScopeRef.current.get(scopeKey)?.letterRuntime ?? null) !== (snapshot?.letterRuntime ?? null)) {
            return;
          }
          const nextRuntimeId = typeof payload.runtime_id === "string" ? payload.runtime_id.trim() : "";
          const nextRuntime = normalizeLetterRuntime(payload.runtime);
          const hasNodes = nextRuntime.nodes.length > 0;
          updateScopeRuntime(scopeKey, {
            runtimeId: hasNodes ? (nextRuntimeId || null) : null,
            letterRuntime: hasNodes ? nextRuntime : null,
          });
        })
        .catch(() => undefined);
    };
    load();
    const timer = isStreaming ? window.setInterval(load, 1000) : undefined;
    return () => {
      cancelled = true;
      if (timer) {
        window.clearInterval(timer);
      }
    };
  }, [isStreaming, projectId, sessionId, updateScopeRuntime]);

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
          // Runs live on the server: listen again to every request that was
          // open when the socket dropped, and to a run in the visible session
          // that started before this page loaded.
          for (const request of Array.from(activeRequestsByIdRef.current.values())) {
            socket?.send(
              JSON.stringify({
                type: "attach",
                request_id: request.requestId,
                project_id: request.projectId ?? undefined,
                session_id: request.sessionId ?? undefined,
              }),
            );
          }
          attachToScopeRef.current(visibleScopeKeyRef.current);
        };

        socket.onclose = (event) => {
          const visibleRequest = getActiveRequestForScope(visibleScopeKeyRef.current);
          const hadAnyActive = activeRequestsByIdRef.current.size > 0;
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
            clearAllActiveRequests();
            return;
          }
          if (hadAnyActive && event.code !== 1000) {
            // The run keeps going on the server; onopen re-attaches.
            if (visibleRequest) {
              setStatusText("Connection lost. The run keeps going on the server; reconnecting...");
            }
            scheduleReconnect("Connection lost; the run keeps going on the server. Reconnecting...");
            return;
          }
          if (hadAnyActive) {
            const message =
              "Forge connection closed before the response finished. Check the backend/provider state and try again.";
            // Mark every in-flight session as failed in its history; surface error on the visible one.
            for (const request of Array.from(activeRequestsByIdRef.current.values())) {
              if (request.requestScopeKey === visibleScopeKeyRef.current) {
                appendMessage("error", message, request.queryId);
              } else {
                patchBackgroundSessionHistory(request, (current) => ({
                  messages: [
                    ...current.messages,
                    {
                      id: makeId("error"),
                      role: "error" as const,
                      text: message,
                      queryId: request.queryId,
                      createdAt: new Date().toISOString(),
                    },
                  ],
                  steps: current.steps,
                }));
              }
            }
            clearAllActiveRequests();
            activeQueryIdRef.current = 0;
            lastResponseQueryIdRef.current = -1;
            if (visibleRequest) {
              setError(message);
              setStatusText("Agent error.");
            }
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

          const requestId = String(envelope.request_id ?? "").trim();
          const activeRequest = getActiveRequestById(requestId);
          if (!activeRequest || !socketEventMatchesActiveRequest(envelope, activeRequest)) {
            return;
          }
          const isVisible = activeRequest.requestScopeKey === visibleScopeKeyRef.current;
          const queryId = activeRequest.queryId;

          if (type === "status" && envelope.attached === false) {
            // Nothing to listen to (finished before this page loaded, or the
            // server restarted). A request this page sent is reported lost;
            // its reply, if any, is in the session history.
            clearActiveRequest(activeRequest);
            if (!activeRequest.attachOnly) {
              const lost =
                "Lost track of this run (the server may have restarted). Reload the session to see what it finished.";
              if (isVisible) {
                appendMessage("error", lost, queryId);
                setIsStreaming(false);
                setStatusText("Agent connected.");
              }
            }
            return;
          }

          if (type === "status" && envelope.attached === true) {
            activeRequest.live = true;
          }
          if (type === "status" && envelope.attached === true && isVisible) {
            activeQueryIdRef.current = queryId;
            setIsStreaming(true);
            setError(null);
          }

          if (type === "status") {
            updateScopeRuntime(activeRequest.requestScopeKey, {
              statusText: String(envelope.text ?? "").trim() || "Running...",
            });
            return;
          }

          if (type === "hierarchy_progress") {
            const hierarchyRun =
              typeof envelope.hierarchy_run === "object" && envelope.hierarchy_run !== null
                ? (envelope.hierarchy_run as Record<string, unknown>)
                : null;
            if (!hierarchyRun) {
              return;
            }
            upsertHierarchyProgress(activeRequest.requestScopeKey, queryId, hierarchyRun);
            if (!isVisible) {
              const streamId = `hierarchy-stream-${queryId}`;
              const createdAt = new Date().toISOString();
              patchBackgroundSessionHistory(activeRequest, (current) => {
                const idx = current.messages.findIndex((message) => message.id === streamId);
                const nextMessage: AgentMessage = {
                  id: streamId,
                  role: "assistant",
                  text: "Hierarchy running…",
                  queryId,
                  createdAt,
                  annotations: [hierarchyRun],
                };
                if (idx >= 0) {
                  const messages = [...current.messages];
                  messages[idx] = {
                    ...messages[idx],
                    annotations: [hierarchyRun],
                    text: messages[idx].text || "Hierarchy running…",
                  };
                  return { messages, steps: current.steps };
                }
                return {
                  messages: [...current.messages, nextMessage],
                  steps: current.steps,
                };
              });
            }
            return;
          }

          if (type === "step") {
            const stepPayload =
              typeof envelope.step === "object" && envelope.step !== null
                ? (envelope.step as Record<string, unknown>)
                : {};
            const step =
              Array.isArray(stepPayload.tool_calls) || Array.isArray(stepPayload.observations)
                ? normalizeStep(stepPayload)
                : normalizePublicStep(stepPayload);
            if (isVisible) {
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
              notifyRuntimeRunsChangedForSteps([stepRecord], activeRequest.projectId);
              setActiveStepCount((current) => current + 1);
            } else {
              patchBackgroundSessionHistory(activeRequest, (current) => {
                const index = current.steps.filter((entry) => entry.queryId === queryId).length + 1;
                const stepRecord: AgentStepRecord = {
                  id: makeId("step"),
                  queryId,
                  index,
                  step,
                };
                notifyRuntimeFilesChangedForSteps([stepRecord], activeRequest.projectId);
                notifyRuntimeRunsChangedForSteps([stepRecord], activeRequest.projectId);
                return {
                  messages: current.messages,
                  steps: [...current.steps, stepRecord],
                };
              });
            }
            return;
          }

          if (type === "response") {
            if (isVisible && queryId === lastResponseQueryIdRef.current) {
              return;
            }
            if (isVisible) {
              lastResponseQueryIdRef.current = queryId;
            }
            const output =
              typeof envelope.output === "object" && envelope.output !== null
                ? (envelope.output as Record<string, unknown>)
                : {};
            const cancelled =
              output.cancelled === true ||
              String(output.status ?? "").trim().toLowerCase() === "cancelled" ||
              String(output.status ?? "").trim().toLowerCase() === "canceled";
            const streamId = `hierarchy-stream-${queryId}`;
            if (cancelled) {
              updateScopeRuntime(activeRequest.requestScopeKey, { statusText: "Generation stopped.", generatingDetail: "" });
              clearActiveRequest(activeRequest);
              if (isVisible) {
                setMessages((current) => current.filter((message) => message.id !== streamId));
                setIsStreaming(false);
                setStatusText("Generation stopped.");
                activeQueryIdRef.current = 0;
              } else {
                patchBackgroundSessionHistory(activeRequest, (current) => ({
                  messages: current.messages.filter((message) => message.id !== streamId),
                  steps: current.steps,
                }));
              }
              return;
            }
            const responseText = canonicalResponseText(output);
            const sourceSteps = isVisible
              ? stepsRef.current
              : readSessionHistorySnapshot(activeRequest.projectId, activeRequest.sessionId).steps;
            const stepAnnotations = sourceSteps
              .filter((record) => record.queryId === queryId)
              .map((record) => record.step.annotation)
              .filter((annotation): annotation is Record<string, unknown> =>
                Boolean(annotation),
              );
            const dedupedAnnotations = collectOutputAnnotations(
              output,
              stepAnnotations,
            );
            const tokens = extractOutputTokenUsage(output);
            const nextRuntimeId = typeof output.runtime_id === "string" ? output.runtime_id.trim() : "";
            const nextRuntime = normalizeLetterRuntime(output.runtime);
            updateScopeRuntime(activeRequest.requestScopeKey, {
              statusText: "Response complete.",
              generatingDetail: "",
              ...(nextRuntimeId ? { runtimeId: nextRuntimeId } : {}),
              ...(nextRuntime.nodes.length ? { letterRuntime: nextRuntime } : {}),
            });
            const outputStepRecords = normalizeEnvelopeSteps(output).map((record) => ({
              ...record,
              queryId,
            }));
            notifyRuntimeFilesChangedForSteps(outputStepRecords, activeRequest.projectId);
            notifyRuntimeRunsChangedForSteps(outputStepRecords, activeRequest.projectId);

            const assistantMessage: AgentMessage | null = responseText
              ? {
                  id: makeId("assistant"),
                  role: "assistant",
                  text: responseText,
                  queryId,
                  createdAt: new Date().toISOString(),
                  ...(dedupedAnnotations.length > 0 ? { annotations: dedupedAnnotations } : {}),
                  ...(tokens ? { tokens } : {}),
                  ...(typeof output.speech_text === "string" && output.speech_text.trim()
                    ? { speechText: output.speech_text }
                    : {}),
                }
              : dedupedAnnotations.length > 0
                ? {
                    id: makeId("assistant"),
                    role: "assistant",
                    text: "Hierarchy complete.",
                    queryId,
                    createdAt: new Date().toISOString(),
                    annotations: dedupedAnnotations,
                    ...(tokens ? { tokens } : {}),
                  }
                : null;

            clearActiveRequest(activeRequest);
            if (isVisible) {
              if (assistantMessage) {
                setMessages((current) => {
                  const withoutStream = current.filter((message) => message.id !== streamId);
                  return [...withoutStream, assistantMessage];
                });
              } else {
                setMessages((current) => current.filter((message) => message.id !== streamId));
              }
              setIsStreaming(false);
              setStatusText("Response complete.");
              activeQueryIdRef.current = 0;
            } else {
              patchBackgroundSessionHistory(activeRequest, (current) => {
                const withoutStream = current.messages.filter((message) => message.id !== streamId);
                return {
                  messages: assistantMessage
                    ? [...withoutStream, assistantMessage]
                    : withoutStream,
                  steps: current.steps,
                };
              });
            }
            void refreshBudget();
            return;
          }

          if (type === "error") {
            updateScopeRuntime(activeRequest.requestScopeKey, { statusText: "Agent error.", generatingDetail: "" });
            const message = formatAgentErrorMessage(envelope.message);
            clearActiveRequest(activeRequest);
            if (isVisible) {
              setError(message);
              setIsStreaming(false);
              setStatusText("Agent error.");
              activeQueryIdRef.current = 0;
              appendMessage("error", message, queryId);
            } else {
              patchBackgroundSessionHistory(activeRequest, (current) => ({
                messages: [
                  ...current.messages,
                  {
                    id: makeId("error"),
                    role: "error",
                    text: message,
                    queryId,
                    createdAt: new Date().toISOString(),
                  },
                ],
                steps: current.steps,
              }));
            }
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
  }, [
    appendMessage,
    clearActiveRequest,
    clearAllActiveRequests,
    getActiveRequestById,
    getActiveRequestForScope,
    notifyRuntimeFilesChangedForSteps,
    notifyRuntimeRunsChangedForSteps,
    refreshBudget,
    upsertHierarchyProgress,
  ]);

  useLayoutEffect(() => {
    initialLoadDoneRef.current = false;
    setTranscriptScopeKey(currentScopeKey);
    messagesRef.current = [];
    stepsRef.current = [];
    setMessages([]);
    setSteps([]);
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
    let cancelled = false;
    const applyHistory = (
      persistedMessages: AgentMessage[],
      persistedSteps: AgentStepRecord[],
      status?: string,
    ) => {
      if (cancelled || visibleScopeKeyRef.current !== currentScopeKey) {
        return;
      }
      const resumed = getActiveRequestForScope(currentScopeKey);
      messagesRef.current = persistedMessages;
      stepsRef.current = persistedSteps;
      setMessages(persistedMessages);
      setSteps(persistedSteps);
      setError(null);
      setActiveStepCount(persistedSteps.length);
      latestQueryIdRef.current = Math.max(
        0,
        ...persistedMessages.map((message) => message.queryId),
        ...persistedSteps.map((step) => step.queryId),
        resumed?.queryId ?? 0,
      );
      if (resumed) {
        activeQueryIdRef.current = resumed.queryId;
        setIsStreaming(true);
        setStatusText(runtimeByScopeRef.current.get(currentScopeKey)?.statusText || "Background run still in progress…");
      } else {
        activeQueryIdRef.current = 0;
        lastResponseQueryIdRef.current = -1;
        setIsStreaming(false);
        if (status && (persistedMessages.length || persistedSteps.length)) {
          setStatusText(status);
        }
      }
      initialLoadDoneRef.current = true;
    };

    // Restore locally before any network wait, including annotation backfills.
    const local = readSessionHistorySnapshot(projectId, sessionId);
    applyHistory(local.messages, local.steps);
    const loadFromServer = async () => {
      try {
        const response = await getProjectConversation(projectId, sessionId);
        if (cancelled || visibleScopeKeyRef.current !== currentScopeKey ||
          messagesRef.current !== local.messages || stepsRef.current !== local.steps) {
          return;
        }
        const serverMessages = conversationMessagesToAgentMessages(
          response.conversation?.messages,
        );
        applyHistory(
          serverMessages,
          [],
          serverMessages.length
            ? "Loaded conversation history from server."
            : undefined,
        );
      } catch {
        // Local history is already visible; a failed fetch must not erase new turns.
      }
    };

    try {
      const raw = window.localStorage.getItem(projectHistoryStorageKey(projectId, sessionId));
      if (!raw) {
        void loadFromServer();
        return () => {
          cancelled = true;
        };
      }
      const payload = JSON.parse(raw) as { messages?: unknown; steps?: unknown };
      const persistedMessages = Array.isArray(payload.messages)
        ? payload.messages.map(normalizePersistedMessage).filter((entry): entry is AgentMessage => entry !== null)
        : [];
      const persistedSteps = Array.isArray(payload.steps)
        ? payload.steps.map(normalizePersistedStepRecord).filter((entry): entry is AgentStepRecord => entry !== null)
        : [];
      // Prefer local history when present; if empty, rehydrate hierarchy details from server.
      if (persistedMessages.length === 0) {
        void loadFromServer();
        return () => {
          cancelled = true;
        };
      }
      // If local transcript lost hierarchy annotations, merge server annotations by message id.
      const missingHierarchy = persistedMessages.some((message) => {
        if (message.role !== "assistant") {
          return false;
        }
        return !(message.annotations || []).some((annotation) => {
          const schema = String(annotation.schema || "");
          return (
            schema === "hierarchy_run_v1" ||
            Boolean(annotation.hierarchy_mode) ||
            (Array.isArray(annotation.nodes) && Boolean(annotation.root_id))
          );
        });
      });
      if (missingHierarchy) {
        void (async () => {
          try {
            const response = await getProjectConversation(projectId, sessionId);
            if (cancelled || visibleScopeKeyRef.current !== currentScopeKey) {
              return;
            }
            const serverMessages = conversationMessagesToAgentMessages(
              response.conversation?.messages,
            );
            const byId = new Map(serverMessages.map((message) => [message.id, message]));
            // Merge into the live transcript, not the snapshot from before the fetch.
            setMessages((current) => current.map((message) => {
              const server = byId.get(message.id);
              if (!server?.annotations?.length) {
                return message;
              }
              if (message.annotations?.length) {
                return message;
              }
              return { ...message, annotations: server.annotations };
            }));
          } catch {
            // Annotation backfill is best effort; keep the live transcript.
          }
        })();
        return () => {
          cancelled = true;
        };
      }
      applyHistory(
        persistedMessages,
        persistedSteps,
        "Loaded project conversation history.",
      );
    } catch {
      void loadFromServer();
      return () => {
        cancelled = true;
      };
    }
    return () => {
      cancelled = true;
    };
  }, [currentScopeKey, getActiveRequestForScope, projectId, sessionId]);

  useEffect(() => {
    if (typeof window === "undefined" || !projectId || !sessionId ||
      transcriptScopeKey !== currentScopeKey || !initialLoadDoneRef.current) {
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
  }, [currentScopeKey, messages, projectId, sessionId, steps, transcriptScopeKey]);

  return {
    addSystemMessage,
    budget,
    cancelQuery,
    clearConversation,
    connectionState,
    data: { messages, steps, budget },
    error,
    executeTool,
    generatingDetail,
    ingestResponseEnvelope,
    letterRuntime,
    refreshLetterRuntime,
    runtimeId,
    sendLetterFollowup,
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
    truncateLastUserTurn,
  };
}
