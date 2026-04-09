"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
  RUNTIME_FILES_CHANGED_EVENT,
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
  useAgentContext,
  useWorkspaceContext,
} from "./WorkspaceEventContexts";
import { QueryBar } from "./QueryBar";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import type { OpenCodePartInput } from "@/hooks/useOpenCode";
import { useAgent } from "@/hooks/useAgent";
import { MessageRenderer } from "./MessageRenderer";
import { PermissionDialog } from "./PermissionDialog";
import { DrawModal } from "./chat/DrawModal";
import { ProviderSetupDialog } from "./chat/ProviderSetupDialog";
import { useDrawModal } from "./chat/useDrawModal";
import { useChatKeyboardNav } from "./chat/useChatKeyboardNav";
import { JULIA_RUNTIME_COPY, isJuLiaCompatibleModel, parseModelToken } from "@/lib/juliaRuntime";
import {
  applyResponseInteraction,
  createRuntimeFile,
  continueResponseInteraction,
  getSettings,
  updateSettings,
} from "@/lib/api";
import { bindSessionToProject } from "@/lib/projectSessionBindings";
import type { InteractionAction, ResponseInteractionCanvas } from "@/types/interaction";
import { getErrorMessage } from "@/lib/utils";
import { useWorkspaceState } from "./WorkspaceStateContext";
import type { Message, Part } from "@/types/opencode";
import { toast } from "@/lib/toast";

interface ParsedQueryPayload {
  text: string;
  parts: OpenCodePartInput[];
  references: Array<{
    trigger: "@" | "#";
    kind: "file" | "tool";
    token: string;
    label?: string;
  }>;
}

interface DisplayRecord {
  id: string;
  createdAtMs: number;
  source: "julia" | "opencode";
  message: Message;
  parts: Part[];
  annotations?: Record<string, unknown>[];
}

interface SavedChatMemoryEntry {
  messageId: string;
  text: string;
}

interface JuLiaModelSelection {
  selectedModelToken: string;
  providerID: string;
  modelID: string;
  supported: boolean;
  agentActiveModel: string;
  warning?: string;
}

const CONTINUATION_QUERY_PATTERN = /^(?:continue|go on|keep going|apply|approve|rerun|run it|do it|use (?:that|this|option|route)|option\s+\d+|choice\s+\d+|pick\s+\d+|select\s+\d+|same(?:\s+but)?|make it|change it|update it|try that|that|this|it|them|those|these)\b/i;
const CONTINUATION_PRONOUN_PATTERN = /\b(this|that|it|them|those|these)\b/i;
const CONTINUATION_VERB_PATTERN = /\b(apply|continue|use|make|change|update|keep|rerun|run|try|widen|wider|narrow|narrower|bigger|smaller|adjust|refine|shift|move)\b/i;

function toTimestampMs(value: string): number {
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : Date.now();
}

function buildSyntheticJuliaMessage(
  id: string,
  role: "user" | "assistant" | "system" | "error",
  text: string,
  createdAtMs: number,
  annotations?: Record<string, unknown>[],
  extraParts?: Part[],
  source: "julia" | "opencode" = "julia",
): DisplayRecord {
  const sessionID = "julia-runtime";
  const message: Message = role === "user"
    ? {
        id,
        sessionID,
        role: "user",
        time: { created: createdAtMs },
        agent: "Forge",
        model: { providerID: "julia", modelID: "runtime" },
      }
    : {
        id,
        sessionID,
        role: "assistant",
        time: { created: createdAtMs, completed: createdAtMs },
        parentID: `${id}-parent`,
        modelID: "runtime",
        providerID: "julia",
        mode: "workspace",
        path: { cwd: "", root: "" },
        cost: 0,
        tokens: {
          input: 0,
          output: 0,
          reasoning: 0,
          cache: { read: 0, write: 0 },
        },
      };

  const textPart: Part = {
    id: `${id}-text`,
    sessionID,
    messageID: id,
    type: "text",
    text,
    synthetic: true,
    time: { start: createdAtMs, end: createdAtMs },
    metadata: { source: "julia-runtime", role },
  };

  return {
    id,
    createdAtMs,
    source,
    message,
    parts: text ? [textPart, ...(extraParts || [])] : (extraParts || []),
    annotations,
  };
}

function resolveJuLiaModelSelection(modelToken: string): JuLiaModelSelection | null {
  const parsed = parseModelToken(modelToken);
  if (!parsed) {
    return null;
  }

  const providerID = parsed.providerID.trim().toLowerCase();
  const modelID = parsed.modelID.trim();
  if (!providerID || !modelID) {
    return null;
  }

  if (isJuLiaCompatibleModel(parsed.token)) {
    return {
      selectedModelToken: parsed.token,
      providerID,
      modelID,
      supported: true,
      agentActiveModel: modelID,
    };
  }

  return {
    selectedModelToken: modelToken.trim(),
    providerID,
    modelID,
    supported: false,
    agentActiveModel: "",
    warning: JULIA_RUNTIME_COPY.chatModelUnsupported(parsed.token),
  };
}

function buildJuLiaAgentContext(
  parsedPayload: ParsedQueryPayload | null,
  selectedModelToken: string,
  executionMode: ExecutionMode,
  queryMode: QueryMode,
  extraContext: Record<string, unknown> = {},
): Record<string, unknown> {
  const selection = resolveJuLiaModelSelection(selectedModelToken);
  const context: Record<string, unknown> = { ...extraContext };
  const rawSessionOverrides = context.session_overrides;
  const sessionOverrides =
    typeof rawSessionOverrides === "object" && rawSessionOverrides !== null && !Array.isArray(rawSessionOverrides)
      ? { ...(rawSessionOverrides as Record<string, unknown>) }
      : {};

  if (selection?.selectedModelToken) {
    sessionOverrides.selected_model_token = selection.selectedModelToken;
  }
  sessionOverrides.execution_mode = executionMode;
  sessionOverrides.query_mode = queryMode;
  context.execution_mode = executionMode;
  context.query_mode = queryMode;
  if (selection?.agentActiveModel) {
    context.agent_active_model = selection.agentActiveModel;
  }
  if (Object.keys(sessionOverrides).length > 0) {
    context.session_overrides = sessionOverrides;
  }

  if (!parsedPayload) {
    return context;
  }

  const fileParts = Array.isArray(parsedPayload.parts)
    ? parsedPayload.parts.filter((part) => part.type === "file")
    : [];
  const references = Array.isArray(parsedPayload.references) ? parsedPayload.references : [];
  const fileReferences = references.filter((reference) => reference.trigger === "@");
  const toolReferences = references.filter((reference) => reference.trigger === "#");

  if (fileParts.length === 0 && fileReferences.length === 0 && toolReferences.length === 0) {
    return context;
  }

  const attachmentPaths = fileParts
    .map((part, index) => String(part.filename ?? `attachment-${index + 1}`).trim())
    .filter(Boolean);
  const attachmentParts = fileParts.map((part) => ({
    mime: String(part.mime ?? "").trim(),
    filename: String(part.filename ?? "").trim() || undefined,
    url: String(part.url ?? "").trim(),
  }));
  const referencedPaths = fileReferences
    .map((reference) => String(reference.token ?? "").trim())
    .filter(Boolean);
  const hasImages = fileParts.some((part) => String(part.mime ?? "").toLowerCase().startsWith("image/"));
  const selectedToolIds = toolReferences
    .map((reference) => String(reference.token ?? "").trim())
    .filter(Boolean);

  return {
    ...context,
    attachment_paths: [...attachmentPaths, ...referencedPaths],
    attachment_parts: attachmentParts,
    attached_context_items: fileParts.length + fileReferences.length,
    attached_files_count: fileParts.length + fileReferences.length,
    has_images: hasImages,
    selected_tool_ids: selectedToolIds,
  };
}

