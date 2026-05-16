export interface MultiAgentResource {
  resource_id: string;
  kind: string;
  label: string;
  status?: string;
  subtitle?: string;
  open?: Record<string, unknown>;
  file?: Record<string, unknown>;
  runnable_file?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
}

export interface MultiAgentExpectedOutput {
  kind: string;
  description: string;
  required_refs: string[];
  must_verify: boolean;
}

export interface MultiAgentChildTaskEnvelope {
  child_task_id: string;
  objective: string;
  bounded_task: string;
  context_summary: string;
  expected_output: MultiAgentExpectedOutput;
  acceptance_check?: string | null;
}

export interface MultiAgentChildResult {
  child_task_id: string;
  agent_id: string;
  status: string;
  summary: string;
  artifacts: MultiAgentResource[];
  patches: MultiAgentResource[];
  reports: MultiAgentResource[];
  verification_results: MultiAgentResource[];
  tool_outputs: MultiAgentResource[];
  action_truth: Record<string, unknown>;
  blocked_reason?: string | null;
  failed_reason?: string | null;
  noop_reasoning?: string | null;
  next_recommendation?: string | null;
  completed_at?: string | null;
}

export interface MultiAgentNode {
  agent_id: string;
  parent_run_id: string;
  parent_agent_id?: string | null;
  role: string;
  heading: string;
  task: string;
  assignment_reason: string;
  model_token: string;
  model_selection_source: string;
  guild_preset_id?: string | null;
  status: string;
  input?: MultiAgentChildTaskEnvelope | null;
  output?: MultiAgentChildResult | null;
  capability_selection: string[];
  memory_scope: string;
  access_scope: string;
  control_policy: string;
  action_truth: Record<string, unknown>;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface MultiAgentGuildPreset {
  preset_id: string;
  heading: string;
  model_token?: string | null;
  guidance?: string | null;
  enabled: boolean;
  priority?: number | null;
}

export interface MultiAgentParentSynthesis {
  summary: string;
  user_visible_result: string;
  child_result_refs: string[];
  accepted_outputs: string[];
  rejected_outputs: string[];
  unverified_claims: string[];
  blocked_paths: string[];
  failed_paths: string[];
  next_recommendation?: string | null;
  requires_user_choice: boolean;
}

export interface MultiAgentRunGraph {
  schema: "multi_agent_run_graph_v1";
  run_id: string;
  user_id: string;
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  nonstop_run_id?: string | null;
  taskation_mode: "multi_agent";
  status: string;
  owner_agent: MultiAgentNode;
  children: MultiAgentNode[];
  guild_presets: MultiAgentGuildPreset[];
  capability_selection: string[];
  continuation_mode: string;
  control_policy: string;
  memory_scope: string;
  access_scope: string;
  synthesis?: MultiAgentParentSynthesis | null;
  verification: Record<string, unknown>;
  action_truth: Record<string, unknown>;
  response_resources: MultiAgentResource[];
  created_at?: string | null;
  updated_at?: string | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown, fallback = ""): string {
  const token = String(value ?? "").trim();
  return token || fallback;
}

function asStringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const rows: string[] = [];
  const seen = new Set<string>();
  for (const item of value) {
    const token = asString(item);
    if (!token || seen.has(token)) {
      continue;
    }
    seen.add(token);
    rows.push(token);
  }
  return rows;
}

function asRecordList(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value)
    ? value.filter((item): item is Record<string, unknown> => isRecord(item))
    : [];
}

function asRecordValue(value: unknown): Record<string, unknown> {
  return isRecord(value) ? { ...value } : {};
}

function normalizeResource(value: unknown, fallbackKind = "artifact"): MultiAgentResource {
  const source = asRecordValue(value);
  const metadata = asRecordValue(source.metadata);
  const open = asRecordValue(source.open);
  const file = asRecordValue(source.file);
  const runnableFile = asRecordValue(source.runnable_file);
  const id =
    asString(source.resource_id) ||
    asString(source.id) ||
    asString(source.file_id) ||
    asString(open.file_id) ||
    asString(open.runnable_file_id) ||
    asString(file.file_id) ||
    asString(runnableFile.runnable_file_id);
  const kind = asString(source.kind, fallbackKind);
  const label =
    asString(source.label) ||
    asString(source.title) ||
    asString(source.name) ||
    asString(file.location) ||
    asString(runnableFile.location) ||
    id ||
    kind;
  return {
    resource_id: id || `${kind}:${label}`,
    kind,
    label,
    ...(asString(source.status) ? { status: asString(source.status) } : {}),
    ...(asString(source.subtitle) ? { subtitle: asString(source.subtitle) } : {}),
    ...(Object.keys(open).length > 0 ? { open } : {}),
    ...(Object.keys(file).length > 0 ? { file } : {}),
    ...(Object.keys(runnableFile).length > 0 ? { runnable_file: runnableFile } : {}),
    ...(Object.keys(metadata).length > 0 ? { metadata } : {}),
  };
}

function normalizeResourceList(value: unknown, fallbackKind: string): MultiAgentResource[] {
  return asRecordList(value).map((item) => normalizeResource(item, fallbackKind));
}

function normalizeExpectedOutput(value: unknown): MultiAgentExpectedOutput {
  const source = asRecordValue(value);
  return {
    kind: asString(source.kind, "analysis"),
    description: asString(source.description, "Return inspectable analysis or an explicit terminal reason."),
    required_refs: asStringList(source.required_refs),
    must_verify: Boolean(source.must_verify),
  };
}

