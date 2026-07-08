"use client";

import { JULIA_RUNTIME_COPY, isJuLiaCompatibleModel, parseModelToken } from "@/lib/juliaRuntime";
import type { OpenCodePartInput } from "@/hooks/useOpenCode";
import type { Message, Part } from "@/types/opencode";

import {
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
} from "../WorkspaceEventContexts";

export interface ParsedQueryPayload {
  text: string;
  parts: OpenCodePartInput[];
  references: Array<{
    trigger: "@" | "#";
    kind: "file" | "tool";
    token: string;
    label?: string;
  }>;
}

export interface DisplayRecord {
  id: string;
  createdAtMs: number;
  source: "julia" | "opencode";
  message: Message;
  parts: Part[];
  annotations?: Record<string, unknown>[];
}

export interface SavedChatMemoryEntry {
  id: string;
  messageId: string;
  text: string;
  orderIndex: number;
  source?: Record<string, unknown> | null;
}

export interface JuLiaModelSelection {
  selectedModelToken: string;
  providerID: string;
  modelID: string;
  supported: boolean;
  agentActiveModel: string;
  warning?: string;
}

export interface TaskRoutingHeading {
  name: string;
  default_model: string;
  guidance?: string;
}

export interface MultiAgentGuildPresetInput {
  preset_id: string;
  heading: string;
  model_token: string | null;
  guidance: string | null;
  enabled: boolean;
  priority: number;
}

export interface AgentChatPanelProps {
  overlayMode?: boolean;
  isContextVisible?: boolean;
  isSidebarVisible?: boolean;
  onToggleChat?: () => void;
  onToggleContext?: () => void;
  onToggleSidebar?: () => void;
  projectLoading?: boolean;
  workspaceError?: string | null;
}

export type ThinkingDisplayMode = "collapsible" | "expanded" | "hidden";
export type CapabilityFlag = "use_existing_tools" | "create_tools" | "use_store";
export type ControlPolicy = "forge_chooses" | "i_choose";
export type ContinuationMode = "reply_once" | "checkpoint" | "until_blocked" | "objective_complete" | "nonstop";
export type AccessScope = "project" | "workspace";
export type MemoryScope = "conversation" | "project" | "workspace";
export type TaskationMode = "single_agent" | "multi_agent" | "super_multi_agent";
export type WorkMode = "build" | "plan";

const CONTINUATION_QUERY_PATTERN = /^(?:continue|go on|keep going|apply|approve|rerun|run it|do it|use (?:that|this|option|route)|option\s+\d+|choice\s+\d+|pick\s+\d+|select\s+\d+|same(?:\s+but)?|make it|change it|update it|try that|that|this|it|them|those|these)\b/i;
const CONTINUATION_PRONOUN_PATTERN = /\b(this|that|it|them|those|these)\b/i;
const CONTINUATION_VERB_PATTERN = /\b(apply|continue|use|make|change|update|keep|rerun|run|try|widen|wider|narrow|narrower|bigger|smaller|adjust|refine|shift|move)\b/i;

export const AGENT_CYCLE_ORDER = ["build", "plan"] as const;
export const WEB_ONLY_COMMANDS = new Set(["editor", "export", "exit", "quit", "q"]);
export const REMOVED_SLASH_COMMANDS = new Set([
  "agent",
  "agents",
  "connect",
  "details",
  "files",
  "followup",
  "governed",
  "help",
  "init",
  "programs",
  "provider",
  "providers",
  "redo",
  "review",
  "skills",
  "store",
  "themes",
  "tools",
  "unshare",
  "views",
]);
const SLASH_COMMAND_ALIASES: Record<string, string> = {
  clear: "new",
  continue: "sessions",
  mcp: "mcps",
  memories: "memory",
  modelpicker: "model",
  modelselect: "model",
  packages: "store",
  projectfiles: "files",
  provider: "provider",
  providers: "provider",
  q: "exit",
  quit: "exit",
  resume: "sessions",
  summarize: "compact",
  theme: "themes",
  "toggle-details": "details",
  "toggle-followup": "followup",
  "toggle-governed": "governed",
  view: "views",
};