function looksLikeContinuationTurn(value: string): boolean {
  const cleaned = value.trim();
  if (!cleaned) {
    return false;
  }
  if (CONTINUATION_QUERY_PATTERN.test(cleaned)) {
    return true;
  }
  if (cleaned.length <= 80 && CONTINUATION_PRONOUN_PATTERN.test(cleaned)) {
    return CONTINUATION_VERB_PATTERN.test(cleaned);
  }
  return false;
}

function parseStructuredQueryPayload(value: string): ParsedQueryPayload | null {
  const token = value.trim();
  if (!token.startsWith("{")) {
    return null;
  }
  try {
    const parsed = JSON.parse(token) as { text?: unknown; parts?: unknown; references?: unknown };
    const parts: OpenCodePartInput[] = [];
    const references: ParsedQueryPayload["references"] = [];
    if (Array.isArray(parsed.parts)) {
      for (const part of parsed.parts) {
        if (!part || typeof part !== "object") {
          continue;
        }
        const candidate = part as {
          type?: unknown;
          text?: unknown;
          mime?: unknown;
          filename?: unknown;
          url?: unknown;
        };
        const type = String(candidate.type ?? "").trim().toLowerCase();
        if (type === "text") {
          const text = String(candidate.text ?? "").trim();
          if (!text) {
            continue;
          }
          parts.push({ type: "text", text });
          continue;
        }
        if (type === "file") {
          const mime = String(candidate.mime ?? "").trim();
          const url = String(candidate.url ?? "").trim();
          if (!mime || !url) {
            continue;
          }
          const filename = String(candidate.filename ?? "").trim();
          parts.push({
            type: "file",
            mime,
            url,
            filename: filename || undefined,
          });
        }
      }
    }
    if (Array.isArray(parsed.references)) {
      for (const reference of parsed.references) {
        if (!reference || typeof reference !== "object") {
          continue;
        }
        const candidate = reference as {
          trigger?: unknown;
          kind?: unknown;
          token?: unknown;
          label?: unknown;
        };
        const trigger = candidate.trigger === "#" ? "#" : candidate.trigger === "@" ? "@" : "";
          const kind =
            candidate.kind === "tool"
              ? "tool"
              : candidate.kind === "file"
                ? "file"
                : "";
        const tokenValue = String(candidate.token ?? "").trim();
        if (!trigger || !kind || !tokenValue) {
          continue;
        }
        const label = String(candidate.label ?? "").trim();
        references.push({
          trigger,
          kind,
          token: tokenValue,
          ...(label ? { label } : {}),
        });
      }
    }
    return {
      text: typeof parsed.text === "string" ? parsed.text : "",
      parts,
      references,
    };
  } catch {
    return null;
  }
}

interface AgentChatPanelProps {
  /** When true, renders only the query bar (for overlay mode) */
  overlayMode?: boolean;
  isContextVisible?: boolean;
  isSidebarVisible?: boolean;
  onToggleChat?: () => void;
  onToggleContext?: () => void;
  onToggleSidebar?: () => void;
  projectLoading?: boolean;
  workspaceError?: string | null;
}

const AGENT_CYCLE_ORDER = ["build", "plan"] as const;
const WEB_ONLY_COMMANDS = new Set(["editor", "export", "exit", "quit", "q"]);
const SLASH_COMMAND_ALIASES: Record<string, string> = {
  clear: "new",
  continue: "sessions",
  q: "exit",
  quit: "exit",
  resume: "sessions",
  summarize: "compact",
  "toggle-details": "details",
  "toggle-followup": "followup",
  "toggle-governed": "governed",
  "toggle-thinking": "thinking",
};

function parseSlashInput(text: string): { command: string; args: string } | null {
  const value = text.trim();
  const match = value.match(/^\/([^\s\n]+)([\s\S]*)$/);
  if (!match) return null;
  const command = String(match[1] ?? "").trim();
  if (!command) return null;
  let args = String(match[2] ?? "");
  if (args.startsWith(" ") || args.startsWith("\t")) {
    args = args.slice(1);
  }
  return {
    command,
    args,
  };
}

function normalizeSlashCommand(command: string): string {
  const token = command.trim().toLowerCase();
  return SLASH_COMMAND_ALIASES[token] ?? token;
}

type ThinkingDisplayMode = "collapsible" | "expanded" | "hidden";
type ExecutionMode = "local_files" | "ai_tool_live_creation" | "dynamic_both";
type QueryMode = "forge_choose" | "user_choose";

