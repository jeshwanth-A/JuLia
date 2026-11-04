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
  if (!raw.trim() || raw.length > 8192) {
    return null;
  }
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") {
      return null;
    }
    const fields = parsed as Partial<ContextDragPayload>;
    const str = (value: unknown) =>
      typeof value === "string" && value.length <= 512 ? value.trim() : "";
    const fileId = str(fields.fileId);
    const fromSection =
      fields.fromSection === "tool"
        ? "tool"
        : fields.fromSection === "files" || fields.fromSection === "legacy-image"
          ? "files"
          : null;
    const name = str(fields.name);
    const kind = str(fields.kind);
    const modelId = str(fields.modelId);
    const token = str(fields.token);
    const label = str(fields.label);
    const detail = str(fields.detail);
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
  return decodeContextDragPayload(dataTransfer.getData(CONTEXT_FILE_DRAG_MIME));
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
  return types.includes(CONTEXT_FILE_DRAG_MIME);
}
