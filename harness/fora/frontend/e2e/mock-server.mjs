import { createServer } from "node:http";
import { randomUUID } from "node:crypto";

import { WebSocketServer } from "ws";

const APP_URL = process.env.E2E_APP_URL ?? "http://127.0.0.1:3100";
const PORT = Number(process.env.E2E_MOCK_PORT ?? 4100);
const API_PROTOCOL_VERSION = "1.1";
const JSON_CONTENT_TYPE = "application/json; charset=utf-8";
const ONE_HOUR_SECONDS = 60 * 60;

function isoNow() {
  return new Date().toISOString();
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function withOffset(minutes) {
  return new Date(Date.now() + minutes * 60_000).toISOString();
}

function parseCookies(header = "") {
  return Object.fromEntries(
    header
      .split(";")
      .map((chunk) => chunk.trim())
      .filter(Boolean)
      .map((chunk) => {
        const index = chunk.indexOf("=");
        if (index === -1) {
          return [chunk, ""];
        }
        return [chunk.slice(0, index), decodeURIComponent(chunk.slice(index + 1))];
      }),
  );
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let raw = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => {
      raw += chunk;
    });
    req.on("end", () => {
      if (!raw.trim()) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(raw));
      } catch (error) {
        reject(error);
      }
    });
    req.on("error", reject);
  });
}

function writeJson(res, status, payload, extraHeaders = {}) {
  res.writeHead(status, {
    "content-type": JSON_CONTENT_TYPE,
    ...extraHeaders,
  });
  res.end(JSON.stringify(payload));
}

function writeEmpty(res, status, extraHeaders = {}) {
  res.writeHead(status, extraHeaders);
  res.end();
}

function applyCors(req, res) {
  const origin = req.headers.origin;
  if (origin) {
    res.setHeader("Access-Control-Allow-Origin", origin);
    res.setHeader("Vary", "Origin");
  }
  res.setHeader("Access-Control-Allow-Credentials", "true");
  res.setHeader(
    "Access-Control-Allow-Headers",
    // Same custom headers the real API allows (src/lib/api.ts adds the runtime-mode ones to every call);
    // a missing one fails the CORS preflight and every request reads "Failed to fetch".
    "Content-Type, Authorization, X-Julia-Dev-Bypass, X-OpenCode-Directory, X-Forge-Runtime-Mode, X-Forgefora-Self-Dev, Last-Event-ID",
  );
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS");
}

function buildCookie(name, value, maxAgeSeconds) {
  return `${name}=${encodeURIComponent(value)}; Path=/; Max-Age=${maxAgeSeconds}; SameSite=Lax`;
}

function clearCookie(name) {
  return `${name}=; Path=/; Max-Age=0; SameSite=Lax`;
}

function maskEmail(email) {
  const [local, domain] = String(email).split("@");
  if (!local || !domain) {
    return email;
  }
  return `${local.slice(0, 2)}***@${domain}`;
}

function buildSeedUser({
  email,
  password,
  name,
  username,
  forgeName,
  roles,
  isAdmin = false,
  isSeller = false,
  memberNumber,
  provider = "password",
}) {
  return {
    id: `user-${username}`,
    email,
    password,
    name,
    username,
    forge_name: forgeName,
    roles,
    is_admin: isAdmin,
    is_seller: isSeller,
    member_number: memberNumber,
    plan_tier: "free",
    provider,
    storage_used_bytes: 42 * 1024 * 1024,
    storage_cap_bytes: 500 * 1024 * 1024,
    created_at: withOffset(-60 * 24),
    updated_at: withOffset(-10),
  };
}

const seedUsers = () => [
  buildSeedUser({
    email: "buyer@example.com",
    password: "Password123!",
    name: "Buyer",
    username: "buyer",
    forgeName: "buyer-space",
    roles: ["buyer"],
    memberNumber: 101,
  }),
  buildSeedUser({
    email: "seller@example.com",
    password: "Password123!",
    name: "Seller",
    username: "seller",
    forgeName: "seller-studio",
    roles: ["seller"],
    isSeller: true,
    memberNumber: 102,
  }),
  buildSeedUser({
    email: "admin@example.com",
    password: "Password123!",
    name: "Admin",
    username: "admin",
    forgeName: "admin-lab",
    roles: ["admin"],
    isAdmin: true,
    memberNumber: 103,
  }),
  buildSeedUser({
    // Password login for this user answers with an email one-time-code challenge (the current Fora login path).
    email: "otp@example.com",
    password: "Password123!",
    name: "Otp",
    username: "otp",
    forgeName: "otp-room",
    roles: ["buyer"],
    memberNumber: 120,
  }),
  buildSeedUser({
    email: "refresh@example.com",
    password: "Password123!",
    name: "Refresh",
    username: "refresh",
    forgeName: "refresh-zone",
    roles: ["buyer"],
    memberNumber: 104,
  }),
  buildSeedUser({
    email: "oauth@example.com",
    password: "Password123!",
    name: "OAuth",
    username: "oauth",
    forgeName: "oauth-studio",
    roles: ["buyer"],
    memberNumber: 105,
    provider: "google",
  }),
];

const seedProjects = () => [
  {
    id: "project-space",
    user_id: "workspace-owner",
    name: "My Space",
    parameters: {},
    state: { workspace_role: "default_space", color: "#3f7cf4" },
    created_at: withOffset(-60 * 24),
    updated_at: withOffset(-30),
  },
  {
    id: "project-alpha",
    user_id: "workspace-owner",
    name: "Alpha Launch",
    parameters: {},
    state: { color: "#ec6b2f" },
    created_at: withOffset(-60 * 12),
    updated_at: withOffset(-20),
  },
];

const seedRuntimeFiles = () => [
  {
    schema: "runtime_file_v1",
    file_id: "file-main",
    title: "main.py",
    location: "files/src/main.py",
    source: "manual",
    role: "code",
    description: "Demo runnable Python file",
    notes: "",
    preview: "print('hello from Forge')",
    tags: ["demo"],
    favorite: false,
    archived: false,
    media_type: "text/x-python",
    size_bytes: 27,
    query_id: null,
    related_vision_ids: [],
    source_tool_name: "mock",
    project_id: "project-space",
    storage_mode: "managed",
    storage_ref: "files/src/main.py",
    created_at: withOffset(-20),
    updated_at: withOffset(-5),
    provenance: {},
  },
  {
    schema: "runtime_file_v1",
    file_id: "file-notes",
    title: "notes.md",
    location: "files/docs/notes.md",
    source: "manual",
    role: "document",
    description: "Demo notes file",
    notes: "",
    preview: "# Notes",
    tags: ["docs"],
    favorite: true,
    archived: false,
    media_type: "text/markdown",
    size_bytes: 7,
    query_id: null,
    related_vision_ids: [],
    source_tool_name: "mock",
    project_id: "project-alpha",
    storage_mode: "managed",
    storage_ref: "files/docs/notes.md",
    created_at: withOffset(-15),
    updated_at: withOffset(-4),
    provenance: {},
  },
];

const installedPlugins = [
  {
    id: "starter-kit",
    name: "Starter Kit",
    version: "1.0.0",
    description: "A lightweight starter plugin.",
    author: "Forge",
    type: "tooling",
    installed: true,
    enabled: true,
    loaded: true,
    icon: "spark",
    price_cents: 0,
    currency: "usd",
  },
];

const marketplacePlugins = [
  {
    id: "starter-kit",
    name: "Starter Kit",
    version: "1.0.0",
    description: "A lightweight starter plugin.",
    author: "Forge",
    type: "tooling",
    installed: true,
    enabled: true,
    loaded: true,
    icon: "spark",
    price_cents: 0,
    currency: "usd",
  },
  {
    id: "pro-automation",
    name: "Pro Automation",
    version: "2.4.0",
    description: "Workflow helpers for larger projects.",
    author: "Forge",
    type: "automation",
    installed: false,
    enabled: false,
    loaded: false,
    icon: "bolt",
    price_cents: 1900,
    currency: "usd",
  },
];

function createState() {
  return {
    users: new Map(seedUsers().map((user) => [user.email, user])),
    accessTokens: new Map(),
    refreshTokens: new Map(),
    passwordResetTokens: new Map(),
    oauthExchanges: new Map(),
    challenges: new Map(),
    projects: seedProjects(),
    runtimeFiles: seedRuntimeFiles(),
    opencodeSessions: [],
    nonstopRuns: new Map(),
    superRuns: new Map(),
    agentQueries: [],
    agentCancels: [],
    projectLoads: [],
    projectSensitiveRequests: {
      tools: [],
      workItems: [],
    },
    counters: {
      auth_refresh: 0,
      auth_logout: 0,
      opencode_session_create: 0,
      opencode_event_subscribe: 0,
      agent_ws_connect: 0,
      project_load: 0,
    },
    sseClients: new Set(),
    agentSockets: new Set(),
  };
}

let state = createState();

