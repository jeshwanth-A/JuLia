#!/usr/bin/env node
/**
 * Forge Remote — thin phone chat bridge into the running JuLia Forge backend.
 * Locks chat to the JuLia project. Auth: private access key (header / query / hash).
 */
import http from "node:http";
import https from "node:https";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { randomBytes } from "node:crypto";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.FORGE_REMOTE_PORT || 8790);
const FORGE_BASE = (process.env.FORGE_API_BASE || "http://127.0.0.1:8000").replace(/\/$/, "");
const DEV_BYPASS = process.env.FORGE_DEV_BYPASS || "developer";
const ACCESS_KEY =
  process.env.FORGE_REMOTE_ACCESS_KEY ||
  randomBytes(18).toString("base64url");
const JULIA_PROJECT_ID =
  process.env.FORGE_REMOTE_PROJECT_ID || "63d60f63-a1e1-4998-bb0e-324ab8a921a1";
const JULIA_PROJECT_NAME = process.env.FORGE_REMOTE_PROJECT_NAME || "JuLia";
const BIND = process.env.FORGE_REMOTE_BIND || "0.0.0.0";
const INDEX_HTML = path.join(__dirname, "index.html");

function json(res, status, body) {
  const raw = JSON.stringify(body);
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  });
  res.end(raw);
}

