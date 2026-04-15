"use client";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";
import type { ResponseInteractionCanvas } from "@/types/interaction";

import type {
  AttachmentKind,
  AttachmentTrigger,
  AttachedReference,
  CommandOption,
  Trigger,
} from "./queryBarTypes";

export const OPEN_CODE_BASE_URL = (process.env.NEXT_PUBLIC_OPENCODE_URL ?? "http://localhost:4096").trim().replace(/\/$/, "");
const SUPPORTED_ATTACHMENT_EXTENSIONS = new Set([
  "png", "jpg", "jpeg", "gif", "webp", "bmp", "svg",
  "txt", "md", "pdf", "docx", "csv",
  "py", "js", "jsx", "ts", "tsx", "mjs", "cjs",
  "java", "c", "cc", "cpp", "cxx", "h", "hpp",
  "go", "rs", "rb", "php", "swift", "kt", "kts", "cs",
  "sh", "bash", "zsh", "ps1", "sql",
  "html", "htm", "css", "scss", "sass", "less",
  "json", "xml", "yaml", "yml", "toml", "ini", "cfg", "conf",
]);
const SUPPORTED_ATTACHMENT_MIME_TYPES = new Set([
  "application/pdf",
  "application/json",
  "application/xml",
  "application/x-sh",
  "application/x-httpd-php",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/markdown",
  "text/csv",
  "text/x-python",
  "text/x-java-source",
  "text/x-c",
  "text/x-c++",
  "text/x-go",
  "text/x-rust",
  "text/x-ruby",
  "text/x-php",
  "text/x-swift",
  "text/x-kotlin",
  "text/x-shellscript",
  "text/x-script.python",
  "text/x-script.zsh",
  "text/css",
  "text/html",
  "text/xml",
]);

export const SUPPORTED_ATTACHMENT_ACCEPT = [
  "image/*",
  ".txt", ".md", ".pdf", ".docx", ".csv",
  ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
  ".java", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
  ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".kts", ".cs",
  ".sh", ".bash", ".zsh", ".ps1", ".sql",
  ".html", ".htm", ".css", ".scss", ".sass", ".less",
  ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
].join(",");

export const SUPPORTED_ATTACHMENT_NOTICE = "Supported files: images, text, markdown, PDF, DOCX, and common code/config files.";

export const HIDDEN_TOOL_IDS = new Set([
  "capture_viewport",
  "export_model",
  "generate_model",
  "get_model_info",
  "set_parameter",
  "suggest_param_fix",
  "suggest_parameter_fix",
]);

export const BUILTIN_SLASH_COMMANDS: CommandOption[] = [
  { name: "connect", description: JULIA_RUNTIME_COPY.connectRuntimeProvider },
  { name: "agents", description: "Open Forge and model settings." },
  { name: "compact", description: "Compact the current session." },
  { name: "details", description: "Toggle tool execution details." },
  { name: "followup", description: "Toggle the inline follow-up prompt." },
  { name: "governed", description: "Toggle governed task progress chips." },
  { name: "help", description: "Show the help dialog." },
  { name: "mcps", description: "Open MCP and command inventory." },
  { name: "models", description: "List available models." },
  { name: "new", description: "Start a new session." },
  { name: "redo", description: "Redo a previously undone message." },
  { name: "sessions", description: "List and switch between sessions." },
  { name: "share", description: "Share current session." },
  { name: "skills", description: JULIA_RUNTIME_COPY.runtimeSkills },
  { name: "status", description: JULIA_RUNTIME_COPY.runtimeInventory },
  { name: "themes", description: "List available themes." },
  { name: "thinking", description: "Toggle thinking/reasoning visibility." },
  { name: "undo", description: "Undo the last message in conversation." },
  { name: "unshare", description: "Unshare current session." },
];

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tagName = target.tagName.toLowerCase();
  return target.isContentEditable || tagName === "input" || tagName === "textarea" || tagName === "select";
}

export function shouldRedirectTyping(event: KeyboardEvent | globalThis.KeyboardEvent): boolean {
  const eventWithComposition = event as (KeyboardEvent | globalThis.KeyboardEvent) & {
    isComposing?: boolean;
  };
  if (eventWithComposition.isComposing || event.ctrlKey || event.metaKey || event.altKey) return false;
  if (event.key === "Escape" || event.key === "Tab" || event.key === "Enter") return false;
  return event.key.length === 1 || event.key === "Backspace" || event.key === "Delete";
}

export function buildOpenCodeUrl(path: string, params?: URLSearchParams): string {
  const query = params?.toString();
  return `${OPEN_CODE_BASE_URL}${path}${query ? `?${query}` : ""}`;
}

export function normalizeStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => String(item ?? "").trim())
    .filter((item) => item.length > 0);
}

export function normalizeCommandList(value: unknown): CommandOption[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === "string") {
        const token = item.trim().replace(/^\/+/, "");
        return token ? { name: token } : null;
      }
      if (typeof item !== "object" || item === null) return null;
      const candidate = item as { name?: unknown; description?: unknown };
      const name = String(candidate.name ?? "").trim().replace(/^\/+/, "");
      if (!name) return null;
      const description = String(candidate.description ?? "").trim();
      return {
        name,
        description: description || undefined,
      };
    })
    .filter((item): item is CommandOption => item !== null);
}

