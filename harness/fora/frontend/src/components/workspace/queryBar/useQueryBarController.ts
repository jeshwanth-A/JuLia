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
  type DragEvent,
  type KeyboardEvent,
  type SyntheticEvent,
} from "react";

import { sanitizeVisibleText } from "@/lib/publicText";
import { hasContextDragPayload, readContextDragPayload } from "../contextDrag";
import {
  DRAWINGS_CHANGED_EVENT,
  QUERY_ATTACH_TOKEN_EVENT,
  WorkspaceContext,
} from "../WorkspaceEventContexts";
import {
  getDrawingPreviewBlob,
  listBuiltinSkills,
  listDrawings,
  listPlugins,
  listProjectWorkspaceFiles,
  listRuntimeFiles,
  listSkills,
  listTools,
  request,
  type DrawingRecord,
  type RuntimeFileRecord,
  type SkillRecord,
  type WorkspaceFileSummary,
} from "@/lib/api";
import { parseDrawingMention, scopeLabel } from "@/lib/drawings";
import type {
  ActiveToken,
  AttachedReference,
  CommandOption,
  DropNotice,
  PendingAttachment,
  QueryBarProps,
  SuggestionOption,
  Trigger,
} from "@/components/workspace/queryBar/queryBarTypes";
import {
  BUILTIN_SLASH_COMMANDS,
  HIDDEN_TOOL_IDS,
  IMMEDIATE_SLASH_COMMANDS,
  SUPPORTED_ATTACHMENT_NOTICE,
  createAttachedReference,
  dedupeReferences,
  extractMentionTokens,
  fileToDataUrl,
  isEditableTarget,
  isSupportedAttachmentFile,
  mergeCommandOptions,
  normalizeCommandList,
  normalizeQueryBarSlashCommand,
  normalizeStringList,
  parseSlashCommandText,
  isMentionablePlugin,
  rankMatches,
  shouldRedirectTyping,
  withTriggerPrefix,
} from "@/components/workspace/queryBar/queryBarUtils";
import {
  DEFAULT_QUERY_KEYBOARD_SHORTCUTS,
  isBrowserReservedShortcut,
  keyboardEventMatchesShortcut,
  loadQueryKeyboardShortcuts,
  normalizeKeyboardShortcut,
  saveQueryKeyboardShortcuts,
  type QueryKeyboardShortcutAction,
  type QueryKeyboardShortcuts,
} from "@/components/workspace/queryBar/queryKeyboardShortcuts";
import {
  readFavoriteModels,
  readMicButtonSettings,
  readModelThinkingDefaults,
  readQueryDefaultModel,
  readQueryDefaultThinking,
  readQueryLastUsedModel,
  readQueryLastUsedThinking,
  resolveAvailableDefault,
  nextFavoriteModel,
  thinkingDefaultForModel,
  writeFavoriteModels,
  writeQueryDefaultModel,
  writeQueryDefaultThinkingForModel,
} from "@/components/workspace/queryBar/queryDefaults";
import type { ForgeIrbCanvas } from "@/types/forgeIrb";

function shouldAutoExpandInteractionDock(canvas?: ForgeIrbCanvas | null): boolean {
  const status = String(canvas?.status ?? "").trim().toLowerCase();
  return (
    status === "blocked" ||
    status === "filled" ||
    status === "submitted" ||
    status === "paused" ||
    status === "nonstop_active"
  );
}

interface MentionableSkill {
  name: string;
  triggerDescription: string;
  source: "builtin" | "project";
}

/** Enabled project skills first (they override builtins), then unshadowed builtins. */
function mergeMentionableSkills(builtins: SkillRecord[], projectSkills: SkillRecord[]): MentionableSkill[] {
  const rows: MentionableSkill[] = [];
  const seen = new Set<string>();
  for (const skill of [...projectSkills, ...builtins]) {
    if (!skill.enabled) continue;
    const name = String(skill.name ?? "").trim();
    const key = name.toLowerCase();
    if (!name || !key || seen.has(key)) continue;
    seen.add(key);
    rows.push({
      name,
      triggerDescription: String(skill.trigger_description ?? "").trim(),
      source: skill.builtin ? "builtin" : "project",
    });
  }
  return rows;
}

