import { sanitizeVisibleText, sanitizeVisibleValue } from "@/lib/publicText";
import type { ForgeIrbCanvas } from "@/types/forgeIrb";
import { normalizeForgeIrbCanvas } from "@/types/forgeIrb";

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asOptionalString(value: unknown): string | null {
  const normalized = asString(value).trim();
  return normalized || null;
}

function asStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string");
}

function asNullableNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export interface ResponseInteractionOption {
  option_id: string;
  label: string;
  value: unknown;
  description: string;
  selected: boolean;
  disabled: boolean;
  metadata: Record<string, unknown>;
}

export interface ResponseInteractionField {
  field_id: string;
  label: string;
  field_type: string;
  value: unknown;
  default: unknown;
  recommendation: unknown;
  required: boolean;
  description: string;
  placeholder: string;
  options: ResponseInteractionOption[];
  metadata: Record<string, unknown>;
}

export interface ResponseInteractionAction {
  action_id: string;
  label: string;
  action_type: string;
  prompt: string;
  state_patch: Record<string, unknown>;
  metadata: Record<string, unknown>;
}

export interface ResponseInteractionBlock {
  block_id: string;
  block_type: string;
  label: string;
  description: string;
  state_key?: string | null;
  mode: string;
  value: unknown;
  options: ResponseInteractionOption[];
  fields: ResponseInteractionField[];
  media: Record<string, unknown>;
  children: string[];
  metadata: Record<string, unknown>;
}

export interface ResponseBarView {
  schema: string;
  region: string;
  layout: Record<string, unknown>[];
  workspace_state_refs: string[];
  workspace_preview_refs: string[];
  saved_view_refs: string[];
  viewport_preview_refs: string[];
  reload_behavior: string;
  relaunch_behavior: string;
  metadata: Record<string, unknown>;
}

export interface ResponseInteractionCanvas {
  schema: string;
  canvas_id: string;
  session_id: string;
  turn_id: string;
  work_item_id?: string | null;
  work_item_ref?: string | null;
  status: string;
  title: string;
  subtitle: string;
  blocks: ResponseInteractionBlock[];
  actions: ResponseInteractionAction[];
  state: Record<string, unknown>;
  recommended_state: Record<string, unknown>;
  response_bar: ResponseBarView;
  rehydrate: Record<string, unknown>;
  metadata: Record<string, unknown>;
  interaction_phase?: "preflight" | "post_execution" | "continuation";
  updated_at: string;
}

export interface ResponseInteractionResult {
  schema?: string;
  project_id?: string | null;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  work_item_ref?: string | null;
  action_id?: string | null;
  irb?: ForgeIrbCanvas | null;
  continuation?: Record<string, unknown> | null;
  error?: Record<string, unknown> | null;
  response_interaction?: ResponseInteractionCanvas | null;
}

function normalizeResponseInteractionOption(value: unknown): ResponseInteractionOption {
  const record = asRecord(value);
  return {
    option_id: asString(record.option_id),
    label: sanitizeVisibleText(record.label),
    value: sanitizeVisibleValue(record.value),
    description: sanitizeVisibleText(record.description),
    selected: Boolean(record.selected),
    disabled: Boolean(record.disabled),
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
  };
}

function normalizeResponseInteractionField(value: unknown): ResponseInteractionField {
  const record = asRecord(value);
  return {
    field_id: asString(record.field_id),
    label: sanitizeVisibleText(record.label),
    field_type: asString(record.field_type),
    value: sanitizeVisibleValue(record.value),
    default: sanitizeVisibleValue(record.default),
    recommendation: sanitizeVisibleValue(record.recommendation),
    required: Boolean(record.required),
    description: sanitizeVisibleText(record.description),
    placeholder: sanitizeVisibleText(record.placeholder),
    options: Array.isArray(record.options) ? record.options.map(normalizeResponseInteractionOption) : [],
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
  };
}