export const ACCESS_SCOPE_OPTIONS: Array<{ value: AccessScope; label: string; description: string }> = [
  { value: "project", label: "Current Project", description: "Restricts tools and searching to files inside the current selected project only." },
  { value: "workspace", label: "All Projects", description: "Permits tool access across every project in the workspace." },
];

export const MEMORY_SCOPE_OPTIONS: Array<{ value: MemoryScope; label: string; description: string }> = [
  { value: "conversation", label: "Current Session", description: "Use only this session's active context, summaries, and saved context notes." },
  { value: "project", label: "Current Project", description: "Use this session plus memories and summaries from the current project." },
  { value: "workspace", label: "All Projects", description: "Use durable memories across projects you can access. Raw chats and saved notes from other projects stay excluded." },
];

export const CAPABILITY_SELECTION_OPTIONS: Array<{ value: CapabilityFlag; label: string; description: string }> = [
  { value: "use_existing_tools", label: "Use Existing Tools", description: "Expose existing Forge and project tools." },
  { value: "create_tools", label: "Create Tools", description: "Allow governed tool creation, update, test, delete, and use." },
  { value: "use_store", label: "Use Store", description: "Allow store/package capability discovery and install/use flows." },
];

export const CONTROL_POLICY_OPTIONS: Array<{ value: ControlPolicy; label: string; description: string }> = [
  { value: "forge_chooses", label: "Forge Chooses", description: "Forge proceeds through safe next actions under the selected capabilities." },
  { value: "i_choose", label: "I Choose", description: "Forge surfaces meaningful choices and waits for your selection." },
];

export const CONTINUATION_MODE_OPTIONS: Array<{ value: ContinuationMode; label: string; description: string }> = [
  { value: "reply_once", label: "Reply once", description: "Answer this turn and stop." },
  { value: "checkpoint", label: "Continue to checkpoint", description: "Continue until a natural checkpoint is reached." },
  { value: "until_blocked", label: "Continue until blocked", description: "Keep working until governance, missing info, or an error blocks progress." },
  { value: "objective_complete", label: "Continue until objective complete", description: "Continue until the requested objective is met." },
  { value: "nonstop", label: "Nonstop", description: "Run a governed recursive loop until paused, stopped, blocked, or budget-limited." },
];

export const TASKATION_MODE_OPTIONS: Array<{ value: TaskationMode; label: string; description: string; disabled?: boolean }> = [
  { value: "single_agent", label: "Single Agent", description: "One owner agent directly owns the work." },
  { value: "multi_agent", label: "Multi Agent", description: "One owner can dynamically allocate child agents." },
  { value: "super_multi_agent", label: "Super Multi Agent", description: "Recursive governed ownership with command-governed sub-owners." },
];

const TASKATION_MODE_VALUES = new Set<TaskationMode>(
  TASKATION_MODE_OPTIONS.map((option) => option.value),
);

export function toTimestampMs(value: string): number {
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : Date.now();
}

