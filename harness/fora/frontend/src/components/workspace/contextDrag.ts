export const CONTEXT_FILE_DRAG_MIME = "application/x-julia-context-file";

export type ContextDragSection = "files" | "tool";

export interface ContextDragPayload {
  fileId: string;
  fromSection: ContextDragSection;
  name: string;
  kind: string;
  modelId?: string;
  token?: string;
  label?: string;
  detail?: string;
}

export function encodeContextDragPayload(payload: ContextDragPayload): string {
  return JSON.stringify(payload);
}

export function decodeContextDragPayload(raw: string): ContextDragPayload | null {
  if (!raw.trim()) {
    return null;
  }
  try {
    const parsed = JSON.parse(raw) as Partial<ContextDragPayload>;
    const fileId = String(parsed.fileId ?? "").trim();
    const fromSection =
      parsed.fromSection === "tool"
        ? "tool"
        : parsed.fromSection === "files" || parsed.fromSection === "legacy-image"
          ? "files"
          : null;
    const name = String(parsed.name ?? "").trim();
    const kind = String(parsed.kind ?? "").trim();
    const modelId = typeof parsed.modelId === "string" ? parsed.modelId.trim() : "";
    const token = typeof parsed.token === "string" ? parsed.token.trim() : "";
    const label = typeof parsed.label === "string" ? parsed.label.trim() : "";
    const detail = typeof parsed.detail === "string" ? parsed.detail.trim() : "";
    if (!fileId || !fromSection || !name || !kind) {
      return null;
    }
    return {
      fileId,
      fromSection,
      name,
      kind,
      modelId: modelId || undefined,
      token: token || undefined,
      label: label || undefined,
      detail: detail || undefined,
    };
  } catch {
    return null;
  }
}

export function readContextDragPayload(dataTransfer: DataTransfer | null): ContextDragPayload | null {
  if (!dataTransfer) {
    return null;
  }
  const preferred = dataTransfer.getData(CONTEXT_FILE_DRAG_MIME);
  if (preferred) {
    return decodeContextDragPayload(preferred);
  }
  const fallback = dataTransfer.getData("text/plain");
  return decodeContextDragPayload(fallback);
}

export function hasContextDragPayload(dataTransfer: DataTransfer | null): boolean {
  if (!dataTransfer) {
    return false;
  }
  const typeList = dataTransfer.types;
  if (!typeList) {
    return false;
  }
  const types = Array.from(typeList);
  return types.includes(CONTEXT_FILE_DRAG_MIME) || types.includes("text/plain");
}
