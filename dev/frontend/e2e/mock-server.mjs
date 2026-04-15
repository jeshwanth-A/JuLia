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
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Julia-Dev-Bypass");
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
    opencodeSessions: [],
    projectLoads: [],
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
      writeJson(res, 200, { count: 0, files: [] });
      return;
    }

    if (pathname === "/api/runtime/work-items" && req.method === "GET") {
      const auth = requireAuth(req, res, pathname);
      if (!auth) return;
      writeJson(res, 200, { count: 0, work_items: [] });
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

    if (pathname === "/config/providers" && req.method === "GET") {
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

    if (pathname === "/experimental/tool/ids" && req.method === "GET") {
      writeJson(res, 200, ["read_file", "run_terminal"]);
      return;
    }

    if (pathname === "/agent" && req.method === "GET") {
      writeJson(res, 200, [
        { id: "build", name: "build" },
        { id: "plan", name: "plan" },
      ]);
      return;
    }

    if (pathname === "/session" && req.method === "GET") {
      writeJson(res, 200, state.opencodeSessions);
      return;
    }

    if (pathname === "/session" && req.method === "POST") {
      const body = await readBody(req);
      const session = buildOpencodeSession(String(body.title ?? "").trim());
      state.opencodeSessions.push(session);
      state.counters.opencode_session_create += 1;
      writeJson(res, 200, session);
      return;
    }

    if (/^\/session\/[^/]+$/.test(pathname) && req.method === "GET") {
      const sessionId = pathname.split("/")[2];
      const session = state.opencodeSessions.find((item) => item.id === sessionId);
      if (!session) {
        writeJson(res, 404, { message: "Session not found." });
        return;
      }
      writeJson(res, 200, session);
      return;
    }

    if (/^\/session\/[^/]+$/.test(pathname) && req.method === "PATCH") {
      const sessionId = pathname.split("/")[2];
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

    if (/^\/session\/[^/]+$/.test(pathname) && req.method === "DELETE") {
      const sessionId = pathname.split("/")[2];
      state.opencodeSessions = state.opencodeSessions.filter((item) => item.id !== sessionId);
      writeJson(res, 200, true);
      return;
    }

    if (/^\/session\/[^/]+\/message$/.test(pathname) && req.method === "GET") {
      writeJson(res, 200, []);
      return;
    }

    if (
      (/^\/session\/[^/]+\/prompt_async$/.test(pathname) ||
        /^\/session\/[^/]+\/command$/.test(pathname) ||
        /^\/session\/[^/]+\/shell$/.test(pathname) ||
        /^\/session\/[^/]+\/revert$/.test(pathname) ||
        /^\/session\/[^/]+\/unrevert$/.test(pathname) ||
        /^\/session\/[^/]+\/abort$/.test(pathname) ||
        /^\/session\/[^/]+\/permission\/[^/]+$/.test(pathname)) &&
      req.method === "POST"
    ) {
      writeJson(res, 200, true);
      return;
    }

    if (pathname === "/event" && req.method === "GET") {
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
