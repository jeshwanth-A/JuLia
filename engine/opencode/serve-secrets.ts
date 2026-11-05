import fs from "fs"
import os from "os"
import path from "path"

// opencode.json refers to secrets as {env:NAME}. This file fills those variables at engine start,
// from where each value already lives, when they are not already set. Values are never logged.

export const GROK_ENV = "GROK_BUILD_SESSION_TOKEN"
export const CLIPROXY_ENV = "CLIPROXYAPI_API_KEY"
export const TOKENHARBOR_ENV = "TOKENHARBOR_API_KEY"

// The local CLIProxy accepts any key unless config.yaml sets `api-keys`; Forge's own default is this placeholder.
const CLIPROXY_PLACEHOLDER = "sk-dummy"
const CLIPROXY_CONFIG = "/mnt/data/.cli-proxy-api/config.yaml"
const TOKENHARBOR_ENV_FILE = "/mnt/data/.cli-proxy-api/tokenharbor.env"

type Env = Record<string, string | undefined>
type Reader = (file: string) => string | undefined

const readText: Reader = (file) => {
  try {
    return fs.readFileSync(file, "utf-8")
  } catch {
    return undefined
  }
}

const isSet = (env: Env, name: string) => Boolean(env[name]?.trim())

/** First entry with a non-empty `key` in the Grok CLI's auth.json (same rule as Forge's read_grok_session_token). */
export function grokTokenFromAuthJson(text: string | undefined): string {
  if (!text) return ""
  try {
    const parsed = JSON.parse(text)
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return ""
    for (const entry of Object.values(parsed as Record<string, unknown>)) {
      if (entry && typeof entry === "object" && !Array.isArray(entry)) {
        const key = String((entry as Record<string, unknown>).key ?? "").trim()
        if (key) return key
      }
    }
  } catch {}
  return ""
}

export function grokAuthJsonPath(env: Env, home = os.homedir()): string {
  const override = (env.GROK_BUILD_AUTH_JSON || env.JULIA_GROK_BUILD_AUTH_JSON || "").trim()
  if (override) return override
  const grokHome = (env.GROK_HOME || "").trim() || path.join(home, ".grok")
  return path.join(grokHome, "auth.json")
}

/** First entry of a top-level `api-keys:` list in CLIProxy's config.yaml, or "" when the list is absent. */
export function cliproxyKeyFromConfigYaml(text: string | undefined): string {
  if (!text) return ""
  const lines = text.split(/\r?\n/)
  const start = lines.findIndex((line) => /^api-keys\s*:/.test(line))
  if (start < 0) return ""
  for (const line of lines.slice(start + 1)) {
    if (!line.trim() || line.trim().startsWith("#")) continue
    const match = line.match(/^\s+-\s*["']?([^"'\s#]+)["']?/)
    return match ? match[1] : ""
  }
  return ""
}

function valueFromEnvFile(text: string | undefined, name: string): string {
  if (!text) return ""
  for (const line of text.split("\n")) {
    const trimmed = line.trim().replace(/^export\s+/, "")
    if (trimmed.startsWith(`${name}=`)) {
      const val = trimmed.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "")
      if (val) return val
    }
  }
  return ""
}

/**
 * Fill the env vars opencode.json refers to, when unset. Returns "set"/"missing" per name; never the values.
 * `env` is mutated (pass process.env).
 */
export function loadEngineSecrets(
  env: Env,
  read: Reader = readText,
  home = os.homedir(),
): Record<string, "set" | "missing"> {
  if (!isSet(env, TOKENHARBOR_ENV)) {
    const val = valueFromEnvFile(read(TOKENHARBOR_ENV_FILE), TOKENHARBOR_ENV)
    if (val) env[TOKENHARBOR_ENV] = val
  }
  if (!isSet(env, GROK_ENV)) {
    const val = grokTokenFromAuthJson(read(grokAuthJsonPath(env, home)))
    if (val) env[GROK_ENV] = val
  }
  if (!isSet(env, CLIPROXY_ENV)) {
    const val =
      (env.JULIA_CLIPROXY_API_KEY || "").trim() ||
      cliproxyKeyFromConfigYaml(read(CLIPROXY_CONFIG)) ||
      CLIPROXY_PLACEHOLDER
    env[CLIPROXY_ENV] = val
  }
  const status: Record<string, "set" | "missing"> = {}
  for (const name of [TOKENHARBOR_ENV, GROK_ENV, CLIPROXY_ENV]) status[name] = isSet(env, name) ? "set" : "missing"
  return status
}

type FetchFn = (input: any, init?: any) => Promise<Response>

/** Re-read the Grok token from auth.json; when it is a different non-empty value, store it in `env`. Returns the fresh token, or "" if there is none or it did not change. */
export function refreshGrokToken(env: Env, read: Reader = readText, home = os.homedir()): string {
  const fresh = grokTokenFromAuthJson(read(grokAuthJsonPath(env, home)))
  if (!fresh || fresh === (env[GROK_ENV] || "").trim()) return ""
  env[GROK_ENV] = fresh
  return fresh
}

function bearerOf(headers: Headers): string {
  const match = (headers.get("authorization") || "").match(/^Bearer\s+(\S+)/i)
  return match ? match[1] : ""
}

/**
 * Wrap a fetch so the Grok session token (which expires after about 6 hours) heals itself.
 * The token is baked into the provider SDK at first use, so: when a request that carries the Grok token comes
 * back 401, re-read auth.json once; if it holds a different token, retry that request once with it (no loop),
 * and send the new token on later requests too. Requests with any other Authorization are never touched.
 * Create one wrapper per SDK instance: it remembers which stale tokens were replaced.
 */
export function withGrokTokenRefresh(
  base: FetchFn,
  env: Env = process.env,
  read: Reader = readText,
  home = os.homedir(),
): FetchFn {
  const replaced = new Map<string, string>() // stale token -> token that replaced it
  const latest = (token: string) => {
    for (let hops = 0; hops < 8 && replaced.has(token); hops++) token = replaced.get(token)!
    return token
  }
  return async (input, init) => {
    const source = input instanceof Request ? input : undefined
    const headers = new Headers(init?.headers ?? source?.headers)
    const sent = bearerOf(headers)
    if (!sent) return base(input, init)
    const isGrok = sent === (env[GROK_ENV] || "").trim() || replaced.has(sent)
    if (!isGrok) return base(input, init)
    const current = latest(sent)
    headers.set("authorization", `Bearer ${current}`)
    const retrySource = source?.clone()
    const response = await base(source ?? input, { ...init, headers })
    if (response.status !== 401) return response
    const fresh = refreshGrokToken(env, read, home)
    if (!fresh) return response
    replaced.set(current, fresh)
    headers.set("authorization", `Bearer ${fresh}`)
    return base(retrySource ?? input, { ...init, headers })
  }
}
