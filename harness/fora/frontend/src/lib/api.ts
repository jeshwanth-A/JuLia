import { API_PROTOCOL_VERSION, type ApiErrorEnvelope, type ApiPath } from "./generated/contracts";
import { isDesktopMode } from "./desktopMode";
import {
  FORGEFORA_SELF_DEV_HEADER_NAME,
  getActiveForgeRuntimeMode,
  getRuntimeModeRequestHeaders,
} from "./forgeRuntimeMode";
import {
  normalizeActionLogRecord,
  normalizeResponseInteractionResult,
  normalizeWorkItemRecord,
} from "./api/runtimeRecords";
import type {
  ActionLogRecord,
  ActionLogsListResponse,
  ResponseInteractionResult,
  WorkItemRecord,
  WorkItemsListResponse,
} from "./api/runtimeRecords";
export type {
  ActionLogRecord,
  ActionLogsListResponse,
  ResponseBarView,
  ResponseInteractionAction,
  ResponseInteractionBlock,
  ResponseInteractionCanvas,
  ResponseInteractionField,
  ResponseInteractionOption,
  ResponseInteractionResult,
  WorkItemRecord,
  WorkItemsListResponse,
  WorkItemTaskPayload,
  WorkItemTaskTimelineEntry,
} from "./api/runtimeRecords";

import { isPublicOrAuthPathname } from "@/lib/authRoutes";

export interface AgentBudget {
  budget_total_usd: number;
  budget_remaining_usd: number;
  budget_spent_usd: number;
  tokens_used: number;
  compute_seconds: number;
  gpu_minutes: number;
  approved_actions: number;
  blocked_actions: number;
}

export interface AgentHealth {
  ok: boolean;
  status: string;
  connection_state?: string | null;
  details?: Record<string, unknown> | null;
}

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  username?: string;
  forge_name?: string;
  card_title?: string;
  needs_forge_setup?: boolean;
  member_number?: number;
  plan_tier?: string;
  storage_used?: number;
  storage_cap?: number;
  roles: string[];
  is_admin: boolean;
  is_seller: boolean;
}

export interface AuthResponse {
  access_token: string;
  refresh_token?: string;
  token_type: string;
  expires_at?: number;
  refresh_expires_at?: number;
  user: AuthUser;
  provider?: string;
  challenge_id?: string;
  challenge_mode?: "signup" | "login";
  challenge_expires_at?: number;
  challenge_email?: string;
  challenge_email_hint?: string;
  email_otp_required?: boolean;
  debug_email_code?: string;
}

export interface CurrentUserResponse {
  user: AuthUser;
  expires_at?: number;
}

export interface AccountProfile {
  user_id: string;
  email: string;
  username: string;
  forge_name: string;
  display_name: string;
  avatar_url: string;
  bio: string;
  member_number: number;
  member_label: string;
  card_title: string;
  plan_tier: string;
  storage_used_bytes: number;
  storage_cap_bytes: number;
  roles: string[];
  is_admin: boolean;
  is_seller: boolean;
  auth_provider_hints: string[];
  forge_name_set_at?: string | null;
  needs_forge_name: boolean;
  username_last_changed_at?: string | null;
  username_can_change_at?: string | null;
  username_change_cooldown_days: number;
  created_at: string;
  updated_at: string;
}

export interface AccountSessionRecord {
  id: string;
  provider?: string | null;
  created_at: string;
  last_active_at: string;
  revoked?: boolean;
}

export interface AccountSessionsResponse {
  count: number;
  sessions: AccountSessionRecord[];
}

export interface AccountLimitsResponse {
  plan: Record<string, unknown>;
  quota_policy: Record<string, unknown>;
  upload_policy: Record<string, unknown>;
  abuse_state: Record<string, unknown>;
  spend_summary: Record<string, unknown>;
}

export interface PasswordResetRequestResponse {
  sent: boolean;
  expires_in_seconds?: number;
  reset_token?: string;
}

export interface PasswordResetResponse {
  updated: boolean;
}

export type SettingControlType =
  | "bool"
  | "int"
  | "float"
  | "string"
  | "secret"
  | "choice"
  | "multi_choice"
  | "color"
  | "path";

export interface SettingSchemaItem {
  key: string;
  type: SettingControlType;
  label?: string;
  description?: string;
  group?: string;
  default?: unknown;
  min?: number;
  max?: number;
  choices?: string[];
  choices_from?: string;
  /** Override the auto-generated canonical path (plugin.<namespace>.<key>). */
  path?: string;
  /** When set, this control is disabled unless the sibling key matches the value. */
  depends_on?: { key: string; value: unknown };
}

export interface PluginSettingsSchemaGroup {
  plugin_id: string;
  plugin_name: string;
  plugin_type: string;
  namespace: string;
  schema: SettingSchemaItem[];
}

export interface SettingsSchemaResponse {
  schema: PluginSettingsSchemaGroup[];
}

export type SettingsPayload = Record<string, unknown>;

export interface WorkspaceStateSnapshot {
  workspace: Record<string, unknown>;
  persistent_state: Record<string, unknown>;
  transient_state: Record<string, unknown>;
  persistence_scope: Record<string, unknown>;
  settings_snapshot: Record<string, unknown>;
}

export type NonstopRunStatus =
  | "active"
  | "paused"
  | "blocked"
  | "recovering"
  | "stopped"
  | "completed"
  | "failed"
  | "budget_exhausted";

export interface NonstopBudget {
  max_iterations?: number | null;
  max_tokens?: number | null;
  max_cost_usd?: number | null;
  max_wall_clock_seconds?: number | null;
  max_consecutive_failures?: number;
  max_no_progress_iterations?: number;
  iterations_used?: number;
  tokens_used?: number;
  cost_used_usd?: number;
  wall_clock_seconds_used?: number;
  consecutive_failures?: number;
  no_progress_iterations?: number;
  [key: string]: unknown;
}

export interface NonstopActionTruthEntry {
  state: string;
  description?: string;
  label?: string;
  detail?: string;
  tool_id?: string | null;
  file_ref?: string | null;
  metadata?: Record<string, unknown>;
}

export interface NonstopActionTruthRecord {
  schema?: "action_truth_v1" | string;
  turn_id?: string;
  session_id?: string;
  project_id?: string;
  timestamp?: string;
  summary?: string;
  detail?: string | null;
  states?: NonstopActionTruthEntry[];
  [key: string]: unknown;
}

export interface NonstopCheckpoint {
  checkpoint_id: string;
  run_id?: string;
  iteration?: number;
  timestamp?: string;
  summary?: string;
  action_truth?: NonstopActionTruthRecord | null;
  resources_created?: Array<Record<string, unknown>>;
  resources_changed?: Array<Record<string, unknown>>;
  verification?: Array<Record<string, unknown>>;
  next_intent?: Record<string, unknown> | null;
  stop_reason?: string | null;
  [key: string]: unknown;
}

export interface NonstopNextIntent {
  intent_id?: string;
  kind?: string;
  summary?: string;
  rationale?: string;
  requires_approval?: boolean;
  required_capabilities?: string[];
  expected_resources?: Array<Record<string, unknown>>;
  expected_verification?: string | null;
  created_at?: string;
  [key: string]: unknown;
}

export interface NonstopFailureState {
  failure_id?: string;
  kind?: string;
  message?: string;
  recoverable?: boolean;
  retry_count?: number;
  last_retry_at?: string | null;
  recovery_intent?: NonstopNextIntent | null;
  [key: string]: unknown;
}

export interface NonstopRunState {
  schema?: "nonstop_run_state_v1" | string;
  run_id: string;
  project_id: string;
  session_id: string;
  user_id?: string;
  status: NonstopRunStatus | string;
  objective: string;
  current_state?: Record<string, unknown>;
  iteration: number;
  budget?: NonstopBudget;
  paused?: boolean;
  pause_requested?: boolean;
  stopped?: boolean;
  stop_reason?: string | null;
  last_action_truth?: NonstopActionTruthRecord | null;
  next_intent?: NonstopNextIntent | null;
  continuation_state?: Record<string, unknown>;
  selected_model_token?: string;
  agent_structure?: string;
  capability_selection?: string[];
  continuation_mode?: "nonstop" | string;
  control_policy?: string;
  memory_scope?: string;
  access_scope?: string;
  checkpoints?: NonstopCheckpoint[];
  failure_state?: NonstopFailureState | null;
  created_by_turn_id?: string | null;
  active_turn_id?: string | null;
  started_at?: string;
  updated_at?: string;
  paused_at?: string | null;
  stopped_at?: string | null;
  completed_at?: string | null;
  [key: string]: unknown;
}