function normalizeResponseInteractionAction(value: unknown): ResponseInteractionAction {
  const record = asRecord(value);
  return {
    action_id: asString(record.action_id),
    label: sanitizeVisibleText(record.label),
    action_type: asString(record.action_type),
    prompt: sanitizeVisibleText(record.prompt),
    state_patch: asRecord(record.state_patch),
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
  };
}

function normalizeResponseInteractionBlock(value: unknown): ResponseInteractionBlock {
  const record = asRecord(value);
  return {
    block_id: asString(record.block_id),
    block_type: asString(record.block_type),
    label: sanitizeVisibleText(record.label),
    description: sanitizeVisibleText(record.description),
    state_key: typeof record.state_key === "string" ? record.state_key : null,
    mode: asString(record.mode),
    value: sanitizeVisibleValue(record.value),
    options: Array.isArray(record.options) ? record.options.map(normalizeResponseInteractionOption) : [],
    fields: Array.isArray(record.fields) ? record.fields.map(normalizeResponseInteractionField) : [],
    media: asRecord(sanitizeVisibleValue(record.media)),
    children: asStringArray(record.children),
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
  };
}

function normalizeResponseBarView(value: unknown): ResponseBarView {
  const record = asRecord(value);
  return {
    schema: asString(record.schema),
    region: asString(record.region),
    layout: Array.isArray(record.layout) ? record.layout.map((item) => asRecord(sanitizeVisibleValue(item))) : [],
    workspace_state_refs: asStringArray(record.workspace_state_refs),
    workspace_preview_refs: asStringArray(record.workspace_preview_refs),
    saved_view_refs: asStringArray(record.saved_view_refs),
    viewport_preview_refs: asStringArray(record.viewport_preview_refs),
    reload_behavior: asString(record.reload_behavior),
    relaunch_behavior: asString(record.relaunch_behavior),
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
  };
}

export function normalizeResponseInteractionCanvas(value: unknown): ResponseInteractionCanvas | null {
  const record = asRecord(value);
  if (!record || !Object.keys(record).length) {
    return null;
  }
  return {
    schema: asString(record.schema),
    canvas_id: asString(record.canvas_id),
    session_id: asString(record.session_id),
    turn_id: asString(record.turn_id),
    work_item_id: typeof record.work_item_id === "string" ? record.work_item_id : null,
    work_item_ref: typeof record.work_item_ref === "string" ? record.work_item_ref : null,
    status: asString(record.status),
    title: sanitizeVisibleText(record.title),
    subtitle: sanitizeVisibleText(record.subtitle),
    blocks: Array.isArray(record.blocks) ? record.blocks.map(normalizeResponseInteractionBlock) : [],
    actions: Array.isArray(record.actions) ? record.actions.map(normalizeResponseInteractionAction) : [],
    state: asRecord(sanitizeVisibleValue(record.state)),
    recommended_state: asRecord(sanitizeVisibleValue(record.recommended_state)),
    response_bar: normalizeResponseBarView(record.response_bar),
    rehydrate: asRecord(sanitizeVisibleValue(record.rehydrate)),
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
    interaction_phase:
      record.interaction_phase === "preflight" ||
      record.interaction_phase === "post_execution" ||
      record.interaction_phase === "continuation"
        ? record.interaction_phase
        : undefined,
    updated_at: asString(record.updated_at),
  };
}

export function normalizeResponseInteractionResult(value: unknown): ResponseInteractionResult {
  const record = asRecord(value);
  const normalizedIrb = normalizeForgeIrbCanvas(sanitizeVisibleValue(record.irb));
  return {
    schema: asString(record.schema) || undefined,
    project_id: asOptionalString(record.project_id),
    session_id: asString(record.session_id),
    turn_id: typeof record.turn_id === "string" ? record.turn_id : null,
    work_item_id: typeof record.work_item_id === "string" ? record.work_item_id : null,
    work_item_ref: asOptionalString(record.work_item_ref),
    action_id: typeof record.action_id === "string" ? record.action_id : null,
    irb: normalizedIrb,
    continuation: Object.keys(asRecord(record.continuation)).length
      ? asRecord(sanitizeVisibleValue(record.continuation))
      : null,
    error: Object.keys(asRecord(record.error)).length
      ? asRecord(sanitizeVisibleValue(record.error))
      : null,
    response_interaction: normalizeResponseInteractionCanvas(record.response_interaction),
  };
}

