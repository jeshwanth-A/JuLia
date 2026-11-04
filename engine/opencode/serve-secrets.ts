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