export interface NonstopRunControl {
  action_id: string;
  action_type: string;
  label: string;
  method?: "POST" | string;
  href?: string;
  metadata?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface NonstopRunResponse {
  run: NonstopRunState;
  controls: NonstopRunControl[];
  iteration_result?: Record<string, unknown>;
  iterations?: Array<Record<string, unknown>>;
}

export interface NonstopRunListResponse {
  count: number;
  runs: NonstopRunState[];
}

export interface NonstopRunCreatePayload {
  project_id: string;
  session_id: string;
  objective: string;
  selected_model_token?: string | null;
  agent_structure?: string;
  capability_selection?: string[];
  control_policy?: string;
  memory_scope?: string;
  access_scope?: string;
  budget?: Record<string, unknown>;
  continuation_state?: Record<string, unknown>;
  created_by_turn_id?: string | null;
  latest_user_request?: string | null;
  known_context?: string[];
  active_files?: string[];
  active_tools?: string[];
  active_programs?: string[];
  run_immediately?: boolean;
  max_auto_iterations?: number;
}

export interface NonstopControlOptions {
  clientActionId?: string;
  maxIterations?: number;
  reason?: string;
  signal?: AbortSignal;
}

export interface SuperMultiAgentControlOptions {
  reason?: string;
  signal?: AbortSignal;
}

export interface SuperMultiAgentRunResponse {
  run: Record<string, unknown>;
  conflict?: Record<string, unknown>;
  override?: Record<string, unknown>;
  retry_candidate?: Record<string, unknown>;
  safe_to_replay?: boolean;
}

export type ToolType = "system" | "file";
export type ToolInteractionType = "choose" | "toggle" | "configure";
export type ToolAuthorityClass =
  | "locked_base"
  | "kernel_primitive"
  | "forge_domain"
  | "gated_risky"
  | "project_package"
  | "compatibility_hidden"
  | "deprecated_remove";
export type ToolVisibility = "visible" | "hidden" | "gated" | "scoped";

export interface ToolInputSchema {
  type: string;
  properties: Record<
    string,
    {
      type?: string;
      description?: string;
      enum?: string[];
      minimum?: number;
      maximum?: number;
      default?: unknown;
    }
  >;
  required?: string[];
}

export interface ToolChoiceControl {
  parameter: string;
  options: string[];
  value: unknown;
}

export interface ToolRecord {
  id: string;
  name: string;
  description: string;
  category: string;
  tool_type: string;
  interaction_type: ToolInteractionType;
  enabled: boolean;
  requires_model: boolean;
  parameters: Record<string, unknown>;
  schema: ToolInputSchema;
  project_id?: string | null;
  package_id?: string | null;
  scope_class?: string;
  authority_class?: ToolAuthorityClass | string;
  ui_visibility?: ToolVisibility | string;
  prompt_visibility?: ToolVisibility | string;
  risk_level?: string;
  replacement_target?: string | null;
  deprecation_target?: string | null;
  source_owner?: string;
  is_dynamic?: boolean;
  source?: string;
  metadata?: Record<string, unknown>;
  blueprint?: Record<string, unknown>;
  planning_status?: string;
  install_status?: string;
  test_status?: string;
  secret_requirements?: unknown[];
  secret_refs?: Record<string, string>;
  network_access?: boolean;
  network_allowlist?: string[];
  choice?: ToolChoiceControl;
}

export interface ToolsListResponse {
  tools: ToolRecord[];
}

export interface OAuthStartResponse {
  provider?: string;
  url?: string;
}

export interface ToolUpdateResponse {
  tool: ToolRecord;
}

export interface ToolCreatePayload {
  name: string;
  description: string;
  interaction_type?: ToolInteractionType;
  category?: string;
  tool_type?: string;
  parameters?: Record<string, unknown>;
  defaults?: Record<string, unknown>;
  output_message?: string;
  handler_code?: string;
  blueprint?: Record<string, unknown>;
  planning_status?: string;
  install_status?: string;
  test_status?: string;
  secret_requirements?: unknown[];
  secret_values?: Record<string, unknown>;
  network_access?: boolean;
  network_allowlist?: string[];
  metadata?: Record<string, unknown>;
  output_schema?: Record<string, unknown> | null;
  compute?: Record<string, unknown> | null;
  enabled?: boolean;
  source?: string;
}

export interface ToolTestResponse {
  tool_id: string;
  passed: boolean;
  status: string;
  result?: unknown;
  error?: string;
  tool?: ToolRecord;
}

const VISION_TOOL_TERM_PATTERN = /\bvisions?\b/i;

function normalizeToolText(value: unknown): string {
  return String(value ?? "").trim().replace(/[_-]+/g, " ");
}

function hasVisionToolTerm(value: unknown): boolean {
  return VISION_TOOL_TERM_PATTERN.test(normalizeToolText(value));
}

function isVisibleUserTool(tool: Partial<ToolRecord> | null | undefined): boolean {
  if (!tool) return false;
  const authorityClass = String(tool.authority_class ?? "").trim().toLowerCase();
  const uiVisibility = String(tool.ui_visibility ?? "").trim().toLowerCase();
  if (authorityClass || uiVisibility) {
    if (uiVisibility === "hidden") return false;
    return !["kernel_primitive", "compatibility_hidden", "deprecated_remove"].includes(authorityClass);
  }
  return ![
    tool.id,
    tool.name,
    tool.description,
    tool.category,
    tool.tool_type,
  ].some((value) => hasVisionToolTerm(value));
}

function normalizeUserToolRecord(tool: ToolRecord): ToolRecord {
  if (tool.id === "get_workspace_state" || tool.id === "update_workspace_state") {
    return {
      ...tool,
      category: "workspace",
      tool_type: "system",
    };
  }
  return tool;
}

export interface PluginManifestSettings {
  namespace?: string;
  schema?: SettingSchemaItem[];
  [key: string]: unknown;
}

export interface PluginRecord {
  id: string;
  name: string;
  version: string;
  description: string;
  author: string;
  type: string;
  entry?: string;
  auto_install?: boolean;
  removable?: boolean;
  requires?: string[];
  python_requires?: string[];
  settings?: PluginManifestSettings;
  hooks?: Record<string, boolean>;
  overrides?: Record<string, unknown>;
  icon?: string;
  price_cents?: number;
  currency?: string;
  download_url?: string;
  uploaded_by?: string;
  uploaded_at?: string;
  signature_sha256?: string;
  compatibility?: Record<string, unknown>;
  source?: string;
  installed: boolean;
  enabled: boolean;
  loaded: boolean;
}

export interface PluginListResponse {
  plugins: PluginRecord[];
}

export interface PluginMarketplaceResponse {
  page: number;
  per_page: number;
  total: number;
  items: PluginRecord[];
}

export interface UploadPluginPayload {
  id: string;
  name: string;
  description: string;
  type: string;
  version?: string;
  author?: string;
  entry?: string;
  requires?: string[];
  python_requires?: string[];
  settings?: Record<string, unknown>;
  hooks?: Record<string, unknown>;
  overrides?: Record<string, unknown>;
  icon?: string;
  price_cents?: number;
  currency?: string;
  download_url?: string;
}

export interface PluginCheckoutResponse {
  provider: string;
  status: string;
  plugin_id: string;
  session_id: string;
  checkout_url: string;
  amount_cents: number;
  currency: string;
  order_id?: string;
  purchased?: boolean;
}

export interface SubscriptionStatus {
  user_id: string;
  plan_id: string | null;
  status: string;
  provider: string | null;
  started_at: string | null;
  current_period_end: string | null;
  purchased_plugin_ids: string[];
  session_id?: string;
  checkout_url?: string;
}

export interface ComputeProviderStatus {
  default_provider: string;
  providers: Record<string, { configured: boolean; mode: string }>;
}

export interface ComputeJobRecord {
  id: string;
  type: string;
  status: string;
  provider: string;
  compute: string | null;
  request: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error: string;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ProjectRecord {
  id: string;
  user_id: string;
  name: string;
  parameters: Record<string, unknown>;
  state: Record<string, unknown>;
  /** Absolute path of the real project directory when bound. */
  workspace_path?: string | null;
  locked?: boolean;
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectSettingsRecord {
  project_id: string;
  user_id: string;
  default_model: string;
  default_agent: string;
  package_activation: string[];
  archive_state: string;
  theme: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectBudgetPolicyRecord {
  project_id: string;
  user_id: string;
  spend_warning_cents: number;
  hard_cap_cents: number;
  notification_email: boolean;
  notification_in_app: boolean;
  created_at: string;
  updated_at: string;
}

export interface ScopedMemoryRecord {
  id: string;
  user_id: string;
  scope: string;
  project_id?: string | null;
  session_id?: string | null;
  text: string;
  source: string;
  anchor_message_id?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface SavedContextNoteRecord {
  id: string;
  schema_version?: string;
  user_id: string;
  project_id: string;
  session_id: string;
  assistant_message_id: string;
  scope?: string;
  content: string;
  order_index: number;
  status: string;
  source?: Record<string, unknown> | null;
  privacy?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
}

export interface DurableMemoryRecord {
  id: string;
  schema_version?: string;
  user_id: string;
  project_id?: string | null;
  scope: "project" | "all_projects" | string;
  kind: string;
  content: string;
  normalized_subject?: string | null;
  tags: string[];
  confidence: number;
  importance: number;
  status: string;
  pinned?: boolean;
  deprioritized?: boolean;
  injection_disabled?: boolean;
  privacy?: Record<string, unknown> | null;
  source?: Record<string, unknown> | null;
  source_refs?: Array<Record<string, unknown>>;
  metadata?: Record<string, unknown>;
  valid_from?: string | null;
  valid_until?: string | null;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
  last_used_at?: string | null;
  use_count?: number;
  version?: number;
  supersedes_memory_id?: string | null;
  superseded_by_memory_id?: string | null;
}

export interface MemorySummaryRecord {
  id: string;
  schema_version?: string;
  user_id: string;
  project_id: string;
  session_id?: string | null;
  scope: string;
  summary_kind: string;
  covered_turn_ids?: string[];
  covered_message_ids?: string[];
  covered_note_ids?: string[];
  content: Record<string, unknown>;
  token_count_estimate?: number;
  source?: Record<string, unknown> | null;
  privacy?: Record<string, unknown> | null;
  status: string;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
  version?: number;
  supersedes_summary_id?: string | null;
  superseded_by_summary_id?: string | null;
}

export interface MemoryTombstoneRecord {
  id: string;
  schema_version?: string;
  user_id: string;
  project_id?: string | null;
  memory_id?: string | null;
  note_id?: string | null;
  summary_id?: string | null;
  source_refs?: Array<Record<string, unknown>>;
  content_hash?: string | null;
  reason: string;
  created_at: string;
  retention_until?: string | null;
}

export interface MemoryAssemblyTraceRecord {
  id: string;
  schema_version?: string;
  user_id: string;
  project_id: string;
  session_id: string;
  turn_id: string;
  selected_memory_scope: string;
  included_recent_message_ids?: string[];
  included_summary_ids?: string[];
  included_note_ids?: string[];
  included_durable_memory_ids?: string[];
  excluded_candidates?: Array<Record<string, unknown>>;
  conflicts?: Array<Record<string, unknown>>;
  token_budget?: Record<string, unknown>;
  prompt_block_order?: string[];
  created_at: string;
}

export interface ProjectListResponse {
  projects: ProjectRecord[];
}

export interface CreateProjectPayload {
  name: string;
  parameters?: Record<string, unknown>;
  state?: Record<string, unknown>;
  workspace_path?: string;
}

export interface CreateProjectResponse {
  project: ProjectRecord;
}

export interface LoadProjectResponse {
  project: ProjectRecord;
}

export interface ProjectExportResponse {
  project_id: string;
  path: string;
  download_url: string;
}

export interface RuntimeFileRecord {
  schema: string;
  file_id: string;
  title: string;
  location: string;
  source: string;
  role: string;
  description: string;
  notes: string;
  preview: string;
  tags: string[];
  favorite: boolean;
  archived: boolean;
  media_type: string;
  size_bytes: number;
  query_id?: string | null;
  related_vision_ids: string[];
  source_tool_name: string;
  project_id?: string | null;
  storage_mode: string;
  storage_ref: string;
  created_at: string;
  updated_at: string;
  provenance: Record<string, unknown>;
}

export interface RuntimeFilesListResponse {
  count: number;
  files: RuntimeFileRecord[];
}

/** File inside a project's attached real directory (state.workspace_path). */
export interface WorkspaceFileSummary {
  file_id: string;
  location: string;
  title: string;
  media_type?: string;
  size_bytes?: number;
  role?: string;
  is_dir?: boolean;
}

export interface ProjectWorkspaceFilesResponse {
  files: WorkspaceFileSummary[];
  workspace_path: string | null;
}

export type RuntimeFilePreviewKind = "text" | "code" | "pdf" | "image" | "binary" | "unknown";

export interface RuntimeResourceError {
  code: string;
  message: string;
  recoverable: boolean;
  details?: Record<string, unknown>;
}

export interface RuntimeFileContentResponse {
  schema: "runtime_file_content_v1";
  file: RuntimeFileRecord;
  content: string | null;
  encoding: "utf-8" | "base64" | "none";
  editable: boolean;
  truncated: boolean;
  size_bytes: number;
  line_count?: number | null;
  error?: RuntimeResourceError | null;
}

export interface RuntimeFilePreviewResponse {
  schema: "runtime_file_preview_v1";
  file: RuntimeFileRecord;
  preview_kind: RuntimeFilePreviewKind;
  media_type: string;
  editable: boolean;
  text_excerpt?: string | null;
  image_url?: string | null;
  pdf_page_count?: number | null;
  size_bytes: number;
  warnings: string[];
}

export type RuntimeFileTransferMode = "copy" | "move";

export interface RuntimeFileTransferResponse {
  file: RuntimeFileRecord;
  mode: RuntimeFileTransferMode;
  source_file_id: string;
  source_project_id?: string | null;
  target_project_id?: string | null;
}

export type RunnableFileExtension = ".py" | ".js" | ".mjs" | ".cjs" | ".sh" | ".bat" | ".cmd" | ".html" | ".htm";
export type RunnableFileRunner = "python" | "node" | "shell" | "cmd" | "html";

export interface RuntimeRunnableFileRecord {
  schema: "runtime_runnable_file_v1";
  runnable_file_id: string;
  file_id: string;
  project_id: string;
  title: string;
  location: string;
  extension: RunnableFileExtension;
  runner: RunnableFileRunner;
  media_type: string;
  size_bytes: number;
  updated_at: string;
  source_editable: boolean;
  run_requires_confirmation: boolean;
}

export interface RuntimeRunnableFilesListResponse {
  schema: "runtime_runnable_files_v1";
  project_id: string;
  count: number;
  runnable_files: RuntimeRunnableFileRecord[];
}

export interface RuntimeRunnableFileRunRequest {
  project_id: string;
  args?: string[];
  stdin?: string;
  timeout_seconds?: number;
  working_directory?: string | null;
}

export interface RuntimeRunnableFileRunResponse {
  schema: "runtime_runnable_file_run_v1";
  project_id: string;
  runnable_file_id: string;
  file_id: string;
  status: "completed" | "failed" | "blocked" | "running";
  exit_code?: number | null;
  stdout?: string;
  stderr?: string;
  started_at?: string;
  completed_at?: string | null;
  action_log_id?: string | null;
  irb?: Record<string, unknown> | null;
  error?: RuntimeResourceError | null;
}

export type RunLaunchType = "terminal";

export interface RunRecord {
  schema: "forge_run_v1";
  run_id: string;
  project_id: string;
  name: string;
  command: string;
  launch_type: RunLaunchType;
  setup?: string;
  on_setup?: "ask" | "auto" | "never";
  created_at: string;
  updated_at: string;
  last_execution?: RunExecuteResponse | null;
}

export interface RunsListResponse {
  schema: "forge_runs_v1";
  project_id: string;
  count: number;
  runs: RunRecord[];
}

export interface RunCreatePayload {
  project_id: string;
  name: string;
  command: string;
  setup?: string;
  on_setup?: "ask" | "auto" | "never" | "fora";
  start?: boolean;
}

export interface RunUpdatePayload {
  project_id?: string;
  name?: string;
  command?: string;
  setup?: string;
  on_setup?: "ask" | "auto" | "never" | "fora";
}

export interface RunExecutePayload {
  project_id: string;
  timeout_seconds?: number;
  approve_setup?: boolean;
}

export interface RunExecuteResponse {
  schema: "forge_run_execute_v1";
  run_id: string;
  project_id: string;
  status: "completed" | "failed" | "blocked" | "running" | "stopped";
  exit_code?: number | null;
  stdout?: string;
  stderr?: string;
  started_at?: string;
  completed_at?: string | null;
  error?: RuntimeResourceError | null;
  process_id?: number | null;
  url?: string | null;
  cwd?: string | null;
  command?: string | null;
  reused_existing?: boolean;
  setup_needed?: boolean;
  setup_command?: string | null;
}

const DEFAULT_LOCAL_API_BASE_URL = "http://127.0.0.1:8000";
const E2E_APP_PORT = "3100";
const E2E_MOCK_API_PORT = "4100";

const RAW_API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_LOCAL_API_BASE_URL).replace(
  /\/$/,
  "",
);
const API_BASE_URL = normalizeLoopbackBaseUrlForBrowser(RAW_API_BASE_URL);
const REQUEST_RETRY_LIMIT = 3;
const REQUEST_RETRY_BASE_DELAY_MS = 250;
const REQUEST_RETRY_MAX_DELAY_MS = 4000;
const SETTINGS_REQUEST_TIMEOUT_MS = 8000;
const AUTH_REFRESH_WINDOW_MS = 5 * 60 * 1000;
const DEFAULT_ACCESS_TOKEN_TTL_MS = 60 * 60 * 1000;
const DEV_BYPASS_STORAGE_KEY = "julia_dev_bypass";
const DEV_BYPASS_COOKIE_NAME = "julia_dev_bypass";
const DEV_BYPASS_HEADER_NAME = "X-Julia-Dev-Bypass";

export type DevBypassPersona = "developer" | "buyer";

let accessTokenExpiresAtMs: number | null = null;
let refreshTimer: ReturnType<typeof setTimeout> | null = null;
let refreshInFlight: Promise<void> | null = null;
let settingsRequestInFlight: Promise<SettingsPayload> | null = null;
let loginRedirectTriggered = false;
// eslint-disable-next-line @typescript-eslint/no-unused-vars
let refreshBootstrapAttempted = false;

function normalizeLoopbackBaseUrlForBrowser(value: string): string {
  const trimmed = value.trim().replace(/\/$/, "");
  if (!trimmed || !isBrowserRuntime() || !isLocalDevHost()) {
    return trimmed;
  }
  try {
    const url = new URL(trimmed);
    const host = url.hostname.trim().toLowerCase();
    if (isE2eMockApiUrl(url) && !isE2eAppHost()) {
      return url.protocol === "ws:" ? "ws://127.0.0.1:8000" : DEFAULT_LOCAL_API_BASE_URL;
    }
    if ((url.protocol === "http:" || url.protocol === "ws:") && (host === "localhost" || host === "::1" || host === "[::1]")) {
      url.hostname = "127.0.0.1";
      return url.toString().replace(/\/$/, "");
    }
  } catch {
    return trimmed;
  }
  return trimmed;
}

function isE2eMockApiUrl(url: URL): boolean {
  const host = url.hostname.trim().toLowerCase();
  return (
    (url.protocol === "http:" || url.protocol === "ws:") &&
    (host === "localhost" || host === "127.0.0.1" || host === "::1" || host === "[::1]") &&
    url.port === E2E_MOCK_API_PORT
  );
}

function resolveServerAuthToken(): string | null {
  if (typeof window !== "undefined") {
    return null;
  }
  const fromEnv = (process.env.API_BEARER_TOKEN ?? "").trim();
  return fromEnv || null;
}

async function fetchWithAbort(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const controller = new AbortController();
  const upstream = init.signal ?? (input instanceof Request ? input.signal : undefined);
  const relayAbort = () => controller.abort();
  if (upstream) {
    if (upstream.aborted) {
      controller.abort();
    } else {
      upstream.addEventListener("abort", relayAbort, { once: true });
    }
  }

  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } finally {
    if (upstream) {
      upstream.removeEventListener("abort", relayAbort);
    }
  }
}

function createAbortError(): Error {
  if (typeof DOMException === "function") {
    return new DOMException("The operation was aborted.", "AbortError");
  }
  const error = new Error("The operation was aborted.");
  error.name = "AbortError";
  return error;
}

function isAbortError(cause: unknown): boolean {
  return (
    typeof cause === "object" &&
    cause !== null &&
    "name" in cause &&
    String((cause as { name?: unknown }).name) === "AbortError"
  );
}

function createSettingsTimeoutError(): Error {
  return new Error("Settings took too long to load. Forge is using safe defaults here; reopen this panel to retry.");
}

function bindAbortSignal<T>(promise: Promise<T>, signal?: AbortSignal): Promise<T> {
  if (!signal) {
    return promise;
  }
  if (signal.aborted) {
    return Promise.reject(createAbortError());
  }
  return new Promise<T>((resolve, reject) => {
    const handleAbort = () => {
      signal.removeEventListener("abort", handleAbort);
      reject(createAbortError());
    };

    signal.addEventListener("abort", handleAbort, { once: true });
    promise.then(
      (value) => {
        signal.removeEventListener("abort", handleAbort);
        if (!signal.aborted) {
          resolve(value);
        }
      },
      (error) => {
        signal.removeEventListener("abort", handleAbort);
        reject(error);
      },
    );
  });
}

function isAuthPath(path: string): boolean {
  return path.startsWith("/api/auth/");
}

function isBrowserRuntime(): boolean {
  return typeof window !== "undefined";
}

function isTruthyFlag(value: unknown): boolean {
  const token = String(value ?? "").trim().toLowerCase();
  return token === "1" || token === "true" || token === "yes" || token === "on";
}

function normalizeDevBypassPersona(value: unknown): DevBypassPersona | null {
  const token = String(value ?? "").trim().toLowerCase();
  if (!token) {
    return null;
  }
  if (token === "buyer" || token === "user" || token === "customer") {
    return "buyer";
  }
  if (
    token === "developer" ||
    token === "dev" ||
    token === "admin" ||
    token === "seller" ||
    isTruthyFlag(token)
  ) {
    return "developer";
  }
  return null;
}

function getDevBypassCookiePersona(): DevBypassPersona | null {
  if (!isBrowserRuntime()) {
    return null;
  }
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const [name, ...rest] = part.trim().split("=");
    if (name !== DEV_BYPASS_COOKIE_NAME) {
      continue;
    }
    return normalizeDevBypassPersona(rest.join("="));
  }
  return null;
}

function isLocalDevHost(): boolean {
  if (!isBrowserRuntime()) {
    return false;
  }
  const host = String(window.location.hostname || "").trim().toLowerCase();
  return (
    host === "localhost" ||
    host === "127.0.0.1" ||
    host === "0.0.0.0" ||
    host === "::1" ||
    host.endsWith(".local") ||
    host.endsWith(".localhost")
  );
}

function isE2eAppHost(): boolean {
  if (!isBrowserRuntime() || !isLocalDevHost()) {
    return false;
  }
  return String(window.location.port || "").trim() === E2E_APP_PORT;
}

function persistDevBypassPersona(persona: DevBypassPersona): void {
  try {
    window.localStorage.setItem(DEV_BYPASS_STORAGE_KEY, persona);
  } catch {
    // Ignore storage write failures; cookie fallback still supports middleware bypass.
  }
  document.cookie = `${DEV_BYPASS_COOKIE_NAME}=${persona}; Path=/; Max-Age=2592000; SameSite=Lax`;
}

function getDevBypassPersonaRuntime(): DevBypassPersona | null {
  // Desktop mode must never use dev-bypass (contract requirement).
  if (isDesktopMode()) {
    return null;
  }
  if (!isDevModeEnabled()) {
    return null;
  }
  if (!isBrowserRuntime()) {
    return null;
  }
  try {
    const stored = normalizeDevBypassPersona(window.localStorage.getItem(DEV_BYPASS_STORAGE_KEY));
    if (stored) {
      return stored;
    }
  } catch {
    // Ignore storage read failures and fall back to cookie state.
  }
  const cookiePersona = getDevBypassCookiePersona();
  if (cookiePersona) {
    return cookiePersona;
  }
  if ((isLocalDevHost() || isDevModeEnabled()) && !isPublicOrAuthPathname(window.location.pathname)) {
    persistDevBypassPersona("developer");
    return "developer";
  }
  return null;
}

function isDevBypassEnabledRuntime(): boolean {
  return getDevBypassPersonaRuntime() !== null;
}

function parseEpochSeconds(value: unknown): number | null {
  const numeric = Number(value);
  if (!Number.isFinite(numeric) || numeric <= 0) {
    return null;
  }
  return Math.floor(numeric);
}

function clearRefreshTimer(): void {
  if (refreshTimer) {
    clearTimeout(refreshTimer);
    refreshTimer = null;
  }
}

function clearAuthSessionState(): void {
  accessTokenExpiresAtMs = null;
  refreshBootstrapAttempted = false;
  clearRefreshTimer();
}

export function isDevModeEnabled(): boolean {
  const explicit = String(process.env.NEXT_PUBLIC_JULIA_DEV_MODE ?? "").trim().toLowerCase();
  if (explicit === "0" || explicit === "false" || explicit === "no" || explicit === "off") {
    return false;
  }
  if (explicit === "1" || explicit === "true" || explicit === "yes" || explicit === "on") {
    return true;
  }
  if (!isBrowserRuntime()) {
    return true;
  }
  const host = String(window.location.hostname || "").trim().toLowerCase();
  return (
    host === "localhost" ||
    host === "127.0.0.1" ||
    host === "0.0.0.0" ||
    host === "::1" ||
    host.endsWith(".local") ||
    host.endsWith(".localhost")
  );
}

export function enableDevBypassMode(persona: DevBypassPersona = "developer"): void {
  if (!isDevModeEnabled() || !isBrowserRuntime()) {
    return;
  }
  const resolvedPersona = normalizeDevBypassPersona(persona) ?? "developer";
  persistDevBypassPersona(resolvedPersona);
  clearAuthSessionState();
  loginRedirectTriggered = false;
}

export function disableDevBypassMode(): void {
  if (!isBrowserRuntime()) {
    return;
  }
  try {
    window.localStorage.removeItem(DEV_BYPASS_STORAGE_KEY);
  } catch {
    // Ignore storage write failures; cookie clearing still supports middleware cleanup.
  }
  document.cookie = `${DEV_BYPASS_COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Lax`;
  clearAuthSessionState();
  loginRedirectTriggered = false;
}

function redirectToLogin(): void {
  // Desktop mode has no login page; never redirect.
  if (isDesktopMode()) {
    return;
  }
  if (!isBrowserRuntime() || loginRedirectTriggered) {
    return;
  }
  if (isPublicOrAuthPathname(window.location.pathname)) {
    return;
  }
  loginRedirectTriggered = true;
  const destination = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  const loginUrl = destination && destination !== "/" ? `/login?next=${encodeURIComponent(destination)}` : "/login";
  window.location.assign(loginUrl);
}

async function waitFor(ms: number): Promise<void> {
  await new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

function nextRetryDelayMs(attempt: number): number {
  const delay = REQUEST_RETRY_BASE_DELAY_MS * 2 ** Math.max(attempt - 1, 0);
  return Math.min(REQUEST_RETRY_MAX_DELAY_MS, delay);
}

async function parseRequestError(response: Response): Promise<Error> {
  const details = await response.text();
  let message = details || `Request failed with ${response.status}`;
  if (details) {
    try {
      const parsed = JSON.parse(details) as Partial<ApiErrorEnvelope>;
      if (typeof parsed.error?.message === "string" && parsed.error.message.trim()) {
        message = parsed.error.message;
      } else if (typeof parsed.detail === "string" && parsed.detail.trim()) {
        message = parsed.detail;
      }
    } catch {
      // Preserve raw text when response is not JSON.
    }
  }
  return new Error(message);
}

function scheduleProactiveRefresh(): void {
  if (!isBrowserRuntime()) {
    return;
  }
  clearRefreshTimer();
  if (accessTokenExpiresAtMs === null) {
    return;
  }
  const refreshAt = accessTokenExpiresAtMs - AUTH_REFRESH_WINDOW_MS;
  const delayMs = Math.max(1000, refreshAt - Date.now());
  refreshTimer = setTimeout(() => {
    refreshTimer = null;
    void refreshAuthSession().catch(() => {
      clearAuthSessionState();
      redirectToLogin();
    });
  }, delayMs);
}

function updateAuthExpiry(payload: { expires_at?: unknown } | null | undefined): void {
  refreshBootstrapAttempted = true;
  const epochSeconds = parseEpochSeconds(payload?.expires_at);
  if (epochSeconds !== null) {
    accessTokenExpiresAtMs = epochSeconds * 1000;
  } else if (accessTokenExpiresAtMs === null && isBrowserRuntime()) {
    accessTokenExpiresAtMs = Date.now() + DEFAULT_ACCESS_TOKEN_TTL_MS;
  }
  loginRedirectTriggered = false;
  scheduleProactiveRefresh();
}

async function refreshAuthSession(): Promise<void> {
  if (!isBrowserRuntime()) {
    return;
  }
  if (refreshInFlight) {
    return refreshInFlight;
  }
  refreshInFlight = (async () => {
    const response = await fetchWithAbort(`${API_BASE_URL}/api/auth/refresh`, {
      method: "POST",
      cache: "no-store",
      credentials: "include",
    });
    if (!response.ok) {
      throw await parseRequestError(response);
    }
    const payload = (await response.json()) as { expires_at?: unknown };
    updateAuthExpiry(payload);
  })().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

async function ensureFreshAuthSession(path: string): Promise<void> {
  // Desktop mode has no auth tokens to refresh.
  if (isDesktopMode()) {
    return;
  }
  if (!isBrowserRuntime() || isAuthPath(path)) {
    return;
  }
  if (accessTokenExpiresAtMs === null) {
    return;
  }
  if (Date.now() < accessTokenExpiresAtMs - AUTH_REFRESH_WINDOW_MS) {
    return;
  }
  try {
    await refreshAuthSession();
  } catch (cause) {
    clearAuthSessionState();
    redirectToLogin();
    throw cause;
  }
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

function applyApiAuthHeaders(headers: Headers): DevBypassPersona | null {
  // Desktop mode: no Authorization header, no dev-bypass header.
  if (isDesktopMode()) {
    return null;
  }
  if (!headers.has("Authorization")) {
    const token = resolveServerAuthToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }
  const devBypassPersona = getDevBypassPersonaRuntime();
  if (devBypassPersona && !headers.has(DEV_BYPASS_HEADER_NAME) && !headers.has("Authorization")) {
    headers.set(DEV_BYPASS_HEADER_NAME, devBypassPersona);
  }
  return devBypassPersona;
}

function applyRuntimeModeHeaders(headers: Headers): void {
  for (const [name, value] of Object.entries(getRuntimeModeRequestHeaders())) {
    if (!headers.has(name)) {
      headers.set(name, value);
    }
  }
}

export async function fetchApi(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  if (input instanceof Request) {
    const requestUrl = new URL(input.url, API_BASE_URL);
    await ensureFreshAuthSession(requestUrl.pathname);

    const headers = new Headers(input.headers);
    applyRuntimeModeHeaders(headers);
    applyApiAuthHeaders(headers);

    const requestWithAuth = new Request(input, { headers });
    return fetchWithAbort(requestWithAuth, {
      ...init,
      cache: "no-store",
      credentials: "include",
    });
  }

  const targetUrl =
    typeof input === "string" && input.startsWith("/")
      ? `${API_BASE_URL}${input}`
      : input instanceof URL
        ? input.toString()
        : String(input);
  const requestUrl = new URL(targetUrl, API_BASE_URL);
  await ensureFreshAuthSession(requestUrl.pathname);

  const headers = new Headers(init.headers);
  applyRuntimeModeHeaders(headers);
  applyApiAuthHeaders(headers);

  return fetchWithAbort(targetUrl, {
    ...init,
    headers,
    cache: "no-store",
    credentials: "include",
  });
}

export async function transcribeVoiceAudio(payload: {
  audio: string;
  mime?: string;
  model?: string;
}): Promise<{ text: string }> {
  return request<{ text: string }>("/api/voice/stt", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function synthesizeVoiceSpeech(text: string): Promise<Blob> {
  const pathToken = "/api/voice/tts";
  await ensureFreshAuthSession(pathToken);
  const headers = new Headers({ "Content-Type": "application/json" });
  applyRuntimeModeHeaders(headers);
  applyApiAuthHeaders(headers);

  const response = await fetchWithAbort(`${API_BASE_URL}${pathToken}`, {
    method: "POST",
    headers,
    cache: "no-store",
    credentials: "include",
    body: JSON.stringify({ text }),
  });
  if (!response.ok) {
    throw await parseRequestError(response);
  }
  return response.blob();
}

export async function request<T>(path: ApiPath | string, init: RequestInit = {}): Promise<T> {
  const pathToken = String(path);
  await ensureFreshAuthSession(pathToken);
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  applyRuntimeModeHeaders(headers);
  const devBypassPersona = applyApiAuthHeaders(headers);

  let unauthorizedRetried = false;
  // Voice calls carry a whole recording (or a TTS text) to a paid provider and the backend already
  // retries the provider itself: one failure is reported to the user, never re-sent four times.
  const retryLimit = pathToken.startsWith("/api/voice/") ? 0 : REQUEST_RETRY_LIMIT;

  for (let attempt = 0; attempt <= retryLimit; attempt += 1) {
    let response: Response;
    try {
      response = await fetchWithAbort(`${API_BASE_URL}${pathToken}`, {
        ...init,
        headers,
        cache: "no-store",
        credentials: "include",
      });
    } catch (cause) {
      if (isAbortError(cause)) {
        throw cause;
      }
      if (attempt < retryLimit) {
        await waitFor(nextRetryDelayMs(attempt + 1));
        continue;
      }
      throw cause;
    }

    if (response.status === 401 && !isAuthPath(pathToken) && !unauthorizedRetried && !devBypassPersona) {
      unauthorizedRetried = true;
      try {
        await refreshAuthSession();
      } catch (cause) {
        clearAuthSessionState();
        redirectToLogin();
        throw cause;
      }
      continue;
    }

    if (response.status >= 500 && attempt < retryLimit) {
      await waitFor(nextRetryDelayMs(attempt + 1));
      continue;
    }

    if (!response.ok) {
      throw await parseRequestError(response);
    }

    const payload = (await response.json()) as T;
    if (pathToken === "/api/auth/logout") {
      disableDevBypassMode();
    } else if (
      isAuthPath(pathToken) &&
      typeof payload === "object" &&
      payload !== null &&
      "expires_at" in (payload as Record<string, unknown>)
    ) {
      updateAuthExpiry(payload as { expires_at?: unknown });
    }
    return payload;
  }

  throw new Error("Request retry attempts exhausted.");
}

function nonstopControlBody(options: NonstopControlOptions = {}): Record<string, unknown> {
  const body: Record<string, unknown> = {
    client_action_id:
      options.clientActionId ?? `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  };
  if (typeof options.maxIterations === "number") {
    body.max_iterations = options.maxIterations;
  }
  if (options.reason) {
    body.reason = options.reason;
  }
  return body;
}

export function listNonstopRuns(params: {
  projectId?: string | null;
  sessionId?: string | null;
  status?: string | null;
  limit?: number;
  signal?: AbortSignal;
} = {}): Promise<NonstopRunListResponse> {
  const search = new URLSearchParams();
  if (params.projectId) search.set("project_id", params.projectId);
  if (params.sessionId) search.set("session_id", params.sessionId);
  if (params.status) search.set("status", params.status);
  if (params.limit) search.set("limit", String(params.limit));
  const suffix = search.toString();
  return request<NonstopRunListResponse>(`/api/nonstop/runs${suffix ? `?${suffix}` : ""}`, {
    signal: params.signal,
  });
}

export function getNonstopRun(runId: string, signal?: AbortSignal): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}`, { signal });
}

export function startNonstopRun(payload: NonstopRunCreatePayload): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>("/api/nonstop/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runNonstopIteration(
  runId: string,
  options: NonstopControlOptions = {},
): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}/iterations`, {
    method: "POST",
    body: JSON.stringify(nonstopControlBody(options)),
    signal: options.signal,
  });
}

export function pauseNonstopRun(
  runId: string,
  options: NonstopControlOptions = {},
): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}/pause`, {
    method: "POST",
    body: JSON.stringify(nonstopControlBody(options)),
    signal: options.signal,
  });
}

export function resumeNonstopRun(
  runId: string,
  options: NonstopControlOptions = {},
): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}/resume`, {
    method: "POST",
    body: JSON.stringify(nonstopControlBody(options)),
    signal: options.signal,
  });
}

export function stopNonstopRun(
  runId: string,
  options: NonstopControlOptions = {},
): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}/stop`, {
    method: "POST",
    body: JSON.stringify(nonstopControlBody(options)),
    signal: options.signal,
  });
}

export function retryNonstopRun(
  runId: string,
  options: NonstopControlOptions = {},
): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}/retry`, {
    method: "POST",
    body: JSON.stringify(nonstopControlBody(options)),
    signal: options.signal,
  });
}

export function recoverNonstopRun(
  runId: string,
  options: NonstopControlOptions = {},
): Promise<NonstopRunResponse> {
  return request<NonstopRunResponse>(`/api/nonstop/runs/${encodeURIComponent(runId)}/recover`, {
    method: "POST",
    body: JSON.stringify(nonstopControlBody(options)),
    signal: options.signal,
  });
}

function superMultiAgentControlBody(options: SuperMultiAgentControlOptions = {}): Record<string, unknown> {
  return options.reason ? { reason: options.reason } : {};
}

export type ProjectConversationMessage = {
  id?: string;
  role?: string;
  content?: string;
  text?: string;
  turn_id?: string;
  created_at?: string;
  annotations?: Record<string, unknown>[];
  hierarchy_run?: Record<string, unknown>;
  hierarchy_run_id?: string;
  hierarchy_mode?: string;
  tokens?: Record<string, unknown>;
  usage?: Record<string, unknown>;
  [key: string]: unknown;
};

export type ProjectConversation = {
  id: string;
  user_id?: string;
  project_id?: string;
  summary?: string;
  created_at?: string;
  messages?: ProjectConversationMessage[];
  [key: string]: unknown;
};

export function listProjectConversations(
  projectId: string,
  signal?: AbortSignal,
): Promise<{ conversations: ProjectConversation[] }> {
  return request(`/api/projects/${encodeURIComponent(projectId)}/conversations`, {
    method: "GET",
    signal,
  });
}

export function getProjectConversation(
  projectId: string,
  conversationId: string,
  signal?: AbortSignal,
): Promise<{ conversation: ProjectConversation }> {
  return request(
    `/api/projects/${encodeURIComponent(projectId)}/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "GET",
      signal,
    },
  );
}

