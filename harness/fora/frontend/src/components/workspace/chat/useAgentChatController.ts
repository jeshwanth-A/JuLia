"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
  RUNTIME_FILES_CHANGED_EVENT,
  SETTINGS_CHANGED_EVENT,
  WORK_ITEMS_CHANGED_EVENT,
  type SettingsChangedDetail,
  useAgentContext,
  useWorkspaceContext,
} from "../WorkspaceEventContexts";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import type { OpenCodePartInput } from "@/hooks/useOpenCode";
import { useAgent } from "@/hooks/useAgent";
import {
  getResponseSurfaceMode,
  isIrbSurfaceEnabled,
  RESPONSE_SURFACE_MODE_CHANGED_EVENT,
} from "@/lib/responseSurfaceMode";
import { useDrawModal } from "./useDrawModal";
import { useChatKeyboardNav } from "./useChatKeyboardNav";
import {
  ACCESS_SCOPE_OPTIONS,
  AGENT_CYCLE_ORDER,
  CAPABILITY_SELECTION_OPTIONS,
  AUTO_COMPACT_PERCENT_OPTIONS,
  COMPLETE_TIMEOUT_OPTIONS,
  DEFAULT_DONT_STOP,
  DEFAULT_SELF_READ,
  DEFAULT_CREATOR_CONTEXT,
  DEFAULT_VOICE_REPLY,
  DEFAULT_STT_MODEL,
  DEFAULT_MAX_NODES,
  DEFAULT_MAX_PULSES,
  DEFAULT_MAX_TOOL_HOPS,
  MAX_NODES_OPTIONS,
  MAX_PULSES_OPTIONS,
  MAX_TOOL_HOPS_OPTIONS,
  CONTINUATION_MODE_OPTIONS,
  CONTROL_POLICY_OPTIONS,
  DEFAULT_COMPLETE_TIMEOUT_SECONDS,
  MEMORY_SCOPE_OPTIONS,
  REMOVED_SLASH_COMMANDS,
  TASKATION_MODE_OPTIONS,
  WEB_ONLY_COMMANDS,
  buildJuLiaAgentContext,
  buildJuliaToolError,
  buildJuliaToolOutput,
  buildSyntheticJuliaMessage,
  copyTextToClipboard,
  formatSessionChatMarkdown,
  looksLikeContinuationTurn,
  mapJuliaToolStatus,
  normalizeSlashCommand,
  normalizeAutoCompactPercent,
  normalizeCompleteTimeoutSeconds,
  normalizeDontStop,
  normalizeMaxNodes,
  normalizeMaxPulses,
  normalizeMaxToolHops,
  normalizeSelfRead,
  normalizeTaskationMode,
  parseSlashInput,
  parseStructuredQueryPayload,
  publishSettingsChanged,
  readAccessScope,
  readCapabilitySelection,
  readAutoCompactPercent,
  readCompleteTimeoutSeconds,
  readDontStop,
  readSelfRead,
  readCreatorContext,
  readVoiceReply,
  readSttModel,
  normalizeSttModel,
  STT_MODEL_OPTIONS,
  readUltimateAccess,
  readMaxNodes,
  readMaxPulses,
  readMaxToolHops,
  readContinuationMode,
  readControlPolicy,
  readMemoryScopeSetting,
  readModelAvailability,
  readTaskationMode,
  readWorkMode,
  readWorkspacePreferences,
  type ModelAvailability,
  resolveJuLiaModelSelection,
  toTimestampMs,
  type AccessScope,
  type AgentChatPanelProps,
  type CapabilityFlag,
  type ContinuationMode,
  type ControlPolicy,
  type DisplayRecord,
  type MemoryScope,
  type ParsedQueryPayload,
  type SavedChatMemoryEntry,
  type TaskationMode,
  type ThinkingDisplayMode,
  type WorkMode,
} from "./agentChatHelpers";
import { JULIA_RUNTIME_COPY, parseModelToken } from "@/lib/juliaRuntime";
import {
  applyIrbAction,
  request,
  compactForgeMemory,
  createSavedContextNote,
  deleteSavedContextNote,
  getNonstopRun,
  getSettings,
  listNonstopRuns,
  listSavedContextNotes,
  listWorkItems,
  pauseNonstopRun,
  recoverNonstopRun,
  resumeNonstopRun,
  retryNonstopRun,
  startNonstopRun,
  stopNonstopRun,
  updateSavedContextNote,
  updateWorkItem,
  updateSettings,
  type NonstopRunControl,
  type NonstopRunResponse,
  type NonstopRunState,
  type SavedContextNoteRecord,
  type WorkItemRecord,
} from "@/lib/api";
import {
  PROJECT_SESSION_BINDINGS_EVENT,
  bindSessionToProject,
  getLastSessionForProject,
  getProjectForSession,
  getSessionIdsForProject,
  setLastSessionForProject,
} from "@/lib/projectSessionBindings";
import type { ForgeIrbAction, ForgeIrbCanvas, ForgeIrbState } from "@/types/forgeIrb";
import { normalizeForgeIrbCanvas } from "@/types/forgeIrb";
import { getErrorMessage } from "@/lib/utils";
import { useWorkspaceState } from "../WorkspaceStateContext";
import type { Message, Part } from "@/types/opencode";
import { toast } from "@/lib/toast";
import { filterWorkItemsForProject } from "@/lib/workItemScope";
import { asSessionIrbCanvas, irbAnswerText, letterHumanContext } from "./sessionChrome";
import { normalizeLetterRuntime } from "../work/letterRuntime";
import {
  readSessionModel,
  readSessionThinking,
  readSessionVoiceReply,
  writeQueryLastUsedModel,
  writeSessionModel,
  writeSessionVoiceReply,
} from "@/components/workspace/queryBar/queryDefaults";

const SESSION_TITLE_MAX_LENGTH = 64;
const MEMORY_SCOPE_STORAGE_KEY = "forge.workspace.memoryReadScope";

export interface ChatAlert {
  key: string;
  tone: "info" | "error";
  text: string;
  action?: { label: string; busy?: boolean; onClick: () => void };
}

interface WorkspaceLoopScope {
  projectId: string | null;
  sessionId: string | null;
}

function normalizeScopeValue(value: unknown): string | null {
  const token = String(value ?? "").trim();
  return token || null;
}

function normalizeMemoryScope(value: unknown): MemoryScope {
  const token = String(value ?? "").trim().toLowerCase();
  if (token === "project" || token === "current_project") {
    return "project";
  }
  if (token === "workspace" || token === "all_projects") {
    return "workspace";
  }
  if (token === "focus" || token === "current_focus") {
    return "focus";
  }
  return "conversation";
}

function readPersistedMemoryScope(): MemoryScope {
  if (typeof window === "undefined") {
    return "conversation";
  }
  try {
    return normalizeMemoryScope(window.localStorage.getItem(MEMORY_SCOPE_STORAGE_KEY));
  } catch {
    return "conversation";
  }
}

function writePersistedMemoryScope(scope: MemoryScope): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(MEMORY_SCOPE_STORAGE_KEY, scope);
  } catch {
    // Ignore storage failures; the in-memory dropdown state still applies this turn.
  }
}

function stringArray(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const rows: string[] = [];
  const seen = new Set<string>();
  for (const item of value) {
    const token = String(item ?? "").trim();
    if (!token || seen.has(token)) {
      continue;
    }
    seen.add(token);
    rows.push(token);
  }
  return rows;
}

function recordPayload(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? { ...(value as Record<string, unknown>) }
    : {};
}

function isRawFetchFailure(message: string): boolean {
  const normalized = message.trim().toLowerCase();
  return (
    normalized === "failed to fetch" ||
    normalized === "load failed" ||
    normalized === "networkerror when attempting to fetch resource."
  );
}

/**
 * The backend's "agent isn't reachable" sentence when the agent process is not listening.
 * Older backends sent the raw "agent letter failed: <urlopen error ...>" text; both count.
 */
function isAgentConnectionFailure(message: string): boolean {
  const trimmed = message.trim();
  return (
    /^the agent isn't reachable right now/i.test(trimmed) ||
    /^agent letter failed: <urlopen error/i.test(trimmed)
  );
}

function formatWorkspaceAlertText(message: string): string {
  const trimmed = message.trim();
  if (!trimmed) {
    return "Fora needs attention before it can continue.";
  }
  if (isRawFetchFailure(trimmed)) {
    return "Fora's connection to its local API is retrying. Check that the API is running, then refresh the workspace.";
  }
  if (isAgentConnectionFailure(trimmed)) {
    return "The agent didn't answer, so the message was not sent. Start the agent, then use Redo.";
  }
  return trimmed;
}

function pickWorkspaceNonstopRun(runs: NonstopRunState[]): NonstopRunState | null {
  if (runs.length === 0) {
    return null;
  }
  const statusPriority = new Map<string, number>([
    ["active", 0],
    ["recovering", 1],
    ["blocked", 2],
    ["paused", 3],
    ["failed", 4],
    ["budget_exhausted", 5],
    ["completed", 6],
    ["stopped", 7],
  ]);
  return [...runs].sort((left, right) => {
    const leftPriority = statusPriority.get(String(left.status ?? "")) ?? 99;
    const rightPriority = statusPriority.get(String(right.status ?? "")) ?? 99;
    if (leftPriority !== rightPriority) {
      return leftPriority - rightPriority;
    }
    return String(right.updated_at || right.started_at || "").localeCompare(
      String(left.updated_at || left.started_at || ""),
    );
  })[0] ?? null;
}

function latestNonstopIterationRecord(response: NonstopRunResponse): Record<string, unknown> | null {
  const iterationRows = Array.isArray(response.iterations)
    ? response.iterations
    : response.iteration_result
      ? [response.iteration_result]
      : [];
  const latest = iterationRows.length > 0 ? iterationRows[iterationRows.length - 1] : null;
  return recordPayload(latest);
}

function latestNonstopIterationText(response: NonstopRunResponse): string {
  const latest = latestNonstopIterationRecord(response);
  return String(latest?.public_text ?? "").trim();
}

function savedContextEntryFromRecord(record: SavedContextNoteRecord): SavedChatMemoryEntry {
  return {
    id: record.id,
    messageId: String(record.assistant_message_id ?? "").trim(),
    text: record.content,
    orderIndex: Number.isFinite(Number(record.order_index)) ? Number(record.order_index) : 0,
    source: record.source ?? null,
  };
}

function displayRecordText(record: DisplayRecord): string {
  return record.parts
    .map((part) => {
      if (part.type !== "text" || !("text" in part) || typeof part.text !== "string") {
        return "";
      }
      return part.text.trim();
    })
    .filter(Boolean)
    .join("\n")
    .trim();
}

function recentSessionMessagesForMemory(records: DisplayRecord[]): Array<Record<string, unknown>> {
  return records
    .filter((record) => record.message.role === "user" || record.message.role === "assistant")
    .map((record) => ({
      id: String(record.message.id || record.id).trim(),
      role: record.message.role,
      content: displayRecordText(record),
      created_at: new Date(record.createdAtMs || Date.now()).toISOString(),
      source: record.source,
    }))
    .filter((record) => String(record.id || "").trim() && String(record.content || "").trim())
    .slice(-12);
}

function isGeneratedSessionTitle(title: string | null | undefined): boolean {
  const normalized = String(title ?? "").trim();
  if (!normalized) {
    return true;
  }
  return (
    /^new session\s*-/i.test(normalized) ||
    /^child session\s*-/i.test(normalized) ||
    /^untitled session$/i.test(normalized)
  );
}

function buildSessionTitleFromPrompt(text: string): string {
  const cleaned = text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^[!/]+\s*/, "");
  if (!cleaned) {
    return "Forge session";
  }
  const words = cleaned.split(" ").filter(Boolean);
  const short = words.slice(0, 9).join(" ");
  return short.length > SESSION_TITLE_MAX_LENGTH
    ? `${short.slice(0, SESSION_TITLE_MAX_LENGTH - 3).trimEnd()}...`
    : short;
}

function projectHistoryStorageKey(projectId: string, sessionId?: string | null): string {
  const base = `julia-agent-history-v1:${projectId}`;
  return sessionId ? `${base}:${sessionId}` : base;
}

