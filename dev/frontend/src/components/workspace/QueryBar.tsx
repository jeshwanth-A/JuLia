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

import { sanitizeVisibleText } from "@/lib/publicText";
import { hasContextDragPayload, readContextDragPayload } from "./contextDrag";
import {
  QUERY_ATTACH_TOKEN_EVENT,
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
  WorkspaceContext,
} from "./WorkspaceEventContexts";
import { listRuntimeFiles, listTools, type RuntimeFileRecord } from "@/lib/api";
import type { ResponseInteractionCanvas } from "@/types/interaction";
import { QueryAttachments } from "@/components/workspace/queryBar/QueryAttachments";
import { QueryInteractionDock } from "@/components/workspace/queryBar/QueryInteractionDock";
import { QuerySuggestions } from "@/components/workspace/queryBar/QuerySuggestions";
import { QueryToolbar } from "@/components/workspace/queryBar/QueryToolbar";
import type {
  ActiveToken,
  AttachedReference,
  CommandOption,
  DockPreviewChip,
  DropNotice,
  PendingAttachment,
  QueryBarProps,
  SuggestionOption,
  Trigger,
} from "@/components/workspace/queryBar/queryBarTypes";
import {
  BUILTIN_SLASH_COMMANDS,
  HIDDEN_TOOL_IDS,
  OPEN_CODE_BASE_URL,
  SUPPORTED_ATTACHMENT_ACCEPT,
  SUPPORTED_ATTACHMENT_NOTICE,
  buildOpenCodeUrl,
  compactRefLabel,
  createAttachedReference,
  dedupeReferences,
  extractMentionTokens,
  fileToDataUrl,
  isEditableTarget,
  isSupportedAttachmentFile,
  mergeCommandOptions,
  normalizeCommandList,
  normalizeStringList,
  rankMatches,
  shouldRedirectTyping,
  withTriggerPrefix,
} from "@/components/workspace/queryBar/queryBarUtils";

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
  model = "openai/gpt-5",
  thinking = "medium",
  queryMode,
  executionMode,
  modelOptions = [],
  thinkingOptions = [],
  queryModeOptions = [],
  executionModeOptions = [],
  accessScopeOptions = [],
  memoryScopeOptions = [],
  accessScope,
  memoryScope,
  thinkingDisabled = false,
  onChangeMode,
  onChangeModel,
  onChangeThinking,
  onChangeQueryMode,
  onChangeExecutionMode,
  onChangeAccessScope,
  onChangeMemoryScope,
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
    void listTools({ projectId }, controller.signal)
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
  }, [projectId]);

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
    const isSlashCommand = baseValue.trimStart().startsWith("/");
    if (attachedReferences.length > 0) {
      const tokensStr = attachedReferences.map((reference) => withTriggerPrefix(reference.trigger, reference.token)).join(" ").trim();
      text = text ? `${text} ${tokensStr}` : tokensStr;
    }
    const references = dedupeReferences([
      ...resolveInlineReferences(baseValue.trim()),
      ...attachedReferences,
    ]);
    if ((!text && references.length === 0) || disabled || (submitDisabled && !isSlashCommand)) return;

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

  const isSlashSubmissionAllowed = value.trimStart().startsWith("/");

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
      {activeInteraction && dockInteraction ? (
        <QueryInteractionDock
          activeInteraction={activeInteraction}
          dockInteraction={dockInteraction}
          interactionExpanded={interactionExpanded}
          dockPreviewChips={dockPreviewChips}
          onToggleExpanded={() => setInteractionExpanded((current) => !current)}
          onPreviewClick={handleDockPreviewChipClick}
          onInteractionSubmit={onInteractionSubmit}
        />
      ) : null}
      <QueryToolbar
        inputId={inputId}
        showModeTabs={showModeTabs}
        mode={mode}
        showKeyboardHint={showKeyboardHint}
        accessScopeOptions={accessScopeOptions}
        memoryScopeOptions={memoryScopeOptions}
        queryModeOptions={queryModeOptions}
        executionModeOptions={executionModeOptions}
        accessScope={accessScope}
        memoryScope={memoryScope}
        queryMode={queryMode}
        executionMode={executionMode}
        thinkingValue={thinkingValue}
        visibleThinkingOptions={visibleThinkingOptions}
        model={model}
        modelOptions={modelOptions}
        thinkingDisabled={thinkingDisabled}
        onChangeMode={onChangeMode}
        onChangeAccessScope={onChangeAccessScope}
        onChangeMemoryScope={onChangeMemoryScope}
        onChangeQueryMode={onChangeQueryMode}
        onChangeExecutionMode={onChangeExecutionMode}
        onChangeThinking={onChangeThinking}
        onChangeModel={onChangeModel}
      />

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

        <div className="query-bar__main">
          <QueryAttachments
            references={attachedReferences}
            getTitle={(reference) => reference.detail || withTriggerPrefix(reference.trigger, reference.token)}
            onRemove={(reference) => {
              setAttachedReferences((current) => current.filter((entry) => entry.key !== reference.key));
              setPendingAttachments((current) => current.filter((entry) => entry.key !== reference.key));
            }}
          />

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
          className="enter-send-btn query-bar__send"
          disabled={
            disabled
            || (submitDisabled && !isSlashSubmissionAllowed)
            || (!value.trim() && attachedReferences.length === 0)
          }
          onClick={() => {
            void submit();
          }}
          title="Send (Enter)"
          type="button"
        >
          <span className="query-send-icon">-&gt;</span>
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

      {showSuggestions ? (
        <QuerySuggestions
          suggestions={suggestions}
          selectedIndex={selectedIndex}
          activeKey={activeSuggestion?.key}
          onSelect={applySuggestion}
          onHover={setSelectedIndex}
        />
      ) : null}

      {dropNotice && (
        <p className={`query-drop-notice query-drop-notice--${dropNotice.tone}`}>{dropNotice.text}</p>
      )}
    </div>
  );
}
