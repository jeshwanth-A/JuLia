import { normalizeForgeIrbCanvas, type ForgeIrbCanvas } from "@/types/forgeIrb";
import type { DisplayRecord } from "./agentChatHelpers";

export type SessionIrbChip = {
  key: string;
  label: string;
  irbId: string;
  canvas: ForgeIrbCanvas;
  messageId: string;
};

export function formatIrbChipLabel(index: number): string {
  const n = Number.isFinite(index) ? Math.max(0, Math.floor(index)) : 0;
  return `irb${String(n).padStart(2, "0")}`;
}

export function asSessionIrbCanvas(annotation: unknown): ForgeIrbCanvas | null {
  const normalized = normalizeForgeIrbCanvas(annotation);
  if (normalized) {
    return normalized;
  }
  if (!annotation || typeof annotation !== "object" || Array.isArray(annotation)) {
    return null;
  }
  const record = annotation as Record<string, unknown>;
  if (String(record.schema || "").trim() !== "forge_irb_v2") {
    return null;
  }
  const irbId = String(record.irb_id || "").trim();
  if (!irbId) {
    return null;
  }
  return {
    ...(record as unknown as ForgeIrbCanvas),
    schema: "forge_irb_v2",
    irb_id: irbId,
  };
}

export function collectSessionIrbs(records: DisplayRecord[]): SessionIrbChip[] {
  const chips: SessionIrbChip[] = [];
  const seen = new Set<string>();
  for (const record of records) {
    const annotations = Array.isArray(record.annotations) ? record.annotations : [];
    for (const annotation of annotations) {
      const canvas = asSessionIrbCanvas(annotation);
      if (!canvas) continue;
      const irbId = String(canvas.irb_id || "").trim();
      if (!irbId || seen.has(irbId)) continue;
      seen.add(irbId);
      const index = chips.length;
      chips.push({
        key: irbId,
        label: formatIrbChipLabel(index),
        irbId,
        canvas,
        messageId: String(record.id || ""),
      });
    }
  }
  return chips;
}

export function nextChipGesture(
  selectedId: string | null,
  clickedId: string,
): "scroll" | "overview" {
  const clicked = String(clickedId || "").trim();
  if (!clicked) return "scroll";
  return selectedId === clicked ? "overview" : "scroll";
}

export function sessionExportFilename(title: string, exportedAt: Date): string {
  const safe =
    String(title || "")
      .trim()
      .replace(/[^\w]+/g, "-")
      .replace(/-+/g, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 48) || "session";
  const day = Number.isFinite(exportedAt.getTime())
    ? exportedAt.toISOString().slice(0, 10)
    : "export";
  return `${safe}-${day}.md`;
}

export function irbDomId(label: string): string {
  return `irb-${String(label || "").trim()}`;
}

export function letterHumanContext(input: {
  runtimeId: string;
  canvas: { irb_id: string };
  action: { action_type?: string; label?: string };
  state: Record<string, unknown>;
  note?: string;
}): Record<string, unknown> {
  return {
    latest_kind: "human_answered",
    runtime_id: input.runtimeId,
    irb_id: input.canvas.irb_id,
    action_type: input.action.action_type || "continue",
    state: input.state,
    text: input.note || input.action.label || "answered",
  };
}

const BARE_IRB_ANSWERS = new Set(["", "answered", "continue", "submit", "submit edit", "ok"]);

/** The human's IRB answer in words: the picked option labels, not the button label. */
export function irbAnswerText(
  canvas: { blocks?: unknown[] } | null | undefined,
  state: { choices?: Record<string, unknown> } | Record<string, unknown> | null | undefined,
  fallback?: string,
): string {
  const said = String(fallback ?? "").trim();
  const choices = (state && typeof state === "object" && "choices" in state && state.choices
    && typeof state.choices === "object" ? state.choices : {}) as Record<string, unknown>;
  const labels = new Map<string, Map<string, string>>();
  for (const raw of Array.isArray(canvas?.blocks) ? canvas.blocks : []) {
    if (!raw || typeof raw !== "object") continue;
    const block = raw as { block_id?: unknown; state_key?: unknown; options?: unknown };
    const names = new Map<string, string>();
    for (const option of Array.isArray(block.options) ? block.options : []) {
      if (!option || typeof option !== "object") continue;
      const row = option as { value?: unknown; option_id?: unknown; label?: unknown };
      const value = String(row.value ?? row.option_id ?? "").trim();
      if (value) names.set(value, String(row.label ?? value));
    }
    const key = String(block.state_key || block.block_id || "");
    const leaf = key.startsWith("choices.") ? key.slice("choices.".length) : key;
    for (const token of [key, leaf, String(block.block_id || "")]) {
      if (token) labels.set(token, names);
    }
  }
  const picks: string[] = [];
  for (const [key, value] of Object.entries(choices)) {
    const values = (Array.isArray(value) ? value : [value]).map((item) => String(item ?? "").trim()).filter(Boolean);
    const names = labels.get(key);
    if (values.length) picks.push(values.map((item) => names?.get(item) ?? item).join(", "));
  }
  const picked = picks.join("; ");
  let answer = said;
  if (picked) {
    answer = BARE_IRB_ANSWERS.has(said.toLowerCase()) || said === picked
      ? picked
      : said.includes(picked) ? said : `${said} (picked: ${picked})`;
  }
  answer = answer || "answered";
  // The composer treats a leading "/" or "!" as a command; an answer never is.
  return /^[/!]/.test(answer) ? `Picked: ${answer}` : answer;
}