export interface WorkItemRecord {
  schema: string;
  work_item_id: string;
  kind: string;
  title: string;
  summary: string;
  status: string;
  query_text?: string;
  content?: string;
  clarifying_questions?: string[];
  test_proposals?: Record<string, unknown>[];
  custom_tests?: Record<string, unknown>[];
  steps?: Record<string, unknown>[];
  related_context_files: string[];
  related_files: string[];
  related_tools: string[];
  related_action_ids?: string[];
  tags: string[];
  task?: WorkItemTaskPayload | null;
  irb?: ForgeIrbCanvas | null;
  response_interaction?: ResponseInteractionCanvas | null;
  project_id?: string | null;
  storage_ref: string;
  created_at: string;
  updated_at: string;
  provenance: Record<string, unknown>;
}

export interface WorkItemTaskTimelineEntry {
  event_id: string;
  event_type: string;
  status: string;
  title: string;
  detail: string;
  heading?: string;
  model_token?: string;
  task_graph_id?: string | null;
  parent_work_item_id?: string | null;
  child_work_item_id?: string | null;
  agent_id?: string | null;
  timestamp: string;
  metadata: Record<string, unknown>;
}

export interface WorkItemTaskPayload {
  is_task: boolean;
  task_status: string;
  task_heading: string;
  selected_model_token: string;
  task_graph_id?: string | null;
  parent_work_item_id?: string | null;
  delegation_timeline: WorkItemTaskTimelineEntry[];
}

export interface WorkItemsListResponse {
  count: number;
  work_items: WorkItemRecord[];
}

function normalizeWorkItemTaskTimelineEntry(value: unknown): WorkItemTaskTimelineEntry {
  const record = asRecord(value);
  return {
    event_id: asString(record.event_id),
    event_type: asString(record.event_type),
    status: asString(record.status),
    title: sanitizeVisibleText(record.title),
    detail: sanitizeVisibleText(record.detail),
    heading: asString(record.heading) || undefined,
    model_token: asString(record.model_token) || undefined,
    task_graph_id: asString(record.task_graph_id) || null,
    parent_work_item_id: asString(record.parent_work_item_id) || null,
    child_work_item_id: asString(record.child_work_item_id) || null,
    agent_id: asString(record.agent_id) || null,
    timestamp: asString(record.timestamp),
    metadata: asRecord(sanitizeVisibleValue(record.metadata)),
  };
}

function normalizeWorkItemTask(value: unknown): WorkItemTaskPayload | null {
  const record = asRecord(value);
  if (!record || !Object.keys(record).length) {
    return null;
  }
  return {
    is_task: Boolean(record.is_task),
    task_status: asString(record.task_status),
    task_heading: sanitizeVisibleText(record.task_heading),
    selected_model_token: asString(record.selected_model_token),
    task_graph_id: asString(record.task_graph_id) || null,
    parent_work_item_id: asString(record.parent_work_item_id) || null,
    delegation_timeline: Array.isArray(record.delegation_timeline)
      ? record.delegation_timeline.map(normalizeWorkItemTaskTimelineEntry)
      : [],
  };
}

