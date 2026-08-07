/**
 * Workspace tools store for forgeforacli.
 *
 * JuLia-inspired capability axes (no nonstop):
 * - use_existing_tools: use tools under tools/
 * - create_tools: register/update/delete/test workspace tools
 *
 * One folder under the worktree: `tools/`
 * OpenCode builtins stay available separately.
 */

import fs from "fs/promises"
import path from "path"
import { pathToFileURL } from "url"

export const WORKSPACE_TOOLS_DIRNAME = "tools"
export const MANIFEST_NAME = "manifest.json"
export const CRUD_STATE_NAME = "crud.json"
export const CAPABILITIES_NAME = "capabilities.json"

/** JuLia create_tools builder surface */
export const CREATE_TOOLS_IDS = ["register_tool", "update_tool", "delete_tool", "test_tool"] as const
/** Always-available catalog surface when use_existing_tools is on */
export const EXISTING_TOOLS_META_IDS = ["list_workspace_tools"] as const

/** @deprecated use CREATE_TOOLS_IDS */
export const CRUD_TOOL_IDS = CREATE_TOOLS_IDS
export type CrudToolId = (typeof CREATE_TOOLS_IDS)[number]

export type WorkspaceToolEntry = {
  id: string
  file: string
  description?: string
  enabled: boolean
  updated_at: string
  /** JuLia-style action truth notes for last mutation */
  last_action?: {
    op: "register" | "update" | "delete" | "test"
    at: string
    detail?: string
  }
}

export type WorkspaceToolsManifest = {
  schema: "forgeforacli_workspace_tools_v1"
  tools: WorkspaceToolEntry[]
}

/** JuLia capability_selection subset (no use_store / nonstop). */
export type CapabilitySelection = {
  schema: "forgeforacli_capability_selection_v1"
  use_existing_tools: boolean
  create_tools: boolean
  updated_at: string
}

export type CrudState = {
  enabled: boolean
  updated_at: string
}

const SAFE_ID = /^[a-z][a-z0-9_-]{0,63}$/

export function toolsRoot(worktree: string) {
  return path.join(worktree, WORKSPACE_TOOLS_DIRNAME)
}

export function manifestPath(worktree: string) {
  return path.join(toolsRoot(worktree), MANIFEST_NAME)
}

export function crudStatePath(worktree: string) {
  return path.join(toolsRoot(worktree), CRUD_STATE_NAME)
}

export function capabilitiesPath(worktree: string) {
  return path.join(toolsRoot(worktree), CAPABILITIES_NAME)
}

export function toolFilePath(worktree: string, id: string, ext: ".ts" | ".js" = ".ts") {
  return path.join(toolsRoot(worktree), `${id}${ext}`)
}

export function isSafeToolId(id: string) {
  return (
    SAFE_ID.test(id) &&
    !(CREATE_TOOLS_IDS as readonly string[]).includes(id) &&
    !(EXISTING_TOOLS_META_IDS as readonly string[]).includes(id)
  )
}

export function normalizeCapabilitySelection(
  value: Partial<CapabilitySelection> | null | undefined,
): CapabilitySelection {
  // JuLia default: use_existing_tools + create_tools when missing; here create_tools defaults OFF for safety
  const useExisting = value?.use_existing_tools !== false
  const createTools = value?.create_tools === true
  return {
    schema: "forgeforacli_capability_selection_v1",
    use_existing_tools: useExisting,
    create_tools: createTools,
    updated_at: value?.updated_at ?? new Date(0).toISOString(),
  }
}

export function isCreateToolsEnabled(caps: CapabilitySelection) {
  return caps.create_tools === true
}

export function isUseExistingToolsEnabled(caps: CapabilitySelection) {
  return caps.use_existing_tools !== false
}

async function readJsonFile<T>(file: string): Promise<T | undefined> {
  try {
    const raw = await fs.readFile(file, "utf8")
    return JSON.parse(raw) as T
  } catch {
    return undefined
  }
}

