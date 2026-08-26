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
