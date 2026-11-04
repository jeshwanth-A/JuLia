"use client";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";

import type {
  AttachmentKind,
  AttachmentTrigger,
  AttachedReference,
  CommandOption,
  Trigger,
} from "./queryBarTypes";

const SUPPORTED_ATTACHMENT_EXTENSIONS = new Set([
  "png", "jpg", "jpeg", "gif", "webp", "bmp", "svg",
  "wav", "wave", "mp3", "ogg", "webm", "m4a", "aac", "flac", "opus",
  "txt", "md", "pdf", "docx", "csv",
  "py", "js", "jsx", "ts", "tsx", "mjs", "cjs",
  "java", "c", "cc", "cpp", "cxx", "h", "hpp",
  "go", "rs", "rb", "php", "swift", "kt", "kts", "cs",
  "sh", "bash", "zsh", "ps1", "sql",
  "html", "htm", "css", "scss", "sass", "less",
  "json", "xml", "yaml", "yml", "toml", "ini", "cfg", "conf",
]);
const SUPPORTED_ATTACHMENT_MIME_TYPES = new Set([
  "audio/wav",
  "audio/wave",
  "audio/x-wav",
  "audio/mp3",
  "audio/mpeg",
  "audio/ogg",
  "audio/webm",
  "audio/m4a",
  "audio/x-m4a",
  "audio/aac",
  "audio/flac",
  "audio/opus",
  "audio/mp4",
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
  "audio/*",
  ".wav", ".mp3", ".ogg", ".webm", ".m4a", ".aac", ".flac",
  ".txt", ".md", ".pdf", ".docx", ".csv",
  ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
  ".java", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
  ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".kts", ".cs",
  ".sh", ".bash", ".zsh", ".ps1", ".sql",
  ".html", ".htm", ".css", ".scss", ".sass", ".less",
  ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
].join(",");

export const SUPPORTED_ATTACHMENT_NOTICE = "Supported files: images, audio (WAV, WebM, MP3, M4A, OGG), text, markdown, PDF, DOCX, and common code/config files.";

export const HIDDEN_TOOL_IDS = new Set([
  "capture_viewport",
  "export_model",
  "generate_model",
  "get_model_info",
  "set_parameter",
  "suggest_param_fix",
  "suggest_parameter_fix",
]);

/** Kernel plumbing (`base-*`) and presets are not user-facing #plugin mentions. */
export function isMentionablePlugin(pkg: {
  id?: string;
  type?: string;
  enabled?: boolean;
  installed?: boolean;
}): boolean {
  const id = String(pkg.id ?? "").trim();
  if (!id || id.startsWith("base-") || id.startsWith("preset-")) {
    return false;
  }
  if (String(pkg.type ?? "").trim().toLowerCase() === "preset") {
    return false;
  }
  if (pkg.enabled === false || pkg.installed === false) {
    return false;
  }
  return true;
}

export const HIDDEN_SLASH_COMMAND_NAMES = new Set([
  "agent",
  "agents",
  "connect",
  "details",
  "files",
  "followup",
  "governed",
  "help",
  "init",
  "programs",
  "provider",
  "providers",
  "review",
  "skills",
  "themes",
  "tools",
  "unshare",
  "views",
]);

export const BUILTIN_SLASH_COMMANDS: CommandOption[] = [
  { name: "model", description: "Open the composer model picker." },
  { name: "voice", description: "Start or stop direct voice recording into an audio attachment." },
  { name: "mic", description: "Start or stop speech-to-text transcription into the query box." },
  { name: "models", description: "Open the Models provider runtime panel." },
  { name: "forge", description: "Open Forge agent settings." },
  { name: "memory", description: "Open the Memory Manager." },
  { name: "compact", description: "Fold old tool work in this run. Also compacts memory." },
  { name: "show-steps", description: "Show or hide tool steps in chat. Off by default." },
  { name: "draw", description: "Open the drawing canvas." },
  { name: "mcps", description: "Open MCP and command inventory." },
  { name: "new", description: "Start a new session." },
  { name: "sessions", description: "Open the session overview." },
  { name: "settings", description: "Open workspace settings." },
  { name: "share", description: "Share current session." },
  { name: "status", description: JULIA_RUNTIME_COPY.runtimeInventory },
  { name: "thinking", description: "Open the model thinking level picker." },
  { name: "toggle-thinking", description: "Toggle transcript thinking visibility." },
  { name: "undo", description: "Undo the last message in conversation." },
  { name: "redo", description: "Redo the last message in conversation." },
  { name: "stop", description: "Stop the active task generation." },
];

export const IMMEDIATE_SLASH_COMMANDS = new Set([
  "new",
  "sessions",
  "settings",
  "draw",
  "forge",
  "memory",
  "compact",
  "show-steps",
  "toggle-thinking",
  "undo",
  "redo",
  "share",
  "unshare",
  "stop",
  "abort",
  "cancel",
]);

const QUERY_BAR_SLASH_ALIASES: Record<string, string> = {
  modelpicker: "model",
  modelselect: "model",
  abort: "stop",
  cancel: "stop",
  audio: "voice",
  record: "voice",
};

export function parseSlashCommandText(text: string): { command: string; args: string } | null {
  const value = text.trim();
  const match = value.match(/^\/\s*([^\s\n]+)([\s\S]*)$/);
  if (!match) return null;
  const command = String(match[1] ?? "").trim();
  if (!command) return null;
  let args = String(match[2] ?? "");
  if (args.startsWith(" ") || args.startsWith("\t")) {
    args = args.slice(1);
  }
  return { command, args };
}

export function normalizeQueryBarSlashCommand(command: string): string {
  const token = command.trim().toLowerCase();
  return Object.prototype.hasOwnProperty.call(QUERY_BAR_SLASH_ALIASES, token)
    ? QUERY_BAR_SLASH_ALIASES[token]
    : token;
}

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
        if (HIDDEN_SLASH_COMMAND_NAMES.has(token.toLowerCase())) return null;
        return token ? { name: token } : null;
      }
      if (typeof item !== "object" || item === null) return null;
      const candidate = item as { name?: unknown; description?: unknown };
      const name = String(candidate.name ?? "").trim().replace(/^\/+/, "");
      if (!name || HIDDEN_SLASH_COMMAND_NAMES.has(name.toLowerCase())) return null;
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
    .replace(trigger === "/" ? /^\/+/ : trigger === "@" ? /^@/ : /^#/, "")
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
    .replace(/^[@#]/, "")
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

function subsequenceMatchScore(haystack: string, needle: string): number {
  let hi = 0;
  let score = 0;
  let prev = -2;
  for (let i = 0; i < needle.length; i++) {
    const ch = needle[i];
    const found = haystack.indexOf(ch, hi);
    if (found === -1) return 0;
    score += found === prev + 1 ? 2 : 1;
    prev = found;
    hi = found + 1;
  }
  return score;
}

export function rankMatches<T>(
  items: T[],
  fragment: string,
  getSearchTerms: (item: T) => string[],
  limit: number,
  options?: { fuzzy?: boolean },
): T[] {
  const needle = fragment.trim().toLowerCase();
  if (!needle) {
    return items.slice(0, limit);
  }

  const allowFuzzy = options?.fuzzy ?? false;

  return items
    .map((item) => {
      const terms = getSearchTerms(item)
        .map((term) => String(term ?? "").trim().toLowerCase())
        .filter(Boolean);
      const score = terms.reduce((current, term) => {
        if (term.startsWith(needle)) return Math.max(current, 100);
        if (term.includes(needle)) return Math.max(current, 50);
        if (allowFuzzy) {
          const sub = subsequenceMatchScore(term, needle);
          if (sub > 0) return Math.max(current, sub);
        }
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
    const key = name.toLowerCase();
    if (!name || seen.has(key) || HIDDEN_SLASH_COMMAND_NAMES.has(key)) continue;
    seen.add(key);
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

export function isSupportedAttachmentFile(file: File): boolean {
  const token = file.name.trim().toLowerCase();
  const extension = token.includes(".") ? token.split(".").pop() ?? "" : "";
  if (SUPPORTED_ATTACHMENT_EXTENSIONS.has(extension)) return true;
  const mime = file.type.toLowerCase();
  if (!mime) return false;
  return mime.startsWith("image/") || mime.startsWith("audio/") || mime.startsWith("text/") || SUPPORTED_ATTACHMENT_MIME_TYPES.has(mime);
}

export function isAudioCapableModel(modelToken?: string | null): boolean {
  const token = String(modelToken ?? "").trim().toLowerCase();
  if (!token) return false;
  return (
    token.includes("gemini") ||
    token.includes("gpt-4o-audio") ||
    token.includes("gpt-4o-realtime") ||
    token.includes("audio")
  );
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