function closeRealtimeConnections() {
  for (const client of state.sseClients) {
    clearInterval(client.keepAlive);
    client.res.end();
  }
  state.sseClients.clear();
  for (const socket of state.agentSockets) {
    socket.close();
  }
  state.agentSockets.clear();
}

function resetState() {
  closeRealtimeConnections();
  state = createState();
}

function defaultUserNameFromEmail(email) {
  return String(email).split("@")[0]?.replace(/[^a-z0-9_-]/gi, "-") || "user";
}

function ensureUser(email, overrides = {}) {
  const normalizedEmail = String(email).trim().toLowerCase();
  let user = state.users.get(normalizedEmail);
  if (!user) {
    const username = defaultUserNameFromEmail(normalizedEmail);
    user = buildSeedUser({
      email: normalizedEmail,
      password: "Password123!",
      name: overrides.name ?? username,
      username,
      forgeName: overrides.forge_name ?? "",
      roles: overrides.roles ?? ["buyer"],
      isAdmin: overrides.is_admin ?? false,
      isSeller: overrides.is_seller ?? false,
      memberNumber: 200 + state.users.size,
      provider: overrides.provider ?? "password",
    });
    state.users.set(normalizedEmail, user);
  }
  Object.assign(user, overrides, { email: normalizedEmail });
  return user;
}

function buildAuthUser(user) {
  return {
    id: user.id,
    email: user.email,
    name: user.name,
    username: user.username,
    forge_name: user.forge_name,
    card_title: `Forge for ${user.forge_name || user.username}`,
    needs_forge_setup: !String(user.forge_name ?? "").trim(),
    member_number: user.member_number,
    plan_tier: user.plan_tier,
    storage_used: user.storage_used_bytes,
    storage_cap: user.storage_cap_bytes,
    roles: [...user.roles],
    is_admin: Boolean(user.is_admin),
    is_seller: Boolean(user.is_seller),
  };
}

function buildAccountProfile(user) {
  return {
    user_id: user.id,
    email: user.email,
    username: user.username,
    forge_name: user.forge_name || "",
    display_name: user.name,
    avatar_url: "",
    bio: "",
    member_number: user.member_number,
    member_label: `User ${user.member_number}`,
    card_title: `Forge for ${user.forge_name || user.username}`,
    plan_tier: user.plan_tier,
    storage_used_bytes: user.storage_used_bytes,
    storage_cap_bytes: user.storage_cap_bytes,
    roles: [...user.roles],
    is_admin: Boolean(user.is_admin),
    is_seller: Boolean(user.is_seller),
    auth_provider_hints: [user.provider ?? "password"],
    forge_name_set_at: user.forge_name ? user.updated_at : null,
    needs_forge_name: !String(user.forge_name ?? "").trim(),
    username_last_changed_at: user.updated_at,
    username_can_change_at: withOffset(60 * 24 * 30),
    username_change_cooldown_days: 30,
    created_at: user.created_at,
    updated_at: user.updated_at,
  };
}

function buildSubscriptionStatus(user) {
  return {
    user_id: user.id,
    plan_id: user.plan_tier,
    status: "active",
    provider: user.plan_tier === "free" ? null : "stripe",
    started_at: user.created_at,
    current_period_end: withOffset(60 * 24 * 30),
    purchased_plugin_ids: ["starter-kit"],
  };
}

function buildSession(user, { provider = "password", forceProtectedRefresh = false } = {}) {
  const accessToken = `access-${randomUUID()}`;
  const refreshToken = `refresh-${randomUUID()}`;
  state.accessTokens.set(accessToken, {
    email: user.email,
    provider,
    forceProtectedRefresh,
  });
  state.refreshTokens.set(refreshToken, {
    email: user.email,
    provider,
  });
  return {
    accessToken,
    refreshToken,
    expiresAt: Math.floor(Date.now() / 1000) + ONE_HOUR_SECONDS,
  };
}

function setAuthCookies(res, accessToken, refreshToken) {
  res.setHeader("Set-Cookie", [
    buildCookie("julia_access_token", accessToken, ONE_HOUR_SECONDS),
    buildCookie("julia_refresh_token", refreshToken, ONE_HOUR_SECONDS * 24),
  ]);
}

function clearAuthCookies(res) {
  res.setHeader("Set-Cookie", [
    clearCookie("julia_access_token"),
    clearCookie("julia_refresh_token"),
    clearCookie("julia_token_validated_at"),
  ]);
}

function getAccessToken(req) {
  const authHeader = String(req.headers.authorization ?? "").trim();
  if (authHeader.toLowerCase().startsWith("bearer ")) {
    return authHeader.slice(7).trim();
  }
  const cookies = parseCookies(req.headers.cookie);
  return String(cookies.julia_access_token ?? "").trim();
}

function getRefreshToken(req) {
  const cookies = parseCookies(req.headers.cookie);
  return String(cookies.julia_refresh_token ?? "").trim();
}

function authenticateRequest(req, pathname) {
  const accessToken = getAccessToken(req);
  if (!accessToken) {
    return { ok: false, status: 401, message: "Authentication required." };
  }
  const session = state.accessTokens.get(accessToken);
  if (!session) {
    return { ok: false, status: 401, message: "Invalid access token." };
  }
  if (session.forceProtectedRefresh && pathname !== "/api/auth/me") {
    session.forceProtectedRefresh = false;
    return { ok: false, status: 401, message: "Access token expired." };
  }
  const user = state.users.get(session.email);
  if (!user) {
    return { ok: false, status: 401, message: "Unknown user." };
  }
  return { ok: true, user, accessToken, session };
}

function requireAuth(req, res, pathname) {
  const auth = authenticateRequest(req, pathname);
  if (!auth.ok) {
    writeJson(res, auth.status, { detail: auth.message });
    return null;
  }
  return auth;
}

function buildDebugState() {
  return {
    counters: clone(state.counters),
    project_loads: clone(state.projectLoads),
    opencode_sessions: state.opencodeSessions.map((session) => ({
      id: session.id,
      title: session.title,
      project_id: session.projectID,
    })),
    project_sensitive_requests: {
      tools: clone(state.projectSensitiveRequests.tools),
      work_items: clone(state.projectSensitiveRequests.workItems),
    },
    agent_queries: clone(state.agentQueries),
    agent_cancels: clone(state.agentCancels),
    users: Object.fromEntries(
      [...state.users.entries()].map(([email, user]) => [
        email,
        {
          forge_name: user.forge_name,
          roles: [...user.roles],
          is_admin: user.is_admin,
          is_seller: user.is_seller,
        },
      ]),
    ),
  };
}

function createChallenge(mode, email) {
  const code = "246810";
  const challenge = {
    id: `challenge-${randomUUID()}`,
    mode,
    email,
    code,
    created_at: isoNow(),
  };
  state.challenges.set(challenge.id, challenge);
  return challenge;
}

function buildOpencodeSession(title = "") {
  const count = state.opencodeSessions.length + 1;
  const timestamp = Date.now();
  return {
    id: `session-${count}`,
    projectID: null,
    directory: "C:\\mock-workspace",
    title: title || `Workspace Session ${count}`,
    version: "1",
    time: { created: timestamp, updated: timestamp },
    createdAt: isoNow(),
    updatedAt: isoNow(),
  };
}

