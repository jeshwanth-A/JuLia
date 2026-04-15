"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  RIC_OPEN_FILE_EVENT,
  RIC_RUN_PROGRAM_EVENT,
  RUNTIME_FILES_CHANGED_EVENT,
  SETTINGS_CHANGED_EVENT,
  type SettingsChangedDetail,
  useAgentContext,
  useWorkspaceContext,
} from "./WorkspaceEventContexts";
import { QueryBar } from "./QueryBar";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";
import type { OpenCodePartInput } from "@/hooks/useOpenCode";
import { useAgent } from "@/hooks/useAgent";
import { MessageRenderer } from "./MessageRenderer";
import { PermissionDialog } from "./PermissionDialog";
import { DrawModal } from "./chat/DrawModal";
import { ProviderSetupDialog } from "./chat/ProviderSetupDialog";
import { useDrawModal } from "./chat/useDrawModal";
import { useChatKeyboardNav } from "./chat/useChatKeyboardNav";
import { FollowUpBar } from "./chat/FollowUpBar";
import {
  ACCESS_SCOPE_OPTIONS,
  AGENT_CYCLE_ORDER,
  EXECUTION_MODE_OPTIONS,
  MEMORY_SCOPE_OPTIONS,
  QUERY_MODE_OPTIONS,
  WEB_ONLY_COMMANDS,
  buildJuLiaAgentContext,
  buildJuliaToolError,
  buildJuliaToolOutput,
  buildSyntheticJuliaMessage,
  dataUrlToBase64,
  filterTranscriptAnnotations,
  formatDisplayTime,
  getMessageRoleClassName,
  getMessageRoleLabel,
  hasRenderableInteractionCanvas,
  looksLikeContinuationTurn,
  mapJuliaToolStatus,
  normalizeSlashCommand,
  parseSlashInput,
  parseStructuredQueryPayload,
  publishSettingsChanged,
  readExecutionMode,
  readQueryMode,
  readTaskRoutingHeadings,
  readWorkspacePreferences,
  resolveJuLiaModelSelection,
  toTimestampMs,
  type AccessScope,
  type AgentChatPanelProps,
  type DisplayRecord,
  type ExecutionMode,
  type MemoryScope,
  type ParsedQueryPayload,
  type QueryMode,
  type SavedChatMemoryEntry,
  type TaskRoutingHeading,
  type ThinkingDisplayMode,
} from "./chat/agentChatHelpers";
import { JULIA_RUNTIME_COPY, parseModelToken } from "@/lib/juliaRuntime";
import {
  applyResponseInteraction,
  createScopedMemoryRecord,
  createRuntimeFile,
  deleteScopedMemoryRecord,
  continueResponseInteraction,
  getSettings,
  listScopedMemoryRecords,
  listWorkItems,
  updateWorkItem,
  updateSettings,
  type WorkItemRecord,
} from "@/lib/api";
import { bindSessionToProject } from "@/lib/projectSessionBindings";
import type { InteractionAction, ResponseInteractionCanvas } from "@/types/interaction";
import { getErrorMessage } from "@/lib/utils";
import { useWorkspaceState } from "./WorkspaceStateContext";
import type { Part } from "@/types/opencode";
import { toast } from "@/lib/toast";
import { filterWorkItemsForProject } from "@/lib/workItemScope";
import { TaskBoard } from "./TaskBoard";



