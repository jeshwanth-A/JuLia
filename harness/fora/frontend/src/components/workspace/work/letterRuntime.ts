export type NodeModelUsage = {
  input_tokens: number;
  output_tokens: number;
  tokens: number;
};

export type LetterNode = {
  id: string;
  role: string;
  status: string;
  heading: string;
  summary: string;
  boss_id: string | null;
  model_token?: string;
  thinking?: string;
  input_tokens?: number;
  output_tokens?: number;
  tokens?: number;
  usage_by_model?: Record<string, NodeModelUsage>;
};

export type LetterMail = { from: string; to: string; text: string };
export type LetterActivation = { from: string; op: string; to: string; text: string; role: string };
export type LetterTrainItem = {
  id: string;
  kind: string;
  from?: string;
  text?: string;
  name?: string;
};

export type LetterInflightTool = {
  call_id: string;
  node_id: string;
  name: string;
  status: string;
  args_summary?: string;
};

export type LetterRuntime = {
  status: string;
  mode: string;
  nodes: LetterNode[];
  mail: LetterMail[];
  activations: LetterActivation[];
  trains?: Record<string, LetterTrainItem[]>;
  inbox_this_pulse?: Record<string, LetterTrainItem[]>;
  inflight_tools?: LetterInflightTool[];
};

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asText(value: unknown): string {
  return typeof value === "string" ? value.trim() : String(value ?? "").trim();
}

function asCount(value: unknown): number {
  const n = Number(value);
  if (!Number.isFinite(n)) {
    return 0;
  }
  return Math.max(0, Math.round(n));
}

function normalizeModelUsage(value: unknown): NodeModelUsage | null {
  const record = asRecord(value);
  const input_tokens = asCount(record.input_tokens ?? record.input);
  const output_tokens = asCount(record.output_tokens ?? record.output);
  const tokens = asCount(record.tokens) || input_tokens + output_tokens;
  if (tokens <= 0 && input_tokens <= 0 && output_tokens <= 0) {
    return null;
  }
  return { input_tokens, output_tokens, tokens };
}

function normalizeUsageByModel(value: unknown): Record<string, NodeModelUsage> | undefined {
  const record = asRecord(value);
  const out: Record<string, NodeModelUsage> = {};
  for (const [key, row] of Object.entries(record)) {
    const token = asText(key);
    const usage = normalizeModelUsage(row);
    if (!token || !usage) {
      continue;
    }
    out[token] = usage;
  }
  return Object.keys(out).length ? out : undefined;
}

function normalizeNode(value: unknown): LetterNode | null {
  const record = asRecord(value);
  const id = asText(record.id || record.node_id || record.code);
  if (!id) {
    return null;
  }
  const bossRaw = record.boss_id ?? record.parent ?? record.parent_id ?? record.boss;
  const input_tokens = asCount(record.input_tokens ?? record.input);
  const output_tokens = asCount(record.output_tokens ?? record.output);
  const tokens = asCount(record.tokens) || input_tokens + output_tokens;
  const usage_by_model = normalizeUsageByModel(record.usage_by_model);
  return {
    id,
    role: asText(record.role) || "node",
    status: asText(record.status) || "idle",
    heading: asText(record.heading || record.name || record.title) || id,
    summary: asText(record.summary),
    boss_id: bossRaw == null || bossRaw === "" ? null : asText(bossRaw),
    ...(asText(record.model_token) ? { model_token: asText(record.model_token) } : {}),
    ...(asText(record.thinking) ? { thinking: asText(record.thinking) } : {}),
    ...(input_tokens ? { input_tokens } : {}),
    ...(output_tokens ? { output_tokens } : {}),
    ...(tokens ? { tokens } : {}),
    ...(usage_by_model ? { usage_by_model } : {}),
  };
}

function normalizeMail(value: unknown): LetterMail | null {
  const record = asRecord(value);
  const from = asText(record.from || record.src);
  const to = asText(record.to || record.dst);
  const text = asText(record.text || record.body);
  if (!from && !to && !text) {
    return null;
  }
  return { from, to, text };
}

function normalizeActivation(value: unknown): LetterActivation | null {
  const record = asRecord(value);
  const from = asText(record.from || record.src);
  const op = asText(record.op || record.kind);
  const to = asText(record.to || record.dst);
  const text = asText(record.text || record.body);
  const role = asText(record.role);
  if (!from && !op && !to && !text) {
    return null;
  }
  return { from, op, to, text, role };
}