function buildSuperMultiAgentGateGraph({
  projectId = "project-space",
  sessionId = "session-1",
} = {}) {
  const runId = "smar-phase-26-browser";
  const rootOwnerId = "owner-phase26-root";
  const deliveryOwnerId = "owner-phase26-delivery";
  const reviewOwnerId = "owner-phase26-review";
  const graph = {
    schema: "super_multi_agent_run_graph_v1",
    run_id: runId,
    user_id: "workspace-owner",
    project_id: projectId,
    session_id: sessionId,
    turn_id: "turn-phase26-browser",
    nonstop_run_id: "nsr-phase-26",
    taskation_mode: "super_multi_agent",
    status: "blocked",
    root_owner_id: rootOwnerId,
    owner_nodes: [
      {
        schema: "super_multi_agent_owner_node_v1",
        agent_id: rootOwnerId,
        run_id: runId,
        parent_agent_id: null,
        owner_path: [rootOwnerId],
        spawn_depth: 0,
        heading: "Phase 26 Root Owner",
        objective: "Own the visible Super Multi Agent gate.",
        assignment_reason: "The gate requires recursive command governance.",
        model_token: "openai/gpt-5.5-owner",
        model_selection_source: "selected_default",
        status: "active",
        authority_scope_id: `${rootOwnerId}.scope`,
        active_command_ids: ["cmd-phase26-spawn-delivery"],
        child_agent_ids: [deliveryOwnerId],
        budget_slice: { max_model_calls: 6 },
        action_truth: {
          schema: "action_truth_v1",
          states: [
            { state: "planned", description: "Created the root owner lane." },
            { state: "attempted", description: "Issued recursive owner commands." },
          ],
          summary: "Root owner command lane opened.",
        },
      },
      {
        schema: "super_multi_agent_owner_node_v1",
        agent_id: deliveryOwnerId,
        run_id: runId,
        parent_agent_id: rootOwnerId,
        owner_path: [rootOwnerId, deliveryOwnerId],
        spawn_depth: 1,
        heading: "Phase 26 Delivery Owner",
        objective: "Coordinate worker and nested verification lanes.",
        assignment_reason: "Recursive delivery needs a bounded sub-owner.",
        model_token: "openai/gpt-5.5-child",
        model_selection_source: "owner_choice",
        status: "active",
        authority_scope_id: `${deliveryOwnerId}.scope`,
        active_command_ids: ["cmd-phase26-worker", "cmd-phase26-spawn-review"],
        child_agent_ids: ["worker-phase26", reviewOwnerId],
        budget_slice: { max_model_calls: 4 },
        action_truth: {
          schema: "action_truth_v1",
          states: [{ state: "changed", description: "Accepted bounded worker evidence." }],
          summary: "Delivery owner produced inspectable work.",
        },
      },
      {
        schema: "super_multi_agent_owner_node_v1",
        agent_id: reviewOwnerId,
        run_id: runId,
        parent_agent_id: deliveryOwnerId,
        owner_path: [rootOwnerId, deliveryOwnerId, reviewOwnerId],
        spawn_depth: 2,
        heading: "Phase 26 Review Owner",
        objective: "Own the nested verification lane.",
        assignment_reason: "Super mode proves deeper owner recursion.",
        model_token: "openai/gpt-5.5-review",
        model_selection_source: "owner_choice",
        status: "complete",
        authority_scope_id: `${reviewOwnerId}.scope`,
        active_command_ids: ["cmd-phase26-reviewer"],
        child_agent_ids: ["reviewer-phase26"],
        budget_slice: { max_model_calls: 2 },
        action_truth: {
          schema: "action_truth_v1",
          states: [{ state: "verified", description: "Nested reviewer accepted the evidence." }],
          summary: "Review owner verified the lane.",
        },
      },
    ],
    worker_nodes: [
      {
        schema: "super_multi_agent_worker_node_v1",
        agent_id: "worker-phase26",
        run_id: runId,
        parent_agent_id: deliveryOwnerId,
        owner_path: [rootOwnerId, deliveryOwnerId],
        role: "worker",
        heading: "Phase 26 Evidence Worker",
        task: "Produce inspectable recursive orchestration evidence.",
        command_id: "cmd-phase26-worker",
        status: "complete",
        model_token: "openai/gpt-5.5-worker",
        output: {
          status: "complete",
          summary: "Worker produced the Phase 26 visible evidence report.",
          reports: [
            {
              resource_id: "report.phase26.worker",
              kind: "report",
              label: "Phase 26 worker report",
              status: "available",
            },
          ],
          action_truth: {
            schema: "action_truth_v1",
            states: [{ state: "changed", description: "Produced the worker report." }],
            summary: "Worker evidence is available.",
          },
        },
      },
    ],
    reviewer_nodes: [
      {
        schema: "super_multi_agent_worker_node_v1",
        agent_id: "reviewer-phase26",
        run_id: runId,
        parent_agent_id: reviewOwnerId,
        owner_path: [rootOwnerId, deliveryOwnerId, reviewOwnerId],
        role: "reviewer",
        heading: "Phase 26 Verification Reviewer",
        task: "Verify recursive evidence and command governance.",
        command_id: "cmd-phase26-reviewer",
        status: "complete",
        model_token: "openai/gpt-5.5-reviewer",
        output: {
          status: "complete",
          summary: "Reviewer verified recursive owner evidence.",
          verification_results: [
            {
              resource_id: "verification.phase26.browser",
              kind: "verification",
              label: "Phase 26 browser verification",
              status: "passed",
              result: "passed",
            },
          ],
        },
      },
    ],
    command_ledger: [
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-phase26-spawn-delivery",
        run_id: runId,
        issuer_agent_id: rootOwnerId,
        target_agent_id: deliveryOwnerId,
        target_scope_id: `${deliveryOwnerId}.scope`,
        kind: "spawn_owner",
        status: "complete",
        priority: 80,
        objective: "Spawn the delivery owner.",
        rationale: "Recursive ownership is required.",
        required_capabilities: ["use_existing_tools"],
        required_tool_ids: [],
        resource_read_refs: [{ ref: "files/phase26-input.md", kind: "file" }],
        resource_write_refs: [],
        budget_reservation: { max_model_calls: 1 },
        idempotency_key: "phase26-spawn-delivery",
      },
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-phase26-spawn-review",
        run_id: runId,
        root_command_id: "cmd-phase26-spawn-delivery",
        parent_command_id: "cmd-phase26-spawn-delivery",
        issuer_agent_id: deliveryOwnerId,
        target_agent_id: reviewOwnerId,
        target_scope_id: `${reviewOwnerId}.scope`,
        kind: "spawn_owner",
        status: "complete",
        priority: 70,
        objective: "Spawn the nested review owner.",
        rationale: "A second owner level proves recursion.",
        required_capabilities: ["use_existing_tools"],
        required_tool_ids: [],
        resource_read_refs: [{ ref: "files/phase26-input.md", kind: "file" }],
        resource_write_refs: [],
        budget_reservation: { max_model_calls: 1 },
        idempotency_key: "phase26-spawn-review",
      },
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-phase26-expired",
        run_id: runId,
        issuer_agent_id: deliveryOwnerId,
        target_scope_id: `${deliveryOwnerId}.scope`,
        kind: "mutate_resource",
        status: "expired",
        priority: 55,
        objective: "Hold an expired lease on the shared plan.",
        rationale: "The gate must show lease expiry honestly.",
        required_capabilities: ["use_existing_tools"],
        required_tool_ids: ["write_file"],
        resource_read_refs: [],
        resource_write_refs: [{ ref: "files/phase26-shared-plan.md", kind: "file" }],
        budget_reservation: { max_model_calls: 1 },
        lease_id: "lease-phase26-expired",
        idempotency_key: "phase26-expired",
        expires_at: withOffset(-1),
      },
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-phase26-conflict",
        run_id: runId,
        issuer_agent_id: reviewOwnerId,
        target_scope_id: `${reviewOwnerId}.scope`,
        kind: "mutate_resource",
        status: "blocked",
        priority: 30,
        objective: "Write the shared plan while a higher-priority command owns it.",
        rationale: "The lower-priority write must not run silently.",
        required_capabilities: ["use_existing_tools"],
        required_tool_ids: ["write_file"],
        resource_read_refs: [],
        resource_write_refs: [{ ref: "files/phase26-shared-plan.md", kind: "file" }],
        budget_reservation: { max_model_calls: 1 },
        idempotency_key: "phase26-conflict",
        rejection: {
          schema: "super_multi_agent_command_rejection_v1",
          code: "conflict_blocked",
          message: "Active command cmd-phase26-expired already held files/phase26-shared-plan.md.",
          safe_to_show: true,
          recoverable: true,
          required_user_action: "Recover the lease or retry after the lock clears.",
          created_at: isoNow(),
        },
      },
      {
        schema: "super_multi_agent_command_v1",
        command_id: "cmd-phase26-boundary",
        run_id: runId,
        issuer_agent_id: reviewOwnerId,
        target_scope_id: `${reviewOwnerId}.scope`,
        kind: "create_tool",
        status: "rejected",
        priority: 40,
        objective: "Create a tool outside the inherited capability boundary.",
        rationale: "Capability expansion must be rejected.",
        required_capabilities: ["create_tools"],
        required_tool_ids: ["register_tool"],
        resource_read_refs: [],
        resource_write_refs: [],
        budget_reservation: { max_model_calls: 1 },
        idempotency_key: "phase26-boundary",
        rejection: {
          schema: "super_multi_agent_command_rejection_v1",
          code: "capability_not_selected",
          message: "Command requires unselected capability: create_tools.",
          safe_to_show: true,
          recoverable: true,
          required_user_action: "Enable the missing capability or edit the command.",
          created_at: isoNow(),
        },
      },
    ],
    leases: [
      {
        schema: "super_multi_agent_command_lease_v1",
        lease_id: "lease-phase26-expired",
        command_id: "cmd-phase26-expired",
        run_id: runId,
        agent_id: deliveryOwnerId,
        scope_id: `${deliveryOwnerId}.scope`,
        status: "expired",
        resource_locks: [
          {
            resource_ref: "files/phase26-shared-plan.md",
            mode: "write",
            reason: "mutate_resource",
          },
        ],
        budget_reserved: { max_model_calls: 1 },
        heartbeat_at: withOffset(-2),
        expires_at: withOffset(-1),
        created_at: withOffset(-3),
        released_at: withOffset(-1),
      },
    ],
    conflicts: [
      {
        schema: "super_multi_agent_command_conflict_v1",
        conflict_id: "conflict-phase26-write",
        run_id: runId,
        kind: "same_resource_write",
        command_ids: ["cmd-phase26-expired", "cmd-phase26-conflict"],
        resource_refs: [{ ref: "files/phase26-shared-plan.md", kind: "write" }],
        severity: "blocking",
        resolution: "reject_lower_priority",
        reason: "The lower-priority write cannot run while the shared plan lock is active.",
        resolved_by_command_id: null,
        created_at: isoNow(),
      },
    ],
    authority_scopes: [
      {
        schema: "super_multi_agent_authority_scope_v1",
        scope_id: `${rootOwnerId}.scope`,
        run_id: runId,
        agent_id: rootOwnerId,
        parent_scope_id: null,
        user_id: "workspace-owner",
        project_id: projectId,
        session_id: sessionId,
        turn_id: "turn-phase26-browser",
        nonstop_run_id: "nsr-phase-26",
        owner_path: [rootOwnerId],
        spawn_depth: 0,
        capability_selection: ["use_existing_tools", "create_tools"],
        allowed_tool_ids: ["read_file", "write_file", "register_tool"],
        memory_scope: "workspace",
        access_scope: "workspace",
        control_policy: "forge_chooses",
        resource_read_refs: [{ ref: "files/phase26-input.md", kind: "file" }],
        resource_write_refs: [{ ref: "files/phase26-shared-plan.md", kind: "file" }],
        package_refs: [],
        budget_slice: { max_model_calls: 6 },
        confirmation_required: false,
        created_at: isoNow(),
      },
      {
        schema: "super_multi_agent_authority_scope_v1",
        scope_id: `${deliveryOwnerId}.scope`,
        run_id: runId,
        agent_id: deliveryOwnerId,
        parent_scope_id: `${rootOwnerId}.scope`,
        user_id: "workspace-owner",
        project_id: projectId,
        session_id: sessionId,
        turn_id: "turn-phase26-browser",
        nonstop_run_id: "nsr-phase-26",
        owner_path: [rootOwnerId, deliveryOwnerId],
        spawn_depth: 1,
        capability_selection: ["use_existing_tools"],
        allowed_tool_ids: ["read_file", "write_file"],
        memory_scope: "workspace",
        access_scope: "workspace",
        control_policy: "forge_chooses",
        resource_read_refs: [{ ref: "files/phase26-input.md", kind: "file" }],
        resource_write_refs: [{ ref: "files/phase26-shared-plan.md", kind: "file" }],
        package_refs: [],
        budget_slice: { max_model_calls: 4 },
        confirmation_required: false,
        created_at: isoNow(),
      },
      {
        schema: "super_multi_agent_authority_scope_v1",
        scope_id: `${reviewOwnerId}.scope`,
        run_id: runId,
        agent_id: reviewOwnerId,
        parent_scope_id: `${deliveryOwnerId}.scope`,
        user_id: "workspace-owner",
        project_id: projectId,
        session_id: sessionId,
        turn_id: "turn-phase26-browser",
        nonstop_run_id: "nsr-phase-26",
        owner_path: [rootOwnerId, deliveryOwnerId, reviewOwnerId],
        spawn_depth: 2,
        capability_selection: ["use_existing_tools"],
        allowed_tool_ids: ["read_file"],
        memory_scope: "workspace",
        access_scope: "workspace",
        control_policy: "forge_chooses",
        resource_read_refs: [{ ref: "files/phase26-input.md", kind: "file" }],
        resource_write_refs: [],
        package_refs: [],
        budget_slice: { max_model_calls: 2 },
        confirmation_required: false,
        created_at: isoNow(),
      },
    ],
    runtime_limits: {
      max_owner_depth: 2,
      max_owner_nodes_total: 5,
      max_owner_nodes_active: 3,
      max_worker_nodes_total: 8,
      max_worker_nodes_active: 4,
      max_commands_total: 16,
      max_active_leases: 4,
      max_graph_iterations: 1,
      max_model_calls: 10,
      max_tool_calls: null,
      max_cost_usd: null,
      max_consecutive_failures: 2,
      max_no_progress_commands: 3,
    },
    budget: {
      model_calls_reserved: 0,
      model_calls_used: 3,
      tool_calls_reserved: 0,
      tool_calls_used: 0,
      cost_reserved_usd: 0,
      cost_used_usd: 0,
      blocked_reason: null,
    },
    capability_selection: ["use_existing_tools", "create_tools"],
    continuation_mode: "nonstop",
    control_policy: "forge_chooses",
    memory_scope: "workspace",
    access_scope: "workspace",
    synthesis: {
      schema: "super_multi_agent_synthesis_v1",
      summary: "Phase 26 Super graph proved recursive owners, expiry, conflict blocking, and authority rejection.",
      user_visible_result: "Super Multi Agent is visible and governed for the Phase 26 gate.",
      command_refs: [
        "cmd-phase26-spawn-delivery",
        "cmd-phase26-spawn-review",
        "cmd-phase26-expired",
        "cmd-phase26-conflict",
        "cmd-phase26-boundary",
      ],
      owner_refs: [rootOwnerId, deliveryOwnerId, reviewOwnerId],
      worker_refs: ["worker-phase26", "reviewer-phase26"],
      accepted_outputs: ["Phase 26 worker report", "Phase 26 browser verification"],
      rejected_outputs: ["cmd-phase26-boundary"],
      blocked_paths: ["cmd-phase26-conflict", "Command requires unselected capability: create_tools."],
      failed_paths: [],
      expired_paths: ["cmd-phase26-expired"],
      unverified_claims: [],
      next_recommendation: "Recover expired leases or retry the blocked command after the lock clears.",
      requires_user_choice: true,
    },
    verification: {
      schema: "super_multi_agent_verification_summary_v1",
      passed_count: 1,
      failed_count: 0,
      blocked_count: 2,
      unverified_count: 0,
      evidence_refs: ["verification.phase26.browser"],
      notes: "Derived from browser mock graph for Phase 26 proof.",
    },
    action_truth: {
      schema: "action_truth_v1",
      turn_id: "turn-phase26-browser",
      session_id: sessionId,
      project_id: projectId,
      states: [
        { state: "planned", description: "Opened a recursive Super Multi Agent graph." },
        { state: "attempted", description: "Adjudicated command ledger entries." },
        { state: "changed", description: "Accepted bounded worker evidence." },
        { state: "verified", description: "Recorded reviewer verification." },
        { state: "blocked", description: "Blocked conflict and capability-boundary commands." },
        { state: "next", description: "Recover expired leases or retry after the lock clears." },
      ],
      summary: "Phase 26 Super graph is visible and governed.",
    },
    response_resources: [
      {
        resource_id: `super_multi_agent.${runId}`,
        kind: "super_multi_agent_graph",
        label: "Super Multi Agent graph",
        status: "blocked",
      },
      {
        resource_id: `super_commands.${runId}`,
        kind: "command_ledger",
        label: "Command ledger",
        status: "blocked",
      },
      {
        resource_id: `super_conflicts.${runId}`,
        kind: "command_conflicts",
        label: "Command conflicts",
        status: "blocked",
      },
      {
        resource_id: `super_leases.${runId}`,
        kind: "command_leases",
        label: "Command leases",
        status: "expired",
      },
    ],
    created_at: isoNow(),
    updated_at: isoNow(),
  };
  state.superRuns.set(runId, graph);
  return graph;
}

