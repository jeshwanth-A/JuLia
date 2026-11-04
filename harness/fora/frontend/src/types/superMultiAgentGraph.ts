export interface SuperMultiAgentResource {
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

export interface SuperBudgetSlice {
  max_model_calls: number;
  max_tool_calls?: number | null;
  max_cost_usd?: number | null;
  max_wall_time_seconds?: number | null;
}

export interface SuperBudget {
  model_calls_reserved: number;
  model_calls_used: number;
  tool_calls_reserved: number;
  tool_calls_used: number;
  cost_reserved_usd: number;
  cost_used_usd: number;
  blocked_reason?: string | null;
}

export interface SuperRuntimeLimits {
  max_owner_depth: number;
  max_owner_nodes_total: number;
  max_owner_nodes_active: number;
  max_worker_nodes_total: number;
  max_worker_nodes_active: number;
  max_commands_total: number;
  max_active_leases: number;
  max_graph_iterations: number;
  max_wall_time_seconds?: number | null;
  max_model_calls?: number | null;
  max_tool_calls?: number | null;
  max_cost_usd?: number | null;
  max_consecutive_failures: number;
  max_no_progress_commands: number;
}

export interface SuperResourceRef {
  ref?: string;
  kind?: string;
  resource_ref?: string;
  [key: string]: unknown;
}

export interface SuperResourceLock {
  resource_ref: string;
  mode: string;
  reason: string;
}

export interface SuperCommandRejection {
  code: string;
  message: string;
  safe_to_show: boolean;
  recoverable: boolean;
  required_user_action?: string | null;
  created_at?: string | null;
}

export interface SuperCommandOverride {
  override_id: string;
  command_id: string;
  actor_type: string;
  actor_id: string;
  kind: string;
  reason: string;
  previous_status: string;
  new_status: string;
  action_truth: Record<string, unknown>;
  created_at?: string | null;
}

export interface SuperCommandLease {
  lease_id: string;
  command_id: string;
  run_id: string;
  agent_id: string;
  scope_id: string;
  status: string;
  resource_locks: SuperResourceLock[];
  budget_reserved: SuperBudgetSlice;
  heartbeat_at?: string | null;
  expires_at?: string | null;
  created_at?: string | null;
  released_at?: string | null;
}

export interface SuperCommandConflict {
  conflict_id: string;
  run_id: string;
  kind: string;
  command_ids: string[];
  resource_refs: SuperResourceRef[];
  severity: string;
  resolution: string;
  reason: string;
  resolved_by_command_id?: string | null;
  created_at?: string | null;
  resolved_at?: string | null;
}

export interface SuperAuthorityScope {
  scope_id: string;
  run_id: string;
  agent_id: string;
  parent_scope_id?: string | null;
  user_id: string;
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  nonstop_run_id?: string | null;
  owner_path: string[];
  spawn_depth: number;
  capability_selection: string[];
  allowed_tool_ids: string[];
  memory_scope: string;
  access_scope: string;
  control_policy: string;
  resource_read_refs: SuperResourceRef[];
  resource_write_refs: SuperResourceRef[];
  package_refs: SuperResourceRef[];
  budget_slice: SuperBudgetSlice;
  confirmation_required: boolean;
  expires_at?: string | null;
  created_at?: string | null;
}

export interface SuperOwnerNode {
  agent_id: string;
  run_id: string;
  parent_agent_id?: string | null;
  owner_path: string[];
  spawn_depth: number;
  heading: string;
  objective: string;
  assignment_reason: string;
  model_token: string;
  model_selection_source: string;
  status: string;
  authority_scope_id: string;
  active_command_ids: string[];
  child_agent_ids: string[];
  budget_slice: SuperBudgetSlice;
  action_truth: Record<string, unknown>;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface SuperWorkerOutput {
  status?: string;
  public_text?: string;
  response?: string;
  summary?: string;
  blocked_reason?: string | null;
  failed_reason?: string | null;
  noop_reasoning?: string | null;
  next_recommendation?: string | null;
  artifacts: SuperMultiAgentResource[];
  patches: SuperMultiAgentResource[];
  reports: SuperMultiAgentResource[];
  verification_results: SuperMultiAgentResource[];
  tool_outputs: SuperMultiAgentResource[];
  response_resources: SuperMultiAgentResource[];
  action_truth: Record<string, unknown>;
  raw: Record<string, unknown>;
}

export interface SuperWorkerNode {
  agent_id: string;
  run_id: string;
  parent_agent_id: string;
  owner_path: string[];
  role: "worker" | "reviewer" | string;
  heading: string;
  task: string;
  command_id: string;
  status: string;
  model_token: string;
  output?: SuperWorkerOutput | null;
  action_truth: Record<string, unknown>;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface SuperCommand {
  command_id: string;
  run_id: string;
  root_command_id?: string | null;
  parent_command_id?: string | null;
  issuer_agent_id: string;
  target_agent_id?: string | null;
  target_scope_id?: string | null;
  kind: string;
  status: string;
  priority: number;
  objective: string;
  rationale: string;
  expected_output: Record<string, unknown>;
  required_capabilities: string[];
  required_tool_ids: string[];
  resource_read_refs: SuperResourceRef[];
  resource_write_refs: SuperResourceRef[];
  budget_reservation: SuperBudgetSlice;
  lease_id?: string | null;
  idempotency_key: string;
  conflict_group?: string | null;
  rejection?: SuperCommandRejection | null;
  override?: SuperCommandOverride | null;
  created_at?: string | null;
  accepted_at?: string | null;
  started_at?: string | null;
  expires_at?: string | null;
  finished_at?: string | null;
}

export interface SuperSynthesis {
  summary: string;
  user_visible_result: string;
  command_refs: string[];
  owner_refs: string[];
  worker_refs: string[];
  accepted_outputs: string[];
  rejected_outputs: string[];
  blocked_paths: string[];
  failed_paths: string[];
  expired_paths: string[];
  unverified_claims: string[];
  next_recommendation?: string | null;
  requires_user_choice: boolean;
}

export interface SuperVerificationSummary {
  passed_count: number;
  failed_count: number;
  blocked_count: number;
  unverified_count: number;
  evidence_refs: string[];
  notes: string;
}

export interface SuperMultiAgentRunGraph {
  schema: "super_multi_agent_run_graph_v1";
  run_id: string;
  user_id: string;
  project_id: string;
  session_id: string;
  turn_id?: string | null;
  nonstop_run_id?: string | null;
  taskation_mode: "super_multi_agent";
  status: string;
  root_owner_id: string;
  owner_nodes: SuperOwnerNode[];
  worker_nodes: SuperWorkerNode[];
  reviewer_nodes: SuperWorkerNode[];
  command_ledger: SuperCommand[];
  leases: SuperCommandLease[];
  conflicts: SuperCommandConflict[];
  authority_scopes: SuperAuthorityScope[];
  runtime_limits: SuperRuntimeLimits;
  budget: SuperBudget;
  capability_selection: string[];
  continuation_mode: string;
  control_policy: string;
  memory_scope: string;
  access_scope: string;
  synthesis?: SuperSynthesis | null;
  verification?: SuperVerificationSummary | null;
  action_truth: Record<string, unknown>;
  response_resources: SuperMultiAgentResource[];
  created_at?: string | null;
  updated_at?: string | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asRecord(value: unknown): Record<string, unknown> {
  return isRecord(value) ? { ...value } : {};
}

function asString(value: unknown, fallback = ""): string {
  const token = String(value ?? "").trim();
  return token || fallback;
}

function asNumber(value: unknown, fallback = 0): number {
  if (value === null || value === undefined || (typeof value === "string" && value.trim() === "")) {
    return fallback;
  }
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function asOptionalNumber(value: unknown): number | null {
  if (value === null || value === undefined || (typeof value === "string" && value.trim() === "")) {
    return null;
  }
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function asStringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const seen = new Set<string>();
  const rows: string[] = [];
  for (const item of value) {
    if (typeof item !== "string" && typeof item !== "number") continue;
    const token = String(item).trim();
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

function normalizeResourceRef(value: unknown): SuperResourceRef {
  return asRecord(value);
}

function normalizeResourceRefs(value: unknown): SuperResourceRef[] {
  return asRecordList(value).map(normalizeResourceRef);
}

function normalizeBudgetSlice(value: unknown): SuperBudgetSlice {
  const source = asRecord(value);
  return {
    max_model_calls: Math.max(0, asNumber(source.max_model_calls, 1)),
    max_tool_calls: asOptionalNumber(source.max_tool_calls),
    max_cost_usd: asOptionalNumber(source.max_cost_usd),
    max_wall_time_seconds: asOptionalNumber(source.max_wall_time_seconds),
  };
}

function normalizeResource(value: unknown, fallbackKind = "artifact"): SuperMultiAgentResource {
  const source = asRecord(value);
  const metadata = asRecord(source.metadata);
  const open = asRecord(source.open);
  const file = asRecord(source.file);
  const runnableFile = asRecord(source.runnable_file);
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

function normalizeResources(value: unknown, fallbackKind: string): SuperMultiAgentResource[] {
  return asRecordList(value).map((item) => normalizeResource(item, fallbackKind));
}

function normalizeWorkerOutput(value: unknown): SuperWorkerOutput | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    status: asString(value.status) || undefined,
    public_text: asString(value.public_text) || undefined,
    response: asString(value.response) || undefined,
    summary: asString(value.summary) || undefined,
    blocked_reason: asString(value.blocked_reason) || null,
    failed_reason: asString(value.failed_reason) || null,
    noop_reasoning: asString(value.noop_reasoning) || null,
    next_recommendation: asString(value.next_recommendation) || null,
    artifacts: normalizeResources(value.artifacts, "artifact"),
    patches: normalizeResources(value.patches, "patch"),
    reports: normalizeResources(value.reports, "report"),
    verification_results: normalizeResources(value.verification_results, "verification"),
    tool_outputs: normalizeResources(value.tool_outputs, "tool_output"),
    response_resources: normalizeResources(value.response_resources, "artifact"),
    action_truth: asRecord(value.action_truth),
    raw: asRecord(value),
  };
}

function normalizeOwner(value: unknown, fallbackId: string): SuperOwnerNode {
  const source = asRecord(value);
  return {
    agent_id: asString(source.agent_id, fallbackId),
    run_id: asString(source.run_id),
    parent_agent_id: asString(source.parent_agent_id) || null,
    owner_path: asStringList(source.owner_path),
    spawn_depth: Math.max(0, asNumber(source.spawn_depth, 0)),
    heading: asString(source.heading, "Owner Agent"),
    objective: asString(source.objective),
    assignment_reason: asString(source.assignment_reason),
    model_token: asString(source.model_token),
    model_selection_source: asString(source.model_selection_source, "selected_default"),
    status: asString(source.status, "pending"),
    authority_scope_id: asString(source.authority_scope_id),
    active_command_ids: asStringList(source.active_command_ids),
    child_agent_ids: asStringList(source.child_agent_ids),
    budget_slice: normalizeBudgetSlice(source.budget_slice),
    action_truth: asRecord(source.action_truth),
    started_at: asString(source.started_at) || null,
    finished_at: asString(source.finished_at) || null,
  };
}

function normalizeWorker(value: unknown, roleFallback: "worker" | "reviewer"): SuperWorkerNode {
  const source = asRecord(value);
  return {
    agent_id: asString(source.agent_id, roleFallback),
    run_id: asString(source.run_id),
    parent_agent_id: asString(source.parent_agent_id),
    owner_path: asStringList(source.owner_path),
    role: asString(source.role, roleFallback),
    heading: asString(source.heading, roleFallback === "reviewer" ? "Reviewer" : "Worker"),
    task: asString(source.task),
    command_id: asString(source.command_id),
    status: asString(source.status, "pending"),
    model_token: asString(source.model_token),
    output: normalizeWorkerOutput(source.output),
    action_truth: asRecord(source.action_truth),
    started_at: asString(source.started_at) || null,
    finished_at: asString(source.finished_at) || null,
  };
}

function normalizeRejection(value: unknown): SuperCommandRejection | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    code: asString(value.code, "policy_blocked"),
    message: asString(value.message),
    safe_to_show: value.safe_to_show === true || value.safe_to_show === "true" || value.safe_to_show === 1,
    recoverable: value.recoverable === true || value.recoverable === "true",
    required_user_action: asString(value.required_user_action) || null,
    created_at: asString(value.created_at) || null,
  };
}

function normalizeOverride(value: unknown): SuperCommandOverride | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    override_id: asString(value.override_id),
    command_id: asString(value.command_id),
    actor_type: asString(value.actor_type, "policy"),
    actor_id: asString(value.actor_id),
    kind: asString(value.kind, "replace"),
    reason: asString(value.reason),
    previous_status: asString(value.previous_status),
    new_status: asString(value.new_status),
    action_truth: asRecord(value.action_truth),
    created_at: asString(value.created_at) || null,
  };
}

function normalizeCommand(value: unknown): SuperCommand {
  const source = asRecord(value);
  return {
    command_id: asString(source.command_id),
    run_id: asString(source.run_id),
    root_command_id: asString(source.root_command_id) || null,
    parent_command_id: asString(source.parent_command_id) || null,
    issuer_agent_id: asString(source.issuer_agent_id),
    target_agent_id: asString(source.target_agent_id) || null,
    target_scope_id: asString(source.target_scope_id) || null,
    kind: asString(source.kind, "delegate_task"),
    status: asString(source.status, "proposed"),
    priority: Math.max(0, Math.min(100, asNumber(source.priority, 50))),
    objective: asString(source.objective),
    rationale: asString(source.rationale),
    expected_output: asRecord(source.expected_output),
    required_capabilities: asStringList(source.required_capabilities),
    required_tool_ids: asStringList(source.required_tool_ids),
    resource_read_refs: normalizeResourceRefs(source.resource_read_refs),
    resource_write_refs: normalizeResourceRefs(source.resource_write_refs),
    budget_reservation: normalizeBudgetSlice(source.budget_reservation),
    lease_id: asString(source.lease_id) || null,
    idempotency_key: asString(source.idempotency_key),
    conflict_group: asString(source.conflict_group) || null,
    rejection: normalizeRejection(source.rejection),
    override: normalizeOverride(source.override),
    created_at: asString(source.created_at) || null,
    accepted_at: asString(source.accepted_at) || null,
    started_at: asString(source.started_at) || null,
    expires_at: asString(source.expires_at) || null,
    finished_at: asString(source.finished_at) || null,
  };
}

function normalizeLease(value: unknown): SuperCommandLease {
  const source = asRecord(value);
  return {
    lease_id: asString(source.lease_id),
    command_id: asString(source.command_id),
    run_id: asString(source.run_id),
    agent_id: asString(source.agent_id),
    scope_id: asString(source.scope_id),
    status: asString(source.status, "active"),
    resource_locks: asRecordList(source.resource_locks).map((lock) => ({
      resource_ref: asString(lock.resource_ref || lock.ref),
      mode: asString(lock.mode, "write"),
      reason: asString(lock.reason),
    })),
    budget_reserved: normalizeBudgetSlice(source.budget_reserved),
    heartbeat_at: asString(source.heartbeat_at) || null,
    expires_at: asString(source.expires_at) || null,
    created_at: asString(source.created_at) || null,
    released_at: asString(source.released_at) || null,
  };
}

function normalizeConflict(value: unknown): SuperCommandConflict {
  const source = asRecord(value);
  return {
    conflict_id: asString(source.conflict_id),
    run_id: asString(source.run_id),
    kind: asString(source.kind, "scope_mismatch"),
    command_ids: asStringList(source.command_ids),
    resource_refs: normalizeResourceRefs(source.resource_refs),
    severity: asString(source.severity, "blocking"),
    resolution: asString(source.resolution, "unresolved"),
    reason: asString(source.reason),
    resolved_by_command_id: asString(source.resolved_by_command_id) || null,
    created_at: asString(source.created_at) || null,
    resolved_at: asString(source.resolved_at) || null,
  };
}

function normalizeAuthorityScope(value: unknown): SuperAuthorityScope {
  const source = asRecord(value);
  return {
    scope_id: asString(source.scope_id),
    run_id: asString(source.run_id),
    agent_id: asString(source.agent_id),
    parent_scope_id: asString(source.parent_scope_id) || null,
    user_id: asString(source.user_id),
    project_id: asString(source.project_id),
    session_id: asString(source.session_id),
    turn_id: asString(source.turn_id) || null,
    nonstop_run_id: asString(source.nonstop_run_id) || null,
    owner_path: asStringList(source.owner_path),
    spawn_depth: Math.max(0, asNumber(source.spawn_depth, 0)),
    capability_selection: asStringList(source.capability_selection),
    allowed_tool_ids: asStringList(source.allowed_tool_ids),
    memory_scope: asString(source.memory_scope, "conversation"),
    access_scope: asString(source.access_scope, "project"),
    control_policy: asString(source.control_policy, "forge_chooses"),
    resource_read_refs: normalizeResourceRefs(source.resource_read_refs),
    resource_write_refs: normalizeResourceRefs(source.resource_write_refs),
    package_refs: normalizeResourceRefs(source.package_refs),
    budget_slice: normalizeBudgetSlice(source.budget_slice),
    confirmation_required: source.confirmation_required === true || source.confirmation_required === "true",
    expires_at: asString(source.expires_at) || null,
    created_at: asString(source.created_at) || null,
  };
}

function normalizeRuntimeLimits(value: unknown): SuperRuntimeLimits {
  const source = asRecord(value);
  return {
    max_owner_depth: Math.max(0, asNumber(source.max_owner_depth, 2)),
    max_owner_nodes_total: Math.max(1, asNumber(source.max_owner_nodes_total, 4)),
    max_owner_nodes_active: Math.max(1, asNumber(source.max_owner_nodes_active, 3)),
    max_worker_nodes_total: Math.max(0, asNumber(source.max_worker_nodes_total, 8)),
    max_worker_nodes_active: Math.max(1, asNumber(source.max_worker_nodes_active, 4)),
    max_commands_total: Math.max(1, asNumber(source.max_commands_total, 24)),
    max_active_leases: Math.max(1, asNumber(source.max_active_leases, 6)),
    max_graph_iterations: Math.max(1, asNumber(source.max_graph_iterations, 1)),
    max_wall_time_seconds: asOptionalNumber(source.max_wall_time_seconds),
    max_model_calls: asOptionalNumber(source.max_model_calls),
    max_tool_calls: asOptionalNumber(source.max_tool_calls),
    max_cost_usd: asOptionalNumber(source.max_cost_usd),
    max_consecutive_failures: Math.max(0, asNumber(source.max_consecutive_failures, 2)),
    max_no_progress_commands: Math.max(0, asNumber(source.max_no_progress_commands, 3)),
  };
}

function normalizeBudget(value: unknown): SuperBudget {
  const source = asRecord(value);
  return {
    model_calls_reserved: Math.max(0, asNumber(source.model_calls_reserved, 0)),
    model_calls_used: Math.max(0, asNumber(source.model_calls_used, 0)),
    tool_calls_reserved: Math.max(0, asNumber(source.tool_calls_reserved, 0)),
    tool_calls_used: Math.max(0, asNumber(source.tool_calls_used, 0)),
    cost_reserved_usd: Math.max(0, asNumber(source.cost_reserved_usd, 0)),
    cost_used_usd: Math.max(0, asNumber(source.cost_used_usd, 0)),
    blocked_reason: asString(source.blocked_reason) || null,
  };
}

function normalizeSynthesis(value: unknown): SuperSynthesis | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    summary: asString(value.summary),
    user_visible_result: asString(value.user_visible_result),
    command_refs: asStringList(value.command_refs),
    owner_refs: asStringList(value.owner_refs),
    worker_refs: asStringList(value.worker_refs),
    accepted_outputs: asStringList(value.accepted_outputs),
    rejected_outputs: asStringList(value.rejected_outputs),
    blocked_paths: asStringList(value.blocked_paths),
    failed_paths: asStringList(value.failed_paths),
    expired_paths: asStringList(value.expired_paths),
    unverified_claims: asStringList(value.unverified_claims),
    next_recommendation: asString(value.next_recommendation) || null,
    requires_user_choice: value.requires_user_choice === true || value.requires_user_choice === "true",
  };
}