function normalizeChildInput(value: unknown): MultiAgentChildTaskEnvelope | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    child_task_id: asString(value.child_task_id),
    objective: asString(value.objective),
    bounded_task: asString(value.bounded_task || value.task),
    context_summary: asString(value.context_summary),
    expected_output: normalizeExpectedOutput(value.expected_output),
    acceptance_check: asString(value.acceptance_check) || null,
  };
}

function normalizeChildResult(value: unknown): MultiAgentChildResult | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    child_task_id: asString(value.child_task_id),
    agent_id: asString(value.agent_id),
    status: asString(value.status, "failed"),
    summary: asString(value.summary),
    artifacts: normalizeResourceList(value.artifacts, "artifact"),
    patches: normalizeResourceList(value.patches, "patch"),
    reports: normalizeResourceList(value.reports, "report"),
    verification_results: normalizeResourceList(value.verification_results, "verification"),
    tool_outputs: normalizeResourceList(value.tool_outputs, "tool_output"),
    action_truth: asRecordValue(value.action_truth),
    blocked_reason: asString(value.blocked_reason) || null,
    failed_reason: asString(value.failed_reason) || null,
    noop_reasoning: asString(value.noop_reasoning) || null,
    next_recommendation: asString(value.next_recommendation) || null,
    completed_at: asString(value.completed_at) || null,
  };
}

function normalizeNode(value: unknown, roleFallback: string): MultiAgentNode {
  const source = asRecordValue(value);
  return {
    agent_id: asString(source.agent_id, roleFallback),
    parent_run_id: asString(source.parent_run_id),
    parent_agent_id: asString(source.parent_agent_id) || null,
    role: asString(source.role, roleFallback),
    heading: asString(source.heading, roleFallback === "owner" ? "Owner Agent" : "Child Agent"),
    task: asString(source.task),
    assignment_reason: asString(source.assignment_reason),
    model_token: asString(source.model_token),
    model_selection_source: asString(source.model_selection_source, "selected_default"),
    guild_preset_id: asString(source.guild_preset_id) || null,
    status: asString(source.status, "pending"),
    input: normalizeChildInput(source.input),
    output: normalizeChildResult(source.output),
    capability_selection: asStringList(source.capability_selection),
    memory_scope: asString(source.memory_scope, "conversation"),
    access_scope: asString(source.access_scope, "project"),
    control_policy: asString(source.control_policy, "forge_chooses"),
    action_truth: asRecordValue(source.action_truth),
    started_at: asString(source.started_at) || null,
    finished_at: asString(source.finished_at) || null,
  };
}

function normalizeGuildPreset(value: unknown): MultiAgentGuildPreset {
  const source = asRecordValue(value);
  return {
    preset_id: asString(source.preset_id || source.id) || `guild.${asString(source.heading || source.name, "preset").toLowerCase()}`,
    heading: asString(source.heading || source.name, "Guild Preset"),
    model_token: asString(source.model_token || source.model) || null,
    guidance: asString(source.guidance) || null,
    enabled: source.enabled !== false,
    priority: typeof source.priority === "number" ? source.priority : null,
  };
}

function normalizeSynthesis(value: unknown): MultiAgentParentSynthesis | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    summary: asString(value.summary),
    user_visible_result: asString(value.user_visible_result),
    child_result_refs: asStringList(value.child_result_refs),
    accepted_outputs: asStringList(value.accepted_outputs),
    rejected_outputs: asStringList(value.rejected_outputs),
    unverified_claims: asStringList(value.unverified_claims),
    blocked_paths: asStringList(value.blocked_paths),
    failed_paths: asStringList(value.failed_paths),
    next_recommendation: asString(value.next_recommendation) || null,
    requires_user_choice: Boolean(value.requires_user_choice),
  };
}

export function normalizeMultiAgentRunGraph(value: unknown): MultiAgentRunGraph | null {
  if (!isRecord(value) || value.schema !== "multi_agent_run_graph_v1") {
    return null;
  }
  return {
    schema: "multi_agent_run_graph_v1",
    run_id: asString(value.run_id),
    user_id: asString(value.user_id),
    project_id: asString(value.project_id),
    session_id: asString(value.session_id),
    turn_id: asString(value.turn_id) || null,
    nonstop_run_id: asString(value.nonstop_run_id) || null,
    taskation_mode: "multi_agent",
    status: asString(value.status, "pending"),
    owner_agent: normalizeNode(value.owner_agent, "owner"),
    children: asRecordList(value.children).map((item) => normalizeNode(item, "child")),
    guild_presets: asRecordList(value.guild_presets).map(normalizeGuildPreset),
    capability_selection: asStringList(value.capability_selection),
    continuation_mode: asString(value.continuation_mode, "reply_once"),
    control_policy: asString(value.control_policy, "forge_chooses"),
    memory_scope: asString(value.memory_scope, "conversation"),
    access_scope: asString(value.access_scope, "project"),
    synthesis: normalizeSynthesis(value.synthesis),
    verification: asRecordValue(value.verification),
    action_truth: asRecordValue(value.action_truth),
    response_resources: normalizeResourceList(value.response_resources, "artifact"),
    created_at: asString(value.created_at) || null,
    updated_at: asString(value.updated_at) || null,
  };
}
