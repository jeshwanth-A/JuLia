import { API_PROTOCOL_VERSION, type ApiErrorEnvelope, type ApiPath } from "./generated/contracts";

import { isPublicOrAuthPathname } from "@/lib/authRoutes";
import { sanitizeVisibleText, sanitizeVisibleValue } from "@/lib/publicText";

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

export type ToolType = "system" | "file";
export type ToolInteractionType = "choose" | "toggle" | "configure";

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

const VISION_TOOL_TERM_PATTERN = /\bvisions?\b/i;

function normalizeToolText(value: unknown): string {
  return String(value ?? "").trim().replace(/[_-]+/g, " ");
}

function hasVisionToolTerm(value: unknown): boolean {
  return VISION_TOOL_TERM_PATTERN.test(normalizeToolText(value));
}

function isVisibleUserTool(tool: Partial<ToolRecord> | null | undefined): boolean {
  if (!tool) return false;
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
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectListResponse {
  projects: ProjectRecord[];
}

export interface CreateProjectPayload {
  name: string;
  parameters?: Record<string, unknown>;
  state?: Record<string, unknown>;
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

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);
const REQUEST_RETRY_LIMIT = 3;
const REQUEST_RETRY_BASE_DELAY_MS = 250;
const REQUEST_RETRY_MAX_DELAY_MS = 4000;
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

function resolveServerAuthToken(): string | null {
  if (typeof window !== "undefined") {
    return null;
  }
  const fromEnv = (process.env.API_BEARER_TOKEN ?? "").trim();
  return fromEnv || null;
}

async function fetchWithAbort(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const controller = new AbortController();
  const upstream = init.signal;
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

function getDevBypassPersonaRuntime(): DevBypassPersona | null {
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
  return getDevBypassCookiePersona();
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
  return host === "localhost" || host === "127.0.0.1";
}

export function enableDevBypassMode(persona: DevBypassPersona = "developer"): void {
  if (!isDevModeEnabled() || !isBrowserRuntime()) {
    return;
  }
  const resolvedPersona = normalizeDevBypassPersona(persona) ?? "developer";
  try {
    window.localStorage.setItem(DEV_BYPASS_STORAGE_KEY, resolvedPersona);
  } catch {
    // Ignore storage write failures; cookie fallback still supports middleware bypass.
  }
  document.cookie = `${DEV_BYPASS_COOKIE_NAME}=${resolvedPersona}; Path=/; Max-Age=2592000; SameSite=Lax`;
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

export async function request<T>(path: ApiPath | string, init: RequestInit = {}): Promise<T> {
  const pathToken = String(path);
  await ensureFreshAuthSession(pathToken);
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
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

  let unauthorizedRetried = false;

  for (let attempt = 0; attempt <= REQUEST_RETRY_LIMIT; attempt += 1) {
    let response: Response;
    try {
      response = await fetchWithAbort(`${API_BASE_URL}${pathToken}`, {
        ...init,
        headers,
        cache: "no-store",
        credentials: "include",
      });
    } catch (cause) {
      if (attempt < REQUEST_RETRY_LIMIT) {
        await waitFor(nextRetryDelayMs(attempt + 1));
        continue;
      }
      throw cause;
    }

    if (response.status === 401 && !isAuthPath(pathToken) && !unauthorizedRetried) {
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

    if (response.status >= 500 && attempt < REQUEST_RETRY_LIMIT) {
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

function getWebSocketBaseUrl(): URL {
  const explicitWebSocketUrl = (process.env.NEXT_PUBLIC_WS_URL ?? "").trim();
  if (explicitWebSocketUrl) {
    const explicit = /^[a-z][a-z\d+\-.]*:\/\//i.test(explicitWebSocketUrl)
      ? explicitWebSocketUrl
      : `ws://${explicitWebSocketUrl}`;
    const socketUrl = new URL(explicit);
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
  if (isDevBypassEnabledRuntime()) {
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

export interface InteractionSubmitRequest {
  canvas_id: string;
  session_id: string;
  turn_id: string;
  action_id: string;
  action_type: string;
  state: Record<string, unknown>;
  work_item_id?: string | null;
}

export async function submitInteraction(payload: InteractionSubmitRequest) {
  const canonicalPayload = {
    session_id: payload.session_id,
    turn_id: payload.turn_id,
    work_item_id: payload.work_item_id ?? null,
    action_id: payload.action_id,
    state: payload.state,
  };
  if (String(payload.action_type || "").trim().toLowerCase() === "continue_with_selection") {
    return continueResponseInteraction(canonicalPayload);
  }
  return applyResponseInteraction(canonicalPayload);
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

export function getCurrentUser(signal?: AbortSignal) {
  return request<CurrentUserResponse>("/api/auth/me", { signal });
}

export function getAccountProfile(signal?: AbortSignal) {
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

export function logoutAuth() {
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
    settingsRequestInFlight = request<SettingsPayload>("/api/settings").finally(() => {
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

export function listTools(signal?: AbortSignal) {
  const normalizeToolType = (value: unknown): string => {
    const raw = String(value ?? "").trim().toLowerCase();
    return raw === "legacy-image" ? "file" : raw || "system";
  };
  return request<ToolsListResponse>("/api/tools", { signal }).then((payload) => ({
    tools: Array.isArray(payload?.tools)
      ? payload.tools
          .filter((tool) => isVisibleUserTool(tool))
          .map((tool) =>
            normalizeUserToolRecord({
              ...tool,
              tool_type: normalizeToolType(tool?.tool_type),
            }),
          )
      : [],
  }));
}

export function updateTool(toolId: string, payload: { enabled?: boolean; parameters?: Record<string, unknown> }) {
  const normalizeToolType = (value: unknown): string => {
    const raw = String(value ?? "").trim().toLowerCase();
    return raw === "legacy-image" ? "file" : raw || "system";
  };
  return request<ToolUpdateResponse>(`/api/tools/${encodeURIComponent(toolId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }).then((response) => ({
    tool: normalizeUserToolRecord({
      ...response.tool,
      tool_type: normalizeToolType(response?.tool?.tool_type),
    }),
  }));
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

export function getSubscriptionStatus(signal?: AbortSignal) {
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

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string");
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
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  action_id?: string | null;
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

function normalizeResponseInteractionCanvas(value: unknown): ResponseInteractionCanvas | null {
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

function normalizeResponseInteractionResult(value: unknown): ResponseInteractionResult {
  const record = asRecord(value);
  return {
    session_id: asString(record.session_id),
    turn_id: typeof record.turn_id === "string" ? record.turn_id : null,
    work_item_id: typeof record.work_item_id === "string" ? record.work_item_id : null,
    action_id: typeof record.action_id === "string" ? record.action_id : null,
    response_interaction: normalizeResponseInteractionCanvas(record.response_interaction),
  };
}

/* ------------------------------------------------------------------ */
/*  Work Items                                                         */
/* ------------------------------------------------------------------ */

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
  response_interaction?: ResponseInteractionCanvas | null;
  storage_ref: string;
  created_at: string;
  updated_at: string;
  provenance: Record<string, unknown>;
}

export interface WorkItemsListResponse {
  count: number;
  work_items: WorkItemRecord[];
}

function normalizeWorkItemRecord(value: unknown): WorkItemRecord {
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
    response_interaction: normalizeResponseInteractionCanvas(record.response_interaction),
    storage_ref: asString(record.storage_ref),
    created_at: asString(record.created_at),
    updated_at: asString(record.updated_at),
    provenance: asRecord(record.provenance),
  };
}

export function listWorkItems(
  options?: { limit?: number; status?: string; kind?: string },
  signal?: AbortSignal,
) {
  const params = new URLSearchParams();
  if (options?.limit) params.set("limit", String(options.limit));
  if (options?.status) params.set("status", options.status);
  if (options?.kind) params.set("kind", options.kind);
  const qs = params.toString();
  return request<WorkItemsListResponse>(`/api/runtime/work-items${qs ? `?${qs}` : ""}`, { signal }).then((response) => ({
    count: typeof response?.count === "number" ? response.count : 0,
    work_items: Array.isArray(response?.work_items) ? response.work_items.map(normalizeWorkItemRecord) : [],
  }));
}

export function getWorkItem(workItemId: string, signal?: AbortSignal) {
  return request<WorkItemRecord>(`/api/runtime/work-items/${encodeURIComponent(workItemId)}`, { signal }).then(
    normalizeWorkItemRecord,
  );
}

export function deleteWorkItem(workItemId: string) {
  return request<{ work_item_id?: string; deleted?: boolean }>(`/api/runtime/work-items/${encodeURIComponent(workItemId)}`, {
    method: "DELETE",
  });
}

export function getResponseInteraction(
  sessionId: string,
  options?: { turnId?: string | null; workItemId?: string | null; signal?: AbortSignal },
) {
  const params = new URLSearchParams({ session_id: sessionId });
  if (options?.turnId) params.set("turn_id", options.turnId);
  if (options?.workItemId) params.set("work_item_id", options.workItemId);
  return request<ResponseInteractionResult>(`/api/agent/interactions/current?${params.toString()}`, {
    signal: options?.signal,
  }).then(normalizeResponseInteractionResult);
}

export function applyResponseInteraction(payload: {
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  action_id?: string | null;
  state?: Record<string, unknown>;
  state_patch?: Record<string, unknown>;
  selection?: Record<string, unknown>;
  values?: Record<string, unknown>;
  field_id?: string | null;
  state_key?: string | null;
  value?: unknown;
  context?: Record<string, unknown>;
  prompt?: string | null;
}) {
  return request<ResponseInteractionResult>("/api/agent/interactions/apply", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then(normalizeResponseInteractionResult);
}

export function continueResponseInteraction(payload: {
  session_id: string;
  turn_id?: string | null;
  work_item_id?: string | null;
  action_id?: string | null;
  state?: Record<string, unknown>;
  state_patch?: Record<string, unknown>;
  selection?: Record<string, unknown>;
  values?: Record<string, unknown>;
  field_id?: string | null;
  state_key?: string | null;
  value?: unknown;
  context?: Record<string, unknown>;
  prompt?: string | null;
}) {
  return request<Record<string, unknown>>("/api/agent/interactions/continue", {
    method: "POST",
    body: JSON.stringify(payload),
  }).then((response) => {
    const record = asRecord(response);
    if ("response_interaction" in record) {
      record.response_interaction = normalizeResponseInteractionCanvas(record.response_interaction);
    }
    return record;
  });
}

/* ------------------------------------------------------------------ */
/*  Action Logs                                                        */
/* ------------------------------------------------------------------ */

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

function normalizeActionLogRecord(value: unknown): ActionLogRecord {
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
    record_refs: Array.isArray(record.record_refs) ? record.record_refs.map(String) : []
  };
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
