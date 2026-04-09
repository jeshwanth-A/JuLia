"use client";

import {
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type ClipboardEvent,
  type KeyboardEvent,
} from "react";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { JULIA_RUNTIME_COPY, formatModelLabel } from "@/lib/juliaRuntime";
import { sanitizeVisibleText } from "@/lib/publicText";
import { hasContextDragPayload, readContextDragPayload } from "./contextDrag";
import {
  QUERY_ATTACH_TOKEN_EVENT,
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
  WorkspaceContext,
} from "./WorkspaceEventContexts";
import { listRuntimeFiles, listTools, type RuntimeFileRecord } from "@/lib/api";
import { ResponseInteractionView } from "./ResponseInteractionView";
import type { InteractionAction, ResponseInteractionCanvas } from "@/types/interaction";

const OPEN_CODE_BASE_URL = (process.env.NEXT_PUBLIC_OPENCODE_URL ?? "http://localhost:4096").trim().replace(/\/$/, "");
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

const SUPPORTED_ATTACHMENT_ACCEPT = [
  "image/*",
  ".txt", ".md", ".pdf", ".docx", ".csv",
  ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
  ".java", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
  ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".kts", ".cs",
  ".sh", ".bash", ".zsh", ".ps1", ".sql",
  ".html", ".htm", ".css", ".scss", ".sass", ".less",
  ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
].join(",");

const SUPPORTED_ATTACHMENT_NOTICE = "Supported files: images, text, markdown, PDF, DOCX, and common code/config files.";

const HIDDEN_TOOL_IDS = new Set([
  "capture_viewport",
  "export_model",
  "generate_model",
  "get_model_info",
  "set_parameter",
  "suggest_param_fix",
  "suggest_parameter_fix",
]);

type Trigger = "/" | "@" | "#";
type AttachmentTrigger = "@" | "#";
type AttachmentKind = "file" | "tool";

interface DropNotice {
  tone: "info" | "error";
  text: string;
}

interface PendingAttachment {
  key: string;
  file: File;
}

interface AttachedReference {
  key: string;
  trigger: AttachmentTrigger;
  kind: AttachmentKind;
  token: string;
  label: string;
  detail?: string;
}

interface CommandOption {
  name: string;
  description?: string;
}

const BUILTIN_SLASH_COMMANDS: CommandOption[] = [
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

interface ActiveToken {
  trigger: Trigger;
  query: string;
  start: number;
  end: number;
}

interface SuggestionOption {
  key: string;
  value: string;
  label: string;
  badge: string;
  detail?: string;
  reference?: AttachedReference;
}

interface DockPreviewChip {
  key: string;
  label: string;
  detail?: string;
  tone: "neutral" | "interactive";
  path?: string;
  programId?: string;
  eventName?: string;
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tagName = target.tagName.toLowerCase();
  return target.isContentEditable || tagName === "input" || tagName === "textarea" || tagName === "select";
}

function shouldRedirectTyping(event: KeyboardEvent | globalThis.KeyboardEvent): boolean {
  const eventWithComposition = event as (KeyboardEvent | globalThis.KeyboardEvent) & {
    isComposing?: boolean;
  };
  if (eventWithComposition.isComposing || event.ctrlKey || event.metaKey || event.altKey) return false;
  if (event.key === "Escape" || event.key === "Tab" || event.key === "Enter") return false;
  return event.key.length === 1 || event.key === "Backspace" || event.key === "Delete";
}

function buildOpenCodeUrl(path: string, params?: URLSearchParams): string {
  const query = params?.toString();
  return `${OPEN_CODE_BASE_URL}${path}${query ? `?${query}` : ""}`;
}

function normalizeStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => String(item ?? "").trim())
    .filter((item) => item.length > 0);
}