export function getSuperMultiAgentRun(
  runId: string,
  signal?: AbortSignal,
): Promise<SuperMultiAgentRunResponse> {
  return request<SuperMultiAgentRunResponse>(
    `/api/super-multi-agent/runs/${encodeURIComponent(runId)}`,
    { signal },
  );
}

export function pauseSuperMultiAgentRun(
  runId: string,
  options: SuperMultiAgentControlOptions = {},
): Promise<SuperMultiAgentRunResponse> {
  return request<SuperMultiAgentRunResponse>(
    `/api/super-multi-agent/runs/${encodeURIComponent(runId)}/pause`,
    {
      method: "POST",
      body: JSON.stringify(superMultiAgentControlBody(options)),
      signal: options.signal,
    },
  );
}

export function stopSuperMultiAgentRun(
  runId: string,
  options: SuperMultiAgentControlOptions = {},
): Promise<SuperMultiAgentRunResponse> {
  return request<SuperMultiAgentRunResponse>(
    `/api/super-multi-agent/runs/${encodeURIComponent(runId)}/stop`,
    {
      method: "POST",
      body: JSON.stringify(superMultiAgentControlBody(options)),
      signal: options.signal,
    },
  );
}

export function recoverSuperMultiAgentRun(
  runId: string,
  options: SuperMultiAgentControlOptions = {},
): Promise<SuperMultiAgentRunResponse> {
  return request<SuperMultiAgentRunResponse>(
    `/api/super-multi-agent/runs/${encodeURIComponent(runId)}/recover`,
    {
      method: "POST",
      body: JSON.stringify(superMultiAgentControlBody(options)),
      signal: options.signal,
    },
  );
}

export function retrySuperMultiAgentCommand(
  runId: string,
  commandId: string,
  options: SuperMultiAgentControlOptions = {},
): Promise<SuperMultiAgentRunResponse> {
  return request<SuperMultiAgentRunResponse>(
    `/api/super-multi-agent/runs/${encodeURIComponent(runId)}/commands/${encodeURIComponent(commandId)}/retry`,
    {
      method: "POST",
      body: JSON.stringify(superMultiAgentControlBody(options)),
      signal: options.signal,
    },
  );
}