export function AgentChatPanel({
  overlayMode = false,
  isContextVisible: _isContextVisible = true,
  isSidebarVisible: _isSidebarVisible = true,
  onToggleChat: _onToggleChat,
  onToggleContext: _onToggleContext,
  onToggleSidebar: _onToggleSidebar,
  projectLoading = false,
  workspaceError = null,
}: AgentChatPanelProps) {
  void _isContextVisible;
  void _isSidebarVisible;
  void _onToggleChat;
  void _onToggleContext;
  void _onToggleSidebar;
  const { registerDrawHandler } = useAgentContext();
  const { registerSubmitHandler } = useWorkspaceContext();
  const {
    state: {
      currentProjectId,
      autoScrollEnabled,
    },
    setContextOpen,
    setInteractionFileRequest,
    setInteractionProgramRequest,
    setResourceSubTab,
    setSidebarOpen,
    setSidebarTab,
    setStoreOverlayOpen,
  } = useWorkspaceState();

  const [providerDialogDismissed, setProviderDialogDismissed] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [showReasoning, setShowReasoning] = useState(true);
  const [thinkingDisplay, setThinkingDisplay] = useState<ThinkingDisplayMode>("collapsible");
  const [showToolDetails, setShowToolDetails] = useState(true);
  const [governedProgressPreference, setGovernedProgressPreference] = useState(false);
  const [showFollowUpPrompt, setShowFollowUpPrompt] = useState(true);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("dynamic_both");
  const [accessScope, setAccessScope] = useState<AccessScope>("project");
  const [memoryScope, setMemoryScope] = useState<MemoryScope>("conversation");
  const [defaultQueryMode, setDefaultQueryMode] = useState<QueryMode>("forge_choose");
  const [taskRoutingHeadings, setTaskRoutingHeadings] = useState<TaskRoutingHeading[]>([]);
  const [taskWorkItems, setTaskWorkItems] = useState<WorkItemRecord[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [queryModeOverride, setQueryModeOverride] = useState<QueryMode | null>(null);
  const [activeInteraction, setActiveInteraction] = useState<ResponseInteractionCanvas | null>(null);
  const [savedChatMemoryEntries, setSavedChatMemoryEntries] = useState<SavedChatMemoryEntry[]>([]);

  /* Phase 5: track the most recent active canvas for continuation binding */
  const lastCanvasRef = useRef<ResponseInteractionCanvas | null>(null);

  const {
    state: opencode,
    sendCommand,
    sendShell,
    searchFiles,
    createSession,
    shareSession,
    unshareSession,
    summarizeSession,
    abortSession,
    revertSession,
    unrevertSession,
    setCurrentAgent,
    setCurrentModel,
    setCurrentVariant,
  } = useOpenCodeContext();

  const juliaAgent = useAgent({
    projectId: currentProjectId,
    sessionId: opencode.session?.id,
  });
  const selectedTaskModelToken = useMemo(
    () =>
      taskWorkItems.find((item) => item.work_item_id === selectedTaskId)?.task?.selected_model_token || "",
    [selectedTaskId, taskWorkItems],
  );
  const juliaModelSelection = useMemo(
    () => resolveJuLiaModelSelection(selectedTaskModelToken || opencode.currentModel || ""),
    [opencode.currentModel, selectedTaskModelToken],
  );
  const activeQueryMode = queryModeOverride ?? defaultQueryMode;
  const showGovernedProgress = governedProgressPreference;


  const displayRecords = useMemo<DisplayRecord[]>(() => {
    const stepsByQueryId = new Map<number, Part[]>();
    for (const record of juliaAgent.steps) {
      const parts = stepsByQueryId.get(record.queryId) || [];
      const calls = record.step.tool_calls || [];
      const obs = record.step.observations || [];
      const entryCount = Math.max(calls.length, obs.length, record.step.tool_name ? 1 : 0);
      for (let i = 0; i < entryCount; i++) {
        const call = calls[i] ?? calls[0];
        const currentObservation = obs[i];
        const toolName =
          call?.name ||
          currentObservation?.tool_name ||
          record.step.tool_name;
        if (!toolName) continue;
        const rawMetadata =
          record.step.metadata && typeof record.step.metadata === "object"
            ? record.step.metadata
            : undefined;
        const actionId =
          typeof rawMetadata?.action_id === "string" ? rawMetadata.action_id : undefined;
        const toolState = {
          status: currentObservation
            ? currentObservation.success
              ? "completed"
              : "error"
            : mapJuliaToolStatus(record.step.status ?? ""),
          input: call?.arguments || {},
          output: currentObservation
            ? currentObservation.result
            : buildJuliaToolOutput(record.step),
          error: currentObservation && !currentObservation.success
            ? currentObservation.error
            : buildJuliaToolError(record.step),
          ...(actionId ? { action_id: actionId } : {}),
          time: { start: Date.now(), end: Date.now() },
        } as Extract<Part, { type: "tool" }>["state"];
        parts.push({
          type: "tool",
          id: `${record.id}-tool-${i}`,
          callID: `${record.id}-tool-${i}`,
          sessionID: "julia-runtime",
          messageID: `julia-step-${record.queryId}`,
          tool: toolName,
          state: toolState,
          time: { start: Date.now(), end: Date.now() },
        } as Extract<Part, { type: "tool" }>);
      }
      stepsByQueryId.set(record.queryId, parts);
    }

    const consumedQueryIds = new Set<number>();
    const assistantQueryIds = new Set<number>();

    const juliaRecords = juliaAgent.messages
      .filter((entry) => entry.role !== "system")
      .map((entry) => {
        if (entry.role === "assistant") {
          assistantQueryIds.add(entry.queryId);
        }
        const extraParts = entry.role === "assistant" ? stepsByQueryId.get(entry.queryId) : undefined;
        if (extraParts && extraParts.length > 0) {
          consumedQueryIds.add(entry.queryId);
        }
        return buildSyntheticJuliaMessage(entry.id, entry.role, entry.text, toTimestampMs(entry.createdAt), entry.annotations, extraParts, "julia");
      });

    for (const [queryId, parts] of Array.from(stepsByQueryId.entries())) {
      if (!assistantQueryIds.has(queryId) && !consumedQueryIds.has(queryId)) {
        juliaRecords.push(buildSyntheticJuliaMessage(
          `julia-step-placeholder-${queryId}`,
          "assistant",
          "",
          Date.now(),
          undefined,
          parts,
          "julia",
        ));
      }
    }

    const openCodeRecords: DisplayRecord[] = opencode.messages.map((message) => ({
      id: message.id,
      createdAtMs: Number(message.time?.created ?? Date.now()),
      source: "opencode",
      message,
      parts: opencode.parts.get(message.id) || [],
    }));
    return [...juliaRecords, ...openCodeRecords].sort((left, right) => {
      if (left.createdAtMs === right.createdAtMs) {
        return left.id.localeCompare(right.id);
      }
      return left.createdAtMs - right.createdAtMs;
    });
  }, [juliaAgent.messages, juliaAgent.steps, opencode.messages, opencode.parts]);

  useEffect(() => {
    for (let index = juliaAgent.messages.length - 1; index >= 0; index -= 1) {
      const message = juliaAgent.messages[index];
      if (message?.role !== "assistant") {
        continue;
      }
      const annotations = message.annotations;
      if (!Array.isArray(annotations)) {
        setActiveInteraction(null);
        return;
      }
      const canvas = annotations.find(
        (annotation) =>
          typeof annotation === "object" &&
          annotation !== null &&
          !Array.isArray(annotation) &&
          annotation.schema === "response_interaction_v1",
      );
      setActiveInteraction(canvas ? (canvas as unknown as ResponseInteractionCanvas) : null);
      return;
    }
    setActiveInteraction(null);
  }, [juliaAgent.messages]);

  useEffect(() => {
    lastCanvasRef.current = activeInteraction;
  }, [activeInteraction]);

  useEffect(() => {
    const scopeToken = String(memoryScope || "conversation").trim().toLowerCase();
    const projectToken = String(currentProjectId || "").trim();
    const sessionToken = String(opencode.session?.id || "").trim();
    if (
      (scopeToken === "conversation" && !sessionToken) ||
      (scopeToken === "project" && !projectToken)
    ) {
      setSavedChatMemoryEntries([]);
      return;
    }
    const controller = new AbortController();
    void listScopedMemoryRecords(
      {
        scope: memoryScope,
        projectId: currentProjectId,
        sessionId: opencode.session?.id,
        includeInherited: false,
        limit: 100,
      },
      controller.signal,
    )
      .then((response) => {
        if (controller.signal.aborted) {
          return;
        }
        const rows = Array.isArray(response.records) ? response.records : [];
        setSavedChatMemoryEntries(
          rows.map((record) => ({
            id: record.id,
            messageId: String(record.anchor_message_id ?? "").trim(),
            text: record.text,
          })),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setSavedChatMemoryEntries([]);
        }
      });
    return () => controller.abort();
  }, [currentProjectId, memoryScope, opencode.session?.id]);
  const refreshTaskWorkItems = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await listWorkItems({ limit: 200, projectId: currentProjectId }, signal);
      if (signal?.aborted) {
        return;
      }
      setTaskWorkItems(response.work_items);
    } catch {
      if (!signal?.aborted) {
        setTaskWorkItems([]);
      }
    }
  }, [currentProjectId]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshTaskWorkItems(controller.signal);
    return () => controller.abort();
  }, [refreshTaskWorkItems, currentProjectId, opencode.session?.id, juliaAgent.messages]);

  const taskBoardItems = useMemo(
    () =>
      filterWorkItemsForProject(taskWorkItems, currentProjectId)
        .filter((item) => item.task?.is_task)
        .slice()
        .sort((left, right) =>
          String(right.updated_at || right.created_at).localeCompare(
            String(left.updated_at || left.created_at),
          ),
        ),
    [currentProjectId, taskWorkItems],
  );

  const selectedTask = useMemo(
    () =>
      taskBoardItems.find((item) => item.work_item_id === selectedTaskId) ??
      taskBoardItems[0] ??
      null,
    [selectedTaskId, taskBoardItems],
  );

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    if (!currentProjectId) {
      setSelectedTaskId(null);
      return;
    }
    const storageKey = `forge:selected-task:${currentProjectId}`;
    const persisted = window.sessionStorage.getItem(storageKey);
    if (persisted) {
      setSelectedTaskId(persisted);
    }
  }, [currentProjectId]);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    if (!currentProjectId) {
      return;
    }
    const storageKey = `forge:selected-task:${currentProjectId}`;
    if (selectedTask?.work_item_id) {
      window.sessionStorage.setItem(storageKey, selectedTask.work_item_id);
      return;
    }
    window.sessionStorage.removeItem(storageKey);
  }, [currentProjectId, selectedTask?.work_item_id]);

  useEffect(() => {
    if (selectedTaskId && taskBoardItems.some((item) => item.work_item_id === selectedTaskId)) {
      return;
    }
    setSelectedTaskId(taskBoardItems[0]?.work_item_id ?? null);
  }, [selectedTaskId, taskBoardItems]);

  const getSavedChatMemoryNotesForMessage = useCallback((messageId: string) => {
    return savedChatMemoryEntries
      .filter((entry) => entry.messageId === messageId)
      .map((entry) => entry.text);
  }, [savedChatMemoryEntries]);
  const chatMemoryNotes = useMemo(
    () => savedChatMemoryEntries.map((entry) => entry.text),
    [savedChatMemoryEntries],
  );

  useEffect(() => {
    const handleOpenFile = (event: Event) => {
      const detail = (event as CustomEvent<{ path?: unknown }>).detail;
      const path = String(detail?.path ?? "").trim();
      if (!path) {
        return;
      }
      setContextOpen(true);
      setResourceSubTab("files");
      setInteractionFileRequest({ path, requestId: Date.now() });
    };

    const handleRunProgram = (event: Event) => {
      const detail = (event as CustomEvent<{ path?: unknown; program_id?: unknown }>).detail;
      const path = String(detail?.path ?? "").trim();
      const programId = String(detail?.program_id ?? "").trim();
      if (!path && !programId) {
        return;
      }
      setContextOpen(true);
      setResourceSubTab("programs");
      setInteractionProgramRequest({
        path: path || null,
        programId: programId || null,
        requestId: Date.now(),
      });
    };

    window.addEventListener(RIC_OPEN_FILE_EVENT, handleOpenFile as EventListener);
    window.addEventListener(RIC_RUN_PROGRAM_EVENT, handleRunProgram as EventListener);
    return () => {
      window.removeEventListener(RIC_OPEN_FILE_EVENT, handleOpenFile as EventListener);
      window.removeEventListener(RIC_RUN_PROGRAM_EVENT, handleRunProgram as EventListener);
    };
  }, [setContextOpen, setInteractionFileRequest, setInteractionProgramRequest, setResourceSubTab]);

  const hasConversation = displayRecords.length > 0;
  const isGenerating = opencode.streaming || juliaAgent.isStreaming;
  const juliaError = submitError ?? juliaAgent.error;
  const activeError = juliaError ?? opencode.error;
  const modelOptions = useMemo(
    () => opencode.supportedModels.map((entry) => `${entry.providerID}/${entry.id}`),
    [opencode.supportedModels],
  );
  const defaultChatModel = useMemo(() => {
    if (modelOptions.includes(opencode.currentModel || "")) {
      return opencode.currentModel;
    }
    return modelOptions[0] ?? "";
  }, [modelOptions, opencode.currentModel]);
  const currentChatModel = selectedTask?.task?.selected_model_token || defaultChatModel;
  const thinkingOptions = useMemo(
    () =>
      Object.keys(
        (opencode.supportedModels.find((entry) => `${entry.providerID}/${entry.id}` === defaultChatModel) as
          | { variants?: Record<string, unknown> }
          | undefined)?.variants ?? {},
      ),
    [defaultChatModel, opencode.supportedModels],
  );
  const taskInteraction = useMemo(() => {
    if (!selectedTask) {
      return null;
    }
    const selectedTaskInteraction = selectedTask.response_interaction ?? null;
    if (activeInteraction?.work_item_id !== selectedTask.work_item_id) {
      return selectedTaskInteraction;
    }
    if (hasRenderableInteractionCanvas(activeInteraction)) {
      return activeInteraction;
    }
    return selectedTaskInteraction ?? activeInteraction;
  }, [activeInteraction, selectedTask]);
  const visibleInteraction = selectedTask ? taskInteraction : activeInteraction;

  const {
    showDrawModal,
    drawTarget,
    openDrawModal,
    closeDrawModal,
    drawCanvasRef,
    drawModalRef,
    drawCloseButtonRef,
    drawingRef,
    drawLastPointRef,
    clearDrawCanvas,
    attachDrawToQuery,
    drawLine,
  } = useDrawModal();

  const { focusedIndex, isFocusedMode, messageRefs, messagesEndRef, scrollContainerRef } = useChatKeyboardNav(
    displayRecords.map((record) => record.message),
    autoScrollEnabled,
  );

  useEffect(() => {
    return registerDrawHandler((target) => openDrawModal(target ?? "query"));
  }, [openDrawModal, registerDrawHandler]);

  const saveDrawToFiles = useCallback(() => {
    if (!currentProjectId) {
      toast.error("Select a project before saving drawings to Files.");
      return;
    }
    const canvas = drawCanvasRef.current;
    if (!canvas) return;
    canvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const file = new File([blob], `drawing-${Date.now()}.png`, { type: "image/png" });
        const dataUrl = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => {
            if (typeof reader.result === "string") {
              resolve(reader.result);
              return;
            }
            reject(new Error("Failed to encode drawing."));
          };
          reader.onerror = () => reject(reader.error ?? new Error("Failed to encode drawing."));
          reader.readAsDataURL(file);
        });
        const { mediaType, base64 } = dataUrlToBase64(dataUrl);
        await createRuntimeFile({
          project_id: currentProjectId,
          filename: file.name,
          title: file.name,
          source: "upload",
          source_tool_name: "draw_modal",
          content_base64: base64,
          media_type: mediaType,
        });
        window.dispatchEvent(
          new CustomEvent(RUNTIME_FILES_CHANGED_EVENT, {
            detail: { projectId: currentProjectId },
          }),
        );
        toast.success("Saved drawing to Files.");
        closeDrawModal();
      } catch (cause) {
        toast.error(getErrorMessage(cause, "Failed to save drawing to Files."));
      }
    }, "image/png");
  }, [closeDrawModal, currentProjectId, drawCanvasRef]);

  const applyWorkspacePreferences = useCallback((settings: unknown) => {
    const preferences = readWorkspacePreferences(settings);
    setShowReasoning(preferences.showReasoning);
    setThinkingDisplay(preferences.thinkingDisplay);
    setShowToolDetails(preferences.showToolDetails);
    setGovernedProgressPreference(preferences.showGovernedProgress);
    setShowFollowUpPrompt(preferences.showFollowUpPrompt);
    setExecutionMode(readExecutionMode(settings));
    setDefaultQueryMode(readQueryMode(settings));
    setTaskRoutingHeadings(readTaskRoutingHeadings(settings));
  }, []);

  const handleExecutionModeChange = useCallback(async (nextMode: ExecutionMode) => {
    const previousMode = executionMode;
    setExecutionMode(nextMode);
    try {
      const nextSettings = await updateSettings({
        plugin: {
          tools: {
            execution_mode: nextMode,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
    } catch (cause) {
      setExecutionMode(previousMode);
      toast.error(getErrorMessage(cause, "Failed to update execution mode."));
    }
  }, [applyWorkspacePreferences, executionMode]);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    const handleSettingsChanged = (event: Event) => {
      const detail = (event as CustomEvent<SettingsChangedDetail>).detail;
      if (detail?.settings) {
        applyWorkspacePreferences(detail.settings);
      }
    };

    void (async () => {
      try {
        const settings = await getSettings(controller.signal);
        if (!cancelled && !controller.signal.aborted) {
          applyWorkspacePreferences(settings);
        }
      } catch (cause) {
        if (!cancelled && !controller.signal.aborted) {
          console.warn("Failed to load reasoning display settings.", cause);
        }
      }
    })();

    window.addEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    return () => {
      cancelled = true;
      controller.abort();
      window.removeEventListener(SETTINGS_CHANGED_EVENT, handleSettingsChanged);
    };
  }, [applyWorkspacePreferences]);

  const openSettingsTab = useCallback(() => {
    setContextOpen(true);
    setResourceSubTab("agent");
  }, [setContextOpen, setResourceSubTab]);

  const openViewsTab = useCallback(() => {
    setContextOpen(true);
    setResourceSubTab("views");
  }, [setContextOpen, setResourceSubTab]);

  const openSessionsPanel = useCallback(() => {
    setSidebarOpen(true);
    setSidebarTab("sessions");
  }, [setSidebarOpen, setSidebarTab]);

  const openStoreOverlay = useCallback(() => {
    setStoreOverlayOpen(true);
  }, [setStoreOverlayOpen]);

  useEffect(() => {
    if (opencode.supportedModels.length > 0) {
      setProviderDialogDismissed(false);
    }
  }, [opencode.supportedModels.length]);

  const cycleAgent = useCallback((direction: "next" | "prev") => {
    const available = AGENT_CYCLE_ORDER.filter((name) => opencode.agents.some((agent) => agent.name === name));
    const pool = available.length > 0 ? available : AGENT_CYCLE_ORDER;
    const currentIndex = pool.indexOf((opencode.currentAgent as (typeof pool)[number]) || "build");
    const from = currentIndex === -1 ? 0 : currentIndex;
    const delta = direction === "next" ? 1 : -1;
    const next = (from + delta + pool.length) % pool.length;
    setCurrentAgent(pool[next]);
  }, [opencode.agents, opencode.currentAgent, setCurrentAgent]);

  const handleSlashCommand = useCallback(async (rawText: string, parsedPayload?: ParsedQueryPayload | null) => {
    const parsed = parseSlashInput(rawText);
    if (!parsed) return false;

    const alias = normalizeSlashCommand(parsed.command);
    const fileParts =
      parsedPayload?.parts?.filter((part): part is Extract<OpenCodePartInput, { type: "file" }> => part.type === "file") ?? [];

    if (alias === "new") {
      const created = await createSession();
      if (currentProjectId) {
        bindSessionToProject(currentProjectId, created.id);
      }
      return true;
    }
    if (alias === "undo") {
      await revertSession();
      return true;
    }
    if (alias === "redo") {
      await unrevertSession();
      return true;
    }
    if (alias === "share") {
      await shareSession();
      return true;
    }
    if (alias === "unshare") {
      await unshareSession();
      return true;
    }
    if (alias === "compact") {
      const model = parseModelToken(opencode.currentModel);
      if (!model) {
        setSubmitError("Select a model first to run /compact.");
        return true;
      }
      await summarizeSession(model.providerID, model.modelID);
      return true;
    }
    if (alias === "details") {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_tool_details: !showToolDetails,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "governed") {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_governed_progress: !governedProgressPreference,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "followup") {
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_followup_prompt: !showFollowUpPrompt,
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "thinking") {
      const nextShowReasoning = !showReasoning;
      const nextSettings = await updateSettings({
        plugin: {
          loop: {
            show_thinking: nextShowReasoning,
            ...(nextShowReasoning && thinkingDisplay === "hidden"
              ? { thinking_display: "collapsible" }
              : {}),
          },
        },
      });
      applyWorkspacePreferences(nextSettings);
      publishSettingsChanged(nextSettings);
      return true;
    }
    if (alias === "connect" || alias === "models" || alias === "agents") {
      openSettingsTab();
      return true;
    }
    if (alias === "sessions") {
      openSessionsPanel();
      return true;
    }
    if (alias === "themes") {
      openViewsTab();
      return true;
    }
    if (alias === "mcps" || alias === "skills" || alias === "status") {
      openStoreOverlay();
      return true;
    }
    if (alias === "help") {
      setSubmitError(JULIA_RUNTIME_COPY.helpText);
      return true;
    }
    if (WEB_ONLY_COMMANDS.has(alias)) {
      setSubmitError(JULIA_RUNTIME_COPY.webOnlyCommand(alias));
      return true;
    }

    await sendCommand({
      command: parsed.command,
      arguments: parsed.args,
      agent: opencode.currentAgent || "build",
      model: opencode.currentModel || undefined,
      parts: fileParts,
    });
    return true;
  }, [
    applyWorkspacePreferences,
    currentProjectId,
    createSession,
    opencode.currentAgent,
    opencode.currentModel,
    openSessionsPanel,
    openSettingsTab,
    openStoreOverlay,
    openViewsTab,
    revertSession,
    sendCommand,
    showReasoning,
    shareSession,
    summarizeSession,
    showFollowUpPrompt,
    governedProgressPreference,
    thinkingDisplay,
    unshareSession,
    unrevertSession,
    showToolDetails,
  ]);

  const handleInteractionSubmit = useCallback(async (
    canvas: ResponseInteractionCanvas,
    action: InteractionAction,
    state: Record<string, unknown>,
  ) => {
    try {
      setSubmitError(null);
      const sessionId = String(canvas.session_id || opencode.session?.id || "").trim();
      if (!sessionId) {
        throw new Error("Interaction is missing a session_id.");
      }

      /* Phase 5: remember the most recent active canvas for continuation */
      lastCanvasRef.current = canvas;

      const payload = {
        session_id: sessionId,
        turn_id: canvas.turn_id || null,
        work_item_id: canvas.work_item_id || null,
        action_id: action.action_id || null,
        state,
      };
      if (canvas.work_item_id) {
        setSelectedTaskId(canvas.work_item_id);
      }
      const actionType = String(action.action_type || "").trim().toLowerCase();

      if (actionType === "continue_with_selection" || actionType === "submit_with_recommendations") {
        const response = await continueResponseInteraction(payload);
        if (response.response_interaction) {
          lastCanvasRef.current = response.response_interaction as ResponseInteractionCanvas;
        }
        setActiveInteraction(
          (response.response_interaction as ResponseInteractionCanvas | null) ?? null,
        );
        await refreshTaskWorkItems();
        juliaAgent.ingestResponseEnvelope(response);
        return;
      }

      const response = await applyResponseInteraction(payload);
      if (response.response_interaction) {
        lastCanvasRef.current = response.response_interaction as ResponseInteractionCanvas;
      }
      setActiveInteraction(
        (response.response_interaction as ResponseInteractionCanvas | null) ?? null,
      );
      await refreshTaskWorkItems();
    } catch (cause) {
      setSubmitError(getErrorMessage(cause, "Interaction failed."));
    }
  }, [juliaAgent, opencode.session?.id, refreshTaskWorkItems]);

  const buildActiveCanvasContinuationContext = useCallback((queryText: string): Record<string, unknown> => {
    const activeCanvas = lastCanvasRef.current;
    if (!activeCanvas?.work_item_id || !looksLikeContinuationTurn(queryText)) {
      return {};
    }
    return {
      bind_active_work_item: true,
      work_item_id: activeCanvas.work_item_id,
      ...(activeCanvas.work_item_ref ? { work_item_ref: activeCanvas.work_item_ref } : {}),
    };
  }, []);

  const handleTaskModelChange = useCallback(async (taskId: string, modelToken: string) => {
    const normalizedTaskId = taskId.trim();
    const normalizedModelToken = modelToken.trim();
    if (!normalizedTaskId || !normalizedModelToken) {
      return;
    }
    try {
      const existingTask = taskWorkItems.find((item) => item.work_item_id === normalizedTaskId)?.task;
      const updated = await updateWorkItem(normalizedTaskId, {
        project_id: currentProjectId,
        task: {
          ...(existingTask ?? {}),
          is_task: true,
          selected_model_token: normalizedModelToken,
        },
      });
      setTaskWorkItems((current) =>
        current.map((item) => (item.work_item_id === normalizedTaskId ? updated : item)),
      );
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to update the task model."));
    }
  }, [currentProjectId, taskWorkItems]);

  const handleSaveFollowUpMemory = useCallback(async (messageId: string, value: string) => {
    const messageToken = messageId.trim();
    const trimmed = value.trim();
    if (!messageToken || !trimmed) {
      return;
    }
    if (savedChatMemoryEntries.some((entry) => entry.messageId === messageToken && entry.text === trimmed)) {
      toast.success("Already saved in this scoped memory.");
      return;
    }
    if (memoryScope === "conversation" && !opencode.session?.id) {
      toast.error("Start a session before saving conversation memory.");
      return;
    }
    if (memoryScope === "project" && !currentProjectId) {
      toast.error("Select a project before saving project memory.");
      return;
    }
    try {
      const response = await createScopedMemoryRecord({
        scope: memoryScope,
        project_id: currentProjectId,
        session_id: opencode.session?.id,
        text: trimmed,
        source: "pinned",
        anchor_message_id: messageToken,
        metadata: {},
      });
      setSavedChatMemoryEntries((current) => [
        ...current,
        {
          id: response.record.id,
          messageId: messageToken,
          text: response.record.text,
        },
      ]);
      toast.success("Saved in scoped memory.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to save memory."));
    }
  }, [currentProjectId, memoryScope, opencode.session?.id, savedChatMemoryEntries]);

  const handleClearFollowUpMemory = useCallback(async (messageId: string) => {
    const messageToken = messageId.trim();
    if (!messageToken) {
      return;
    }
    const targets = savedChatMemoryEntries.filter((entry) => entry.messageId === messageToken);
    if (targets.length === 0) {
      return;
    }
    try {
      await Promise.all(targets.map((entry) => deleteScopedMemoryRecord(entry.id)));
      setSavedChatMemoryEntries((current) => current.filter((entry) => entry.messageId !== messageToken));
      toast.success("Cleared saved scoped memory.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to clear memory."));
    }
  }, [savedChatMemoryEntries]);

  const handleDeleteFollowUpMemory = useCallback(async (messageId: string, index: number) => {
    const messageToken = messageId.trim();
    if (!messageToken || index < 0) {
      return;
    }
    const matches = savedChatMemoryEntries.filter((entry) => entry.messageId === messageToken);
    const target = matches[index];
    if (!target) {
      return;
    }
    try {
      await deleteScopedMemoryRecord(target.id);
      setSavedChatMemoryEntries((current) => current.filter((entry) => entry.id !== target.id));
      toast.success("Removed saved scoped memory.");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Failed to remove memory."));
    }
  }, [savedChatMemoryEntries]);

  const handleSubmit = useCallback(
    async (value: string, options?: { followUpMessageId?: string | null }) => {
      const parsedPayload = parseStructuredQueryPayload(value);
      const structuredText = parsedPayload?.text?.trim() ?? "";
      const rawText = value.trim();
      const text = structuredText || rawText;
      const effectiveModelToken = selectedTask?.task?.selected_model_token || opencode.currentModel || "";
      const effectiveModelSelection = resolveJuLiaModelSelection(effectiveModelToken);
      const outboundParts =
        parsedPayload && Array.isArray(parsedPayload.parts) && parsedPayload.parts.length > 0
          ? parsedPayload.parts
          : [{ type: "text" as const, text }];
      if (!text && outboundParts.length === 0) return;

      setSubmitError(null);

      try {
        if (text.startsWith("/") && await handleSlashCommand(text, parsedPayload)) {
          return;
        }

        if (text.startsWith("!")) {
          if (!opencode.connected) {
            setSubmitError(JULIA_RUNTIME_COPY.shellOffline);
            return;
          }
          const model = parseModelToken(opencode.currentModel);
          const agent = opencode.currentAgent || "build";
          const command = text.slice(1).trim();
          if (!command) return;
          await sendShell({
            command,
            agent,
            model,
          });
          return;
        }

        if (juliaAgent.connectionState !== "connected") {
          setSubmitError("Forge is offline. Ensure the Forge backend is running and refresh the workspace.");
          return;
        }

        if (!effectiveModelSelection) {
          setSubmitError(JULIA_RUNTIME_COPY.chatModelRequired);
          return;
        }

        if (!effectiveModelSelection.supported) {
          setSubmitError(effectiveModelSelection.warning ?? JULIA_RUNTIME_COPY.chatModelRequired);
          return;
        }

        setActiveInteraction(null);
        const followUpMessageId = String(options?.followUpMessageId ?? "").trim();
        const taskSessionOverrides = {
          selected_model_token: effectiveModelToken,
          task_routing_headings: taskRoutingHeadings,
          ...(chatMemoryNotes.length > 0
            ? {
                chat_memory_notes: chatMemoryNotes,
              }
            : {}),
        };
        const taskContext = selectedTask?.work_item_id
          ? {
              work_item_id: selectedTask.work_item_id,
              ...(selectedTask.storage_ref ? { work_item_ref: selectedTask.storage_ref } : {}),
            }
          : {};
        const chatMemoryContext =
          followUpMessageId
            ? {
                session_overrides: {
                  ...(followUpMessageId
                    ? {
                        follow_up_anchor: {
                          message_id: followUpMessageId,
                        },
                      }
                    : {}),
                },
              }
            : {};
        const extraContext = {
          ...taskContext,
          ...buildActiveCanvasContinuationContext(text),
          session_overrides: {
            ...taskSessionOverrides,
            ...(
              typeof chatMemoryContext === "object" &&
              chatMemoryContext !== null &&
              "session_overrides" in chatMemoryContext
                ? ((chatMemoryContext.session_overrides as Record<string, unknown>) ?? {})
                : {}
            ),
          },
        };
        juliaAgent.sendQuery(
          text,
          buildJuLiaAgentContext(
            parsedPayload,
            effectiveModelToken,
            executionMode,
            activeQueryMode,
            accessScope,
            memoryScope,
            extraContext,
          ),
        );
      } catch (cause) {
        setSubmitError(getErrorMessage(cause, "Failed to send request."));
      }
    },
    [
      handleSlashCommand,
      juliaAgent,
      opencode.connected,
      opencode.currentAgent,
      opencode.currentModel,
      buildActiveCanvasContinuationContext,
      activeQueryMode,
      accessScope,
      memoryScope,
      executionMode,
      sendShell,
      selectedTask,
      chatMemoryNotes,
      taskRoutingHeadings,
    ],
  );

  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape" && opencode.streaming) {
        abortSession();
      }
    };
    window.addEventListener("keydown", handleEscape);
    return () => window.removeEventListener("keydown", handleEscape);
  }, [opencode.streaming, abortSession]);

  useEffect(() => {
    return registerSubmitHandler((value) => {
      if (!value) return;
      void handleSubmit(value);
    });
  }, [handleSubmit, registerSubmitHandler]);

  if (overlayMode) {
    return (
      <div className="bg-transparent border-none p-0">
        {activeError && (
          <div className="text-[11px] text-[var(--app-error)] mb-1.5 px-1">{activeError}</div>
        )}
        <QueryBar
          enableOpenCodeAutocomplete={opencode.connected}
          inputId="workspace-overlay-query-input"
          mode={opencode.currentAgent || "build"}
          model={currentChatModel}
          thinking={opencode.currentVariant || "medium"}
          queryMode={activeQueryMode}
          executionMode={executionMode}
          modelOptions={modelOptions}
          thinkingOptions={thinkingOptions}
          queryModeOptions={QUERY_MODE_OPTIONS}
          executionModeOptions={EXECUTION_MODE_OPTIONS}
            accessScope={accessScope}
            memoryScope={memoryScope}
            accessScopeOptions={ACCESS_SCOPE_OPTIONS}
            memoryScopeOptions={MEMORY_SCOPE_OPTIONS}
          onChangeMode={(mode) => setCurrentAgent(mode)}
          onChangeModel={(model) => {
            if (selectedTask?.work_item_id) {
              void handleTaskModelChange(selectedTask.work_item_id, model);
              return;
            }
            setCurrentModel(model);
          }}
          onChangeThinking={(thinking) => setCurrentVariant(thinking)}
          onChangeQueryMode={(mode) => setQueryModeOverride(mode === defaultQueryMode ? null : (mode as QueryMode))}
          onChangeExecutionMode={(mode) => void handleExecutionModeChange(mode as ExecutionMode)}
            onChangeAccessScope={(scope) => setAccessScope(scope as AccessScope)}
            onChangeMemoryScope={(scope) => setMemoryScope(scope as MemoryScope)}
          onCycleAgent={cycleAgent}
          projectId={currentProjectId}
          submitDisabled={isGenerating}
          onSubmit={(value) => void handleSubmit(value)}
          searchFiles={opencode.connected ? searchFiles : undefined}
          activeInteraction={visibleInteraction}
          onInteractionSubmit={(canvas, action, state) => void handleInteractionSubmit(canvas, action, state)}
        />
        {isGenerating && (
          <div className="flex items-center gap-2 mt-1.5 text-xs text-[var(--app-foreground-muted)]">
            <div className="flex gap-1 animate-pulse">
              <span className="w-1.5 h-1.5 bg-[var(--app-accent)] rounded-full" />
              <span className="w-1.5 h-1.5 bg-[var(--app-accent)] rounded-full delay-75" />
              <span className="w-1.5 h-1.5 bg-[var(--app-accent)] rounded-full delay-150" />
            </div>
            <span>Generating…</span>
          </div>
        )}
      </div>
    );
  }

  const showProviderSetupDialog =
    opencode.connected && opencode.needsProviderSetup && !providerDialogDismissed;

  const juliaModelWarning =
    juliaModelSelection?.supported === false
      ? (juliaModelSelection.warning ?? JULIA_RUNTIME_COPY.chatModelRequired)
      : null;
  const generatingDetail = opencode.streaming
    ? JULIA_RUNTIME_COPY.runtimeGeneratingDetail
    : (juliaAgent.statusText || JULIA_RUNTIME_COPY.agentAnalyzingDetail);
  const alerts = [
    projectLoading ? { key: "project-loading", tone: "info", text: "Loading the selected project into the workspace." } : null,
    workspaceError ? { key: "workspace-error", tone: "error", text: workspaceError } : null,
    juliaModelWarning
      ? { key: "julia-model-warning", tone: "error", text: juliaModelWarning }
      : null,
    activeError && activeError !== juliaModelWarning
      ? { key: "agent-error", tone: "error", text: activeError }
      : null,
  ].filter((entry): entry is { key: string; tone: "info" | "error"; text: string } => Boolean(entry));

  return (
    <div className="workspace-chat-shell">
      <PermissionDialog />

      {showProviderSetupDialog && (
        <ProviderSetupDialog
          onDismiss={() => setProviderDialogDismissed(true)}
          onOpenSettings={() => {
            openSettingsTab();
            setProviderDialogDismissed(true);
          }}
        />
      )}

      <div className="workspace-chat-frame">
        <section
          className="workspace-transcript"
          data-keyboard-scroll="true"
          ref={scrollContainerRef}
          tabIndex={0}
        >
          {hasConversation ? (
            <div className="workspace-message-list">
              {displayRecords.map((record, index) => {
                const isFocused = isFocusedMode && focusedIndex === index;
                const isDimmed =
                  isFocusedMode && focusedIndex !== null && focusedIndex !== index;
                return (
                  <div
                    ref={(el) => {
                      messageRefs.current[index] = el;
                    }}
                    className={`workspace-message-card ${getMessageRoleClassName(record.message)}${isFocused ? " workspace-message-card--focused" : ""}`}
                    style={{ opacity: isDimmed ? 0.3 : 1 }}
                    key={record.id}
                  >
                    <div className="workspace-message-card__meta">
                      <span className="workspace-message-card__author">
                        {getMessageRoleLabel(record)}
                      </span>
                      <span className="workspace-message-card__time">
                        {formatDisplayTime(record.createdAtMs)}
                      </span>
                    </div>
                    <MessageRenderer
                      message={record.message}
                      parts={record.parts}
                      annotations={filterTranscriptAnnotations(record.annotations)}
                      showReasoning={showReasoning}
                      thinkingDisplay={thinkingDisplay}
                      showToolDetails={showToolDetails}
                      showGovernedProgress={showGovernedProgress}
                      onInteractionSubmit={handleInteractionSubmit}
                      onProposalApproved={() => {
                        setActiveInteraction(null);
                        juliaAgent.sendQuery(
                          "Continue",
                          buildJuLiaAgentContext(
                            null,
                            opencode.currentModel || "",
                            executionMode,
                            activeQueryMode,
                            accessScope,
                            memoryScope,
                            buildActiveCanvasContinuationContext("Continue"),
                          ),
                        );
                      }}
                    />
                    {/* Follow-up bar on every assistant response when enabled */}
                    {showFollowUpPrompt && record.message.role === "assistant" && !isGenerating && (
                      <div className="workspace-message-card__followup">
                        <FollowUpBar
                          messageId={record.id}
                          savedChatMemoryNotes={getSavedChatMemoryNotesForMessage(record.id)}
                          onClearSaved={(messageId) => void handleClearFollowUpMemory(messageId)}
                          onDeleteSaved={(messageId, index) => void handleDeleteFollowUpMemory(messageId, index)}
                          onSave={(messageId, text) => void handleSaveFollowUpMemory(messageId, text)}
                          onSubmit={(messageId, text) =>
                            void handleSubmit(text, { followUpMessageId: messageId })
                          }
                        />
                      </div>
                    )}
                  </div>
                );
              })}
              <div ref={messagesEndRef} />
            </div>
          ) : null}
        </section>
        <div className="workspace-chat-dock">
          {isGenerating && (
            <div className="workspace-chat-dock__meta">
              <div className="workspace-chat-live workspace-chat-live--busy" aria-live="polite">
                <span className="workspace-chat-live__signal" aria-hidden="true">
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--one" />
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--two" />
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--three" />
                </span>
                <div className="workspace-chat-live__copy">
                  <span className="workspace-chat-live__heading">Generating</span>
                  <span className="workspace-chat-live__detail">{generatingDetail}</span>
                </div>
                {opencode.streaming && (
                  <button
                    type="button"
                    className="workspace-chat-live__abort"
                    onClick={() => {
                      void abortSession();
                    }}
                  >
                    Abort
                  </button>
                )}
              </div>
            </div>
          )}

          {alerts.length > 0 && (
            <div className="workspace-command-deck__alerts">
              {alerts.map((alert) => (
                <div
                  key={alert.key}
                  className={`workspace-chat-alert workspace-chat-alert--${alert.tone}`}
                  role={alert.tone === "error" ? "alert" : "status"}
                >
                  {alert.text}
                </div>
              ))}
            </div>
          )}

          <TaskBoard
            tasks={taskBoardItems}
            selectedTaskId={selectedTask?.work_item_id ?? null}
            activeInteraction={taskInteraction}
            modelOptions={modelOptions}
            onSelectTask={setSelectedTaskId}
            onChangeTaskModel={(taskId, modelToken) => void handleTaskModelChange(taskId, modelToken)}
            onInteractionSubmit={(canvas, action, state) => void handleInteractionSubmit(canvas, action, state)}
          />


          <div className="workspace-command-deck__composer">
            <QueryBar
              enableOpenCodeAutocomplete={opencode.connected}
              inputId="workspace-query-input"
              mode={opencode.currentAgent || "build"}
              model={currentChatModel}
              thinking={opencode.currentVariant || "medium"}
              queryMode={activeQueryMode}
              executionMode={executionMode}
              modelOptions={modelOptions}
              thinkingOptions={thinkingOptions}
              queryModeOptions={QUERY_MODE_OPTIONS}
              executionModeOptions={EXECUTION_MODE_OPTIONS}
            accessScope={accessScope}
            memoryScope={memoryScope}
            accessScopeOptions={ACCESS_SCOPE_OPTIONS}
            memoryScopeOptions={MEMORY_SCOPE_OPTIONS}
              onChangeMode={(mode) => setCurrentAgent(mode)}
              onChangeModel={(model) => {
                if (selectedTask?.work_item_id) {
                  void handleTaskModelChange(selectedTask.work_item_id, model);
                  return;
                }
                setCurrentModel(model);
              }}
              onChangeThinking={(thinking) => setCurrentVariant(thinking)}
              onChangeQueryMode={(mode) => setQueryModeOverride(mode === defaultQueryMode ? null : (mode as QueryMode))}
              onChangeExecutionMode={(mode) => void handleExecutionModeChange(mode as ExecutionMode)}
            onChangeAccessScope={(scope) => setAccessScope(scope as AccessScope)}
            onChangeMemoryScope={(scope) => setMemoryScope(scope as MemoryScope)}
              onCycleAgent={cycleAgent}
              projectId={currentProjectId}
              submitDisabled={isGenerating}
              onSubmit={(value) => void handleSubmit(value)}
              onDraw={openDrawModal}
              searchFiles={opencode.connected ? searchFiles : undefined}
              showModeTabs={true}
              activeInteraction={visibleInteraction}
              onInteractionSubmit={(canvas, action, state) => void handleInteractionSubmit(canvas, action, state)}
            />
          </div>
        </div>
      </div>

      {showDrawModal && (
        <DrawModal
          onClose={closeDrawModal}
          drawTarget={drawTarget}
          drawModalRef={drawModalRef}
          drawCloseButtonRef={drawCloseButtonRef}
          drawCanvasRef={drawCanvasRef}
          clearDrawCanvas={clearDrawCanvas}
          attachDrawToQuery={attachDrawToQuery}
          saveDrawToFiles={saveDrawToFiles}
          drawingRef={drawingRef}
          drawLastPointRef={drawLastPointRef}
          drawLine={drawLine}
        />
      )}
    </div>
  );
}