export function normalizeWorkItemRecord(value: unknown): WorkItemRecord {
  const record = asRecord(value);
  const relatedContextFiles = asStringArray(record.related_context_files).length
    ? asStringArray(record.related_context_files)
    : asStringArray(record.related_visions).length
      ? asStringArray(record.related_visions)
      : asStringArray(record.related_vision_ids);
  const relatedFiles = asStringArray(record.related_files).length
    ? asStringArray(record.related_files)
    : asStringArray(record.related_file_ids);
  const relatedTools = asStringArray(record.related_tools).length
    ? asStringArray(record.related_tools)
    : asStringArray(record.related_tool_ids);
  const content = asString(record.content);
  return {
    schema: asString(record.schema),
    work_item_id: asString(record.work_item_id),
    kind: asString(record.kind),
    title: asString(record.title),
    summary: asString(record.summary) || content,
    status: asString(record.status),
    query_text: asString(record.query_text),
    content,
    clarifying_questions: asStringArray(record.clarifying_questions),
    test_proposals: Array.isArray(record.test_proposals) ? record.test_proposals.map(asRecord) : [],
    custom_tests: Array.isArray(record.custom_tests) ? record.custom_tests.map(asRecord) : [],
    steps: Array.isArray(record.steps) ? record.steps.map(asRecord) : [],
    related_context_files: relatedContextFiles,
    related_files: relatedFiles,
    related_tools: relatedTools,
    related_action_ids: asStringArray(record.related_action_ids),
    tags: asStringArray(record.tags),
    task: normalizeWorkItemTask(record.task),
    irb:
      normalizeForgeIrbCanvas(sanitizeVisibleValue(record.irb)) ??
      normalizeForgeIrbCanvas(sanitizeVisibleValue(record.response_interaction)),
    response_interaction: normalizeResponseInteractionCanvas(record.response_interaction),
    project_id: asOptionalString(record.project_id),
    storage_ref: asString(record.storage_ref),
    created_at: asString(record.created_at),
    updated_at: asString(record.updated_at),
    provenance: asRecord(record.provenance),
  };
}

export interface ActionLogRecord {
  schema: string;
  action_id: string;
  tool_name: string;
  tool_type: string;
  action_type: string;
  status: string;
  input_summary?: string;
  input_summary_text?: string;
  output_summary?: string;
  output_summary_text?: string;
  object_type?: string;
  output_type: string;
  storage_ref: string;
  cost_usd: number | null;
  duration_ms: number | null;
  created_at: string;
  provenance: Record<string, unknown>;
  error?: string;
  truth?: {
    storage_ref?: string;
    object_type?: string;
    [key: string]: unknown;
  };
  actor_id?: string;
  durable_write?: boolean;
  durable_metadata_mutation?: boolean;
  record_refs?: string[];
  [key: string]: unknown;
}

export interface ActionLogsListResponse {
  count: number;
  actions: ActionLogRecord[];
}

export function normalizeActionLogRecord(value: unknown): ActionLogRecord {
  const record = asRecord(value);
  const truthRecord =
    typeof record.truth === "object" && record.truth !== null ? asRecord(record.truth) : undefined;
  return {
    schema: asString(record.schema),
    action_id: asString(record.action_id),
    tool_name: asString(record.tool_name),
    tool_type: asString(record.tool_type),
    action_type: asString(record.action_type),
    status: asString(record.status),
    input_summary: typeof record.input_summary === "string" ? record.input_summary : undefined,
    input_summary_text: typeof record.input_summary_text === "string" ? record.input_summary_text : asString(record.input_summary),
    output_summary: typeof record.output_summary === "string" ? record.output_summary : undefined,
    output_summary_text: typeof record.output_summary_text === "string" ? record.output_summary_text : asString(record.output_summary),
    object_type:
      typeof record.object_type === "string"
        ? record.object_type
        : typeof truthRecord?.object_type === "string"
          ? truthRecord.object_type
          : undefined,
    output_type: asString(record.output_type),
    storage_ref: asString(record.storage_ref),
    cost_usd: asNullableNumber(record.cost_usd),
    duration_ms: asNullableNumber(record.duration_ms),
    created_at: asString(record.created_at),
    provenance: asRecord(record.provenance),
    error: typeof record.error === "string" ? record.error : undefined,
    truth: truthRecord,
    actor_id: typeof record.actor_id === "string" ? record.actor_id : undefined,
    durable_write: Boolean(record.durable_write),
    durable_metadata_mutation: Boolean(record.durable_metadata_mutation),
    record_refs: Array.isArray(record.record_refs) ? record.record_refs.map(String) : [],
  };
}