const EXECUTION_MODE_OPTIONS: Array<{ value: ExecutionMode; label: string; description: string }> = [
  { value: "local_files", label: "Local Tools", description: "Use existing local files, tools, CRUD, and programs only." },
  { value: "ai_tool_live_creation", label: "AI Live Tool Gen", description: "Create or adapt local helpers, scripts, and tools live when needed." },
  { value: "dynamic_both", label: "Both", description: "Let Forge choose the best local or live-creation path with confirmations when needed." },
];
const QUERY_MODE_OPTIONS: Array<{ value: QueryMode; label: string; description: string }> = [
  { value: "forge_choose", label: "Forge chooses", description: "Forge decides the route and proceeds unless more input is required." },
  { value: "user_choose", label: "I choose", description: "Show a preflight panel when the turn has meaningful choices." },
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getAtPath(source: unknown, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  let current: unknown = source;
  for (const part of parts) {
    if (!isRecord(current)) {
      return undefined;
    }
    current = current[part];
  }
  return current;
}

function resolveThinkingDisplayMode(value: unknown): ThinkingDisplayMode {
  return value === "expanded" || value === "hidden" ? value : "collapsible";
}

function readWorkspacePreferences(settings: unknown): {
  showReasoning: boolean;
  thinkingDisplay: ThinkingDisplayMode;
  showToolDetails: boolean;
  showGovernedProgress: boolean;
  showFollowUpPrompt: boolean;
} {
  return {
    showReasoning: getAtPath(settings, "plugin.loop.show_thinking") === true,
    thinkingDisplay: resolveThinkingDisplayMode(
      getAtPath(settings, "plugin.loop.thinking_display"),
    ),
    showToolDetails: getAtPath(settings, "plugin.loop.show_tool_details") === true,
    showGovernedProgress: getAtPath(settings, "plugin.loop.show_governed_progress") === true,
    showFollowUpPrompt: getAtPath(settings, "plugin.loop.show_followup_prompt") !== false,
  };
}

function readExecutionMode(settings: unknown): ExecutionMode {
  const token = String(
    getAtPath(settings, "plugin.tools.execution_mode") ?? "dynamic_both",
  )
    .trim()
    .toLowerCase();
  if (token === "local_files" || token === "ai_tool_live_creation") {
    return token;
  }
  return "dynamic_both";
}

function readQueryMode(settings: unknown): QueryMode {
  const token = String(getAtPath(settings, "plugin.loop.query_mode") ?? "forge_choose")
    .trim()
    .toLowerCase();
  return token === "user_choose" ? "user_choose" : "forge_choose";
}

function publishSettingsChanged(settings: Record<string, unknown>): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<SettingsChangedDetail>(SETTINGS_CHANGED_EVENT, {
      detail: { settings },
    }),
  );
}

function mapJuliaToolStatus(status: string): string {
  const token = status.trim().toLowerCase();
  if (token === "failed") {
    return "error";
  }
  if (!token) {
    return "completed";
  }
  return token;
}

function buildJuliaToolOutput(step: {
  description?: string;
  result_type?: string;
  metadata?: Record<string, unknown>;
  observations: Array<{ result: unknown }>;
}): unknown {
  if (step.observations.length > 0) {
    return step.observations[0]?.result;
  }
  const payload: Record<string, unknown> = {
    description: step.description ?? "",
    result_type: step.result_type ?? "",
  };
  if (step.metadata && Object.keys(step.metadata).length > 0) {
    payload.metadata = step.metadata;
  }
  return payload;
}

function buildJuliaToolError(step: {
  status?: string;
  description?: string;
  observations: Array<{ success: boolean; error: string }>;
}): string | undefined {
  const failedObservation = step.observations.find((entry) => !entry.success);
  if (failedObservation?.error) {
    return failedObservation.error;
  }
  if ((step.status ?? "").trim().toLowerCase() === "failed") {
    return step.description ?? "";
  }
  return undefined;
}

function dataUrlToBase64(value: string): { mediaType: string; base64: string } {
  const match = value.match(/^data:([^;,]+)?;base64,(.+)$/);
  if (!match) {
    throw new Error("Failed to encode drawing.");
  }
  return {
    mediaType: match[1] || "application/octet-stream",
    base64: match[2],
  };
}

function formatDisplayTime(value: number): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
      hour: "numeric",
      minute: "2-digit",
    }).format(value);
  } catch {
    return "";
  }
}

function toDisplayAgentLabel(agent: unknown): string {
  const raw = typeof agent === "string" ? agent.trim() : "";
  if (!raw) return "OpenCode";
  return raw.charAt(0).toUpperCase() + raw.slice(1);
}

function getMessageRoleLabel(record: DisplayRecord): string {
  const message = record.message;
  const openCodeAgent =
    typeof message === "object" &&
    message !== null &&
    "agent" in message &&
    typeof message.agent === "string"
      ? message.agent
      : "";
  switch (message.role) {
    case "user":
      return "Me";
    case "assistant":
      return record.source === "julia" ? "Forge" : toDisplayAgentLabel(openCodeAgent);
    default:
      return record.source === "julia" ? "System" : "OpenCode";
  }
}

function getMessageRoleClassName(message: Message): string {
  switch (message.role) {
    case "user":
      return "workspace-message-card--user";
    case "assistant":
      return "workspace-message-card--assistant";
    default:
      return "workspace-message-card--system";
  }
}

function filterTranscriptAnnotations(
  annotations?: Record<string, unknown>[],
): Record<string, unknown>[] | undefined {
  if (!Array.isArray(annotations) || annotations.length === 0) {
    return undefined;
  }
  const hasInteractionCanvas = annotations.some(
    (annotation) =>
      typeof annotation === "object" &&
      annotation !== null &&
      !Array.isArray(annotation) &&
      annotation.schema === "response_interaction_v1",
  );
  const filtered = annotations.filter((annotation) => {
    if (annotation.schema === "response_interaction_v1") {
      return false;
    }
    if (
      hasInteractionCanvas &&
      (
        annotation._type === "selection_state" ||
        "proposal_selection" in annotation ||
        "execution_scope" in annotation
      )
    ) {
      return false;
    }
    return true;
  });
  return filtered.length > 0 ? filtered : undefined;
}