function cloneJuliaThreadHistory(
  projectId: string,
  sourceSessionId: string,
  targetSessionId: string,
  anchorMessageId: string,
): void {
  if (typeof window === "undefined") {
    return;
  }
  const sourceRaw =
    window.localStorage.getItem(projectHistoryStorageKey(projectId, sourceSessionId)) ??
    window.localStorage.getItem(projectHistoryStorageKey(projectId));
  if (!sourceRaw) {
    return;
  }
  try {
    const payload = JSON.parse(sourceRaw) as { messages?: unknown; steps?: unknown };
    const messages = Array.isArray(payload.messages) ? payload.messages : [];
    const anchorIndex = messages.findIndex((entry) => {
      if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
        return false;
      }
      return String((entry as { id?: unknown }).id ?? "").trim() === anchorMessageId;
    });
    const retainedMessages = anchorIndex >= 0 ? messages.slice(0, anchorIndex + 1) : messages;
    const retainedQueryIds = new Set(
      retainedMessages
        .map((entry) =>
          entry && typeof entry === "object" && !Array.isArray(entry)
            ? Number((entry as { queryId?: unknown }).queryId)
            : Number.NaN,
        )
        .filter((value) => Number.isFinite(value)),
    );
    const retainedSteps = Array.isArray(payload.steps)
      ? payload.steps.filter((entry) => {
          if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
            return false;
          }
          return retainedQueryIds.has(Number((entry as { queryId?: unknown }).queryId));
        })
      : [];
    window.localStorage.setItem(
      projectHistoryStorageKey(projectId, targetSessionId),
      JSON.stringify({
        messages: retainedMessages,
        steps: retainedSteps,
        savedAt: new Date().toISOString(),
        forkedFrom: {
          sessionId: sourceSessionId,
          messageId: anchorMessageId,
        },
      }),
    );
  } catch {
    // A malformed local transcript should not block creating the new session.
  }
}

function resolveOpenCodeForkMessageId(messages: Message[], sourceSessionId: string, anchorMessageId: string): string | undefined {
  const sortedMessages = messages
    .filter((message) => message.sessionID === sourceSessionId)
    .slice()
    .sort((left, right) => {
      const leftTime = Number(left.time?.created ?? 0);
      const rightTime = Number(right.time?.created ?? 0);
      if (leftTime !== rightTime) {
        return leftTime - rightTime;
      }
      return left.id.localeCompare(right.id);
    });
  const anchorIndex = sortedMessages.findIndex((message) => message.id === anchorMessageId);
  if (anchorIndex < 0 || anchorIndex >= sortedMessages.length - 1) {
    return undefined;
  }
  return sortedMessages[anchorIndex + 1]?.id;
}



