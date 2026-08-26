export type ForgeIrbSchema = "forge_irb_v2";

export type ForgeIrbMode = "forge_chooses" | "i_choose";

export type ForgeIrbStatus =
  | "waiting"
  | "open"
  | "filled"
  | "auto_submitted"
  | "submitted"
  | "continued"
  | "blocked"
  | "paused"
  | "nonstop_active";

export type ForgeIrbBlockType =
  | "text"
  | "resource"
  | "choose"
  | "toggle"
  | "configuration"
  | "tool_approval"
  | "action_truth"
  | "continuation"
  | "capability_resolution";

export type ForgeIrbActionType =
  | "apply_state"
  | "fill_with_recommendations"
  | "submit_and_continue"
  | "continue"
  | "open_resource"
  | "approve_tools"
  | "deny_tools"
  | "pause"
  | "stop"
  | "retry"
  | "verify"
  | "start_nonstop"
  | "switch_agent_mode"
  | "configure"
  | "create_tool"
  | "search_store"
  | "adjust_capabilities"
  | "use_tool";

export type ForgeIrbResourceKind = "file" | "tool" | "runnable_file" | "option";

export type ForgeIrbResourceStatus =
  | "available"
  | "planned"
  | "missing"
  | "blocked"
  | "running"
  | "completed"
  | "failed"
  | "used"
  | "suggested";

export interface ForgeIrbState {
  selected_file_refs: string[];
  selected_tool_ids: string[];
  selected_runnable_file_refs: string[];
  selected_program_refs?: string[];
  selected_resource_ids: string[];
  selected_model_token?: string | null;
  choices: Record<string, string | string[]>;
  toggles: Record<string, boolean>;
  configuration: Record<string, unknown>;
  tool_approvals: Record<string, "approved" | "denied" | "pending">;
  user_note?: string;
}

export interface ForgeIrbAction {
  action_id: string;
  action_type: ForgeIrbActionType | string;
  label: string;
  disabled?: boolean;
  primary?: boolean;
  state_patch?: Partial<ForgeIrbState>;
  resource_id?: string;
  metadata?: Record<string, unknown>;
}

export interface ForgeIrbResourceOpenTarget {
  target: "panel" | "route" | "external";
  panel?: "files" | "tools" | "programs";
  route?: string;
  file_id?: string;
  tool_id?: string;
  runnable_file_id?: string;
}

export interface ForgeIrbResourceBase {
  resource_id: string;
  kind: ForgeIrbResourceKind;
  project_id: string;
  label: string;
  subtitle?: string;
  description?: string;
  status: ForgeIrbResourceStatus;
  preview?: string;
  tags?: string[];
  open: ForgeIrbResourceOpenTarget;
  metadata?: Record<string, unknown>;
}

export interface ForgeIrbFileResource extends ForgeIrbResourceBase {
  kind: "file";
  file?: {
    file_id: string;
    title: string;
    location: string;
    media_type: string;
    size_bytes?: number;
    role?: string;
    favorite?: boolean;
    archived?: boolean;
    preview_kind: "text" | "code" | "pdf" | "image" | "binary" | "unknown";
    editable: boolean;
    content_available: boolean;
  };
}

export interface ForgeIrbToolResource extends ForgeIrbResourceBase {
  kind: "tool";
  tool?: {
    tool_id: string;
    name: string;
    category?: string;
    enabled: boolean;
    configurable: boolean;
    confirmation_rule?: string;
    risk?: "low" | "medium" | "high" | "destructive";
    user_manageable: "toggle" | "configure" | "details_only";
  };
}

export interface ForgeIrbRunnableFileResource extends ForgeIrbResourceBase {
  kind: "runnable_file";
  runnable_file?: {
    runnable_file_id: string;
    file_id: string;
    title: string;
    location: string;
    extension: ".py" | ".js" | ".mjs" | ".cjs" | ".sh" | ".bat" | ".cmd";
    runner: "python" | "node" | "shell" | "cmd";
    governed: true;
    source_editable: boolean;
    run_route: string;
  };
}

