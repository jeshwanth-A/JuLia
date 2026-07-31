/** God / Parent / Child hierarchy run — thin tree + messages. */

export type HierarchyMode = "child" | "parent" | "god";
export type HierarchyRole = "child" | "parent" | "god";

export interface HierarchyMessage {
  message_id: string;
  crud: string;
  blueprint: string;
  direction: "up" | "down" | string;
  from_id: string;
  to_id: string;
  timestamp: string;
  body: Record<string, unknown>;
  supersedes?: string | null;
  in_reply_to?: string | null;
}

export interface HierarchyNode {
  node_id: string;
  role: HierarchyRole | string;
  boss_id: string | null;
  heading: string;
  model_token?: string;
  status: string;
  charter?: string;
  summary?: string;
  artifacts?: Array<Record<string, unknown>>;
  created_at?: string;
  updated_at?: string;
  finished_at?: string | null;
}

export interface HierarchyRun {
  schema: "hierarchy_run_v1";
  run_id: string;
  user_id?: string;
  project_id?: string;
  session_id?: string;
  turn_id?: string | null;
  mode: HierarchyMode | string;
  status: string;
  objective: string;
  root_id: string;
  nodes: HierarchyNode[];
  messages: HierarchyMessage[];
  public_text?: string;
  hierarchy_mode?: HierarchyMode | string;
  created_at?: string;
  updated_at?: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

export function normalizeHierarchyMode(value: unknown): HierarchyMode {
  const token = text(value).toLowerCase();
  const aliases: Record<string, HierarchyMode> = {
    child: "child",
    single_agent: "child",
    agent: "child",
    parent: "parent",
    multi_agent: "parent",
    god: "god",
    super_multi_agent: "god",
    super_agent: "god",
  };
  return aliases[token] ?? "child";
}

export function normalizeHierarchyRun(value: unknown): HierarchyRun | null {
  if (!isRecord(value)) return null;
  const schema = text(value.schema);
  // Accept hierarchy schema, or old multi/super payloads that we now emit as hierarchy
  const isHierarchy =
    schema === "hierarchy_run_v1" ||
    Boolean(value.hierarchy_mode) ||
    (Array.isArray(value.nodes) && typeof value.root_id === "string");
  if (!isHierarchy) return null;

  const nodesRaw = Array.isArray(value.nodes) ? value.nodes : [];
  const messagesRaw = Array.isArray(value.messages) ? value.messages : [];
  const nodes: HierarchyNode[] = nodesRaw.filter(isRecord).map((n) => ({
    node_id: text(n.node_id) || "unknown",
    role: text(n.role) || "child",
    boss_id: text(n.boss_id) || null,
    heading: text(n.heading) || text(n.role) || "Node",
    model_token: text(n.model_token),
    status: text(n.status) || "idle",
    charter: text(n.charter),
    summary: text(n.summary),
    artifacts: Array.isArray(n.artifacts)
      ? n.artifacts.filter(isRecord)
      : [],
    created_at: text(n.created_at),
    updated_at: text(n.updated_at),
    finished_at: text(n.finished_at) || null,
  }));

  const messages: HierarchyMessage[] = messagesRaw.filter(isRecord).map((m) => ({
    message_id: text(m.message_id),
    crud: text(m.crud) || "create",
    blueprint: text(m.blueprint),
    direction: text(m.direction) || "down",
    from_id: text(m.from_id),
    to_id: text(m.to_id),
    timestamp: text(m.timestamp),
    body: isRecord(m.body) ? m.body : {},
    supersedes: text(m.supersedes) || null,
    in_reply_to: text(m.in_reply_to) || null,
  }));

  const runId = text(value.run_id);
  if (!runId || nodes.length === 0) return null;

  return {
    schema: "hierarchy_run_v1",
    run_id: runId,
    user_id: text(value.user_id),
    project_id: text(value.project_id),
    session_id: text(value.session_id),
    turn_id: text(value.turn_id) || null,
    mode: normalizeHierarchyMode(value.hierarchy_mode || value.mode || value.taskation_mode),
    status: text(value.status) || "idle",
    objective: text(value.objective),
    root_id: text(value.root_id) || nodes[0]?.node_id || "",
    nodes,
    messages,
    public_text: text(value.public_text),
    hierarchy_mode: normalizeHierarchyMode(
      value.hierarchy_mode || value.mode || value.taskation_mode,
    ),
    created_at: text(value.created_at),
    updated_at: text(value.updated_at),
  };
}