function getWebSocketBaseUrl(): URL {
  const explicitWebSocketUrl = (process.env.NEXT_PUBLIC_WS_URL ?? "").trim();
  if (explicitWebSocketUrl) {
    const explicit = /^[a-z][a-z\d+\-.]*:\/\//i.test(explicitWebSocketUrl)
      ? explicitWebSocketUrl
      : `ws://${explicitWebSocketUrl}`;
    const socketUrl = new URL(normalizeLoopbackBaseUrlForBrowser(explicit));
    if (socketUrl.protocol === "http:") {
      socketUrl.protocol = "ws:";
    } else if (socketUrl.protocol === "https:") {
      socketUrl.protocol = "wss:";
    }
    return socketUrl;
  }

  const socketUrl = new URL(API_BASE_URL);
  if (socketUrl.protocol === "https:") {
    socketUrl.protocol = "wss:";
  } else if (socketUrl.protocol === "http:") {
    socketUrl.protocol = "ws:";
  }
  return socketUrl;
}

export async function getAgentWebSocketUrl(): Promise<string> {
  const socketUrl = getWebSocketBaseUrl();
  const basePath = socketUrl.pathname.replace(/\/$/, "");
  socketUrl.pathname = `${basePath}/ws/agent`;
  socketUrl.searchParams.set("protocol", API_PROTOCOL_VERSION);
  const runtimeHeaders = getRuntimeModeRequestHeaders();
  socketUrl.searchParams.set("forge_runtime_mode", getActiveForgeRuntimeMode());
  if (runtimeHeaders[FORGEFORA_SELF_DEV_HEADER_NAME]) {
    socketUrl.searchParams.set("forgefora_self_dev", runtimeHeaders[FORGEFORA_SELF_DEV_HEADER_NAME]);
  }
  // Desktop mode: no dev_bypass query param (contract requirement).
  if (!isDesktopMode() && isDevBypassEnabledRuntime()) {
    socketUrl.searchParams.set("dev_bypass", "1");
  }
  return socketUrl.toString();
}

export function runAgentTool(name: string, args: Record<string, unknown> = {}) {
  return request<{ result: unknown }>("/api/agent/tool", {
    method: "POST",
    body: JSON.stringify({ name, args }),
  });
}

export function resetAgent() {
  return request<{ reset: boolean }>("/api/agent/reset", {
    method: "POST",
  });
}

export interface SelectionLockRequest {
  session_id: string;
  turn_id?: string | null;
  proposal_id?: string | null;
  approved_tool_ids?: string[];
  approved_agent_ids?: string[];
  approved_by?: string;
}

export function lockSelectionProposal(payload: SelectionLockRequest) {
  return request<{
    session_id: string;
    turn_id?: string | null;
    source: string;
    proposal_selection?: Record<string, unknown> | null;
    execution_scope?: Record<string, unknown> | null;
  }>("/api/agent/selection/lock", {
    method: "POST",
    body: JSON.stringify({ ...payload }),
  });
}

export function loginWithPassword(email: string, password: string) {
  return request<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function signupWithPassword(email: string, password: string, name = "", username = "") {
  return request<AuthResponse>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify({ email, password, name, username }),
  });
}

export function verifySignupEmailCode(
  challengeId: string,
  code: string,
  email: string,
  password: string,
  name = "",
  username = "",
) {
  return request<AuthResponse>("/api/auth/signup/verify-email-code", {
    method: "POST",
    body: JSON.stringify({
      challenge_id: challengeId,
      code,
      email,
      password,
      name,
      username,
    }),
  });
}

export function startOAuth(provider: "google" | "github") {
  return request<OAuthStartResponse>(`/api/auth/oauth/${provider}`, {
    method: "POST",
  });
}

export function exchangeOAuthSession(accessToken: string, refreshToken: string) {
  return request<AuthResponse>("/api/auth/oauth/session", {
    method: "POST",
    body: JSON.stringify({
      access_token: accessToken,
      refresh_token: refreshToken,
    }),
  });
}

export function verifyLoginEmailCode(challengeId: string, code: string) {
  return request<AuthResponse>("/api/auth/login/verify-email-code", {
    method: "POST",
    body: JSON.stringify({
      challenge_id: challengeId,
      code,
    }),
  });
}

export function resendAuthEmailCode(challengeId: string) {
  return request<AuthResponse>("/api/auth/email-code/resend", {
    method: "POST",
    body: JSON.stringify({
      challenge_id: challengeId,
    }),
  });
}

export function getCurrentUser(signal?: AbortSignal): Promise<CurrentUserResponse> {
  // Desktop mode: return synthetic local owner (auth routes not mounted).
  if (isDesktopMode()) {
    return Promise.resolve({
      user: {
        id: "local-owner",
        email: "owner@forge.local",
        name: "Forge User",
        roles: ["admin", "buyer"],
        is_admin: true,
        is_seller: false,
      },
    });
  }
  return request<CurrentUserResponse>("/api/auth/me", { signal });
}

export function getAccountProfile(signal?: AbortSignal): Promise<AccountProfile> {
  // Desktop mode: return synthetic profile (account routes not mounted).
  if (isDesktopMode()) {
    const now = new Date().toISOString();
    return Promise.resolve({
      user_id: "local-owner",
      email: "owner@forge.local",
      username: "forge-user",
      forge_name: "Forge User",
      display_name: "Forge User",
      avatar_url: "",
      bio: "",
      member_number: 1,
      member_label: "Founding Member",
      card_title: "Forge for forge-user",
      plan_tier: "desktop",
      storage_used_bytes: 0,
      storage_cap_bytes: 0,
      roles: ["admin", "buyer"],
      is_admin: true,
      is_seller: false,
      auth_provider_hints: [],
      forge_name_set_at: now,
      needs_forge_name: false,
      username_last_changed_at: null,
      username_can_change_at: null,
      username_change_cooldown_days: 0,
      created_at: now,
      updated_at: now,
    });
  }
  return request<AccountProfile>("/api/account/profile", { signal });
}

export function updateAccountProfile(payload: {
  username?: string;
  display_name?: string;
  avatar_url?: string;
  bio?: string;
}) {
  return request<AccountProfile>("/api/account/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function setAccountForgeName(forgeName: string) {
  return request<AccountProfile>("/api/account/forge-name", {
    method: "POST",
    body: JSON.stringify({ forge_name: forgeName }),
  });
}

export function getAccountSessions(signal?: AbortSignal) {
  return request<AccountSessionsResponse>("/api/account/sessions", { signal });
}

export function revokeAccountSession(sessionId: string) {
  return request<{ session_id: string; revoked: boolean }>(
    `/api/account/sessions/${encodeURIComponent(sessionId)}`,
    {
      method: "DELETE",
    },
  );
}

export function getAccountLimits(signal?: AbortSignal) {
  return request<AccountLimitsResponse>("/api/account/limits", { signal });
}

export function logoutAuth(): Promise<{ logged_out: boolean }> {
  // Desktop mode: no auth to log out from.
  if (isDesktopMode()) {
    return Promise.resolve({ logged_out: true });
  }
  return request<{ logged_out: boolean }>("/api/auth/logout", {
    method: "POST",
  });
}

export function requestPasswordReset(email: string) {
  return request<PasswordResetRequestResponse>("/api/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function resetPasswordWithToken(token: string, password: string) {
  return request<PasswordResetResponse>("/api/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ token, password }),
  });
}

export function getAgentBudget(signal?: AbortSignal) {
  return request<AgentBudget>("/api/agent/budget", { signal });
}

export function getSettings(signal?: AbortSignal) {
  if (!settingsRequestInFlight) {
    const controller = new AbortController();
    let timedOut = false;
    const timeoutId = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, SETTINGS_REQUEST_TIMEOUT_MS);
    settingsRequestInFlight = request<SettingsPayload>("/api/settings", { signal: controller.signal }).catch((cause) => {
      if (timedOut && isAbortError(cause)) {
        throw createSettingsTimeoutError();
      }
      throw cause;
    }).finally(() => {
      clearTimeout(timeoutId);
      settingsRequestInFlight = null;
    });
  }
  return bindAbortSignal(settingsRequestInFlight, signal);
}

export function getSettingsSchema(signal?: AbortSignal) {
  return request<SettingsSchemaResponse>("/api/settings/schema", { signal });
}

export function updateSettings(settings: Record<string, unknown>) {
  return request<SettingsPayload>("/api/settings", {
    method: "PATCH",
    body: JSON.stringify({ settings }),
  });
}

export function resetSettings() {
  return request<SettingsPayload>("/api/settings/reset", {
    method: "POST",
  });
}

export function getWorkspaceState(signal?: AbortSignal) {
  return request<WorkspaceStateSnapshot>("/api/runtime/workspace-state", { signal });
}

export function updateWorkspaceState(
  state: Record<string, unknown>,
  options?: {
    activate?: boolean;
    commitTemplate?: boolean;
  },
) {
  return request<WorkspaceStateSnapshot>("/api/runtime/workspace-state", {
    method: "PATCH",
    body: JSON.stringify({
      state,
      activate: options?.activate ?? true,
      commit_template: options?.commitTemplate ?? false,
    }),
  });
}

export function listRuntimeFiles(
  options?: {
    limit?: number;
    projectId?: string | null;
    role?: string | null;
    favorite?: boolean | null;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.limit) query.set("limit", String(options.limit));
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.role) query.set("role", options.role);
  if (typeof options?.favorite === "boolean") query.set("favorite", String(options.favorite));
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<RuntimeFilesListResponse>(`/api/runtime/files${suffix}`, { signal }).then((response) => ({
    count: typeof response?.count === "number" ? response.count : 0,
    files: Array.isArray(response?.files) ? response.files.map(normalizeRuntimeFileRecord) : [],
  }));
}

export function listProjectWorkspaceFiles(
  options: { projectId: string; query?: string; limit?: number },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options.query?.trim()) query.set("query", options.query.trim());
  if (options.limit) query.set("limit", String(options.limit));
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ProjectWorkspaceFilesResponse>(
    `/api/projects/${encodeURIComponent(options.projectId)}/workspace-files${suffix}`,
    { signal },
  ).then((response) => ({
    workspace_path: typeof response?.workspace_path === "string" && response.workspace_path.trim()
      ? response.workspace_path
      : null,
    files: Array.isArray(response?.files)
      ? response.files
        .map(normalizeWorkspaceFileSummary)
        .filter((file): file is WorkspaceFileSummary => file !== null)
      : [],
  }));
}

function normalizeWorkspaceFileSummary(record: unknown): WorkspaceFileSummary | null {
  if (!record || typeof record !== "object") return null;
  const candidate = record as {
    file_id?: unknown;
    location?: unknown;
    title?: unknown;
    media_type?: unknown;
    size_bytes?: unknown;
  };
  const location = String(candidate.location ?? "").trim();
  if (!location) return null;
  return {
    file_id: String(candidate.file_id ?? "").trim(),
    location,
    title: String(candidate.title ?? "").trim() || location.split("/").pop() || location,
    media_type: String(candidate.media_type ?? "").trim() || undefined,
    size_bytes: typeof candidate.size_bytes === "number" ? candidate.size_bytes : undefined,
  };
}