function superRunResponse(graph, extra = {}) {
  return {
    run: graph,
    controls: [
      { action_id: "pause", action_type: "pause", label: "Pause" },
      { action_id: "stop", action_type: "stop", label: "Stop" },
      { action_id: "recover", action_type: "recover", label: "Recover" },
    ],
    ...extra,
  };
}

function getOrCreateSuperRun(runId) {
  return state.superRuns.get(runId) ?? buildSuperMultiAgentGateGraph();
}

function buildNonstopGateRun({
  objective = "Phase 26 Super Multi Agent gate proof.",
  projectId = "project-space",
  sessionId = "session-1",
} = {}) {
  const graph = buildSuperMultiAgentGateGraph({ projectId, sessionId });
  const run = {
    schema: "nonstop_run_state_v1",
    run_id: "nsr-phase-26",
    project_id: projectId,
    session_id: sessionId,
    user_id: "workspace-owner",
    status: "active",
    objective,
    iteration: 1,
    budget: {
      max_iterations: 3,
      iterations_used: 1,
      max_consecutive_failures: 2,
      max_no_progress_iterations: 2,
    },
    paused: false,
    pause_requested: false,
    stopped: false,
    stop_reason: null,
    last_action_truth: graph.action_truth,
    next_intent: {
      intent_id: "intent-phase26-next",
      kind: "recover",
      summary: "Recover expired leases or retry the blocked Super command.",
    },
    continuation_state: {
      source: "workspace",
      captured_turn_context: {
        taskation_mode: "super_multi_agent",
        continuation_mode: "nonstop",
      },
    },
    selected_model_token: "openai/gpt-5",
    agent_structure: "super_multi_agent",
    capability_selection: ["use_existing_tools", "create_tools"],
    continuation_mode: "nonstop",
    control_policy: "forge_chooses",
    memory_scope: "workspace",
    access_scope: "workspace",
    checkpoints: [
      {
        checkpoint_id: "cp-phase26-1",
        run_id: "nsr-phase-26",
        iteration: 1,
        summary: graph.synthesis.summary,
        action_truth: graph.action_truth,
      },
    ],
    started_at: isoNow(),
    updated_at: isoNow(),
  };
  state.nonstopRuns.set(run.run_id, run);
  return { run, graph };
}