async function writeJsonFile(file: string, value: unknown) {
  await fs.mkdir(path.dirname(file), { recursive: true })
  await fs.writeFile(file, JSON.stringify(value, null, 2) + "\n", "utf8")
}

export async function ensureToolsRoot(worktree: string) {
  await fs.mkdir(toolsRoot(worktree), { recursive: true })
}

/** JuLia-compatible capability load; mirrors crud.json create_tools flag. */
export async function loadCapabilities(worktree: string): Promise<CapabilitySelection> {
  const fromCaps = await readJsonFile<Partial<CapabilitySelection>>(capabilitiesPath(worktree))
  const fromCrud = await readJsonFile<Partial<CrudState>>(crudStatePath(worktree))
  if (fromCaps && (fromCaps.create_tools !== undefined || fromCaps.use_existing_tools !== undefined)) {
    return normalizeCapabilitySelection({
      ...fromCaps,
      create_tools: fromCaps.create_tools === true || fromCrud?.enabled === true,
    })
  }
  return normalizeCapabilitySelection({
    use_existing_tools: true,
    create_tools: fromCrud?.enabled === true,
    updated_at: fromCrud?.updated_at,
  })
}

export async function setCapabilities(
  worktree: string,
  input: { use_existing_tools?: boolean; create_tools?: boolean },
): Promise<CapabilitySelection> {
  await ensureToolsRoot(worktree)
  const prev = await loadCapabilities(worktree)
  const next = normalizeCapabilitySelection({
    use_existing_tools: input.use_existing_tools ?? prev.use_existing_tools,
    create_tools: input.create_tools ?? prev.create_tools,
    updated_at: new Date().toISOString(),
  })
  await writeJsonFile(capabilitiesPath(worktree), next)
  // Keep crud.json in sync for prompt-bar / older callers
  await writeJsonFile(crudStatePath(worktree), {
    enabled: next.create_tools,
    updated_at: next.updated_at,
  })
  return next
}

export async function loadCrudState(worktree: string): Promise<CrudState> {
  const caps = await loadCapabilities(worktree)
  return {
    enabled: caps.create_tools,
    updated_at: caps.updated_at,
  }
}

export async function setCrudEnabled(worktree: string, enabled: boolean): Promise<CrudState> {
  const caps = await setCapabilities(worktree, { create_tools: enabled })
  return { enabled: caps.create_tools, updated_at: caps.updated_at }
}

export async function loadManifest(worktree: string): Promise<WorkspaceToolsManifest> {
  const saved = await readJsonFile<Partial<WorkspaceToolsManifest>>(manifestPath(worktree))
  const tools = Array.isArray(saved?.tools) ? saved!.tools! : []
  return {
    schema: "forgeforacli_workspace_tools_v1",
    tools: tools
      .filter((t) => t && typeof t.id === "string" && typeof t.file === "string")
      .map((t) => ({
        id: t.id,
        file: t.file,
        description: t.description,
        enabled: t.enabled !== false,
        updated_at: t.updated_at ?? new Date(0).toISOString(),
        last_action: t.last_action,
      })),
  }
}

export async function saveManifest(worktree: string, manifest: WorkspaceToolsManifest) {
  await ensureToolsRoot(worktree)
  await writeJsonFile(manifestPath(worktree), {
    schema: "forgeforacli_workspace_tools_v1",
    tools: manifest.tools,
  })
}