function normalizeCommandList(value: unknown): CommandOption[] {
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

function withTriggerPrefix(trigger: Trigger, value: string): string {
  const cleaned = String(value ?? "")
    .trim()
    .replace(/^[@#/]+/, "")
    .replace(/^\"|\"$/g, "")
    .trim();
  if (!cleaned) return trigger;
  if (trigger === "/") return `/${cleaned.replace(/^\/+/, "")}`;
  return /\s/.test(cleaned) ? `${trigger}"${cleaned}"` : `${trigger}${cleaned}`;
}

function buildReferenceKey(trigger: AttachmentTrigger, token: string): string {
  return `${trigger}:${token}`;
}

function createAttachedReference(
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

function dedupeReferences(references: AttachedReference[]): AttachedReference[] {
  const seen = new Set<string>();
  const deduped: AttachedReference[] = [];
  for (const reference of references) {
    if (seen.has(reference.key)) continue;
    seen.add(reference.key);
    deduped.push(reference);
  }
  return deduped;
}

function extractMentionTokens(value: string): Array<{ trigger: AttachmentTrigger; token: string }> {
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

function rankMatches<T>(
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

function mergeCommandOptions(options: CommandOption[]): CommandOption[] {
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

function compactRefLabel(value: string, fallback: string): string {
  const token = String(value ?? "").trim();
  if (!token) {
    return fallback;
  }
  const normalized = token.replace(/\\/g, "/");
  const segments = normalized.split("/").filter(Boolean);
  return segments[segments.length - 1] || token;
}

function interactionPhaseLabel(activeInteraction?: ResponseInteractionCanvas | null): string {
  if (activeInteraction?.interaction_phase === "preflight") {
    return "Forge needs your go-ahead";
  }
  if (activeInteraction?.interaction_phase === "post_execution") {
    return "Here's where things stand";
  }
  return "Forge is waiting for your input";
}

function isSupportedAttachmentFile(file: File): boolean {
  const token = file.name.trim().toLowerCase();
  const extension = token.includes(".") ? token.split(".").pop() ?? "" : "";
  if (SUPPORTED_ATTACHMENT_EXTENSIONS.has(extension)) return true;
  const mime = file.type.toLowerCase();
  if (!mime) return false;
  return mime.startsWith("image/") || mime.startsWith("text/") || SUPPORTED_ATTACHMENT_MIME_TYPES.has(mime);
}

function fileToDataUrl(file: File): Promise<string> {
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

interface QueryBarProps {
  disabled?: boolean;
  submitDisabled?: boolean;
  inputId?: string;
  onSubmit: (value: string) => void;
  onAttach?: (file: File) => void;
  onDraw?: () => void;
  onCycleAgent?: (direction: "next" | "prev") => void;
  searchFiles?: (query: string, includeDirectories?: boolean) => Promise<string[]>;
  enableOpenCodeAutocomplete?: boolean;
  mode?: string;
  model?: string;
  thinking?: string;
  queryMode?: string;
  executionMode?: string;
  modelOptions?: string[];
  thinkingOptions?: string[];
  queryModeOptions?: Array<{ label: string; value: string; description?: string }>;
  executionModeOptions?: Array<{ label: string; value: string; description?: string }>;
  thinkingDisabled?: boolean;
  onChangeMode?: (mode: string) => void;
  onChangeModel?: (model: string) => void;
  onChangeThinking?: (thinking: string) => void;
  onChangeQueryMode?: (mode: string) => void;
  onChangeExecutionMode?: (mode: string) => void;
  projectId?: string | null;
  showModeTabs?: boolean;
  activeInteraction?: ResponseInteractionCanvas | null;
  onInteractionSubmit?: (canvas: ResponseInteractionCanvas, action: InteractionAction, state: Record<string, unknown>) => void;
}

export function QueryBar({
  disabled = false,
  submitDisabled = false,
  inputId = "workspace-query-input",
  onSubmit,
  onAttach,
  onDraw,
  onCycleAgent,
  searchFiles,
  enableOpenCodeAutocomplete = true,
  mode = "build",
  model = "codex-lb/gpt-5.4",
  thinking = "medium",
  queryMode,
  executionMode,
  modelOptions = [],
  thinkingOptions = [],
  queryModeOptions = [],
  executionModeOptions = [],
  thinkingDisabled = false,
  onChangeMode,
  onChangeModel,
  onChangeThinking,
  onChangeQueryMode,
  onChangeExecutionMode,
  projectId,
  showModeTabs = true,
  activeInteraction,
  onInteractionSubmit,
}: QueryBarProps) {
  const [value, setValue] = useState("");
  const [cursorPosition, setCursorPosition] = useState(0);
  const [attachedReferences, setAttachedReferences] = useState<AttachedReference[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [isDragOver, setIsDragOver] = useState(false);
  const [dropNotice, setDropNotice] = useState<DropNotice | null>(null);
  const [dismissSuggestions, setDismissSuggestions] = useState(false);
  const [commands, setCommands] = useState<CommandOption[]>(BUILTIN_SLASH_COMMANDS);
  const [files, setFiles] = useState<string[]>([]);
  const [history, setHistory] = useState<string[]>([]);
  const [historyIndex, setHistoryIndex] = useState(-1);
  const [pendingAttachments, setPendingAttachments] = useState<PendingAttachment[]>([]);
  const [interactionExpanded, setInteractionExpanded] = useState(true);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const commandsLoadedRef = useRef(false);
  const pendingAttachmentsRef = useRef<PendingAttachment[]>([]);

  const [runtimeFiles, setRuntimeFiles] = useState<RuntimeFileRecord[]>([]);
  const [tools, setTools] = useState<Array<{ id: string; name: string; description: string }>>([]);
  const workspaceContext = useContext(WorkspaceContext);

  useEffect(() => {
    const controller = new AbortController();
    void listTools(controller.signal)
      .then((response) => {
        const rows = Array.isArray(response.tools) ? response.tools : [];
        setTools(
          rows
            .filter((tool) => Boolean(tool.enabled) && !HIDDEN_TOOL_IDS.has(tool.id))
            .map((tool) => ({
              id: tool.id,
              name: tool.name,
              description: tool.description,
            })),
        );
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!projectId) {
      setRuntimeFiles([]);
      return;
    }
    const controller = new AbortController();
    void listRuntimeFiles({ limit: 100, projectId }, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) {
          setRuntimeFiles(response.files ?? []);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setRuntimeFiles([]);
        }
      });
    return () => controller.abort();
  }, [projectId]);

  useEffect(() => {
    pendingAttachmentsRef.current = pendingAttachments;
  }, [pendingAttachments]);

  useEffect(() => {
    setInteractionExpanded(true);
  }, [activeInteraction?.canvas_id, activeInteraction?.updated_at]);

  useEffect(() => {
    if (!workspaceContext) {
      return;
    }
    return workspaceContext.registerAttachHandler(() => {
      fileInputRef.current?.click();
    });
  }, [workspaceContext]);

  const attachReference = useCallback((reference: AttachedReference) => {
    setAttachedReferences((current) => {
      if (current.some((entry) => entry.key === reference.key)) {
        return current;
      }
      return [...current, reference];
    });
  }, []);

  const attachContextReference = useCallback((token: string, label?: string, detail?: string) => {
    const reference = createAttachedReference("@", "file", token, label ?? token, detail ?? "File");
    if (!reference) return;
    attachReference(reference);
  }, [attachReference]);

  const attachToolReference = useCallback((token: string, label?: string, detail?: string) => {
    const reference = createAttachedReference("#", "tool", token, label ?? token, detail);
    if (!reference) return;
    attachReference(reference);
  }, [attachReference]);

  const attachPendingFile = useCallback((file: File, tokenOverride?: string) => {
    const reference = createAttachedReference("@", "file", tokenOverride ?? file.name, file.name, "File");
    if (!reference) return;

    setPendingAttachments((current) => {
      if (current.some((entry) => entry.key === reference.key)) {
        return current;
      }
      return [...current, { key: reference.key, file }];
    });

    attachReference(reference);
  }, [attachReference]);

  const attachFilesFromInput = useCallback((fileList: File[], source: "drop" | "paste" | "picker") => {
    if (fileList.length === 0) return;
    const accepted = fileList.filter(isSupportedAttachmentFile);
    const rejected = fileList.filter((file) => !isSupportedAttachmentFile(file));
    accepted.forEach((file) => {
      attachPendingFile(file);
      if (onAttach) {
        onAttach(file);
      }
    });
    if (accepted.length === 0 && rejected.length > 0) {
      setDropNotice({ tone: "error", text: `Unsupported file type: ${rejected[0].name}. ${SUPPORTED_ATTACHMENT_NOTICE}` });
      return;
    }
    if (rejected.length > 0) {
      setDropNotice({
        tone: "error",
        text: `Skipped ${rejected.length} unsupported file${rejected.length > 1 ? "s" : ""}. ${SUPPORTED_ATTACHMENT_NOTICE}`,
      });
      return;
    }
    if (accepted.length > 0) {
      const prefix = source === "paste" ? "Pasted" : source === "picker" ? "Attached" : "Dropped";
      setDropNotice({
        tone: "info",
        text: `${prefix} ${accepted.length} file reference${accepted.length > 1 ? "s" : ""}.`,
      });
    }
  }, [attachPendingFile, onAttach]);

  const activeToken = useMemo<ActiveToken | null>(() => {
    const cursor = Math.max(0, Math.min(cursorPosition, value.length));
    const left = value.slice(0, cursor);
    const match = left.match(/(?:^|\s)([\/@#][^\s]*)$/);
    if (!match) return null;
    const token = match[1];
    const trigger = token[0] as Trigger;
    const start = cursor - token.length;

    if (trigger === "/") {
      if (start !== 0) return null;
      if (!/^\/\S*$/.test(value.trim())) return null;
    }

    let end = cursor;
    while (end < value.length && !/\s/.test(value[end] ?? "")) {
      end += 1;
    }
    return {
      trigger,
      query: token.slice(1),
      start,
      end,
    };
  }, [cursorPosition, value]);

  useEffect(() => {
    if (!activeToken || activeToken.trigger !== "/" || commandsLoadedRef.current) return;
    if (!enableOpenCodeAutocomplete || !OPEN_CODE_BASE_URL) return;
    const controller = new AbortController();
    void (async () => {
      try {
        const response = await fetch(buildOpenCodeUrl("/command"), {
          method: "GET",
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) return;
        const payload = await response.json();
        setCommands(mergeCommandOptions([...BUILTIN_SLASH_COMMANDS, ...normalizeCommandList(payload)]));
        commandsLoadedRef.current = true;
      } catch {
        // Ignore autocomplete fetch errors to keep input responsive.
      }
    })();
    return () => controller.abort();
  }, [activeToken, enableOpenCodeAutocomplete]);

  useEffect(() => {
    if (!activeToken || activeToken.trigger !== "@") {
      setFiles([]);
      return;
    }
    const fragment = activeToken.query.trim();
    const controller = new AbortController();
    const timer = setTimeout(() => {
      void (async () => {
        try {
          if (searchFiles) {
            const payload = await searchFiles(fragment, true);
            if (!controller.signal.aborted) {
              setFiles(normalizeStringList(payload));
            }
            return;
          }
          if (!enableOpenCodeAutocomplete || !OPEN_CODE_BASE_URL) {
            setFiles([]);
            return;
          }
          const params = new URLSearchParams({ query: fragment, limit: "16", dirs: "true" });
          const response = await fetch(buildOpenCodeUrl("/find/file", params), {
            method: "GET",
            cache: "no-store",
            signal: controller.signal,
          });
          if (!response.ok) return;
          const payload = await response.json();
          setFiles(normalizeStringList(payload));
        } catch {
          // Ignore autocomplete fetch errors to keep input responsive.
        }
      })();
    }, 300);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [activeToken, enableOpenCodeAutocomplete, searchFiles]);

  useEffect(() => {
    if (!textareaRef.current) return;
    const element = textareaRef.current;
    element.style.height = "0px";
    element.style.height = `${Math.min(160, Math.max(48, element.scrollHeight))}px`;
  }, [value]);

  useEffect(() => {
    if (disabled) return;
    const element = textareaRef.current;
    if (!element) return;
    requestAnimationFrame(() => {
      if (!textareaRef.current) return;
      if (isEditableTarget(document.activeElement) && document.activeElement !== textareaRef.current) {
        return;
      }
      textareaRef.current.focus();
    });
  }, [disabled]);

  useEffect(() => {
    if (disabled) return;

    const handleWindowKeyDown = (event: globalThis.KeyboardEvent) => {
      if (!shouldRedirectTyping(event)) return;

      const element = textareaRef.current;
      if (!element) return;
      if (document.activeElement === element) return;
      if (isEditableTarget(event.target) || isEditableTarget(document.activeElement)) return;

      const rawStart = element.selectionStart ?? cursorPosition;
      const rawEnd = element.selectionEnd ?? rawStart;
      const start = Math.max(0, Math.min(rawStart, value.length));
      const end = Math.max(start, Math.min(rawEnd, value.length));

      let nextValue = value;
      let nextCursor = start;

      if (event.key === "Backspace") {
        if (start !== end) {
          nextValue = `${value.slice(0, start)}${value.slice(end)}`;
        } else if (start > 0) {
          nextValue = `${value.slice(0, start - 1)}${value.slice(end)}`;
          nextCursor = start - 1;
        } else {
          requestAnimationFrame(() => element.focus());
          return;
        }
      } else if (event.key === "Delete") {
        if (start !== end) {
          nextValue = `${value.slice(0, start)}${value.slice(end)}`;
        } else if (start < value.length) {
          nextValue = `${value.slice(0, start)}${value.slice(start + 1)}`;
        } else {
          requestAnimationFrame(() => element.focus());
          return;
        }
      } else {
        nextValue = `${value.slice(0, start)}${event.key}${value.slice(end)}`;
        nextCursor = start + event.key.length;
      }

      event.preventDefault();
      event.stopPropagation();
      setValue(nextValue);
      setCursorPosition(nextCursor);
      setSelectedIndex(0);
      setDismissSuggestions(false);
      setHistoryIndex(-1);
      if (dropNotice) setDropNotice(null);

      requestAnimationFrame(() => {
        const current = textareaRef.current;
        if (!current) return;
        current.focus();
        current.setSelectionRange(nextCursor, nextCursor);
      });
    };

    window.addEventListener("keydown", handleWindowKeyDown, true);
    return () => window.removeEventListener("keydown", handleWindowKeyDown, true);
  }, [cursorPosition, disabled, dropNotice, value]);

  useEffect(() => {
    const handleAttachTokenEvent = (event: Event) => {
      const detail = (event as CustomEvent<{
        token?: unknown;
        fileName?: unknown;
        file?: unknown;
        trigger?: unknown;
        kind?: unknown;
      }>).detail;
      if (detail?.file instanceof File) {
        if (!isSupportedAttachmentFile(detail.file)) {
          setDropNotice({
            tone: "error",
            text: `Unsupported file type: ${detail.file.name}. ${SUPPORTED_ATTACHMENT_NOTICE}`,
          });
          return;
        }
        const token = String(detail.token ?? detail.fileName ?? detail.file.name).trim();
        attachPendingFile(detail.file, token || undefined);
        setDropNotice({ tone: "info", text: `Attached ${token || detail.file.name}.` });
        return;
      }

      const rawToken = String(detail?.token ?? detail?.fileName ?? "").trim();
      if (!rawToken) {
        return;
      }

      if (detail?.trigger === "#" || detail?.kind === "tool") {
        attachToolReference(rawToken, rawToken, "Tool");
      } else {
        attachContextReference(rawToken);
      }
      setDropNotice({ tone: "info", text: `Attached ${rawToken}.` });
    };

    window.addEventListener(QUERY_ATTACH_TOKEN_EVENT, handleAttachTokenEvent as EventListener);
    return () => {
      window.removeEventListener(QUERY_ATTACH_TOKEN_EVENT, handleAttachTokenEvent as EventListener);
    };
  }, [attachContextReference, attachPendingFile, attachToolReference]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [activeToken?.trigger, activeToken?.query]);

  const suggestions = useMemo<SuggestionOption[]>(() => {
    if (!activeToken) return [];
    if (activeToken.trigger === "/") {
      const fragment = activeToken.query.trim().toLowerCase();
      const ranked = rankMatches(commands, fragment, (item) => [item.name, item.description ?? ""], 16);
      return ranked.map((item) => {
        const label = withTriggerPrefix("/", item.name);
        return {
          key: `command:${item.name}`,
          value: label,
          label,
          badge: "/",
          detail: item.description,
        };
      });
    }

    if (activeToken.trigger === "#") {
      const fragment = activeToken.query.trim().toLowerCase();
      return rankMatches(tools, fragment, (tool) => [tool.id, tool.name, tool.description], 12).map((tool) => ({
        key: `tool:${tool.id}`,
        value: withTriggerPrefix("#", tool.id),
        label: `#${tool.id}`,
        badge: "#tool",
        detail: tool.description || tool.name,
        reference: createAttachedReference("#", "tool", tool.id, tool.name || tool.id, tool.description) ?? undefined,
      }));
    }

    const fragment = activeToken.query.trim().toLowerCase();
    const matchedRuntimeFiles = rankMatches(
      runtimeFiles,
      fragment,
      (file) => [file.title, file.location, file.description, file.file_id],
      8,
    );
    const matchedFiles = rankMatches(files, fragment, (file) => [file], 8);

    const merged: SuggestionOption[] = [];

    matchedRuntimeFiles.forEach((file) => merged.push({
      key: `runtime-file:${file.file_id}`,
      value: withTriggerPrefix("@", file.location || file.file_id),
      label: file.title || file.location || file.file_id,
      badge: "@file",
      detail: file.location || file.file_id,
      reference: createAttachedReference("@", "file", file.location || file.file_id, file.title || file.location || file.file_id, "File") ?? undefined,
    }));

    matchedFiles.forEach((file) => merged.push({
      key: `file:${file}`,
      value: withTriggerPrefix("@", file),
      label: file,
      badge: "@file",
      detail: "File",
      reference: createAttachedReference("@", "file", file, file, "File") ?? undefined,
    }));

    return merged;
  }, [activeToken, commands, files, runtimeFiles, tools]);

  const resolveInlineReferences = useCallback((text: string): AttachedReference[] => {
    const toolMap = new Map<string, { id: string; name: string; description: string }>();
    tools.forEach((tool) => {
      toolMap.set(tool.id.toLowerCase(), tool);
      toolMap.set(tool.name.toLowerCase(), tool);
    });

    return dedupeReferences(
      extractMentionTokens(text).flatMap((entry) => {
        if (entry.trigger === "#") {
          const matchedTool = toolMap.get(entry.token.toLowerCase());
          const reference = matchedTool
            ? createAttachedReference("#", "tool", matchedTool.id, matchedTool.name || matchedTool.id, matchedTool.description)
            : createAttachedReference("#", "tool", entry.token, entry.token, "Tool");
          return reference ? [reference] : [];
        }

        const reference = createAttachedReference("@", "file", entry.token, entry.token, "File");
        return reference ? [reference] : [];
      }),
    );
  }, [tools]);

  const showSuggestions = Boolean(activeToken) && suggestions.length > 0 && !dismissSuggestions;
  const showKeyboardHint = !showSuggestions && !dropNotice;
  const activeSuggestion = showSuggestions
    ? suggestions[Math.max(0, Math.min(selectedIndex, suggestions.length - 1))]
    : null;
  const visibleThinkingOptions = thinkingOptions.length > 0
    ? thinkingOptions
    : (thinking ? [thinking] : ["default"]);
  const thinkingValue = thinking || visibleThinkingOptions[0] || "default";

  useEffect(() => {
    if (showSuggestions) {
      const activeEl = document.querySelector('.query-cmd-chip--active');
      if (activeEl) {
        activeEl.scrollIntoView({ block: 'nearest' });
      }
    }
  }, [selectedIndex, showSuggestions]);

  const dockInteraction = useMemo<ResponseInteractionCanvas | null>(() => {
    if (!activeInteraction) {
      return null;
    }
    const blocks = (activeInteraction.blocks || []).filter(
      (block) => block.block_type !== "file_preview" && block.block_type !== "program_preview",
    );
    return {
      ...activeInteraction,
      blocks,
    };
  }, [activeInteraction]);

  const dockPreviewChips = useMemo<DockPreviewChip[]>(() => {
    if (!activeInteraction) {
      return [];
    }

    const chips: DockPreviewChip[] = [];
    const responseBar = activeInteraction.response_bar;

    for (const ref of responseBar?.workspace_preview_refs || []) {
      chips.push({
        key: `workspace-preview:${ref}`,
        label: "Workspace preview",
        detail: compactRefLabel(ref, "preview"),
        tone: "neutral",
      });
    }
    for (const ref of responseBar?.saved_view_refs || []) {
      chips.push({
        key: `saved-view:${ref}`,
        label: "Saved view",
        detail: compactRefLabel(ref, "view"),
        tone: "neutral",
      });
    }
    for (const ref of responseBar?.viewport_preview_refs || []) {
      chips.push({
        key: `viewport-preview:${ref}`,
        label: "Preview",
        detail: compactRefLabel(ref, "preview"),
        tone: "neutral",
      });
    }

    for (const block of activeInteraction.blocks || []) {
      if (block.block_type === "file_preview") {
        const path = typeof block.metadata?.path === "string" ? block.metadata.path.trim() : "";
        chips.push({
          key: `file:${block.block_id}`,
          label: sanitizeVisibleText(block.label || "File"),
          detail: sanitizeVisibleText(block.description || compactRefLabel(path, path || "Open file")),
          tone: path ? "interactive" : "neutral",
          path: path || undefined,
          eventName: path ? RIC_OPEN_FILE_EVENT : undefined,
        });
      }
      if (block.block_type === "program_preview") {
        const path = typeof block.metadata?.path === "string" ? block.metadata.path.trim() : "";
        const programId = typeof block.metadata?.program_id === "string" ? block.metadata.program_id.trim() : "";
        chips.push({
          key: `program:${block.block_id}`,
          label: sanitizeVisibleText(block.label || "Program"),
          detail: sanitizeVisibleText(block.description || compactRefLabel(path, programId || "Run program")),
          tone: path || programId ? "interactive" : "neutral",
          path: path || undefined,
          programId: programId || undefined,
          eventName: path || programId ? RIC_RUN_PROGRAM_EVENT : undefined,
        });
      }
    }

    return chips;
  }, [activeInteraction]);

  const handleDockPreviewChipClick = useCallback((chip: DockPreviewChip) => {
    if (typeof window === "undefined" || !chip.eventName) {
      return;
    }
    window.dispatchEvent(new CustomEvent(chip.eventName, {
      detail: {
        path: chip.path,
        program_id: chip.programId,
      },
    }));
  }, []);

  const buildValueWithSuggestion = useCallback((option: SuggestionOption) => {
    if (!activeToken) return;
    const prefix = value.slice(0, activeToken.start);
    const suffix = value.slice(activeToken.end);
    const inserted = `${option.value} `;
    const nextValue = `${prefix}${inserted}${suffix}`;
    const nextCursor = prefix.length + inserted.length;
    return { nextValue, nextCursor };
  }, [activeToken, value]);

  const applySuggestion = useCallback((option: SuggestionOption) => {
    const next = buildValueWithSuggestion(option);
    if (!next) return;
    const { nextValue, nextCursor } = next;
    setValue(nextValue);
    setCursorPosition(nextCursor);
    setDismissSuggestions(false);
    requestAnimationFrame(() => {
      const element = textareaRef.current;
      if (!element) return;
      element.focus();
      element.setSelectionRange(nextCursor, nextCursor);
    });
  }, [buildValueWithSuggestion]);

  const submit = useCallback(async (valueOverride?: string) => {
    const baseValue = valueOverride ?? value;
    let text = baseValue.trim();
    if (attachedReferences.length > 0) {
      const tokensStr = attachedReferences.map((reference) => withTriggerPrefix(reference.trigger, reference.token)).join(" ").trim();
      text = text ? `${text} ${tokensStr}` : tokensStr;
    }
    const references = dedupeReferences([
      ...resolveInlineReferences(baseValue.trim()),
      ...attachedReferences,
    ]);
    if ((!text && references.length === 0) || disabled || submitDisabled) return;

    const pending = pendingAttachmentsRef.current;
    if (pending.length > 0 || references.length > 0) {
      const messageParts: Array<{ type: "text" | "file"; text?: string; mime?: string; filename?: string; url?: string }> = [];
      if (text) {
        messageParts.push({ type: "text", text });
      }

      try {
        for (const attachment of pending) {
          const file = attachment.file;
          const dataUrl = await fileToDataUrl(file);
          messageParts.push({
            type: "file",
            mime: file.type || "application/octet-stream",
            filename: file.name,
            url: dataUrl,
          });
        }
      } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to prepare file attachment.";
        setDropNotice({ tone: "error", text: message });
        return;
      }

      onSubmit(JSON.stringify({
        text,
        parts: messageParts,
        references: references.map((reference) => ({
          trigger: reference.trigger,
          kind: reference.kind,
          token: reference.token,
          label: reference.label,
        })),
      }));
    } else {
      onSubmit(text);
    }
    setHistory((prev) => {
      if (!text) return prev;
      if (prev[prev.length - 1] === text) return prev;
      return [...prev.slice(-49), text];
    });
    setHistoryIndex(-1);
    setValue("");
    setCursorPosition(0);
    setAttachedReferences([]);
    setPendingAttachments([]);
    setSelectedIndex(0);
    setDropNotice(null);
    setDismissSuggestions(false);
  }, [attachedReferences, disabled, onSubmit, pendingAttachmentsRef, resolveInlineReferences, submitDisabled, value]);

  const handleFileSelect = useCallback((event: ChangeEvent<HTMLInputElement>) => {
    const filesFromPicker = event.target.files;
    if (!filesFromPicker || filesFromPicker.length === 0) return;
    attachFilesFromInput([filesFromPicker[0]], "picker");
    event.target.value = "";
  }, [attachFilesFromInput]);

  const handlePaste = useCallback((event: ClipboardEvent<HTMLTextAreaElement>) => {
    const pastedFiles = Array.from(event.clipboardData?.files ?? []);
    if (pastedFiles.length === 0) return;
    event.preventDefault();
    attachFilesFromInput(pastedFiles, "paste");
  }, [attachFilesFromInput]);

  const restoreFromHistory = useCallback((nextValue: string, nextIndex: number) => {
    setHistoryIndex(nextIndex);
    setValue(nextValue);
    setCursorPosition(nextValue.length);
    setDismissSuggestions(false);
    requestAnimationFrame(() => {
      const element = textareaRef.current;
      if (!element) return;
      element.focus();
      element.setSelectionRange(nextValue.length, nextValue.length);
    });
  }, []);

  const handleKeyDown = useCallback((event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.ctrlKey) {
      if (activeSuggestion && showSuggestions && activeToken) {
        const currentToken = value.slice(activeToken.start, activeToken.end);
        if (currentToken !== activeSuggestion.value) {
          event.preventDefault();
          if (activeToken.trigger === "/") {
            const next = buildValueWithSuggestion(activeSuggestion);
            if (next) {
              void submit(next.nextValue);
              return;
            }
          }
          applySuggestion(activeSuggestion);
          return;
        }
      }
      event.preventDefault();
      void submit();
      return;
    }
    if (event.key === "Escape") {
      if (showSuggestions) {
        event.preventDefault();
        setDismissSuggestions(true);
        return;
      }
      if (value || attachedReferences.length > 0) {
        event.preventDefault();
        setValue("");
        setCursorPosition(0);
        setAttachedReferences([]);
        setPendingAttachments([]);
        setHistoryIndex(-1);
        setDropNotice(null);
      }
      return;
    }
    if (showSuggestions) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setSelectedIndex((current) => (current + 1) % suggestions.length);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setSelectedIndex((current) => (current - 1 + suggestions.length) % suggestions.length);
        return;
      }
      if (event.key === "Tab" && activeSuggestion) {
        event.preventDefault();
        applySuggestion(activeSuggestion);
      }
      return;
    }
    if (event.key === "Tab" && onCycleAgent && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      onCycleAgent(event.shiftKey ? "prev" : "next");
      return;
    }
    if (attachedReferences.length > 0 || value.trim().length > 0 || history.length === 0) {
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      const nextIndex = historyIndex < 0 ? history.length - 1 : Math.max(0, historyIndex - 1);
      const nextValue = history[nextIndex] ?? "";
      restoreFromHistory(nextValue, nextIndex);
      return;
    }
    if (event.key === "ArrowDown") {
      if (historyIndex < 0) return;
      event.preventDefault();
      const nextIndex = historyIndex + 1;
      if (nextIndex >= history.length) {
        restoreFromHistory("", -1);
        return;
      }
      const nextValue = history[nextIndex] ?? "";
      restoreFromHistory(nextValue, nextIndex);
    }
  }, [
    activeSuggestion,
    activeToken,
    applySuggestion,
    attachedReferences.length,
    buildValueWithSuggestion,
    history,
    historyIndex,
    restoreFromHistory,
    onCycleAgent,
    showSuggestions,
    submit,
    suggestions.length,
    value,
  ]);

  const shellExpanded = showSuggestions || Boolean(dropNotice) || isDragOver;

  return (
    <div className={`query-shell${shellExpanded ? " query-shell--expanded" : ""}${activeInteraction ? " query-shell--has-interaction" : ""}`}>
      {activeInteraction && dockInteraction && (
        <div className="query-shell__interaction-dock">
          <div className="query-shell__interaction-phase">
            <div className="query-shell__interaction-phase-status">
              <span className="query-shell__interaction-phase-dot" />
              <span className="query-shell__interaction-phase-label">
                {interactionPhaseLabel(activeInteraction)}
              </span>
            </div>
            <button
              type="button"
              className="query-shell__interaction-toggle"
              onClick={() => setInteractionExpanded((current) => !current)}
            >
              {interactionExpanded ? "Hide details" : "Show details"}
            </button>
          </div>
          {interactionExpanded ? (
            <ResponseInteractionView
              canvas={dockInteraction}
              onSubmit={(action, state) => onInteractionSubmit?.(activeInteraction, action, state)}
            />
          ) : null}
          {dockPreviewChips.length > 0 ? (
            <div className="query-shell__response-bar-chips">
              {dockPreviewChips.map((chip) =>
                chip.tone === "interactive" ? (
                  <button
                    key={chip.key}
                    type="button"
                    className="query-shell__preview-chip query-shell__preview-chip--interactive"
                    onClick={() => handleDockPreviewChipClick(chip)}
                    title={chip.detail || chip.label}
                  >
                    <span className="query-shell__preview-chip-label">{chip.label}</span>
                    {chip.detail ? <span className="query-shell__preview-chip-detail">{chip.detail}</span> : null}
                  </button>
                ) : (
                  <span key={chip.key} className="query-shell__preview-chip" title={chip.detail || chip.label}>
                    <span className="query-shell__preview-chip-label">{chip.label}</span>
                    {chip.detail ? <span className="query-shell__preview-chip-detail">{chip.detail}</span> : null}
                  </span>
                ),
              )}
            </div>
          ) : null}
        </div>
      )}
      {showKeyboardHint && (
        <div className="query-hint-text query-hint-text--fade" style={{ marginBottom: "6px", textAlign: "left", paddingLeft: "4px", fontSize: "0.7rem", opacity: 0.7, fontWeight: 500, letterSpacing: "0.02em" }}>
          <span style={{ marginRight: "6px" }}>Tab switches Build/Plan</span>·
          <span style={{ marginLeft: "6px", marginRight: "6px" }}>/ commands</span>·
          <span style={{ marginLeft: "6px", marginRight: "6px" }}>@ files</span>·
          <span style={{ marginLeft: "6px" }}># tools</span>
        </div>
      )}
      <div className="query-toolbar" style={{ paddingBottom: "4px" }}>
        {showModeTabs && (
          <div className="query-mode-tabs" role="tablist" aria-label="Agent mode">
            {[
              { id: "build", label: "Build" },
              { id: "plan", label: "Plan" },
            ].map((tab) => {
              const active = mode === tab.id;
              return (
                <button
                  key={tab.id}
                  aria-selected={active}
                  className={`query-mode-tab query-mode-tab--${tab.id}${active ? " query-mode-tab--active" : ""}`}
                  onClick={() => onChangeMode?.(tab.id)}
                  role="tab"
                  title={tab.label}
                  type="button"
                >
                  <span className="query-mode-tab__label">{tab.label}</span>
                </button>
              );
            })}
          </div>
        )}

        <div className="query-toolbar-controls">
          {queryModeOptions.length > 0 && (
            <label className="query-toolbar-field query-toolbar-field--mode">
              <span className="query-toolbar-label">Mode</span>
              <SearchableDropdown
                aria-label={`${inputId}-query-mode`}
                className="query-inline-select query-inline-select--compact"
                onValueChange={(value) => onChangeQueryMode?.(value)}
                value={queryMode}
                options={queryModeOptions}
                placeholder="Mode"
                preferUpward={true}
                showSearch={false}
              />
            </label>
          )}

          {executionModeOptions.length > 0 && (
            <label className="query-toolbar-field query-toolbar-field--tooling">
              <span className="query-toolbar-label">Tooling</span>
              <SearchableDropdown
                aria-label={`${inputId}-execution-mode`}
                className="query-inline-select query-inline-select--compact"
                onValueChange={(value) => onChangeExecutionMode?.(value)}
                value={executionMode}
                options={executionModeOptions}
                searchPlaceholder="Search..."
                placeholder="Tooling"
                preferUpward={true}
                showSearch={false}
              />
            </label>
          )}

          <label className="query-toolbar-field query-toolbar-field--model">
            <span className="query-toolbar-label">Model</span>
            <SearchableDropdown
              aria-label={`${inputId}-model`}
              className="query-inline-select"
              onValueChange={(value) => onChangeModel?.(value)}
              value={model}
              options={
                modelOptions.length === 0
                  ? []
                  : modelOptions.map((opt) => ({ label: formatModelLabel(opt), value: opt }))
              }
              searchPlaceholder="Search models..."
              placeholder="Select model"
              preferUpward={true}
            />
          </label>

          <label className="query-toolbar-field query-toolbar-field--thinking">
            <span className="query-toolbar-label">Thinking</span>
            <SearchableDropdown
              aria-label={`${inputId}-thinking-level`}
              className="query-inline-select query-inline-select--compact"
              onValueChange={(value) => onChangeThinking?.(value)}
              value={thinkingValue}
              options={visibleThinkingOptions.map((opt) => ({ label: opt, value: opt, disabled: thinkingDisabled }))}
              searchPlaceholder="Search levels..."
              placeholder="Level"
              preferUpward={true}
              showSearch={false}
            />
          </label>
        </div>
      </div>

      <div
        className={`query-bar query-bar--floating${isDragOver ? " query-bar--drag-over" : ""}`}
        onDragLeave={(event) => {
          if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
          setIsDragOver(false);
        }}
        onDragOver={(event) => {
          const payload = readContextDragPayload(event.dataTransfer);
          const hasInternalDrag = hasContextDragPayload(event.dataTransfer);
          const hasFiles = event.dataTransfer.files.length > 0;
          if (!payload && !hasInternalDrag && !hasFiles) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "copy";
          setIsDragOver(true);
        }}
        onDrop={(event) => {
          const payload = readContextDragPayload(event.dataTransfer);
          const droppedFiles = Array.from(event.dataTransfer.files ?? []);
          if (!payload && droppedFiles.length === 0) {
            event.preventDefault();
            setIsDragOver(false);
            return;
          }
          event.preventDefault();
          setIsDragOver(false);
          if (payload) {
            if (payload.fromSection === "tool") {
              attachToolReference(
                payload.token ?? payload.name,
                payload.label ?? payload.name,
                payload.detail || "Tool",
              );
            } else {
              attachContextReference(
                payload.token ?? payload.name,
                payload.label ?? payload.name,
                payload.detail || "File",
              );
            }
            setDropNotice({
              tone: "info",
              text: `Attached ${payload.label ?? payload.name}.`,
            });
            return;
          }
          attachFilesFromInput(droppedFiles, "drop");
        }}
        style={{ marginBottom: "8px" }}
      >
        {isDragOver && (
          <div className="query-drop-overlay" aria-hidden="true">
            Drop files or tools to attach
          </div>
        )}

        <button
          aria-label="Attach file"
          className="query-circle-btn"
          disabled={disabled}
          onClick={() => fileInputRef.current?.click()}
          title="Attach file"
          type="button"
        >
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 5v14" />
            <path d="M5 12h14" />
          </svg>
        </button>

        {onDraw && (
          <button
            aria-label="Open drawing tool"
            className="query-circle-btn"
            disabled={disabled}
            onClick={onDraw}
            title="Draw (/draw)"
            type="button"
          >
            <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 20h9" />
              <path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z" />
            </svg>
          </button>
        )}

        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 4 }}>
          {attachedReferences.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 4, paddingBottom: 4 }}>
              {attachedReferences.map((reference) => (
                <div
                  key={reference.key}
                  className="route-chip"
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 4,
                    fontSize: 11,
                    padding: "2px 6px",
                    background: "var(--app-bg-subtle)",
                  }}
                  title={reference.detail || withTriggerPrefix(reference.trigger, reference.token)}
                >
                  {reference.trigger}{reference.label}
                  <button
                    type="button"
                    onClick={() => {
                      setAttachedReferences((current) => current.filter((entry) => entry.key !== reference.key));
                      setPendingAttachments((current) => current.filter((entry) => entry.key !== reference.key));
                    }}
                    style={{
                      background: "none",
                      border: "none",
                      cursor: "pointer",
                      padding: 0,
                      margin: 0,
                      opacity: 0.6,
                      display: "flex",
                    }}
                  >
                    <svg suppressHydrationWarning width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M18 6L6 18M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              ))}
            </div>
          )}

          <textarea
            aria-label="Agent query input"
            autoFocus
            className="query-input query-input--floating"
            disabled={disabled}
            id={inputId}
            ref={textareaRef}
            onChange={(event) => {
              setValue(event.target.value);
              setCursorPosition(event.target.selectionStart ?? event.target.value.length);
              setSelectedIndex(0);
              setDismissSuggestions(false);
              setHistoryIndex(-1);
              if (dropNotice) setDropNotice(null);
            }}
            onClick={(event) => setCursorPosition(event.currentTarget.selectionStart ?? 0)}
            onKeyDown={handleKeyDown}
            onPaste={handlePaste}
            onSelect={(event) => setCursorPosition(event.currentTarget.selectionStart ?? 0)}
            placeholder={mode === "plan"
              ? "Declare intent to plan, review, or outline the next step..."
              : "Declare intent to build, fix, or refine something..."}
            rows={1}
            value={value}
          />
        </div>

          <button
            aria-label="Send query"
            className="enter-send-btn"
            disabled={disabled || submitDisabled || (!value.trim() && attachedReferences.length === 0)}
            onClick={() => {
              void submit();
            }}
          title="Send (Enter)"
          type="button"
        >
          <span style={{ fontFamily: "var(--font-mono)", fontWeight: "bold", fontSize: "1.1rem", display: "inline-block", transform: "translateY(-1px)" }}>-&gt;</span>
        </button>

        <input
          accept={SUPPORTED_ATTACHMENT_ACCEPT}
          ref={fileInputRef}
          multiple={false}
          onChange={handleFileSelect}
          style={{ display: "none" }}
          type="file"
        />
      </div>

      {showSuggestions && (
        <div className="query-commands">
          {suggestions.map((option, index) => {
            const selected = option.key === activeSuggestion?.key && index === selectedIndex;
            return (
              <button
                className={`query-cmd-chip${selected ? " query-cmd-chip--active" : ""}`}
                key={option.key}
                onClick={() => applySuggestion(option)}
                onMouseEnter={() => setSelectedIndex(index)}
                type="button"
              >
                <span className="query-cmd-chip__badge">{option.badge}</span>
                <span>{option.label}</span>
                {option.detail && <span className="query-cmd-chip__meta">{option.detail}</span>}
              </button>
            );
          })}
        </div>
      )}

      {dropNotice && (
        <p className={`query-drop-notice query-drop-notice--${dropNotice.tone}`}>{dropNotice.text}</p>
      )}
    </div>
  );
}
