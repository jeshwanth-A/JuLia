/**
 * Forge hierarchy agent types for forgeforacli.
 *
 * single = child (executor, cannot allocate)
 * multi  = parent without parent-access (children only, parallel OK)
 * super  = parent with parent-access (may allocate multi parents and/or children)
 *
 * Child results always return to the allocating parent via the Task tool
 * (OpenCode parent session waits / receives task_result). No separate event bus.
 */

export const AGENT_TYPES = ["single", "multi", "super"] as const
export type AgentType = (typeof AGENT_TYPES)[number]

export const CHILD_SUBAGENTS = ["worker", "reviewer"] as const
export type ChildSubagent = (typeof CHILD_SUBAGENTS)[number]

export const DEFAULT_SUPER_SUBAGENT_DEPTH = 3
export const DEFAULT_MULTI_SUBAGENT_DEPTH = 1
export const DEFAULT_SUBAGENT_DEPTH = 1

const ALIASES: Record<string, AgentType> = {
  single: "single",
  s: "single",
  child: "single",
  worker: "single",
  multi: "multi",
  m: "multi",
  parent: "multi",
  employer: "multi",
  "multi-agent": "multi",
  multi_agent: "multi",
  super: "super",
  sm: "super",
  owner: "super",
  "super-multi": "super",
  "super-multi-agent": "super",
  super_multi: "super",
  super_multi_agent: "super",
}

export function isAgentType(value: string | undefined | null): value is AgentType {
  return value === "single" || value === "multi" || value === "super"
}

/** Parse leading agent-type token from slash-command args. */
export function parseAgentTypeArgs(raw: string): { type: AgentType | undefined; rest: string } {
  const trimmed = raw.trim()
  if (!trimmed) return { type: undefined, rest: "" }

  const match = trimmed.match(/^(\S+)(?:\s+([\s\S]*))?$/)
  if (!match) return { type: undefined, rest: trimmed }

  const token = match[1].toLowerCase().replace(/^\/+/, "")
  const type = ALIASES[token]
  return { type, rest: (match[2] ?? "").trim() }
}

export function describeAgentType(type: AgentType): string {
  switch (type) {
    case "single":
      return "Child / direct worker. Executes the task. Cannot allocate other agents."
    case "multi":
      return "Parent without parent-access. May allocate many children (worker/reviewer) in parallel. Children cannot allocate."
    case "super":
      return "Parent with parent-access. May allocate multi parents and/or children. Nested multi parents still cannot allocate parents."
  }
}

export function agentTypeRules(type: AgentType): string {
  switch (type) {
    case "single":
      return [
        "ROLE: single (child / worker)",
        "- You execute the user task yourself with tools.",
        "- Do NOT use the Task tool to spawn other agents.",
        "- Return a clear final result to the user.",
      ].join("\n")
    case "multi":
      return [
        "ROLE: multi (parent, no parent-access)",
        "- You are the only parent for this run.",
        "- Allocate work with the Task tool using subagent_type:",
        "  - worker  — execute implementation / research / edits",
        "  - reviewer — verify claims, review diffs, check quality",
        "  - explore / general — optional helpers when useful",
        "- You may spawn many children in parallel.",
        "- Children are leaves: they must not allocate further agents.",
        "- Do NOT spawn multi or super (no nested parents in multi mode).",
        "- Wait for child task_result payloads; they return to YOU, not the user.",
        "- Synthesize child results into the user-visible answer.",
        "- Do not claim success when a required child failed or was blocked.",
      ].join("\n")
    case "super":
      return [
        "ROLE: super (parent with parent-access)",
        "- You may allocate:",
        "  - multi   — nested parent (employer): that parent allocates children only",
        "  - worker / reviewer — direct children (leaves)",
        "  - explore / general — optional helpers",
        "- Nested multi parents must NOT spawn multi or super (children only).",
        "- Prefer vertical hierarchy: super → multi → worker/reviewer.",
        "- Child and nested-parent results return to the allocating parent via Task.",
        "- Root super owns the final user-visible synthesis.",
        "- Keep allocation bounded; do not spawn unbounded owner trees.",
      ].join("\n")
  }
}

export function helpText(): string {
  return [
    "Agent types (Forge hierarchy)",
    "",
    "  /agent-type single   — child / worker (no allocation)",
    "  /agent-type multi    — parent → children only (parallel OK)",
    "  /agent-type super    — parent → multi parents and/or children",
    "",
    "  single = child",
    "  multi  = parent without parent-access",
    "  super  = parent with parent-access",
    "",
    "You can also Tab-switch primary agents: single | multi | super | build | plan",
    "",
    "Examples:",
    "  /agent-type multi implement auth middleware and tests",
    "  /agent-type super ship the feature with review lanes",
  ].join("\n")
}

/**
 * Default Task subagent depth when config.subagent_depth is unset.
 * Super needs nested multi → worker (depth 2+), so default 3.
 */
export function defaultSubagentDepthForAgent(agentName: string | undefined): number {
  if (agentName === "super") return DEFAULT_SUPER_SUBAGENT_DEPTH
  if (agentName === "multi") return DEFAULT_MULTI_SUBAGENT_DEPTH
  return DEFAULT_SUBAGENT_DEPTH
}

/** Walk-friendly max depth for a session whose root agent is this type. */
export function resolveSubagentDepthLimit(input: {
  configDepth: number | undefined
  sessionAgent: string | undefined
  rootAgent?: string | undefined
}): number {
  if (input.configDepth != null) return input.configDepth
  const name = input.rootAgent ?? input.sessionAgent
  return defaultSubagentDepthForAgent(name)
}

export function buildAgentTypePrompt(type: AgentType, userRequest: string): string {
  const body = [
    "# Agent type engaged",
    "",
    agentTypeRules(type),
    "",
    "## Hierarchy law",
    "- parent may allocate parent (super only) or child",
    "- child cannot allocate anything",
    "- single = child; multi = parent (children only); super = parent (parents + children)",
    "- child responses always return to the allocating parent (Task result)",
    "",
  ]
  if (userRequest.trim()) {
    body.push("## User request", "", userRequest.trim())
  } else {
    body.push(
      "## Status",
      "",
      `Agent type is now **${type}**. Acknowledge briefly and wait for the next user task.`,
    )
  }
  return body.join("\n")
}