export async function listWorkspaceTools(worktree: string): Promise<WorkspaceToolEntry[]> {
  const root = toolsRoot(worktree)
  const manifest = await loadManifest(worktree)
  const byId = new Map(manifest.tools.map((t) => [t.id, t]))

  let names: string[] = []
  try {
    names = await fs.readdir(root)
  } catch {
    return manifest.tools.filter((t) => t.enabled)
  }

  const files = names.filter((n) => /\.(ts|js)$/.test(n) && !n.endsWith(".d.ts"))
  const discovered: WorkspaceToolEntry[] = []

  for (const file of files) {
    const id = path.basename(file, path.extname(file))
    if (!SAFE_ID.test(id)) continue
    const prev = byId.get(id)
    discovered.push({
      id,
      file,
      description: prev?.description,
      enabled: prev?.enabled !== false,
      updated_at: prev?.updated_at ?? new Date(0).toISOString(),
      last_action: prev?.last_action,
    })
  }

  const next: WorkspaceToolsManifest = {
    schema: "forgeforacli_workspace_tools_v1",
    tools: discovered.sort((a, b) => a.id.localeCompare(b.id)),
  }
  const same =
    manifest.tools.length === next.tools.length &&
    manifest.tools.every((t, i) => t.id === next.tools[i]?.id && t.file === next.tools[i]?.file)
  if (!same) await saveManifest(worktree, next).catch(() => undefined)

  return next.tools
}

export async function formatToolsInventory(worktree: string): Promise<string> {
  const caps = await loadCapabilities(worktree)
  const tools = await listWorkspaceTools(worktree)
  const root = toolsRoot(worktree)

  const lines = [
    "Workspace tools (forgeforacli) — JuLia capability axes",
    `Root: ${root}`,
    `use_existing_tools: ${caps.use_existing_tools ? "ON" : "OFF"}`,
    `create_tools (CRUD): ${caps.create_tools ? "ON" : "OFF"}`,
    "",
  ]

  if (tools.length === 0) {
    lines.push("(no workspace tools yet)")
    lines.push("")
    lines.push("OpenCode default tools (read, write, bash, …) remain available.")
    lines.push("Turn on create_tools with: /crud-tools on")
    lines.push("Then use register_tool / test_tool, or drop a .ts file in tools/.")
    return lines.join("\n")
  }

  lines.push("ID".padEnd(20) + "STATUS".padEnd(10) + "FILE")
  lines.push("-".repeat(50))
  for (const t of tools) {
    lines.push(`${t.id.padEnd(20)}${(t.enabled ? "enabled" : "disabled").padEnd(10)}${t.file}`)
    if (t.description) lines.push(`  ${t.description}`)
    if (t.last_action) {
      lines.push(`  last: ${t.last_action.op} @ ${t.last_action.at}${t.last_action.detail ? ` — ${t.last_action.detail}` : ""}`)
    }
  }
  lines.push("")
  lines.push("OpenCode default tools remain available separately.")
  if (!caps.create_tools) {
    lines.push("create_tools OFF — enable with /crud-tools on for register/update/delete/test.")
  } else {
    lines.push("create_tools ON — register_tool / update_tool / delete_tool / test_tool available.")
    lines.push("After create/update, start a new session (or restart) so tools reload.")
  }
  return lines.join("\n")
}

export function defaultToolSource(input: { id: string; description: string; body?: string }) {
  const body =
    input.body?.trim() || `return "workspace tool ${input.id} ok: " + JSON.stringify(args)`
  return `import { tool } from "@opencode-ai/plugin"

export default tool({
  description: ${JSON.stringify(input.description)},
  args: {
    input: tool.schema.string().describe("Input for this workspace tool").optional(),
  },
  async execute(args) {
    ${body}
  },
})
`
}

function isPluginToolShape(value: unknown): value is {
  description: string
  args: unknown
  execute: (args: any, ctx?: any) => Promise<unknown>
} {
  return (
    typeof value === "object" &&
    value !== null &&
    "description" in value &&
    "execute" in value &&
    typeof (value as { execute: unknown }).execute === "function"
  )
}