export interface ForgeIrbOptionResource extends ForgeIrbResourceBase {
  kind: "option";
  option?: {
    option_id: string;
    label: string;
    category?: string;
    configurable: boolean;
  };
}

export type ForgeIrbResource =
  | ForgeIrbFileResource
  | ForgeIrbToolResource
  | ForgeIrbRunnableFileResource
  | ForgeIrbOptionResource;

export interface ForgeIrbBlockBase {
  block_id: string;
  block_type: ForgeIrbBlockType | string;
  label?: string;
  description?: string;
  state_key?: string | null;
  required?: boolean;
  disabled?: boolean;
  metadata?: Record<string, unknown>;
}

export interface ForgeIrbTextBlock extends ForgeIrbBlockBase {
  block_type: "text";
  text?: string;
  tone?: "neutral" | "success" | "warning" | "error";
}

export interface ForgeIrbResourceBlock extends ForgeIrbBlockBase {
  block_type: "resource";
  resource_ids?: string[];
  display?: "chips" | "cards" | "list";
  allowed_kinds?: ForgeIrbResourceKind[];
  empty_text?: string;
}

export interface ForgeIrbChooseBlock extends ForgeIrbBlockBase {
  block_type: "choose";
  selection?: "single" | "multiple";
  options?: Array<{
    option_id: string;
    label: string;
    value: string;
    description?: string;
    disabled?: boolean;
    resource_ids?: string[];
    metadata?: Record<string, unknown>;
  }>;
}

export interface ForgeIrbToggleBlock extends ForgeIrbBlockBase {
  block_type: "toggle";
  default_value?: boolean;
  recommendation?: boolean;
}

export interface ForgeIrbField {
  field_id: string;
  label: string;
  field_type:
    | "string"
    | "multiline"
    | "number"
    | "boolean"
    | "choice"
    | "multi_choice"
    | "path"
    | "file_ref"
    | "tool_ref"
    | "runnable_file_ref"
    | string;
  value?: unknown;
  recommendation?: unknown;
  required?: boolean;
  placeholder?: string;
  options?: Array<{ option_id: string; label: string; value: unknown }>;
  validation?: Record<string, unknown>;
}

export interface ForgeIrbConfigurationBlock extends ForgeIrbBlockBase {
  block_type: "configuration";
  fields?: ForgeIrbField[];
}

export interface ForgeIrbToolApprovalItem {
  tool_id: string;
  label: string;
  risk: "low" | "medium" | "high" | "destructive";
  reason: string;
  args_preview?: Record<string, unknown>;
  required: boolean;
  status: "pending" | "approved" | "denied";
}

export interface ForgeIrbToolApprovalBlock extends ForgeIrbBlockBase {
  block_type: "tool_approval";
  approval_id?: string;
  tools?: ForgeIrbToolApprovalItem[];
  policy?: {
    policy_id: string;
    mode: string;
    reason: string;
  };
  allow_partial_approval?: boolean;
}

export type ActionTruthState =
  | "planned"
  | "attempted"
  | "changed"
  | "verified"
  | "failed"
  | "blocked"
  | "next";

export interface ActionTruthEntry {
  state: ActionTruthState;
  label?: string;
  description?: string;
  detail?: string;
  tool_id?: string;
  tool_name?: string;
  timestamp?: string;
}

export interface ForgeIrbActionTruthBlock extends ForgeIrbBlockBase {
  block_type: "action_truth";
  summary?: string;
  detail?: string;
  states?: ActionTruthEntry[];
}

export interface ForgeIrbContinuationBlock extends ForgeIrbBlockBase {
  block_type: "continuation";
  continuation_mode?: string;
  control_policy?: string;
  is_nonstop_active?: boolean;
}

export interface ForgeIrbCapabilityResolutionBlock extends ForgeIrbBlockBase {
  block_type: "capability_resolution";
}