export function AgentChatPanel({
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
    },
    setContextOpen,
    setInteractionFileRequest,
    setInteractionProgramRequest,
    setResourceSubTab,
    setSidebarOpen,
    setSidebarTab,
    setStoreOverlayOpen,
  } = useWorkspaceState();

  const [providerDialogDismissed, setProviderDialogDismissed] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [showReasoning, setShowReasoning] = useState(true);
  const [thinkingDisplay, setThinkingDisplay] = useState<ThinkingDisplayMode>("collapsible");
  const [showToolDetails, setShowToolDetails] = useState(true);
  const [governedProgressPreference, setGovernedProgressPreference] = useState(false);
  const [showFollowUpPrompt, setShowFollowUpPrompt] = useState(true);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("dynamic_both");
  const [defaultQueryMode, setDefaultQueryMode] = useState<QueryMode>("forge_choose");
  const [queryModeOverride, setQueryModeOverride] = useState<QueryMode | null>(null);
  const [activeInteraction, setActiveInteraction] = useState<ResponseInteractionCanvas | null>(null);
  const [savedChatMemoryEntries, setSavedChatMemoryEntries] = useState<SavedChatMemoryEntry[]>([]);

  /* Phase 5: track the most recent active canvas for continuation binding */
  const lastCanvasRef = useRef<ResponseInteractionCanvas | null>(null);

  const {
    state: opencode,
    sendCommand,
    sendShell,
    searchFiles,
    createSession,
    shareSession,
    unshareSession,
    summarizeSession,
    abortSession,
    revertSession,
    unrevertSession,
    setCurrentAgent,
    setCurrentModel,
    setCurrentVariant,
  } = useOpenCodeContext();

  const juliaAgent = useAgent({
    projectId: currentProjectId,
    sessionId: opencode.session?.id,
  });
  const juliaModelSelection = useMemo(
    () => resolveJuLiaModelSelection(opencode.currentModel || ""),
    [opencode.currentModel],
  );
  const activeQueryMode = queryModeOverride ?? defaultQueryMode;
  const showGovernedProgress = governedProgressPreference;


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
        return buildSyntheticJuliaMessage(entry.id, entry.role, entry.text, toTimestampMs(entry.createdAt), entry.annotations, extraParts, "julia");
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

    const openCodeRecords: DisplayRecord[] = opencode.messages.map((message) => ({
      id: message.id,
      createdAtMs: Number(message.time?.created ?? Date.now()),
      source: "opencode",
      message,
      parts: opencode.parts.get(message.id) || [],
    }));
    return [...juliaRecords, ...openCodeRecords].sort((left, right) => {
      if (left.createdAtMs === right.createdAtMs) {
        return left.id.localeCompare(right.id);
      }
      return left.createdAtMs - right.createdAtMs;
    });
  }, [juliaAgent.messages, juliaAgent.steps, opencode.messages, opencode.parts]);

  useEffect(() => {
    for (let index = juliaAgent.messages.length - 1; index >= 0; index -= 1) {
      const message = juliaAgent.messages[index];
      if (message?.role !== "assistant") {
        continue;
      }
      const annotations = message.annotations;
      if (!Array.isArray(annotations)) {
        setActiveInteraction(null);
        return;
      }
      const canvas = annotations.find(
        (annotation) =>
          typeof annotation === "object" &&
          annotation !== null &&
          !Array.isArray(annotation) &&
          annotation.schema === "response_interaction_v1",
      );
      setActiveInteraction(canvas ? (canvas as unknown as ResponseInteractionCanvas) : null);
      return;
    }
    setActiveInteraction(null);
  }, [juliaAgent.messages]);

  useEffect(() => {
    lastCanvasRef.current = activeInteraction;
  }, [activeInteraction]);

  useEffect(() => {
    setSavedChatMemoryEntries([]);
  }, [currentProjectId, opencode.session?.id]);

  const chatMemoryNotes = useMemo(
    () => savedChatMemoryEntries.map((entry) => entry.text),
    [savedChatMemoryEntries],
  );

  const getSavedChatMemoryNotesForMessage = useCallback((messageId: string) => {
    return savedChatMemoryEntries
      .filter((entry) => entry.messageId === messageId)
      .map((entry) => entry.text);
  }, [savedChatMemoryEntries]);

  useEffect(() => {
    const handleOpenFile = (event: Event) => {
      const detail = (event as CustomEvent<{ path?: unknown }>).detail;
      const path = String(detail?.path ?? "").trim();
      if (!path) {
        return;
      }
      setContextOpen(true);
      setResourceSubTab("files");
      setInteractionFileRequest({ path, requestId: Date.now() });
    };

    const handleRunProgram = (event: Event) => {
      const detail = (event as CustomEvent<{ path?: unknown; program_id?: unknown }>).detail;
      const path = String(detail?.path ?? "").trim();
      const programId = String(detail?.program_id ?? "").trim();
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
  const isGenerating = opencode.streaming || juliaAgent.isStreaming;
  const juliaError = submitError ?? juliaAgent.error;
  const activeError = juliaError ?? opencode.error;
  const modelOptions = useMemo(
    () => opencode.supportedModels.map((entry) => `${entry.providerID}/${entry.id}`),
    [opencode.supportedModels],
  );
  const currentChatModel = useMemo(() => {
    if (modelOptions.includes(opencode.currentModel || "")) {
      return opencode.currentModel;
    }
    return modelOptions[0] ?? "";
  }, [modelOptions, opencode.currentModel]);
  const thinkingOptions = useMemo(
    () =>
      Object.keys(
        (opencode.supportedModels.find((entry) => `${entry.providerID}/${entry.id}` === currentChatModel) as
          | { variants?: Record<string, unknown> }
          | undefined)?.variants ?? {},
      ),
    [currentChatModel, opencode.supportedModels],
  );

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
    clearDrawCanvas,
    attachDrawToQuery,
    drawLine,
  } = useDrawModal();

  const { focusedIndex, isFocusedMode, messageRefs, messagesEndRef, scrollContainerRef } = useChatKeyboardNav(
    displayRecords.map((record) => record.message),
    autoScrollEnabled,
  );

  useEffect(() => {
    return registerDrawHandler((target) => openDrawModal(target ?? "query"));
  }, [openDrawModal, registerDrawHandler]);

  const saveDrawToFiles = useCallback(() => {
    if (!currentProjectId) {
      toast.error("Select a project before saving drawings to Files.");
      return;
    }
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    canvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const file = new File([blob], `drawing-${Date.now()}.png`, { type: "image/png" });
        const dataUrl = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => {
            if (typeof reader.result === "string") {
              resolve(reader.result);
              return;
            }
            reject(new Error("Failed to encode drawing."));
          };
          reader.onerror = () => reject(reader.error ?? new Error("Failed to encode drawing."));
          reader.readAsDataURL(file);
        });
        const { mediaType, base64 } = dataUrlToBase64(dataUrl);
        await createRuntimeFile({
          project_id: currentProjectId,
          filename: file.name,
          title: file.name,
          source: "upload",
          source_tool_name: "draw_modal",
          content_base64: base64,
          media_type: mediaType,
        });
        window.dispatchEvent(
          new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, {
            detail: { projectId: currentProjectId },
          }),
        );
        toast.success("Saved drawing to Files.");
        closeDrawModal();
      } catch (cause) {
        toast.error(getErrorMessage(cause, "Failed to save drawing to Files."));
      }
    }, "image/png");
  }, [closeDrawModal, currentProjectId, drawCanvasRef]);

  const applyWorkspacePreferences = useCallback((settings: unknown) => {
    const preferences = readWorkspacePreferences(settings);
    setShowReasoning(preferences.showReasoning);
    setThinkingDisplay(preferences.thinkingDisplay);
    setShowToolDetails(preferences.showToolDetails);
    setGovernedProgressPreference(preferences.showGovernedProgress);
    setShowFollowUpPrompt(preferences.showFollowUpPrompt);
    setExecutionMode(readExecutionMode(settings));
    setDefaultQueryMode(readQueryMode(settings));
  }, []);

  const handleExecutionModeChange = useCallback(async (nextMode: ExecutionMode) => {
    const previousMode = executionMode;
    setExecutionMode(nextMode);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          tools: {
            execution_mode: nextMode,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
    } catch (cause) {
      setExecutionMode(previousMode);
      toast.error(getErrorMessage(cause, "Failed to update execution mode."));
    }
  }, [applyWorkspacePreferences, executionMode]);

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

  const openSettingsTab = useCallback(() => {
    setContextOpen(true);
    setResourceSubTab("agent");
  }, [setContextOpen, setResourceSubTab]);

  const openViewsTab = useCallback(() => {
    setContextOpen(true);
    setResourceSubTab("views");
  }, [setContextOpen, setResourceSubTab]);

  const openSessionsPanel = useCallback(() => {
    setSidebarOpen(true);
    setSidebarTab("sessions");
  }, [setSidebarOpen, setSidebarTab]);

  const openStoreOverlay = useCallback(() => {
    setStoreOverlayOpen(true);
  }, [setStoreOverlayOpen]);

  useEffect(() => {
    if (opencode.models.length > 0) {
      setProviderDialogDismissed(false);
    }
  }, [opencode.models.length]);

  const cycleAgent = useCallback((direction: "next" | "prev") => {
    const available = AGENT_CYCLE_ORDER.filter((name) => opencode.agents.some((agent) => agent.name === name));
    const pool = available.length > 0 ? available : AGENT_CYCLE_ORDER;
    const currentIndex = pool.indexOf((opencode.currentAgent as (typeof pool)[number]) || "build");
    const from = currentIndex === -1 ? 0 : currentIndex;
    const delta = direction === "next" ? 1 : -1;
    const next = (from + delta + pool.length) % pool.length;
    setCurrentAgent(pool[next]);
  }, [opencode.agents, opencode.currentAgent, setCurrentAgent]);

  const handleSlashCommand = useCallback(async (rawText: string, parsedPayload?: ParsedQueryPayload | null) => {
    const parsed = parseSlashInput(rawText);
    if (!parsed) return false;

    const alias = normalizeSlashCommand(parsed.command);
    const fileParts =
      parsedPayload?.parts?.filter((part): part is Extract<OpenCodePartInput, { type: "file" }> => part.type === "file") ?? [];

    if (alias === "new") {
      const created = await createSession();
      if (currentProjectId) {
        bindSessionToProject(currentProjectId, created.id);
      }
      return true;
    }
    if (alias === "undo") {
      await revertSession();
      return true;
    }
    if (alias === "redo") {
      await unrevertSession();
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
      const model = parseModelToken(opencode.currentModel);
      if (!model) {
        setSubmitError("Select a model first to run /compact.");
        return true;
      }
      await summarizeSession(model.providerID, model.modelID);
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
    if (alias === "thinking") {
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
    if (alias === "connect" || alias === "models" || alias === "agents") {
      openSettingsTab();
      return true;
    }
    if (alias === "sessions") {
      openSessionsPanel();
      return true;
    }
    if (alias === "themes") {
      openViewsTab();
      return true;
    }
    if (alias === "mcps" || alias === "skills" || alias === "status") {
      openStoreOverlay();
      return true;
    }
    if (alias === "help") {
      setSubmitError(JULIA_RUNTIME_COPY.helpText);
      return true;
    }
    if (WEB_ONLY_COMMANDS.has(alias)) {
      setSubmitError(JULIA_RUNTIME_COPY.webOnlyCommand(alias));
      return true;
    }

    await sendCommand({
      command: parsed.command,
      arguments: parsed.args,
      agent: opencode.currentAgent || "build",
      model: opencode.currentModel || undefined,
      parts: fileParts,
    });
    return true;
  }, [
    applyWorkspacePreferences,
    currentProjectId,
    createSession,
    opencode.currentAgent,
    opencode.currentModel,
    openSessionsPanel,
    openSettingsTab,
    openStoreOverlay,
    openViewsTab,
    revertSession,
    sendCommand,
    showReasoning,
    shareSession,
    summarizeSession,
    showFollowUpPrompt,
    governedProgressPreference,
    thinkingDisplay,
    unshareSession,
    unrevertSession,
    showToolDetails,
  ]);

  const handleInteractionSubmit = useCallback(async (
    canvas: ResponseInteractionCanvas,
    action: InteractionAction,
    state: Record<string, unknown>,
  ) => {
    try {
      setSubmitError(null);
      const sessionId = String(canvas.session_id || opencode.session?.id || "").trim();
      if (!sessionId) {
        throw new Error("Interaction is missing a session_id.");
      }

      /* Phase 5: remember the most recent active canvas for continuation */
      lastCanvasRef.current = canvas;

      const payload = {
        session_id: sessionId,
        turn_id: canvas.turn_id || null,
        work_item_id: canvas.work_item_id || null,
        action_id: action.action_id || null,
        state,
      };
      const actionType = String(action.action_type || "").trim().toLowerCase();

      if (actionType === "continue_with_selection" || actionType === "submit_with_recommendations") {
        const response = await continueResponseInteraction(payload);
        if (response.response_interaction) {
          lastCanvasRef.current = response.response_interaction as ResponseInteractionCanvas;
        }
        setActiveInteraction(
          (response.response_interaction as ResponseInteractionCanvas | null) ?? null,
        );
        juliaAgent.ingestResponseEnvelope(response);
        return;
      }

      const response = await applyResponseInteraction(payload);
      if (response.response_interaction) {
        lastCanvasRef.current = response.response_interaction as ResponseInteractionCanvas;
      }
      setActiveInteraction(
        (response.response_interaction as ResponseInteractionCanvas | null) ?? null,
      );
    } catch (cause) {
      setSubmitError(getErrorMessage(cause, "Interaction failed."));
    }
  }, [juliaAgent, opencode.session?.id]);

  const buildActiveCanvasContinuationContext = useCallback((queryText: string): Record<string, unknown> => {
    const activeCanvas = lastCanvasRef.current;
    if (!activeCanvas?.work_item_id || !looksLikeContinuationTurn(queryText)) {
      return {};
    }
    return {
      bind_active_work_item: true,
      work_item_id: activeCanvas.work_item_id,
      ...(activeCanvas.work_item_ref ? { work_item_ref: activeCanvas.work_item_ref } : {}),
    };
  }, []);

  const handleSaveFollowUpMemory = useCallback(async (messageId: string, value: string) => {
    const messageToken = messageId.trim();
    const trimmed = value.trim();
    if (!messageToken || !trimmed) {
      return;
    }

    let created = false;
    setSavedChatMemoryEntries((current) => {
      if (current.some((entry) => entry.messageId === messageToken && entry.text === trimmed)) {
        return current;
      }
      created = true;
      return [...current, { messageId: messageToken, text: trimmed }];
    });
    toast.success(created ? "Saved in this chat memory." : "Already saved in this chat memory.");
  }, []);

  const handleClearFollowUpMemory = useCallback((messageId: string) => {
    const messageToken = messageId.trim();
    if (!messageToken) {
      return;
    }
    setSavedChatMemoryEntries((current) => {
      if (!current.some((entry) => entry.messageId === messageToken)) {
        return current;
      }
      toast.success("Cleared saved chat memory.");
      return current.filter((entry) => entry.messageId !== messageToken);
    });
  }, []);

  const handleDeleteFollowUpMemory = useCallback((messageId: string, index: number) => {
    const messageToken = messageId.trim();
    if (!messageToken || index < 0) {
      return;
    }
    setSavedChatMemoryEntries((current) => {
      let matchedIndex = -1;
      const next = current.filter((entry) => {
        if (entry.messageId !== messageToken) {
          return true;
        }
        matchedIndex += 1;
        return matchedIndex !== index;
      });
      if (next.length !== current.length) {
        toast.success("Removed saved chat memory.");
      }
      return next;
    });
  }, []);

  const handleSubmit = useCallback(
    async (value: string, options?: { followUpMessageId?: string | null }) => {
      const parsedPayload = parseStructuredQueryPayload(value);
      const structuredText = parsedPayload?.text?.trim() ?? "";
      const rawText = value.trim();
      const text = structuredText || rawText;
      const outboundParts =
        parsedPayload && Array.isArray(parsedPayload.parts) && parsedPayload.parts.length > 0
          ? parsedPayload.parts
          : [{ type: "text" as const, text }];
      if (!text && outboundParts.length === 0) return;

      setSubmitError(null);

      try {
        if (text.startsWith("/") && await handleSlashCommand(text, parsedPayload)) {
          return;
        }

        if (text.startsWith("!")) {
          if (!opencode.connected) {
            setSubmitError(JULIA_RUNTIME_COPY.shellOffline);
            return;
          }
          const model = parseModelToken(opencode.currentModel);
          const agent = opencode.currentAgent || "build";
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
          setSubmitError("Forge is offline. Ensure the Forge backend is running and refresh the workspace.");
          return;
        }

        if (!juliaModelSelection) {
          setSubmitError(JULIA_RUNTIME_COPY.chatModelRequired);
          return;
        }

        if (!juliaModelSelection.supported) {
          setSubmitError(juliaModelSelection.warning ?? JULIA_RUNTIME_COPY.chatModelRequired);
          return;
        }

        setActiveInteraction(null);
        const followUpMessageId = String(options?.followUpMessageId ?? "").trim();
        const chatMemoryContext =
          chatMemoryNotes.length > 0 || followUpMessageId
            ? {
                session_overrides: {
                  ...(chatMemoryNotes.length > 0
                    ? { chat_memory_notes: chatMemoryNotes }
                    : {}),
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
        juliaAgent.sendQuery(
          text,
          buildJuLiaAgentContext(
            parsedPayload,
            opencode.currentModel || "",
            executionMode,
            activeQueryMode,
            {
              ...buildActiveCanvasContinuationContext(text),
              ...chatMemoryContext,
            },
          ),
        );
      } catch (cause) {
        setSubmitError(getErrorMessage(cause, "Failed to send request."));
      }
    },
    [
      handleSlashCommand,
      juliaAgent,
      juliaModelSelection,
      opencode.connected,
      opencode.currentAgent,
      opencode.currentModel,
      buildActiveCanvasContinuationContext,
      activeQueryMode,
      chatMemoryNotes,
      executionMode,
      sendShell,
    ],
  );

  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape" && opencode.streaming) {
        abortSession();
      }
    };
    window.addEventListener("keydown", handleEscape);
    return () => window.removeEventListener("keydown", handleEscape);
  }, [opencode.streaming, abortSession]);

  useEffect(() => {
    return registerSubmitHandler((value) => {
      if (!value) return;
      void handleSubmit(value);
    });
  }, [handleSubmit, registerSubmitHandler]);

  if (overlayMode) {
    return (
      <div className="bg-transparent border-none p-0">
        {activeError && (
          <div className="text-[11px] text-[var(--app-error)] mb-1.5 px-1">{activeError}</div>
        )}
        <QueryBar
          enableOpenCodeAutocomplete={opencode.connected}
          inputId="workspace-overlay-query-input"
          mode={opencode.currentAgent || "build"}
          model={currentChatModel}
          thinking={opencode.currentVariant || "medium"}
          queryMode={activeQueryMode}
          executionMode={executionMode}
          modelOptions={modelOptions}
          thinkingOptions={thinkingOptions}
          queryModeOptions={QUERY_MODE_OPTIONS}
          executionModeOptions={EXECUTION_MODE_OPTIONS}
          onChangeMode={(mode) => setCurrentAgent(mode)}
          onChangeModel={(model) => setCurrentModel(model)}
          onChangeThinking={(thinking) => setCurrentVariant(thinking)}
          onChangeQueryMode={(mode) => setQueryModeOverride(mode === defaultQueryMode ? null : (mode as QueryMode))}
          onChangeExecutionMode={(mode) => void handleExecutionModeChange(mode as ExecutionMode)}
          onCycleAgent={cycleAgent}
          projectId={currentProjectId}
          submitDisabled={isGenerating}
          onSubmit={(value) => void handleSubmit(value)}
          searchFiles={opencode.connected ? searchFiles : undefined}
          activeInteraction={activeInteraction}
          onInteractionSubmit={(canvas, action, state) => void handleInteractionSubmit(canvas, action, state)}
        />
        {isGenerating && (
          <div className="flex items-center gap-2 mt-1.5 text-xs text-[var(--app-foreground-muted)]">
            <div className="flex gap-1 animate-pulse">
              <span className="w-1.5 h-1.5 bg-[var(--app-accent)] rounded-full" />
              <span className="w-1.5 h-1.5 bg-[var(--app-accent)] rounded-full delay-75" />
              <span className="w-1.5 h-1.5 bg-[var(--app-accent)] rounded-full delay-150" />
            </div>
            <span>Generating…</span>
          </div>
        )}
      </div>
    );
  }

  const showProviderSetupDialog =
    opencode.connected && opencode.needsProviderSetup && !providerDialogDismissed;

  const juliaModelWarning =
    juliaModelSelection?.supported === false
      ? (juliaModelSelection.warning ?? JULIA_RUNTIME_COPY.chatModelRequired)
      : null;
  const generatingDetail = opencode.streaming
    ? JULIA_RUNTIME_COPY.runtimeGeneratingDetail
    : (juliaAgent.statusText || JULIA_RUNTIME_COPY.agentAnalyzingDetail);
  const alerts = [
    projectLoading ? { key: "project-loading", tone: "info", text: "Loading the selected project into the workspace." } : null,
    workspaceError ? { key: "workspace-error", tone: "error", text: workspaceError } : null,
    juliaModelWarning
      ? { key: "julia-model-warning", tone: "error", text: juliaModelWarning }
      : null,
    activeError && activeError !== juliaModelWarning
      ? { key: "agent-error", tone: "error", text: activeError }
      : null,
  ].filter((entry): entry is { key: string; tone: "info" | "error"; text: string } => Boolean(entry));

  return (
    <div className="workspace-chat-shell">
      <PermissionDialog />

      {showProviderSetupDialog && (
        <ProviderSetupDialog
          onDismiss={() => setProviderDialogDismissed(true)}
          onOpenSettings={() => {
            openSettingsTab();
            setProviderDialogDismissed(true);
          }}
        />
      )}

      <div className="workspace-chat-frame">
        <section
          className="workspace-transcript"
          data-keyboard-scroll="true"
          ref={scrollContainerRef}
          tabIndex={0}
        >
          {hasConversation ? (
            <div className="workspace-message-list">
              {displayRecords.map((record, index) => {
                const isFocused = isFocusedMode && focusedIndex === index;
                const isDimmed =
                  isFocusedMode && focusedIndex !== null && focusedIndex !== index;
                return (
                  <div
                    ref={(el) => {
                      messageRefs.current[index] = el;
                    }}
                    className={`workspace-message-card ${getMessageRoleClassName(record.message)}${isFocused ? " workspace-message-card--focused" : ""}`}
                    style={{ opacity: isDimmed ? 0.3 : 1 }}
                    key={record.id}
                  >
                    <div className="workspace-message-card__meta">
                      <span className="workspace-message-card__author">
                        {getMessageRoleLabel(record)}
                      </span>
                      <span className="workspace-message-card__time">
                        {formatDisplayTime(record.createdAtMs)}
                      </span>
                    </div>
                    <MessageRenderer
                      message={record.message}
                      parts={record.parts}
                      annotations={filterTranscriptAnnotations(record.annotations)}
                      showReasoning={showReasoning}
                      thinkingDisplay={thinkingDisplay}
                      showToolDetails={showToolDetails}
                      showGovernedProgress={showGovernedProgress}
                      onInteractionSubmit={handleInteractionSubmit}
                      onProposalApproved={() => {
                        setActiveInteraction(null);
                        juliaAgent.sendQuery(
                          "Continue",
                          buildJuLiaAgentContext(
                            null,
                            opencode.currentModel || "",
                            executionMode,
                            activeQueryMode,
                            buildActiveCanvasContinuationContext("Continue"),
                          ),
                        );
                      }}
                    />
                    {/* Follow-up bar on every assistant response when enabled */}
                    {showFollowUpPrompt && record.message.role === "assistant" && !isGenerating && (
                      <div className="workspace-message-card__followup">
                        <FollowUpBar
                          messageId={record.id}
                          savedChatMemoryNotes={getSavedChatMemoryNotesForMessage(record.id)}
                          onClearSaved={(messageId) => handleClearFollowUpMemory(messageId)}
                          onDeleteSaved={(messageId, index) => handleDeleteFollowUpMemory(messageId, index)}
                          onSave={(messageId, text) => void handleSaveFollowUpMemory(messageId, text)}
                          onSubmit={(messageId, text) =>
                            void handleSubmit(text, { followUpMessageId: messageId })
                          }
                        />
                      </div>
                    )}
                  </div>
                );
              })}
              <div ref={messagesEndRef} />
            </div>
          ) : null}
        </section>
        <div className="workspace-chat-dock">
          {isGenerating && (
            <div className="workspace-chat-dock__meta">
              <div className="workspace-chat-live workspace-chat-live--busy" aria-live="polite">
                <span className="workspace-chat-live__signal" aria-hidden="true">
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--one" />
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--two" />
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--three" />
                </span>
                <div className="workspace-chat-live__copy">
                  <span className="workspace-chat-live__heading">Generating</span>
                  <span className="workspace-chat-live__detail">{generatingDetail}</span>
                </div>
                {opencode.streaming && (
                  <button
                    type="button"
                    className="workspace-chat-live__abort"
                    onClick={() => {
                      void abortSession();
                    }}
                  >
                    Abort
                  </button>
                )}
              </div>
            </div>
          )}

          {alerts.length > 0 && (
            <div className="workspace-command-deck__alerts">
              {alerts.map((alert) => (
                <div
                  key={alert.key}
                  className={`workspace-chat-alert workspace-chat-alert--${alert.tone}`}
                  role={alert.tone === "error" ? "alert" : "status"}
                >
                  {alert.text}
                </div>
              ))}
            </div>
          )}


          <div className="workspace-command-deck__composer">
            <QueryBar
              enableOpenCodeAutocomplete={opencode.connected}
              inputId="workspace-query-input"
              mode={opencode.currentAgent || "build"}
              model={currentChatModel}
              thinking={opencode.currentVariant || "medium"}
              queryMode={activeQueryMode}
              executionMode={executionMode}
              modelOptions={modelOptions}
              thinkingOptions={thinkingOptions}
              queryModeOptions={QUERY_MODE_OPTIONS}
              executionModeOptions={EXECUTION_MODE_OPTIONS}
              onChangeMode={(mode) => setCurrentAgent(mode)}
              onChangeModel={(model) => setCurrentModel(model)}
              onChangeThinking={(thinking) => setCurrentVariant(thinking)}
              onChangeQueryMode={(mode) => setQueryModeOverride(mode === defaultQueryMode ? null : (mode as QueryMode))}
              onChangeExecutionMode={(mode) => void handleExecutionModeChange(mode as ExecutionMode)}
              onCycleAgent={cycleAgent}
              projectId={currentProjectId}
              submitDisabled={isGenerating}
              onSubmit={(value) => void handleSubmit(value)}
              onDraw={openDrawModal}
              searchFiles={opencode.connected ? searchFiles : undefined}
              showModeTabs={true}
              activeInteraction={activeInteraction}
              onInteractionSubmit={(canvas, action, state) => void handleInteractionSubmit(canvas, action, state)}
            />
          </div>
        </div>
      </div>

      {showDrawModal && (
        <DrawModal
          onClose={closeDrawModal}
          drawTarget={drawTarget}
          drawModalRef={drawModalRef}
          drawCloseButtonRef={drawCloseButtonRef}
          drawCanvasRef={drawCanvasRef}
          clearDrawCanvas={clearDrawCanvas}
          attachDrawToQuery={attachDrawToQuery}
          saveDrawToFiles={saveDrawToFiles}
          drawingRef={drawingRef}
          drawLastPointRef={drawLastPointRef}
          drawLine={drawLine}
        />
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Follow-Up Bar — inline response input on last assistant message    */
/* ------------------------------------------------------------------ */

function FollowUpBar({
  messageId,
  savedChatMemoryNotes,
  onClearSaved,
  onDeleteSaved,
  onSave,
  onSubmit,
}: {
  messageId: string;
  savedChatMemoryNotes: string[];
  onClearSaved: (messageId: string) => void;
  onDeleteSaved: (messageId: string, index: number) => void;
  onSave: (messageId: string, text: string) => Promise<void> | void;
  onSubmit: (messageId: string, text: string) => void;
}) {
  const [text, setText] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [saving, setSaving] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const saveButtonRef = useRef<HTMLButtonElement>(null);
  const submitButtonRef = useRef<HTMLButtonElement>(null);

  const handleSubmit = () => {
    const trimmed = text.trim();
    if (!trimmed) return;
    onSubmit(messageId, trimmed);
    setText("");
    setExpanded(false);
  };

  const handleSave = async () => {
    const trimmed = text.trim();
    if (!trimmed || saving) return;
    try {
      setSaving(true);
      await onSave(messageId, trimmed);
      setText("");
      requestAnimationFrame(() => inputRef.current?.focus());
    } finally {
      setSaving(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
    if (e.key === "Escape") {
      setText("");
      setExpanded(false);
      inputRef.current?.blur();
    }
    if (
      e.key === "ArrowRight" &&
      (e.currentTarget.selectionStart ?? 0) === text.length &&
      (e.currentTarget.selectionEnd ?? 0) === text.length
    ) {
      e.preventDefault();
      saveButtonRef.current?.focus();
    }
  };

  const handleActionKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    target: "save" | "submit",
  ) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      if (target === "save") {
        submitButtonRef.current?.focus();
      } else {
        saveButtonRef.current?.focus();
      }
      return;
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (target === "save") {
        void handleSave();
      } else {
        handleSubmit();
      }
    }
  };

  const savedSummaryLabel = savedChatMemoryNotes.length === 1
    ? "Saved in this chat"
    : `${savedChatMemoryNotes.length} saved in this chat`;

  const savedMemoryStatus = savedChatMemoryNotes.length > 0 ? (
    <>
      <span className="ric-followup__memory-pill" title={savedChatMemoryNotes.join("\n")}>
        {savedSummaryLabel}
      </span>
      <button
        type="button"
        className="ric-followup__clear"
        onClick={() => onClearSaved(messageId)}
      >
        Clear saved
      </button>
    </>
  ) : null;

  if (!expanded) {
    return (
      <div className={`ric-followup${savedMemoryStatus ? " ric-followup--collapsed" : ""}`} data-followup-message-id={messageId}>
        <button
          type="button"
          className="ric-followup__trigger"
          onClick={() => {
            setExpanded(true);
            requestAnimationFrame(() => inputRef.current?.focus());
          }}
        >
          <span className="ric-followup__trigger-icon">+</span>
          <span>Add a follow-up</span>
        </button>
        {savedMemoryStatus}
      </div>
    );
  }

  return (
    <div className="ric-followup ric-followup--expanded" data-followup-message-id={messageId}>
      <div className="ric-followup__composer">
      <input
        ref={inputRef}
        type="text"
        className="ric-followup__input"
        placeholder="Add context, ask a follow-up, or refine..."
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        autoFocus
      />
      <button
        ref={saveButtonRef}
        type="button"
        className="ric-followup__save"
        disabled={!text.trim() || saving}
        onClick={() => {
          void handleSave();
        }}
        onKeyDown={(e) => handleActionKeyDown(e, "save")}
      >
        {saving ? "Saving..." : "Save"}
      </button>
      <button
        ref={submitButtonRef}
        type="button"
        className="ric-followup__submit"
        onClick={handleSubmit}
        disabled={!text.trim()}
        onKeyDown={(e) => handleActionKeyDown(e, "submit")}
      >
        Send
      </button>
      </div>
      {savedChatMemoryNotes.length > 0 && (
        <div className="ric-followup__saved">
          <div className="ric-followup__saved-header">
            <div className="ric-followup__saved-summary">
              <span className="ric-followup__saved-title">Saved follow-ups</span>
              <span className="ric-followup__saved-count">{savedSummaryLabel}</span>
            </div>
            <button type="button" className="ric-followup__clear" onClick={() => onClearSaved(messageId)}>Clear saved</button>
          </div>
          <ul className="ric-followup__saved-list">
            {savedChatMemoryNotes.map((note, index) => (
              <li key={`${messageId}-saved-${index}`} className="ric-followup__saved-item">
                <span className="ric-followup__saved-order">{index + 1}.</span>
                <span className="ric-followup__saved-text">{note}</span>
                <button type="button" aria-label={`Delete saved follow-up ${index + 1}`} className="ric-followup__delete" onClick={() => onDeleteSaved(messageId, index)}>×</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