export function createRuntimeFile(payload: {
  project_id?: string | null;
  path?: string;
  filename?: string;
  content?: string;
  content_base64?: string;
  media_type?: string;
  source?: string;
  title?: string;
  description?: string;
  notes?: string;
  tags?: string[];
  role?: string;
  favorite?: boolean;
  archived?: boolean;
  query_id?: string | null;
  related_vision_ids?: string[];
  source_tool_name?: string;
}) {
  return request<RuntimeFileRecord>("/api/runtime/files", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then(normalizeRuntimeFileRecord);
}

export function getRuntimeFileContent(
  fileId: string,
  options?: { projectId?: string | null; signal?: AbortSignal },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<RuntimeFileContentResponse>(
    `/api/runtime/files/${encodeURIComponent(fileId)}/content${suffix}`,
    { signal: options?.signal },
  ).then(normalizeRuntimeFileContentResponse);
}

function filenameFromContentDisposition(header: string | null | undefined): string {
  const token = String(header ?? "").trim();
  if (!token) return "";
  const utf8 = /filename\*=(?:UTF-8''|utf-8'')([^;]+)/i.exec(token);
  if (utf8?.[1]) {
    try {
      return decodeURIComponent(utf8[1].trim().replace(/^["']|["']$/g, ""));
    } catch {
      return utf8[1].trim().replace(/^["']|["']$/g, "");
    }
  }
  const quoted = /filename="([^"]+)"/i.exec(token);
  if (quoted?.[1]) return quoted[1];
  const plain = /filename=([^;]+)/i.exec(token);
  return (plain?.[1] ?? "").trim().replace(/^["']|["']$/g, "");
}

function triggerBrowserDownload(blob: Blob, filename: string): void {
  const href = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = filename || "download";
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(href);
}

export async function downloadRuntimeFile(
  fileId: string,
  options?: { projectId?: string | null; filename?: string; signal?: AbortSignal },
): Promise<void> {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  const pathToken = `/api/runtime/files/${encodeURIComponent(fileId)}/download${suffix}`;
  await ensureFreshAuthSession(pathToken);
  const headers = new Headers();
  applyRuntimeModeHeaders(headers);
  applyApiAuthHeaders(headers);

  const response = await fetchWithAbort(`${API_BASE_URL}${pathToken}`, {
    method: "GET",
    headers,
    cache: "no-store",
    credentials: "include",
    signal: options?.signal,
  });
  if (!response.ok) {
    throw await parseRequestError(response);
  }
  const blob = await response.blob();
  const filename =
    String(options?.filename ?? "").trim() ||
    filenameFromContentDisposition(response.headers.get("Content-Disposition")) ||
    "download";
  triggerBrowserDownload(blob, filename);
}

export function updateRuntimeFileContent(
  fileId: string,
  payload: { project_id?: string | null; content: string },
) {
  return request<RuntimeFileContentResponse>(`/api/runtime/files/${encodeURIComponent(fileId)}/content`, {
    method: "PUT",
    body: JSON.stringify(payload),
  }).then(normalizeRuntimeFileContentResponse);
}

export function getRuntimeFilePreview(
  fileId: string,
  options?: { projectId?: string | null; signal?: AbortSignal },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<RuntimeFilePreviewResponse>(
    `/api/runtime/files/${encodeURIComponent(fileId)}/preview${suffix}`,
    { signal: options?.signal },
  ).then(normalizeRuntimeFilePreviewResponse);
}

export function updateRuntimeFile(
  fileId: string,
  payload: {
    project_id?: string | null;
    path?: string;
    title?: string;
    description?: string;
    notes?: string;
    tags?: string[];
    role?: string;
    favorite?: boolean;
    archived?: boolean;
  },
) {
  return request<RuntimeFileRecord>(`/api/runtime/files/${encodeURIComponent(fileId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }).then(normalizeRuntimeFileRecord);
}

export function deleteRuntimeFile(
  fileId: string,
  options?: { projectId?: string | null; deleteFile?: boolean },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  if (typeof options?.deleteFile === "boolean") query.set("delete_file", String(options.deleteFile));
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ file_id: string; deleted: boolean }>(`/api/runtime/files/${encodeURIComponent(fileId)}${suffix}`, {
      method: "DELETE",
    });
}

export function transferRuntimeFile(
  fileId: string,
  payload: {
    source_project_id?: string | null;
    target_project_id: string;
    path?: string;
    mode?: RuntimeFileTransferMode;
  },
) {
  return request<RuntimeFileTransferResponse>(`/api/runtime/files/${encodeURIComponent(fileId)}/transfer`, {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((response) => ({
    ...response,
    file: normalizeRuntimeFileRecord(response?.file),
    mode: response?.mode === "move" ? "move" : "copy",
    source_file_id: asString(response?.source_file_id),
    source_project_id: asOptionalString(response?.source_project_id),
    target_project_id: asOptionalString(response?.target_project_id),
  }));
}

export function listRuntimeRunnableFiles(
  options?: { projectId?: string | null; signal?: AbortSignal },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<RuntimeRunnableFilesListResponse>(`/api/runtime/runnable-files${suffix}`, {
    signal: options?.signal,
  }).then(normalizeRuntimeRunnableFilesListResponse);
}

export function runRuntimeRunnableFile(
  runnableFileId: string,
  payload: RuntimeRunnableFileRunRequest,
) {
  return request<RuntimeRunnableFileRunResponse>(
    `/api/runtime/runnable-files/${encodeURIComponent(runnableFileId)}/run`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  ).then(normalizeRuntimeRunnableFileRunResponse);
}

export function listRuns(
  options?: { projectId?: string | null; signal?: AbortSignal },
): Promise<RunsListResponse> {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<RunsListResponse>(`/api/runtime/runs${suffix}`, {
    signal: options?.signal,
  }).then(normalizeRunsListResponse);
}

export function createRun(payload: RunCreatePayload): Promise<RunRecord> {
  return request<RunRecord>("/api/runtime/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then(normalizeRunRecord);
}

export function updateRun(
  runId: string,
  payload: RunUpdatePayload,
): Promise<RunRecord> {
  return request<RunRecord>(
    `/api/runtime/runs/${encodeURIComponent(runId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  ).then(normalizeRunRecord);
}

export function deleteRun(
  runId: string,
  options?: { projectId?: string | null },
): Promise<{ run_id: string; deleted: boolean }> {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ run_id: string; deleted: boolean }>(
    `/api/runtime/runs/${encodeURIComponent(runId)}${suffix}`,
    { method: "DELETE" },
  );
}

export function executeRun(
  runId: string,
  payload: RunExecutePayload,
): Promise<RunExecuteResponse> {
  return request<RunExecuteResponse>(
    `/api/runtime/runs/${encodeURIComponent(runId)}/execute`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  ).then(normalizeRunExecuteResponse);
}

export function stopRun(
  runId: string,
  payload: { project_id: string },
): Promise<RunExecuteResponse> {
  return request<RunExecuteResponse>(
    `/api/runtime/runs/${encodeURIComponent(runId)}/stop`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  ).then(normalizeRunExecuteResponse);
}

export function getRunStatus(
  runId: string,
  options: { projectId: string; signal?: AbortSignal },
): Promise<RunExecuteResponse> {
  const params = new URLSearchParams({ project_id: options.projectId });
  return request<RunExecuteResponse>(
    `/api/runtime/runs/${encodeURIComponent(runId)}/status?${params}`,
    {
      signal: options.signal,
    },
  ).then(normalizeRunExecuteResponse);
}

function isAbortSignal(value: unknown): value is AbortSignal {
  return typeof AbortSignal !== "undefined" && value instanceof AbortSignal;
}

export function listTools(
  options?: { projectId?: string | null; includeHidden?: boolean } | AbortSignal,
  signal?: AbortSignal,
) {
  const resolvedOptions = isAbortSignal(options) ? undefined : options;
  const resolvedSignal = isAbortSignal(options) ? options : signal;
  const normalizeToolType = (value: unknown): string => {
    const raw = String(value ?? "").trim().toLowerCase();
    return raw === "legacy-image" ? "file" : raw || "system";
  };
  const query = new URLSearchParams();
  if (resolvedOptions?.projectId) query.set("project_id", resolvedOptions.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ToolsListResponse>(`/api/tools${suffix}`, { signal: resolvedSignal }).then((payload) => ({
    tools: Array.isArray(payload?.tools)
      ? payload.tools
          .filter((tool) => resolvedOptions?.includeHidden || isVisibleUserTool(tool))
          .map((tool) =>
            normalizeUserToolRecord({
              ...tool,
              tool_type: normalizeToolType(tool?.tool_type),
            }),
          )
      : [],
  }));
}

export function updateTool(
  toolId: string,
  payload: { enabled?: boolean; parameters?: Record<string, unknown> },
  options?: { projectId?: string | null },
) {
  const normalizeToolType = (value: unknown): string => {
    const raw = String(value ?? "").trim().toLowerCase();
    return raw === "legacy-image" ? "file" : raw || "system";
  };
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ToolUpdateResponse>(`/api/tools/${encodeURIComponent(toolId)}${suffix}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }).then((response) => ({
    tool: normalizeUserToolRecord({
      ...response.tool,
      tool_type: normalizeToolType(response?.tool?.tool_type),
    }),
  }));
}

export function createTool(
  payload: ToolCreatePayload,
  options?: { projectId?: string | null },
) {
  const normalizeToolType = (value: unknown): string => {
    const raw = String(value ?? "").trim().toLowerCase();
    return raw === "legacy-image" ? "file" : raw || "system";
  };
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ registered?: boolean; tool: ToolRecord }>(`/api/tools${suffix}`, {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((response) => ({
    registered: response.registered !== false,
    tool: normalizeUserToolRecord({
      ...response.tool,
      tool_type: normalizeToolType(response?.tool?.tool_type),
    }),
  }));
}

export function testTool(
  toolId: string,
  payload: { arguments?: Record<string, unknown> } = {},
  options?: { projectId?: string | null },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ToolTestResponse>(`/api/tools/${encodeURIComponent(toolId)}/test${suffix}`, {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((response) => ({
    ...response,
    tool: response.tool ? normalizeUserToolRecord(response.tool) : response.tool,
  }));
}

export function deleteTool(
  toolId: string,
  options?: { projectId?: string | null },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ tool_id?: string; tool_name?: string; deleted: boolean }>(
    `/api/tools/${encodeURIComponent(toolId)}${suffix}`,
    { method: "DELETE" },
  );
}

// ---------------------------------------------------------------------------
// Project skills
// ---------------------------------------------------------------------------

export interface SkillRecord {
  id: string;
  user_id?: string;
  project_id: string;
  name: string;
  trigger_description: string;
  body: string;
  enabled: boolean;
  builtin?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface SkillsListResponse {
  skills: SkillRecord[];
}

export interface SkillMutationResponse {
  skill: SkillRecord;
}

export function listSkills(
  options?: { projectId?: string | null; enabledOnly?: boolean } | AbortSignal,
  signal?: AbortSignal,
) {
  const resolvedOptions = isAbortSignal(options) ? undefined : options;
  const resolvedSignal = isAbortSignal(options) ? options : signal;
  const query = new URLSearchParams();
  if (resolvedOptions?.projectId) query.set("project_id", resolvedOptions.projectId);
  if (resolvedOptions?.enabledOnly) query.set("enabled_only", "true");
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<SkillsListResponse>(`/api/skills${suffix}`, { signal: resolvedSignal });
}

export function listBuiltinSkills(signal?: AbortSignal) {
  return request<SkillsListResponse>("/api/skills/builtins/list", { signal });
}

export function createSkill(payload: {
  project_id: string;
  name: string;
  trigger_description?: string;
  body?: string;
  enabled?: boolean;
}) {
  return request<SkillMutationResponse>("/api/skills", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSkill(
  skillId: string,
  payload: { trigger_description?: string; body?: string; enabled?: boolean },
  options?: { projectId?: string | null },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<SkillMutationResponse>(
    `/api/skills/${encodeURIComponent(skillId)}${suffix}`,
    { method: "PATCH", body: JSON.stringify(payload) },
  );
}

export function deleteSkill(
  skillId: string,
  options?: { projectId?: string | null },
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ skill_id?: string; skill_name?: string; deleted: boolean }>(
    `/api/skills/${encodeURIComponent(skillId)}${suffix}`,
    { method: "DELETE" },
  );
}

export function listPlugins(signal?: AbortSignal) {
  return request<PluginListResponse>("/api/packages", { signal });
}

export function getPlugin(pluginId: string, signal?: AbortSignal) {
  return request<PluginRecord>(`/api/packages/${encodeURIComponent(pluginId)}`, { signal });
}

export function installPlugin(pluginId: string) {
  return request<PluginRecord>(`/api/packages/${encodeURIComponent(pluginId)}/install`, {
    method: "POST",
  });
}

export function uninstallPlugin(pluginId: string) {
  return request<{ plugin_id: string; uninstalled: boolean }>(
    `/api/packages/${encodeURIComponent(pluginId)}/uninstall`,
    {
      method: "POST",
    },
  );
}

export function enablePlugin(pluginId: string) {
  return request<PluginRecord>(`/api/packages/${encodeURIComponent(pluginId)}/enable`, {
    method: "POST",
  });
}

export function disablePlugin(pluginId: string) {
  return request<PluginRecord>(`/api/packages/${encodeURIComponent(pluginId)}/disable`, {
    method: "POST",
  });
}

export function rollbackPlugin(pluginId: string, version?: string) {
  const query = new URLSearchParams();
  if (version) {
    query.set("version", version);
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<PluginRecord>(`/api/packages/${encodeURIComponent(pluginId)}/rollback${suffix}`, {
    method: "POST",
  });
}

export function applyPreset(presetId: string) {
  return request<{ preset_id: string; applied: boolean }>(
    `/api/packages/preset/${encodeURIComponent(presetId)}/apply`,
    {
      method: "POST",
    },
  );
}

export function listMarketplacePlugins(page = 1, perPage = 20, signal?: AbortSignal) {
  const query = new URLSearchParams({
    page: String(page),
    per_page: String(perPage),
  });
  return request<PluginMarketplaceResponse>(`/api/packages/marketplace?${query.toString()}`, { signal });
}

export function uploadPlugin(payload: UploadPluginPayload) {
  return request<{ plugin: PluginRecord; package?: PluginRecord }>("/api/packages/upload", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createPluginCheckout(pluginId: string) {
  return request<PluginCheckoutResponse>(`/api/billing/packages/${encodeURIComponent(pluginId)}/checkout`, {
    method: "POST",
  });
}

export function createSellerOnboarding(payload: { refresh_url?: string; return_url?: string } = {}) {
  return request<Record<string, unknown>>("/api/billing/seller/onboarding", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSubscriptionStatus(signal?: AbortSignal): Promise<SubscriptionStatus> {
  // Desktop mode: return synthetic subscription (billing routes not mounted).
  if (isDesktopMode()) {
    return Promise.resolve({
      user_id: "local-owner",
      plan_id: "desktop",
      status: "active",
      provider: null,
      started_at: null,
      current_period_end: null,
      purchased_plugin_ids: [],
    });
  }
  return request<SubscriptionStatus>("/api/billing/subscription", { signal });
}

export function startSubscription(planId: string) {
  return request<SubscriptionStatus>("/api/billing/subscription", {
    method: "POST",
    body: JSON.stringify({ plan_id: planId }),
  });
}

export function cancelSubscription() {
  return request<SubscriptionStatus>("/api/billing/subscription", {
    method: "DELETE",
  });
}

export function getComputeProviders() {
  return request<ComputeProviderStatus>("/api/compute/providers");
}

export function submitComputeTestJob(
  payload: {
    test_id: string;
    parameters?: Record<string, unknown>;
    compute?: string;
    model_id?: string;
  },
) {
  return request<ComputeJobRecord>("/api/compute/tests/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getComputeJob(jobId: string) {
  return request<ComputeJobRecord>(`/api/compute/jobs/${encodeURIComponent(jobId)}`);
}

export function listComputeJobHistory(limit = 100) {
  const query = new URLSearchParams({ limit: String(limit) });
  return request<{ history: ComputeJobRecord[] }>(`/api/compute/jobs/history?${query.toString()}`);
}

export function cancelComputeJob(jobId: string) {
  return request<ComputeJobRecord>(`/api/compute/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST",
  });
}

export function retryComputeJob(jobId: string) {
  return request<ComputeJobRecord>(`/api/compute/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: "POST",
  });
}

export function listProjects(
  signal?: AbortSignal,
  options?: {
    includeArchived?: boolean;
  },
) {
  const query = new URLSearchParams();
  if (options?.includeArchived) {
    query.set("include_archived", "true");
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ProjectListResponse>(`/api/projects${suffix}`, { signal });
}

export function getProject(projectId: string, signal?: AbortSignal) {
  return request<{ project: ProjectRecord }>(`/api/projects/${encodeURIComponent(projectId)}`, { signal });
}

export function createProject(payload: CreateProjectPayload) {
  return request<CreateProjectResponse>("/api/projects", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateProject(projectId: string, changes: Partial<CreateProjectPayload> & { name?: string }) {
  return request<CreateProjectResponse>(`/api/projects/${encodeURIComponent(projectId)}`, {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}

export function duplicateProject(projectId: string) {
  return request<CreateProjectResponse>(`/api/projects/${encodeURIComponent(projectId)}/duplicate`, {
    method: "POST",
  });
}

export function deleteProject(projectId: string) {
  return request<{ project_id: string; deleted: boolean }>(`/api/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE",
  });
}

export function archiveProject(projectId: string) {
  return request<CreateProjectResponse>(`/api/projects/${encodeURIComponent(projectId)}/archive`, {
    method: "POST",
  });
}

export function loadProject(projectId: string) {
  return request<LoadProjectResponse>(`/api/projects/${encodeURIComponent(projectId)}/load`, {
    method: "POST",
  });
}

export function saveProject(projectId: string, name?: string) {
  return request<CreateProjectResponse>(`/api/projects/${encodeURIComponent(projectId)}/save`, {
    method: "POST",
    body: JSON.stringify(name ? { name } : {}),
  });
}

export function exportProjectBundle(projectId: string) {
  return request<ProjectExportResponse>(`/api/projects/${encodeURIComponent(projectId)}/export`, {
    method: "POST",
  });
}

export interface FocusRecord {
  id: string;
  project_id: string;
  owner_user_id: string;
  name: string;
  instructions: string;
  auto_update_instructions: boolean;
  is_active: boolean;
  session_ids?: string[];
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface FocusListResponse {
  focuses: FocusRecord[];
}

export interface FocusResponse {
  focus: FocusRecord;
}

export function listFocuses(projectId: string) {
  return request<FocusListResponse>(`/api/projects/${encodeURIComponent(projectId)}/focuses`);
}

export function getActiveFocus(projectId: string) {
  return request<FocusResponse>(`/api/projects/${encodeURIComponent(projectId)}/focuses/active`);
}

export function getFocus(projectId: string, focusId: string) {
  return request<FocusResponse>(`/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}`);
}

export function createFocus(
  projectId: string,
  payload: { name: string; instructions?: string; auto_update_instructions?: boolean },
) {
  return request<FocusResponse>(`/api/projects/${encodeURIComponent(projectId)}/focuses`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFocus(
  projectId: string,
  focusId: string,
  changes: { name?: string; instructions?: string; auto_update_instructions?: boolean },
) {
  return request<FocusResponse>(`/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}`, {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}

export function deleteFocus(projectId: string, focusId: string) {
  return request<{ focus_id: string; deleted: boolean }>(
    `/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}`,
    { method: "DELETE" },
  );
}

export function activateFocus(projectId: string, focusId: string) {
  return request<FocusResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}/activate`,
    { method: "POST" },
  );
}

export function deactivateFocus(projectId: string, focusId: string) {
  return request<FocusResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}/deactivate`,
    { method: "POST" },
  );
}

export function setFocusAutoUpdate(projectId: string, enabled: boolean, focusId?: string) {
  return request<FocusResponse | { auto_update_instructions: boolean }>(
    `/api/projects/${encodeURIComponent(projectId)}/focuses/auto-update`,
    {
      method: "POST",
      body: JSON.stringify({ enabled, focus_id: focusId ?? null }),
    },
  );
}

export function assignSessionToFocus(projectId: string, focusId: string, sessionId: string) {
  return request<{ session_id: string; project_id: string; focus_id: string | null; focus: FocusRecord | null }>(
    `/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}/sessions`,
    {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    },
  );
}

export function unassignSessionFromFocus(projectId: string, focusId: string, sessionId: string) {
  return request<{ session_id: string; project_id: string; focus_id: string | null; focus: FocusRecord | null }>(
    `/api/projects/${encodeURIComponent(projectId)}/focuses/${encodeURIComponent(focusId)}/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
  );
}

export interface DrawingRecord {
  id: string;
  name: string;
  scope: "workspace" | "project" | "focus" | "session";
  project_id: string | null;
  focus_id: string | null;
  session_id: string | null;
  pinned: boolean;
  width: number;
  height: number;
  background: string;
  shapes: Array<Record<string, unknown>>;
  created_at: string;
  updated_at: string;
  mention: string;
  preview_available?: boolean;
}

export interface DrawingListResponse {
  drawings: DrawingRecord[];
}

export interface DrawingResponse {
  drawing: DrawingRecord;
}

export function listDrawings(
  options?: {
    projectId?: string | null;
    focusId?: string | null;
    sessionId?: string | null;
    focusSessionIds?: string[];
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.focusId) query.set("focus_id", options.focusId);
  if (options?.sessionId) query.set("session_id", options.sessionId);
  if (options?.focusSessionIds?.length) query.set("focus_session_ids", options.focusSessionIds.join(","));
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<DrawingListResponse>(`/api/drawings${suffix}`, { signal }).then((response) => ({
    drawings: Array.isArray(response?.drawings) ? response.drawings.map(normalizeDrawingRecord) : [],
  }));
}

export function getDrawing(drawingId: string, signal?: AbortSignal) {
  return request<DrawingResponse>(`/api/drawings/${encodeURIComponent(drawingId)}`, { signal }).then((response) =>
    normalizeDrawingRecord(response.drawing),
  );
}

export function createDrawing(payload: {
  name?: string;
  scope?: string;
  project_id?: string | null;
  focus_id?: string | null;
  session_id?: string | null;
  pinned?: boolean;
  shapes?: Array<Record<string, unknown>>;
}) {
  return request<DrawingResponse>("/api/drawings", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((response) => normalizeDrawingRecord(response.drawing));
}

export function updateDrawing(
  drawingId: string,
  payload: {
    name?: string;
    scope?: string;
    project_id?: string | null;
    focus_id?: string | null;
    session_id?: string | null;
    pinned?: boolean;
    shapes?: Array<Record<string, unknown>>;
  },
) {
  return request<DrawingResponse>(`/api/drawings/${encodeURIComponent(drawingId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }).then((response) => normalizeDrawingRecord(response.drawing));
}

export function deleteDrawing(drawingId: string) {
  return request<{ id: string; deleted: boolean }>(`/api/drawings/${encodeURIComponent(drawingId)}`, {
    method: "DELETE",
  });
}

export async function getDrawingPreviewBlob(drawingId: string, signal?: AbortSignal): Promise<Blob> {
  const response = await fetch(`/api/drawings/${encodeURIComponent(drawingId)}/preview`, { signal });
  if (!response.ok) {
    throw new Error(`Failed to load drawing preview (${response.status})`);
  }
  return response.blob();
}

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

function normalizeDrawingRecord(value: unknown): DrawingRecord {
  const record = asRecord(value);
  const scopeRaw = asString(record.scope);
  const scope: DrawingRecord["scope"] =
    scopeRaw === "project" || scopeRaw === "focus" || scopeRaw === "session" ? scopeRaw : "workspace";
  return {
    id: asString(record.id),
    name: asString(record.name) || "Tab 1",
    scope,
    project_id: asOptionalString(record.project_id),
    focus_id: asOptionalString(record.focus_id),
    session_id: asOptionalString(record.session_id),
    pinned: Boolean(record.pinned),
    width: typeof record.width === "number" ? record.width : 860,
    height: typeof record.height === "number" ? record.height : 460,
    background: asString(record.background) || "#0b0b0b",
    shapes: Array.isArray(record.shapes) ? (record.shapes as Array<Record<string, unknown>>) : [],
    created_at: asString(record.created_at),
    updated_at: asString(record.updated_at),
    mention: asString(record.mention) || (asString(record.id) ? `draw:${asString(record.id)}` : ""),
    preview_available: record.preview_available !== false,
  };
}

function normalizeRuntimeFileRecord(value: unknown): RuntimeFileRecord {
  const record = asRecord(value);
  return {
    schema: asString(record.schema),
    file_id: asString(record.file_id),
    title: asString(record.title),
    location: asString(record.location) || asString(record.path),
    source: asString(record.source),
    role: asString(record.role),
    description: asString(record.description),
    notes: asString(record.notes),
    preview: asString(record.preview),
    tags: asStringArray(record.tags),
    favorite: Boolean(record.favorite),
    archived: Boolean(record.archived),
    media_type: asString(record.media_type),
    size_bytes: typeof record.size_bytes === "number" && Number.isFinite(record.size_bytes) ? record.size_bytes : 0,
    query_id: typeof record.query_id === "string" ? record.query_id : null,
    related_vision_ids: asStringArray(record.related_vision_ids),
    source_tool_name: asString(record.source_tool_name),
    project_id: typeof record.project_id === "string" ? record.project_id : null,
    storage_mode: asString(record.storage_mode),
    storage_ref: asString(record.storage_ref),
    created_at: asString(record.created_at),
    updated_at: asString(record.updated_at),
    provenance: asRecord(record.provenance),
  };
}

function normalizeRuntimeResourceError(value: unknown): RuntimeResourceError | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return null;
  }
  const record = value as Record<string, unknown>;
  return {
    code: asString(record.code),
    message: asString(record.message),
    recoverable: Boolean(record.recoverable),
    details: Object.keys(asRecord(record.details)).length ? asRecord(record.details) : undefined,
  };
}

function asRuntimeFilePreviewKind(value: unknown): RuntimeFilePreviewKind {
  const token = asString(value);
  return token === "text" ||
    token === "code" ||
    token === "pdf" ||
    token === "image" ||
    token === "binary" ||
    token === "unknown"
    ? token
    : "unknown";
}

function normalizeRuntimeFileContentResponse(value: unknown): RuntimeFileContentResponse {
  const record = asRecord(value);
  const encoding = asString(record.encoding);
  return {
    schema: "runtime_file_content_v1",
    file: normalizeRuntimeFileRecord(record.file),
    content: typeof record.content === "string" ? record.content : null,
    encoding: encoding === "utf-8" || encoding === "base64" || encoding === "none" ? encoding : "none",
    editable: Boolean(record.editable),
    truncated: Boolean(record.truncated),
    size_bytes: typeof record.size_bytes === "number" && Number.isFinite(record.size_bytes) ? record.size_bytes : 0,
    line_count: typeof record.line_count === "number" && Number.isFinite(record.line_count) ? record.line_count : null,
    error: normalizeRuntimeResourceError(record.error),
  };
}

function normalizeRuntimeFilePreviewResponse(value: unknown): RuntimeFilePreviewResponse {
  const record = asRecord(value);
  return {
    schema: "runtime_file_preview_v1",
    file: normalizeRuntimeFileRecord(record.file),
    preview_kind: asRuntimeFilePreviewKind(record.preview_kind),
    media_type: asString(record.media_type),
    editable: Boolean(record.editable),
    text_excerpt: typeof record.text_excerpt === "string" ? record.text_excerpt : null,
    image_url: typeof record.image_url === "string" ? record.image_url : null,
    pdf_page_count: typeof record.pdf_page_count === "number" && Number.isFinite(record.pdf_page_count) ? record.pdf_page_count : null,
    size_bytes: typeof record.size_bytes === "number" && Number.isFinite(record.size_bytes) ? record.size_bytes : 0,
    warnings: asStringArray(record.warnings),
  };
}

function asRunnableFileExtension(value: unknown): RunnableFileExtension {
  const token = asString(value);
  return token === ".py" ||
    token === ".js" ||
    token === ".mjs" ||
    token === ".cjs" ||
    token === ".sh" ||
    token === ".bat" ||
    token === ".cmd" ||
    token === ".html" ||
    token === ".htm"
    ? token
    : ".py";
}

function asRunnableFileRunner(value: unknown): RunnableFileRunner {
  const token = asString(value);
  return token === "python" || token === "node" || token === "shell" || token === "cmd" || token === "html" ? token : "python";
}

function normalizeRuntimeRunnableFileRecord(value: unknown): RuntimeRunnableFileRecord {
  const record = asRecord(value);
  return {
    schema: "runtime_runnable_file_v1",
    runnable_file_id: asString(record.runnable_file_id),
    file_id: asString(record.file_id),
    project_id: asString(record.project_id),
    title: asString(record.title),
    location: asString(record.location),
    extension: asRunnableFileExtension(record.extension),
    runner: asRunnableFileRunner(record.runner),
    media_type: asString(record.media_type),
    size_bytes: typeof record.size_bytes === "number" && Number.isFinite(record.size_bytes) ? record.size_bytes : 0,
    updated_at: asString(record.updated_at),
    source_editable: Boolean(record.source_editable),
    run_requires_confirmation: Boolean(record.run_requires_confirmation),
  };
}

function normalizeRuntimeRunnableFilesListResponse(value: unknown): RuntimeRunnableFilesListResponse {
  const record = asRecord(value);
  const runnableFiles = Array.isArray(record.runnable_files) ? record.runnable_files : [];
  return {
    schema: "runtime_runnable_files_v1",
    project_id: asString(record.project_id),
    count: typeof record.count === "number" && Number.isFinite(record.count) ? record.count : runnableFiles.length,
    runnable_files: runnableFiles.map(normalizeRuntimeRunnableFileRecord),
  };
}

function normalizeRuntimeRunnableFileRunResponse(value: unknown): RuntimeRunnableFileRunResponse {
  const record = asRecord(value);
  const status = asString(record.status);
  return {
    schema: "runtime_runnable_file_run_v1",
    project_id: asString(record.project_id),
    runnable_file_id: asString(record.runnable_file_id),
    file_id: asString(record.file_id),
    status: status === "completed" || status === "failed" || status === "blocked" || status === "running" ? status : "failed",
    exit_code: typeof record.exit_code === "number" && Number.isFinite(record.exit_code) ? record.exit_code : null,
    stdout: asString(record.stdout),
    stderr: asString(record.stderr),
    started_at: asString(record.started_at),
    completed_at: asOptionalString(record.completed_at),
    action_log_id: asOptionalString(record.action_log_id),
    irb: record.irb && typeof record.irb === "object" && !Array.isArray(record.irb) ? (record.irb as Record<string, unknown>) : null,
    error: normalizeRuntimeResourceError(record.error),
  };
}

function asRunLaunchType(_value: unknown): RunLaunchType {
  // Older stored records may have web/gui here, but the Run panel is now
  // intentionally a terminal-command runner only.
  return "terminal";
}

function normalizeRunRecord(value: unknown): RunRecord {
  const record = asRecord(value);
  return {
    schema: "forge_run_v1",
    run_id: asString(record.run_id),
    project_id: asString(record.project_id),
    name: asString(record.name),
    command: asString(record.command),
    launch_type: asRunLaunchType(record.launch_type),
    setup: asString(record.setup),
    on_setup: (() => {
      const token = asString(record.on_setup).trim().toLowerCase();
      if (token === "ask" || token === "never") return token;
      return "auto";
    })(),
    created_at: asString(record.created_at),
    updated_at: asString(record.updated_at),
    last_execution: record.last_execution ? normalizeRunExecuteResponse(record.last_execution) : null,
  };
}

function normalizeRunsListResponse(value: unknown): RunsListResponse {
  const record = asRecord(value);
  const runs = Array.isArray(record.runs) ? record.runs : [];
  return {
    schema: "forge_runs_v1",
    project_id: asString(record.project_id),
    count: typeof record.count === "number" && Number.isFinite(record.count) ? record.count : runs.length,
    runs: runs.map(normalizeRunRecord),
  };
}

function normalizeRunExecuteResponse(value: unknown): RunExecuteResponse {
  const record = asRecord(value);
  const status = asString(record.status);
  return {
    schema: "forge_run_execute_v1",
    run_id: asString(record.run_id),
    project_id: asString(record.project_id),
    status: status === "completed" || status === "failed" || status === "blocked" || status === "running" || status === "stopped" ? status : "failed",
    exit_code: typeof record.exit_code === "number" && Number.isFinite(record.exit_code) ? record.exit_code : null,
    stdout: asString(record.stdout),
    stderr: asString(record.stderr),
    started_at: asString(record.started_at),
    completed_at: asOptionalString(record.completed_at),
    error: normalizeRuntimeResourceError(record.error),
    process_id: typeof record.process_id === "number" && Number.isFinite(record.process_id) ? record.process_id : null,
    url: asOptionalString(record.url),
    cwd: asOptionalString(record.cwd),
    command: asOptionalString(record.command),
    reused_existing: Boolean(record.reused_existing),
    setup_needed: Boolean(record.setup_needed),
    setup_command: asOptionalString(record.setup_command),
  };
}

export function listWorkItems(
  options?: { limit?: number; status?: string; kind?: string; projectId?: string | null },
  signal?: AbortSignal,
) {
  const params = new URLSearchParams();
  if (options?.limit) params.set("limit", String(options.limit));
  if (options?.status) params.set("status", options.status);
  if (options?.kind) params.set("kind", options.kind);
  if (options?.projectId) params.set("project_id", options.projectId);
  const qs = params.toString();
  return request<WorkItemsListResponse>(`/api/runtime/work-items${qs ? `?${qs}` : ""}`, { signal }).then((response) => ({
    count: typeof response?.count === "number" ? response.count : 0,
    work_items: Array.isArray(response?.work_items) ? response.work_items.map(normalizeWorkItemRecord) : [],
  }));
}

export function getWorkItem(
  workItemId: string,
  options?: { projectId?: string | null; signal?: AbortSignal },
) {
  const params = new URLSearchParams();
  if (options?.projectId) params.set("project_id", options.projectId);
  const qs = params.toString();
  return request<WorkItemRecord>(
    `/api/runtime/work-items/${encodeURIComponent(workItemId)}${qs ? `?${qs}` : ""}`,
    { signal: options?.signal },
  ).then(
    normalizeWorkItemRecord,
  );
}

export function updateWorkItem(
  workItemId: string,
  updates: {
    project_id?: string | null;
    title?: string;
    status?: string;
    query_text?: string;
    content?: string;
    tags?: string[];
    clarifying_questions?: string[];
    test_proposals?: Record<string, unknown>[];
    custom_tests?: Record<string, unknown>[];
    steps?: Record<string, unknown>[];
    related_vision_ids?: string[];
    related_file_ids?: string[];
    related_tool_ids?: string[];
    related_action_ids?: string[];
    task?: Record<string, unknown>;
    response_interaction?: Record<string, unknown>;
  },
) {
  return request<WorkItemRecord>(`/api/runtime/work-items/${encodeURIComponent(workItemId)}`, {
    method: "PATCH",
    body: JSON.stringify(updates),
  }).then(normalizeWorkItemRecord);
}

export function deleteWorkItem(
  workItemId: string,
  options?: { projectId?: string | null },
) {
  const params = new URLSearchParams();
  if (options?.projectId) params.set("project_id", options.projectId);
  const qs = params.toString();
  return request<{ work_item_id?: string; deleted?: boolean }>(`/api/runtime/work-items/${encodeURIComponent(workItemId)}${qs ? `?${qs}` : ""}`, {
    method: "DELETE",
  });
}

export function getCurrentIrb(
  sessionId: string,
  options?: { turnId?: string | null; workItemId?: string | null; projectId?: string | null; signal?: AbortSignal },
) {
  const params = new URLSearchParams({ session_id: sessionId });
  if (options?.turnId) params.set("turn_id", options.turnId);
  if (options?.workItemId) params.set("work_item_id", options.workItemId);
  if (options?.projectId) params.set("project_id", options.projectId);
  return request<ResponseInteractionResult>(`/api/agent/irb/current?${params.toString()}`, {
    signal: options?.signal,
  }).then(normalizeResponseInteractionResult);
}

export interface IrbActionPayload {
  irb_id?: string | null;
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  project_id?: string | null;
  action_id?: string | null;
  action_type?: string | null;
  state?: Record<string, unknown>;
  state_patch?: Record<string, unknown>;
  values?: Record<string, unknown>;
  selection?: Record<string, unknown>;
  resource_id?: string | null;
  approval?: Record<string, unknown>;
  client_context?: Record<string, unknown>;
  prompt?: string | null;
}

export function applyIrbAction(payload: IrbActionPayload) {
  return request<ResponseInteractionResult>("/api/agent/irb/actions", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then(normalizeResponseInteractionResult);
}

export function applyIrbState(payload: IrbActionPayload) {
  return applyIrbAction({ ...payload, action_type: "apply_state" });
}

export function fillIrbRecommendations(payload: IrbActionPayload) {
  return applyIrbAction({ ...payload, action_type: "fill_with_recommendations" });
}

export function submitAndContinueIrb(payload: IrbActionPayload) {
  return applyIrbAction({ ...payload, action_type: "submit_and_continue" });
}

export function continueIrb(payload: IrbActionPayload) {
  return applyIrbAction({ ...payload, action_type: "continue" });
}

export function approveIrbTools(payload: IrbActionPayload) {
  return applyIrbAction({ ...payload, action_type: "approve_tools" });
}

export function denyIrbTools(payload: IrbActionPayload) {
  return applyIrbAction({ ...payload, action_type: "deny_tools" });
}

export function listActionLogs(
  options?: { limit?: number; tool_name?: string; status?: string },
  signal?: AbortSignal,
) {
  const params = new URLSearchParams();
  if (options?.limit) params.set("limit", String(options.limit));
  if (options?.tool_name) params.set("tool_name", options.tool_name);
  if (options?.status) params.set("status", options.status);
  const qs = params.toString();
  return request<ActionLogsListResponse>(`/api/runtime/action-logs${qs ? `?${qs}` : ""}`, { signal }).then((response) => ({
    count: typeof response?.count === "number" ? response.count : 0,
    actions: Array.isArray(response?.actions) ? response.actions.map(normalizeActionLogRecord) : [],
  }));
}

export function getActionLog(actionId: string, signal?: AbortSignal) {
  return request<ActionLogRecord>(`/api/runtime/action-logs/${encodeURIComponent(actionId)}`, { signal }).then(
    normalizeActionLogRecord,
  );
}

/* ------------------------------------------------------------------ */
/*  Personalization & Preferences                                     */
/* ------------------------------------------------------------------ */

export interface AutonomyPreferences {
  level: string;
  ask_before_irreversible: boolean;
  propose_plan_for_multi_step: boolean;
}

export interface ClarificationPreferences {
  frequency: string;
  max_unsolicited_questions_per_turn: number;
  prefer_infer_over_ask: boolean;
}

export interface ExplanationPreferences {
  depth: string;
  show_inferred_defaults: boolean;
  show_tool_usage: boolean;
}

export interface CodingStylePreferences {
  style_guide: string;
  naming_convention: string;
  prefer_type_hints: boolean;
  prefer_docstrings: boolean;
  max_function_length_lines: number | null;
  extra_notes: string;
}

export interface ValidationPreferences {
  mode: string;
  auto_run_on_save: boolean;
  require_passing_tests_before_commit: boolean;
  preferred_test_command: string;
}

export interface RiskTolerancePreferences {
  level: string;
  confirm_file_deletions: boolean;
  confirm_schema_migrations: boolean;
  confirm_external_api_calls: boolean;
}

export interface BrainDefaultPreferences {
  context_defaults: Record<string, string>;
  adapter_overrides: Record<string, Record<string, unknown>>;
}

export interface CommunicationPreferences {
  response_length: string;
  tone: string;
  summarize_long_responses: boolean;
  tldr_on_long_responses: boolean;
  language: string;
}

export interface UserProfile {
  schema?: string;
  schema_version?: string;
  user_id: string;
  autonomy: AutonomyPreferences;
  clarification: ClarificationPreferences;
  explanation: ExplanationPreferences;
  coding_style: CodingStylePreferences;
  validation: ValidationPreferences;
  risk_tolerance: RiskTolerancePreferences;
  brain_defaults: BrainDefaultPreferences;
  communication: CommunicationPreferences;
  created_at: string;
  updated_at: string;
}

export interface UserProfileEnvelope {
  profile_tier: string;
  profile: UserProfile;
  backend_only_fields: string[];
  event?: PreferenceLearningEvent;
}

export interface ProjectConventions {
  directory_layout: string;
  file_naming: string;
  description: string;
  lint_rules: Record<string, unknown>;
}

export interface ProjectVerificationFlow {
  primary_method: string;
  ci_command: string;
  local_test_command: string;
  require_green_before_merge: boolean;
}

export interface ProjectPlanningStyle {
  mode: string;
  propose_plan_threshold: number;
  include_rollback_note: boolean;
}

export interface ProjectProfile {
  schema?: string;
  schema_version?: string;
  project_id: string;
  project_conventions: ProjectConventions;
  verification_flow: ProjectVerificationFlow;
  planning_style: ProjectPlanningStyle;
  tool_defaults: Record<string, Record<string, unknown>>;
  model_defaults: Record<string, string>;
  created_at: string;
  updated_at: string;
}

export interface ProjectProfileEnvelope {
  profile_tier: string;
  profile: ProjectProfile;
  backend_only_fields: string[];
  event?: PreferenceLearningEvent;
}

export interface CollaborationPolicy {
  schema_version: string;
  ask_before_irreversible: boolean;
  propose_plan_threshold: number;
  max_unsolicited_questions_per_turn: number;
  prefer_infer_over_ask: boolean;
  inline_explanation_depth: string;
  show_inferred_defaults: boolean;
  show_tool_usage: boolean;
  auto_run_validation: boolean;
  response_length: string;
  tone: string;
  summarize_long_responses: boolean;
  language: string;
  active_brain_id: string | null;
}

export interface TurnInjectionPayload {
  schema_version: string;
  turn_id: string;
  session_id: string;
  user_id: string;
  project_id: string;
  collaboration_policy: CollaborationPolicy;
  user_profile_slice: Record<string, unknown>;
  project_profile_slice: Record<string, unknown>;
  ephemeral_session_hints: Record<string, unknown>;
  merge_provenance: Record<string, string>;
  created_at: string;
}

export interface PersonalizationConvergenceMetric {
  baseline: number;
  personalized: number;
  delta: number;
  goal: string;
  passed: boolean;
}

export interface PersonalizationConvergenceScenario {
  scenario_id: string;
  label: string;
  benchmark_type: string;
  metric_tags: string[];
  expected: Record<string, unknown>;
  baseline: Record<string, unknown>;
  personalized: Record<string, unknown>;
  baseline_matches_expectation: boolean;
  personalized_matches_expectation: boolean;
}

export interface PersonalizationConvergenceReport {
  status: string;
  generated_at: string;
  project_id: string;
  context_type: string;
  current_turn_preview: TurnInjectionPayload;
  current_prompt_block: string;
  metrics: Record<string, PersonalizationConvergenceMetric>;
  scenarios: PersonalizationConvergenceScenario[];
  control_audit: {
    kept_controls: string[];
    removed_controls: Array<{
      control_id: string;
      label: string;
      reason: string;
    }>;
  };
  tuning_adjustments: Array<{
    adjustment_id: string;
    area: string;
    change: string;
  }>;
  recommendations: string[];
}

export interface PreferenceLearningState {
  threshold: number;
  min_confidence: number;
  matching_corrections: number;
  distinct_sessions: number;
  confidence: number;
  ready_for_review: boolean;
}

export interface PreferenceLearningProposal {
  proposal_id: string;
  user_id: string;
  project_id: string;
  profile_tier: string;
  category: string;
  target_path: string;
  display_label: string;
  current_profile_value: unknown;
  proposed_profile_value: unknown;
  suggested_session_overrides: Record<string, unknown>;
  confidence: number;
  matching_corrections: number;
  distinct_sessions: number;
  supporting_correction_ids: string[];
  status: string;
  decision_mode: string;
  summary: string;
  rationale: string;
  created_at: string;
  updated_at: string;
}

export interface PreferenceLearningEvent {
  event_id: string;
  event_type: string;
  user_id: string;
  project_id: string;
  correction_id: string;
  proposal_id: string;
  profile_tier: string;
  category: string;
  target_path: string;
  summary: string;
  current_value: unknown;
  proposed_value: unknown;
  confidence: number | null;
  matching_corrections: number | null;
  distinct_sessions: number | null;
  revertible: boolean;
  revert: Record<string, unknown>;
  details: Record<string, unknown>;
  created_at: string;
}

export interface PreferenceCorrectionRecord {
  correction_id: string;
  user_id: string;
  project_id: string;
  session_id: string;
  timestamp: string;
  original_classification: string;
  corrected_to: string;
  action_context: Record<string, unknown>;
  category: string;
  proposed_update: Record<string, unknown>;
  status: string;
  source_policy_field: string;
  decision_reason: string;
  decision_confidence: number;
  profile_tier?: string;
  target_path?: string;
  current_profile_value?: unknown;
  proposed_profile_value?: unknown;
  suggested_session_overrides?: Record<string, unknown>;
  learning_state: PreferenceLearningState;
  proposal_created: boolean;
  proposal: PreferenceLearningProposal | null;
  learning_event: PreferenceLearningEvent;
  proposal_event?: PreferenceLearningEvent;
}

function normalizeUserProfileEnvelope(value: unknown): UserProfile {
  const record = asRecord(value);
  const profile = asRecord(record.profile);
  return (Object.keys(profile).length > 0 ? profile : record) as unknown as UserProfile;
}

function normalizeProjectProfileEnvelope(value: unknown): ProjectProfile {
  const record = asRecord(value);
  const profile = asRecord(record.profile);
  return (Object.keys(profile).length > 0 ? profile : record) as unknown as ProjectProfile;
}

function normalizePreferenceLearningProposal(value: unknown): PreferenceLearningProposal {
  return asRecord(value) as unknown as PreferenceLearningProposal;
}

function normalizePreferenceLearningEvent(value: unknown): PreferenceLearningEvent {
  return asRecord(value) as unknown as PreferenceLearningEvent;
}

export function getUserProfile(signal?: AbortSignal) {
  return request<UserProfileEnvelope | UserProfile>("/api/preferences/user", { signal }).then(
    normalizeUserProfileEnvelope,
  );
}

export function updateUserProfile(changes: Partial<UserProfile>) {
  return request<UserProfileEnvelope | UserProfile>("/api/preferences/user", {
    method: "PATCH",
    body: JSON.stringify({ changes }),
  }).then(normalizeUserProfileEnvelope);
}

export function resetUserProfile() {
  return request<UserProfileEnvelope | UserProfile>("/api/preferences/user/reset", {
    method: "POST",
  }).then(normalizeUserProfileEnvelope);
}

export function getProjectProfile(projectId: string, signal?: AbortSignal) {
  return request<ProjectProfileEnvelope | ProjectProfile>(
    `/api/preferences/projects/${encodeURIComponent(projectId)}`,
    { signal },
  ).then(normalizeProjectProfileEnvelope);
}

export function updateProjectProfile(projectId: string, changes: Partial<ProjectProfile>) {
  return request<ProjectProfileEnvelope | ProjectProfile>(
    `/api/preferences/projects/${encodeURIComponent(projectId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ changes }),
    },
  ).then(normalizeProjectProfileEnvelope);
}

export function resetProjectProfile(projectId: string) {
  return request<ProjectProfileEnvelope | ProjectProfile>(
    `/api/preferences/projects/${encodeURIComponent(projectId)}/reset`,
    {
      method: "POST",
    },
  ).then(normalizeProjectProfileEnvelope);
}

export function getProjectSettings(projectId: string, signal?: AbortSignal) {
  return request<ProjectSettingsRecord>(
    `/api/account/projects/${encodeURIComponent(projectId)}/settings`,
    { signal },
  );
}

export function updateProjectSettings(
  projectId: string,
  changes: Partial<ProjectSettingsRecord>,
) {
  return request<ProjectSettingsRecord>(
    `/api/account/projects/${encodeURIComponent(projectId)}/settings`,
    {
      method: "PATCH",
      body: JSON.stringify(changes),
    },
  );
}

export function getProjectBudgetPolicy(projectId: string, signal?: AbortSignal) {
  return request<ProjectBudgetPolicyRecord>(
    `/api/account/projects/${encodeURIComponent(projectId)}/budget-policy`,
    { signal },
  );
}

export function updateProjectBudgetPolicy(
  projectId: string,
  changes: Partial<ProjectBudgetPolicyRecord>,
) {
  return request<ProjectBudgetPolicyRecord>(
    `/api/account/projects/${encodeURIComponent(projectId)}/budget-policy`,
    {
      method: "PATCH",
      body: JSON.stringify(changes),
    },
  );
}

export function listScopedMemoryRecords(
  options?: {
    scope?: string;
    projectId?: string | null;
    sessionId?: string | null;
    includeInherited?: boolean;
    limit?: number;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.scope) query.set("scope", options.scope);
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.sessionId) query.set("session_id", options.sessionId);
  if (options?.includeInherited) query.set("include_inherited", "true");
  if (typeof options?.limit === "number" && Number.isFinite(options.limit)) {
    query.set("limit", String(options.limit));
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ count: number; records: ScopedMemoryRecord[] }>(
    `/api/agent/memory${suffix}`,
    { signal },
  );
}

export function createScopedMemoryRecord(payload: {
  scope: string;
  project_id?: string | null;
  session_id?: string | null;
  text: string;
  source?: string;
  anchor_message_id?: string | null;
  metadata?: Record<string, unknown>;
}) {
  return request<{ record: ScopedMemoryRecord }>("/api/agent/memory", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteScopedMemoryRecord(memoryId: string) {
  return request<{ memory_id: string; deleted: boolean }>(
    `/api/agent/memory/${encodeURIComponent(memoryId)}`,
    { method: "DELETE" },
  );
}

export function listSavedContextNotes(
  options?: {
    projectId?: string | null;
    sessionId?: string | null;
    status?: string;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.sessionId) query.set("session_id", options.sessionId);
  if (options?.status) query.set("status", options.status);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ count: number; records: SavedContextNoteRecord[] }>(
    `/api/memory/saved-context-notes${suffix}`,
    { signal },
  );
}

export function createSavedContextNote(payload: {
  project_id: string;
  session_id: string;
  assistant_message_id: string;
  scope?: "project" | "session" | string;
  content: string;
  order_index?: number;
  source?: Record<string, unknown> | null;
  privacy?: Record<string, unknown> | null;
}) {
  return request<{ record: SavedContextNoteRecord }>("/api/memory/saved-context-notes", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSavedContextNote(
  noteId: string,
  payload: {
    content?: string | null;
    order_index?: number | null;
    privacy?: Record<string, unknown> | null;
  },
) {
  return request<{ record: SavedContextNoteRecord }>(
    `/api/memory/saved-context-notes/${encodeURIComponent(noteId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

export function deleteSavedContextNote(noteId: string, reason = "user_forget") {
  const query = new URLSearchParams();
  if (reason) query.set("reason", reason);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ note: SavedContextNoteRecord; tombstone?: MemoryTombstoneRecord }>(
    `/api/memory/saved-context-notes/${encodeURIComponent(noteId)}${suffix}`,
    { method: "DELETE" },
  );
}

export function listDurableMemories(
  options?: {
    projectId?: string | null;
    scope?: string | null;
    status?: string | null;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.scope) query.set("scope", options.scope);
  if (options?.status) query.set("status", options.status);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ count: number; records: DurableMemoryRecord[] }>(
    `/api/memory/durable-memories${suffix}`,
    { signal },
  );
}

export function createDurableMemory(payload: {
  project_id?: string | null;
  scope: string;
  kind: string;
  content: string;
  normalized_subject?: string | null;
  tags?: string[];
  confidence?: number;
  importance?: number;
  pinned?: boolean;
  deprioritized?: boolean;
  injection_disabled?: boolean;
  source?: Record<string, unknown> | null;
  source_refs?: Array<Record<string, unknown>>;
  metadata?: Record<string, unknown>;
  valid_from?: string | null;
  valid_until?: string | null;
}) {
  return request<{ record: DurableMemoryRecord }>("/api/memory/durable-memories", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateDurableMemory(
  memoryId: string,
  payload: {
    kind?: string | null;
    content?: string | null;
    normalized_subject?: string | null;
    tags?: string[] | null;
    confidence?: number | null;
    importance?: number | null;
    status?: string | null;
    pinned?: boolean | null;
    deprioritized?: boolean | null;
    injection_disabled?: boolean | null;
    privacy?: Record<string, unknown> | null;
    metadata?: Record<string, unknown> | null;
    valid_from?: string | null;
    valid_until?: string | null;
  },
) {
  return request<{ record: DurableMemoryRecord }>(
    `/api/memory/durable-memories/${encodeURIComponent(memoryId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

export function deleteDurableMemory(memoryId: string, reason = "user_forget") {
  const query = new URLSearchParams();
  if (reason) query.set("reason", reason);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ memory: DurableMemoryRecord; tombstone?: MemoryTombstoneRecord }>(
    `/api/memory/durable-memories/${encodeURIComponent(memoryId)}${suffix}`,
    { method: "DELETE" },
  );
}

export function listMemorySummaries(
  options?: {
    projectId?: string | null;
    sessionId?: string | null;
    scope?: string | null;
    status?: string | null;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.sessionId) query.set("session_id", options.sessionId);
  if (options?.scope) query.set("scope", options.scope);
  if (options?.status) query.set("status", options.status);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ count: number; records: MemorySummaryRecord[] }>(
    `/api/memory/summaries${suffix}`,
    { signal },
  );
}

export function deleteMemorySummary(summaryId: string, reason = "user_forget") {
  const query = new URLSearchParams();
  if (reason) query.set("reason", reason);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ summary: MemorySummaryRecord; tombstone?: MemoryTombstoneRecord }>(
    `/api/memory/summaries/${encodeURIComponent(summaryId)}${suffix}`,
    { method: "DELETE" },
  );
}

export function listMemoryTombstones(
  options?: {
    projectId?: string | null;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ count: number; records: MemoryTombstoneRecord[] }>(
    `/api/memory/tombstones${suffix}`,
    { signal },
  );
}

export function listMemoryAssemblyTraces(
  options?: {
    projectId?: string | null;
    sessionId?: string | null;
    turnId?: string | null;
  },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (options?.projectId) query.set("project_id", options.projectId);
  if (options?.sessionId) query.set("session_id", options.sessionId);
  if (options?.turnId) query.set("turn_id", options.turnId);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<{ count: number; records: MemoryAssemblyTraceRecord[] }>(
    `/api/memory/assembly-traces${suffix}`,
    { signal },
  );
}

export interface ForgeMemoryCompactResponse {
  result: {
    status: string;
    message?: string;
    detail?: string;
    compacted?: boolean;
  };
  job?: Record<string, unknown>;
  summaries?: Array<Record<string, unknown>>;
  candidates?: Array<Record<string, unknown>>;
  covered_message_ids?: string[];
  retained_message_ids?: string[];
  covered_note_ids?: string[];
}

export function compactForgeMemory(payload: {
  project_id: string;
  session_id: string;
  recent_turns_to_keep?: number;
  include_project_summary?: boolean;
  regenerate?: boolean;
  trigger?: string;
}) {
  return request<ForgeMemoryCompactResponse>("/api/memory/compact", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewTurnPayload(options: { 
  project_id?: string; 
  context_type?: string; 
  session_id?: string; 
  turn_id?: string; 
  session_overrides?: Record<string, unknown> 
}) {
  return request<TurnInjectionPayload>("/api/preferences/turn-payload", {
    method: "POST",
    body: JSON.stringify(options),
  });
}

export function getPersonalizationConvergenceReport(
  options?: {
    project_id?: string;
    context_type?: string;
  },
  signal?: AbortSignal,
) {
  const params = new URLSearchParams();
  if (options?.project_id) params.set("project_id", options.project_id);
  if (options?.context_type) params.set("context_type", options.context_type);
  const qs = params.toString();
  return request<PersonalizationConvergenceReport>(
    `/api/preferences/evaluation${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function listPreferenceLearningProposals(signal?: AbortSignal) {
  return request<{ count: number; proposals: unknown[] }>("/api/preferences/learning/proposals", { signal }).then(
    (response) => ({
      count: typeof response?.count === "number" ? response.count : 0,
      proposals: Array.isArray(response?.proposals)
        ? response.proposals.map(normalizePreferenceLearningProposal)
        : [],
    }),
  );
}

export function acceptPreferenceLearningProposal(proposalId: string) {
  return request<{
    proposal_id: string;
    accepted: boolean;
    applied_profile?: UserProfileEnvelope | ProjectProfileEnvelope | UserProfile | ProjectProfile;
    event?: PreferenceLearningEvent;
  }>(`/api/preferences/learning/proposals/${encodeURIComponent(proposalId)}/accept`, {
    method: "POST",
  });
}

export function rejectPreferenceLearningProposal(proposalId: string) {
  return request<{ proposal_id: string; rejected: boolean; event?: PreferenceLearningEvent }>(
    `/api/preferences/learning/proposals/${encodeURIComponent(proposalId)}/reject`,
    {
      method: "POST",
    },
  );
}

export function listPreferenceLearningEvents(limit = 50, signal?: AbortSignal) {
  const query = new URLSearchParams({ limit: String(limit) });
  return request<{ count: number; events: unknown[] }>(`/api/preferences/learning/events?${query.toString()}`, {
    signal,
  }).then((response) => ({
    count: typeof response?.count === "number" ? response.count : 0,
    events: Array.isArray(response?.events) ? response.events.map(normalizePreferenceLearningEvent) : [],
  }));
}

export function revertPreferenceLearningEvent(eventId: string) {
  return request<{ event_id: string; reverted: boolean; event?: PreferenceLearningEvent }>(
    `/api/preferences/learning/events/${encodeURIComponent(eventId)}/revert`,
    {
      method: "POST",
    },
  );
}

export function revertPreferenceCategory(payload: {
  profile_tier: "user" | "project";
  category: string;
  project_id?: string;
}) {
  return request<UserProfileEnvelope | ProjectProfileEnvelope | UserProfile | ProjectProfile>(
    "/api/preferences/learning/revert",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function recordPreferenceCorrection(payload: {
  project_id?: string;
  original_decision: Record<string, unknown>;
  corrected_to: string;
  action_context?: Record<string, unknown> | null;
  session_id?: string;
  session_overrides?: Record<string, unknown>;
}) {
  return request<PreferenceCorrectionRecord>("/api/preferences/policy/corrections", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface ActionTruthRecord {
  system_state: Record<string, unknown>;
  expected_outcome: Record<string, unknown> | null;
  actual_outcome: Record<string, unknown> | null;
  divergence_score: number | null;
  reviewed: boolean;
  notes: string;
}

export function getActionTruth(logId: string) {
  return request<ActionTruthRecord>(`/api/runtime/action-logs/${encodeURIComponent(logId)}/truth`);
}

export function approveActionLog(logId: string, approved: boolean) {
  return request<{ approved: boolean }>(`/api/runtime/action-logs/${encodeURIComponent(logId)}/approve`, {
    method: "POST",
    body: JSON.stringify({ approved }),
  });
}

export interface BrainStatus {
  schema: string;
  schema_version: string;
  brain_id: string;
  label: string;
  mode: string;
  connection_state: string;
  health_ok: boolean;
  health_details: Record<string, unknown>;
  fallback_target: string | null;
  delegation_active: boolean;
}

export function getBrainStatus(signal?: AbortSignal) {
  return request<BrainStatus>("/api/runtime/brain", { signal });
}

// --- Seller Console APIs ---

export interface SellerProfilePatchRequest {
  display_name?: string | null;
  bio?: string | null;
  website?: string | null;
}

export interface SellerListingCreateRequest {
  id: string;
  name: string;
  description: string;
  type: string;
  version: string;
  author?: string | null;
  entry: string;
  requires: string[];
  python_requires: string[];
  settings: Record<string, unknown>;
  hooks: Record<string, unknown>;
  overrides: Record<string, unknown>;
  icon: string;
  price_cents: number;
  currency: string;
  download_url: string;
  compatibility: Record<string, unknown>;
}

export interface SellerListingUpdateRequest {
  name?: string | null;
  description?: string | null;
  icon?: string | null;
  price_cents?: number | null;
  currency?: string | null;
  download_url?: string | null;
  compatibility?: Record<string, unknown> | null;
}

export interface SellerVersionCreateRequest {
  version: string;
  changelog: string;
  package_hash: string;
  download_url: string;
  compatibility: Record<string, unknown>;
  file_size_bytes: number;
}

export function getSellerProfile(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/seller/profile", { signal });
}

export function updateSellerProfile(payload: SellerProfilePatchRequest) {
  return request<Record<string, unknown>>("/api/seller/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getSellerOnboarding(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/seller/onboarding", { signal });
}

export function getTaxReadiness(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/seller/tax-readiness", { signal });
}

export function listSellerListings(status?: string | null, signal?: AbortSignal) {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return request<Record<string, unknown>>(`/api/seller/listings${query}`, { signal });
}

export function createSellerListing(payload: SellerListingCreateRequest) {
  return request<Record<string, unknown>>("/api/seller/listings", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSellerListing(listingId: string, payload: SellerListingUpdateRequest) {
  return request<Record<string, unknown>>(`/api/seller/listings/${encodeURIComponent(listingId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function createSellerListingVersion(listingId: string, payload: SellerVersionCreateRequest) {
  return request<Record<string, unknown>>(`/api/seller/listings/${encodeURIComponent(listingId)}/versions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitSellerListing(listingId: string) {
  return request<Record<string, unknown>>(`/api/seller/listings/${encodeURIComponent(listingId)}/submit`, {
    method: "POST",
  });
}

export function getModerationFeedback(listingId: string, signal?: AbortSignal) {
  return request<Record<string, unknown>>(`/api/seller/listings/${encodeURIComponent(listingId)}/moderation-feedback`, { signal });
}

export function getSellerAnalytics(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/seller/analytics", { signal });
}

export function getSellerFinanceSummary(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/seller/finance-summary", { signal });
}

export function getPayoutStatus(page = 1, perPage = 20, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  return request<Record<string, unknown>>(`/api/seller/payouts?${params.toString()}`, { signal });
}

export function listSellerNotifications(limit = 50, signal?: AbortSignal) {
  return request<Record<string, unknown>>(`/api/seller/notifications?limit=${limit}`, { signal });
}

// --- Admin Backoffice APIs ---

export interface SubmissionDecisionRequest {
  decision: "approved" | "rejected" | "needs_changes";
  reason?: string;
}

export interface SellerManageRequest {
  action: "approve" | "suspend" | "reinstate";
  reason?: string;
}

export interface RefundProcessRequest {
  decision: "approve" | "deny";
  reason?: string;
}

export interface DisputeManageRequest {
  action: "submit_evidence" | "resolve_won" | "resolve_lost";
  reason?: string;
  evidence?: Record<string, unknown>;
}

export interface ReviewModerationRequest {
  action: "hide" | "restore" | "dismiss";
  reason?: string;
}

export interface EntitlementRepairRequest {
  buyer_user_id: string;
  listing_id: string;
  action: "grant" | "revoke" | "replay";
  reason?: string;
}

export interface EmergencyListingActionRequest {
  action: "suspend" | "reinstate" | "delist" | "takedown";
  reason?: string;
}

export interface AccountOperationsPatchRequest {
  plan_tier?: string | null;
  billing_status?: string | null;
  abuse_state?: string | null;
  abuse_reason?: string | null;
  quota_overrides?: Record<string, unknown> | null;
  upload_policy_overrides?: Record<string, unknown> | null;
}

export interface UsageRepairRequest {
  storage_used_bytes?: number | null;
  active_project_count?: number | null;
  daily_upload_bytes?: number | null;
  recompute?: boolean;
}

export function listPendingSubmissions(page = 1, perPage = 20, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  return request<Record<string, unknown>>(`/api/admin/submissions?${params.toString()}`, { signal });
}

export function reviewSubmission(submissionId: string, payload: SubmissionDecisionRequest) {
  return request<Record<string, unknown>>(`/api/admin/submissions/${encodeURIComponent(submissionId)}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function manageSeller(sellerId: string, payload: SellerManageRequest) {
  return request<Record<string, unknown>>(`/api/admin/sellers/${encodeURIComponent(sellerId)}/manage`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listRefunds(page = 1, perPage = 20, status?: string | null, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (status) params.set("status", status);
  return request<Record<string, unknown>>(`/api/admin/refunds?${params.toString()}`, { signal });
}

export function processRefund(refundCaseId: string, payload: RefundProcessRequest) {
  return request<Record<string, unknown>>(`/api/admin/refunds/${encodeURIComponent(refundCaseId)}/process`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listDisputes(page = 1, perPage = 20, status?: string | null, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (status) params.set("status", status);
  return request<Record<string, unknown>>(`/api/admin/disputes?${params.toString()}`, { signal });
}

export function manageDispute(disputeCaseId: string, payload: DisputeManageRequest) {
  return request<Record<string, unknown>>(`/api/admin/disputes/${encodeURIComponent(disputeCaseId)}/manage`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listReviewReports(page = 1, perPage = 20, status?: string | null, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (status) params.set("status", status);
  return request<Record<string, unknown>>(`/api/admin/review-reports?${params.toString()}`, { signal });
}

export function moderateReview(reviewId: string, payload: ReviewModerationRequest) {
  return request<Record<string, unknown>>(`/api/admin/reviews/${encodeURIComponent(reviewId)}/moderate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getFinanceReconciliation(runId?: string | null, signal?: AbortSignal) {
  const params = new URLSearchParams();
  if (runId) params.set("run_id", runId);
  return request<Record<string, unknown>>(`/api/admin/finance/reconciliation?${params.toString()}`, { signal });
}

export function runFinanceReconciliation() {
  return request<Record<string, unknown>>("/api/admin/finance/reconciliation/run", {
    method: "POST",
  });
}

export function lookupOrder(orderId: string, signal?: AbortSignal) {
  return request<Record<string, unknown>>(`/api/admin/support/orders/${encodeURIComponent(orderId)}`, { signal });
}

export function repairEntitlement(payload: EntitlementRepairRequest) {
  return request<Record<string, unknown>>("/api/admin/support/entitlements/repair", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function emergencyListingAction(pluginId: string, payload: EmergencyListingActionRequest) {
  return request<Record<string, unknown>>(`/api/admin/support/listings/${encodeURIComponent(pluginId)}/emergency-action`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface MonitorPathSnapshot {
  path: string;
  exists: boolean;
  bytes?: number | null;
}

export interface MonitorSnapshot {
  checked_at?: string;
  http_status?: number;
  overall?: {
    status?: string;
    readiness?: string;
    ready?: boolean;
    service?: string;
    release?: string;
    environment?: string;
    mode?: string;
  };
  app?: {
    product?: string;
    engine_lineage?: string;
    release?: string;
    environment?: string;
    api_mode?: string;
    project_root?: string;
    profile_root?: string;
    persistence?: Record<string, unknown>;
    auth?: Record<string, unknown>;
    engine?: Record<string, unknown>;
    storage?: {
      label?: string;
      total_bytes?: number;
      user_state_root?: string;
      roots?: Record<string, MonitorPathSnapshot>;
    };
    shell_modes?: Record<string, string>;
  };
  system?: {
    hostname?: string;
    disk?: {
      total_bytes?: number;
      used_bytes?: number;
      free_bytes?: number;
      used_percent?: number | null;
      threshold_bytes?: number;
      status?: string;
      mount_hint?: string;
    };
    memory?: {
      source?: string;
      total_bytes?: number | null;
      available_bytes?: number | null;
      used_bytes?: number | null;
      percent?: number | null;
    };
  };
  dependencies?: Record<string, Record<string, unknown>>;
  observability?: Record<string, unknown>;
  slo?: Record<string, unknown>;
  health?: Record<string, unknown>;
}

export function getMonitorSnapshot(signal?: AbortSignal) {
  return request<MonitorSnapshot>("/api/monitor", { signal });
}

export type DevStackInstance = { id: string; title?: string; kind?: string };
export type DevStackState = {
  agents?: DevStackInstance[];
  engines?: DevStackInstance[];
  selected?: { agent_id?: string; engine_id?: string };
  agent_url?: string;
  engine_url?: string;
};

export function getDevStack(signal?: AbortSignal) {
  return request<DevStackState>("/api/dev/stack", { signal });
}

export function postDevStack(agentId: string, engineId: string, start = true) {
  return request<Record<string, unknown>>("/api/dev/stack", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agent_id: agentId, engine_id: engineId, start }),
  });
}

export function pickLocalDirectory() {
  return request<{ directory: string | null }>("/api/dev/directory-picker", {
    method: "POST",
  });
}

export type SessionReportPayload = {
  note: string;
  session_id?: string | null;
  session_title?: string | null;
  project_id?: string | null;
  transcript?: string | null;
};

export type SessionReportResult = {
  filename: string;
  path: string;
  relative_path: string;
};

export function postSessionReport(payload: SessionReportPayload) {
  return request<SessionReportResult>("/api/dev/session-reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getPlatformHealth(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/admin/platform-health", { signal });
}

export function getInfrastructureMonitor(signal?: AbortSignal) {
  return request<Record<string, unknown>>("/api/admin/infrastructure-monitor", { signal });
}

export function exportAudit(page = 1, perPage = 100, actorId?: string | null, actionType?: string | null, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (actorId) params.set("actor_id", actorId);
  if (actionType) params.set("action_type", actionType);
  return request<Record<string, unknown>>(`/api/admin/audit?${params.toString()}`, { signal });
}

export function listAdminNotifications(limit = 50, signal?: AbortSignal) {
  return request<Record<string, unknown>>(`/api/admin/notifications?limit=${limit}`, { signal });
}

export function listAbuseQueue(state?: string | null, page = 1, perPage = 20, signal?: AbortSignal) {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (state) params.set("state", state);
  return request<Record<string, unknown>>(`/api/admin/accounts/abuse-queue?${params.toString()}`, { signal });
}

export function getAccountOperations(targetUserId: string, signal?: AbortSignal) {
  return request<Record<string, unknown>>(`/api/admin/accounts/${encodeURIComponent(targetUserId)}`, { signal });
}

export function updateAccountOperations(targetUserId: string, payload: AccountOperationsPatchRequest) {
  return request<Record<string, unknown>>(`/api/admin/accounts/${encodeURIComponent(targetUserId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function cleanupStorage(targetUserId: string) {
  return request<Record<string, unknown>>(`/api/admin/accounts/${encodeURIComponent(targetUserId)}/storage-cleanup`, {
    method: "POST",
  });
}

export function repairUsage(targetUserId: string, payload: UsageRepairRequest) {
  return request<Record<string, unknown>>(`/api/admin/accounts/${encodeURIComponent(targetUserId)}/usage-repair`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateUsername(username: string) {
  return updateAccountProfile({ username });
}