export function useQueryBarController({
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
  controlPolicy,
  continuationMode,
  capabilitySelection = [],
  taskationMode,
  completeTimeoutSeconds,
  completeTimeoutOptions = [],
  autoCompactPercent,
  autoCompactPercentOptions = [],
  dontStop = false,
  selfRead = false,
  creatorContext = false,
  voiceReply = false,
  sttModel,
  sttModelOptions = [],
  ultimateLocked = false,
  maxToolHops,
  maxPulses,
  maxNodes,
  maxToolHopsOptions = [],
  maxPulsesOptions = [],
  maxNodesOptions = [],
  modelOptions = [],
  thinkingOptions = [],
  controlPolicyOptions = [],
  continuationModeOptions = [],
  capabilitySelectionOptions = [],
  taskationModeOptions = [],
  accessScopeOptions = [],
  memoryScopeOptions = [],
  accessScope,
  memoryScope,
  modelAvailability = {
    parent: [],
    child: [],
    parent_specializations: {},
    child_specializations: {},
  },
  thinkingDisabled = false,
  onChangeMode,
  onChangeModel,
  onChangeThinking,
  onChangeControlPolicy,
  onChangeContinuationMode,
  onChangeCapabilitySelection,
  onChangeTaskationMode,
  onChangeCompleteTimeoutSeconds,
  onChangeAutoCompactPercent,
  onChangeDontStop,
  onChangeSelfRead,
  onChangeCreatorContext,
  onChangeVoiceReply,
  onChangeSttModel,
  onChangeMaxToolHops,
  onChangeMaxPulses,
  onChangeMaxNodes,
  onChangeAccessScope,
  onChangeMemoryScope,
  onChangeModelAvailability,
  projectId,
  workspaceReady = true,
  showModeTabs = true,
  submitLabel,
  activeIrb,
  onIrbAction,
}: QueryBarProps) {
  const normalizedProjectId = String(projectId ?? "").trim() || null;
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
  const [interactionExpanded, setInteractionExpanded] = useState(() => shouldAutoExpandInteractionDock(activeIrb));
  const [modelOpenRequestKey, setModelOpenRequestKey] = useState(0);
  const [thinkingOpenRequestKey, setThinkingOpenRequestKey] = useState(0);
  const [micRequestKey, setMicRequestKey] = useState(0);
  const [voiceRequestKey, setVoiceRequestKey] = useState(0);
  const [persistedDefaultModel, setPersistedDefaultModel] = useState<string | null>(() => readQueryDefaultModel());
  const [persistedDefaultThinking, setPersistedDefaultThinking] = useState<string | null>(() => readQueryDefaultThinking());
  const [modelThinkingDefaults, setModelThinkingDefaults] = useState<Record<string, string>>(() => readModelThinkingDefaults());
  const [favoriteModels, setFavoriteModels] = useState<string[]>(() => readFavoriteModels());
  const [keyboardShortcuts, setKeyboardShortcutsState] = useState<QueryKeyboardShortcuts>(() => loadQueryKeyboardShortcuts());
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const commandsLoadedRef = useRef(false);
  const pendingAttachmentsRef = useRef<PendingAttachment[]>([]);
  const previousProjectIdRef = useRef<string | null>(normalizedProjectId);
  const appliedPersistedModelRef = useRef(false);
  const appliedPersistedThinkingRef = useRef(false);

  const [runtimeFiles, setRuntimeFiles] = useState<RuntimeFileRecord[]>([]);
  const [drawings, setDrawings] = useState<DrawingRecord[]>([]);
  const [tools, setTools] = useState<Array<{ id: string; name: string; description: string }>>([]);
  const [mentionableSkills, setMentionableSkills] = useState<MentionableSkill[]>([]);
  const [projectWorkspaceFiles, setProjectWorkspaceFiles] = useState<WorkspaceFileSummary[]>([]);
  const [plugins, setPlugins] = useState<Array<{ id: string; name: string; description: string }>>([]);
  const workspaceContext = useContext(WorkspaceContext);

  const resetComposer = useCallback(() => {
    setHistoryIndex(-1);
    setValue("");
    setCursorPosition(0);
    setAttachedReferences([]);
    setPendingAttachments([]);
    setSelectedIndex(0);
    setDropNotice(null);
    setDismissSuggestions(false);
  }, []);

  useEffect(() => {
    if (!workspaceReady || projectId === null) {
      setTools([]);
      return;
    }
    const controller = new AbortController();
    void listTools({ projectId }, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) {
          return;
        }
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
      .catch(() => {
        if (!controller.signal.aborted) {
          setTools([]);
        }
      });
    return () => controller.abort();
  }, [projectId, workspaceReady]);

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
    const controller = new AbortController();
    void (async () => {
      let builtins: SkillRecord[] = [];
      let projectSkills: SkillRecord[] = [];
      try {
        const payload = await listBuiltinSkills(controller.signal);
        builtins = Array.isArray(payload.skills) ? payload.skills : [];
      } catch {
        if (controller.signal.aborted) return;
      }
      if (projectId) {
        try {
          const payload = await listSkills({ projectId, enabledOnly: true }, controller.signal);
          projectSkills = Array.isArray(payload.skills) ? payload.skills : [];
        } catch {
          if (controller.signal.aborted) return;
        }
      }
      if (!controller.signal.aborted) {
        setMentionableSkills(mergeMentionableSkills(builtins, projectSkills));
      }
    })();
    return () => controller.abort();
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setProjectWorkspaceFiles([]);
      return;
    }
    const controller = new AbortController();
    void listProjectWorkspaceFiles({ projectId, limit: 100 }, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) {
          setProjectWorkspaceFiles(response.files);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setProjectWorkspaceFiles([]);
        }
      });
    return () => controller.abort();
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    void listPlugins(controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) {
          const rows = Array.isArray(response?.plugins) ? response.plugins : [];
          setPlugins(
            rows
              .filter((pkg) => isMentionablePlugin(pkg))
              .map((pkg) => ({
                id: pkg.id,
                name: pkg.name || pkg.id,
                description: pkg.description || "Plugin",
              })),
          );
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setPlugins([]);
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const load = () => {
      void listDrawings(undefined, controller.signal)
        .then((response) => {
          if (!controller.signal.aborted) {
            setDrawings(response.drawings ?? []);
          }
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setDrawings([]);
          }
        });
    };
    load();
    window.addEventListener(DRAWINGS_CHANGED_EVENT, load);
    return () => {
      controller.abort();
      window.removeEventListener(DRAWINGS_CHANGED_EVENT, load);
    };
  }, []);

  useEffect(() => {
    pendingAttachmentsRef.current = pendingAttachments;
  }, [pendingAttachments]);

  useEffect(() => {
    setInteractionExpanded(shouldAutoExpandInteractionDock(activeIrb));
  }, [activeIrb?.irb_id, activeIrb?.updated_at]);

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

  const attachSkillReference = useCallback((token: string, label?: string, detail?: string) => {
    const reference = createAttachedReference("@", "skill", token, label ?? token, detail ?? "Skill");
    if (!reference) return;
    attachReference(reference);
  }, [attachReference]);

  const attachPendingFile = useCallback((file: File, tokenOverride?: string, detail?: string) => {
    const reference = createAttachedReference("@", "file", tokenOverride ?? file.name, file.name, detail ?? "File");
    if (!reference) return;

    setPendingAttachments((current) => {
      if (current.some((entry) => entry.key === reference.key)) {
        return current;
      }
      return [...current, { key: reference.key, file }];
    });

    attachReference(reference);
  }, [attachReference]);

  const attachAudioRecording = useCallback(
    async (file: File, options?: { autoSend?: boolean }) => {
      attachPendingFile(file, undefined, "Audio");
      if (onAttach) {
        onAttach(file);
      }
      if (options?.autoSend && onSubmit) {
        try {
          const dataUrl = await fileToDataUrl(file);
          const currentText = value.trim();
          const messageParts: Array<{
            type: "text" | "file";
            text?: string;
            mime?: string;
            filename?: string;
            url?: string;
          }> = [];
          if (currentText) {
            messageParts.push({ type: "text", text: currentText });
          }
          messageParts.push({
            type: "file",
            mime: file.type || "audio/webm",
            filename: file.name,
            url: dataUrl,
          });
          const micSettings = readMicButtonSettings();
          onSubmit(
            JSON.stringify({
              text: currentText,
              parts: messageParts,
              references: [
                {
                  trigger: "@",
                  kind: "file",
                  token: file.name,
                  label: file.name,
                },
              ],
              voice_model: micSettings.voiceModel,
              voice_thinking: micSettings.voiceThinking,
              target_mode: micSettings.targetMode,
              fixed_session_title: micSettings.fixedSessionTitle,
            }),
          );
          resetComposer();
        } catch (error) {
          const message = error instanceof Error ? error.message : "Failed to send voice recording.";
          setDropNotice({ tone: "error", text: message });
        }
      }
    },
    [attachPendingFile, onAttach, onSubmit, resetComposer, value],
  );

  const attachPendingDrawing = useCallback((
    file: File | null,
    token: string,
    label?: string,
    detail?: string,
  ) => {
    const reference = createAttachedReference("@", "drawing", token, label ?? token, detail ?? "Drawing");
    if (!reference) return;
    if (file) {
      setPendingAttachments((current) => {
        if (current.some((entry) => entry.key === reference.key)) {
          return current;
        }
        return [...current, { key: reference.key, file }];
      });
    }
    attachReference(reference);
  }, [attachReference]);

  const attachDrawingPreview = useCallback(async (token: string, label?: string, detail?: string) => {
    const drawingId = parseDrawingMention(token);
    if (!drawingId) {
      attachPendingDrawing(null, token, label, detail);
      return;
    }
    try {
      const blob = await getDrawingPreviewBlob(drawingId);
      const file = new File([blob], `${label || drawingId}.png`, { type: "image/png" });
      attachPendingDrawing(file, token, label, detail);
    } catch {
      attachPendingDrawing(null, token, label, detail);
    }
  }, [attachPendingDrawing]);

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
    if (!enableOpenCodeAutocomplete) return;
    const controller = new AbortController();
    void (async () => {
      try {
        const payload = await request<unknown>("/api/runtime/opencode/command", {
          signal: controller.signal,
        });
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
          if (normalizedProjectId) {
            void listProjectWorkspaceFiles({ projectId: normalizedProjectId, query: fragment, limit: 5 }, controller.signal)
              .then((response) => {
                if (!controller.signal.aborted) {
                  setProjectWorkspaceFiles(response.files);
                }
              })
              .catch(() => {
                // Ignore autocomplete fetch errors to keep input responsive.
              });
          }
          if (searchFiles) {
            const payload = await searchFiles(fragment, true);
            if (!controller.signal.aborted) {
              setFiles(normalizeStringList(payload));
            }
            return;
          }
          if (!enableOpenCodeAutocomplete) {
            setFiles([]);
            return;
          }
          const params = new URLSearchParams({ query: fragment, limit: "16", dirs: "true" });
          const payload = await request<unknown>(`/api/runtime/opencode/find/file?${params.toString()}`, {
            signal: controller.signal,
          });
          setFiles(normalizeStringList(payload));
        } catch {
          // Ignore autocomplete fetch errors to keep input responsive.
        }
      })();
    }, 80);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [activeToken, enableOpenCodeAutocomplete, normalizedProjectId, searchFiles]);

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
        label?: unknown;
        detail?: unknown;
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
        if (detail.kind === "drawing") {
          attachPendingDrawing(
            detail.file,
            token || detail.file.name,
            String(detail.label ?? token ?? detail.file.name),
            String(detail.detail ?? "Drawing"),
          );
        } else {
          attachPendingFile(detail.file, token || undefined);
        }
        setDropNotice({ tone: "info", text: `Attached ${token || detail.file.name}.` });
        return;
      }

      const rawToken = String(detail?.token ?? detail?.fileName ?? "").trim();
      if (!rawToken) {
        return;
      }

      if (detail?.trigger === "#" || detail?.kind === "tool") {
        attachToolReference(rawToken, rawToken, "Tool");
      } else if (detail?.kind === "skill") {
        attachSkillReference(
          rawToken,
          String(detail?.label ?? rawToken),
          String(detail?.detail ?? "Skill"),
        );
      } else if (detail?.kind === "drawing" || parseDrawingMention(rawToken)) {
        void attachDrawingPreview(
          rawToken,
          String(detail?.label ?? rawToken),
          String(detail?.detail ?? "Drawing"),
        );
      } else {
        attachContextReference(rawToken);
      }
      setDropNotice({ tone: "info", text: `Attached ${rawToken}.` });
    };

    window.addEventListener(QUERY_ATTACH_TOKEN_EVENT, handleAttachTokenEvent as EventListener);
    return () => {
      window.removeEventListener(QUERY_ATTACH_TOKEN_EVENT, handleAttachTokenEvent as EventListener);
    };
  }, [attachContextReference, attachDrawingPreview, attachPendingDrawing, attachPendingFile, attachSkillReference, attachToolReference]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [activeToken?.trigger, activeToken?.query]);

  const suggestions = useMemo<SuggestionOption[]>(() => {
    if (!activeToken) return [];
    if (activeToken.trigger === "/") {
      const fragment = activeToken.query.trim().toLowerCase();
      const ranked = rankMatches(commands, fragment, (item) => [item.name, item.description ?? ""], commands.length);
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
      const matchedTools = rankMatches(tools, fragment, (tool) => [tool.id, tool.name, tool.description], 8);
      const matchedSkills = rankMatches(
        mentionableSkills,
        fragment,
        (skill) => [skill.name, skill.triggerDescription],
        6,
      );
      const matchedPlugins = rankMatches(
        plugins,
        fragment,
        (plugin) => [plugin.id, plugin.name, plugin.description],
        16,
      );

      const mergedHash: SuggestionOption[] = [];

      matchedTools.forEach((tool) => {
        mergedHash.push({
          key: `tool:${tool.id}`,
          value: withTriggerPrefix("#", tool.id),
          label: `#${tool.id}`,
          badge: "#tool",
          detail: tool.description || tool.name,
          section: "Tools",
          reference: createAttachedReference("#", "tool", tool.id, tool.name || tool.id, tool.description) ?? undefined,
        });
      });

      matchedSkills.forEach((skill) => {
        const sourceLabel = skill.source === "builtin" ? "built-in" : "project";
        const detail = [skill.triggerDescription, `(${sourceLabel})`].filter(Boolean).join(" ");
        mergedHash.push({
          key: `skill:${skill.name}`,
          value: withTriggerPrefix("#", skill.name),
          label: `#${skill.name}`,
          badge: "#skill",
          detail: detail || `(${sourceLabel})`,
          section: "Skills",
          reference: createAttachedReference("#", "skill", skill.name, skill.name, `${sourceLabel} skill`) ?? undefined,
        });
      });

      matchedPlugins.forEach((plugin) => {
        mergedHash.push({
          key: `plugin:${plugin.id}`,
          value: withTriggerPrefix("#", plugin.id),
          label: `#${plugin.id}`,
          badge: "#plugin",
          detail: plugin.description || plugin.name,
          section: "Plugins",
          reference: createAttachedReference("#", "plugin", plugin.id, plugin.name || plugin.id, plugin.description) ?? undefined,
        });
      });

      return mergedHash;
    }

    const fragment = activeToken.query.trim().toLowerCase();
    const matchedProjectFiles = rankMatches(
      projectWorkspaceFiles,
      fragment,
      (file) => [file.title, file.location],
      5,
      { fuzzy: true },
    );
    const matchedDrawings = rankMatches(
      drawings,
      fragment,
      (drawing) => [drawing.name, drawing.mention, drawing.id, drawing.scope, drawing.session_id ?? "", drawing.project_id ?? ""],
      8,
    );
    const matchedRuntimeFiles = rankMatches(
      runtimeFiles,
      fragment,
      (file) => [file.title, file.location, file.description, file.file_id],
      8,
      { fuzzy: true },
    );
    const matchedFiles = rankMatches(files, fragment, (file) => [file], 8, { fuzzy: true });

    const merged: SuggestionOption[] = [];

    matchedProjectFiles.forEach((file) => {
      const isDir = Boolean(file.is_dir || file.role === "directory" || file.location.endsWith("/"));
      merged.push({
        key: `project-file:${file.file_id || file.location}`,
        value: withTriggerPrefix("@", file.location),
        label: isDir ? file.location : (file.title || file.location),
        badge: isDir ? "@folder" : "@file",
        detail: isDir ? "Folder" : file.location,
        section: isDir ? "Folders" : "Project files",
        reference: createAttachedReference(
          "@",
          isDir ? "directory" : "file",
          file.location,
          isDir ? file.location : (file.title || file.location),
          isDir ? "Project folder" : "Project file",
        ) ?? undefined,
      });
    });

    matchedDrawings.forEach((drawing) => {
      const token = drawing.mention || `draw:${drawing.id}`;
      const scope = scopeLabel(drawing.scope);
      const detail = drawing.session_id
        ? `${scope} · ${drawing.session_id}`
        : drawing.focus_id
          ? `${scope} · ${drawing.focus_id}`
          : drawing.project_id
            ? `${scope} · ${drawing.project_id}`
            : scope;
      merged.push({
        key: `drawing:${drawing.id}`,
        value: withTriggerPrefix("@", token),
        label: drawing.name,
        badge: "@draw",
        detail,
        section: "Drawings",
        reference: createAttachedReference("@", "drawing", token, drawing.name, `${scope} drawing`) ?? undefined,
      });
    });

    matchedRuntimeFiles.forEach((file) => merged.push({
      key: `runtime-file:${file.file_id}`,
      value: withTriggerPrefix("@", file.location || file.file_id),
      label: file.title || file.location || file.file_id,
      badge: "@file",
      detail: file.location || file.file_id,
      section: "Runtime files",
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
  }, [activeToken, commands, drawings, files, mentionableSkills, plugins, projectWorkspaceFiles, runtimeFiles, tools]);

  const resolveInlineReferences = useCallback((text: string): AttachedReference[] => {
    const toolMap = new Map<string, { id: string; name: string; description: string }>();
    tools.forEach((tool) => {
      toolMap.set(tool.id.toLowerCase(), tool);
      toolMap.set(tool.name.toLowerCase(), tool);
    });
    const skillMap = new Map<string, MentionableSkill>();
    mentionableSkills.forEach((skill) => {
      skillMap.set(skill.name.toLowerCase(), skill);
    });
    const pluginMap = new Map<string, { id: string; name: string; description: string }>();
    plugins.forEach((plugin) => {
      pluginMap.set(plugin.id.toLowerCase(), plugin);
      pluginMap.set(plugin.name.toLowerCase(), plugin);
    });

    return dedupeReferences(
      extractMentionTokens(text).flatMap((entry) => {
        if (entry.trigger === "#") {
          const matchedTool = toolMap.get(entry.token.toLowerCase());
          if (matchedTool) {
            const reference = createAttachedReference("#", "tool", matchedTool.id, matchedTool.name || matchedTool.id, matchedTool.description);
            return reference ? [reference] : [];
          }
          const skill = skillMap.get(entry.token.toLowerCase());
          if (skill) {
            const sourceLabel = skill.source === "builtin" ? "built-in" : "project";
            const reference = createAttachedReference("#", "skill", skill.name, skill.name, `${sourceLabel} skill`);
            return reference ? [reference] : [];
          }
          const plugin = pluginMap.get(entry.token.toLowerCase());
          if (plugin) {
            const reference = createAttachedReference("#", "plugin", plugin.id, plugin.name || plugin.id, plugin.description);
            return reference ? [reference] : [];
          }
          const reference = createAttachedReference("#", "tool", entry.token, entry.token, "Tool");
          return reference ? [reference] : [];
        }

        const drawing = drawings.find((item) => {
          const token = entry.token.toLowerCase();
          return (
            item.mention.toLowerCase() === token
            || item.id.toLowerCase() === token
            || `draw:${item.id}`.toLowerCase() === token
          );
        });
        if (drawing || parseDrawingMention(entry.token)) {
          const token = drawing?.mention || entry.token;
          const reference = createAttachedReference(
            "@",
            "drawing",
            token,
            drawing?.name ?? entry.token,
            drawing ? `${scopeLabel(drawing.scope)} drawing` : "Drawing",
          );
          return reference ? [reference] : [];
        }

        const isDir = entry.token.endsWith("/");
        const reference = createAttachedReference(
          "@",
          isDir ? "directory" : "file",
          entry.token,
          entry.token,
          isDir ? "Folder" : "File",
        );
        return reference ? [reference] : [];
      }),
    );
  }, [drawings, mentionableSkills, plugins, tools]);

  const showSuggestions = Boolean(activeToken) && suggestions.length > 0 && !dismissSuggestions;
  const showKeyboardHint = !showSuggestions && !dropNotice;
  const activeSuggestion = showSuggestions
    ? suggestions[Math.max(0, Math.min(selectedIndex, suggestions.length - 1))]
    : null;
  const visibleThinkingOptions = thinkingOptions.length > 0
    ? thinkingOptions
    : (thinking ? [thinking] : ["default"]);
  const thinkingValue = thinking || visibleThinkingOptions[0] || "default";
  const defaultModelValue = resolveAvailableDefault(modelOptions, model, persistedDefaultModel);
  const defaultThinkingValue = resolveAvailableDefault(
    visibleThinkingOptions,
    thinkingValue,
    thinkingDefaultForModel(model, modelThinkingDefaults, persistedDefaultThinking),
  );

  useEffect(() => {
    if (!onChangeModel || modelOptions.length === 0) {
      return;
    }
    const storedDefault = readQueryLastUsedModel() || readQueryDefaultModel();
    setPersistedDefaultModel(storedDefault);
    if (!storedDefault) {
      appliedPersistedModelRef.current = true;
      return;
    }
    if (appliedPersistedModelRef.current || !modelOptions.includes(storedDefault)) {
      return;
    }
    appliedPersistedModelRef.current = true;
    if (storedDefault !== model) {
      onChangeModel(storedDefault);
    }
  }, [model, modelOptions, onChangeModel]);

  useEffect(() => {
    if (!onChangeThinking || thinkingOptions.length === 0) {
      return;
    }
    const storedDefault = readQueryLastUsedThinking()
      || thinkingDefaultForModel(model, modelThinkingDefaults, persistedDefaultThinking);
    if (!storedDefault) {
      appliedPersistedThinkingRef.current = true;
      return;
    }
    if (appliedPersistedThinkingRef.current || !visibleThinkingOptions.includes(storedDefault)) {
      return;
    }
    appliedPersistedThinkingRef.current = true;
    if (storedDefault !== thinkingValue) {
      onChangeThinking(storedDefault);
    }
  }, [model, modelThinkingDefaults, onChangeThinking, persistedDefaultThinking, thinkingOptions.length, thinkingValue, visibleThinkingOptions]);

  const applyModelSelection = useCallback((nextModel: string) => {
    const token = nextModel.trim();
    if (!token) {
      return;
    }
    onChangeModel?.(token);
    const storedThinking = thinkingDefaultForModel(token, modelThinkingDefaults, persistedDefaultThinking);
    if (storedThinking && !thinkingDisabled) {
      onChangeThinking?.(storedThinking);
    }
  }, [modelThinkingDefaults, onChangeModel, onChangeThinking, persistedDefaultThinking, thinkingDisabled]);

  const setDefaultModel = useCallback((nextModel: string) => {
    const token = nextModel.trim();
    if (!token) {
      return;
    }
    writeQueryDefaultModel(token);
    setPersistedDefaultModel(token);
    applyModelSelection(token);
  }, [applyModelSelection]);

  const setDefaultThinking = useCallback((nextThinking: string) => {
    const token = nextThinking.trim();
    if (!token || !model.trim()) {
      return;
    }
    const nextDefaults = writeQueryDefaultThinkingForModel(model, token);
    setModelThinkingDefaults(nextDefaults);
    setPersistedDefaultThinking(token);
    onChangeThinking?.(token);
  }, [model, onChangeThinking]);

  const handleToggleFavoriteModel = useCallback((nextModel: string) => {
    const token = nextModel.trim();
    if (!token) {
      return;
    }
    setFavoriteModels((current) => {
      const next = current.includes(token)
        ? current.filter((item) => item !== token)
        : [...current, token];
      writeFavoriteModels(next);
      return next;
    });
  }, []);

  const setKeyboardShortcut = useCallback((action: QueryKeyboardShortcutAction, shortcut: string) => {
    const normalized = normalizeKeyboardShortcut(shortcut);
    if (!normalized || isBrowserReservedShortcut(normalized)) return;
    setKeyboardShortcutsState((current) => {
      const next = { ...current, [action]: normalized };
      saveQueryKeyboardShortcuts(next);
      return next;
    });
  }, []);

  const resetKeyboardShortcuts = useCallback(() => {
    setKeyboardShortcutsState(DEFAULT_QUERY_KEYBOARD_SHORTCUTS);
    saveQueryKeyboardShortcuts(DEFAULT_QUERY_KEYBOARD_SHORTCUTS);
  }, []);

  const cycleThinkingLevel = useCallback((): boolean => {
    if (thinkingDisabled || !onChangeThinking || visibleThinkingOptions.length <= 1) {
      return false;
    }
    const currentIndex = visibleThinkingOptions.findIndex((option) => option === thinkingValue);
    const nextIndex = currentIndex >= 0 ? (currentIndex + 1) % visibleThinkingOptions.length : 0;
    const nextThinking = visibleThinkingOptions[nextIndex];
    if (!nextThinking) return false;
    onChangeThinking(nextThinking);
    return true;
  }, [onChangeThinking, thinkingDisabled, thinkingValue, visibleThinkingOptions]);

  const cycleFavoriteModels = useCallback((): boolean => {
    const nextModel = nextFavoriteModel(model, favoriteModels, modelOptions);
    if (!nextModel) {
      return false;
    }
    applyModelSelection(nextModel);
    return true;
  }, [applyModelSelection, favoriteModels, model, modelOptions]);

  useEffect(() => {
    if (disabled) return;
    const handleShortcutKeyDown = (event: globalThis.KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest("[data-query-shortcut-input='true']")) return;
      if (keyboardEventMatchesShortcut(event, keyboardShortcuts.cycleThinking)) {
        if (!cycleThinkingLevel()) return;
        event.preventDefault();
        event.stopPropagation();
        return;
      }
      if (keyboardEventMatchesShortcut(event, keyboardShortcuts.cycleFavoriteModels)) {
        if (!cycleFavoriteModels()) return;
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("keydown", handleShortcutKeyDown, true);
    return () => window.removeEventListener("keydown", handleShortcutKeyDown, true);
  }, [cycleFavoriteModels, cycleThinkingLevel, disabled, keyboardShortcuts.cycleFavoriteModels, keyboardShortcuts.cycleThinking]);

  useEffect(() => {
    if (showSuggestions) {
      const activeEl = document.querySelector('.query-cmd-chip--active');
      if (activeEl) {
        activeEl.scrollIntoView({ block: 'nearest' });
      }
    }
  }, [selectedIndex, showSuggestions]);

  const buildValueWithSuggestion = useCallback((option: SuggestionOption) => {
    if (!activeToken) return;
    const prefix = value.slice(0, activeToken.start);
    const suffix = value.slice(activeToken.end);
    const inserted = `${option.value} `;
    const nextValue = `${prefix}${inserted}${suffix}`;
    const nextCursor = prefix.length + inserted.length;
    return { nextValue, nextCursor };
  }, [activeToken, value]);

  const appendTranscript = useCallback((text: string) => {
    const cleaned = text.trim();
    if (!cleaned) return;
    setValue((current) => {
      const next = current && !current.endsWith(" ") && !current.endsWith("\n")
        ? `${current} ${cleaned}`
        : `${current}${cleaned}`;
      setCursorPosition(next.length);
      return next;
    });
    setSelectedIndex(0);
    setDismissSuggestions(false);
    setHistoryIndex(-1);
    if (dropNotice) setDropNotice(null);
    requestAnimationFrame(() => {
      const element = textareaRef.current;
      if (!element) return;
      element.focus();
      element.setSelectionRange(element.value.length, element.value.length);
    });
  }, [dropNotice]);

  useEffect(() => {
    if (previousProjectIdRef.current === normalizedProjectId) {
      return;
    }
    previousProjectIdRef.current = normalizedProjectId;
    resetComposer();
  }, [normalizedProjectId, resetComposer]);

  const handleLocalSlashCommand = useCallback((rawText: string): boolean => {
    const parsed = parseSlashCommandText(rawText);
    if (!parsed) return false;
    const alias = normalizeQueryBarSlashCommand(parsed.command);

    if (alias === "mic") {
      setMicRequestKey((current) => current + 1);
      return true;
    }

    if (alias === "voice") {
      setVoiceRequestKey((current) => current + 1);
      return true;
    }

    if (alias === "thinking") {
      const requestedThinking = parsed.args.trim().toLowerCase();
      if (requestedThinking && onChangeThinking && visibleThinkingOptions.length > 0) {
        const matchedThinking = visibleThinkingOptions.find((option) => option.trim().toLowerCase() === requestedThinking);
        if (matchedThinking) {
          onChangeThinking(matchedThinking);
          return true;
        }
      }
      setThinkingOpenRequestKey((current) => current + 1);
      return true;
    }

    if (alias !== "model") {
      return false;
    }

    const requestedModel = parsed.args.trim().toLowerCase();
    if (requestedModel && onChangeModel && modelOptions.length > 0) {
      const matchedModel = modelOptions.find((option) => {
        const token = option.trim().toLowerCase();
        return token === requestedModel || token.endsWith(`/${requestedModel}`) || token.includes(requestedModel);
      });
      if (matchedModel) {
        onChangeModel(matchedModel);
        return true;
      }
    }

    setModelOpenRequestKey((current) => current + 1);
    return true;
  }, [modelOptions, onChangeModel, onChangeThinking, visibleThinkingOptions]);

  const submit = useCallback(async (valueOverride?: string) => {
    const baseValue = valueOverride ?? value;
    let text = baseValue.trim();
    const isSlashCommand = Boolean(parseSlashCommandText(baseValue));
    if (attachedReferences.length > 0) {
      const tokensStr = attachedReferences.map((reference) => withTriggerPrefix(reference.trigger, reference.token)).join(" ").trim();
      text = text ? `${text} ${tokensStr}` : tokensStr;
    }
    const references = dedupeReferences([
      ...resolveInlineReferences(baseValue.trim()),
      ...attachedReferences,
    ]);
    if ((!text && references.length === 0) || disabled || (submitDisabled && !isSlashCommand)) return;

    if (isSlashCommand && handleLocalSlashCommand(baseValue)) {
      resetComposer();
      return;
    }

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
    resetComposer();
  }, [attachedReferences, disabled, handleLocalSlashCommand, onSubmit, pendingAttachmentsRef, resetComposer, resolveInlineReferences, submitDisabled, value]);

  const applySuggestion = useCallback((option: SuggestionOption) => {
    const next = buildValueWithSuggestion(option);
    if (!next) return;
    const { nextValue, nextCursor } = next;
    if (activeToken?.trigger === "/") {
      if (handleLocalSlashCommand(nextValue)) {
        resetComposer();
        return;
      }
      const parsed = parseSlashCommandText(nextValue);
      if (parsed) {
        const alias = normalizeQueryBarSlashCommand(parsed.command);
        if (IMMEDIATE_SLASH_COMMANDS.has(alias)) {
          resetComposer();
          void submit(nextValue);
          return;
        }
      }
    }
    setValue(nextValue);
    setCursorPosition(nextCursor);
    setDismissSuggestions(false);
    if (option.reference?.kind === "drawing") {
      void attachDrawingPreview(option.reference.token, option.reference.label, option.reference.detail);
    }
    requestAnimationFrame(() => {
      const element = textareaRef.current;
      if (!element) return;
      element.focus();
      element.setSelectionRange(nextCursor, nextCursor);
    });
  }, [activeToken?.trigger, attachDrawingPreview, buildValueWithSuggestion, handleLocalSlashCommand, resetComposer, submit]);

  const isSlashSubmissionAllowed = Boolean(parseSlashCommandText(value));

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
          event.stopPropagation();
          if (activeToken.trigger === "/" && activeToken.query.trim().length > 0) {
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
      event.stopPropagation();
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
      if (event.key === "Tab" && activeSuggestion && !event.shiftKey) {
        event.preventDefault();
        applySuggestion(activeSuggestion);
        return;
      }
    }
    if (event.key === "Tab" && !event.ctrlKey && !event.metaKey && !event.altKey) {
      if (onCycleAgent) {
        /* Tab toggles work mode: Build ↔ Plan */
        event.preventDefault();
        onCycleAgent(event.shiftKey ? "prev" : "next");
        return;
      }
    }
    if (showSuggestions) {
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
    onCycleAgent,
    restoreFromHistory,
    showSuggestions,
    submit,
    suggestions.length,
    value,
  ]);

  const handleDragLeave = useCallback((event: DragEvent<HTMLDivElement>) => {
    if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
    setIsDragOver(false);
  }, []);

  const handleDragOver = useCallback((event: DragEvent<HTMLDivElement>) => {
    const payload = readContextDragPayload(event.dataTransfer);
    const hasInternalDrag = hasContextDragPayload(event.dataTransfer);
    const hasFiles = event.dataTransfer.files.length > 0;
    if (!payload && !hasInternalDrag && !hasFiles) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setIsDragOver(true);
  }, []);

  const handleDrop = useCallback((event: DragEvent<HTMLDivElement>) => {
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
  }, [attachContextReference, attachFilesFromInput, attachToolReference]);

  const removeAttachedReference = useCallback((reference: AttachedReference) => {
    setAttachedReferences((current) => current.filter((entry) => entry.key !== reference.key));
    setPendingAttachments((current) => current.filter((entry) => entry.key !== reference.key));
  }, []);

  const handleTextChange = useCallback((event: ChangeEvent<HTMLTextAreaElement>) => {
    setValue(event.target.value);
    setCursorPosition(event.target.selectionStart ?? event.target.value.length);
    setSelectedIndex(0);
    setDismissSuggestions(false);
    setHistoryIndex(-1);
    if (dropNotice) setDropNotice(null);
  }, [dropNotice]);

  const handleCursorUpdate = useCallback((event: SyntheticEvent<HTMLTextAreaElement>) => {
    setCursorPosition(event.currentTarget.selectionStart ?? 0);
  }, []);

  const shellExpanded = showSuggestions || Boolean(dropNotice) || isDragOver;

  return {
    activeIrb,
    activeSuggestion,
    activeToken,
    applySuggestion,
    accessScope,
    accessScopeOptions,
    attachAudioRecording,
    attachedReferences,
    disabled,
    dropNotice,
    capabilitySelection,
    capabilitySelectionOptions,
    continuationMode,
    continuationModeOptions,
    fileInputRef,
    handleCursorUpdate,
    handleDragLeave,
    handleDragOver,
    handleDrop,
    handleFileSelect,
    handleKeyDown,
    handlePaste,
    handleTextChange,
    inputId,
    interactionExpanded,
    isDragOver,
    isSlashSubmissionAllowed,
    keyboardShortcuts,
    memoryScope,
    memoryScopeOptions,
    mode,
    model,
    modelOpenRequestKey: modelOpenRequestKey > 0 ? modelOpenRequestKey : undefined,
    defaultModelValue,
    thinkingOpenRequestKey: thinkingOpenRequestKey > 0 ? thinkingOpenRequestKey : undefined,
    micRequestKey,
    voiceRequestKey,
    defaultThinkingValue,
    favoriteModels,
    modelOptions,
    modelAvailability,
    onChangeAccessScope,
    onChangeCapabilitySelection,
    onChangeContinuationMode,
    onChangeControlPolicy,
    onChangeMemoryScope,
    onChangeMode,
    onChangeModel: applyModelSelection,
    onChangeModelAvailability,
    onChangeTaskationMode,
    onChangeCompleteTimeoutSeconds,
    onChangeThinking,
    onSetDefaultModel: setDefaultModel,
    onToggleFavoriteModel: handleToggleFavoriteModel,
    onSetDefaultThinking: setDefaultThinking,
    onDraw,
    onIrbAction,
    controlPolicy,
    controlPolicyOptions,
    taskationMode,
    taskationModeOptions,
    completeTimeoutSeconds,
    completeTimeoutOptions,
    autoCompactPercent,
    autoCompactPercentOptions,
    dontStop,
    selfRead,
    creatorContext,
    voiceReply,
    sttModel,
    sttModelOptions,
    ultimateLocked,
    maxToolHops,
    maxPulses,
    maxNodes,
    maxToolHopsOptions,
    maxPulsesOptions,
    maxNodesOptions,
    onChangeAutoCompactPercent,
    onChangeDontStop,
    onChangeSelfRead,
    onChangeCreatorContext,
    onChangeVoiceReply,
    onChangeSttModel,
    onChangeMaxToolHops,
    onChangeMaxPulses,
    onChangeMaxNodes,
    appendTranscript,
    removeAttachedReference,
    resetKeyboardShortcuts,
    selectedIndex,
    setInteractionExpanded,
    setSelectedIndex,
    setKeyboardShortcut,
    shellExpanded,
    showKeyboardHint,
    showModeTabs,
    showSuggestions,
    submit,
    submitLabel: submitLabel ?? (continuationMode === "nonstop" ? "Start Nonstop" : "Send query"),
    submitDisabled,
    suggestions,
    textareaRef,
    thinkingDisabled,
    thinkingValue,
    value,
    visibleThinkingOptions,
  };
}