export type ForgeIrbBlock =
  | ForgeIrbTextBlock
  | ForgeIrbResourceBlock
  | ForgeIrbChooseBlock
  | ForgeIrbToggleBlock
  | ForgeIrbConfigurationBlock
  | ForgeIrbToolApprovalBlock
  | ForgeIrbActionTruthBlock
  | ForgeIrbContinuationBlock
  | ForgeIrbCapabilityResolutionBlock;

export interface ForgeIrbCanvas {
  schema: ForgeIrbSchema;
  irb_id: string;
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  work_item_ref?: string | null;
  sequence?: number;
  session_index?: number;
  revision?: number;
  target?: string;
  mode: ForgeIrbMode;
  status: ForgeIrbStatus;
  title: string;
  summary?: string;
  blocks: ForgeIrbBlock[];
  actions: ForgeIrbAction[];
  state: ForgeIrbState;
  recommended_state: ForgeIrbState;
  resources: ForgeIrbResource[];
  continuity?: Record<string, unknown>;
  governance?: Record<string, unknown> | null;
  source?: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
  metadata?: Record<string, unknown>;
}

export type ForgeIrbActionHandler = (
  canvas: ForgeIrbCanvas,
  action: ForgeIrbAction,
  state: ForgeIrbState,
  extra?: Record<string, unknown>,
) => void;

const FORGE_IRB_STATUSES = new Set<ForgeIrbStatus>([
  "waiting",
  "open",
  "filled",
  "auto_submitted",
  "submitted",
  "continued",
  "blocked",
  "paused",
  "nonstop_active",
]);

const IRB_REAL_BLOCK_TYPES = new Set([
  "choose",
  "toggle",
  "configuration",
  "tool_approval",
]);

const IRB_BANNED_BLOCK_TYPES = new Set([
  "continuation",
  "capability_resolution",
]);
const FORGE_IRB_MODES = new Set<ForgeIrbMode>(["forge_chooses", "i_choose"]);
const FORGE_IRB_RESOURCE_KINDS = new Set<ForgeIrbResourceKind>([
  "file",
  "tool",
  "runnable_file",
  "option",
]);
const FORGE_IRB_RESOURCE_STATUSES = new Set<ForgeIrbResourceStatus>([
  "available",
  "planned",
  "missing",
  "blocked",
  "running",
  "completed",
  "failed",
  "used",
  "suggested",
]);
const FORGE_IRB_ACTION_TRUTH_STATES = new Set<ActionTruthState>([
  "planned",
  "attempted",
  "changed",
  "verified",
  "failed",
  "blocked",
  "next",
]);

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? { ...(value as Record<string, unknown>) }
    : {};
}