export function buildSyntheticJuliaMessage(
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

export function resolveJuLiaModelSelection(modelToken: string): JuLiaModelSelection | null {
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

export function buildJuLiaAgentContext(
  parsedPayload: ParsedQueryPayload | null,
  selectedModelToken: string,
  workMode: WorkMode,
  capabilitySelection: CapabilityFlag[],
  controlPolicy: ControlPolicy,
  continuationMode: ContinuationMode,
  accessScope: AccessScope,
  memoryScope: MemoryScope,
  taskationMode: TaskationMode,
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
  sessionOverrides.work_mode = workMode;
  sessionOverrides.agent_mode = workMode;
  sessionOverrides.capability_selection = normalizeCapabilitySelection(capabilitySelection);
  sessionOverrides.control_policy = normalizeControlPolicy(controlPolicy);
  sessionOverrides.continuation_mode = normalizeContinuationMode(continuationMode);
  sessionOverrides.access_scope = accessScope;
  sessionOverrides.memory_scope = memoryScope;
  sessionOverrides.taskation_mode = normalizeTaskationMode(taskationMode);
  context.work_mode = workMode;
  context.agent_mode = workMode;
  context.capability_selection = normalizeCapabilitySelection(capabilitySelection);
  context.control_policy = normalizeControlPolicy(controlPolicy);
  context.continuation_mode = normalizeContinuationMode(continuationMode);
  context.access_scope = accessScope;
  context.memory_scope = memoryScope;
  context.taskation_mode = normalizeTaskationMode(taskationMode);
  if (selection?.agentActiveModel) {
    context.agent_active_model = selection.agentActiveModel;
  }
  if (Object.keys(sessionOverrides).length > 0) {
    context.session_overrides = sessionOverrides;
  }

  const fileParts = Array.isArray(parsedPayload?.parts)
    ? parsedPayload.parts.filter((part) => part.type === "file")
    : [];
  const references = Array.isArray(parsedPayload?.references) ? parsedPayload.references : [];
  const fileReferences = references.filter((reference) => reference.trigger === "@");
  const toolReferences = references.filter((reference) => reference.trigger === "#");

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
  const selectedToolIds = dedupeStrings([
    ...stringList(context.selected_tool_ids),
    ...toolReferences.map((reference) => String(reference.token ?? "").trim()).filter(Boolean),
  ]);
  const selectedFileRefs = dedupeStrings([
    ...stringList(context.selected_file_refs),
    ...attachmentPaths,
    ...referencedPaths,
  ]);
  const selectedProgramRefs = stringList(context.selected_program_refs);
  const multiAgentGuildPresets = normalizeMultiAgentGuildPresets(
    context.multi_agent_guild_presets ?? sessionOverrides.multi_agent_guild_presets,
  );

  context.selected_file_refs = selectedFileRefs;
  context.selected_tool_ids = selectedToolIds;
  context.selected_program_refs = selectedProgramRefs;
  if (multiAgentGuildPresets.length > 0) {
    context.multi_agent_guild_presets = multiAgentGuildPresets;
    sessionOverrides.multi_agent_guild_presets = multiAgentGuildPresets;
  }
  context.captured_turn_context = {
    schema: "forge_captured_turn_context_v1",
    project_id: stringValue(context.project_id) || null,
    session_id: stringValue(context.session_id) || null,
    selected_model_token: selection?.selectedModelToken ?? selectedModelToken.trim(),
    work_mode: workMode,
    agent_mode: workMode,
    taskation_mode: normalizeTaskationMode(taskationMode),
    capability_selection: normalizeCapabilitySelection(capabilitySelection),
    continuation_mode: normalizeContinuationMode(continuationMode),
    control_policy: normalizeControlPolicy(controlPolicy),
    access_scope: accessScope,
    memory_scope: memoryScope,
    selected_file_refs: selectedFileRefs,
    selected_tool_ids: selectedToolIds,
    selected_program_refs: selectedProgramRefs,
    active_work_item_id: stringValue(context.active_work_item_id ?? context.work_item_id) || null,
    irb_state: recordValue(context.irb_state ?? context.response_interaction_state),
    response_interaction_state: recordValue(context.response_interaction_state),
  };
  if (multiAgentGuildPresets.length > 0) {
    (context.captured_turn_context as Record<string, unknown>).multi_agent_guild_presets = multiAgentGuildPresets;
  }

  if (fileParts.length === 0 && fileReferences.length === 0 && toolReferences.length === 0) {
    return context;
  }

  return {
    ...context,
    attachment_paths: [...attachmentPaths, ...referencedPaths],
    attachment_parts: attachmentParts,
    attached_context_items: fileParts.length + fileReferences.length,
    attached_files_count: fileParts.length + fileReferences.length,
    has_images: hasImages,
  };
}

function stringValue(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const seen = new Set<string>();
  const rows: string[] = [];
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

function dedupeStrings(values: string[]): string[] {
  const seen = new Set<string>();
  const rows: string[] = [];
  for (const value of values) {
    const token = value.trim();
    if (!token || seen.has(token)) {
      continue;
    }
    seen.add(token);
    rows.push(token);
  }
  return rows;
}

function recordValue(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? { ...(value as Record<string, unknown>) }
    : null;
}

export function normalizeTaskationMode(value: unknown): TaskationMode {
  const raw = String(value ?? "").trim().toLowerCase();
  const token = (raw === "agent"
    ? "single_agent"
    : raw === "advanced_multi_agent"
      ? "multi_agent"
      : raw) as TaskationMode;
  return TASKATION_MODE_VALUES.has(token) ? token : "single_agent";
}

export function normalizeControlPolicy(value: unknown): ControlPolicy {
  const raw = String(value ?? "").trim().toLowerCase();
  const token = raw === "forge_choose" || raw === "agent_choose"
    ? "forge_chooses"
    : raw === "user_choose"
      ? "i_choose"
      : raw;
  return token === "i_choose" ? "i_choose" : "forge_chooses";
}

export function normalizeContinuationMode(value: unknown): ContinuationMode {
  const raw = String(value ?? "").trim().toLowerCase();
  if (raw === "checkpoint" || raw === "until_blocked" || raw === "objective_complete" || raw === "nonstop") {
    return raw;
  }
  return "reply_once";
}

export function normalizeCapabilitySelection(value: unknown): CapabilityFlag[] {
  if (typeof value === "string") {
    const token = value.trim().toLowerCase();
    if (!token) {
      return [];
    }
    if (token === "local_files") {
      return ["use_existing_tools"];
    }
    if (token === "dynamic_both" || token === "ai_tool_live_creation" || token === "local_live") {
      return ["use_existing_tools", "create_tools"];
    }
  }
  if (!Array.isArray(value)) {
    return ["use_existing_tools", "create_tools"];
  }
  if (value.length === 0) {
    return [];
  }
  const values = value;
  const seen = new Set<CapabilityFlag>();
  const rows: CapabilityFlag[] = [];
  for (const item of values) {
    const token = String(item ?? "").trim().toLowerCase() as CapabilityFlag;
    if (
      (token === "use_existing_tools" || token === "create_tools" || token === "use_store") &&
      !seen.has(token)
    ) {
      seen.add(token);
      rows.push(token);
    }
  }
  return rows.length > 0 ? rows : ["use_existing_tools", "create_tools"];
}

export function looksLikeContinuationTurn(value: string): boolean {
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

export function parseStructuredQueryPayload(value: string): ParsedQueryPayload | null {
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

export function parseSlashInput(text: string): { command: string; args: string } | null {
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

export function normalizeSlashCommand(command: string): string {
  const token = command.trim().toLowerCase();
  return SLASH_COMMAND_ALIASES[token] ?? token;
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function getAtPath(source: unknown, path: string): unknown {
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

export function resolveThinkingDisplayMode(value: unknown): ThinkingDisplayMode {
  return value === "expanded" || value === "hidden" ? value : "collapsible";
}

export function readWorkspacePreferences(settings: unknown): {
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

export function readCapabilitySelection(settings: unknown): CapabilityFlag[] {
  const current = getAtPath(settings, "plugin.tools.capability_selection");
  if (Array.isArray(current)) {
    return normalizeCapabilitySelection(current);
  }
  return normalizeCapabilitySelection(getAtPath(settings, "plugin.tools.execution_mode"));
}

export function readControlPolicy(settings: unknown): ControlPolicy {
  return normalizeControlPolicy(
    getAtPath(settings, "plugin.loop.control_policy") ?? getAtPath(settings, "plugin.loop.query_mode"),
  );
}

export function readContinuationMode(settings: unknown): ContinuationMode {
  return normalizeContinuationMode(getAtPath(settings, "plugin.loop.continuation_mode"));
}

export function readTaskRoutingHeadings(settings: unknown): TaskRoutingHeading[] {
  const value = getAtPath(settings, "plugin.loop.routing_headings");
  if (!Array.isArray(value)) {
    return [];
  }
  const rows: TaskRoutingHeading[] = [];
  const seen = new Set<string>();
  for (const item of value) {
    if (!isRecord(item)) {
      continue;
    }
    const name = String(item.name ?? "").trim();
    if (!name) {
      continue;
    }
    const key = name.toLowerCase();
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    rows.push({
      name,
      default_model: String(item.default_model ?? "").trim(),
      guidance: String(item.guidance ?? "").trim(),
    });
  }
  return rows;
}

function presetIdFromHeading(heading: string, index: number): string {
  const slug = heading
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ".")
    .replace(/^\.+|\.+$/g, "")
    .slice(0, 48);
  return `guild.${slug || "preset"}.${index + 1}`;
}

export function buildMultiAgentGuildPresets(
  headings: TaskRoutingHeading[],
): MultiAgentGuildPresetInput[] {
  const rows: MultiAgentGuildPresetInput[] = [];
  const seen = new Set<string>();
  headings.forEach((heading, index) => {
    const name = String(heading.name ?? "").trim();
    if (!name) {
      return;
    }
    const key = name.toLowerCase();
    if (seen.has(key)) {
      return;
    }
    seen.add(key);
    const modelToken = String(heading.default_model ?? "").trim();
    const guidance = String(heading.guidance ?? "").trim();
    rows.push({
      preset_id: presetIdFromHeading(name, rows.length),
      heading: name,
      model_token: modelToken || null,
      guidance: guidance || null,
      enabled: true,
      priority: rows.length + 1,
    });
  });
  return rows;
}

function normalizeMultiAgentGuildPresets(value: unknown): MultiAgentGuildPresetInput[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return buildMultiAgentGuildPresets(
    value.map((item) => {
      if (!isRecord(item)) {
        return { name: "", default_model: "" };
      }
      return {
        name: String(item.heading ?? item.name ?? "").trim(),
        default_model: String(item.model_token ?? item.model ?? item.default_model ?? "").trim(),
        guidance: String(item.guidance ?? "").trim(),
      };
    }),
  );
}

export function publishSettingsChanged(settings: Record<string, unknown>): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<SettingsChangedDetail>(SETTINGS_CHANGED_EVENT, {
      detail: { settings },
    }),
  );
}

export function mapJuliaToolStatus(status: string): string {
  const token = status.trim().toLowerCase();
  if (token === "failed") {
    return "error";
  }
  if (!token) {
    return "completed";
  }
  return token;
}

export function buildJuliaToolOutput(step: {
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

export function buildJuliaToolError(step: {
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

export function dataUrlToBase64(value: string): { mediaType: string; base64: string } {
  const match = value.match(/^data:([^;,]+)?;base64,(.+)$/);
  if (!match) {
    throw new Error("Failed to encode drawing.");
  }
  return {
    mediaType: match[1] || "application/octet-stream",
    base64: match[2],
  };
}

export function formatDisplayTime(value: number): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
      hour: "numeric",
      minute: "2-digit",
    }).format(value);
  } catch {
    return "";
  }
}

export function toDisplayAgentLabel(agent: unknown): string {
  const raw = typeof agent === "string" ? agent.trim() : "";
  if (!raw) return "OpenCode";
  return raw.charAt(0).toUpperCase() + raw.slice(1);
}

export function getMessageRoleLabel(record: DisplayRecord): string {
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

export function getMessageRoleClassName(message: Message): string {
  switch (message.role) {
    case "user":
      return "workspace-message-card--user";
    case "assistant":
      return "workspace-message-card--assistant";
    default:
      return "workspace-message-card--system";
  }
}

export function filterTranscriptAnnotations(
  annotations?: Record<string, unknown>[],
  options?: { showIrb?: boolean },
): Record<string, unknown>[] | undefined {
  if (!Array.isArray(annotations) || annotations.length === 0) {
    return undefined;
  }
  const showIrb = options?.showIrb !== false;
  const hasInteractionCanvas = annotations.some(
    (annotation) =>
      typeof annotation === "object" &&
      annotation !== null &&
      !Array.isArray(annotation) &&
      annotation.schema === "forge_irb_v2",
  );
  const filtered = annotations.filter((annotation) => {
    if (
      !showIrb &&
      typeof annotation === "object" &&
      annotation !== null &&
      !Array.isArray(annotation) &&
      (annotation.schema === "forge_irb_v2" ||
        annotation._type === "forge_irb" ||
        annotation.type === "forge_irb")
    ) {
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