export function normalizeLetterRuntime(raw: unknown): LetterRuntime {
  const record = asRecord(raw);
  const nodes = Array.isArray(record.nodes)
    ? record.nodes.map(normalizeNode).filter((node): node is LetterNode => Boolean(node))
    : [];
  const mail = Array.isArray(record.mail)
    ? record.mail.map(normalizeMail).filter((item): item is LetterMail => Boolean(item))
    : [];
  const activations = Array.isArray(record.activations)
    ? record.activations
        .map(normalizeActivation)
        .filter((item): item is LetterActivation => Boolean(item))
    : [];
  const nested = asRecord(record.runtime);
  const rawTrains = Object.keys(asRecord(record.trains)).length
    ? asRecord(record.trains)
    : asRecord(nested.trains);
  const trains: Record<string, LetterTrainItem[]> = {};
  for (const [key, rows] of Object.entries(rawTrains)) {
    const items = normalizeTrainItems(rows);
    if (items.length) {
      trains[asText(key)] = items;
    }
  }
  return {
    status: asText(record.status) || "idle",
    mode: asText(record.mode) || "single",
    nodes,
    mail,
    activations,
    ...(Object.keys(trains).length ? { trains } : {}),
    ...normalizeInboxMap(record.inbox_this_pulse, nested.inbox_this_pulse),
    ...normalizeInflight(record.inflight_tools, nested.inflight_tools),
  };
}

function normalizeTrainItems(rows: unknown): LetterTrainItem[] {
  if (!Array.isArray(rows)) {
    return [];
  }
  const items: LetterTrainItem[] = [];
  for (const row of rows) {
    const item = asRecord(row);
    const id = asText(item.id);
    if (!id) {
      continue;
    }
    items.push({
      id,
      kind: asText(item.kind) || "letter",
      ...(asText(item.from) ? { from: asText(item.from) } : {}),
      ...(asText(item.text) ? { text: asText(item.text) } : {}),
      ...(asText(item.name) ? { name: asText(item.name) } : {}),
    });
  }
  return items;
}

function normalizeInboxMap(
  primary: unknown,
  nested: unknown,
): Pick<LetterRuntime, "inbox_this_pulse"> {
  const raw = Object.keys(asRecord(primary)).length ? asRecord(primary) : asRecord(nested);
  const out: Record<string, LetterTrainItem[]> = {};
  for (const [key, rows] of Object.entries(raw)) {
    const items = normalizeTrainItems(rows);
    if (items.length) {
      out[asText(key)] = items;
    }
  }
  return Object.keys(out).length ? { inbox_this_pulse: out } : {};
}

function normalizeInflight(
  primary: unknown,
  nested: unknown,
): Pick<LetterRuntime, "inflight_tools"> {
  const rows = Array.isArray(primary) ? primary : Array.isArray(nested) ? nested : [];
  const tools: LetterInflightTool[] = [];
  for (const row of rows) {
    const item = asRecord(row);
    const call_id = asText(item.call_id);
    if (!call_id) {
      continue;
    }
    tools.push({
      call_id,
      node_id: asText(item.node_id),
      name: asText(item.name) || "tool",
      status: asText(item.status) || "running",
      ...(asText(item.args_summary) ? { args_summary: asText(item.args_summary) } : {}),
    });
  }
  return tools.length ? { inflight_tools: tools } : {};
}

export function mailFor(
  runtime: LetterRuntime,
  nodeId: string,
): { incoming: LetterMail[]; outgoing: LetterMail[] } {
  const id = String(nodeId || "").trim();
  return {
    incoming: runtime.mail.filter((item) => item.to === id),
    outgoing: runtime.mail.filter((item) => item.from === id),
  };
}

export type NodeTraffic = {
  index: number;
  dir: "in" | "out";
  op: string;
  from: string;
  to: string;
  text: string;
};

export function trafficFor(runtime: LetterRuntime, nodeId: string): NodeTraffic[] {
  const token = String(nodeId || "").trim();
  const rows: NodeTraffic[] = [];
  const seen = new Set<string>();
  const push = (item: { from: string; to: string; text: string; op: string }, index: number) => {
    if (item.from !== token && item.to !== token) {
      return;
    }
    const dir: "in" | "out" = item.from === token ? "out" : "in";
    const fingerprint = `${dir}|${item.from}|${item.to}|${item.op}|${item.text}`;
    if (seen.has(fingerprint)) {
      return;
    }
    seen.add(fingerprint);
    rows.push({
      index,
      dir,
      op: item.op,
      from: item.from,
      to: item.to,
      text: item.text,
    });
  };
  runtime.activations.forEach((item, index) => {
    push(item, index + 1);
  });
  runtime.mail.forEach((item, index) => {
    push({ ...item, op: "letter" }, runtime.activations.length + index + 1);
  });
  return rows;
}