function normalizeVerification(value: unknown): SuperVerificationSummary | null {
  if (!isRecord(value)) {
    return null;
  }
  return {
    passed_count: Math.max(0, asNumber(value.passed_count, 0)),
    failed_count: Math.max(0, asNumber(value.failed_count, 0)),
    blocked_count: Math.max(0, asNumber(value.blocked_count, 0)),
    unverified_count: Math.max(0, asNumber(value.unverified_count, 0)),
    evidence_refs: asStringList(value.evidence_refs),
    notes: asString(value.notes),
  };
}

export function normalizeSuperMultiAgentRunGraph(value: unknown): SuperMultiAgentRunGraph | null {
  if (!isRecord(value) || value.schema !== "super_multi_agent_run_graph_v1") {
    return null;
  }
  return {
    schema: "super_multi_agent_run_graph_v1",
    run_id: asString(value.run_id),
    user_id: asString(value.user_id),
    project_id: asString(value.project_id),
    session_id: asString(value.session_id),
    turn_id: asString(value.turn_id) || null,
    nonstop_run_id: asString(value.nonstop_run_id) || null,
    taskation_mode: "super_multi_agent",
    status: asString(value.status, "pending"),
    root_owner_id: asString(value.root_owner_id),
    owner_nodes: asRecordList(value.owner_nodes).map((item, index) => normalizeOwner(item, `owner-${index + 1}`)),
    worker_nodes: asRecordList(value.worker_nodes).map((item) => normalizeWorker(item, "worker")),
    reviewer_nodes: asRecordList(value.reviewer_nodes).map((item) => normalizeWorker(item, "reviewer")),
    command_ledger: asRecordList(value.command_ledger).map(normalizeCommand),
    leases: asRecordList(value.leases).map(normalizeLease),
    conflicts: asRecordList(value.conflicts).map(normalizeConflict),
    authority_scopes: asRecordList(value.authority_scopes).map(normalizeAuthorityScope),
    runtime_limits: normalizeRuntimeLimits(value.runtime_limits),
    budget: normalizeBudget(value.budget),
    capability_selection: asStringList(value.capability_selection),
    continuation_mode: asString(value.continuation_mode, "reply_once"),
    control_policy: asString(value.control_policy, "forge_chooses"),
    memory_scope: asString(value.memory_scope, "conversation"),
    access_scope: asString(value.access_scope, "project"),
    synthesis: normalizeSynthesis(value.synthesis),
    verification: normalizeVerification(value.verification),
    action_truth: asRecord(value.action_truth),
    response_resources: normalizeResources(value.response_resources, "artifact"),
    created_at: asString(value.created_at) || null,
    updated_at: asString(value.updated_at) || null,
  };
}