function nonstopControlsFor(run) {
  if (run.status === "paused") {
    return [
      { action_id: "nonstop.resume", action_type: "resume", label: "Resume" },
      { action_id: "nonstop.stop", action_type: "stop", label: "Stop" },
      { action_id: "nonstop.recover", action_type: "recover", label: "Recover" },
    ];
  }
  return [
    { action_id: "nonstop.pause", action_type: "pause", label: "Pause" },
    { action_id: "nonstop.stop", action_type: "stop", label: "Stop" },
    { action_id: "nonstop.recover", action_type: "recover", label: "Recover" },
  ];
}

function nonstopRunResponse(run, graph = getOrCreateSuperRun("smar-phase-26-browser")) {
  return {
    run,
    controls: nonstopControlsFor(run),
    iterations: [
      {
        iteration: run.iteration,
        public_text: "Phase 26 Super Multi Agent gate graph ready.",
        response: "Phase 26 Super Multi Agent gate graph ready.",
        super_multi_agent_run_id: graph.run_id,
        super_multi_agent_run_graph: graph,
        action_truth: graph.action_truth,
        response_resources: graph.response_resources,
        public_steps: [],
      },
    ],
  };
}

function getOrCreateNonstopRun(runId) {
  const existing = state.nonstopRuns.get(runId);
  if (existing) {
    return existing;
  }
  return buildNonstopGateRun().run;
}

function sendSseEvent(res, payload) {
  res.write(`data: ${JSON.stringify(payload)}\n\n`);
}