export function useAgentChatController({
  overlayMode = false,
  isContextVisible: _isContextVisible = true,
  isSidebarVisible: _isSidebarVisible = true,
  onToggleChat: _onToggleChat,
  onToggleContext: _onToggleContext,
  onToggleSidebar: _onToggleSidebar,
  projectLoading = false,
  workspaceError = null,
}: AgentChatPanelProps) {
  void _isContextVisible;
  void _isSidebarVisible;
  void _onToggleChat;
  void _onToggleContext;
  void _onToggleSidebar;
  const { registerDrawHandler } = useAgentContext();
  const { registerSubmitHandler } = useWorkspaceContext();
  const {
    state: {
      currentProjectId,
      autoScrollEnabled,
      isHydrated: workspaceReady,
    },
    setContextOpen,
    setInteractionFileRequest,
    setInteractionProgramRequest,
    setMemoryOverlayOpen,
    setResourceSubTab,
    setSessionsOverlayOpen,
    setSidebarOpen,
    setSidebarTab,
    setSettingsOverlayOpen,
    setViewsOverlayOpen,
  } = useWorkspaceState();

  const [providerDialogDismissed, setProviderDialogDismissed] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [showReasoning, setShowReasoning] = useState(true);
  const [thinkingDisplay, setThinkingDisplay] = useState<ThinkingDisplayMode>("collapsible");
  const [showToolDetails, setShowToolDetails] = useState(false);
  const [governedProgressPreference, setGovernedProgressPreference] = useState(false);
  const [showFollowUpPrompt, setShowFollowUpPrompt] = useState(true);
  const [showTokenUsage, setShowTokenUsage] = useState(true);
  const [capabilitySelection, setCapabilitySelection] = useState<CapabilityFlag[]>(["use_existing_tools", "create_tools"]);
  const [continuationMode, setContinuationMode] = useState<ContinuationMode>("reply_once");
  const [accessScope, setAccessScope] = useState<AccessScope>("project");
  const [memoryScope, setMemoryScope] = useState<MemoryScope>(() => readPersistedMemoryScope());
  const [defaultControlPolicy, setDefaultControlPolicy] = useState<ControlPolicy>("forge_chooses");
  const [taskationMode, setTaskationMode] = useState<TaskationMode>("single");
  const [completeTimeoutSeconds, setCompleteTimeoutSeconds] = useState(
    DEFAULT_COMPLETE_TIMEOUT_SECONDS,
  );
  const [autoCompactPercent, setAutoCompactPercent] = useState(80);
  const [dontStop, setDontStop] = useState(DEFAULT_DONT_STOP);
  const [selfRead, setSelfRead] = useState(DEFAULT_SELF_READ);
  const [creatorContext, setCreatorContext] = useState(DEFAULT_CREATOR_CONTEXT);
  const [voiceReply, setVoiceReply] = useState(DEFAULT_VOICE_REPLY);
  const [sttModel, setSttModel] = useState(DEFAULT_STT_MODEL);
  const [ultimateAccess, setUltimateAccess] = useState(false);
  const [maxToolHops, setMaxToolHops] = useState(DEFAULT_MAX_TOOL_HOPS);
  const [maxPulses, setMaxPulses] = useState(DEFAULT_MAX_PULSES);
  const [maxNodes, setMaxNodes] = useState(DEFAULT_MAX_NODES);
  const [workMode, setWorkMode] = useState<WorkMode>("build");
  const [modelAvailability, setModelAvailability] = useState<ModelAvailability>({
    headings: [{ heading: "Self", model: "__self__" }],
    parent: [],
    child: [],
    parent_specializations: {},
    child_specializations: {},
  });
  const [taskWorkItems, setTaskWorkItems] = useState<WorkItemRecord[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [controlPolicyOverride, setControlPolicyOverride] = useState<ControlPolicy | null>(null);
  const [activeIrb, setActiveIrb] = useState<ForgeIrbCanvas | null>(null);
  const [showIrbSurface, setShowIrbSurface] = useState(() => isIrbSurfaceEnabled());
  const [nonstopRun, setNonstopRun] = useState<NonstopRunState | null>(null);
  const [nonstopControls, setNonstopControls] = useState<NonstopRunControl[]>([]);
  const [nonstopBusyAction, setNonstopBusyAction] = useState<string | null>(null);
  const [nonstopError, setNonstopError] = useState<string | null>(null);
  const [savedChatMemoryEntries, setSavedChatMemoryEntries] = useState<SavedChatMemoryEntry[]>([]);
  const [agentRetryBusy, setAgentRetryBusy] = useState(false);

  const lastIrbRef = useRef<ForgeIrbCanvas | null>(null);
  // IRB answers go through the normal send (WebSocket, full turn context);
  // handleSubmit is declared after handleIrbAction, so reach it by ref.
  const submitQueryRef = useRef<((value: string) => Promise<void>) | null>(null);
  const activeScopeRef = useRef<{ projectId: string | null; sessionId: string | null } | null>(null);

  const {
    state: opencode,
    retryAgentConnection,
    sendCommand,
    sendShell,
    searchFiles,
    createSession,
    selectSession,
    forkSession,
    shareSession,
    unshareSession,
    abortSession,
    revertSession,
    unrevertSession,
    updateSessionTitle,
    setCurrentAgent,
    setCurrentModel,
    setCurrentVariant,
  } = useOpenCodeContext();

  const [bindingsVersion, setBindingsVersion] = useState(0);

  useEffect(() => {
    const handleBindingsChanged = () => setBindingsVersion((current) => current + 1);
    window.addEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
    return () => window.removeEventListener(PROJECT_SESSION_BINDINGS_EVENT, handleBindingsChanged);
  }, []);

  const handleRuntimeFilesChanged = useCallback((detail: { projectId?: string | null }) => {
    if (typeof window === "undefined") {
      return;
    }
    window.dispatchEvent(
      new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, {
        detail: { projectId: detail.projectId ?? currentProjectId ?? null },
      }),
    );
  }, [currentProjectId]);

  // Open the project's last session when the active one is not in this project. This used to live in the
  // sidebar's SessionsPanel, which narrow windows do not mount, so the chat showed an empty project there.
  useEffect(() => {
    if (!currentProjectId) {
      return;
    }
    const projectSessionIds = getSessionIdsForProject(currentProjectId);
    if (projectSessionIds.length === 0) {
      return;
    }
    if (opencode.session?.id && projectSessionIds.includes(opencode.session.id)) {
      return;
    }
    const preferredSessionId = getLastSessionForProject(currentProjectId) ?? projectSessionIds[0];
    if (!preferredSessionId || !opencode.sessions.some((session) => session.id === preferredSessionId)) {
      return;
    }
    void selectSession(preferredSessionId);
  }, [bindingsVersion, currentProjectId, opencode.session?.id, opencode.sessions, selectSession]);

  const activeProjectSessionId = useMemo(() => {
    const activeSessionId = String(opencode.session?.id ?? "").trim();
    if (!activeSessionId) {
      return null;
    }
    if (!currentProjectId) {
      return activeSessionId;
    }
    const projectSessionIds = new Set(getSessionIdsForProject(currentProjectId));
    return projectSessionIds.has(activeSessionId) || getProjectForSession(activeSessionId) === currentProjectId
      ? activeSessionId
      : null;
  }, [bindingsVersion, currentProjectId, opencode.session?.id]);

  const juliaAgent = useAgent({
    projectId: currentProjectId,
    sessionId: activeProjectSessionId,
    onRuntimeFilesChanged: handleRuntimeFilesChanged,
  });
  const juliaAgentRef = useRef(juliaAgent);
  const activeControlPolicy = controlPolicyOverride ?? defaultControlPolicy;
  const showGovernedProgress = governedProgressPreference;
  const visibleLoopScopeRef = useRef<WorkspaceLoopScope>({
    projectId: currentProjectId ?? null,
    sessionId: activeProjectSessionId ?? null,
  });
  visibleLoopScopeRef.current = {
    projectId: currentProjectId ?? null,
    sessionId: activeProjectSessionId ?? null,
  };

  useEffect(() => {
    juliaAgentRef.current = juliaAgent;
  }, [juliaAgent]);

  const applyNonstopResponse = useCallback((response: NonstopRunResponse, options?: { ingestIteration?: boolean }) => {
    setNonstopRun(response.run);
    setNonstopControls(Array.isArray(response.controls) ? response.controls : []);
    setNonstopError(null);
    if (options?.ingestIteration) {
      const latestIteration = latestNonstopIterationRecord(response);
      const publicText = latestNonstopIterationText(response);
      if (publicText) {
        const iterationEnvelope = latestIteration ? { ...latestIteration } : {};
        const responseText = String(iterationEnvelope.response ?? publicText).trim() || publicText;
        juliaAgentRef.current.ingestResponseEnvelope({
          ...iterationEnvelope,
          public_text: publicText,
          public_steps: Array.isArray(iterationEnvelope.public_steps) ? iterationEnvelope.public_steps : [],
          response: responseText,
          action_truth: iterationEnvelope.action_truth ?? response.run.last_action_truth ?? null,
        });
      }
    }
  }, []);

  const refreshNonstopRun = useCallback(async (signal?: AbortSignal) => {
    if (!workspaceReady || !currentProjectId || !activeProjectSessionId) {
      setNonstopRun(null);
      setNonstopControls([]);
      return;
    }
    const requestScope = {
      projectId: currentProjectId,
      sessionId: activeProjectSessionId,
    };
    try {
      const listed = await listNonstopRuns({
        projectId: requestScope.projectId,
        sessionId: requestScope.sessionId,
        limit: 20,
        signal,
      });
      if (signal?.aborted || visibleLoopScopeRef.current.projectId !== requestScope.projectId || visibleLoopScopeRef.current.sessionId !== requestScope.sessionId) {
        return;
      }
      const picked = pickWorkspaceNonstopRun(Array.isArray(listed.runs) ? listed.runs : []);
      if (!picked?.run_id) {
        setNonstopRun(null);
        setNonstopControls([]);
        return;
      }
      const detail = await getNonstopRun(picked.run_id, signal);
      if (signal?.aborted || visibleLoopScopeRef.current.projectId !== requestScope.projectId || visibleLoopScopeRef.current.sessionId !== requestScope.sessionId) {
        return;
      }
      applyNonstopResponse(detail);
    } catch (cause) {
      if (!signal?.aborted && visibleLoopScopeRef.current.projectId === requestScope.projectId && visibleLoopScopeRef.current.sessionId === requestScope.sessionId) {
        setNonstopError(getErrorMessage(cause, "Could not load Nonstop run state."));
      }
    }
  }, [activeProjectSessionId, applyNonstopResponse, currentProjectId, workspaceReady]);


  const displayRecords = useMemo<DisplayRecord[]>(() => {
    const stepsByQueryId = new Map<number, Part[]>();
    for (const record of juliaAgent.steps) {
      const parts = stepsByQueryId.get(record.queryId) || [];
      const calls = record.step.tool_calls || [];
      const obs = record.step.observations || [];
      const entryCount = Math.max(calls.length, obs.length, record.step.tool_name ? 1 : 0);
      for (let i = 0; i < entryCount; i++) {
        const call = calls[i] ?? calls[0];
        const currentObservation = obs[i];
        const toolName =
          call?.name ||
          currentObservation?.tool_name ||
          record.step.tool_name;
        if (!toolName) continue;
        const rawMetadata =
          record.step.metadata && typeof record.step.metadata === "object"
            ? record.step.metadata
            : undefined;
        const actionId =
          typeof rawMetadata?.action_id === "string" ? rawMetadata.action_id : undefined;
        const toolState = {
          status: currentObservation
            ? currentObservation.success
              ? "completed"
              : "error"
            : mapJuliaToolStatus(record.step.status ?? ""),
          input: call?.arguments || {},
          output: currentObservation
            ? currentObservation.result
            : buildJuliaToolOutput(record.step),
          error: currentObservation && !currentObservation.success
            ? currentObservation.error
            : buildJuliaToolError(record.step),
          ...(actionId ? { action_id: actionId } : {}),
          time: { start: Date.now(), end: Date.now() },
        } as Extract<Part, { type: "tool" }>["state"];
        parts.push({
          type: "tool",
          id: `${record.id}-tool-${i}`,
          callID: `${record.id}-tool-${i}`,
          sessionID: "julia-runtime",
          messageID: `julia-step-${record.queryId}`,
          tool: toolName,
          state: toolState,
          time: { start: Date.now(), end: Date.now() },
        } as Extract<Part, { type: "tool" }>);
      }
      stepsByQueryId.set(record.queryId, parts);
    }

    const consumedQueryIds = new Set<number>();
    const assistantQueryIds = new Set<number>();

    const juliaRecords = juliaAgent.messages
      .filter((entry) => entry.role !== "system")
      .map((entry) => {
        if (entry.role === "assistant") {
          assistantQueryIds.add(entry.queryId);
        }
        const extraParts = entry.role === "assistant" ? stepsByQueryId.get(entry.queryId) : undefined;
        if (extraParts && extraParts.length > 0) {
          consumedQueryIds.add(entry.queryId);
        }
        return buildSyntheticJuliaMessage(
          entry.id,
          entry.role,
          entry.text,
          toTimestampMs(entry.createdAt),
          entry.annotations,
          extraParts,
          "julia",
          entry.tokens ?? null,
          entry.speechText,
        );
      });

    for (const [queryId, parts] of Array.from(stepsByQueryId.entries())) {
      if (!assistantQueryIds.has(queryId) && !consumedQueryIds.has(queryId)) {
        juliaRecords.push(buildSyntheticJuliaMessage(
          `julia-step-placeholder-${queryId}`,
          "assistant",
          "",
          Date.now(),
          undefined,
          parts,
          "julia",
        ));
      }
    }

    const activeOpenCodeSessionId = String(activeProjectSessionId ?? "").trim();
    const includeOpenCodeRecords = !currentProjectId || Boolean(activeOpenCodeSessionId);
    const openCodeRecords: DisplayRecord[] = includeOpenCodeRecords
      ? opencode.messages
        .filter((message) => {
          if (!currentProjectId) {
            return true;
          }
          return String(message.sessionID ?? "").trim() === activeOpenCodeSessionId;
        })
        .map((message) => ({
          id: message.id,
          createdAtMs: Number(message.time?.created ?? Date.now()),
          source: "opencode",
          message,
          parts: opencode.parts.get(message.id) || [],
        }))
      : [];
    return [...juliaRecords, ...openCodeRecords].sort((left, right) => {
      if (left.createdAtMs === right.createdAtMs) {
        return left.id.localeCompare(right.id);
      }
      return left.createdAtMs - right.createdAtMs;
    });
  }, [activeProjectSessionId, currentProjectId, juliaAgent.messages, juliaAgent.steps, opencode.messages, opencode.parts]);

  useEffect(() => {
    for (let index = juliaAgent.messages.length - 1; index >= 0; index -= 1) {
      const message = juliaAgent.messages[index];
      if (message?.role !== "assistant") {
        continue;
      }
      const annotations = message.annotations;
      if (!Array.isArray(annotations)) {
        setActiveIrb(null);
        return;
      }
      let canvas: ForgeIrbCanvas | null = null;
      for (const annotation of annotations) {
        const normalizedCanvas = normalizeForgeIrbCanvas(annotation) ?? asSessionIrbCanvas(annotation);
        if (normalizedCanvas) {
          canvas = normalizedCanvas;
          break;
        }
      }
      setActiveIrb(canvas ?? null);
      return;
    }
    setActiveIrb(null);
  }, [juliaAgent.messages]);

  useEffect(() => {
    lastIrbRef.current = activeIrb;
  }, [activeIrb]);

  useEffect(() => {
    const projectToken = String(currentProjectId || "").trim();
    const sessionToken = String(activeProjectSessionId || "").trim();
    if (!projectToken || !sessionToken) {
      setSavedChatMemoryEntries([]);
      return;
    }
    const controller = new AbortController();
    void listSavedContextNotes(
      {
        projectId: currentProjectId,
        sessionId: activeProjectSessionId,
        status: "active",
      },
      controller.signal,
    )
      .then((response) => {
        if (controller.signal.aborted) {
          return;
        }
        const rows = Array.isArray(response.records) ? response.records : [];
        setSavedChatMemoryEntries(
          rows.map(savedContextEntryFromRecord),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setSavedChatMemoryEntries([]);
        }
      });
    return () => controller.abort();
  }, [activeProjectSessionId, currentProjectId, juliaAgent.messages, opencode.messages]);
  const refreshTaskWorkItems = useCallback(async (signal?: AbortSignal) => {
    if (!workspaceReady || !currentProjectId) {
      setTaskWorkItems([]);
      return;
    }
    const requestedProjectId = currentProjectId;
    try {
      const response = await listWorkItems({ limit: 200, projectId: requestedProjectId }, signal);
      if (signal?.aborted || visibleLoopScopeRef.current.projectId !== requestedProjectId) {
        return;
      }
      setTaskWorkItems(response.work_items);
      window.dispatchEvent(new CustomEvent(WORK_ITEMS_CHANGED_EVENT, { detail: { projectId: requestedProjectId } }));
    } catch {
      if (!signal?.aborted && visibleLoopScopeRef.current.projectId === requestedProjectId) {
        setTaskWorkItems([]);
      }
    }
  }, [currentProjectId, workspaceReady]);

  useEffect(() => {
    if (!workspaceReady) {
      setTaskWorkItems([]);
      return;
    }
    const controller = new AbortController();
    void refreshTaskWorkItems(controller.signal);
    return () => controller.abort();
  }, [refreshTaskWorkItems, currentProjectId, activeProjectSessionId, juliaAgent.messages, workspaceReady]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshNonstopRun(controller.signal);
    return () => controller.abort();
  }, [refreshNonstopRun]);

  const updateDefaultSessionTitle = useCallback((sessionId: string, title: string) => {
    const cleanedTitle = title.trim();
    if (!sessionId || !cleanedTitle) {
      return;
    }
    const currentTitle = opencode.sessions.find((item) => item.id === sessionId)?.title
      ?? (opencode.session?.id === sessionId ? opencode.session?.title : "");
    if (!isGeneratedSessionTitle(currentTitle)) {
      return;
    }
    void updateSessionTitle(sessionId, cleanedTitle).catch(() => {});
  }, [opencode.session?.id, opencode.session?.title, opencode.sessions, updateSessionTitle]);

  const ensureActiveProjectSession = useCallback(async (titleHint?: string): Promise<string | null> => {
    const sessionTitle = titleHint?.trim();
    if (!currentProjectId) {
      const activeSessionId = opencode.session?.id ?? null;
      if (activeSessionId && sessionTitle) {
        updateDefaultSessionTitle(activeSessionId, sessionTitle);
      }
      return activeSessionId;
    }
    if (activeProjectSessionId) {
      if (sessionTitle) {
        updateDefaultSessionTitle(activeProjectSessionId, sessionTitle);
      }
      return activeProjectSessionId;
    }
    const created = await createSession(sessionTitle);
    bindSessionToProject(currentProjectId, created.id);
    setLastSessionForProject(currentProjectId, created.id);
    return created.id;
  }, [activeProjectSessionId, createSession, currentProjectId, opencode.session?.id, updateDefaultSessionTitle]);

  const taskBoardItems = useMemo(
    () =>
      filterWorkItemsForProject(taskWorkItems, currentProjectId)
        .filter((item) => item.task?.is_task)
        .slice()
        .sort((left, right) =>
          String(right.updated_at || right.created_at).localeCompare(
            String(left.updated_at || left.created_at),
          ),
        ),
    [currentProjectId, taskWorkItems],
  );

  const selectedTask = useMemo(
    () =>
      taskBoardItems.find((item) => item.work_item_id === selectedTaskId) ??
      taskBoardItems[0] ??
      null,
    [selectedTaskId, taskBoardItems],
  );

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    if (!currentProjectId) {
      setSelectedTaskId(null);
      return;
    }
    const storageKey = `forge:selected-task:${currentProjectId}`;
    const persisted = window.sessionStorage.getItem(storageKey);
    if (persisted) {
      setSelectedTaskId(persisted);
    }
  }, [currentProjectId]);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    if (!currentProjectId) {
      return;
    }
    const storageKey = `forge:selected-task:${currentProjectId}`;
    if (selectedTask?.work_item_id) {
      window.sessionStorage.setItem(storageKey, selectedTask.work_item_id);
      return;
    }
    window.sessionStorage.removeItem(storageKey);
  }, [currentProjectId, selectedTask?.work_item_id]);

  useEffect(() => {
    if (selectedTaskId && taskBoardItems.some((item) => item.work_item_id === selectedTaskId)) {
      return;
    }
    setSelectedTaskId(taskBoardItems[0]?.work_item_id ?? null);
  }, [selectedTaskId, taskBoardItems]);

  useEffect(() => {
    const nextScope = {
      projectId: currentProjectId ?? null,
      sessionId: activeProjectSessionId ?? null,
    };
    const previousScope = activeScopeRef.current;
    activeScopeRef.current = nextScope;
    if (
      !previousScope ||
      (previousScope.projectId === nextScope.projectId && previousScope.sessionId === nextScope.sessionId)
    ) {
      return;
    }
    setSubmitError(null);
    setActiveIrb(null);
    setControlPolicyOverride(null);
    setNonstopError(null);
    setNonstopRun(null);
    setNonstopControls([]);
    lastIrbRef.current = null;

    if (nextScope.sessionId) {
      const restoredVoiceReply = readSessionVoiceReply(nextScope.sessionId);
      if (restoredVoiceReply !== null) {
        setVoiceReply(restoredVoiceReply);
      }
      const restoredModel = readSessionModel(nextScope.sessionId);
      if (restoredModel) {
        setCurrentModel(restoredModel);
      }
      const restoredThinking = readSessionThinking(nextScope.sessionId);
      if (restoredThinking) {
        setCurrentVariant(restoredThinking);
      }
    }
  }, [activeProjectSessionId, currentProjectId, setCurrentModel, setCurrentVariant]);

  const getSavedChatMemoryNotesForMessage = useCallback((messageId: string) => {
    return savedChatMemoryEntries
      .filter((entry) => entry.messageId === messageId)
      .sort((left, right) => {
        if (left.orderIndex === right.orderIndex) {
          return left.id.localeCompare(right.id);
        }
        return left.orderIndex - right.orderIndex;
      });
  }, [savedChatMemoryEntries]);

  useEffect(() => {
    const handleOpenFile = (event: Event) => {
      const detail = (event as CustomEvent<{ path?: unknown; file_id?: unknown }>).detail;
      const path = String(detail?.path ?? "").trim();
      const fileId = String(detail?.file_id ?? "").trim();
      if (!path && !fileId) {
        return;
      }
      setContextOpen(true);
      setResourceSubTab("files");
      setInteractionFileRequest({ path: path || fileId, requestId: Date.now() });
    };

    const handleRunProgram = (event: Event) => {
      const detail = (event as CustomEvent<{ path?: unknown; program_id?: unknown; file_id?: unknown }>).detail;
      const path = String(detail?.path ?? "").trim();
      const programId = String(detail?.program_id ?? detail?.file_id ?? "").trim();
      if (!path && !programId) {
        return;
      }
      setContextOpen(true);
      setResourceSubTab("programs");
      setInteractionProgramRequest({
        path: path || null,
        programId: programId || null,
        requestId: Date.now(),
      });
    };

    window.addEventListener(RIC_OPEN_FILE_EVENT, handleOpenFile as EventListener);
    window.addEventListener(RIC_RUN_PROGRAM_EVENT, handleRunProgram as EventListener);
    return () => {
      window.removeEventListener(RIC_OPEN_FILE_EVENT, handleOpenFile as EventListener);
      window.removeEventListener(RIC_RUN_PROGRAM_EVENT, handleRunProgram as EventListener);
    };
  }, [setContextOpen, setInteractionFileRequest, setInteractionProgramRequest, setResourceSubTab]);

  const hasConversation = displayRecords.length > 0;
  const isGenerating = opencode.streaming || juliaAgent.isStreaming || Boolean(nonstopBusyAction);
  const juliaError = submitError ?? juliaAgent.error;
  const activeError = juliaError ?? opencode.error;
  const modelOptions = useMemo(() => {
    const options = opencode.supportedModels.map((entry) => `${entry.providerID}/${entry.id}`);
    // Agent down with no catalog yet (cold start): still show the chosen model instead of "Select model".
    if (opencode.agentUnavailable && opencode.currentModel && !options.includes(opencode.currentModel)) {
      options.unshift(opencode.currentModel);
    }
    return options;
  }, [opencode.agentUnavailable, opencode.currentModel, opencode.supportedModels]);
  const defaultChatModel = useMemo(() => {
    if (modelOptions.includes(opencode.currentModel || "")) {
      return opencode.currentModel;
    }
    return modelOptions[0] ?? "";
  }, [modelOptions, opencode.currentModel]);
  const currentChatModel = opencode.currentModel || defaultChatModel;
  const juliaModelSelection = useMemo(
    () => resolveJuLiaModelSelection(currentChatModel || ""),
    [currentChatModel],
  );
  const thinkingOptions = useMemo(
    () =>
      Object.keys(
        (opencode.supportedModels.find((entry) => `${entry.providerID}/${entry.id}` === defaultChatModel) as
          | { variants?: Record<string, unknown> }
          | undefined)?.variants ?? {},
      ),
    [defaultChatModel, opencode.supportedModels],
  );
  const taskIrb = useMemo(() => {
    if (!selectedTask) {
      return null;
    }
    const selectedTaskIrb = selectedTask.irb ?? null;
    if (activeIrb?.work_item_id !== selectedTask.work_item_id) {
      return selectedTaskIrb;
    }
    return activeIrb ?? selectedTaskIrb;
  }, [activeIrb, selectedTask]);
  // Simple (IRB off): no IRB at all. Permissions live in Options → Permissions.
  const visibleIrb = showIrbSurface ? activeIrb : null;

  useEffect(() => {
    const refresh = () => setShowIrbSurface(isIrbSurfaceEnabled());
    refresh();
    window.addEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
    return () => window.removeEventListener(RESPONSE_SURFACE_MODE_CHANGED_EVENT, refresh);
  }, []);

  // Keep localStorage mode hydrated once for SSR/client parity readers.
  useEffect(() => {
    void getResponseSurfaceMode();
  }, []);

  const {
    showDrawModal,
    drawTarget,
    openDrawModal,
    closeDrawModal,
    drawCanvasRef,
    drawModalRef,
    drawCloseButtonRef,
    drawingRef,
    drawLastPointRef,
    drawStartPointRef,
    snapshotRef,
    clearDrawCanvas,
    attachDrawToQuery,
    saveDrawToFiles,
    drawLine,
    tabs,
    visibleTabs,
    activeTabId,
    selectTab,
    addTab,
    closeTab,
    togglePinTab,
    renameTab,
    toggleSelectTab,
    commitShape,
    handleUndo: handleDrawUndo,
    handleRedo: handleDrawRedo,
    filter,
    setFilterProject,
    setFilterFocus,
    setFilterSession,
    projects,
    focuses,
    sessions: drawSessions,
    activeTool,
    setActiveTool,
    strokeColor,
    setStrokeColor,
    strokeWidth,
    setStrokeWidth,
    history,
    historyIndex,
    setHistory,
    setHistoryIndex,
  } = useDrawModal({
    projectId: currentProjectId,
    sessionId: opencode.session?.id ?? activeProjectSessionId,
    sessions: opencode.sessions.map((session) => ({ id: session.id, title: session.title })),
  });

  const { focusedIndex, isFocusedMode, messageRefs, messagesEndRef, scrollContainerRef } = useChatKeyboardNav(
    displayRecords.map((record) => record.message),
    autoScrollEnabled,
  );

  useEffect(() => {
    return registerDrawHandler((target) => openDrawModal(target ?? "query"));
  }, [openDrawModal, registerDrawHandler]);

  const applyWorkspacePreferences = useCallback((settings: unknown) => {
    const preferences = readWorkspacePreferences(settings);
    setShowReasoning(preferences.showReasoning);
    setThinkingDisplay(preferences.thinkingDisplay);
    setShowToolDetails(preferences.showToolDetails);
    setGovernedProgressPreference(preferences.showGovernedProgress);
    setShowFollowUpPrompt(preferences.showFollowUpPrompt);
    setShowTokenUsage(preferences.showTokenUsage);
    setCapabilitySelection(readCapabilitySelection(settings));
    setContinuationMode(readContinuationMode(settings));
    setDefaultControlPolicy(readControlPolicy(settings));
    setModelAvailability(readModelAvailability(settings));
    setTaskationMode(readTaskationMode(settings));
    setCompleteTimeoutSeconds(readCompleteTimeoutSeconds(settings));
    setAutoCompactPercent(readAutoCompactPercent(settings));
    setDontStop(readDontStop(settings));
    setSelfRead(readSelfRead(settings));
    setCreatorContext(readCreatorContext(settings));
    setVoiceReply(readVoiceReply(settings));
    setSttModel(readSttModel(settings));
    setUltimateAccess(readUltimateAccess(settings));
    setMaxToolHops(readMaxToolHops(settings));
    setMaxPulses(readMaxPulses(settings));
    setMaxNodes(readMaxNodes(settings));
    setAccessScope(readAccessScope(settings));
    setWorkMode(readWorkMode(settings));
    const nextMemoryScope = readMemoryScopeSetting(settings);
    setMemoryScope(nextMemoryScope);
    writePersistedMemoryScope(nextMemoryScope);
  }, []);

  const handleCapabilitySelectionChange = useCallback(async (nextSelection: CapabilityFlag[]) => {
    const previousSelection = capabilitySelection;
    setCapabilitySelection(nextSelection);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          tools: {
            capability_selection: nextSelection,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
    } catch (cause) {
      setCapabilitySelection(previousSelection);
      toast.error(getErrorMessage(cause, "Failed to update permitted capabilities."));
    }
  }, [applyWorkspacePreferences, capabilitySelection]);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    const handleSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (detail?.settings) {
        applyWorkspacePreferences(detail.settings);
      }
    };

    void (async () => {
      try {
        const settings = await getSettings(controller.signal);
        if (!cancelled && !controller.signal.aborted) {
          applyWorkspacePreferences(settings);
        }
      } catch (cause) {
        if (!cancelled && !controller.signal.aborted) {
          console.warn("Failed to load reasoning display settings.", cause);
        }
      }
    })();

    window.addEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    return () => {
      cancelled = true;
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    };
  }, [applyWorkspacePreferences]);

  const openResourcePanel = useCallback((tab: "files" | "programs" | "models" | "tools" | "agent") => {
    setContextOpen(true);
    setResourceSubTab(tab);
  }, [setContextOpen, setResourceSubTab]);

  const openSettingsTab = useCallback(() => {
    openResourcePanel("agent");
  }, [openResourcePanel]);

  const openModelsPanel = useCallback(() => {
    openResourcePanel("models");
  }, [openResourcePanel]);

  const openFilesPanel = useCallback(() => {
    openResourcePanel("files");
  }, [openResourcePanel]);

  const openProgramsPanel = useCallback(() => {
    openResourcePanel("programs");
  }, [openResourcePanel]);

  const openToolsPanel = useCallback(() => {
    openResourcePanel("tools");
  }, [openResourcePanel]);

  const openWorkspaceSettingsOverlay = useCallback(() => {
    setSettingsOverlayOpen(true);
  }, [setSettingsOverlayOpen]);

  const openMemoryOverlay = useCallback(() => {
    setMemoryOverlayOpen(true);
  }, [setMemoryOverlayOpen]);

  const openViewsOverlay = useCallback(() => {
    setViewsOverlayOpen(true);
  }, [setViewsOverlayOpen]);

  const openSessionsOverview = useCallback(() => {
    setSessionsOverlayOpen(true);
  }, [setSessionsOverlayOpen]);

  const openProjectsPanel = () => {
    setSidebarOpen(true);
    setSidebarTab("projects");
  };

  const handleOpenNonstopResource = useCallback((target: "files" | "programs" | "tools" | "options") => {
    if (target === "files") {
      openFilesPanel();
      return;
    }
    if (target === "programs") {
      openProgramsPanel();
      return;
    }
    if (target === "tools") {
      openToolsPanel();
      return;
    }
    openSettingsTab();
  }, [openFilesPanel, openProgramsPanel, openSettingsTab, openToolsPanel]);

  const handleNonstopControl = useCallback(async (actionType: string) => {
    const runId = String(nonstopRun?.run_id ?? "").trim();
    const action = String(actionType || "").trim().toLowerCase();
    if (!runId || !action) {
      return;
    }
    setNonstopBusyAction(action);
    setNonstopError(null);
    try {
      const options = { maxIterations: 1 };
      let response: NonstopRunResponse;
      if (action === "pause") {
        response = await pauseNonstopRun(runId, options);
      } else if (action === "resume") {
        response = await resumeNonstopRun(runId, options);
      } else if (action === "stop") {
        response = await stopNonstopRun(runId, { ...options, reason: "user_stopped" });
      } else if (action === "retry") {
        response = await retryNonstopRun(runId, options);
      } else if (action === "recover") {
        response = await recoverNonstopRun(runId, options);
      } else {
        throw new Error(`Unknown Nonstop action: ${action}`);
      }
      applyNonstopResponse(response, { ingestIteration: action === "resume" || action === "retry" });
      toast.success(`Nonstop ${action.replace(/_/g, " ")} saved.`);
    } catch (cause) {
      const message = getErrorMessage(cause, "Nonstop control failed.");
      setNonstopError(message);
      toast.error(message);
    } finally {
      setNonstopBusyAction(null);
    }
  }, [applyNonstopResponse, nonstopRun?.run_id]);

  useEffect(() => {
    if (opencode.supportedModels.length > 0) {
      setProviderDialogDismissed(false);
    }
  }, [opencode.supportedModels.length]);

  const handleWorkModeChange = useCallback((mode: string) => {
    const nextMode: WorkMode = mode === "plan" ? "plan" : "build";
    const previous = workMode;
    setWorkMode(nextMode);
    if (opencode.agents.some((agent) => agent.name === nextMode)) {
      setCurrentAgent(nextMode);
    }
    void (async () => {
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              work_mode: nextMode,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setWorkMode(previous);
        toast.error(getErrorMessage(cause, "Failed to update work mode."));
      }
    })();
  }, [applyWorkspacePreferences, opencode.agents, setCurrentAgent, workMode]);

  const cycleAgent = useCallback((direction: "next" | "prev") => {
    const currentIndex = AGENT_CYCLE_ORDER.indexOf(workMode);
    const from = currentIndex === -1 ? 0 : currentIndex;
    const delta = direction === "next" ? 1 : -1;
    const next = (from + delta + AGENT_CYCLE_ORDER.length) % AGENT_CYCLE_ORDER.length;
    handleWorkModeChange(AGENT_CYCLE_ORDER[next]);
  }, [handleWorkModeChange, workMode]);

  const runtimeAgentForWorkMode = useCallback(() => {
    if (opencode.agents.some((agent) => agent.name === workMode)) {
      return workMode;
    }
    return opencode.currentAgent || "build";
  }, [opencode.agents, opencode.currentAgent, workMode]);

  const handleRedoRef = useRef<(() => Promise<void>) | null>(null);
  const abortGenerationRef = useRef<(() => boolean) | null>(null);

  const resetThreadLocalState = useCallback(() => {
    setSelectedTaskId(null);
    setSubmitError(null);
    setActiveIrb(null);
    setControlPolicyOverride(null);
    setNonstopError(null);
    lastIrbRef.current = null;
  }, []);

  const handleSlashCommand = useCallback(async (rawText: string, parsedPayload?: ParsedQueryPayload | null) => {
    const parsed = parseSlashInput(rawText);
    if (!parsed) {
      return rawText.trim().startsWith("/");
    }

    const alias = normalizeSlashCommand(parsed.command);
    const fileParts =
      parsedPayload?.parts?.filter((part): part is Extract<OpenCodePartInput, { type: "file" }> => part.type === "file") ?? [];

    if (REMOVED_SLASH_COMMANDS.has(alias)) {
      setSubmitError(`/${parsed.command} is not available in Forge web.`);
      return true;
    }

    if (alias === "stop" || alias === "abort" || alias === "cancel") {
      const stopped = abortGenerationRef.current ? abortGenerationRef.current() : false;
      if (stopped) {
        toast.info("Task stopped.");
      } else {
        toast.info("No active task running.");
      }
      return true;
    }

    if (alias === "new") {
      try {
        let sessionId: string;
        try {
          const created = await createSession();
          sessionId = created.id;
        } catch (cause) {
          toast.error(getErrorMessage(cause, "Could not start a new session."));
          return true;
        }
        if (currentProjectId && sessionId) {
          bindSessionToProject(currentProjectId, sessionId);
          setLastSessionForProject(currentProjectId, sessionId);
        }
        if (sessionId) {
          try {
            await selectSession(sessionId);
          } catch {
            // Non-blocking if select/get encounters a transient issue
          }
        }
        resetThreadLocalState();
        toast.success("New session started.");
      } catch (cause) {
        const message = getErrorMessage(cause, "Could not start a new session.");
        setSubmitError(message);
        toast.error(message);
      }
      return true;
    }
    if (alias === "undo") {
      await revertSession();
      return true;
    }
    if (alias === "redo") {
      if (handleRedoRef.current) {
        await handleRedoRef.current();
      }
      return true;
    }
    if (alias === "share") {
      await shareSession();
      return true;
    }
    if (alias === "unshare") {
      await unshareSession();
      return true;
    }
    if (alias === "compact") {
      if (!currentProjectId) {
        setSubmitError("Select a project before compacting.");
        return true;
      }
      if (!activeProjectSessionId) {
        setSubmitError("Send a message before compacting this session.");
        return true;
      }
      toast.info("Compacting this session...");
      try {
        const result = await compactForgeMemory({
          project_id: currentProjectId,
          session_id: activeProjectSessionId,
          trigger: "manual",
        });
        if (result.result.status === "noop") {
          toast.info(result.result.message ?? "No older turns were available for memory compaction.");
        } else {
          toast.success(result.result.message ?? "Compacted session memory. Recent turns stay raw.");
        }
      } catch {
        toast.error("Could not compact session memory.");
      }
      try {
        const payload = await request<Record<string, unknown>>("/api/agent/query", {
          method: "POST",
          body: JSON.stringify({
            text: "",
            persist: false,
            project_id: currentProjectId,
            session_id: activeProjectSessionId,
            context: {
              project_id: currentProjectId,
              session_id: activeProjectSessionId,
              force_compact: true,
              latest_kind: "you_may_continue",
              auto_compact_percent: autoCompactPercent,
            },
          }),
        });
        const note = String(payload.public_text || payload.response || "").trim();
        if (note) {
          toast.info(note);
        }
      } catch {
        toast.error("Could not compact the live transcript.");
      }
      return true;
    }
    const showStepsRequested =
      alias === "show-steps" ||
      (alias === "show" && parsed.args.trim().toLowerCase().startsWith("steps"));
    if (showStepsRequested) {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_tool_details: !showToolDetails,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      toast.success(!showToolDetails ? "Tool steps on." : "Tool steps off.");
      return true;
    }
    if (alias === "details") {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_tool_details: !showToolDetails,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "governed") {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_governed_progress: !governedProgressPreference,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "followup") {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_followup_prompt: !showFollowUpPrompt,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "toggle-thinking") {
      const nextShowReasoning = !showReasoning;
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_thinking: nextShowReasoning,
            ...(nextShowReasoning && thinkingDisplay === "hidden"
              ? { thinking_display: "collapsible" }
              : {}),
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "model" || alias === "connect" || alias === "models" || alias === "provider" || alias === "providers") {
      openModelsPanel();
      return true;
    }
    if (alias === "agents" || alias === "agent" || alias === "forge") {
      openSettingsTab();
      return true;
    }
    if (alias === "settings") {
      openWorkspaceSettingsOverlay();
      return true;
    }
    if (alias === "memory") {
      openMemoryOverlay();
      return true;
    }
    if (alias === "files") {
      openFilesPanel();
      return true;
    }
    if (alias === "programs") {
      openProgramsPanel();
      return true;
    }
    if (alias === "tools") {
      openToolsPanel();
      return true;
    }
    if (alias === "sessions") {
      openSessionsOverview();
      return true;
    }
    if (alias === "themes" || alias === "views") {
      openViewsOverlay();
      return true;
    }
    if (alias === "mcps" || alias === "skills" || alias === "status" || alias === "store") {
      setSubmitError("Store is removed. Use tools and files in the workspace instead.");
      return true;
    }
    if (alias === "help") {
      setSubmitError(JULIA_RUNTIME_COPY.helpText);
      return true;
    }
    if (alias === "draw") {
      openDrawModal("query");
      return true;
    }
    if (alias === "export" || alias === "copy" || alias === "copy-chat") {
      if (displayRecords.length === 0) {
        toast.info("No messages in this session to copy.");
        return true;
      }
      try {
        const markdown = formatSessionChatMarkdown(displayRecords, {
          sessionId: activeProjectSessionId ?? opencode.session?.id ?? null,
          sessionTitle: opencode.session?.title ?? null,
          productName: "Fora",
        });
        await copyTextToClipboard(markdown);
        toast.success("Chat copied — paste into ChatGPT or any AI.");
      } catch {
        toast.error("Could not copy chat to clipboard.");
      }
      return true;
    }
    if (WEB_ONLY_COMMANDS.has(alias)) {
      setSubmitError(JULIA_RUNTIME_COPY.webOnlyCommand(alias));
      return true;
    }

    await sendCommand({
      command: parsed.command,
      arguments: parsed.args,
      agent: runtimeAgentForWorkMode(),
      model: opencode.currentModel || undefined,
      parts: fileParts,
    });
    return true;
  }, [
    abortSession,
    activeProjectSessionId,
    applyWorkspacePreferences,
    createSession,
    currentProjectId,
    displayRecords,
    governedProgressPreference,
    juliaAgent,
    openDrawModal,
    openFilesPanel,
    openMemoryOverlay,
    openModelsPanel,
    openProgramsPanel,
    openSessionsOverview,
    openSettingsTab,
    openToolsPanel,
    openViewsOverlay,
    openWorkspaceSettingsOverlay,
    opencode.currentAgent,
    opencode.currentModel,
    opencode.session?.id,
    opencode.session?.title,
    opencode.streaming,
    resetThreadLocalState,
    revertSession,
    runtimeAgentForWorkMode,
    selectSession,
    sendCommand,
    shareSession,
    showFollowUpPrompt,
    showReasoning,
    showToolDetails,
    thinkingDisplay,
    unrevertSession,
    unshareSession,
  ]);

  const handleIrbAction = useCallback(async (
    canvas: ForgeIrbCanvas,
    action: ForgeIrbAction,
    state: ForgeIrbState,
    extra?: Record<string, unknown>,
  ) => {
    const actionProjectId = currentProjectId ?? null;
    try {
      setSubmitError(null);
      const sessionId = normalizeScopeValue(canvas.session_id) ?? normalizeScopeValue(activeProjectSessionId);
      if (!sessionId) {
        throw new Error("Response controls are missing a session_id.");
      }
      const actionSessionId = sessionId;

      lastIrbRef.current = canvas;

      if (juliaAgent.runtimeId && submitQueryRef.current) {
        // Letter path: send the answer like a typed message (WebSocket, the
        // session's model / surface / limits, Stop works, the turn is saved)
        // with the pick in words. handleSubmit reads the canvas + state from
        // lastIrbRef and marks the letter human_answered.
        lastIrbRef.current = { ...canvas, state };
        await submitQueryRef.current(
          irbAnswerText(canvas, state, extra && typeof extra.note === "string" ? extra.note : action.label),
        );
        return;
      }

      if (juliaAgent.runtimeId) {
        const follow = letterHumanContext({
          runtimeId: juliaAgent.runtimeId,
          canvas,
          action,
          state: state as unknown as Record<string, unknown>,
          note: extra && typeof extra.note === "string" ? extra.note : undefined,
        });
        const payload = await request<Record<string, unknown>>("/api/agent/query", {
          method: "POST",
          body: JSON.stringify({
            text: String(follow.text || "answered"),
            context: {
              project_id: currentProjectId,
              session_id: sessionId,
              ...follow,
            },
          }),
        });
        const latestScope = visibleLoopScopeRef.current;
        if (
          latestScope.projectId !== actionProjectId ||
          (actionSessionId && latestScope.sessionId !== actionSessionId)
        ) {
          return;
        }
        juliaAgent.ingestResponseEnvelope(payload);
        return;
      }

      const payload = {
        irb_id: canvas.irb_id || null,
        session_id: sessionId,
        turn_id: canvas.turn_id || null,
        work_item_id: canvas.work_item_id || null,
        project_id: currentProjectId || null,
        action_id: action.action_id || null,
        action_type: action.action_type || null,
        state: state as unknown as Record<string, unknown>,
        state_patch: action.state_patch as Record<string, unknown> | undefined,
        resource_id: action.resource_id || undefined,
        ...(extra || {}),
      };
      if (canvas.work_item_id) {
        setSelectedTaskId(canvas.work_item_id);
      }

      const response = await applyIrbAction(payload);
      const latestScope = visibleLoopScopeRef.current;
      if (
        latestScope.projectId !== actionProjectId ||
        (actionSessionId && latestScope.sessionId !== actionSessionId)
      ) {
        return;
      }
      const nextIrb = normalizeForgeIrbCanvas(response.irb);
      if (nextIrb) {
        lastIrbRef.current = nextIrb;
      }
      setActiveIrb(nextIrb);
      await refreshTaskWorkItems();

      const continuation = typeof response.continuation === "object" && response.continuation !== null
        ? response.continuation
        : null;
      const continuationPayload =
        continuation &&
        typeof continuation.payload === "object" &&
        continuation.payload !== null &&
        !Array.isArray(continuation.payload)
          ? (continuation.payload as Record<string, unknown>)
          : null;
      if (continuationPayload) {
        juliaAgent.ingestResponseEnvelope(continuationPayload);
      }
    } catch (cause) {
      setSubmitError(getErrorMessage(cause, "Response-control action failed."));
    }
  }, [activeProjectSessionId, currentProjectId, juliaAgent, refreshTaskWorkItems]);

  const buildActiveCanvasContinuationContext = useCallback((queryText: string): Record<string, unknown> => {
    const activeCanvas = lastIrbRef.current;
    if (!activeCanvas?.work_item_id || !looksLikeContinuationTurn(queryText)) {
      return {};
    }
    return {
      bind_active_work_item: true,
      work_item_id: activeCanvas.work_item_id,
      ...(activeCanvas.work_item_ref ? { work_item_ref: activeCanvas.work_item_ref } : {}),
      irb_state: activeCanvas.state,
      response_interaction_state: activeCanvas.state,
    };
  }, []);

  const handleForkThread = useCallback(async (messageId: string) => {
    const anchorMessageId = messageId.trim();
    if (!anchorMessageId) {
      return;
    }
    const record = displayRecords.find((item) => item.id === anchorMessageId);
    const sourceSessionId = activeProjectSessionId ?? opencode.session?.id ?? null;
    if (!record || !sourceSessionId) {
      setSubmitError("Open a session before starting a thread.");
      return;
    }

    try {
      setSubmitError(null);
      const anchorText = displayRecordText(record);
      const threadTitle = `Thread: ${buildSessionTitleFromPrompt(anchorText || "Message thread")}`;
      if (record.source === "opencode") {
        const forkMessageId = resolveOpenCodeForkMessageId(opencode.messages, sourceSessionId, String(record.message.id));
        const created = await forkSession(sourceSessionId, forkMessageId);
        if (currentProjectId) {
          bindSessionToProject(currentProjectId, created.id);
          setLastSessionForProject(currentProjectId, created.id);
        }
      } else {
        const created = await createSession(threadTitle);
        if (currentProjectId) {
          cloneJuliaThreadHistory(currentProjectId, sourceSessionId, created.id, anchorMessageId);
          bindSessionToProject(currentProjectId, created.id);
          setLastSessionForProject(currentProjectId, created.id);
        }
      }
      resetThreadLocalState();
      toast.success("Thread started.");
    } catch (cause) {
      setSubmitError(getErrorMessage(cause, "Failed to start a thread from that message."));
    }
  }, [
    activeProjectSessionId,
    createSession,
    currentProjectId,
    displayRecords,
    forkSession,
    opencode.messages,
    opencode.session?.id,
    resetThreadLocalState,
  ]);

  const handleTaskModelChange = useCallback(async (taskId: string, modelToken: string) => {
    const normalizedTaskId = taskId.trim();
    const normalizedModelToken = modelToken.trim();
    if (!normalizedTaskId || !normalizedModelToken) {
      return;
    }
    try {
      const existingTask = taskWorkItems.find((item) => item.work_item_id === normalizedTaskId)?.task;
      const updated = await updateWorkItem(normalizedTaskId, {
        project_id: currentProjectId,
        task: {
          ...(existingTask ?? {}),
          is_task: true,
          selected_model_token: normalizedModelToken,
        },
      });
      setTaskWorkItems((current) =>
        current.map((item) => (item.work_item_id === normalizedTaskId ? updated : item)),
      );
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to update the task model."));
    }
  }, [currentProjectId, taskWorkItems]);

  const handleSaveFollowUpMemory = useCallback(async (messageId: string, value: string) => {
    const messageToken = messageId.trim();
    const trimmed = value.trim();
    if (!messageToken || !trimmed) {
      return;
    }
    if (savedChatMemoryEntries.some((entry) => entry.messageId === messageToken && entry.text === trimmed)) {
      toast.success("Already saved under this response.");
      return;
    }
    if (!currentProjectId) {
      toast.error("Select a project before saving context.");
      return;
    }
    if (!activeProjectSessionId) {
      toast.error("Send a message before saving context for this session.");
      return;
    }
    try {
      const orderIndex = savedChatMemoryEntries.filter((entry) => entry.messageId === messageToken).length;
      const response = await createSavedContextNote({
        project_id: currentProjectId,
        session_id: activeProjectSessionId,
        assistant_message_id: messageToken,
        scope: "project",
        content: trimmed,
        order_index: orderIndex,
        source: {
          kind: "user_saved_context",
          project_id: currentProjectId,
          session_id: activeProjectSessionId,
          message_id: messageToken,
        },
      });
      setSavedChatMemoryEntries((current) => [
        ...current,
        savedContextEntryFromRecord(response.record),
      ]);
      toast.success("Saved to project context.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not save context. Try again."));
    }
  }, [activeProjectSessionId, currentProjectId, savedChatMemoryEntries]);

  const handleUpdateFollowUpMemory = useCallback(async (messageId: string, noteId: string, value: string) => {
    const messageToken = messageId.trim();
    const noteToken = noteId.trim();
    const trimmed = value.trim();
    if (!messageToken || !noteToken || !trimmed) {
      return;
    }
    try {
      const response = await updateSavedContextNote(noteToken, { content: trimmed });
      setSavedChatMemoryEntries((current) =>
        current.map((entry) => (entry.id === noteToken ? savedContextEntryFromRecord(response.record) : entry)),
      );
      toast.success("Saved context updated.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not save context. Try again."));
    }
  }, []);

  const handleClearFollowUpMemory = useCallback(async (messageId: string) => {
    const messageToken = messageId.trim();
    if (!messageToken) {
      return;
    }
    const targets = savedChatMemoryEntries.filter((entry) => entry.messageId === messageToken);
    if (targets.length === 0) {
      return;
    }
    try {
      await Promise.all(targets.map((entry) => deleteSavedContextNote(entry.id)));
      setSavedChatMemoryEntries((current) => current.filter((entry) => entry.messageId !== messageToken));
      toast.success("Saved context deleted.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not delete saved context. Try again."));
    }
  }, [savedChatMemoryEntries]);

  const handleDeleteFollowUpMemory = useCallback(async (messageId: string, noteId: string) => {
    const messageToken = messageId.trim();
    const noteToken = noteId.trim();
    if (!messageToken || !noteToken) {
      return;
    }
    const target = savedChatMemoryEntries.find((entry) => entry.messageId === messageToken && entry.id === noteToken);
    if (!target) {
      return;
    }
    try {
      await deleteSavedContextNote(target.id);
      setSavedChatMemoryEntries((current) => current.filter((entry) => entry.id !== target.id));
      toast.success("Saved context deleted.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Could not delete saved context. Try again."));
    }
  }, [savedChatMemoryEntries]);

  const handleSubmit = useCallback(
    async (
      value: string,
      options?: {
        followUpMessageId?: string | null;
        overrideDisplayRecords?: DisplayRecord[];
      },
    ) => {
      const parsedPayload = parseStructuredQueryPayload(value);
      const structuredText = parsedPayload?.text?.trim() ?? "";
      const rawText = value.trim();
      const text = parsedPayload ? structuredText : rawText;
      const parsedRaw = parsedPayload as Record<string, unknown> | null;
      const voiceModel = typeof parsedRaw?.voice_model === "string" ? parsedRaw.voice_model.trim() : "";
      const voiceThinking = typeof parsedRaw?.voice_thinking === "string" ? parsedRaw.voice_thinking.trim() : "";
      const targetMode = typeof parsedRaw?.target_mode === "string" ? parsedRaw.target_mode.trim() : "";
      const fixedSessionTitle = typeof parsedRaw?.fixed_session_title === "string" && parsedRaw.fixed_session_title.trim()
        ? parsedRaw.fixed_session_title.trim()
        : "Voice Assistant";

      const effectiveModelToken = voiceModel || currentChatModel || opencode.currentModel || "";
      const effectiveThinking = voiceThinking || opencode.currentVariant || "";
      const effectiveModelSelection = resolveJuLiaModelSelection(effectiveModelToken);
      const outboundParts =
        parsedPayload && Array.isArray(parsedPayload.parts) && parsedPayload.parts.length > 0
          ? parsedPayload.parts
          : [{ type: "text" as const, text }];
      if (!text && outboundParts.length === 0) return;

      setSubmitError(null);

      try {
        if (text.startsWith("/")) {
          const handled = await handleSlashCommand(text, parsedPayload);
          if (handled) {
            return;
          }
        }

        if (opencode.streaming) {
          void abortSession();
        }

        if (text.startsWith("!")) {
          if (!opencode.connected) {
            setSubmitError(JULIA_RUNTIME_COPY.shellOffline);
            return;
          }
          const model = parseModelToken(opencode.currentModel);
          const agent = runtimeAgentForWorkMode();
          const command = text.slice(1).trim();
          if (!command) return;
          await sendShell({
            command,
            agent,
            model,
          });
          return;
        }

        if (juliaAgent.connectionState !== "connected") {
          setSubmitError("Fora isn't connected to its local API. Check that the API is running, then refresh the workspace.");
          return;
        }

        if (!effectiveModelSelection) {
          setSubmitError(JULIA_RUNTIME_COPY.chatModelRequired);
          return;
        }

        if (!effectiveModelSelection.supported) {
          setSubmitError(effectiveModelSelection.warning ?? JULIA_RUNTIME_COPY.chatModelRequired);
          return;
        }

        setActiveIrb(null);
        const followUpMessageId = String(options?.followUpMessageId ?? "").trim();
        const submitProjectId = currentProjectId ?? null;
        const submitSessionId = activeProjectSessionId ?? null;
        const followUpMemoryNotes = followUpMessageId
          ? getSavedChatMemoryNotesForMessage(followUpMessageId).map((entry) => entry.text)
          : [];
        const taskSessionOverrides = {
          selected_model_token: effectiveModelToken,
          ...(effectiveThinking ? { thinking: effectiveThinking, variant: effectiveThinking } : {}),
          taskation_mode: taskationMode,
          complete_timeout_seconds: completeTimeoutSeconds,
          auto_compact_percent: autoCompactPercent,
          dont_stop: dontStop || ultimateAccess,
          self_read: selfRead,
          creator_context: creatorContext,
          ultimate_access: ultimateAccess,
          max_tool_hops: maxToolHops,
          max_pulses: maxPulses,
          max_nodes: maxNodes,
          model_availability: modelAvailability,
          ...(followUpMemoryNotes.length > 0
            ? {
                chat_memory_notes: followUpMemoryNotes,
              }
            : {}),
        };
        const chatMemoryContext =
          followUpMessageId
            ? {
                session_overrides: {
                  ...(followUpMessageId
                    ? {
                        follow_up_anchor: {
                          message_id: followUpMessageId,
                        },
                      }
                    : {}),
                },
              }
            : {};

        let ensuredSessionId: string | null = null;
        if (targetMode === "fixed_session") {
          const existingSession = opencode.sessions.find(
            (s) => s.title.trim().toLowerCase() === fixedSessionTitle.toLowerCase(),
          );
          if (existingSession) {
            ensuredSessionId = existingSession.id;
            if (activeProjectSessionId !== existingSession.id) {
              void selectSession(existingSession.id);
            }
          } else {
            const created = await createSession(fixedSessionTitle);
            ensuredSessionId = created.id;
            if (currentProjectId) {
              bindSessionToProject(currentProjectId, created.id);
              setLastSessionForProject(currentProjectId, created.id);
            }
          }
        } else {
          ensuredSessionId = await ensureActiveProjectSession(buildSessionTitleFromPrompt(text));
        }

        const latestScope = visibleLoopScopeRef.current;
        if (targetMode !== "fixed_session") {
          if (latestScope.projectId !== submitProjectId) {
            return;
          }
          if (submitSessionId && latestScope.sessionId !== submitSessionId) {
            return;
          }
          if (!submitSessionId && latestScope.sessionId && latestScope.sessionId !== ensuredSessionId) {
            return;
          }
        }
        const waitingCanvas = lastIrbRef.current;
        const letterDown =
          juliaAgent.runtimeId && waitingCanvas
            ? letterHumanContext({
                runtimeId: juliaAgent.runtimeId,
                canvas: waitingCanvas,
                action: { action_type: "continue", label: text },
                state: (waitingCanvas.state as unknown as Record<string, unknown>) || {},
                note: text,
              })
            : {};
        const effectiveDisplayRecords = options?.overrideDisplayRecords ?? displayRecords;
        const extraContext = {
          ...(currentProjectId ? { project_id: currentProjectId } : {}),
          ...(juliaAgent.runtimeId ? { runtime_id: juliaAgent.runtimeId } : {}),
          ...letterDown,
          ...buildActiveCanvasContinuationContext(text),
          ...(ensuredSessionId ? { session_id: ensuredSessionId } : {}),
          persist_session_exchange: true,
          recent_session_messages: recentSessionMessagesForMemory(effectiveDisplayRecords),
          model_availability: modelAvailability,
          complete_timeout_seconds: completeTimeoutSeconds,
          auto_compact_percent: autoCompactPercent,
          dont_stop: dontStop || ultimateAccess,
          self_read: selfRead,
          creator_context: creatorContext,
          ultimate_access: ultimateAccess,
          max_tool_hops: maxToolHops,
          max_pulses: maxPulses,
          max_nodes: maxNodes,
          thinking: effectiveThinking,
          variant: effectiveThinking,
          ...(outboundParts.length > 0 ? { parts: outboundParts } : {}),
          session_overrides: {
            ...taskSessionOverrides,
            ...(
              typeof chatMemoryContext === "object" &&
              chatMemoryContext !== null &&
              "session_overrides" in chatMemoryContext
                ? ((chatMemoryContext.session_overrides as Record<string, unknown>) ?? {})
                : {}
            ),
          },
        };
        const agentContext = buildJuLiaAgentContext(
          parsedPayload,
          effectiveModelToken,
          workMode,
          capabilitySelection,
          activeControlPolicy,
          continuationMode,
          accessScope,
          memoryScope,
          taskationMode,
          extraContext,
        );

        if (continuationMode === "nonstop") {
          if (!currentProjectId || !ensuredSessionId) {
            throw new Error("Select a project and session before starting Nonstop.");
          }
          const capturedTurnContext = recordPayload(agentContext.captured_turn_context);
          const recentContext = recentSessionMessagesForMemory(effectiveDisplayRecords)
            .map((record) => String(record.content ?? "").trim())
            .filter(Boolean)
            .slice(-6);
          setNonstopBusyAction("start");
          setNonstopError(null);
          try {
            const response = await startNonstopRun({
              project_id: currentProjectId,
              session_id: ensuredSessionId,
              objective: text,
              selected_model_token: String(capturedTurnContext.selected_model_token ?? effectiveModelToken).trim(),
              agent_structure: String(capturedTurnContext.taskation_mode ?? taskationMode).trim() || "single",
              capability_selection: stringArray(capturedTurnContext.capability_selection),
              control_policy: String(capturedTurnContext.control_policy ?? activeControlPolicy).trim() || "forge_chooses",
              memory_scope: String(capturedTurnContext.memory_scope ?? memoryScope).trim() || "conversation",
              access_scope: String(capturedTurnContext.access_scope ?? accessScope).trim() || "project",
              budget: {
                max_iterations: 3,
                max_consecutive_failures: 2,
                max_no_progress_iterations: 2,
              },
              continuation_state: {
                source: "workspace",
                captured_turn_context: capturedTurnContext,
              },
              latest_user_request: text,
              known_context: recentContext,
              active_files: stringArray(agentContext.selected_file_refs),
              active_tools: stringArray(agentContext.selected_tool_ids),
              active_programs: stringArray(agentContext.selected_program_refs),
              run_immediately: true,
              max_auto_iterations: 1,
            });
            applyNonstopResponse(response, { ingestIteration: true });
            toast.success("Nonstop started.");
          } catch (cause) {
            const message = getErrorMessage(cause, "Failed to start Nonstop.");
            setNonstopError(message);
            throw cause;
          } finally {
            setNonstopBusyAction(null);
          }
          return;
        }

        const queryText =
          text ||
          (outboundParts.some((p) => p.type === "file" && Boolean(p.mime?.startsWith("audio/")))
            ? ""
            : "");
        juliaAgent.sendQuery(queryText, agentContext);
      } catch (cause) {
        setSubmitError(getErrorMessage(cause, "Failed to send request."));
      }
    },
    [
      handleSlashCommand,
      juliaAgent,
      opencode.connected,
      opencode.currentAgent,
      opencode.currentModel,
      opencode.currentVariant,
      currentChatModel,
      buildActiveCanvasContinuationContext,
      runtimeAgentForWorkMode,
      ensureActiveProjectSession,
      activeControlPolicy,
      accessScope,
      memoryScope,
      taskationMode,
      completeTimeoutSeconds,
      workMode,
      modelAvailability,
      capabilitySelection,
      continuationMode,
      sendShell,
      abortSession,
      currentProjectId,
      activeProjectSessionId,
      displayRecords,
      getSavedChatMemoryNotesForMessage,
      applyNonstopResponse,
    ],
  );

  useEffect(() => {
    submitQueryRef.current = (value: string) => handleSubmit(value);
  }, [handleSubmit]);

  const handleRedo = useCallback(async () => {
    setSubmitError(null);
    if (juliaAgent.isStreaming) {
      juliaAgent.cancelQuery();
    }
    if (opencode.streaming) {
      void abortSession();
    }

    let lastUserIndex = -1;
    for (let i = displayRecords.length - 1; i >= 0; i--) {
      if (displayRecords[i].message.role === "user") {
        lastUserIndex = i;
        break;
      }
    }

    if (lastUserIndex === -1) {
      toast.info("No message to redo.");
      return;
    }

    const lastUserRecord = displayRecords[lastUserIndex];
    const rawText =
      displayRecordText(lastUserRecord) ||
      (typeof lastUserRecord.message.text === "string" ? lastUserRecord.message.text : "");
    if (!rawText.trim()) {
      toast.info("No message text to redo.");
      return;
    }

    const truncated = juliaAgent.truncateLastUserTurn();
    const textToRedo = truncated?.text || rawText;

    if (opencode.connected && opencode.messages.length > 0) {
      try {
        await revertSession();
      } catch {
        // Ignore revert errors if not supported
      }
    }

    const trimmedDisplayRecords = displayRecords.slice(0, lastUserIndex);
    await handleSubmit(textToRedo, { overrideDisplayRecords: trimmedDisplayRecords });
  }, [
    abortSession,
    displayRecords,
    handleSubmit,
    juliaAgent,
    opencode.connected,
    opencode.messages.length,
    opencode.streaming,
    revertSession,
  ]);

  useEffect(() => {
    handleRedoRef.current = handleRedo;
  }, [handleRedo]);

  const abortGeneration = useCallback(() => {
    let stopped = false;
    if (opencode.streaming) {
      void abortSession();
      stopped = true;
    }
    if (juliaAgent.isStreaming) {
      juliaAgent.cancelQuery();
      stopped = true;
    }
    if (nonstopBusyAction && nonstopRun?.run_id) {
      void handleNonstopControl("stop");
      stopped = true;
    }
    return stopped;
  }, [
    abortSession,
    handleNonstopControl,
    juliaAgent,
    nonstopBusyAction,
    nonstopRun?.run_id,
    opencode.streaming,
  ]);

  useEffect(() => {
    abortGenerationRef.current = abortGeneration;
  }, [abortGeneration]);

  useEffect(() => {
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") {
        return;
      }
      // Don't steal Esc from open dialogs / menus / editable popovers.
      const target = event.target;
      if (target instanceof HTMLElement) {
        const tag = target.tagName;
        if (
          target.isContentEditable ||
          tag === "INPUT" ||
          tag === "TEXTAREA" ||
          tag === "SELECT"
        ) {
          // Still allow Esc-to-stop while typing in the composer during generation.
          const inComposer = Boolean(
            target.closest("[data-workspace-composer], .workspace-chat-dock, .workspace-query-bar"),
          );
          if (!inComposer && !opencode.streaming && !juliaAgent.isStreaming) {
            return;
          }
        }
      }
      if (!opencode.streaming && !juliaAgent.isStreaming && !nonstopBusyAction) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      abortGeneration();
    };
    window.addEventListener("keydown", handleEscape);
    return () => window.removeEventListener("keydown", handleEscape);
  }, [
    abortGeneration,
    juliaAgent.isStreaming,
    nonstopBusyAction,
    opencode.streaming,
  ]);

  useEffect(() => {
    return registerSubmitHandler((value) => {
      if (!value) return;
      void handleSubmit(value);
    });
  }, [handleSubmit, registerSubmitHandler]);

  const showProviderSetupDialog =
    opencode.connected && !opencode.agentUnavailable && opencode.needsProviderSetup && !providerDialogDismissed;

  // A send that failed because the agent is down: refresh the agent check now so the Retry banner shows
  // instead of waiting for the next catalog read.
  useEffect(() => {
    if (activeError && isAgentConnectionFailure(activeError) && !opencode.agentUnavailable) {
      void retryAgentConnection();
    }
  }, [activeError, opencode.agentUnavailable, retryAgentConnection]);

  const handleRetryAgent = useCallback(async () => {
    setAgentRetryBusy(true);
    try {
      await retryAgentConnection();
    } finally {
      setAgentRetryBusy(false);
    }
  }, [retryAgentConnection]);

  const juliaModelWarning =
    juliaModelSelection?.supported === false
      ? (juliaModelSelection.warning ?? JULIA_RUNTIME_COPY.chatModelRequired)
      : null;
  const generatingDetail = opencode.streaming
    ? JULIA_RUNTIME_COPY.runtimeGeneratingDetail
    : (juliaAgent.generatingDetail || juliaAgent.statusText || JULIA_RUNTIME_COPY.agentAnalyzingDetail);
  const alerts: ChatAlert[] = ([
    opencode.agentUnavailable
      ? {
          key: "agent-unavailable",
          tone: "error",
          text: opencode.agentUnavailable.message,
          action: {
            label: agentRetryBusy ? "Retrying…" : "Retry",
            busy: agentRetryBusy,
            onClick: () => {
              void handleRetryAgent();
            },
          },
        }
      : null,
    projectLoading ? { key: "project-loading", tone: "info", text: "Loading the selected project into the workspace." } : null,
    workspaceError ? { key: "workspace-error", tone: "error", text: formatWorkspaceAlertText(workspaceError) } : null,
    juliaModelWarning
      ? { key: "julia-model-warning", tone: "error", text: juliaModelWarning }
      : null,
    activeError && activeError !== juliaModelWarning
      && !(opencode.agentUnavailable && isAgentConnectionFailure(activeError))
      ? { key: "agent-error", tone: "error", text: formatWorkspaceAlertText(activeError) }
      : null,
  ] as Array<ChatAlert | null>).filter((entry): entry is ChatAlert => Boolean(entry));

  const handleModelChange = useCallback((model: string) => {
    setCurrentModel(model);
    if (model) {
      writeQueryLastUsedModel(model);
      if (activeProjectSessionId) {
        writeSessionModel(activeProjectSessionId, model);
      }
    }
  }, [activeProjectSessionId, setCurrentModel]);

  const handleControlPolicyChange = useCallback(async (mode: string) => {
    const nextMode: ControlPolicy = mode === "i_choose" ? "i_choose" : "forge_chooses";
    const previousMode = defaultControlPolicy;
    setDefaultControlPolicy(nextMode);
    setControlPolicyOverride(null);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            control_policy: nextMode,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
    } catch (cause) {
      setDefaultControlPolicy(previousMode);
      toast.error(getErrorMessage(cause, "Failed to update decision policy."));
    }
  }, [applyWorkspacePreferences, defaultControlPolicy]);

  const handleContinuationModeChange = useCallback(async (mode: string) => {
    const nextMode: ContinuationMode =
      mode === "checkpoint" ||
      mode === "until_blocked" ||
      mode === "objective_complete" ||
      mode === "nonstop"
        ? mode
        : "reply_once";
    const previousMode = continuationMode;
    setContinuationMode(nextMode);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            continuation_mode: nextMode,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
    } catch (cause) {
      setContinuationMode(previousMode);
      toast.error(getErrorMessage(cause, "Failed to update run policy."));
    }
  }, [applyWorkspacePreferences, continuationMode]);

  const handleCompleteTimeoutChange = useCallback(
    async (seconds: number) => {
      const nextTimeout = normalizeCompleteTimeoutSeconds(seconds);
      const previous = completeTimeoutSeconds;
      setCompleteTimeoutSeconds(nextTimeout);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              complete_timeout_seconds: nextTimeout,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setCompleteTimeoutSeconds(previous);
        toast.error(getErrorMessage(cause, "Failed to update complete timeout."));
      }
    },
    [applyWorkspacePreferences, completeTimeoutSeconds],
  );

  const handleAutoCompactPercentChange = useCallback(
    async (percent: number) => {
      const nextPercent = normalizeAutoCompactPercent(percent);
      const previous = autoCompactPercent;
      setAutoCompactPercent(nextPercent);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              auto_compact_percent: nextPercent,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setAutoCompactPercent(previous);
        toast.error(getErrorMessage(cause, "Failed to update auto-compact."));
      }
    },
    [applyWorkspacePreferences, autoCompactPercent],
  );

  const handleDontStopChange = useCallback(
    async (enabled: boolean) => {
      const previous = dontStop;
      setDontStop(enabled);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              dont_stop: enabled,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setDontStop(previous);
        toast.error(getErrorMessage(cause, "Failed to update Don't Stop mode."));
      }
    },
    [applyWorkspacePreferences, dontStop],
  );

  const handleSelfReadChange = useCallback(
    async (enabled: boolean) => {
      const previous = selfRead;
      setSelfRead(enabled);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              self_read: enabled,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setSelfRead(previous);
        toast.error(getErrorMessage(cause, "Failed to update Self Read."));
      }
    },
    [applyWorkspacePreferences, selfRead],
  );

  const handleCreatorContextChange = useCallback(
    async (enabled: boolean) => {
      const previous = creatorContext;
      setCreatorContext(enabled);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              creator_context: enabled,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setCreatorContext(previous);
        toast.error(getErrorMessage(cause, "Failed to update Creator Context."));
      }
    },
    [applyWorkspacePreferences, creatorContext],
  );

  const handleVoiceReplyChange = useCallback(
    async (enabled: boolean) => {
      const previous = voiceReply;
      setVoiceReply(enabled);
      if (activeProjectSessionId) {
        writeSessionVoiceReply(activeProjectSessionId, enabled);
      }
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              voice_reply: enabled,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setVoiceReply(previous);
        if (activeProjectSessionId) {
          writeSessionVoiceReply(activeProjectSessionId, previous);
        }
        toast.error(getErrorMessage(cause, "Failed to update voice reply."));
      }
    },
    [activeProjectSessionId, applyWorkspacePreferences, voiceReply],
  );

  const handleSttModelChange = useCallback(
    async (model: string) => {
      const nextModel = normalizeSttModel(model);
      const previous = sttModel;
      setSttModel(nextModel);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              stt_model: nextModel,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setSttModel(previous);
        toast.error(getErrorMessage(cause, "Failed to update speech-to-text model."));
      }
    },
    [applyWorkspacePreferences, sttModel],
  );

  const handleMaxToolHopsChange = useCallback(
    async (hops: number) => {
      const nextHops = normalizeMaxToolHops(hops);
      const previous = maxToolHops;
      setMaxToolHops(nextHops);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              max_tool_hops: nextHops,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setMaxToolHops(previous);
        toast.error(getErrorMessage(cause, "Failed to update max tool hops."));
      }
    },
    [applyWorkspacePreferences, maxToolHops],
  );

  const handleMaxPulsesChange = useCallback(
    async (pulses: number) => {
      const nextPulses = normalizeMaxPulses(pulses);
      const previous = maxPulses;
      setMaxPulses(nextPulses);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              max_pulses: nextPulses,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setMaxPulses(previous);
        toast.error(getErrorMessage(cause, "Failed to update max pulses."));
      }
    },
    [applyWorkspacePreferences, maxPulses],
  );

  const handleMaxNodesChange = useCallback(
    async (nodes: number) => {
      const nextNodes = normalizeMaxNodes(nodes);
      const previous = maxNodes;
      setMaxNodes(nextNodes);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              max_nodes: nextNodes,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setMaxNodes(previous);
        toast.error(getErrorMessage(cause, "Failed to update max tree nodes."));
      }
    },
    [applyWorkspacePreferences, maxNodes],
  );

  const handleTaskationModeChange = useCallback(
    async (mode: string) => {
      const nextMode = normalizeTaskationMode(mode);
      const previous = taskationMode;
      setTaskationMode(nextMode);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              agent_structure: nextMode,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setTaskationMode(previous);
        toast.error(getErrorMessage(cause, "Failed to update agent structure."));
      }
    },
    [applyWorkspacePreferences, taskationMode],
  );

  const handleAccessScopeChange = useCallback(
    async (scope: string) => {
      const nextScope: AccessScope = scope === "workspace" ? "workspace" : "project";
      const previous = accessScope;
      setAccessScope(nextScope);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              access_scope: nextScope,
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setAccessScope(previous);
        toast.error(getErrorMessage(cause, "Failed to update access scope."));
      }
    },
    [accessScope, applyWorkspacePreferences],
  );

  const handleModelAvailabilityChange = useCallback(
    async (next: ModelAvailability) => {
      const previous = modelAvailability;
      setModelAvailability(next);
      try {
        const nextSettings = await updateSettings({
          plugin: {
            loop: {
              model_availability: {
                headings: next.headings ?? [],
                parent: next.parent,
                child: next.child,
                parent_specializations: next.parent_specializations ?? {},
                child_specializations: next.child_specializations ?? {},
              },
            },
          },
        });
        applyWorkspacePreferences(nextSettings);
        publishSettingsChanged(nextSettings);
      } catch (cause) {
        setModelAvailability(previous);
        toast.error(getErrorMessage(cause, "Failed to update model availability."));
      }
    },
    [applyWorkspacePreferences, modelAvailability],
  );

  const handleProposalApproved = useCallback(() => {
    setActiveIrb(null);
    juliaAgent.sendQuery(
      "Continue",
      buildJuLiaAgentContext(
        null,
        opencode.currentModel || "",
        workMode,
        capabilitySelection,
        activeControlPolicy,
        continuationMode,
        accessScope,
        memoryScope,
        taskationMode,
        {
          ...buildActiveCanvasContinuationContext("Continue"),
          ...(juliaAgent.runtimeId ? { runtime_id: juliaAgent.runtimeId } : {}),
          model_availability: modelAvailability,
          complete_timeout_seconds: completeTimeoutSeconds,
          auto_compact_percent: autoCompactPercent,
          dont_stop: dontStop || ultimateAccess,
          self_read: selfRead,
          creator_context: creatorContext,
          ultimate_access: ultimateAccess,
          max_tool_hops: maxToolHops,
          max_pulses: maxPulses,
          max_nodes: maxNodes,
          thinking: opencode.currentVariant || "",
          variant: opencode.currentVariant || "",
        },
      ),
    );
  }, [
    accessScope,
    activeControlPolicy,
    buildActiveCanvasContinuationContext,
    capabilitySelection,
    continuationMode,
    juliaAgent,
    memoryScope,
    opencode.currentModel,
    opencode.currentVariant,
    completeTimeoutSeconds,
    autoCompactPercent,
    modelAvailability,
    taskationMode,
    workMode,
  ]);

  return {
    ACCESS_SCOPE_OPTIONS,
    CAPABILITY_SELECTION_OPTIONS,
    AUTO_COMPACT_PERCENT_OPTIONS,
    COMPLETE_TIMEOUT_OPTIONS,
    MAX_TOOL_HOPS_OPTIONS,
    MAX_PULSES_OPTIONS,
    MAX_NODES_OPTIONS,
    CONTINUATION_MODE_OPTIONS,
    CONTROL_POLICY_OPTIONS,
    MEMORY_SCOPE_OPTIONS,
    TASKATION_MODE_OPTIONS,
    abortGeneration,
    abortSession,
    accessScope,
    activeError,
    activeControlPolicy,
    alerts,
    capabilitySelection,
    closeDrawModal,
    continuationMode,
    currentChatModel,
    currentProjectId,
    cycleAgent,
    defaultControlPolicy,
    displayRecords,
    drawCanvasRef,
    drawCloseButtonRef,
    drawLastPointRef,
    drawLine,
    drawModalRef,
    drawingRef,
    drawTarget,
    focusedIndex,
    generatingDetail,
    getSavedChatMemoryNotesForMessage,
    handleClearFollowUpMemory,
    handleDeleteFollowUpMemory,
    handleCapabilitySelectionChange,
    handleContinuationModeChange,
    handleControlPolicyChange,
    handleForkThread,
    handleIrbAction,
    handleMemoryScopeChange: (scope: string) => {
      const nextScope = normalizeMemoryScope(scope);
      const previous = memoryScope;
      setMemoryScope(nextScope);
      writePersistedMemoryScope(nextScope);
      void (async () => {
        try {
          const nextSettings = await updateSettings({
            plugin: {
              loop: {
                memory_scope: nextScope,
              },
            },
          });
          applyWorkspacePreferences(nextSettings);
          publishSettingsChanged(nextSettings);
        } catch (cause) {
          setMemoryScope(previous);
          writePersistedMemoryScope(previous);
          toast.error(getErrorMessage(cause, "Failed to update memory scope."));
        }
      })();
    },
    handleModelChange,
    handleNonstopControl,
    handleOpenNonstopResource,
    handleProposalApproved,
    handleRedo,
    handleTaskationModeChange,
    handleCompleteTimeoutChange,
    handleAutoCompactPercentChange,
    handleDontStopChange,
    handleSelfReadChange,
    handleCreatorContextChange,
    handleVoiceReplyChange,
    handleSttModelChange,
    handleMaxToolHopsChange,
    handleMaxPulsesChange,
    handleMaxNodesChange,
    handleModelAvailabilityChange,
    handleWorkModeChange,
    handleSaveFollowUpMemory,
    handleUpdateFollowUpMemory,
    handleSubmit,
    handleTaskModelChange,
    hasConversation,
    isFocusedMode,
    isGenerating,
    runtimeId: juliaAgent.runtimeId,
    letterRuntime: juliaAgent.letterRuntime ?? normalizeLetterRuntime(null),
    refreshLetterRuntime: juliaAgent.refreshLetterRuntime,
    updateSessionTitle,
    memoryScope,
    messageRefs,
    messagesEndRef,
    modelOptions,
    modelAvailability,
    nonstopBusyAction,
    nonstopControls,
    nonstopError,
    nonstopRun,
    opencode,
    openDrawModal,
    openFilesPanel,
    openModelsPanel,
    openProjectsPanel,
    openSettingsTab,
    openViewsOverlay,
    overlayMode,
    scrollContainerRef,
    searchFiles,
    selectedTask,
    refreshNonstopRun,
    taskationMode,
    completeTimeoutSeconds,
    autoCompactPercent,
    dontStop,
    selfRead,
    creatorContext,
    voiceReply,
    sttModel,
    STT_MODEL_OPTIONS,
    ultimateAccess,
    maxToolHops,
    maxPulses,
    maxNodes,
    workMode,
    setAccessScope: handleAccessScopeChange,
    setCurrentAgent,
    setCurrentVariant,
    setProviderDialogDismissed,
    setSelectedTaskId,
    showDrawModal,
    showFollowUpPrompt,
    showGovernedProgress,
    showIrbSurface,
    showProviderSetupDialog,
    showReasoning,
    showTokenUsage,
    showToolDetails,
    taskBoardItems,
    taskIrb,
    thinkingDisplay,
    thinkingOptions,
    visibleIrb,
    workspaceReady,
    workspaceDraw: {
      attachDrawToQuery,
      clearDrawCanvas,
      drawCanvasRef,
      drawCloseButtonRef,
      drawLastPointRef,
      drawStartPointRef,
      snapshotRef,
      drawLine,
      drawModalRef,
      drawTarget,
      drawingRef,
      saveDrawToFiles: () => void saveDrawToFiles(currentProjectId),
      tabs,
      visibleTabs,
      activeTabId,
      selectTab,
      addTab,
      closeTab,
      togglePinTab,
      renameTab,
      toggleSelectTab,
      commitShape,
      handleUndo: handleDrawUndo,
      handleRedo: handleDrawRedo,
      filter,
      setFilterProject,
      setFilterFocus,
      setFilterSession,
      projects,
      focuses,
      sessions: drawSessions,
      activeTool,
      setActiveTool,
      strokeColor,
      setStrokeColor,
      strokeWidth,
      setStrokeWidth,
      history,
      historyIndex,
      setHistory,
      setHistoryIndex,
    },
  };
}