function readBody(req, limit = 25 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on("data", (chunk) => {
      size += chunk.length;
      if (size > limit) {
        reject(new Error("Body too large"));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

function extractAccessKey(req, url) {
  const header =
    req.headers["x-forge-remote-key"] ||
    req.headers["x-access-key"] ||
    "";
  if (header) return String(header).trim();
  const auth = String(req.headers.authorization || "");
  if (auth.toLowerCase().startsWith("bearer ")) {
    return auth.slice(7).trim();
  }
  const q = url.searchParams.get("access") || url.searchParams.get("key");
  return q ? String(q).trim() : "";
}

function requireAccess(req, url, res) {
  const key = extractAccessKey(req, url);
  if (!key || key !== ACCESS_KEY) {
    json(res, 401, { error: "Unauthorized. Open the private link with the access key." });
    return false;
  }
  return true;
}

const httpAgent = new http.Agent({ keepAlive: true, maxSockets: 16 });
const httpsAgent = new https.Agent({ keepAlive: true, maxSockets: 16 });

function forgeFetch(pathname, { method = "GET", body, headers = {} } = {}, attempt = 0) {
  const target = new URL(pathname, FORGE_BASE + "/");
  const payload = body == null ? null : Buffer.from(JSON.stringify(body), "utf8");
  const isHttps = target.protocol === "https:";
  const lib = isHttps ? https : http;
  const opts = {
    method,
    hostname: target.hostname,
    port: target.port || (isHttps ? 443 : 80),
    path: target.pathname + target.search,
    agent: isHttps ? httpsAgent : httpAgent,
    headers: {
      "X-Julia-Dev-Bypass": DEV_BYPASS,
      Accept: "application/json",
      Connection: "keep-alive",
      ...(payload
        ? {
            "Content-Type": "application/json",
            "Content-Length": String(payload.length),
          }
        : {}),
      ...headers,
    },
  };
  return new Promise((resolve, reject) => {
    const req = lib.request(opts, (res) => {
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => {
        const buf = Buffer.concat(chunks);
        const text = buf.toString("utf8");
        let data = null;
        try {
          data = text ? JSON.parse(text) : null;
        } catch {
          data = { raw: text };
        }
        resolve({ status: res.statusCode || 500, data, text });
      });
    });
    req.on("error", (err) => {
      const msg = String(err?.message || err);
      // Retry once on connection resets (Forge sometimes restarts mid-query)
      if (attempt < 1 && /ECONNRESET|ECONNREFUSED|socket hang up/i.test(msg)) {
        setTimeout(() => {
          forgeFetch(pathname, { method, body, headers }, attempt + 1).then(resolve, reject);
        }, 600);
        return;
      }
      reject(new Error(`Forge unreachable (${msg}). Is backend on :8000 running?`));
    });
    // Long agent turns need a long timeout (phone "failed to fetch" often = mid-request death)
    req.setTimeout(600000, () => {
      req.destroy(new Error("Forge request timed out after 10 minutes"));
    });
    if (payload) req.write(payload);
    req.end();
  });
}

function flattenModels(providerPayload) {
  const models = [];
  const all = Array.isArray(providerPayload?.all) ? providerPayload.all : [];
  for (const provider of all) {
    const providerId = String(provider?.id || "unknown");
    const map = provider?.models && typeof provider.models === "object" ? provider.models : {};
    for (const [modelId, meta] of Object.entries(map)) {
      const m = meta && typeof meta === "object" ? meta : {};
      const id = String(m.id || modelId);
      const name = String(m.name || id);
      const reasoning = Boolean(m?.capabilities?.reasoning);
      const variants = m.variants && typeof m.variants === "object" ? m.variants : {};
      const efforts = Object.keys(variants).filter(Boolean);
      models.push({
        id,
        name,
        provider: providerId,
        token: id.includes("/") ? id : `${providerId}/${id}`,
        reasoning,
        thinkingOptions: efforts.length
          ? efforts
          : reasoning
            ? ["low", "medium", "high"]
            : ["default"],
      });
    }
  }
  return models;
}

async function loadCliproxyModels() {
  const base = process.env.CLIPROXY_BASE || "http://127.0.0.1:8317";
  try {
    const res = await forgeFetchLikeAbsolute(`${base}/v1/models`);
    const rows = Array.isArray(res?.data) ? res.data : [];
    const models = [];
    for (const row of rows) {
      const id = String(row?.id || "").trim();
      if (!id) continue;
      if (/imagine|image|video/i.test(id)) continue;
      const reasoning = /grok|thinking|reason/i.test(id) && !/non-reasoning/i.test(id);
      let thinkingOptions = ["off"];
      if (/non-reasoning/i.test(id)) {
        thinkingOptions = ["off"];
      } else if (/multi-agent/i.test(id)) {
        thinkingOptions = ["low", "medium", "high", "xhigh"];
      } else if (/grok-3-mini/i.test(id)) {
        thinkingOptions = ["low", "high"];
      } else if (reasoning || /grok-4|gpt-5|claude|gemini|codex/i.test(id)) {
        // grok-4.5 / 4.3 / etc: low|medium|high only — no xhigh
        thinkingOptions = ["low", "medium", "high"];
      }
      // Display suffix "p" = CLIProxy path (e.g. grok-4.5p). Token scopes provider so Forge uses proxy.
      const display = /p$/i.test(id) ? id : `${id}p`;
      models.push({
        id,
        name: display,
        provider: "cliproxyapi",
        token: `cliproxyapi/${id}`,
        reasoning,
        thinkingOptions,
      });
    }
    return models;
  } catch {
    return [];
  }
}

function forgeFetchLikeAbsolute(urlStr) {
  const target = new URL(urlStr);
  const lib = target.protocol === "https:" ? https : http;
  return new Promise((resolve, reject) => {
    const req = lib.request(
      {
        method: "GET",
        hostname: target.hostname,
        port: target.port || (target.protocol === "https:" ? 443 : 80),
        path: target.pathname + target.search,
        headers: { Accept: "application/json" },
      },
      (res) => {
        const chunks = [];
        res.on("data", (c) => chunks.push(c));
        res.on("end", () => {
          const text = Buffer.concat(chunks).toString("utf8");
          try {
            resolve(JSON.parse(text));
          } catch {
            resolve({ raw: text });
          }
        });
      },
    );
    req.on("error", reject);
    req.setTimeout(8000, () => req.destroy(new Error("timeout")));
    req.end();
  });
}

function isUsefulPhoneModel(m) {
  const id = String(m.id || m.token || "").toLowerCase();
  if (!id) return false;
  // Skip noise from huge engine catalogs
  if (/embedding|tts|whisper|moderation|rerank|image|video|imagine|transcri|speaker|detect/i.test(id)) {
    return false;
  }
  return true;
}

function rankModel(m) {
  const id = String(m.id || m.token || "").toLowerCase();
  let score = 0;
  if (m.provider === "cliproxyapi") score += 100;
  if (/grok-4\.5|grok-4\.3|gpt-5|claude|gemini-2|gemini-3/.test(id)) score += 50;
  if (/grok/.test(id)) score += 20;
  if (m.reasoning) score += 5;
  return score;
}

async function collectModels() {
  const out = [];
  const seen = new Set();

  // Prefer live CLIProxy models first (what your machine actually serves)
  for (const m of await loadCliproxyModels()) {
    if (!isUsefulPhoneModel(m)) continue;
    if (seen.has(m.token) || seen.has(m.id)) continue;
    seen.add(m.token);
    seen.add(m.id);
    out.push(m);
  }

  // Optionally add a small slice of OpenCode catalog favorites
  try {
    const providerRes = await forgeFetch("/api/runtime/opencode/provider");
    if (providerRes.status < 400 && providerRes.data) {
      const extras = flattenModels(providerRes.data)
        .filter(isUsefulPhoneModel)
        .sort((a, b) => rankModel(b) - rankModel(a))
        .slice(0, 40);
      for (const m of extras) {
        if (seen.has(m.token) || seen.has(m.id)) continue;
        seen.add(m.token);
        seen.add(m.id);
        out.push(m);
      }
    }
  } catch {
    /* ignore */
  }

  if (!out.length) {
    out.push({
      id: "grok-4.5",
      name: "grok-4.5p",
      provider: "cliproxyapi",
      token: "cliproxyapi/grok-4.5",
      reasoning: true,
      thinkingOptions: ["low", "medium", "high"],
    });
  }

  out.sort((a, b) => rankModel(b) - rankModel(a) || a.name.localeCompare(b.name));
  // Hard cap so phone browsers don't choke
  return out.slice(0, 80);
}

async function resolveJuliaProjectId() {
  if (JULIA_PROJECT_ID) return JULIA_PROJECT_ID;
  const res = await forgeFetch("/api/projects");
  const projects = Array.isArray(res.data?.projects) ? res.data.projects : [];
  const hit =
    projects.find((p) => String(p.name || "").toLowerCase() === "julia" && p.locked) ||
    projects.find((p) => String(p.name || "").toLowerCase() === "julia") ||
    projects[0];
  return hit?.id || null;
}

function publicTextFromResult(result) {
  if (!result || typeof result !== "object") return String(result || "");
  const candidates = [
    result.public_text,
    result.response,
    result.text,
    result.message,
    result.output,
  ];
  for (const c of candidates) {
    if (typeof c === "string" && c.trim()) return c;
  }
  if (typeof result.error === "string") return result.error;
  if (result.detail) return String(result.detail);
  try {
    return JSON.stringify(result, null, 2);
  } catch {
    return "No response text.";
  }
}

function thinkingFromResult(result) {
  if (!result || typeof result !== "object") return [];
  const steps = Array.isArray(result.steps) ? result.steps : [];
  const lines = [];
  for (const step of steps.slice(0, 24)) {
    if (!step || typeof step !== "object") continue;
    const kind = String(step.type || step.kind || step.role || "step");
    const text =
      step.public_text ||
      step.summary ||
      step.thought ||
      step.content ||
      step.tool ||
      step.name ||
      "";
    const t = String(text).trim();
    if (t) lines.push(`${kind}: ${t.slice(0, 400)}`);
  }
  return lines;
}

async function patchForgeSettings(settings) {
  return forgeFetch("/api/settings", {
    method: "PATCH",
    body: { settings },
  });
}

/**
 * Live chat needs CLIProxy (local :8317). Forge often only has openai/nvidia
 * active with empty keys → "Live provider calls are currently unavailable".
 */
async function ensureLiveProvider(model) {
  const cliproxyBase =
    process.env.CLIPROXY_BASE || "http://127.0.0.1:8317";
  const cliproxyKey =
    process.env.CLIPROXY_API_KEY || "sk-dummy";
  try {
    const current = await forgeFetch("/api/settings");
    const providers =
      current.data?.plugin?.providers && typeof current.data.plugin.providers === "object"
        ? current.data.plugin.providers
        : {};
    const active = Array.isArray(providers.active) ? providers.active.map(String) : [];
    const nextActive = active.slice();
    if (!nextActive.includes("cliproxyapi")) {
      nextActive.unshift("cliproxyapi");
    }
    const modelToken = String(model || "").trim() || "grok-4.5";
    await patchForgeSettings({
      plugin: {
        providers: {
          active: nextActive,
          cliproxyapi: {
            api_key: providers.cliproxyapi?.api_key || cliproxyKey,
            base_url:
              providers.cliproxyapi?.base_url ||
              `${cliproxyBase.replace(/\/$/, "")}/v1`,
          },
        },
        router: {
          active_model: modelToken,
        },
      },
    });
  } catch {
    /* non-fatal — query may still work if already configured */
  }
}

function conversationTitle(conv) {
  const messages = Array.isArray(conv?.messages) ? conv.messages : [];
  for (const m of messages) {
    if (String(m?.role || "").toLowerCase() !== "user") continue;
    const t = String(m?.content || m?.text || "").replace(/\s+/g, " ").trim();
    if (t) return t.slice(0, 48);
  }
  const summary = String(conv?.summary || "").trim();
  if (summary) return summary.slice(0, 48);
  return "New chat";
}

function conversationUpdatedAt(conv) {
  const messages = Array.isArray(conv?.messages) ? conv.messages : [];
  let latest = String(conv?.created_at || conv?.updated_at || "") || "";
  for (const m of messages) {
    const ts = String(m?.created_at || m?.timestamp || "");
    if (ts > latest) latest = ts;
  }
  const ms = Date.parse(latest);
  return Number.isFinite(ms) ? ms : 0;
}

function normalizeConversation(conv) {
  if (!conv || typeof conv !== "object") return null;
  const id = String(conv.id || "").trim();
  if (!id) return null;
  const messages = Array.isArray(conv.messages) ? conv.messages : [];
  return {
    id,
    title: conversationTitle(conv),
    summary: String(conv.summary || ""),
    created_at: conv.created_at || null,
    updatedAt: conversationUpdatedAt(conv),
    message_count: messages.length,
    messages: messages.map((m) => ({
      id: m?.id || null,
      role: String(m?.role || "assistant"),
      text: String(m?.content ?? m?.text ?? ""),
      created_at: m?.created_at || m?.timestamp || null,
    })),
  };
}

async function maybeSetReasoningEffort(thinking) {
  const effort = String(thinking || "").trim().toLowerCase();
  if (!effort || effort === "default" || effort === "off") return;
  if (!["low", "medium", "high", "xhigh"].includes(effort)) return;
  try {
    await patchForgeSettings({
      plugin: {
        providers: {
          cliproxyapi: {
            reasoning_effort: effort,
          },
        },
        loop: {
          show_thinking: effort !== "off",
        },
      },
    });
  } catch {
    /* non-fatal */
  }
}

const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);
    const method = (req.method || "GET").toUpperCase();

    if (method === "GET" && (url.pathname === "/" || url.pathname === "/index.html")) {
      const html = fs.readFileSync(INDEX_HTML, "utf8");
      res.writeHead(200, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
      });
      res.end(html);
      return;
    }

    if (method === "GET" && url.pathname === "/health") {
      json(res, 200, {
        ok: true,
        service: "forge-remote",
        project: JULIA_PROJECT_NAME,
        forge: FORGE_BASE,
      });
      return;
    }

    // Public: only health + static. Everything else needs key.
    if (url.pathname.startsWith("/api/")) {
      if (!requireAccess(req, url, res)) return;
    }

    if (method === "GET" && url.pathname === "/api/bootstrap") {
      let forgeOk = false;
      let forgeDetail = "";
      try {
        const health = await forgeFetch("/api/agent/health");
        forgeOk = health.status < 400 && Boolean(health.data);
        forgeDetail = forgeOk ? "connected" : `status ${health.status}`;
      } catch (err) {
        forgeDetail = String(err?.message || err);
      }
      const models = await collectModels();
      const projectId = await resolveJuliaProjectId();
      json(res, 200, {
        ok: true,
        project: {
          id: projectId,
          name: JULIA_PROJECT_NAME,
          locked: true,
        },
        forge: { ok: forgeOk, base: FORGE_BASE, detail: forgeDetail },
        models,
        thinkingOptions: ["low", "medium", "high", "xhigh", "off"],
        defaults: {
          model:
            models.find((m) => /grok-4\.5/i.test(m.id) && m.provider === "cliproxyapi")?.token ||
            models.find((m) => /grok-4\.5/i.test(m.id))?.token ||
            models[0]?.token ||
            "cliproxyapi/grok-4.5",
          thinking: "medium",
        },
      });
      return;
    }

    // Real JuLia project conversations (dev locked folder) — not localStorage fakes
    if (method === "GET" && url.pathname === "/api/sessions") {
      const projectId = (await resolveJuliaProjectId()) || JULIA_PROJECT_ID;
      const resConv = await forgeFetch(
        `/api/projects/${encodeURIComponent(projectId)}/conversations`,
      );
      if (resConv.status >= 400) {
        json(res, resConv.status, {
          error:
            resConv.data?.detail ||
            resConv.data?.error ||
            "Failed to list JuLia conversations",
        });
        return;
      }
      const raw = Array.isArray(resConv.data?.conversations)
        ? resConv.data.conversations
        : [];
      const mapped = raw
        .map((c) => normalizeConversation(c))
        .filter(Boolean)
        .sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));
      json(res, 200, {
        ok: true,
        project_id: projectId,
        project_name: JULIA_PROJECT_NAME,
        sessions: mapped,
      });
      return;
    }

    if (method === "POST" && url.pathname === "/api/sessions") {
      const projectId = (await resolveJuliaProjectId()) || JULIA_PROJECT_ID;
      const created = await forgeFetch(
        `/api/projects/${encodeURIComponent(projectId)}/conversations`,
        {
          method: "POST",
          body: { messages: [], summary: "" },
        },
      );
      if (created.status >= 400) {
        json(res, created.status, {
          error:
            created.data?.detail ||
            created.data?.error ||
            "Failed to create conversation",
        });
        return;
      }
      const conv = created.data?.conversation || created.data;
      json(res, 200, {
        ok: true,
        session: normalizeConversation(conv),
      });
      return;
    }

    if (method === "GET" && url.pathname.startsWith("/api/sessions/")) {
      const id = decodeURIComponent(url.pathname.slice("/api/sessions/".length));
      const projectId = (await resolveJuliaProjectId()) || JULIA_PROJECT_ID;
      // Forge has no GET-by-id; list and filter
      const resConv = await forgeFetch(
        `/api/projects/${encodeURIComponent(projectId)}/conversations`,
      );
      if (resConv.status >= 400) {
        json(res, resConv.status, {
          error: resConv.data?.detail || "Failed to load conversation",
        });
        return;
      }
      const raw = Array.isArray(resConv.data?.conversations)
        ? resConv.data.conversations
        : [];
      const hit = raw.find((c) => String(c?.id || "") === id);
      if (!hit) {
        json(res, 404, { error: "Session not found in JuLia project" });
        return;
      }
      json(res, 200, { ok: true, session: normalizeConversation(hit) });
      return;
    }

    if (method === "POST" && url.pathname === "/api/chat") {
      const raw = await readBody(req);
      let payload;
      try {
        payload = JSON.parse(raw.toString("utf8") || "{}");
      } catch {
        json(res, 400, { error: "Invalid JSON" });
        return;
      }
      const text = String(payload.text || "").trim();
      if (!text && !Array.isArray(payload.parts)) {
        json(res, 400, { error: "Empty message" });
        return;
      }
      const model = String(payload.model || "").trim() || "grok-4.5";
      const thinking = String(payload.thinking || "medium").trim().toLowerCase();
      // Real JuLia conversation id (project conversation), optional
      let conversationId =
        String(payload.conversation_id || payload.session_id || "").trim() || null;
      const parts = Array.isArray(payload.parts) ? payload.parts : [];

      await ensureLiveProvider(model);
      await maybeSetReasoningEffort(thinking);

      const projectId = (await resolveJuliaProjectId()) || JULIA_PROJECT_ID;

      // If client didn't pick a conversation, create a real one in JuLia project
      if (!conversationId) {
        try {
          const created = await forgeFetch(
            `/api/projects/${encodeURIComponent(projectId)}/conversations`,
            { method: "POST", body: { messages: [], summary: "" } },
          );
          const conv = created.data?.conversation || created.data;
          if (created.status < 400 && conv?.id) {
            conversationId = String(conv.id);
          }
        } catch {
          /* continue without */
        }
      }

      const sessionOverrides = {
        selected_model_token: model,
        response_surface_mode: "simple",
        work_mode: "agent",
        agent_mode: "agent",
        access_scope: "project",
        memory_scope: "conversation",
        control_policy: "i_choose",
        continuation_mode: "reply_once",
        taskation_mode: "single_agent",
        capability_selection: ["use_existing_tools", "create_tools"],
      };
      if (["low", "medium", "high", "xhigh"].includes(thinking)) {
        sessionOverrides.reasoning_effort = thinking;
      }

      const queryBody = {
        text: text || "Please review the attached file(s).",
        project_id: projectId,
        conversation_id: conversationId,
        // Keep agent session bound to the same conversation id for continuity
        session_id: conversationId,
        context_type: "coding",
        persist: true,
        memory_scope: "conversation",
        access_scope: "project",
        session_overrides: sessionOverrides,
        parts: parts
          .filter((p) => p && typeof p === "object")
          .map((p) => ({
            type: "file",
            mime: String(p.mime || "application/octet-stream"),
            filename: String(p.filename || "file"),
            url: String(p.url || ""),
          }))
          .filter((p) => p.url),
        context: {
          project_id: projectId,
          session_id: conversationId,
          response_surface_mode: "simple",
          session_overrides: sessionOverrides,
          agent_active_model: model,
          access_scope: "project",
          memory_scope: "conversation",
        },
      };

      const result = await forgeFetch("/api/agent/query", {
        method: "POST",
        body: queryBody,
      });

      if (result.status >= 400) {
        json(res, result.status, {
          error:
            (result.data && (result.data.detail || result.data.error || result.data.message)) ||
            result.text ||
            "Forge query failed",
          forge_status: result.status,
        });
        return;
      }

      const data = result.data || {};
      const finalConversationId =
        data.conversation_id || conversationId || null;

      json(res, 200, {
        ok: true,
        text: publicTextFromResult(data),
        thinking: thinkingFromResult(data),
        model,
        project_id: projectId,
        conversation_id: finalConversationId,
        session_id: finalConversationId,
      });
      return;
    }

    if (method === "POST" && url.pathname === "/api/reset") {
      const raw = await readBody(req);
      let payload = {};
      try {
        payload = JSON.parse(raw.toString("utf8") || "{}");
      } catch {
        /* empty */
      }
      const remoteSessionId = String(payload.session_id || "default");
      sessions.delete(remoteSessionId);
      json(res, 200, { ok: true });
      return;
    }

    json(res, 404, { error: "Not found" });
  } catch (err) {
    json(res, 500, { error: String(err?.message || err) });
  }
});

server.keepAliveTimeout = 650000;
server.headersTimeout = 660000;
server.requestTimeout = 0; // allow long agent turns from phone
server.listen(PORT, BIND, () => {
  const local = `http://127.0.0.1:${PORT}/#access=${ACCESS_KEY}`;
  console.log(`[Forge Remote] Ready at http://127.0.0.1:${PORT}`);
  console.log(`[Forge Remote] Private link fragment: #access=${ACCESS_KEY}`);
  console.log(`[Forge Remote] Local full URL: ${local}`);
  console.log(`[Forge Remote] Proxies Forge at ${FORGE_BASE}`);
  console.log(`[Forge Remote] Project: ${JULIA_PROJECT_NAME} (${JULIA_PROJECT_ID})`);
  console.log(`[Forge Remote] Access key: ${ACCESS_KEY}`);
});