/** JuLia-style test_tool: load and invoke a workspace tool once. */
export async function testWorkspaceTool(
  worktree: string,
  input: { id: string; args?: Record<string, unknown> },
): Promise<{ ok: boolean; output: string; entry?: WorkspaceToolEntry }> {
  const tools = await listWorkspaceTools(worktree)
  const entry = tools.find((t) => t.id === input.id)
  if (!entry) throw new Error(`Tool "${input.id}" not found in workspace tools/`)
  if (!entry.enabled) throw new Error(`Tool "${input.id}" is disabled`)

  const abs = path.join(toolsRoot(worktree), entry.file)
  // bust cache for retests after updates
  const href = pathToFileURL(abs).href + `?t=${Date.now()}`
  const mod = await import(href)
  const def =
    (isPluginToolShape(mod.default) && mod.default) ||
    Object.values(mod).find(isPluginToolShape)
  if (!def) throw new Error(`Tool "${input.id}" does not export a valid plugin tool`)

  const args = input.args ?? {}
  const result = await def.execute(args, {
    sessionID: "test",
    messageID: "test",
    agent: "test",
    directory: worktree,
    worktree,
    abort: new AbortController().signal,
    metadata: async () => {},
    ask: async () => {},
  })
  const output =
    typeof result === "string"
      ? result
      : typeof result === "object" && result && "output" in result
        ? String((result as { output: unknown }).output)
        : JSON.stringify(result)

  const next: WorkspaceToolEntry = {
    ...entry,
    last_action: {
      op: "test",
      at: new Date().toISOString(),
      detail: output.slice(0, 200),
    },
    updated_at: new Date().toISOString(),
  }
  const manifest = await loadManifest(worktree)
  manifest.tools = [...manifest.tools.filter((t) => t.id !== input.id), next].sort((a, b) =>
    a.id.localeCompare(b.id),
  )
  await saveManifest(worktree, manifest)
  return { ok: true, output, entry: next }
}

export async function registerWorkspaceTool(
  worktree: string,
  input: { id: string; description: string; source?: string },
): Promise<WorkspaceToolEntry> {
  if (!isSafeToolId(input.id)) {
    throw new Error(
      `Invalid tool id "${input.id}". Use lowercase letters/numbers/_/- starting with a letter. Reserved: ${[...CREATE_TOOLS_IDS, ...EXISTING_TOOLS_META_IDS].join(", ")}`,
    )
  }
  await ensureToolsRoot(worktree)
  const file = `${input.id}.ts`
  const abs = path.join(toolsRoot(worktree), file)
  try {
    await fs.access(abs)
    throw new Error(`Tool "${input.id}" already exists at ${file}. Use update_tool instead.`)
  } catch (e) {
    if (e instanceof Error && e.message.includes("already exists")) throw e
  }

  const source = input.source?.trim() || defaultToolSource({ id: input.id, description: input.description })
  // JuLia-style: reject empty / non-tool sources
  if (!source.includes("execute") && !source.includes("tool(")) {
    throw new Error("Tool source must define a plugin tool with execute()")
  }
  await fs.writeFile(abs, source.endsWith("\n") ? source : source + "\n", "utf8")

  const entry: WorkspaceToolEntry = {
    id: input.id,
    file,
    description: input.description,
    enabled: true,
    updated_at: new Date().toISOString(),
    last_action: { op: "register", at: new Date().toISOString() },
  }
  const manifest = await loadManifest(worktree)
  manifest.tools = [...manifest.tools.filter((t) => t.id !== input.id), entry].sort((a, b) =>
    a.id.localeCompare(b.id),
  )
  await saveManifest(worktree, manifest)
  return entry
}

export async function updateWorkspaceTool(
  worktree: string,
  input: { id: string; description?: string; source?: string; enabled?: boolean },
): Promise<WorkspaceToolEntry> {
  if (!SAFE_ID.test(input.id)) throw new Error(`Invalid tool id "${input.id}"`)
  const tools = await listWorkspaceTools(worktree)
  const existing = tools.find((t) => t.id === input.id)
  if (!existing) throw new Error(`Tool "${input.id}" not found in workspace tools/`)

  const abs = path.join(toolsRoot(worktree), existing.file)
  if (input.source != null) {
    const source = input.source
    if (!source.includes("execute") && !source.includes("tool(")) {
      throw new Error("Tool source must define a plugin tool with execute()")
    }
    await fs.writeFile(abs, source.endsWith("\n") ? source : source + "\n", "utf8")
  }
  const entry: WorkspaceToolEntry = {
    ...existing,
    description: input.description ?? existing.description,
    enabled: input.enabled ?? existing.enabled,
    updated_at: new Date().toISOString(),
    last_action: { op: "update", at: new Date().toISOString() },
  }
  const manifest = await loadManifest(worktree)
  manifest.tools = [...manifest.tools.filter((t) => t.id !== input.id), entry].sort((a, b) =>
    a.id.localeCompare(b.id),
  )
  await saveManifest(worktree, manifest)
  return entry
}