export function nodeTokens(node: LetterNode | null | undefined): number {
  if (!node) {
    return 0;
  }
  const total = asCount(node.tokens);
  if (total > 0) {
    return total;
  }
  return asCount(node.input_tokens) + asCount(node.output_tokens);
}

export function totalTokens(runtime: LetterRuntime): number {
  return runtime.nodes.reduce((sum, node) => sum + nodeTokens(node), 0);
}

export function hasRecordedTokens(runtime: LetterRuntime): boolean {
  return totalTokens(runtime) > 0;
}

export function tokenPercent(part: number, total: number): number {
  if (total <= 0 || part <= 0) {
    return 0;
  }
  return Math.min(100, (part * 100) / total);
}

export function formatTokenCount(value: number): string {
  const n = Number.isFinite(value) ? Math.max(0, Math.round(value)) : 0;
  return n.toLocaleString();
}

export function formatTokenPercent(part: number, total: number): string {
  const pct = tokenPercent(part, total);
  if (pct <= 0) {
    return "0%";
  }
  if (pct < 1) {
    return "<1%";
  }
  return `${Math.round(pct)}%`;
}

export function formatNodeTokenShare(node: LetterNode, total: number): string {
  const used = nodeTokens(node);
  return `${formatTokenCount(used)} · ${formatTokenPercent(used, total)}`;
}

export function modelLabel(token: string | null | undefined): string {
  const value = String(token || "").trim();
  if (!value) {
    return "unknown";
  }
  const parts = value.split("/");
  return parts[parts.length - 1] || value;
}

export type TokenUsageRow = {
  id: string;
  label: string;
  model: string;
  tokens: number;
  input_tokens: number;
  output_tokens: number;
  percent: number;
};

function sortUsageRows(rows: TokenUsageRow[]): TokenUsageRow[] {
  return rows.sort((a, b) => b.tokens - a.tokens || a.id.localeCompare(b.id));
}

export function nodeTokenRows(runtime: LetterRuntime): TokenUsageRow[] {
  const total = totalTokens(runtime);
  if (total <= 0) {
    return [];
  }
  const rows: TokenUsageRow[] = [];
  for (const node of runtime.nodes) {
    if (node.role === "harness" && nodeTokens(node) <= 0) {
      continue;
    }
    const tokens = nodeTokens(node);
    rows.push({
      id: node.id,
      label: node.heading && node.heading !== node.id ? node.heading : node.id,
      model: node.model_token || "",
      tokens,
      input_tokens: asCount(node.input_tokens),
      output_tokens: asCount(node.output_tokens),
      percent: tokenPercent(tokens, total),
    });
  }
  return sortUsageRows(rows);
}

export function modelTokenRows(runtime: LetterRuntime): TokenUsageRow[] {
  const total = totalTokens(runtime);
  const buckets: Record<string, TokenUsageRow> = {};
  for (const node of runtime.nodes) {
    const byModel = node.usage_by_model;
    if (byModel && Object.keys(byModel).length) {
      for (const [token, usage] of Object.entries(byModel)) {
        const current = buckets[token] || {
          id: token,
          label: modelLabel(token),
          model: token,
          tokens: 0,
          input_tokens: 0,
          output_tokens: 0,
          percent: 0,
        };
        current.tokens += asCount(usage.tokens) || asCount(usage.input_tokens) + asCount(usage.output_tokens);
        current.input_tokens += asCount(usage.input_tokens);
        current.output_tokens += asCount(usage.output_tokens);
        buckets[token] = current;
      }
      continue;
    }
    const tokens = nodeTokens(node);
    if (tokens <= 0) {
      continue;
    }
    const token = node.model_token || "unknown";
    const current = buckets[token] || {
      id: token,
      label: modelLabel(token),
      model: token,
      tokens: 0,
      input_tokens: 0,
      output_tokens: 0,
      percent: 0,
    };
    current.tokens += tokens;
    current.input_tokens += asCount(node.input_tokens);
    current.output_tokens += asCount(node.output_tokens);
    buckets[token] = current;
  }
  return sortUsageRows(
    Object.values(buckets).map((row) => ({
      ...row,
      percent: tokenPercent(row.tokens, total),
    })),
  );
}