const server = createServer(async (req, res) => {
  applyCors(req, res);

  if (req.method === "OPTIONS") {
    writeEmpty(res, 204);
    return;
  }

  const requestUrl = new URL(req.url ?? "/", `http://${req.headers.host ?? `127.0.0.1:${PORT}`}`);
  const { pathname, searchParams } = requestUrl;
  const opencodeProxyPrefix = "/api/runtime/opencode";
  const isOpencodeProxyRoute = pathname.startsWith(`${opencodeProxyPrefix}/`);
  const enginePathname = isOpencodeProxyRoute
    ? pathname.slice(opencodeProxyPrefix.length) || "/"
    : pathname;

  try {
    if (pathname === "/__mock/health" && req.method === "GET") {
      writeJson(res, 200, { ok: true });
      return;
    }

    if (pathname === "/__mock/reset" && req.method === "POST") {
      resetState();
      writeJson(res, 200, { ok: true });
      return;
    }

    if (pathname === "/__mock/state" && req.method === "GET") {
      writeJson(res, 200, buildDebugState());
      return;
    }

    if (pathname === "/__mock/session" && req.method === "POST") {
      const body = await readBody(req);
      const user = ensureUser(body.email, body);
      const session = buildSession(user, {
        provider: user.provider ?? "password",
        forceProtectedRefresh: false,
      });
      writeJson(res, 200, {
        access_token: session.accessToken,
        refresh_token: session.refreshToken,
        expires_at: session.expiresAt,
        user: buildAuthUser(user),
      });
      return;
    }

    if (pathname === "/api/auth/login" && req.method === "POST") {
      const body = await readBody(req);
      const user = state.users.get(String(body.email ?? "").trim().toLowerCase());
      if (!user || user.password !== String(body.password ?? "")) {
        writeJson(res, 401, { detail: "Invalid email or password." });
        return;
      }
      if (user.email === "otp@example.com") {
        const challenge = createChallenge("login", user.email);
        writeJson(res, 200, {
          access_token: "",
          refresh_token: "",
          token_type: "bearer",
          challenge_id: challenge.id,
          challenge_mode: "login",
          challenge_email: challenge.email,
          challenge_email_hint: maskEmail(challenge.email),
          email_otp_required: true,
          debug_email_code: challenge.code,
        });
        return;
      }
      const session = buildSession(user, {
        provider: "password",
        forceProtectedRefresh: user.email === "refresh@example.com",
      });
      setAuthCookies(res, session.accessToken, session.refreshToken);
      writeJson(res, 200, {
        access_token: session.accessToken,
        refresh_token: session.refreshToken,
        token_type: "bearer",
        expires_at: session.expiresAt,
        user: buildAuthUser(user),
      });
      return;
    }

    if (pathname === "/api/auth/signup" && req.method === "POST") {
      const body = await readBody(req);
      const challenge = createChallenge("signup", String(body.email ?? "").trim().toLowerCase());
      writeJson(res, 200, {
        access_token: "",
        refresh_token: "",
        token_type: "bearer",
        challenge_id: challenge.id,
        challenge_mode: "signup",
        challenge_email: challenge.email,
        challenge_email_hint: maskEmail(challenge.email),
        email_otp_required: true,
        debug_email_code: challenge.code,
      });
      return;
    }

    if (pathname === "/api/auth/signup/verify-email-code" && req.method === "POST") {
      const body = await readBody(req);
      const challenge = state.challenges.get(String(body.challenge_id ?? ""));
      if (!challenge || challenge.mode !== "signup" || challenge.code !== String(body.code ?? "").trim()) {
        writeJson(res, 400, { detail: "Invalid verification code." });
        return;
      }
      const user = ensureUser(body.email, {
        password: String(body.password ?? "Password123!"),
        name: String(body.name ?? body.username ?? "New user"),
        username:
          String(body.username ?? body.name ?? defaultUserNameFromEmail(body.email)).trim() ||
          defaultUserNameFromEmail(body.email),
        forge_name: "",
        roles: ["buyer"],
        is_admin: false,
        is_seller: false,
        provider: "password",
        updated_at: isoNow(),
      });
      state.challenges.delete(challenge.id);
      const session = buildSession(user, { provider: "password" });
      setAuthCookies(res, session.accessToken, session.refreshToken);
      writeJson(res, 200, {
        access_token: session.accessToken,
        refresh_token: session.refreshToken,
        token_type: "bearer",
        expires_at: session.expiresAt,
        user: buildAuthUser(user),
      });
      return;
    }

    if (pathname === "/api/auth/login/verify-email-code" && req.method === "POST") {
      const body = await readBody(req);
      const challenge = state.challenges.get(String(body.challenge_id ?? ""));
      if (!challenge || challenge.mode !== "login" || challenge.code !== String(body.code ?? "").trim()) {
        writeJson(res, 400, { detail: "Invalid verification code." });
        return;
      }
      const user = state.users.get(challenge.email);
      if (!user) {
        writeJson(res, 404, { detail: "User not found." });
        return;
      }
      const session = buildSession(user, { provider: "password" });
      setAuthCookies(res, session.accessToken, session.refreshToken);
      writeJson(res, 200, {
        access_token: session.accessToken,
        refresh_token: session.refreshToken,
        token_type: "bearer",
        expires_at: session.expiresAt,
        user: buildAuthUser(user),
      });
      return;
    }

    if (pathname === "/api/auth/email-code/resend" && req.method === "POST") {
      const body = await readBody(req);
      const challenge = state.challenges.get(String(body.challenge_id ?? ""));
      if (!challenge) {
        writeJson(res, 404, { detail: "Verification session not found." });
        return;
      }
      challenge.code = "246810";
      writeJson(res, 200, {
        access_token: "",
        refresh_token: "",
        token_type: "bearer",
        challenge_id: challenge.id,
        challenge_mode: challenge.mode,
        challenge_email: challenge.email,
        challenge_email_hint: maskEmail(challenge.email),
        email_otp_required: true,
        debug_email_code: challenge.code,
      });
      return;
    }

    if (pathname === "/api/auth/oauth/google" && req.method === "POST") {
      const user = state.users.get("oauth@example.com");
      const exchangeId = randomUUID();
      state.oauthExchanges.set(exchangeId, { email: user.email });
      writeJson(res, 200, {
        provider: "google",
        url: `${APP_URL}/auth/callback?access_token=oauth-access-${exchangeId}&refresh_token=oauth-refresh-${exchangeId}`,
      });
      return;
    }

    if (pathname === "/api/auth/oauth/session" && req.method === "POST") {
      const body = await readBody(req);
      const exchangeId = String(body.access_token ?? "").replace(/^oauth-access-/, "");
      const exchange = state.oauthExchanges.get(exchangeId);
      if (!exchange) {
        writeJson(res, 400, { detail: "Invalid OAuth exchange." });
        return;
      }
      const user = state.users.get(exchange.email);
      const session = buildSession(user, { provider: "google" });
      setAuthCookies(res, session.accessToken, session.refreshToken);
      state.oauthExchanges.delete(exchangeId);
      writeJson(res, 200, {
        access_token: session.accessToken,
        refresh_token: session.refreshToken,
        token_type: "bearer",
        expires_at: session.expiresAt,
        provider: "google",
        user: buildAuthUser(user),
      });
      return;
    }

    if (pathname === "/api/auth/me" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        user: buildAuthUser(auth.user),
        expires_at: Math.floor(Date.now() / 1000) + ONE_HOUR_SECONDS,
      });
      return;
    }

    if (pathname === "/api/auth/refresh" && req.method === "POST") {
      const refreshToken = getRefreshToken(req);
      const session = state.refreshTokens.get(refreshToken);
      if (!session) {
        clearAuthCookies(res);
        writeJson(res, 401, { detail: "Refresh token expired." });
        return;
      }
      const user = state.users.get(session.email);
      const nextSession = buildSession(user, { provider: session.provider });
      state.counters.auth_refresh += 1;
      setAuthCookies(res, nextSession.accessToken, nextSession.refreshToken);
      writeJson(res, 200, { expires_at: nextSession.expiresAt });
      return;
    }

    if (pathname === "/api/auth/logout" && req.method === "POST") {
      state.counters.auth_logout += 1;
      clearAuthCookies(res);
      writeJson(res, 200, { logged_out: true });
      return;
    }

    if (pathname === "/api/auth/forgot-password" && req.method === "POST") {
      const body = await readBody(req);
      const email = String(body.email ?? "").trim().toLowerCase();
      const user = state.users.get(email);
      const token = `reset-${randomUUID()}`;
      if (user) {
        state.passwordResetTokens.set(token, { email: user.email });
      }
      writeJson(res, 200, {
        sent: true,
        expires_in_seconds: ONE_HOUR_SECONDS,
        reset_token: user ? token : undefined,
      });
      return;
    }

    if (pathname === "/api/auth/reset-password" && req.method === "POST") {
      const body = await readBody(req);
      const token = String(body.token ?? "").trim();
      const payload = state.passwordResetTokens.get(token);
      if (!payload) {
        writeJson(res, 400, { detail: "Invalid reset token." });
        return;
      }
      const user = state.users.get(payload.email);
      user.password = String(body.password ?? "").trim();
      user.updated_at = isoNow();
      state.passwordResetTokens.delete(token);
      writeJson(res, 200, { updated: true });
      return;
    }

    if (pathname === "/api/account/profile" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, buildAccountProfile(auth.user));
      return;
    }

    if (pathname === "/api/account/profile" && req.method === "PATCH") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const body = await readBody(req);
      auth.user.username = String(body.username ?? auth.user.username).trim() || auth.user.username;
      auth.user.name = String(body.display_name ?? auth.user.name).trim() || auth.user.name;
      auth.user.updated_at = isoNow();
      writeJson(res, 200, buildAccountProfile(auth.user));
      return;
    }

    if (pathname === "/api/account/forge-name" && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const body = await readBody(req);
      auth.user.forge_name = String(body.forge_name ?? "").trim();
      auth.user.updated_at = isoNow();
      writeJson(res, 200, buildAccountProfile(auth.user));
      return;
    }

    if (pathname === "/api/account/sessions" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const sessions = [...state.refreshTokens.entries()]
        .filter(([, session]) => session.email === auth.user.email)
        .map(([id, session], index) => ({
          id,
          provider: session.provider,
          created_at: withOffset(-60 * (index + 1)),
          last_active_at: withOffset(-5 * (index + 1)),
          revoked: false,
        }));
      writeJson(res, 200, { count: sessions.length, sessions });
      return;
    }

    if (/^\/api\/account\/sessions\/[^/]+$/.test(pathname) && req.method === "DELETE") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const sessionId = pathname.split("/").pop();
      state.refreshTokens.delete(sessionId);
      writeJson(res, 200, { revoked: true, session_id: sessionId });
      return;
    }

    if (pathname === "/api/account/limits" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        plan: { id: auth.user.plan_tier },
        quota_policy: { active_projects: 5 },
        upload_policy: { max_file_size_bytes: 25 * 1024 * 1024 },
        abuse_state: { status: "clear" },
        spend_summary: { total_usd: 0 },
      });
      return;
    }

    if (pathname === "/api/billing/subscription" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, buildSubscriptionStatus(auth.user));
      return;
    }

    if (pathname === "/api/settings" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        plugin: {
          loop: {
            show_thinking: false,
            thinking_display: "collapsible",
            show_tool_details: true,
            show_governed_progress: true,
            show_followup_prompt: true,
            query_mode: "forge_choose",
            routing_headings: [],
          },
          tools: {
            execution_mode: "dynamic_both",
          },
        },
      });
      return;
    }

    if (pathname === "/api/settings" && req.method === "PATCH") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const body = await readBody(req);
      writeJson(res, 200, body.settings ?? {});
      return;
    }

    if (pathname === "/api/settings/schema" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { schema: [] });
      return;
    }

    if (pathname === "/api/runtime/brain" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        schema: "brain.status",
        schema_version: "1",
        brain_id: "brain-mock",
        label: "Forge",
        mode: "workspace",
        connection_state: "connected",
        health_ok: true,
        health_details: {},
        fallback_target: null,
        delegation_active: false,
      });
      return;
    }

    if (pathname === "/api/runtime/opencode/scope" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { directory: "C:\\mock-workspace" });
      return;
    }

    if (pathname === "/api/runtime/opencode/health" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { ok: true });
      return;
    }

    if (
      (pathname === "/api/runtime/opencode/provider" || pathname === "/api/agent/models")
      && req.method === "GET"
    ) {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      // `/api/agent/models` is the catalog the chat reads (via the agent); same shape plus the agent fields.
      const agentFields = pathname === "/api/agent/models"
        ? { agent_reachable: true, source: "agent", agent_url: "http://127.0.0.1:7201" }
        : {};
      writeJson(res, 200, {
        ...agentFields,
        all: [
          {
            id: "openai",
            name: "OpenAI",
            env: [],
            source: "api",
            models: {
              "gpt-5": {
                id: "gpt-5",
                providerID: "openai",
                name: "GPT-5",
              },
            },
          },
        ],
        default: { openai: "gpt-5" },
        connected: ["openai"],
      });
      return;
    }

    if (pathname === "/api/runtime/opencode/provider/auth" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { openai: [{ type: "api", label: "API key" }] });
      return;
    }

    if (pathname === "/api/agent/budget" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        budget_total_usd: 100,
        budget_remaining_usd: 99.5,
        budget_spent_usd: 0.5,
        tokens_used: 128,
        compute_seconds: 3,
        gpu_minutes: 0,
        approved_actions: 1,
        blocked_actions: 0,
      });
      return;
    }

    if (pathname === "/api/agent/memory" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { count: 0, records: [] });
      return;
    }

    if (pathname === "/api/runtime/files" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const projectId = searchParams.get("project_id");
      const rows = projectId
        ? state.runtimeFiles.filter((file) => file.project_id === projectId)
        : state.runtimeFiles;
      writeJson(res, 200, { count: rows.length, files: rows });
      return;
    }

    const filePreviewMatch = pathname.match(/^\/api\/runtime\/files\/([^/]+)\/preview$/);
    if (filePreviewMatch && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const file = state.runtimeFiles.find((row) => row.file_id === decodeURIComponent(filePreviewMatch[1]));
      if (!file) {
        writeJson(res, 404, { detail: "File not found." });
        return;
      }
      writeJson(res, 200, {
        schema: "runtime_file_preview_v1",
        file,
        preview_kind: file.location.endsWith(".py") ? "code" : "text",
        media_type: file.media_type,
        editable: true,
        text_excerpt: file.preview,
        image_url: null,
        pdf_page_count: null,
        size_bytes: file.size_bytes,
        warnings: [],
      });
      return;
    }

    const fileContentMatch = pathname.match(/^\/api\/runtime\/files\/([^/]+)\/content$/);
    if (fileContentMatch && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const file = state.runtimeFiles.find((row) => row.file_id === decodeURIComponent(fileContentMatch[1]));
      if (!file) {
        writeJson(res, 404, { detail: "File not found." });
        return;
      }
      writeJson(res, 200, {
        schema: "runtime_file_content_v1",
        file,
        content: file.preview,
        encoding: "utf-8",
        editable: true,
        truncated: false,
        size_bytes: file.size_bytes,
        line_count: file.preview.split("\n").length,
        error: null,
      });
      return;
    }

    // Run panel: saved terminal commands (the "runs" registry that replaced runnable files). One seeded run.
    if (pathname === "/api/runtime/runs" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const projectId = searchParams.get("project_id") || "project-space";
      const runs = [
        {
          schema: "forge_run_v1",
          run_id: "run-e2e-hello",
          project_id: projectId,
          name: "Hello run",
          command: "python src/main.py",
          launch_type: "terminal",
          setup: "",
          on_setup: "auto",
          created_at: isoNow(),
          updated_at: isoNow(),
          last_execution: null,
        },
      ];
      writeJson(res, 200, { schema: "forge_runs_v1", project_id: projectId, count: runs.length, runs });
      return;
    }

    if (pathname === "/api/runtime/runnable-files" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const projectId = searchParams.get("project_id") || "project-space";
      const rows = state.runtimeFiles
        .filter((file) => file.project_id === projectId && file.location.endsWith(".py"))
        .map((file) => ({
          schema: "runtime_runnable_file_v1",
          runnable_file_id: `run-${file.file_id}`,
          file_id: file.file_id,
          project_id: projectId,
          title: file.title,
          location: file.location,
          extension: ".py",
          runner: "python",
          media_type: file.media_type,
          size_bytes: file.size_bytes,
          updated_at: file.updated_at,
          source_editable: true,
          run_requires_confirmation: false,
        }));
      writeJson(res, 200, {
        schema: "runtime_runnable_files_v1",
        project_id: projectId,
        count: rows.length,
        runnable_files: rows,
      });
      return;
    }

    const runnableRunMatch = pathname.match(/^\/api\/runtime\/runnable-files\/([^/]+)\/run$/);
    if (runnableRunMatch && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const runnableFileId = decodeURIComponent(runnableRunMatch[1]);
      const fileId = runnableFileId.replace(/^run-/, "");
      const file = state.runtimeFiles.find((row) => row.file_id === fileId);
      if (!file) {
        writeJson(res, 404, { detail: "Runnable file not found." });
        return;
      }
      writeJson(res, 200, {
        schema: "runtime_runnable_file_run_v1",
        project_id: file.project_id,
        runnable_file_id: runnableFileId,
        file_id: file.file_id,
        status: "completed",
        exit_code: 0,
        stdout: "hello from Forge",
        stderr: "",
        started_at: isoNow(),
        completed_at: isoNow(),
        action_log_id: "action-run-main",
        irb: null,
        error: null,
      });
      return;
    }

    if (pathname === "/api/runtime/work-items" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      state.projectSensitiveRequests.workItems.push({
        project_id: searchParams.get("project_id"),
        path: `${pathname}${requestUrl.search}`,
      });
      writeJson(res, 200, { count: 0, work_items: [] });
      return;
    }

    if (pathname === "/api/tools" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      state.projectSensitiveRequests.tools.push({
        project_id: searchParams.get("project_id"),
        path: `${pathname}${requestUrl.search}`,
      });
      writeJson(res, 200, { tools: [] });
      return;
    }

    if (pathname === "/api/packages" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { plugins: installedPlugins });
      return;
    }

    if (pathname === "/api/packages/marketplace" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const page = Number(searchParams.get("page") ?? "1");
      const perPage = Number(searchParams.get("per_page") ?? "20");
      const start = Math.max(0, (page - 1) * perPage);
      const items = marketplacePlugins.slice(start, start + perPage);
      writeJson(res, 200, {
        page,
        per_page: perPage,
        total: marketplacePlugins.length,
        items,
      });
      return;
    }

    if (pathname === "/api/nonstop/runs" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const projectId = searchParams.get("project_id");
      const sessionId = searchParams.get("session_id");
      const runs = [...state.nonstopRuns.values()].filter((run) => {
        if (projectId && run.project_id !== projectId) return false;
        if (sessionId && run.session_id !== sessionId) return false;
        return true;
      });
      writeJson(res, 200, { count: runs.length, runs });
      return;
    }

    if (pathname === "/api/nonstop/runs" && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const body = await readBody(req);
      const result = buildNonstopGateRun({
        objective: String(body.objective ?? "Phase 26 Super Multi Agent gate proof."),
        projectId: String(body.project_id ?? "project-space"),
        sessionId: String(body.session_id ?? "session-1"),
      });
      writeJson(res, 200, nonstopRunResponse(result.run, result.graph));
      return;
    }

    const nonstopRunMatch = pathname.match(/^\/api\/nonstop\/runs\/([^/]+)$/);
    if (nonstopRunMatch && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const run = getOrCreateNonstopRun(decodeURIComponent(nonstopRunMatch[1]));
      writeJson(res, 200, nonstopRunResponse(run));
      return;
    }

    const nonstopControlMatch = pathname.match(/^\/api\/nonstop\/runs\/([^/]+)\/(pause|resume|stop|retry|recover|iterations)$/);
    if (nonstopControlMatch && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const runId = decodeURIComponent(nonstopControlMatch[1]);
      const action = nonstopControlMatch[2];
      const run = getOrCreateNonstopRun(runId);
      if (action === "pause") {
        run.status = "paused";
        run.paused = true;
        run.pause_requested = true;
        run.paused_at = isoNow();
        run.stop_reason = "user_paused";
      } else if (action === "resume" || action === "recover" || action === "retry" || action === "iterations") {
        run.status = "active";
        run.paused = false;
        run.pause_requested = false;
      } else if (action === "stop") {
        run.status = "stopped";
        run.stopped = true;
        run.stopped_at = isoNow();
        run.stop_reason = "user_stopped";
      }
      run.updated_at = isoNow();
      state.nonstopRuns.set(run.run_id, run);
      writeJson(res, 200, nonstopRunResponse(run));
      return;
    }

    const superRunMatch = pathname.match(/^\/api\/super-multi-agent\/runs\/([^/]+)$/);
    if (superRunMatch && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const runId = decodeURIComponent(superRunMatch[1]);
      writeJson(res, 200, superRunResponse(getOrCreateSuperRun(runId)));
      return;
    }

    const superRunControlMatch = pathname.match(/^\/api\/super-multi-agent\/runs\/([^/]+)\/(pause|stop|recover)$/);
    if (superRunControlMatch && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const runId = decodeURIComponent(superRunControlMatch[1]);
      const action = superRunControlMatch[2];
      const graph = getOrCreateSuperRun(runId);
      if (action === "pause") {
        graph.status = "blocked";
      } else if (action === "stop") {
        graph.status = "policy_stopped";
      } else {
        graph.status = "blocked";
      }
      graph.updated_at = isoNow();
      state.superRuns.set(runId, graph);
      writeJson(res, 200, superRunResponse(graph));
      return;
    }

    const superRetryMatch = pathname.match(/^\/api\/super-multi-agent\/runs\/([^/]+)\/commands\/([^/]+)\/retry$/);
    if (superRetryMatch && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const runId = decodeURIComponent(superRetryMatch[1]);
      const commandId = decodeURIComponent(superRetryMatch[2]);
      const graph = getOrCreateSuperRun(runId);
      const command = graph.command_ledger.find((row) => row.command_id === commandId) ?? null;
      writeJson(res, 200, superRunResponse(graph, {
        retry_candidate: command,
        safe_to_replay: Boolean(command && ["blocked", "failed", "expired"].includes(command.status)),
      }));
      return;
    }

    if (pathname === "/api/projects" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { projects: state.projects });
      return;
    }

    if (/^\/api\/projects\/[^/]+\/load$/.test(pathname) && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const projectId = pathname.split("/")[3];
      const project = state.projects.find((item) => item.id === projectId);
      if (!project) {
        writeJson(res, 404, { detail: "Project not found." });
        return;
      }
      state.counters.project_load += 1;
      state.projectLoads.push({ project_id: project.id, loaded_at: isoNow() });
      writeJson(res, 200, { project });
      return;
    }

    if (/^\/api\/projects\/[^/]+\/save$/.test(pathname) && req.method === "POST") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      const projectId = pathname.split("/")[3];
      const project = state.projects.find((item) => item.id === projectId);
      writeJson(res, 200, { project });
      return;
    }

    if (pathname === "/api/seller/analytics" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        active_listings_count: 4,
        pending_reviews_count: 1,
        listing_count: 4,
      });
      return;
    }

    if (pathname === "/api/seller/finance-summary" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        total_sales_cents: 540000,
        total_earnings_cents: 421500,
        available_payout_cents: 128000,
      });
      return;
    }

    if (pathname === "/api/seller/notifications" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        items: [
          { id: "notif-1", title: "Payout scheduled", message: "Your next payout is queued." },
          { id: "notif-2", title: "Review complete", message: "One submission is ready to publish." },
        ],
      });
      return;
    }

    if (pathname === "/api/seller/profile" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        seller_profile: {
          display_name: auth.user.name,
          bio: "Mock seller profile",
          website: "https://example.com",
        },
      });
      return;
    }

    if (pathname === "/api/seller/onboarding" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { onboarding_status: "ready" });
      return;
    }

    if (pathname === "/api/seller/tax-readiness" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { ready: true });
      return;
    }

    if (pathname === "/api/admin/platform-health" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, {
        pending_submissions_count: 3,
        fraud_alert_count: 1,
        payout_failures_count: 0,
        pending_refunds_count: 2,
        open_disputes_count: 1,
        review_abuse_reports_count: 0,
      });
      return;
    }

    if (pathname === "/global/health" && req.method === "GET") {
      writeJson(res, 200, { ok: true });
      return;
    }

    if (isOpencodeProxyRoute) {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
    }

    if (enginePathname === "/config/providers" && req.method === "GET") {
      writeJson(res, 200, {
        providers: [
          {
            id: "openai",
            name: "OpenAI",
            models: {
              "gpt-5": {
                id: "gpt-5",
                providerID: "openai",
                name: "GPT-5",
                variants: {
                  medium: {},
                  high: {},
                },
              },
            },
          },
        ],
        default: { chat: "openai/gpt-5" },
      });
      return;
    }

    if (enginePathname === "/experimental/tool/ids" && req.method === "GET") {
      writeJson(res, 200, ["read_file", "run_terminal"]);
      return;
    }

    if (enginePathname === "/agent" && req.method === "GET") {
      writeJson(res, 200, [
        { id: "build", name: "build" },
        { id: "plan", name: "plan" },
      ]);
      return;
    }

    if (enginePathname === "/command" && req.method === "GET") {
      writeJson(res, 200, ["thinking", "toggle-thinking"]);
      return;
    }

    if (enginePathname === "/find/file" && req.method === "GET") {
      writeJson(res, 200, ["src/main.py"]);
      return;
    }

    if (enginePathname === "/session" && req.method === "GET") {
      writeJson(res, 200, state.opencodeSessions);
      return;
    }

    if (enginePathname === "/session" && req.method === "POST") {
      const body = await readBody(req);
      const session = buildOpencodeSession(String(body.title ?? "").trim());
      state.opencodeSessions.push(session);
      state.counters.opencode_session_create += 1;
      writeJson(res, 200, session);
      return;
    }

    if (/^\/session\/[^/]+$/.test(enginePathname) && req.method === "GET") {
      const sessionId = enginePathname.split("/")[2];
      const session = state.opencodeSessions.find((item) => item.id === sessionId);
      if (!session) {
        writeJson(res, 404, { message: "Session not found." });
        return;
      }
      writeJson(res, 200, session);
      return;
    }

    if (/^\/session\/[^/]+$/.test(enginePathname) && req.method === "PATCH") {
      const sessionId = enginePathname.split("/")[2];
      const session = state.opencodeSessions.find((item) => item.id === sessionId);
      if (!session) {
        writeJson(res, 404, { message: "Session not found." });
        return;
      }
      const body = await readBody(req);
      session.title = String(body.title ?? session.title).trim() || session.title;
      session.updatedAt = isoNow();
      writeJson(res, 200, session);
      return;
    }

    if (/^\/session\/[^/]+$/.test(enginePathname) && req.method === "DELETE") {
      const sessionId = enginePathname.split("/")[2];
      state.opencodeSessions = state.opencodeSessions.filter((item) => item.id !== sessionId);
      writeJson(res, 200, true);
      return;
    }

    if (/^\/session\/[^/]+\/message$/.test(enginePathname) && req.method === "GET") {
      writeJson(res, 200, []);
      return;
    }

    if (
      (/^\/session\/[^/]+\/prompt_async$/.test(enginePathname) ||
        /^\/session\/[^/]+\/command$/.test(enginePathname) ||
        /^\/session\/[^/]+\/shell$/.test(enginePathname) ||
        /^\/session\/[^/]+\/revert$/.test(enginePathname) ||
        /^\/session\/[^/]+\/unrevert$/.test(enginePathname) ||
        /^\/session\/[^/]+\/abort$/.test(enginePathname) ||
        /^\/session\/[^/]+\/permission\/[^/]+$/.test(enginePathname)) &&
      req.method === "POST"
    ) {
      writeJson(res, 200, true);
      return;
    }

    if (enginePathname === "/event" && req.method === "GET") {
      state.counters.opencode_event_subscribe += 1;
      res.writeHead(200, {
        "content-type": "text/event-stream",
        "cache-control": "no-cache, no-transform",
        connection: "keep-alive",
      });
      sendSseEvent(res, { type: "server.connected", properties: {} });
      const keepAlive = setInterval(() => {
        res.write(": keep-alive\n\n");
      }, 15_000);
      const client = { res, keepAlive };
      state.sseClients.add(client);
      req.on("close", () => {
        clearInterval(keepAlive);
        state.sseClients.delete(client);
      });
      return;
    }

    writeJson(res, 404, { detail: `Unhandled mock route: ${req.method} ${pathname}` });
  } catch (error) {
    writeJson(res, 500, {
      detail: error instanceof Error ? error.message : "Unexpected mock server error.",
    });
  }
});