export async function deleteWorkspaceTool(worktree: string, id: string): Promise<void> {
  if (!SAFE_ID.test(id)) throw new Error(`Invalid tool id "${id}"`)
  const tools = await listWorkspaceTools(worktree)
  const existing = tools.find((t) => t.id === id)
  if (!existing) throw new Error(`Tool "${id}" not found in workspace tools/`)
  const abs = path.join(toolsRoot(worktree), existing.file)
  await fs.unlink(abs).catch(() => undefined)
  const manifest = await loadManifest(worktree)
  manifest.tools = manifest.tools.filter((t) => t.id !== id)
  await saveManifest(worktree, manifest)
}

export function parseCrudToggleArgs(raw: string): { action: "status" | "on" | "off"; rest: string } {
  const trimmed = raw.trim()
  if (!trimmed) return { action: "status", rest: "" }
  const match = trimmed.match(/^(\S+)(?:\s+([\s\S]*))?$/)
  const token = (match?.[1] ?? "").toLowerCase()
  const rest = (match?.[2] ?? "").trim()
  if (token === "on" || token === "enable" || token === "true" || token === "1" || token === "create_tools") {
    return { action: "on", rest }
  }
  if (token === "off" || token === "disable" || token === "false" || token === "0") {
    return { action: "off", rest }
  }
  if (token === "status" || token === "show") return { action: "status", rest }
  return { action: "status", rest: trimmed }
}

export function crudHelpText(enabled: boolean) {
  return [
    "create_tools capability (JuLia-style workspace tool CRUD)",
    "",
    `Status: ${enabled ? "ON" : "OFF"}`,
    "",
    "  /crud-tools          show status (overlay)",
    "  /crud-tools on       enable register/update/delete/test_tool",
    "  /crud-tools off      disable create_tools",
    "",
    "Axes: use_existing_tools (catalog) + create_tools (builder).",
    "OpenCode default tools are never removed by this toggle.",
  ].join("\n")
}

/** Product law text injected into multi/super (from JuLia contracts). */
export function hierarchyProductLaw(mode: "single" | "multi" | "super") {
  if (mode === "single") {
    return [
      "JuLia single_agent law:",
      "- You are a leaf executor (child). Do not allocate agents.",
      "- Prefer tools + concrete results over planning theater.",
    ].join("\n")
  }
  if (mode === "multi") {
    return [
      "JuLia multi_agent law:",
      "- Exactly one owner (you). Children are workers/reviewers only.",
      "- Children cannot spawn children. No nested multi/super.",
      "- Delegation is optional — if one owner can do it, spawn zero children.",
      "- Each child task needs a bounded objective + expected output contract.",
      "- Do not restate the whole user prompt as a child task.",
      "- Record why each child was spawned (in your synthesis).",
      "- Capability/authority only flow downward; children cannot expand it.",
      "- Synthesize terminal child results; never claim success if required children failed/blocked.",
      "- Prefer parallel independent children; use reviewer for verification-critical work.",
    ].join("\n")
  }
  return [
    "JuLia super_multi_agent law:",
    "- You are a root owner with parent-access.",
    "- You may spawn multi (nested parent, children only) and/or worker/reviewer leaves.",
    "- Nested multi still cannot spawn multi/super.",
    "- Prefer vertical hierarchy: super → multi → worker/reviewer.",
    "- Bound depth/budget; no unbounded owner chains.",
    "- Every child/nested-parent result returns to the allocating parent via Task.",
    "- Root owns final user-visible synthesis and truthfulness.",
    "- Capability/authority only inherit downward (subset only).",
  ].join("\n")
}