export function withTriggerPrefix(trigger: Trigger, value: string): string {
  const cleaned = String(value ?? "")
    .trim()
    .replace(/^[@#/]+/, "")
    .replace(/^\"|\"$/g, "")
    .trim();
  if (!cleaned) return trigger;
  if (trigger === "/") return `/${cleaned.replace(/^\/+/, "")}`;
  return /\s/.test(cleaned) ? `${trigger}"${cleaned}"` : `${trigger}${cleaned}`;
}

export function buildReferenceKey(trigger: AttachmentTrigger, token: string): string {
  return `${trigger}:${token}`;
}

export function createAttachedReference(
  trigger: AttachmentTrigger,
  kind: AttachmentKind,
  rawToken: string,
  label?: string,
  detail?: string,
): AttachedReference | null {
  const token = String(rawToken ?? "")
    .trim()
    .replace(/^[@#/]+/, "")
    .replace(/^\"|\"$/g, "")
    .trim();
  if (!token) return null;
  return {
    key: buildReferenceKey(trigger, token),
    trigger,
    kind,
    token,
    label: String(label ?? token).trim() || token,
    detail,
  };
}

export function dedupeReferences(references: AttachedReference[]): AttachedReference[] {
  const seen = new Set<string>();
  const deduped: AttachedReference[] = [];
  for (const reference of references) {
    if (seen.has(reference.key)) continue;
    seen.add(reference.key);
    deduped.push(reference);
  }
  return deduped;
}

export function extractMentionTokens(value: string): Array<{ trigger: AttachmentTrigger; token: string }> {
  const tokens: Array<{ trigger: AttachmentTrigger; token: string }> = [];
  const pattern = /(?:^|\s)([@#])(?:"([^"]+)"|([^\s]+))/g;
  for (const match of value.matchAll(pattern)) {
    const trigger = match[1] === "#" ? "#" : "@";
    const token = String(match[2] ?? match[3] ?? "").trim();
    if (!token) continue;
    tokens.push({ trigger, token });
  }
  return tokens;
}

export function rankMatches<T>(
  items: T[],
  fragment: string,
  getSearchTerms: (item: T) => string[],
  limit: number,
): T[] {
  const needle = fragment.trim().toLowerCase();
  if (!needle) {
    return items.slice(0, limit);
  }

  return items
    .map((item) => {
      const terms = getSearchTerms(item)
        .map((term) => String(term ?? "").trim().toLowerCase())
        .filter(Boolean);
      const score = terms.reduce((current, term) => {
        if (term.startsWith(needle)) return Math.max(current, 2);
        if (term.includes(needle)) return Math.max(current, 1);
        return current;
      }, 0);
      return { item, score, rank: terms[0] ?? "" };
    })
    .filter((entry) => entry.score > 0)
    .sort((left, right) => {
      if (right.score !== left.score) return right.score - left.score;
      return left.rank.localeCompare(right.rank);
    })
    .slice(0, limit)
    .map((entry) => entry.item);
}

export function mergeCommandOptions(options: CommandOption[]): CommandOption[] {
  const seen = new Set<string>();
  const merged: CommandOption[] = [];
  for (const option of options) {
    const name = option.name.trim().replace(/^\/+/, "");
    if (!name || seen.has(name)) continue;
    seen.add(name);
    merged.push({
      name,
      description: option.description,
    });
  }
  return merged;
}

export function compactRefLabel(value: string, fallback: string): string {
  const token = String(value ?? "").trim();
  if (!token) {
    return fallback;
  }
  const normalized = token.replace(/\\/g, "/");
  const segments = normalized.split("/").filter(Boolean);
  return segments[segments.length - 1] || token;
}

export function interactionPhaseLabel(activeInteraction?: ResponseInteractionCanvas | null): string {
  if (activeInteraction?.interaction_phase === "preflight") {
    return "Forge needs your go-ahead";
  }
  if (activeInteraction?.interaction_phase === "post_execution") {
    return "Here's where things stand";
  }
  return "Forge is waiting for your input";
}

export function isSupportedAttachmentFile(file: File): boolean {
  const token = file.name.trim().toLowerCase();
  const extension = token.includes(".") ? token.split(".").pop() ?? "" : "";
  if (SUPPORTED_ATTACHMENT_EXTENSIONS.has(extension)) return true;
  const mime = file.type.toLowerCase();
  if (!mime) return false;
  return mime.startsWith("image/") || mime.startsWith("text/") || SUPPORTED_ATTACHMENT_MIME_TYPES.has(mime);
}

export function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        resolve(reader.result);
        return;
      }
      reject(new Error("Failed to encode attachment."));
    };
    reader.onerror = () => {
      reject(reader.error ?? new Error("Failed to read attachment."));
    };
    reader.readAsDataURL(file);
  });
}