const wss = new WebSocketServer({ noServer: true });
const pendingAgentReplies = new Map();

wss.on("connection", (socket, request) => {
  state.counters.agent_ws_connect += 1;
  state.agentSockets.add(socket);

  const url = new URL(request.url ?? "/", `http://${request.headers.host ?? `127.0.0.1:${PORT}`}`);
  if (url.searchParams.get("protocol") !== API_PROTOCOL_VERSION) {
    socket.close(4400, "Protocol mismatch");
    state.agentSockets.delete(socket);
    return;
  }

  socket.on("message", (raw) => {
    try {
      const payload = JSON.parse(String(raw));
      if (String(payload.type ?? "").trim().toLowerCase() === "ping") {
        socket.send(JSON.stringify({ type: "pong", timestamp: Date.now() }));
        return;
      }
      if (String(payload.type ?? "").trim().toLowerCase() === "cancel") {
        const requestId = String(payload.request_id ?? "");
        state.agentCancels.push({ request_id: requestId, received_at: isoNow() });
        const pending = pendingAgentReplies.get(requestId);
        if (pending) {
          pending.forEach((timer) => clearTimeout(timer));
          pendingAgentReplies.delete(requestId);
        }
        return;
      }
      if (String(payload.type ?? "").trim().toLowerCase() === "query") {
        const requestId = String(payload.request_id ?? "");
        const context = payload.context && typeof payload.context === "object" ? payload.context : {};
        state.agentQueries.push({
          text: String(payload.text ?? ""),
          request_id: requestId,
          project_id: payload.project_id ?? null,
          session_id: payload.session_id ?? null,
          memory_scope: context.memory_scope ?? null,
          access_scope: context.access_scope ?? null,
          taskation_mode: context.taskation_mode ?? null,
          continuation_mode: context.continuation_mode ?? null,
          received_at: isoNow(),
        });
        // "[chat]" prompts play a plain chat turn the way the real backend does: status lines while
        // the agent works, then one response. "[slow]" holds the response for 60 s so a test can Stop it.
        const chatTurn = /^\[(chat|slow)\]/i.exec(String(payload.text ?? "").trim());
        if (chatTurn) {
          const slow = chatTurn[1].toLowerCase() === "slow";
          const timers = [];
          const later = (ms, message) => {
            timers.push(setTimeout(() => {
              if (socket.readyState === 1) socket.send(JSON.stringify({ request_id: requestId, ...message }));
            }, ms));
          };
          later(20, { type: "status", text: "Reading the project..." });
          later(400, { type: "status", text: "Writing the reply..." });
          const reply = `Mock reply to: ${String(payload.text ?? "").replace(/^\[(chat|slow)\]\s*/i, "")}`;
          later(slow ? 60_000 : 900, {
            type: "response",
            output: { public_text: reply, response: reply, public_steps: [] },
          });
          pendingAgentReplies.set(requestId, timers);
          return;
        }
        const graph = buildSuperMultiAgentGateGraph({
          projectId: String(payload.project_id ?? "project-space"),
          sessionId: String(payload.session_id ?? "session-1"),
        });
        socket.send(JSON.stringify({
          type: "status",
          request_id: requestId,
          text: "Running Super Multi Agent command governance...",
        }));
        setTimeout(() => {
          if (socket.readyState !== 1) {
            return;
          }
          socket.send(JSON.stringify({
            type: "response",
            request_id: requestId,
            output: {
              public_text: "Phase 26 Super Multi Agent gate graph ready.",
              response: "Phase 26 Super Multi Agent gate graph ready.",
              super_multi_agent_run_id: graph.run_id,
              super_multi_agent_run_graph: graph,
              action_truth: graph.action_truth,
              response_resources: graph.response_resources,
              public_steps: [],
            },
          }));
        }, 25);
      }
    } catch {
      socket.send(JSON.stringify({ type: "error", message: "Invalid agent payload." }));
    }
  });

  socket.on("close", () => {
    state.agentSockets.delete(socket);
  });
});

server.on("upgrade", (req, socket, head) => {
  const requestUrl = new URL(req.url ?? "/", `http://${req.headers.host ?? `127.0.0.1:${PORT}`}`);
  if (requestUrl.pathname !== "/ws/agent") {
    socket.destroy();
    return;
  }
  wss.handleUpgrade(req, socket, head, (client) => {
    wss.emit("connection", client, req);
  });
});

server.listen(PORT, "127.0.0.1", () => {
  process.stdout.write(`[mock-server] listening on http://127.0.0.1:${PORT}\n`);
});

function shutdown() {
  closeRealtimeConnections();
  wss.close();
  server.close(() => process.exit(0));
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