function asString(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function asStringList(value: unknown): string[] {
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

function asRecordList(value: unknown): Record<string, unknown>[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .map(asRecord)
    .filter((record) => Object.keys(record).length > 0);
}

function normalizeForgeIrbOption(value: unknown, index: number) {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const optionId = asString(record.option_id) || `option-${index + 1}`;
  const valueToken = asString(record.value) || optionId;
  return {
    ...record,
    option_id: optionId,
    label: asString(record.label) || valueToken,
    value: valueToken,
    description: asString(record.description) || undefined,
    disabled: Boolean(record.disabled),
    resource_ids: asStringList(record.resource_ids),
    metadata: asRecord(record.metadata),
  };
}

function normalizeForgeIrbField(value: unknown, index: number): ForgeIrbField | null {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const fieldId = asString(record.field_id) || `field-${index + 1}`;
  const fieldType = asString(record.field_type) || "string";
  return {
    ...record,
    field_id: fieldId,
    label: asString(record.label) || fieldId.replace(/_/g, " "),
    field_type: fieldType,
    required: Boolean(record.required),
    placeholder: asString(record.placeholder) || undefined,
    options: asRecordList(record.options).map((option, optionIndex) => {
      const optionId = asString(option.option_id) || `option-${optionIndex + 1}`;
      return {
        option_id: optionId,
        label: asString(option.label) || asString(option.value) || optionId,
        value: option.value ?? optionId,
      };
    }),
    validation: asRecord(record.validation),
  };
}

function normalizeForgeIrbToolApproval(value: unknown, index: number): ForgeIrbToolApprovalItem | null {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const toolId = asString(record.tool_id) || asString(record.id) || `tool-${index + 1}`;
  const riskToken = asString(record.risk) as ForgeIrbToolApprovalItem["risk"];
  const statusToken = asString(record.status) as ForgeIrbToolApprovalItem["status"];
  return {
    ...record,
    tool_id: toolId,
    label: asString(record.label) || toolId,
    risk: riskToken === "low" || riskToken === "medium" || riskToken === "high" || riskToken === "destructive"
      ? riskToken
      : "medium",
    reason: asString(record.reason) || "Tool approval is required.",
    args_preview: asRecord(record.args_preview),
    required: record.required === undefined ? true : Boolean(record.required),
    status: statusToken === "approved" || statusToken === "denied" ? statusToken : "pending",
  };
}

function normalizeActionTruthEntry(value: unknown): ActionTruthEntry | null {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const stateToken = asString(record.state) as ActionTruthState;
  return {
    state: FORGE_IRB_ACTION_TRUTH_STATES.has(stateToken) ? stateToken : "planned",
    label: asString(record.label) || undefined,
    description: asString(record.description) || undefined,
    detail: asString(record.detail) || undefined,
    tool_id: asString(record.tool_id) || undefined,
    tool_name: asString(record.tool_name) || undefined,
    timestamp: asString(record.timestamp) || undefined,
  };
}

function normalizeForgeIrbStatePayload(value: unknown): ForgeIrbState {
  const record = asRecord(value);
  return {
    selected_file_refs: asStringList(record.selected_file_refs),
    selected_tool_ids: asStringList(record.selected_tool_ids),
    selected_runnable_file_refs: asStringList(record.selected_runnable_file_refs),
    selected_program_refs: asStringList(record.selected_program_refs),
    selected_resource_ids: asStringList(record.selected_resource_ids),
    selected_model_token: asString(record.selected_model_token) || null,
    choices: Object.fromEntries(
      Object.entries(asRecord(record.choices)).map(([key, entry]) => [
        key,
        Array.isArray(entry) ? asStringList(entry) : String(entry ?? ""),
      ]),
    ),
    toggles: Object.fromEntries(
      Object.entries(asRecord(record.toggles)).map(([key, entry]) => [key, Boolean(entry)]),
    ),
    configuration: asRecord(record.configuration),
    tool_approvals: Object.fromEntries(
      Object.entries(asRecord(record.tool_approvals)).map(([key, entry]) => {
        const token = String(entry ?? "pending").trim();
        return [key, token === "approved" || token === "denied" ? token : "pending"];
      }),
    ),
    user_note: asString(record.user_note) || undefined,
  };
}

function normalizeForgeIrbBlock(value: unknown, index: number): ForgeIrbBlock | null {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const blockId = asString(record.block_id) || `block-${index + 1}`;
  const blockType = asString(record.block_type) || "text";
  const metadata = asRecord(record.metadata);
  const actionTruthStates = [
    ...asRecordList(record.states),
    ...(!Array.isArray(record.states) ? asRecordList(metadata.states) : []),
  ]
    .map(normalizeActionTruthEntry)
    .filter((entry): entry is ActionTruthEntry => Boolean(entry));
  return {
    ...record,
    block_id: blockId,
    block_type: blockType,
    label: asString(record.label) || undefined,
    description: asString(record.description) || undefined,
    state_key: asString(record.state_key) || null,
    required: Boolean(record.required),
    disabled: Boolean(record.disabled),
    metadata: {
      ...metadata,
      ...(blockType === "action_truth" ? { states: actionTruthStates } : {}),
    },
    resource_ids: asStringList(record.resource_ids),
    allowed_kinds: asStringList(record.allowed_kinds).filter((kind): kind is ForgeIrbResourceKind =>
      FORGE_IRB_RESOURCE_KINDS.has(kind as ForgeIrbResourceKind),
    ),
    options: asRecordList(record.options)
      .map(normalizeForgeIrbOption)
      .filter((option): option is NonNullable<ReturnType<typeof normalizeForgeIrbOption>> => Boolean(option)),
    fields: asRecordList(record.fields)
      .map(normalizeForgeIrbField)
      .filter((field): field is ForgeIrbField => Boolean(field)),
    tools: asRecordList(record.tools)
      .map(normalizeForgeIrbToolApproval)
      .filter((tool): tool is ForgeIrbToolApprovalItem => Boolean(tool)),
    states: actionTruthStates,
  } as ForgeIrbBlock;
}

function normalizeForgeIrbAction(value: unknown, index: number): ForgeIrbAction | null {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const actionType = asString(record.action_type) || "continue";
  return {
    ...record,
    action_id: asString(record.action_id) || `action-${index + 1}`,
    action_type: actionType,
    label: asString(record.label) || actionType.replace(/_/g, " "),
    disabled: Boolean(record.disabled),
    primary: Boolean(record.primary),
    state_patch: asRecord(record.state_patch) as Partial<ForgeIrbState>,
    resource_id: asString(record.resource_id) || undefined,
    metadata: asRecord(record.metadata),
  };
}

function normalizeForgeIrbResource(value: unknown, index: number): ForgeIrbResource | null {
  const record = asRecord(value);
  if (!Object.keys(record).length) {
    return null;
  }
  const kindToken = asString(record.kind) as ForgeIrbResourceKind;
  const kind = FORGE_IRB_RESOURCE_KINDS.has(kindToken) ? kindToken : "file";
  const statusToken = asString(record.status) as ForgeIrbResource["status"];
  const status = FORGE_IRB_RESOURCE_STATUSES.has(statusToken) ? statusToken : "available";
  const openRecord = asRecord(record.open);
  const targetToken = asString(openRecord.target);
  const target =
    targetToken === "route" || targetToken === "external"
      ? targetToken
      : "panel";
  const defaultPanel =
    kind === "tool" ? "tools" : kind === "runnable_file" ? "programs" : "files";
  const panel = openRecord.panel === "tools" || openRecord.panel === "programs" || openRecord.panel === "files"
    ? openRecord.panel
    : defaultPanel;

  return {
    ...record,
    resource_id: asString(record.resource_id) || `resource-${index + 1}`,
    kind,
    project_id: asString(record.project_id),
    label: asString(record.label) || asString(record.subtitle) || `Resource ${index + 1}`,
    subtitle: asString(record.subtitle) || undefined,
    description: asString(record.description) || undefined,
    status,
    preview: asString(record.preview) || undefined,
    tags: asStringList(record.tags),
    open: {
      ...openRecord,
      target,
      panel,
    },
    metadata: asRecord(record.metadata),
  } as ForgeIrbResource;
}

export function forgeIrbHasRealDecision(value: unknown): boolean {
  const record = asRecord(value);
  if (record.schema !== "forge_irb_v2") return false;
  const blocks = Array.isArray(record.blocks) ? record.blocks : [];
  if (blocks.some((block) => IRB_REAL_BLOCK_TYPES.has(asString(asRecord(block).block_type)))) {
    return true;
  }
  return Boolean(asRecord(record.governance).requires_approval);
}

/** Safety gates that must remain visible even when Simple (IRB off). */
export function forgeIrbRequiresMandatoryApproval(value: unknown): boolean {
  const record = asRecord(value);
  if (record.schema !== "forge_irb_v2") return false;
  if (Boolean(asRecord(record.governance).requires_approval)) return true;
  const blocks = Array.isArray(record.blocks) ? record.blocks : [];
  return blocks.some((block) => {
    const type = asString(asRecord(block).block_type).toLowerCase();
    return type === "tool_approval" || type === "agent_approval" || type === "approval";
  });
}

export function normalizeForgeIrbCanvas(value: unknown): ForgeIrbCanvas | null {
  const record = asRecord(value);
  if (record.schema !== "forge_irb_v2") {
    return null;
  }
  if (!forgeIrbHasRealDecision(record)) {
    return null;
  }
  const statusToken = asString(record.status) as ForgeIrbStatus;
  const rawModeToken = asString(record.mode);
  const modeToken = (
    rawModeToken === "forge_choose" || rawModeToken === "agent_choose"
      ? "forge_chooses"
      : rawModeToken === "user_choose"
        ? "i_choose"
        : rawModeToken
  ) as ForgeIrbMode;
  const statusRaw = FORGE_IRB_STATUSES.has(statusToken) ? statusToken : "waiting";
  const status = statusRaw === "open" ? "waiting" : statusRaw;
  const mode = FORGE_IRB_MODES.has(modeToken) ? modeToken : "forge_chooses";
  const blocks = Array.isArray(record.blocks)
    ? record.blocks
        .map(normalizeForgeIrbBlock)
        .filter((block): block is ForgeIrbBlock => Boolean(block))
        .filter((block) => !IRB_BANNED_BLOCK_TYPES.has(String(block.block_type)))
    : [];
  const actions = Array.isArray(record.actions)
    ? record.actions
        .map(normalizeForgeIrbAction)
        .filter((action): action is ForgeIrbAction => Boolean(action))
        .filter((action) => {
          const t = String(action.action_type || "").toLowerCase();
          return !["start_nonstop", "pause", "stop", "switch_agent_mode"].includes(t);
        })
    : [];
  const resources = Array.isArray(record.resources)
    ? record.resources.map(normalizeForgeIrbResource).filter((resource): resource is ForgeIrbResource => Boolean(resource))
    : [];

  const stillReal =
    blocks.some((block) => IRB_REAL_BLOCK_TYPES.has(String(block.block_type)))
    || Boolean(asRecord(record.governance).requires_approval);
  if (!stillReal) return null;

  const meta = asRecord(record.metadata);
  const sequenceRaw = Number(record.sequence ?? record.session_index ?? meta.irb_sequence ?? 0);
  const sequence = Number.isFinite(sequenceRaw) && sequenceRaw > 0 ? Math.floor(sequenceRaw) : 0;
  let title = asString(record.title);
  if (!title || title === "Response choices" || title === "IRB" || title === "Decision") {
    title = sequence > 0 ? `IRB #${sequence}` : "IRB";
  }

  return {
    ...record,
    schema: "forge_irb_v2",
    irb_id: asString(record.irb_id) || "irb.partial",
    project_id: asString(record.project_id),
    session_id: asString(record.session_id),
    turn_id: asString(record.turn_id) || null,
    work_item_id: asString(record.work_item_id) || null,
    work_item_ref: asString(record.work_item_ref) || null,
    sequence,
    session_index: sequence,
    revision: Math.max(0, Math.floor(Number(record.revision ?? meta.irb_revision ?? 0) || 0)),
    target: asString(record.target) || asString(meta.target) || "hierarchy_top",
    mode,
    status,
    title,
    summary: asString(record.summary) || undefined,
    blocks,
    actions,
    state: normalizeForgeIrbStatePayload(record.state),
    recommended_state: normalizeForgeIrbStatePayload(record.recommended_state),
    resources,
    continuity: asRecord(record.continuity),
    governance: Object.keys(asRecord(record.governance)).length ? asRecord(record.governance) : null,
    source: asRecord(record.source),
    created_at: asString(record.created_at) || undefined,
    updated_at: asString(record.updated_at) || undefined,
    metadata: meta,
  };
}

export function isForgeIrbCanvas(value: unknown): value is ForgeIrbCanvas {
  return normalizeForgeIrbCanvas(value) !== null;
}
